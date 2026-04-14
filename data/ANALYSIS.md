# SFR Portfolio Analysis

> Analysis blueprint for the `sfr.db` database. Each section describes a view, the questions it answers, the SQL/logic that produces it, and the recommended visualization. Designed to be implemented cell-by-cell in a marimo notebook.

*Data window: April 7 – 14, 2026 · 40 snapshots · 622 unique units · 39 metros · 18 states*

---

## Table of Contents

1. [Portfolio Snapshot KPIs](#1-portfolio-snapshot-kpis)
2. [Geographic Concentration](#2-geographic-concentration)
3. [Rent Distribution & Segmentation](#3-rent-distribution--segmentation)
4. [Market Comps — Rent vs. Benchmark](#4-market-comps--rent-vs-benchmark)
5. [Snapshot Coverage Timeline](#5-snapshot-coverage-timeline)
6. [Change Intelligence](#6-change-intelligence)
7. [Rent Stability & Price Movement](#7-rent-stability--price-movement)
8. [Turn Pipeline & Scheduling](#8-turn-pipeline--scheduling)
9. [Marketing Lead Time](#9-marketing-lead-time)
10. [Listing Lifecycle & Churn](#10-listing-lifecycle--churn)
11. [Unit Deep-Dive](#11-unit-deep-dive)
12. [Amenity & Feature Profile](#12-amenity--feature-profile)
13. [Data Quality Checks](#13-data-quality-checks)

---

## 1. Portfolio Snapshot KPIs

**Purpose:** At-a-glance health metrics for the selected snapshot.

**Filters:** Snapshot selector (slider), metro multi-select, bedroom multi-select, "renovated only" toggle.

### Metrics (stat cards)

| Metric | Source | Latest Value |
| :--- | :--- | :--- |
| Active Listings | `COUNT(*)` from `listings` for selected snapshot | 512 |
| Delisted Units (all-time) | `listing_lifecycle WHERE current_status = 'delisted'` | 110 |
| Metros Covered | `COUNT(DISTINCT metro_code)` | 39 |
| States Covered | `COUNT(DISTINCT state)` | 18 |
| Unique Zip Codes | `COUNT(DISTINCT postal_code)` | 279 |
| Avg Rent | `AVG(rent)` | $1,286 |
| Tourable Units | `SUM(is_tourable)` | 146 (28.5%) |
| With Price Drop | `SUM(price_drop != 0)` | 149 (29.1%) |

### SQL

```sql
SELECT
  COUNT(*)                                              AS active_listings,
  COUNT(DISTINCT metro_code)                            AS metros,
  COUNT(DISTINCT state)                                 AS states,
  COUNT(DISTINCT postal_code)                           AS zip_codes,
  ROUND(AVG(rent), 0)                                   AS avg_rent,
  SUM(CASE WHEN is_tourable THEN 1 ELSE 0 END)          AS tourable,
  SUM(CASE WHEN price_drop IS NOT NULL AND price_drop != 0 THEN 1 ELSE 0 END) AS with_price_drop
FROM listings
WHERE snapshot_id = :selected_snapshot;
```

### Visualization
Horizontal row of `mo.stat()` cards. Consider conditional formatting (red/green delta) once historical comparison is available.

---

## 2. Geographic Concentration

**Purpose:** Understand portfolio density by state and metro. Identify geographic risk (over-concentration) and opportunity (under-represented markets).

### 2a. State-Level Summary

| State | Listings | Metros | Avg Rent |
| :--- | ---: | ---: | ---: |
| GA | 96 | 4 | $1,144 |
| OH | 78 | 7 | $1,318 |
| SC | 61 | 5 | $1,411 |
| MO | 46 | 2 | $1,320 |
| IN | 36 | 3 | $1,317 |
| PA | 32 | 2 | $1,420 |
| AL | 31 | 3 | $1,077 |
| KY | 27 | 3 | $1,236 |
| IL | 24 | 3 | $1,177 |
| OK | 14 | 2 | $1,232 |
| MS | 12 | 1 | $1,198 |
| WI | 11 | 1 | $1,498 |
| NC | 11 | 4 | $1,380 |
| NY | 9 | 2 | $1,725 |
| AR | 9 | 1 | $1,208 |
| MI | 8 | 1 | $1,382 |
| NE | 4 | 1 | $1,510 |
| KS | 3 | 1 | $1,399 |

**Insight:** Georgia alone holds ~19% of the portfolio—the largest single-state concentration. New York commands the highest rents ($1,725 avg) but has only 9 listings.

### 2b. Top 15 Metros

```sql
SELECT metro_code, state,
  COUNT(*) AS listings,
  ROUND(AVG(rent), 0) AS avg_rent
FROM listings
WHERE snapshot_id = :snap
GROUP BY metro_code
ORDER BY listings DESC
LIMIT 15;
```

| Metro | State | Listings | Avg Rent |
| :--- | :--- | ---: | ---: |
| csg | GA | 52 | $1,094 |
| mcn | GA | 38 | $1,155 |
| stl | MO | 34 | $1,322 |
| cae | SC | 33 | $1,506 |
| sdf | KY | 31 | $1,274 |
| pit | PA | 24 | $1,392 |
| luk | OH | 23 | $1,454 |
| bhm | AL | 23 | $1,060 |
| mci | MO | 20 | $1,350 |
| gsp | SC | 19 | $1,303 |
| pia | IL | 17 | $1,093 |
| ind | IN | 16 | $1,352 |
| day | OH | 16 | $1,258 |
| ags | SC | 14 | $1,318 |
| sbn | IN | 13 | $1,191 |

### Visualization
- **Horizontal bar chart** of Top 15 metros, colored by state.
- **Choropleth or bubble map** using `lat`/`lon` from `markets` table (future enhancement).

---

## 3. Rent Distribution & Segmentation

**Purpose:** Profile the rent landscape across bedrooms, unit size, and renovation status.

### 3a. Bedroom Mix

| Bedrooms | Count | Avg Rent |
| :--- | ---: | ---: |
| 1 BR | 1 | $1,197 |
| 2 BR | 117 | $1,144 |
| 3 BR | 324 | $1,291 |
| 4 BR | 68 | $1,488 |
| 5 BR | 2 | $1,810 |

**Insight:** 3 BR dominates (63% of portfolio). The bedroom-to-rent curve is roughly linear at ~$150/bedroom above the 2 BR baseline.

### 3b. Rent Range

| Stat | Value |
| :--- | ---: |
| Min | $747 |
| Max | $2,375 |
| Average | $1,286 |
| Avg Sq Ft | 1,256 |
| $/sq ft (avg) | ~$1.02 |

### 3c. Renovation Premium

Compare `AVG(rent)` between `is_newly_renovated = 1` and `is_newly_renovated = 0`, grouped by bedroom count.

```sql
SELECT
  bedrooms,
  is_newly_renovated AS renovated,
  COUNT(*) AS count,
  ROUND(AVG(rent), 0) AS avg_rent,
  ROUND(AVG(unit_size), 0) AS avg_sqft
FROM listings
WHERE snapshot_id = :snap
  AND bedrooms IN (2, 3, 4)
GROUP BY bedrooms, is_newly_renovated;
```

### Visualization
- **Histogram** of rent distribution (30-bin, ~$50 intervals).
- **Grouped bar chart** comparing renovated vs non-renovated by bedroom count.
- **Scatter plot** of `rent` vs `unit_size` colored by `bedrooms`.

---

## 4. Market Comps — Rent vs. Benchmark

**Purpose:** Evaluate portfolio pricing relative to external market benchmarks from `zip_comps` (RentCast data).

### Coverage

| Metric | Value |
| :--- | ---: |
| Zip codes with comp data | 306 |
| Listing zip codes (latest) | 279 |
| Matched zip codes | 273 (97.8% coverage) |

### Aggregate Position

| Metric | Value |
| :--- | ---: |
| Total matched zip+bedroom combos | 346 |
| Above market | 98 (28.3%) |
| At or below market | 248 (71.7%) |
| Average premium/discount | −$145 |

**Insight:** The portfolio is priced **below market** on average by $145/mo. Nearly 72% of zip+bedroom combinations are at or below comp benchmarks. This suggests a value-oriented positioning or institutional below-market pricing strategy.

### Top Premiums (above market)

```sql
SELECT
  l.postal_code, l.bedrooms,
  ROUND(AVG(l.rent), 0) AS portfolio_avg,
  zc.average_rent AS comp_avg,
  ROUND(AVG(l.rent) - zc.average_rent, 0) AS premium
FROM listings l
JOIN zip_comps zc
  ON l.postal_code = zc.zip_code AND l.bedrooms = zc.bedrooms
WHERE l.snapshot_id = :snap
GROUP BY l.postal_code, l.bedrooms
ORDER BY premium DESC
LIMIT 10;
```

### Largest Discounts (below market)

Same query, `ORDER BY premium ASC`.

**Notable outlier:** Zip 40213 (KY) 4BR at $1,597 vs comp $3,169 — a $1,572 discount. Validate whether the comp data is anomalous or if this represents genuine below-market positioning.

### Visualization
- **Diverging bar chart**: premium/discount per zip+bedroom combo, sorted by magnitude.
- **Histogram** of premium distribution with 0-line reference.
- **Table** with conditional formatting (green = above, red = below).

---

## 5. Snapshot Coverage Timeline

**Purpose:** Track ingestion cadence and listing count stability over time.

### Trend

```sql
SELECT s.id, s.fetched_at, s.total_listings,
  (SELECT COUNT(*) FROM listings l WHERE l.snapshot_id = s.id) AS actual_listings
FROM snapshots s
ORDER BY s.fetched_at;
```

**Key observations:**
- Range: 505 – 555 listings per snapshot.
- Slight uptrend from Apr 7 (513) through Apr 10 (555), then a contraction to 510–512 by Apr 13–14.
- Snapshot cadence is irregular (sometimes hourly, sometimes daily gaps).

### Visualization
- **Line chart** with points: `fetched_at` × `actual_listings`.
- Mark snapshot gaps > 12 hours with vertical bands.

---

## 6. Change Intelligence

**Purpose:** Understand what is actually changing across snapshots. The diff engine captures every field-level modification between consecutive snapshots.

### Field Change Frequency

| Field | Changes | % of All |
| :--- | ---: | ---: |
| `listing_date` | 3,066 | 68.1% |
| `available_date` | 1,189 | 26.4% |
| `rent` | 110 | 2.4% |
| `price_drop` | 78 | 1.7% |
| `is_tourable` | 56 | 1.2% |
| `turn_eta` | 5 | 0.1% |
| `is_newly_renovated` | 2 | <0.1% |

**Key insight:** Rent barely moves — date fields dominate. This portfolio manages **availability timing**, not price. `listing_date` and `available_date` together account for 94.5% of all field changes.

### Most Volatile Units

```sql
SELECT
  dc.unit_number,
  COUNT(DISTINCT dc.diff_id) AS diffs_appeared_in
FROM diff_changes dc
WHERE dc.change_type = 'modified'
GROUP BY dc.unit_number
ORDER BY diffs_appeared_in DESC
LIMIT 20;
```

### Visualization
- **Horizontal bar chart** of field change frequency.
- **Bar chart** of top 20 most volatile units.
- Interactive: click a volatile unit to drill down into Section 11.

---

## 7. Rent Stability & Price Movement

**Purpose:** Deep-dive into the 2.4% of changes that involve rent.

### Summary

| Metric | Value |
| :--- | ---: |
| Total rent changes | 110 |
| Avg change (Δ) | −$63 |
| Largest decrease | −$300 |
| Largest increase | +$100 |
| Rent changes as % of all modifications | 2.4% |

**Insight:** Rent adjustments are overwhelmingly downward (avg −$63). The portfolio strategy favors price reductions to reduce vacancy over upward repricing.

### SQL

```sql
SELECT
  unit_number, computed_at,
  old_value, new_value,
  CAST(new_value AS REAL) - CAST(old_value AS REAL) AS delta
FROM diff_changes dc
JOIN diffs d ON dc.diff_id = d.id
WHERE dc.field = 'rent' AND dc.change_type = 'modified'
ORDER BY dc.computed_at;
```

### Visualization
- **Table** of every rent change: Unit, Old Rent, New Rent, Δ, Changed At.
- **Strip/beeswarm plot** of rent deltas with 0-line.
- **Time series** if enough data accumulates.

---

## 8. Turn Pipeline & Scheduling

**Purpose:** Track the property "turn" pipeline — units undergoing renovation/preparation with an expected completion date (`turn_eta`).

### 8a. Pipeline Buckets

Categorize units with `turn_eta` into Past-Due, This Month, and Future:

```sql
-- Applied in Python with pd.Timestamp comparisons
-- Past-Due:   turn_eta < today
-- This Month: today <= turn_eta <= month_end
-- Future:     turn_eta > month_end
```

### 8b. Overdue ETA Analysis

Units still actively listed despite a `turn_eta` in the past. Bucketed into aging bands:

| Bucket | Description |
| :--- | :--- |
| 1–14 days | Recently passed |
| 15–30 days | Moderately overdue |
| 31–60 days | Significantly overdue |
| 60+ days | Severely overdue |

**Operational question:** Do overdue ETAs represent actual construction delays, or stale metadata that was never cleaned up post-turn?

### 8c. ETA Revisions

Track when `turn_eta` values change via `diff_changes`:

```sql
SELECT
  unit_number, old_value, new_value,
  JULIANDAY(new_value) - JULIANDAY(old_value) AS shift_days,
  computed_at
FROM diff_changes dc
JOIN diffs d ON dc.diff_id = d.id
WHERE dc.field = 'turn_eta';
```

5 observed revisions, 4 of 5 were pull-ins (turns finished earlier than expected).

### Visualization
- **Stat cards** for past-due / this month / future pipeline counts.
- **Bar chart** of pipeline by month, color-coded by status.
- **Histogram** of overdue aging buckets.
- **Table** of ETA revisions with shift direction.

---

## 9. Marketing Lead Time

**Purpose:** How far ahead of turn completion are units listed for rent?

### Metric

```
days_lead = turn_eta − listing_date
```

Positive values mean the unit was listed *before* the turn completes (pre-marketing). Negative values mean the listing appeared *after* turn completion.

### Buckets

| Bucket | Interpretation |
| :--- | :--- |
| < −30 days | Listed very late after turn |
| −30 to −14 | Moderately late |
| −14 to 0 | Shortly after turn |
| 0 to 14 | Just before turn |
| 15 to 30 | Ahead of schedule |
| 31 to 60 | Aggressively pre-marketed |
| 61 to 90 | Very early marketing |
| 90+ | Earliest pre-marketing |

Check whether `available_date == turn_eta` (turn completion triggers availability).

### Visualization
- **Histogram** of lead-time distribution.
- **Stat card** for average lead time and % with same-day availability.

---

## 10. Listing Lifecycle & Churn

**Purpose:** Understand unit-level history: how long units stay listed, turnover rates, and exit patterns.

### Status Distribution

| Status | Count |
| :--- | ---: |
| Active | 512 |
| Delisted | 110 |

### Churn metric

```
churn_rate = delisted / (active + delisted) = 110 / 622 = 17.7%
```

### Delisted Exit Analysis

For units that exited the market: did they leave before or after their `turn_eta`?

```sql
-- Last-known listing row per delisted unit
SELECT
  ll.unit_number,
  l.turn_eta,
  ll.last_seen_at,
  JULIANDAY(l.turn_eta) - JULIANDAY(ll.last_seen_at) AS days_eta_vs_delist
FROM listing_lifecycle ll
JOIN listings l ON l.unit_number = ll.unit_number
  AND l.snapshot_id = (
    SELECT MAX(l2.snapshot_id) FROM listings l2
    WHERE l2.unit_number = ll.unit_number
  )
WHERE ll.current_status = 'delisted'
  AND l.turn_eta IS NOT NULL;
```

Two exit modes:
1. **Overdue at exit** (turn_eta < last_seen_at) — supply-side friction, turns running long.
2. **Future ETA at exit** (turn_eta ≥ last_seen_at) — demand-driven fast exits, rented before turn was complete.

### Rent Drift

```sql
SELECT
  unit_number,
  first_rent,
  last_rent,
  last_rent - first_rent AS rent_drift,
  total_snapshots
FROM listing_lifecycle
WHERE first_rent != last_rent
ORDER BY rent_drift ASC;
```

### Visualization
- **Strip plot** of `days_eta_vs_delist` with 0-line divider.
- **Table** of delisted units with exit timing.
- **Histogram** of `total_snapshots` per unit (time-on-market proxy).
- **Scatter** of `first_rent` vs `last_rent` with identity line.

---

## 11. Unit Deep-Dive

**Purpose:** Single-unit drill-down showing full snapshot history and change timeline.

### Inputs
- Unit number (text input or click-through from volatile units table).

### Panels

#### Snapshot History Table

```sql
SELECT l.snapshot_id, s.fetched_at, l.rent, l.available_date,
  l.turn_eta, l.is_available, l.is_tourable, l.is_newly_renovated, l.metro_code
FROM listings l
JOIN snapshots s ON l.snapshot_id = s.id
WHERE l.unit_number = :unit
ORDER BY s.fetched_at DESC;
```

#### Change Timeline

```sql
SELECT field, computed_at, old_value, new_value
FROM diff_changes dc
JOIN diffs d ON dc.diff_id = d.id
WHERE dc.unit_number = :unit AND dc.change_type = 'modified'
ORDER BY computed_at;
```

#### Similar Units

The `similar` column in `listings` contains a JSON array of related unit numbers. Resolve these to current-snapshot data.

### Visualization
- **Table** of snapshot history.
- **Point timeline** chart: `computed_at` × `field`, colored by field.
- **Table** of similar units with rent comparison.

---

## 12. Amenity & Feature Profile

**Purpose:** Profile the physical and policy characteristics of the portfolio.

### Boolean Feature Penetration

```sql
SELECT
  SUM(has_ac) AS with_ac,
  SUM(dishwasher) AS with_dishwasher,
  SUM(laundry_hookups) AS with_laundry,
  SUM(refrigerator) AS with_fridge,
  SUM(allow_cats) AS allow_cats,
  SUM(allow_dogs) AS allow_dogs,
  SUM(is_newly_renovated) AS renovated,
  SUM(is_showable) AS showable,
  SUM(is_accepting_application) AS accepting_apps,
  SUM(syndicate_to_zillow) AS on_zillow,
  SUM(syndicate_to_aapm) AS on_aapm,
  COUNT(*) AS total
FROM listings
WHERE snapshot_id = :snap;
```

### Garage Profile

```sql
SELECT garage_type, COUNT(*) AS count
FROM listings
WHERE snapshot_id = :snap
GROUP BY garage_type
ORDER BY count DESC;
```

### Pet Policy vs Rent

```sql
SELECT
  CASE
    WHEN allow_dogs AND allow_cats THEN 'Both'
    WHEN allow_dogs THEN 'Dogs Only'
    WHEN allow_cats THEN 'Cats Only'
    ELSE 'No Pets'
  END AS pet_policy,
  COUNT(*) AS count,
  ROUND(AVG(rent), 0) AS avg_rent
FROM listings
WHERE snapshot_id = :snap
GROUP BY pet_policy;
```

### Visualization
- **Horizontal bar chart** of feature penetration rates (% of portfolio).
- **Grouped bar chart** of pet policy vs avg rent.

---

## 13. Data Quality Checks

**Purpose:** Validate data integrity and flag anomalies before relying on analytical outputs.

### Checks

| Check | SQL/Logic | Red Flag |
| :--- | :--- | :--- |
| Missing rent | `WHERE rent IS NULL` | Should be 0 |
| Zero rent | `WHERE rent = 0` | Likely data issue |
| Missing coordinates | `WHERE lat IS NULL OR lon IS NULL` | Breaks geo views |
| Snapshot integrity | `snapshots.total_listings` vs `COUNT(listings)` | Mismatch indicates partial fetch |
| Duplicate units in snapshot | `GROUP BY snapshot_id, unit_number HAVING COUNT(*) > 1` | Should be 0 |
| `is_partial` snapshots | `WHERE is_partial = TRUE` | Exclude from trend analysis |
| `validation_errors > 0` | `WHERE validation_errors > 0` | Pydantic failures during ingestion |
| Orphan lifecycle entries | `listing_lifecycle` units not in any snapshot | Should be 0 |
| Extreme rents | `WHERE rent < 500 OR rent > 5000` | Outlier check |
| Future `listing_date` | `WHERE listing_date > date('now')` | Possible data error |

### SQL Example

```sql
-- Duplicate check
SELECT snapshot_id, unit_number, COUNT(*) AS dupes
FROM listings
GROUP BY snapshot_id, unit_number
HAVING dupes > 1;

-- Snapshot integrity check
SELECT s.id, s.total_listings,
  (SELECT COUNT(*) FROM listings l WHERE l.snapshot_id = s.id) AS actual,
  s.total_listings - (SELECT COUNT(*) FROM listings l WHERE l.snapshot_id = s.id) AS delta
FROM snapshots s
WHERE delta != 0;
```

### Visualization
- **Summary table** with pass/fail status per check.
- Flag any failing checks with `mo.callout()`.

---

## Appendix: Key SQL Patterns

### Selecting a Filtered Snapshot

```sql
-- Base pattern used by most sections
SELECT l.*, s.fetched_at
FROM listings l
JOIN snapshots s ON l.snapshot_id = s.id
WHERE l.snapshot_id = :snap
  AND (:metro IS NULL OR l.metro_code IN (:metro_list))
  AND (:beds IS NULL OR l.bedrooms IN (:bed_list))
  AND (:renovated_only = FALSE OR l.is_newly_renovated = 1);
```

### Market Trends View

```sql
-- Pre-built view joining markets + snapshots + listings
SELECT * FROM market_trends
WHERE metro_code = :metro
ORDER BY fetched_at;
```

### Cross-Snapshot Comparison

```sql
-- Compare two snapshots side by side
SELECT
  old.unit_number,
  old.rent AS old_rent,
  new.rent AS new_rent,
  new.rent - old.rent AS rent_delta
FROM listings old
JOIN listings new
  ON old.unit_number = new.unit_number
WHERE old.snapshot_id = :old_snap
  AND new.snapshot_id = :new_snap
  AND old.rent != new.rent;
```
