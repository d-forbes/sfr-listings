"""Integration tests for CLI commands using Click's test runner."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

import sfr.config
import sfr.db
from sfr.cli import cli


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def patched_db(tmp_path, monkeypatch):
    """Redirect the DB to a temp file and suppress runtime dir creation."""
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(sfr.db, "DB_PATH", db_path)
    monkeypatch.setattr(sfr.config, "ensure_dirs", lambda: None)
    sfr.db.init_db(str(db_path))
    return db_path


@pytest.fixture
def sample_json(tmp_path):
    """Minimal valid API response JSON file with one listing."""
    data = {
        "ags": {
            "name": "Augusta",
            "description": "",
            "state": {"full_name": "Georgia", "abbreviation": "GA"},
            "image": {"url": "/metro/ags.jpg", "alt_text": "Augusta"},
            "total": 1,
            "list_total": 1,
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
                }
            ],
        }
    }
    path = tmp_path / "sample.json"
    path.write_text(json.dumps(data))
    return path


# ── snapshots ────────────────────────────────────────────────────────────────


class TestSnapshotsCommand:
    def test_empty_db(self, runner, patched_db):
        result = runner.invoke(cli, ["snapshots"])
        assert result.exit_code == 0

    def test_listed_after_import(self, runner, patched_db, sample_json):
        runner.invoke(cli, ["import", str(sample_json)])
        result = runner.invoke(cli, ["snapshots"])
        assert result.exit_code == 0


# ── import ────────────────────────────────────────────────────────────────────


class TestImportCommand:
    def test_succeeds(self, runner, patched_db, sample_json):
        result = runner.invoke(cli, ["import", str(sample_json)])
        assert result.exit_code == 0

    def test_creates_snapshot_record(self, runner, patched_db, sample_json):
        runner.invoke(cli, ["import", str(sample_json)])
        with sfr.db.get_db(str(patched_db)) as conn:
            snaps = sfr.db.get_all_snapshots(conn)
        assert len(snaps) == 1
        assert snaps[0]["total_listings"] == 1
        assert snaps[0]["total_metros"] == 1

    def test_nonexistent_file_fails(self, runner, patched_db):
        result = runner.invoke(cli, ["import", "/nonexistent/missing.json"])
        assert result.exit_code != 0

    def test_second_import_triggers_diff(self, runner, patched_db, sample_json, tmp_path):
        data2 = json.loads(sample_json.read_text())
        data2["ags"]["listings"][0]["Rent"] = 1200
        json2 = tmp_path / "sample2.json"
        json2.write_text(json.dumps(data2))

        runner.invoke(cli, ["import", str(sample_json)])
        result = runner.invoke(cli, ["import", str(json2)])
        assert result.exit_code == 0

        with sfr.db.get_db(str(patched_db)) as conn:
            snaps = sfr.db.get_all_snapshots(conn)
        assert len(snaps) == 2


# ── diff ─────────────────────────────────────────────────────────────────────


class TestDiffCommand:
    def test_needs_two_snapshots(self, runner, patched_db):
        result = runner.invoke(cli, ["diff"])
        assert result.exit_code == 0

    def test_after_two_imports(self, runner, patched_db, sample_json, tmp_path):
        data2 = json.loads(sample_json.read_text())
        data2["ags"]["listings"][0]["Rent"] = 1200
        json2 = tmp_path / "sample2.json"
        json2.write_text(json.dumps(data2))

        runner.invoke(cli, ["import", str(sample_json)])
        runner.invoke(cli, ["import", str(json2)])

        result = runner.invoke(cli, ["diff"])
        assert result.exit_code == 0

    def test_explicit_snapshot_ids(self, runner, patched_db, sample_json, tmp_path):
        data2 = json.loads(sample_json.read_text())
        data2["ags"]["listings"][0]["Rent"] = 1300
        json2 = tmp_path / "sample2.json"
        json2.write_text(json.dumps(data2))

        runner.invoke(cli, ["import", str(sample_json)])
        runner.invoke(cli, ["import", str(json2)])

        result = runner.invoke(cli, ["diff", "--old", "1", "--new", "2"])
        assert result.exit_code == 0


# ── stats ─────────────────────────────────────────────────────────────────────


class TestStatsCommand:
    def test_no_snapshots(self, runner, patched_db):
        result = runner.invoke(cli, ["stats"])
        assert result.exit_code == 0

    def test_after_import(self, runner, patched_db, sample_json):
        runner.invoke(cli, ["import", str(sample_json)])
        result = runner.invoke(cli, ["stats"])
        assert result.exit_code == 0

    def test_explicit_snapshot_id(self, runner, patched_db, sample_json):
        runner.invoke(cli, ["import", str(sample_json)])
        result = runner.invoke(cli, ["stats", "--snapshot", "1"])
        assert result.exit_code == 0

    def test_invalid_snapshot_id(self, runner, patched_db):
        result = runner.invoke(cli, ["stats", "--snapshot", "999"])
        assert result.exit_code == 0  # prints "No listings" gracefully


# ── search ────────────────────────────────────────────────────────────────────


class TestSearchCommand:
    def test_unit_not_found(self, runner, patched_db):
        result = runner.invoke(cli, ["search", "--unit", "NOTEXIST"])
        assert result.exit_code == 0

    def test_unit_found_after_import(self, runner, patched_db, sample_json):
        runner.invoke(cli, ["import", str(sample_json)])
        result = runner.invoke(cli, ["search", "--unit", "100001"])
        assert result.exit_code == 0
