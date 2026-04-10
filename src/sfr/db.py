"""SQLite database setup and data-access layer."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sfr.config import DB_PATH

logger = logging.getLogger(__name__)

# ── Schema ───────────────────────────────────────────────────────────────────

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS snapshots (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    fetched_at          TEXT NOT NULL,
    file_path           TEXT NOT NULL,
    total_listings      INTEGER,
    total_metros        INTEGER,
    validation_errors   INTEGER NOT NULL DEFAULT 0,
    is_partial          BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS markets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id     INTEGER NOT NULL REFERENCES snapshots(id),
    metro_code      TEXT NOT NULL,
    name            TEXT NOT NULL,
    state_name      TEXT,
    state_abbr      TEXT,
    description     TEXT,
    image_url       TEXT,
    image_alt_text  TEXT,
    total           INTEGER,
    list_total      INTEGER,
    lat             REAL,
    lon             REAL
);

CREATE TABLE IF NOT EXISTS listings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id     INTEGER NOT NULL REFERENCES snapshots(id),
    metro_code      TEXT NOT NULL,
    unit_number     TEXT NOT NULL,
    listing_date    TEXT,
    available_date  TEXT,
    rent            REAL,
    bedrooms        INTEGER,
    bathrooms       REAL,
    unit_size       INTEGER,
    year_built      INTEGER,
    address_line1   TEXT,
    city            TEXT,
    state           TEXT,
    postal_code     TEXT,
    county          TEXT,
    lat             REAL,
    lon             REAL,
    is_available    BOOLEAN,
    is_reserved     BOOLEAN,
    is_tourable     BOOLEAN,
    is_pending_rfta BOOLEAN,
    has_promotion   BOOLEAN,
    price_drop      REAL,
    discount        REAL,
    features        TEXT,
    photo_count     INTEGER
);

CREATE TABLE IF NOT EXISTS diffs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_old_id INTEGER NOT NULL REFERENCES snapshots(id),
    snapshot_new_id INTEGER NOT NULL REFERENCES snapshots(id),
    computed_at     TEXT NOT NULL,
    summary         TEXT,
    total_added     INTEGER NOT NULL DEFAULT 0,
    total_removed   INTEGER NOT NULL DEFAULT 0,
    total_modified  INTEGER NOT NULL DEFAULT 0,
    rent_increases  INTEGER NOT NULL DEFAULT 0,
    rent_decreases  INTEGER NOT NULL DEFAULT 0,
    avg_rent_change REAL NOT NULL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS diff_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    diff_id     INTEGER NOT NULL REFERENCES diffs(id),
    unit_number TEXT NOT NULL,
    change_type TEXT NOT NULL,
    field       TEXT,
    old_value   TEXT,
    new_value   TEXT
);

CREATE TABLE IF NOT EXISTS listing_lifecycle (
    unit_number     TEXT PRIMARY KEY,
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    first_rent      REAL,
    last_rent       REAL,
    current_status  TEXT NOT NULL DEFAULT 'active',
    total_snapshots INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_listings_snapshot ON listings(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_listings_unit ON listings(unit_number);
CREATE INDEX IF NOT EXISTS idx_markets_snapshot ON markets(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_diff_changes_diff ON diff_changes(diff_id);
CREATE INDEX IF NOT EXISTS idx_diff_changes_unit ON diff_changes(unit_number);

CREATE VIEW IF NOT EXISTS market_trends AS
SELECT
    m.metro_code,
    m.name,
    s.fetched_at,
    m.total AS listed_total,
    m.list_total,
    COUNT(l.id) AS ingested_listings,
    AVG(l.rent) AS avg_rent,
    MIN(l.rent) AS min_rent,
    MAX(l.rent) AS max_rent
FROM markets m
JOIN snapshots s ON m.snapshot_id = s.id
LEFT JOIN listings l ON l.snapshot_id = s.id AND l.metro_code = m.metro_code
GROUP BY m.metro_code, s.id
ORDER BY m.metro_code, s.fetched_at;
"""


# ── Connection helpers ───────────────────────────────────────────────────────


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create a connection with WAL mode and foreign keys enabled."""
    path = db_path or str(DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db(db_path: str | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for database connections with auto-commit."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Create all tables, indexes, and views. Migrate existing databases."""
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate(conn)


# ── Snapshot operations ──────────────────────────────────────────────────────


