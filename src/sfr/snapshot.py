"""Snapshot ingestion — parse API response and persist to database."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from sfr import db
from sfr.models import Listing, Metro

logger = logging.getLogger(__name__)


def flatten_listing(metro_code: str, listing: Listing) -> dict[str, Any]:
    """Convert a Listing model into a flat dict for DB insertion."""
    u = listing.unit
    ext = listing.extension
    addr = u.address

    return {
        "metro_code": metro_code,
        "unit_number": u.unit_number,
        "listing_date": listing.listing_date,
        "available_date": listing.available_date,
        "rent": listing.rent,
        "bedrooms": u.bedrooms,
        "bathrooms": u.bathrooms,
        "unit_size": u.size,
        "year_built": u.year_built,
        "address_line1": addr.address_line1,
        "city": addr.city,
        "state": addr.state,
        "postal_code": addr.postal_code,
        "county": addr.county,
        "lat": ext.lat,
        "lon": ext.lon,
        "is_available": ext.is_available,
        "is_reserved": ext.is_reserved,
        "is_tourable": ext.is_tourable,
        "is_pending_rfta": ext.is_pending_rfta,
        "has_promotion": ext.has_promotion,
        "price_drop": ext.price_drop_amount,
        "discount": ext.discount_amount,
        "features": json.dumps(sorted(u.features)),
        "photo_count": len(u.files),
    }


def flatten_market(metro_code: str, metro: Metro) -> dict[str, Any]:
    """Convert a Metro model into a flat dict for DB insertion."""
    return {
        "metro_code": metro_code,
        "name": metro.name,
        "state_name": metro.state.full_name,
        "state_abbr": metro.state.abbreviation,
        "description": metro.description,
        "image_url": metro.image.url,
        "image_alt_text": metro.image.alt_text,
        "total": metro.total,
        "list_total": metro.list_total,
        "lat": metro.lat,
        "lon": metro.lon,
    }


def ingest_snapshot(
    conn: sqlite3.Connection,
    raw_data: dict[str, Any],
    file_path: str | Path,
    fetched_at: str | None = None,
) -> int:
    """Parse raw API JSON, persist a snapshot + listings, return snapshot ID.

    Args:
        conn: Active database connection.
        raw_data: Parsed JSON from the API (Dict[metro_code, metro_data]).
        file_path: Path where the raw JSON is saved on disk.
        fetched_at: Optional ISO timestamp override (defaults to now).

    Returns:
        The ID of the newly created snapshot.
    """
    all_rows: list[dict[str, Any]] = []
    market_rows: list[dict[str, Any]] = []
    total_metros = 0
    errors: list[str] = []

    for metro_code, metro_data in raw_data.items():
        try:
            metro = Metro.model_validate(metro_data)
        except ValidationError as e:
            errors.append(f"Metro '{metro_code}': {e}")
            continue

        total_metros += 1
        market_rows.append(flatten_market(metro_code, metro))

        for listing in metro.listings:
            row = flatten_listing(metro_code, listing)
            all_rows.append(row)

    if errors:
        # Log but don't fail — partial ingestion is acceptable
        for err in errors[:5]:
            logger.warning("Validation warning: %s", err)
        if len(errors) > 5:
            logger.warning("... and %d more warnings suppressed", len(errors) - 5)

    from datetime import UTC, datetime

    ts = fetched_at or datetime.now(UTC).isoformat()

    snapshot_id = db.insert_snapshot(
        conn,
        file_path=str(file_path),
        total_listings=len(all_rows),
        total_metros=total_metros,
        fetched_at=ts,
        validation_errors=len(errors),
        is_partial=len(errors) > 0,
    )

    db.insert_listings_batch(conn, snapshot_id, all_rows)
    db.insert_markets_batch(conn, snapshot_id, market_rows)
    db.upsert_lifecycle(conn, snapshot_id, ts)

    return snapshot_id
