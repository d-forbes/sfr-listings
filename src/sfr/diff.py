"""Diff engine — compare two snapshots and surface changes."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from sfr import db
from sfr.config import TRACKED_FIELDS


@dataclass
class FieldChange:
    """A single field-level change for a listing."""

    field: str
    old_value: str | None
    new_value: str | None


@dataclass
class DiffSummary:
    """Aggregate summary of a diff."""

    total_added: int = 0
    total_removed: int = 0
    total_modified: int = 0
    total_field_changes: int = 0
    rent_increases: int = 0
    rent_decreases: int = 0
    avg_rent_change: float = 0.0


@dataclass
class DiffResult:
    """Full result of comparing two snapshots."""

    old_snapshot_id: int
    new_snapshot_id: int
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: dict[str, list[FieldChange]] = field(default_factory=dict)
    summary: DiffSummary = field(default_factory=DiffSummary)


def compute_diff(
    conn: sqlite3.Connection,
    old_snapshot_id: int,
    new_snapshot_id: int,
) -> DiffResult:
    """Compare two snapshots and return a DiffResult.

    Args:
        conn: Active database connection.
        old_snapshot_id: ID of the older snapshot.
        new_snapshot_id: ID of the newer snapshot.

    Returns:
        A DiffResult with added, removed, and modified listings.
    """
    old_map = db.get_listings_map_for_snapshot(conn, old_snapshot_id)
    new_map = db.get_listings_map_for_snapshot(conn, new_snapshot_id)

    old_units = set(old_map.keys())
    new_units = set(new_map.keys())

    result = DiffResult(
        old_snapshot_id=old_snapshot_id,
        new_snapshot_id=new_snapshot_id,
    )

    # Added listings
    result.added = sorted(new_units - old_units)

    # Removed listings
    result.removed = sorted(old_units - new_units)

    # Modified listings — compare tracked fields
    rent_changes: list[float] = []

    for unit_number in sorted(old_units & new_units):
        old_row = old_map[unit_number]
        new_row = new_map[unit_number]
        changes: list[FieldChange] = []

        for field_name in TRACKED_FIELDS:
            old_val = old_row[field_name]
            new_val = new_row[field_name]

            if old_val != new_val:
                changes.append(
                    FieldChange(
                        field=field_name,
                        old_value=str(old_val) if old_val is not None else None,
                        new_value=str(new_val) if new_val is not None else None,
                    )
                )

                # Track rent changes for summary
                if field_name == "rent" and old_val is not None and new_val is not None:
                    delta = float(new_val) - float(old_val)
                    rent_changes.append(delta)
                    if delta > 0:
                        result.summary.rent_increases += 1
                    elif delta < 0:
                        result.summary.rent_decreases += 1

        if changes:
            result.modified[unit_number] = changes

    # Populate summary
    result.summary.total_added = len(result.added)
    result.summary.total_removed = len(result.removed)
    result.summary.total_modified = len(result.modified)
    result.summary.total_field_changes = sum(len(c) for c in result.modified.values())

    if rent_changes:
        result.summary.avg_rent_change = sum(rent_changes) / len(rent_changes)

    return result


def persist_diff(conn: sqlite3.Connection, result: DiffResult) -> int:
    """Save a DiffResult to the database.

    Args:
        conn: Active database connection.
        result: The computed diff to persist.

    Returns:
        The ID of the newly created diff record.
    """
    summary_dict = {
        "total_added": result.summary.total_added,
        "total_removed": result.summary.total_removed,
        "total_modified": result.summary.total_modified,
        "total_field_changes": result.summary.total_field_changes,
        "rent_increases": result.summary.rent_increases,
        "rent_decreases": result.summary.rent_decreases,
        "avg_rent_change": round(result.summary.avg_rent_change, 2),
    }

    diff_id = db.insert_diff(
        conn,
        old_id=result.old_snapshot_id,
        new_id=result.new_snapshot_id,
        summary=summary_dict,
    )

    changes: list[dict[str, Any]] = []

    for unit_number in result.added:
        changes.append(
            {
                "unit_number": unit_number,
                "change_type": "added",
                "field": None,
                "old_value": None,
                "new_value": None,
            }
        )

    for unit_number in result.removed:
        changes.append(
            {
                "unit_number": unit_number,
                "change_type": "removed",
                "field": None,
                "old_value": None,
                "new_value": None,
            }
        )

    for unit_number, field_changes in result.modified.items():
        for fc in field_changes:
            changes.append(
                {
                    "unit_number": unit_number,
                    "change_type": "modified",
                    "field": fc.field,
                    "old_value": fc.old_value,
                    "new_value": fc.new_value,
                }
            )

    if changes:
        db.insert_diff_changes(conn, diff_id, changes)

    return diff_id