def insert_snapshot(
    conn: sqlite3.Connection,
    file_path: str,
    total_listings: int,
    total_metros: int,
    fetched_at: str | None = None,
    validation_errors: int = 0,
    is_partial: bool = False,
) -> int:
    """Insert a snapshot record and return its ID."""
    ts = fetched_at or datetime.now(UTC).isoformat()
    cursor = conn.execute(
        """INSERT INTO snapshots
               (fetched_at, file_path, total_listings, total_metros,
                validation_errors, is_partial)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (ts, file_path, total_listings, total_metros, validation_errors, is_partial),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into snapshots returned no lastrowid — database may be corrupt.")
    return row_id


def insert_listing(conn: sqlite3.Connection, snapshot_id: int, row: dict[str, Any]) -> None:
    """Insert a single flattened listing row."""
    conn.execute(
        """INSERT INTO listings (
            snapshot_id, metro_code, unit_number, listing_date, available_date,
            rent, bedrooms, bathrooms, unit_size, year_built,
            address_line1, city, state, postal_code, county,
            lat, lon, is_available, is_reserved, is_tourable,
            is_pending_rfta, has_promotion, price_drop, discount,
            features, photo_count
        ) VALUES (
            :snapshot_id, :metro_code, :unit_number, :listing_date, :available_date,
            :rent, :bedrooms, :bathrooms, :unit_size, :year_built,
            :address_line1, :city, :state, :postal_code, :county,
            :lat, :lon, :is_available, :is_reserved, :is_tourable,
            :is_pending_rfta, :has_promotion, :price_drop, :discount,
            :features, :photo_count
        )""",
        {"snapshot_id": snapshot_id, **row},
    )


def insert_listings_batch(
    conn: sqlite3.Connection, snapshot_id: int, rows: list[dict[str, Any]]
) -> None:
    """Batch-insert flattened listing rows for a snapshot."""
    conn.executemany(
        """INSERT INTO listings (
            snapshot_id, metro_code, unit_number, listing_date, available_date,
            rent, bedrooms, bathrooms, unit_size, year_built,
            address_line1, city, state, postal_code, county,
            lat, lon, is_available, is_reserved, is_tourable,
            is_pending_rfta, has_promotion, price_drop, discount,
            features, photo_count
        ) VALUES (
            :snapshot_id, :metro_code, :unit_number, :listing_date, :available_date,
            :rent, :bedrooms, :bathrooms, :unit_size, :year_built,
            :address_line1, :city, :state, :postal_code, :county,
            :lat, :lon, :is_available, :is_reserved, :is_tourable,
            :is_pending_rfta, :has_promotion, :price_drop, :discount,
            :features, :photo_count
        )""",
        [{"snapshot_id": snapshot_id, **row} for row in rows],
    )


def insert_markets_batch(
    conn: sqlite3.Connection, snapshot_id: int, rows: list[dict[str, Any]]
) -> None:
    """Batch-insert multiple market rows for a snapshot."""
    conn.executemany(
        """INSERT INTO markets (
            snapshot_id, metro_code, name, state_name, state_abbr,
            description, image_url, image_alt_text, total, list_total,
            lat, lon
        ) VALUES (
            :snapshot_id, :metro_code, :name, :state_name, :state_abbr,
            :description, :image_url, :image_alt_text, :total, :list_total,
            :lat, :lon
        )""",
        [{"snapshot_id": snapshot_id, **row} for row in rows],
    )


# ── Query operations ─────────────────────────────────────────────────────────


def get_all_snapshots(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all snapshots, most recent first."""
    return conn.execute("SELECT * FROM snapshots ORDER BY fetched_at DESC").fetchall()


def get_latest_snapshot(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Return the most recent snapshot, or None."""
    return conn.execute("SELECT * FROM snapshots ORDER BY fetched_at DESC LIMIT 1").fetchone()  # type: ignore[no-any-return]


def get_snapshot_by_id(conn: sqlite3.Connection, snapshot_id: int) -> sqlite3.Row | None:
    """Return a snapshot by ID."""
    return conn.execute("SELECT * FROM snapshots WHERE id = ?", (snapshot_id,)).fetchone()  # type: ignore[no-any-return]


def get_listings_for_snapshot(conn: sqlite3.Connection, snapshot_id: int) -> list[sqlite3.Row]:
    """Return all listing rows for a snapshot."""
    return conn.execute(
        "SELECT * FROM listings WHERE snapshot_id = ? ORDER BY metro_code, unit_number",
        (snapshot_id,),
    ).fetchall()


def get_listings_map_for_snapshot(
    conn: sqlite3.Connection, snapshot_id: int
) -> dict[str, sqlite3.Row]:
    """Return listings indexed by unit_number for a snapshot."""
    rows = get_listings_for_snapshot(conn, snapshot_id)
    return {row["unit_number"]: row for row in rows}


def get_markets_for_snapshot(conn: sqlite3.Connection, snapshot_id: int) -> list[sqlite3.Row]:
    """Return all market rows for a snapshot."""
    return conn.execute(
        "SELECT * FROM markets WHERE snapshot_id = ? ORDER BY metro_code",
        (snapshot_id,),
    ).fetchall()


def get_unit_history(conn: sqlite3.Connection, unit_number: str) -> list[sqlite3.Row]:
    """Return all listing records for a unit across all snapshots."""
    return conn.execute(
        """SELECT l.*, s.fetched_at
           FROM listings l
           JOIN snapshots s ON l.snapshot_id = s.id
           WHERE l.unit_number = ?
           ORDER BY s.fetched_at""",
        (unit_number,),
    ).fetchall()


# ── Diff operations ──────────────────────────────────────────────────────────


def insert_diff(
    conn: sqlite3.Connection,
    old_id: int,
    new_id: int,
    summary: dict[str, Any],
) -> int:
    """Insert a diff record and return its ID."""
    ts = datetime.now(UTC).isoformat()
    cursor = conn.execute(
        """INSERT INTO diffs
               (snapshot_old_id, snapshot_new_id, computed_at, summary,
                total_added, total_removed, total_modified,
                rent_increases, rent_decreases, avg_rent_change)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            old_id,
            new_id,
            ts,
            json.dumps(summary),
            summary.get("total_added", 0),
            summary.get("total_removed", 0),
            summary.get("total_modified", 0),
            summary.get("rent_increases", 0),
            summary.get("rent_decreases", 0),
            summary.get("avg_rent_change", 0.0),
        ),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into diffs returned no lastrowid — database may be corrupt.")
    return row_id


def insert_diff_changes(
    conn: sqlite3.Connection,
    diff_id: int,
    changes: list[dict[str, Any]],
) -> None:
    """Batch-insert diff change records."""
    conn.executemany(
        """INSERT INTO diff_changes (diff_id, unit_number, change_type, field, old_value, new_value)
           VALUES (:diff_id, :unit_number, :change_type, :field, :old_value, :new_value)""",
        [{"diff_id": diff_id, **c} for c in changes],
    )


def get_diff_changes(conn: sqlite3.Connection, diff_id: int) -> list[sqlite3.Row]:
    """Return all changes for a diff."""
    return conn.execute(
        "SELECT * FROM diff_changes WHERE diff_id = ? ORDER BY change_type, unit_number",
        (diff_id,),
    ).fetchall()


def get_latest_diff(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Return the most recent diff, or None."""
    return conn.execute("SELECT * FROM diffs ORDER BY computed_at DESC LIMIT 1").fetchone()  # type: ignore[no-any-return]


# ── Lifecycle operations ─────────────────────────────────────────────────────


def upsert_lifecycle(
    conn: sqlite3.Connection,
    snapshot_id: int,
    fetched_at: str,
) -> None:
    """Update listing_lifecycle based on which units appear in a snapshot.

    - Units present in the snapshot are marked 'active' with updated last_seen_at.
    - Units NOT present but previously 'active' are marked 'delisted'.
    """
    # Mark all currently-active units as delisted; those still present get re-activated below
    conn.execute(
        """UPDATE listing_lifecycle
           SET current_status = 'delisted'
           WHERE current_status = 'active'
             AND unit_number NOT IN (
                 SELECT unit_number FROM listings WHERE snapshot_id = ?
             )""",
        (snapshot_id,),
    )

    # Upsert units present in this snapshot
    conn.execute(
        """INSERT INTO listing_lifecycle
               (unit_number, first_seen_at, last_seen_at, first_rent, last_rent,
                current_status, total_snapshots)
           SELECT
               l.unit_number,
               :fetched_at,
               :fetched_at,
               l.rent,
               l.rent,
               CASE WHEN l.is_reserved THEN 'reserved' ELSE 'active' END,
               1
           FROM listings l
           WHERE l.snapshot_id = :snapshot_id
           ON CONFLICT(unit_number) DO UPDATE SET
               last_seen_at    = :fetched_at,
               last_rent       = excluded.last_rent,
               current_status  = excluded.current_status,
               total_snapshots = listing_lifecycle.total_snapshots + 1""",
        {"snapshot_id": snapshot_id, "fetched_at": fetched_at},
    )


def get_lifecycle(conn: sqlite3.Connection, unit_number: str) -> sqlite3.Row | None:
    """Return lifecycle data for a unit."""
    row = conn.execute(
        "SELECT * FROM listing_lifecycle WHERE unit_number = ?",
        (unit_number,),
    ).fetchone()
    return row  # type: ignore[no-any-return]


def get_lifecycle_summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Return counts of units by current_status."""
    rows = conn.execute(
        "SELECT current_status, COUNT(*) as cnt FROM listing_lifecycle GROUP BY current_status"
    ).fetchall()
    return {row["current_status"]: row["cnt"] for row in rows}


# ── Migration ────────────────────────────────────────────────────────────────


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Check whether a column exists on a table."""
    info = conn.execute(f"PRAGMA table_info({table})").fetchall()  # noqa: S608
    return any(row["name"] == column for row in info)


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    """Check whether a table exists."""
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return bool(row and row["cnt"] > 0)


def _migrate(conn: sqlite3.Connection) -> None:
    """Apply incremental migrations to an existing database."""
    # -- snapshots: add quality marker columns
    if not _column_exists(conn, "snapshots", "validation_errors"):
        logger.info("Migrating: adding validation_errors to snapshots")
        conn.execute(
            "ALTER TABLE snapshots ADD COLUMN validation_errors INTEGER NOT NULL DEFAULT 0"
        )

    if not _column_exists(conn, "snapshots", "is_partial"):
        logger.info("Migrating: adding is_partial to snapshots")
        conn.execute("ALTER TABLE snapshots ADD COLUMN is_partial BOOLEAN NOT NULL DEFAULT FALSE")

    # -- diffs: add denormalized summary columns
    for col, col_type, default in [
        ("total_added", "INTEGER", "0"),
        ("total_removed", "INTEGER", "0"),
        ("total_modified", "INTEGER", "0"),
        ("rent_increases", "INTEGER", "0"),
        ("rent_decreases", "INTEGER", "0"),
        ("avg_rent_change", "REAL", "0.0"),
    ]:
        if not _column_exists(conn, "diffs", col):
            logger.info("Migrating: adding %s to diffs", col)
            conn.execute(
                f"ALTER TABLE diffs ADD COLUMN {col} {col_type} NOT NULL DEFAULT {default}"
            )

    # Backfill denormalized columns from JSON summary
    conn.execute(
        """UPDATE diffs SET
               total_added     = COALESCE(json_extract(summary, '$.total_added'), 0),
               total_removed   = COALESCE(json_extract(summary, '$.total_removed'), 0),
               total_modified  = COALESCE(json_extract(summary, '$.total_modified'), 0),
               rent_increases  = COALESCE(json_extract(summary, '$.rent_increases'), 0),
               rent_decreases  = COALESCE(json_extract(summary, '$.rent_decreases'), 0),
               avg_rent_change = COALESCE(json_extract(summary, '$.avg_rent_change'), 0.0)
           WHERE total_added = 0
             AND total_removed = 0
             AND json_extract(summary, '$.total_added') IS NOT NULL
             AND (
                 json_extract(summary, '$.total_added') != 0
                 OR json_extract(summary, '$.total_removed') != 0
                 OR json_extract(summary, '$.total_modified') != 0
             )"""
    )

    # -- listings: drop raw_json column if it exists
    if _column_exists(conn, "listings", "raw_json"):
        logger.info("Migrating: dropping raw_json column from listings")
        conn.execute("ALTER TABLE listings DROP COLUMN raw_json")

    # -- listing_lifecycle: backfill from existing data if table is empty
    if _table_exists(conn, "listing_lifecycle"):
        count = conn.execute("SELECT COUNT(*) FROM listing_lifecycle").fetchone()[0]
        if count == 0:
            existing_snaps = conn.execute(
                "SELECT COUNT(*) FROM snapshots"
            ).fetchone()[0]
            if existing_snaps > 0:
                logger.info(
                    "Migrating: backfilling listing_lifecycle from %d snapshots", existing_snaps
                )
                conn.execute(
                    """INSERT OR IGNORE INTO listing_lifecycle
                           (unit_number, first_seen_at, last_seen_at,
                            first_rent, last_rent, current_status, total_snapshots)
                       SELECT
                           l.unit_number,
                           MIN(s.fetched_at),
                           MAX(s.fetched_at),
                           (
                               SELECT l2.rent FROM listings l2
                               JOIN snapshots s2 ON l2.snapshot_id = s2.id
                               WHERE l2.unit_number = l.unit_number
                               ORDER BY s2.fetched_at ASC LIMIT 1
                           ),
                           (
                               SELECT l3.rent FROM listings l3
                               JOIN snapshots s3 ON l3.snapshot_id = s3.id
                               WHERE l3.unit_number = l.unit_number
                               ORDER BY s3.fetched_at DESC LIMIT 1
                           ),
                           CASE
                               WHEN l.unit_number IN (
                                   SELECT unit_number FROM listings
                                   WHERE snapshot_id = (
                            SELECT id FROM snapshots ORDER BY fetched_at DESC LIMIT 1
                        )
                               ) THEN 'active'
                               ELSE 'delisted'
                           END,
                           COUNT(DISTINCT l.snapshot_id)
                       FROM listings l
                       JOIN snapshots s ON l.snapshot_id = s.id
                       GROUP BY l.unit_number"""
                )
