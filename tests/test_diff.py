"""Tests for the diff engine."""

import json
from typing import Any

import pytest

from sfr import db
from sfr.diff import compute_diff, persist_diff
from sfr.snapshot import ingest_snapshot


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = str(tmp_path / "test.db")
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    yield conn
    conn.close()


def _make_listing(
    unit_number: str,
    rent: float = 1000,
    available: str = "2026-04-07",
    is_available: bool = True,
    is_reserved: bool = False,
    features: list[str] | None = None,
    city: str = "TestCity",
) -> dict[str, Any]:
    """Helper to create a listing dict matching the API schema."""
    return {
        "ListingDate": "2026-04-07",
        "AvailableDate": available,
        "MaxAvailableDate": None,
        "Rent": rent,
        "Unit": {
            "UnitNumber": unit_number,
            "Address": {
                "AddressLine1": "123 Main St",
                "AddressLine2": "",
                "AddressLine3": "",
                "City": city,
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
            "Features": features or ["AirConditioning"],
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
            "IsAvailable": is_available,
            "IsShowable": True,
            "IsTourable": True,
            "IsReserved": is_reserved,
            "IsAcceptingApplication": True,
            "SyndicateToAAPM": True,
            "SyndicateToZillow": True,
            "Similar": [],
        },
    }


def _make_response(listings: list[dict[str, Any]]) -> dict[str, Any]:
    """Wrap listings in a metro response."""
    return {
        "ags": {
            "name": "Augusta",
            "description": "",
            "state": {"full_name": "Georgia", "abbreviation": "GA"},
            "image": {"url": "/metro/ags.jpg", "alt_text": "Augusta"},
            "total": len(listings),
            "list_total": len(listings),
            "lat": 33.47,
            "lon": -82.01,
            "listings": listings,
        },
    }


class TestComputeDiff:
    def test_no_changes(self, test_db, tmp_path):
        """Same listings in both snapshots should produce no diff."""
        listings = [_make_listing("U1"), _make_listing("U2")]
        data = _make_response(listings)

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data))
        sid1 = ingest_snapshot(test_db, data, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data))
        sid2 = ingest_snapshot(test_db, data, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert result.added == []
        assert result.removed == []
        assert result.modified == {}
        assert result.summary.total_added == 0
        assert result.summary.total_removed == 0
        assert result.summary.total_modified == 0

    def test_added_listing(self, test_db, tmp_path):
        """New listing in second snapshot should appear in added."""
        data1 = _make_response([_make_listing("U1")])
        data2 = _make_response([_make_listing("U1"), _make_listing("U2")])

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert result.added == ["U2"]
        assert result.removed == []
        assert result.summary.total_added == 1

    def test_removed_listing(self, test_db, tmp_path):
        """Listing missing from second snapshot should appear in removed."""
        data1 = _make_response([_make_listing("U1"), _make_listing("U2")])
        data2 = _make_response([_make_listing("U1")])

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert result.added == []
        assert result.removed == ["U2"]
        assert result.summary.total_removed == 1

    def test_rent_change(self, test_db, tmp_path):
        """Rent change should appear in modified with correct direction."""
        data1 = _make_response([_make_listing("U1", rent=1000)])
        data2 = _make_response([_make_listing("U1", rent=1100)])

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert "U1" in result.modified
        rent_changes = [c for c in result.modified["U1"] if c.field == "rent"]
        assert len(rent_changes) == 1
        assert rent_changes[0].old_value == "1000.0"
        assert rent_changes[0].new_value == "1100.0"
        assert result.summary.rent_increases == 1
        assert result.summary.rent_decreases == 0

    def test_multiple_field_changes(self, test_db, tmp_path):
        """Multiple fields changing on one listing should all be captured."""
        data1 = _make_response(
            [
                _make_listing("U1", rent=1000, is_reserved=False),
            ]
        )
        data2 = _make_response(
            [
                _make_listing("U1", rent=950, is_reserved=True),
            ]
        )

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert "U1" in result.modified
        changed_fields = {c.field for c in result.modified["U1"]}
        assert "rent" in changed_fields
        assert "is_reserved" in changed_fields
        assert result.summary.rent_decreases == 1

    def test_complex_scenario(self, test_db, tmp_path):
        """Mix of adds, removes, and modifications."""
        data1 = _make_response(
            [
                _make_listing("U1", rent=1000),
                _make_listing("U2", rent=1200),
                _make_listing("U3", rent=800),
            ]
        )
        data2 = _make_response(
            [
                _make_listing("U1", rent=1050),  # modified
                # U2 removed
                _make_listing("U3", rent=800),  # unchanged
                _make_listing("U4", rent=1500),  # added
            ]
        )

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)

        assert result.added == ["U4"]
        assert result.removed == ["U2"]
        assert "U1" in result.modified
        assert "U3" not in result.modified
        assert result.summary.total_added == 1
        assert result.summary.total_removed == 1
        assert result.summary.total_modified == 1


class TestPersistDiff:
    def test_persist_and_retrieve(self, test_db, tmp_path):
        """Persisted diff should be retrievable from the database."""
        data1 = _make_response([_make_listing("U1", rent=1000)])
        data2 = _make_response([_make_listing("U1", rent=1100), _make_listing("U2")])

        f1 = tmp_path / "snap1.json"
        f1.write_text(json.dumps(data1))
        sid1 = ingest_snapshot(test_db, data1, f1)

        f2 = tmp_path / "snap2.json"
        f2.write_text(json.dumps(data2))
        sid2 = ingest_snapshot(test_db, data2, f2)
        test_db.commit()

        result = compute_diff(test_db, sid1, sid2)
        diff_id = persist_diff(test_db, result)
        test_db.commit()

        # Retrieve changes
        changes = db.get_diff_changes(test_db, diff_id)
        assert len(changes) > 0

        change_types = {c["change_type"] for c in changes}
        assert "added" in change_types
        assert "modified" in change_types

        # Check the added unit
        added_changes = [c for c in changes if c["change_type"] == "added"]
        assert len(added_changes) == 1
        assert added_changes[0]["unit_number"] == "U2"
