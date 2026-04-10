"""Tests for Pydantic models against real API data."""

from pathlib import Path

import pytest

from sfr.models import Address, Listing, Metro

FIXTURES_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def sample_listing_data():
    """A minimal valid listing dict matching the API schema."""
    return {
        "ListingDate": "2026-04-07",
        "AvailableDate": "2026-04-07",
        "MaxAvailableDate": None,
        "Rent": 1095,
        "Unit": {
            "UnitNumber": "874046",
            "Address": {
                "AddressLine1": "1952 Williams Drive",
                "AddressLine2": "",
                "AddressLine3": "",
                "City": "Augusta",
                "State": "GA",
                "PostalCode": "30906",
                "County": "Richmond County",
                "Country": "UnitedStates",
            },
            "UnitBedrooms": 2,
            "UnitBathrooms": 1,
            "UnitSize": 962,
            "UnitYearBuilt": 1955,
            "Description": "A test listing.",
            "Features": ["AirConditioning", "Refrigerator"],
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
            "Lat": 33.4033581,
            "Lon": -82.0125494,
            "GarageType": "",
            "GarageSpaces": 0,
            "HasAC": True,
            "HeatingFuel": "",
            "Dishwasher": True,
            "LaundryHookups": True,
            "Refrigerator": True,
            "AllowCats": True,
            "AllowDogs": True,
            "IsPendingRFTA": False,
            "IsNewlyRenovated": False,
            "HasPromotion": False,
            "PriceDropAmount": -25,
            "DiscountAmount": 0,
            "PhotoDate": None,
            "MaintenanceETA": None,
            "TurnETA": "2026-03-05",
            "IsAvailable": True,
            "IsShowable": True,
            "IsTourable": True,
            "IsReserved": False,
            "IsAcceptingApplication": True,
            "SyndicateToAAPM": True,
            "SyndicateToZillow": True,
            "Similar": ["1368655", "1571126"],
        },
    }


@pytest.fixture
def sample_metro_data(sample_listing_data):
    """A minimal valid metro dict."""
    return {
        "name": "Augusta",
        "description": "",
        "state": {"full_name": "Georgia", "abbreviation": "GA"},
        "image": {"url": "/metro/ags.jpg", "alt_text": "Photo of Augusta"},
        "total": 361,
        "list_total": 14,
        "lat": 33.4735,
        "lon": -82.0105,
        "listings": [sample_listing_data],
    }


class TestAddress:
    def test_parse(self):
        data = {
            "AddressLine1": "123 Main St",
            "City": "TestCity",
            "State": "TX",
            "PostalCode": "12345",
        }
        addr = Address.model_validate(data)
        assert addr.address_line1 == "123 Main St"
        assert addr.city == "TestCity"
        assert addr.state == "TX"
        assert addr.postal_code == "12345"
        assert addr.address_line2 == ""


class TestListing:
    def test_parse(self, sample_listing_data):
        listing = Listing.model_validate(sample_listing_data)
        assert listing.rent == 1095
        assert listing.unit.unit_number == "874046"
        assert listing.unit.bedrooms == 2
        assert listing.unit.bathrooms == 1
        assert listing.unit.size == 962
        assert listing.unit.year_built == 1955
        assert listing.extension.metro == "ags"
        assert listing.extension.is_available is True
        assert listing.extension.price_drop_amount == -25
        assert len(listing.unit.features) == 2
        assert len(listing.unit.files) == 1

    def test_nullable_year_built(self, sample_listing_data):
        data = sample_listing_data.copy()
        data["Unit"] = {**data["Unit"], "UnitYearBuilt": None}
        listing = Listing.model_validate(data)
        assert listing.unit.year_built is None

    def test_serialize_roundtrip(self, sample_listing_data):
        listing = Listing.model_validate(sample_listing_data)
        dumped = listing.model_dump(by_alias=True)
        reparsed = Listing.model_validate(dumped)
        assert reparsed.rent == listing.rent
        assert reparsed.unit.unit_number == listing.unit.unit_number


class TestMetro:
    def test_parse(self, sample_metro_data):
        metro = Metro.model_validate(sample_metro_data)
        assert metro.name == "Augusta"
        assert metro.state.abbreviation == "GA"
        assert metro.total == 361
        assert len(metro.listings) == 1
        assert metro.listings[0].unit.unit_number == "874046"
