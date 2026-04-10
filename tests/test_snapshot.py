"""Tests for the snapshot ingestion pipeline."""

import json

import pytest

from sfr import db
from sfr.models import Metro
from sfr.snapshot import flatten_listing, ingest_snapshot


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = str(tmp_path / "test.db")
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    yield conn
    conn.close()


@pytest.fixture
def sample_api_response():
    """Minimal API response with two metros."""
    return {
        "ags": {
            "name": "Augusta",
            "description": "",
            "state": {"full_name": "Georgia", "abbreviation": "GA"},
            "image": {"url": "/metro/ags.jpg", "alt_text": "Augusta"},
            "total": 2,
            "list_total": 2,
            "lat": 33.47,
            "lon": -82.01,
            "listings": [
                {
                    "ListingDate": "2026-04-07",
                    "AvailableDate": "2026-04-07",
                    "MaxAvailableDate": None,
                    "Rent": 1095,
                    "Unit": {
                        "UnitNumber": "100001",
                        "Address": {
                            "AddressLine1": "123 Main St",
                            "AddressLine2": "",
                            "AddressLine3": "",
                            "City": "Augusta",
                            "State": "GA",
                            "PostalCode": "30901",
                            "County": "Richmond",
                            "Country": "UnitedStates",
                        },
                        "UnitBedrooms": 3,
                        "UnitBathrooms": 2,
                        "UnitSize": 1200,
                        "UnitYearBuilt": 1990,
                        "Description": "Test",
                        "Features": ["AirConditioning"],
                        "Files": [],
                    },
                    "Extension": {
                        "Metro": "ags",
                        "Lat": 33.47,
                        "Lon": -82.01,
                        "GarageType": "",
                        "GarageSpaces": 0,
                        "HasAC": True,
                        "HeatingFuel": "",
                        "Dishwasher": False,
                        "LaundryHookups": True,
                        "Refrigerator": True,
                        "AllowCats": True,
                        "AllowDogs": True,
                        "IsPendingRFTA": False,
                        "IsNewlyRenovated": False,
                        "HasPromotion": False,
                        "PriceDropAmount": 0,
                        "DiscountAmount": 0,
                        "PhotoDate": None,
                        "MaintenanceETA": None,
                        "TurnETA": None,
                        "IsAvailable": True,
                        "IsShowable": True,
                        "IsTourable": True,
                        "IsReserved": False,
                        "IsAcceptingApplication": True,
                        "SyndicateToAAPM": True,
                        "SyndicateToZillow": True,
                        "Similar": [],
                    },
                },
                {
                    "ListingDate": "2026-04-07",
                    "AvailableDate": "2026-05-01",
                    "MaxAvailableDate": None,
                    "Rent": 1300,
                    "Unit": {
                        "UnitNumber": "100002",
                        "Address": {
                            "AddressLine1": "456 Oak Ave",
                            "AddressLine2": "",
                            "AddressLine3": "",
                            "City": "Augusta",
                            "State": "GA",
                            "PostalCode": "30902",
                            "County": "Richmond",
                            "Country": "UnitedStates",
                        },
                        "UnitBedrooms": 4,
                        "UnitBathrooms": 2.5,
                        "UnitSize": 1800,
                        "UnitYearBuilt": 2005,
                        "Description": "Test 2",
                        "Features": ["AirConditioning", "Dishwasher"],
                        "Files": [
                            {
                                "Type": "image/jpeg",
                                "Name": "test.jpg",
                                "Url": "https://example.com/test.jpg",
                            }
                        ],
                    },
                    "Extension": {
                        "Metro": "ags",
                        "Lat": 33.48,
                        "Lon": -82.02,
                        "GarageType": "Driveway",
                        "GarageSpaces": 1,
                        "HasAC": True,
                        "HeatingFuel": "",
                        "Dishwasher": True,
                        "LaundryHookups": True,
                        "Refrigerator": True,
                        "AllowCats": True,
                        "AllowDogs": True,
                        "IsPendingRFTA": False,
                        "IsNewlyRenovated": True,
                        "HasPromotion": False,
                        "PriceDropAmount": 0,
                        "DiscountAmount": 0,
                        "PhotoDate": "2024-01-15",
                        "MaintenanceETA": None,
                        "TurnETA": None,
                        "IsAvailable": True,
                        "IsShowable": True,
                        "IsTourable": True,
                        "IsReserved": False,
                        "IsAcceptingApplication": True,
                        "SyndicateToAAPM": True,
                        "SyndicateToZillow": True,
                        "Similar": ["100001"],
                    },
                },
            ],
        },
    }


class TestFlattenListing:
    def test_basic_flatten(self, sample_api_response):
        metro_data = Metro.model_validate(sample_api_response["ags"])
        listing = metro_data.listings[0]
        flat = flatten_listing("ags", listing)

        assert flat["metro_code"] == "ags"
        assert flat["unit_number"] == "100001"
        assert flat["rent"] == 1095
        assert flat["bedrooms"] == 3
        assert flat["bathrooms"] == 2
        assert flat["city"] == "Augusta"
        assert flat["is_available"] is True
        assert flat["photo_count"] == 0
        assert json.loads(flat["features"]) == ["AirConditioning"]


class TestIngestSnapshot:
    def test_ingest(self, test_db, sample_api_response, tmp_path):
        file_path = tmp_path / "test.json"
        file_path.write_text(json.dumps(sample_api_response))

        snapshot_id = ingest_snapshot(test_db, sample_api_response, file_path)
        test_db.commit()

        # Verify snapshot record
        snap = db.get_snapshot_by_id(test_db, snapshot_id)
        assert snap is not None
        assert snap["total_listings"] == 2
        assert snap["total_metros"] == 1

        # Verify listing records
        listings = db.get_listings_for_snapshot(test_db, snapshot_id)
        assert len(listings) == 2

        unit_numbers = {r["unit_number"] for r in listings}
        assert unit_numbers == {"100001", "100002"}

    def test_ingest_creates_mapping(self, test_db, sample_api_response, tmp_path):
        file_path = tmp_path / "test.json"
        file_path.write_text(json.dumps(sample_api_response))

        snapshot_id = ingest_snapshot(test_db, sample_api_response, file_path)
        test_db.commit()

        unit_map = db.get_listings_map_for_snapshot(test_db, snapshot_id)
        assert "100001" in unit_map
        assert "100002" in unit_map
        assert unit_map["100001"]["rent"] == 1095
        assert unit_map["100002"]["rent"] == 1300
