# SFR Listings Database Schema

This document provides a detailed overview of the SQLite database (`data/sfr.db`) used to track Single Family Rental (SFR) listings and their changes over time.

## Overview

The database stores point-in-time snapshots of listings, computes differences between snapshots to track market changes, and maintains a lifecycle history for individual rental units.

| Table Name | Description | Row Count* |
| :--- | :--- | :--- |
| `snapshots` | Metadata for each API fetch or JSON import. | 40 |
| `listings` | Flattened property data from each snapshot. | 20,910 |
| `diffs` | Summary of changes between two snapshots. | 39 |
| `diff_changes` | Granular field-level changes for modified listings. | 4,803 |
| `markets` | Metro-level statistics per snapshot. | 1,554 |
| `listing_lifecycle` | Aggregate history for a single unit across all snapshots. | 622 |
| `zip_comps` | External benchmark data for average rent by zipcode. | 892 |

*\*Row counts as of April 14, 2026.*

---

## Detailed Schema

### `snapshots`
Stores metadata about each ingestion event.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY | Unique ID for the snapshot. |
| `fetched_at` | TEXT | NOT NULL | ISO 8601 timestamp of when data was fetched. |
| `file_path` | TEXT | NOT NULL | Path to the source JSON file. |
| `total_listings` | INTEGER | | Count of listings in this snapshot. |
| `total_metros` | INTEGER | | Count of metros covered. |
| `validation_errors`| INTEGER | DEFAULT 0 | Number of Pydantic validation failures. |
| `is_partial` | BOOLEAN | DEFAULT FALSE | Whether the fetch was incomplete. |

### `listings`
The primary table storing property details. Each row represents a property in a specific snapshot.

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY. |
| `snapshot_id` | INTEGER | REFERENCES `snapshots(id)`. |
| `unit_number` | TEXT | Unique identifier for the property unit. |
| `rent` | REAL | Current monthly rent. |
| `bedrooms` | INTEGER | Number of bedrooms. |
| `bathrooms` | REAL | Number of bathrooms. |
| `unit_size` | INTEGER | Square footage. |
| `address_line1` | TEXT | Street address. |
| `city` | TEXT | |
| `state` | TEXT | |
| `postal_code` | TEXT | |
| `is_available` | BOOLEAN | |
| `price_drop` | REAL | Change in rent since previous snapshot (in context of fetch). |

*(Note: There are 50+ columns in total including features like `has_ac`, `allow_dogs`, `photo_count`, etc.)*

### `diffs`
Summarizes the delta between two snapshots.

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY. |
| `snapshot_old_id` | INTEGER | Comparison base snapshot. |
| `snapshot_new_id` | INTEGER | Target snapshot. |
| `computed_at` | TEXT | Timestamp of diff computation. |
| `total_added` | INTEGER | Count of new listings. |
| `total_removed` | INTEGER | Count of listings no longer appearing. |
| `total_modified` | INTEGER | Count of listings with field-level changes. |
| `avg_rent_change` | REAL | Average dollar change in rent across updated listings. |

### `diff_changes`
Detailed log of every field change captured in a `diff`.

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY. |
| `diff_id` | INTEGER | REFERENCES `diffs(id)`. |
| `unit_number` | TEXT | Unit that was modified. |
| `change_type` | TEXT | Type of change (e.g., 'modified'). |
| `field` | TEXT | The specific field name (e.g., 'rent'). |
| `old_value` | TEXT | |
| `new_value` | TEXT | |

### `listing_lifecycle`
Aggregated view of property history.

| Column | Type | Description |
| :--- | :--- | :--- |
| `unit_number` | TEXT | PRIMARY KEY. |
| `first_seen_at` | TEXT | Timestamp of first appearance. |
| `last_seen_at` | TEXT | Timestamp of most recent appearance. |
| `first_rent` | REAL | |
| `last_rent` | REAL | |
| `current_status` | TEXT | 'active' or 'removed'. |
| `total_snapshots` | INTEGER | Total number of snapshots this unit has appeared in. |

### `zip_comps`
External reference data for rent benchmarks.

| Column | Type | Description |
| :--- | :--- | :--- |
| `zip_code` | TEXT | |
| `bedrooms` | INTEGER | |
| `average_rent` | INTEGER | |

---

## Views

### `market_trends`
Joins `markets`, `snapshots`, and `listings` to provide time-series trends by metro area.

**Columns:**
- `metro_code`, `name`: Metro identification.
- `fetched_at`: Time of snapshot.
- `listed_total`: Reported total from API.
- `ingested_listings`: Count of listings actually saved to database.
- `avg_rent`, `min_rent`, `max_rent`: Aggregate rent stats for that metro at that time.

---

## Indices
- `idx_listings_snapshot`: On `listings(snapshot_id)`
- `idx_listings_unit`: On `listings(unit_number)`
- `idx_diff_changes_diff`: On `diff_changes(diff_id)`
- `idx_markets_snapshot`: On `markets(snapshot_id)`
