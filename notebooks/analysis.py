import marimo

__generated_with = "0.23.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import pandas as pd
    import sqlite3
    import altair as alt
    from pathlib import Path
    import json

    return Path, alt, mo, pd, sqlite3


@app.cell(hide_code=True)
def _(Path, pd, sqlite3):
    DB_PATH = Path("data/sfr.db")


    def query(sql, params=()):
        with sqlite3.connect(DB_PATH) as conn:
            return pd.read_sql_query(sql, conn, params=params)

    return (query,)


@app.cell(hide_code=True)
def _(query):
    snapshots_df = query("""
        SELECT id, fetched_at, total_listings, is_partial
        FROM snapshots
        ORDER BY fetched_at
    """)
    return (snapshots_df,)


@app.cell(hide_code=True)
def _(mo, query, snapshots_df):
    # Snapshot selector — keys are display labels, values are snapshot IDs
    snap_opts = {
        row["fetched_at"][:16]: int(row["id"])
        for _, row in snapshots_df.iterrows()
    }
    snap_keys = list(snap_opts.keys())
    snapshot_select = mo.ui.dropdown(
        options=snap_keys,
        value=snap_keys[-1],
        label="Snapshot",
    )

    # Metro filter
    metros_all = query(
        "SELECT DISTINCT metro_code FROM listings ORDER BY metro_code"
    )["metro_code"].tolist()
    metro_select = mo.ui.multiselect(options=metros_all, label="Metro filter")

    # Bedroom filter
    bedroom_select = mo.ui.multiselect(options=[1, 2, 3, 4, 5], label="Bedrooms")

    # Renovated toggle
    renovated_toggle = mo.ui.switch(label="Renovated only")

    mo.vstack(
        [
            mo.md("## Global Filters"),
            mo.hstack(
                [snapshot_select, metro_select, bedroom_select, renovated_toggle],
                gap="1rem",
            ),
        ]
    )
    return snap_opts, snapshot_select


@app.cell(hide_code=True)
def _(snap_opts, snapshot_select):
    selected_snap = snap_opts[snapshot_select.value]
    return (selected_snap,)


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 1  Portfolio Snapshot KPIs
    """)
    return


@app.cell(hide_code=True)
def _(mo, query, selected_snap):
    _kpi = query(
        """
        SELECT
            COUNT(*) AS active_listings,
            COUNT(DISTINCT metro_code) AS metros,
            COUNT(DISTINCT state) AS states,
            COUNT(DISTINCT postal_code) AS zip_codes,
            ROUND(AVG(rent), 0) AS avg_rent,
            SUM(CASE WHEN is_tourable THEN 1 ELSE 0 END) AS tourable,
            SUM(CASE WHEN price_drop IS NOT NULL AND price_drop != 0 THEN 1 ELSE 0 END) AS with_price_drop
        FROM listings
        WHERE snapshot_id = ?
    """,
        (selected_snap,),
    ).iloc[0]

    _lc = query("""
        SELECT COUNT(*) AS delisted FROM listing_lifecycle WHERE current_status = 'delisted'
    """).iloc[0]["delisted"]

    mo.hstack(
        [
            mo.stat(
                label="Active Listings", value=f"{int(_kpi['active_listings']):,}"
            ),
            mo.stat(label="Delisted (all-time)", value=f"{int(_lc):,}"),
            mo.stat(label="Metros Covered", value=str(int(_kpi["metros"]))),
            mo.stat(label="States Covered", value=str(int(_kpi["states"]))),
            mo.stat(label="Zip Codes", value=str(int(_kpi["zip_codes"]))),
            mo.stat(label="Avg Rent", value=f"${int(_kpi['avg_rent']):,}"),
            mo.stat(label="Tourable Units", value=f"{int(_kpi['tourable']):,}"),
            mo.stat(
                label="With Price Drop", value=f"{int(_kpi['with_price_drop']):,}"
            ),
        ],
        gap="1rem",
        wrap=True,
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 2  Geographic Concentration
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, query, selected_snap):
    _state_df = query(
        """
        SELECT state,
            COUNT(*) AS listings,
            COUNT(DISTINCT metro_code) AS metros,
            ROUND(AVG(rent), 0) AS avg_rent
        FROM listings WHERE snapshot_id = ?
        GROUP BY state ORDER BY listings DESC
    """,
        (selected_snap,),
    )

    _chart_states = (
        alt.Chart(_state_df, title="Listings by State")
        .mark_bar()
        .encode(
            x=alt.X("listings:Q", title="Listings"),
            y=alt.Y("state:N", sort="-x", title="State"),
            tooltip=["state", "listings", "metros", "avg_rent"],
            color=alt.Color(
                "avg_rent:Q",
                scale=alt.Scale(scheme="blues"),
                legend=alt.Legend(title="Avg Rent"),
            ),
        )
        .properties(height=400)
    )

    mo.vstack([mo.md("### 2a  State-Level Summary"), _chart_states])
    return


@app.cell(hide_code=True)
def _(alt, mo, query, selected_snap):
    _metro_df = query(
        """
        SELECT metro_code, state,
            COUNT(*) AS listings,
            ROUND(AVG(rent), 0) AS avg_rent
        FROM listings WHERE snapshot_id = ?
        GROUP BY metro_code ORDER BY listings DESC LIMIT 15
    """,
        (selected_snap,),
    )

    _chart_metros = (
        alt.Chart(_metro_df, title="Top 15 Metros by Listing Count")
        .mark_bar()
        .encode(
            x=alt.X("listings:Q", title="Listings"),
            y=alt.Y("metro_code:N", sort="-x", title="Metro"),
            color=alt.Color("state:N", legend=alt.Legend(title="State")),
            tooltip=["metro_code", "state", "listings", "avg_rent"],
        )
        .properties(height=350)
    )

    mo.vstack([mo.md("### 2b  Top 15 Metros"), _chart_metros])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 3  Rent Distribution & Segmentation
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, query, selected_snap):
    _listings_df = query(
        """
        SELECT rent, CAST(bedrooms AS TEXT) AS bedrooms, unit_size
        FROM listings WHERE snapshot_id = ?
        ORDER BY rent
    """,
        (selected_snap,),
    )

    # 3a: Histogram of rent distribution
    _hist = (
        alt.Chart(_listings_df.dropna(subset=["rent"]), title="Rent Distribution")
        .mark_bar(opacity=0.8)
        .encode(
            x=alt.X("rent:Q", bin=alt.Bin(step=50), title="Rent ($)"),
            y=alt.Y("count():Q", title="# Listings"),
            tooltip=["count()"],
        )
        .properties(width=500, height=250)
    )

    # 3b: Bedroom mix
    _bed_df = query(
        """
        SELECT bedrooms,
            COUNT(*) AS count,
            ROUND(AVG(rent), 0) AS avg_rent
        FROM listings WHERE snapshot_id = ?
        GROUP BY bedrooms ORDER BY bedrooms
    """,
        (selected_snap,),
    )

    _bed_bar = (
        alt.Chart(_bed_df, title="Bedroom Mix")
        .mark_bar()
        .encode(
            x=alt.X("bedrooms:O", title="Bedrooms"),
            y=alt.Y("count:Q", title="# Listings"),
            color=alt.Color(
                "avg_rent:Q",
                scale=alt.Scale(scheme="viridis"),
                legend=alt.Legend(title="Avg Rent"),
            ),
            tooltip=["bedrooms", "count", "avg_rent"],
        )
        .properties(width=250, height=250)
    )

    # 3c: Renovation premium (2-4 BR only)
    _reno_df = query(
        """
        SELECT bedrooms, is_newly_renovated AS renovated,
            COUNT(*) AS count,
            ROUND(AVG(rent), 0) AS avg_rent,
            ROUND(COALESCE(AVG(unit_size), 0), 0) AS avg_sqft
        FROM listings WHERE snapshot_id = ? AND bedrooms IN (2,3,4)
          AND is_newly_renovated IS NOT NULL
        GROUP BY bedrooms, is_newly_renovated
    """,
        (selected_snap,),
    )

    if len(_reno_df) > 0:
        _reno_df["label"] = _reno_df["renovated"].map(
            {1: "Renovated", 0: "Standard"}
        )
        _reno_viz = (
            alt.Chart(
                _reno_df[["bedrooms", "label", "count", "avg_rent", "avg_sqft"]],
                title="Renovation Premium (2-4 BR)",
            )
            .mark_bar()
            .encode(
                x=alt.X("bedrooms:O", title="Bedrooms"),
                y=alt.Y(
                    "avg_rent:Q", title="Avg Rent ($)", scale=alt.Scale(zero=False)
                ),
                color=alt.Color("label:N", legend=alt.Legend(title="Type")),
                xOffset="label:N",
                tooltip=["bedrooms", "label", "count", "avg_rent", "avg_sqft"],
            )
            .properties(width=300, height=250)
        )
    else:
        _reno_viz = mo.md("*No renovation data for current filter*")

    # 3d: Scatter rent vs size (drop nulls, select only needed cols)
    _scatter_df = _listings_df.dropna(subset=["unit_size", "rent"])[
        ["rent", "bedrooms", "unit_size"]
    ].copy()

    _scatter = (
        alt.Chart(_scatter_df, title="Rent vs Unit Size")
        .mark_circle(opacity=0.4, size=30)
        .encode(
            x=alt.X("unit_size:Q", title="Sq Ft"),
            y=alt.Y("rent:Q", title="Rent ($)"),
            color=alt.Color("bedrooms:N", legend=alt.Legend(title="BR")),
            tooltip=["rent", "unit_size", "bedrooms"],
        )
        .properties(width=320, height=250)
    )

    mo.vstack(
        [
            _hist,
            mo.hstack([_bed_bar, _reno_viz, _scatter], gap="1rem"),
        ]
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 4  Market Comps — Rent vs Benchmark
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query, selected_snap):
    _comp_summary = query(
        """
        SELECT
            COUNT(*) AS total_combos,
            SUM(CASE WHEN premium > 0 THEN 1 ELSE 0 END) AS above_market,
            SUM(CASE WHEN premium <= 0 THEN 1 ELSE 0 END) AS at_or_below,
            ROUND(AVG(premium), 0) AS avg_premium
        FROM (
            SELECT
                l.postal_code, l.bedrooms,
                ROUND(AVG(l.rent) - zc.average_rent, 0) AS premium
            FROM listings l
            JOIN zip_comps zc ON l.postal_code = zc.zip_code AND l.bedrooms = zc.bedrooms
            WHERE l.snapshot_id = ?
            GROUP BY l.postal_code, l.bedrooms
        )
    """,
        (selected_snap,),
    ).iloc[0]

    _comp_detail = query(
        """
        SELECT
            l.postal_code, l.bedrooms, l.state,
            ROUND(AVG(l.rent), 0) AS portfolio_avg,
            zc.average_rent AS comp_avg,
            ROUND(AVG(l.rent) - zc.average_rent, 0) AS premium
        FROM listings l
        JOIN zip_comps zc ON l.postal_code = zc.zip_code AND l.bedrooms = zc.bedrooms
        WHERE l.snapshot_id = ?
        GROUP BY l.postal_code, l.bedrooms
        ORDER BY premium DESC
    """,
        (selected_snap,),
    )

    _pct_above = (
        (_comp_summary["above_market"] / _comp_summary["total_combos"] * 100)
        if _comp_summary["total_combos"]
        else 0
    )

    _kpi_row = mo.hstack(
        [
            mo.stat(
                label="Zip+BR Combos",
                value=str(int(_comp_summary["total_combos"])),
            ),
            mo.stat(
                label="Above Market",
                value=f"{int(_comp_summary['above_market'])} ({_pct_above:.1f}%)",
            ),
            mo.stat(
                label="Avg Premium/Discount",
                value=f"${int(_comp_summary['avg_premium']):+,}",
            ),
        ],
        gap="1rem",
    )

    # Diverging bar: top 20 premiums + bottom 20 discounts
    _top = _comp_detail.head(20)
    _bot = _comp_detail.tail(20)
    _div_df = pd.concat([_top, _bot]).drop_duplicates()
    _div_df["label"] = (
        _div_df["postal_code"].astype(str)
        + " "
        + _div_df["bedrooms"].astype(str)
        + "BR"
    )
    _div_df["color"] = _div_df["premium"].apply(
        lambda x: "above" if x > 0 else "below"
    )

    _div_chart = (
        alt.Chart(
            _div_df[["label", "premium", "color", "state"]],
            title="Premium / Discount vs Market (Top & Bottom 20)",
        )
        .mark_bar()
        .encode(
            x=alt.X("premium:Q", title="$/mo vs benchmark"),
            y=alt.Y("label:N", sort="-x", title=None),
            color=alt.Color(
                "color:N",
                scale=alt.Scale(
                    domain=["above", "below"], range=["#2ca02c", "#d62728"]
                ),
                legend=alt.Legend(title="Position"),
            ),
            tooltip=["label", "state", "premium"],
        )
        .properties(height=500)
    )

    mo.vstack([_kpi_row, _div_chart])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 5  Snapshot Coverage Timeline
    """)
    return


@app.cell(hide_code=True)
def _(alt, pd, query):
    _snap_trend = query("""
        SELECT s.id, s.fetched_at, s.total_listings, s.is_partial,
            (SELECT COUNT(*) FROM listings l WHERE l.snapshot_id = s.id) AS actual_listings
        FROM snapshots s
        ORDER BY s.fetched_at
    """)
    _snap_trend["fetched_at"] = pd.to_datetime(_snap_trend["fetched_at"])

    _line = (
        alt.Chart(
            _snap_trend[["fetched_at", "actual_listings", "is_partial"]],
            title="Listing Count per Snapshot",
        )
        .mark_line(point=True)
        .encode(
            x=alt.X("fetched_at:T", title="Date"),
            y=alt.Y(
                "actual_listings:Q", title="Listings", scale=alt.Scale(zero=False)
            ),
            color=alt.condition(
                alt.datum.is_partial, alt.value("orange"), alt.value("steelblue")
            ),
            tooltip=["fetched_at:T", "actual_listings", "is_partial"],
        )
        .properties(width=700, height=300)
    )
    _line
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 6  Change Intelligence
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, query):
    _field_changes = query("""
        SELECT dc.field, COUNT(*) AS changes
        FROM diff_changes dc
        WHERE dc.change_type = 'modified'
        GROUP BY dc.field
        ORDER BY changes DESC
    """)
    _total_changes = _field_changes["changes"].sum()
    _field_changes["pct"] = (
        _field_changes["changes"] / _total_changes * 100
    ).round(1)

    _field_bar = (
        alt.Chart(
            _field_changes[["field", "changes", "pct"]],
            title="Field Change Frequency",
        )
        .mark_bar()
        .encode(
            x=alt.X("changes:Q", title="# Changes"),
            y=alt.Y("field:N", sort="-x", title="Field"),
            color=alt.Color(
                "pct:Q",
                scale=alt.Scale(scheme="oranges"),
                legend=alt.Legend(title="% of All"),
            ),
            tooltip=["field", "changes", "pct"],
        )
        .properties(height=300)
    )

    _volatile = query("""
        SELECT dc.unit_number, COUNT(DISTINCT dc.diff_id) AS diffs_appeared_in
        FROM diff_changes dc
        WHERE dc.change_type = 'modified'
        GROUP BY dc.unit_number
        ORDER BY diffs_appeared_in DESC
        LIMIT 20
    """)

    _volatile_bar = (
        alt.Chart(_volatile, title="Top 20 Most Volatile Units")
        .mark_bar(color="coral")
        .encode(
            x=alt.X("diffs_appeared_in:Q", title="# Diffs"),
            y=alt.Y("unit_number:N", sort="-x", title="Unit"),
            tooltip=["unit_number", "diffs_appeared_in"],
        )
        .properties(height=400)
    )

    mo.hstack([_field_bar, _volatile_bar], gap="2rem")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 7  Rent Stability & Price Movement
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query):
    _rent_changes = query("""
        SELECT
            dc.unit_number,
            d.computed_at,
            dc.old_value,
            dc.new_value,
            CAST(dc.new_value AS REAL) - CAST(dc.old_value AS REAL) AS delta
        FROM diff_changes dc
        JOIN diffs d ON dc.diff_id = d.id
        WHERE dc.field = 'rent' AND dc.change_type = 'modified'
        ORDER BY d.computed_at
    """)
    _rent_changes["delta"] = pd.to_numeric(_rent_changes["delta"], errors="coerce")
    _rent_changes["computed_at"] = pd.to_datetime(_rent_changes["computed_at"])

    _summary_rc = _rent_changes["delta"].describe()

    _rc_kpi = mo.hstack(
        [
            mo.stat(label="Total Rent Changes", value=str(len(_rent_changes))),
            mo.stat(
                label="Avg Change", value=f"${_rent_changes['delta'].mean():.0f}"
            ),
            mo.stat(
                label="Largest Decrease",
                value=f"${_rent_changes['delta'].min():.0f}",
            ),
            mo.stat(
                label="Largest Increase",
                value=f"+${_rent_changes['delta'].max():.0f}",
            ),
        ],
        gap="1rem",
    )

    _strip = (
        alt.Chart(
            _rent_changes[["unit_number", "delta", "computed_at"]],
            title="Rent Change Distribution",
        )
        .mark_tick(thickness=2, size=30)
        .encode(
            x=alt.X("delta:Q", title="Δ Rent ($)"),
            y=alt.Y("unit_number:N", title=None, axis=None),
            color=alt.condition(
                alt.datum.delta > 0, alt.value("green"), alt.value("crimson")
            ),
            tooltip=["unit_number", "delta", "computed_at:T"],
        )
        .properties(
            width=600,
            height=300,
            title="Strip plot of rent deltas (red = decrease)",
        )
    )

    mo.vstack([_rc_kpi, _strip, _rent_changes.sort_values("delta")])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 8  Turn Pipeline & Scheduling
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query, selected_snap):
    import datetime as _dt

    _today = _dt.date(2026, 4, 14)
    _month_end = _dt.date(2026, 4, 30)

    _turns = query(
        """
        SELECT unit_number, turn_eta, rent, metro_code, state
        FROM listings
        WHERE snapshot_id = ? AND turn_eta IS NOT NULL
    """,
        (selected_snap,),
    )

    _turns["turn_eta"] = pd.to_datetime(_turns["turn_eta"]).dt.date
    _turns["days_until"] = (_turns["turn_eta"] - _today).apply(
        lambda x: x.days if hasattr(x, "days") else None
    )


    def _bucket(d):
        if d is None:
            return "Unknown"
        if d < 0:
            b = abs(d)
            if b <= 14:
                return "1-14d overdue"
            if b <= 30:
                return "15-30d overdue"
            if b <= 60:
                return "31-60d overdue"
            return "60d+ overdue"
        elif _turns["turn_eta"].iloc[0] <= _month_end:
            return "This Month"
        return "Future"


    _turns["bucket"] = _turns["days_until"].apply(
        lambda d: (
            "Past Due"
            if d is not None and d < 0
            else (
                "This Month"
                if d is not None and d <= (_month_end - _today).days
                else "Future"
            )
        )
    )

    _pipeline_summary = _turns.groupby("bucket").size().reset_index(name="count")

    _pipe_bar = (
        alt.Chart(_pipeline_summary, title="Turn Pipeline by Status")
        .mark_bar()
        .encode(
            x=alt.X(
                "bucket:N",
                title="Status",
                sort=["Past Due", "This Month", "Future"],
            ),
            y=alt.Y("count:Q", title="Units"),
            color=alt.Color(
                "bucket:N",
                scale=alt.Scale(
                    domain=["Past Due", "This Month", "Future"],
                    range=["#d62728", "#ff7f0e", "#1f77b4"],
                ),
                legend=None,
            ),
            tooltip=["bucket", "count"],
        )
        .properties(height=250)
    )

    # ETA revisions
    _eta_revisions = query("""
        SELECT dc.unit_number, dc.old_value, dc.new_value,
            ROUND(JULIANDAY(dc.new_value) - JULIANDAY(dc.old_value), 1) AS shift_days,
            d.computed_at
        FROM diff_changes dc
        JOIN diffs d ON dc.diff_id = d.id
        WHERE dc.field = 'turn_eta'
    """)

    mo.vstack(
        [
            mo.hstack(
                [
                    mo.stat(
                        label="Past Due",
                        value=str(_turns[_turns["bucket"] == "Past Due"].shape[0]),
                    ),
                    mo.stat(
                        label="This Month",
                        value=str(
                            _turns[_turns["bucket"] == "This Month"].shape[0]
                        ),
                    ),
                    mo.stat(
                        label="Future",
                        value=str(_turns[_turns["bucket"] == "Future"].shape[0]),
                    ),
                ],
                gap="1rem",
            ),
            _pipe_bar,
            mo.md("### ETA Revisions"),
            _eta_revisions,
        ]
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 9  Marketing Lead Time
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, query, selected_snap):
    _lead = query(
        """
        SELECT unit_number,
            listing_date,
            available_date,
            turn_eta,
            JULIANDAY(turn_eta) - JULIANDAY(listing_date) AS days_lead
        FROM listings
        WHERE snapshot_id = ? AND turn_eta IS NOT NULL AND listing_date IS NOT NULL
    """,
        (selected_snap,),
    )
    _lead = _lead.dropna(subset=["days_lead"])
    _lead["days_lead"] = _lead["days_lead"].astype(float)


    def _lead_bucket(d):
        if d < -30:
            return "< -30 (very late)"
        if d < -14:
            return "-30 to -14 (late)"
        if d < 0:
            return "-14 to 0 (shortly after)"
        if d < 14:
            return "0 to 14 (just before)"
        if d < 30:
            return "15 to 30 (ahead)"
        if d < 60:
            return "31 to 60 (aggressive)"
        if d < 90:
            return "61 to 90 (very early)"
        return "90+ (earliest)"


    _lead["bucket"] = _lead["days_lead"].apply(_lead_bucket)

    _lead_hist = (
        alt.Chart(
            _lead[["days_lead"]], title="Lead Time Distribution (days before turn)"
        )
        .mark_bar(opacity=0.8)
        .encode(
            x=alt.X(
                "days_lead:Q",
                bin=alt.Bin(step=14),
                title="Days (positive = pre-listed)",
            ),
            y=alt.Y("count():Q", title="# Units"),
            tooltip=["count()"],
        )
        .properties(width=600, height=280)
    )

    _same_day = (_lead["available_date"] == _lead["turn_eta"]).sum()
    _avg_lead = _lead["days_lead"].mean()

    mo.vstack(
        [
            mo.hstack(
                [
                    mo.stat(label="Avg Lead Days", value=f"{_avg_lead:.1f}"),
                    mo.stat(
                        label="Same-Day Availability", value=str(int(_same_day))
                    ),
                    mo.stat(label="Units w/ Lead Data", value=str(len(_lead))),
                ],
                gap="1rem",
            ),
            _lead_hist,
        ]
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 10  Listing Lifecycle & Churn
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query):
    _lc = query("""
        SELECT unit_number, first_seen_at, last_seen_at,
            first_rent, last_rent,
            current_status, total_snapshots,
            last_rent - first_rent AS rent_drift
        FROM listing_lifecycle
    """)

    _active = (_lc["current_status"] == "active").sum()
    _delisted = (_lc["current_status"] != "active").sum()
    _churn = _delisted / len(_lc) * 100

    # Histogram of time-on-market (proxy: total_snapshots)
    _tom_hist = (
        alt.Chart(
            _lc[["total_snapshots", "current_status"]],
            title="Snapshots Seen per Unit (time-on-market proxy)",
        )
        .mark_bar(opacity=0.75)
        .encode(
            x=alt.X(
                "total_snapshots:Q", bin=alt.Bin(maxbins=30), title="# Snapshots"
            ),
            y=alt.Y("count():Q", title="Units"),
            color=alt.Color("current_status:N", legend=alt.Legend(title="Status")),
            tooltip=["current_status", "count()"],
        )
        .properties(width=500, height=260)
    )

    # First vs Last rent scatter
    _drift_df = _lc.dropna(subset=["first_rent", "last_rent"])[
        ["first_rent", "last_rent", "current_status"]
    ].copy()
    _max_rent = max(_drift_df["first_rent"].max(), _drift_df["last_rent"].max())
    _identity = pd.DataFrame({"x": [0, _max_rent], "y": [0, _max_rent]})

    _scatter_rent = alt.Chart(_drift_df, title="First vs Last Rent").mark_circle(
        opacity=0.5, size=30
    ).encode(
        x=alt.X("first_rent:Q", title="First Rent ($)"),
        y=alt.Y("last_rent:Q", title="Last Rent ($)"),
        color=alt.Color("current_status:N"),
        tooltip=["first_rent", "last_rent", "current_status"],
    ).properties(width=320, height=300) + alt.Chart(_identity).mark_line(
        color="gray", strokeDash=[4, 4]
    ).encode(x="x:Q", y="y:Q")

    mo.vstack(
        [
            mo.hstack(
                [
                    mo.stat(label="Active", value=str(int(_active))),
                    mo.stat(label="Delisted", value=str(int(_delisted))),
                    mo.stat(label="Churn Rate", value=f"{_churn:.1f}%"),
                ],
                gap="1rem",
            ),
            mo.hstack([_tom_hist, _scatter_rent], gap="2rem"),
        ]
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 11  Unit Deep-Dive
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    unit_input = mo.ui.text(placeholder="e.g. AA-12345", label="Unit Number")
    unit_input
    return (unit_input,)


@app.cell(hide_code=True)
def _(alt, mo, query, unit_input):
    _unit = unit_input.value.strip()

    if _unit:
        _snap_hist = query(
            """
            SELECT l.snapshot_id, s.fetched_at, l.rent, l.available_date,
                l.turn_eta, l.is_available, l.is_tourable, l.metro_code
            FROM listings l
            JOIN snapshots s ON l.snapshot_id = s.id
            WHERE l.unit_number = ?
            ORDER BY s.fetched_at DESC
        """,
            (_unit,),
        )

        _change_tl = query(
            """
            SELECT dc.field, d.computed_at, dc.old_value, dc.new_value
            FROM diff_changes dc
            JOIN diffs d ON dc.diff_id = d.id
            WHERE dc.unit_number = ? AND dc.change_type = 'modified'
            ORDER BY d.computed_at
        """,
            (_unit,),
        )

        if len(_snap_hist) == 0:
            _output = mo.callout(
                mo.md(f"Unit **{_unit}** not found in any snapshot."), kind="warn"
            )
        else:
            _tl_chart = (
                (
                    alt.Chart(_change_tl, title=f"Change Timeline — {_unit}")
                    .mark_point(filled=True, size=60)
                    .encode(
                        x=alt.X("computed_at:T", title="Date"),
                        y=alt.Y("field:N", title="Field"),
                        color=alt.Color("field:N", legend=None),
                        tooltip=[
                            "field",
                            "computed_at:T",
                            "old_value",
                            "new_value",
                        ],
                    )
                    .properties(
                        width=700,
                        height=max(150, len(_change_tl["field"].unique()) * 30),
                    )
                )
                if len(_change_tl)
                else mo.md("*No changes recorded for this unit.*")
            )

            _output = mo.vstack(
                [
                    mo.md("### Snapshot History"),
                    _snap_hist,
                    mo.md("### Change Timeline"),
                    _tl_chart,
                ]
            )
    else:
        _output = mo.md("*Enter a unit number above to drill down.*")

    _output
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 12  Amenity & Feature Profile
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query, selected_snap):
    _amenities = query(
        """
        SELECT
            SUM(COALESCE(has_ac, 0)) AS with_ac,
            SUM(COALESCE(dishwasher, 0)) AS with_dishwasher,
            SUM(COALESCE(laundry_hookups, 0)) AS with_laundry,
            SUM(COALESCE(refrigerator, 0)) AS with_fridge,
            SUM(COALESCE(allow_cats, 0)) AS allow_cats,
            SUM(COALESCE(allow_dogs, 0)) AS allow_dogs,
            SUM(COALESCE(is_newly_renovated, 0)) AS renovated,
            SUM(COALESCE(is_showable, 0)) AS showable,
            SUM(COALESCE(is_accepting_application, 0)) AS accepting_apps,
            SUM(COALESCE(syndicate_to_zillow, 0)) AS on_zillow,
            SUM(COALESCE(syndicate_to_aapm, 0)) AS on_aapm,
            COUNT(*) AS total
        FROM listings WHERE snapshot_id = ?
    """,
        (selected_snap,),
    ).iloc[0]

    _total = _amenities["total"] or 1
    _feat_df = pd.DataFrame(
        [
            {
                "feature": k.replace("_", " ").title(),
                "count": int(v),
                "pct": round(int(v) / _total * 100, 1),
            }
            for k, v in _amenities.items()
            if k != "total"
        ]
    ).sort_values("pct", ascending=True)

    _feat_bar = (
        alt.Chart(_feat_df, title="Feature Penetration (% of Portfolio)")
        .mark_bar(color="steelblue")
        .encode(
            x=alt.X("pct:Q", title="% of Listings"),
            y=alt.Y("feature:N", sort="-x", title=None),
            tooltip=["feature", "count", "pct"],
        )
        .properties(height=350)
    )

    # Pet policy vs rent
    _pet_df = query(
        """
        SELECT
            CASE
                WHEN allow_dogs = 1 AND allow_cats = 1 THEN 'Both'
                WHEN allow_dogs = 1 THEN 'Dogs Only'
                WHEN allow_cats = 1 THEN 'Cats Only'
                ELSE 'No Pets'
            END AS pet_policy,
            COUNT(*) AS count,
            ROUND(AVG(rent), 0) AS avg_rent
        FROM listings WHERE snapshot_id = ?
        GROUP BY pet_policy
    """,
        (selected_snap,),
    )

    _pet_bar = (
        alt.Chart(_pet_df, title="Pet Policy vs Avg Rent")
        .mark_bar()
        .encode(
            x=alt.X("pet_policy:N", title="Policy"),
            y=alt.Y(
                "avg_rent:Q", title="Avg Rent ($)", scale=alt.Scale(zero=False)
            ),
            color=alt.Color("pet_policy:N", legend=None),
            tooltip=["pet_policy", "count", "avg_rent"],
        )
        .properties(width=280, height=280)
    )

    # Garage profile
    _garage = query(
        """
        SELECT COALESCE(garage_type, 'None') AS garage_type, COUNT(*) AS count
        FROM listings WHERE snapshot_id = ?
        GROUP BY garage_type ORDER BY count DESC
    """,
        (selected_snap,),
    )

    _garage_bar = (
        alt.Chart(_garage, title="Garage Type Profile")
        .mark_bar(color="teal")
        .encode(
            x=alt.X("count:Q", title="# Listings"),
            y=alt.Y("garage_type:N", sort="-x", title=None),
            tooltip=["garage_type", "count"],
        )
        .properties(height=200)
    )

    mo.vstack(
        [
            _feat_bar,
            mo.hstack([_pet_bar, _garage_bar], gap="2rem"),
        ]
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 13  Data Quality Checks
    """)
    return


@app.cell(hide_code=True)
def _(mo, pd, query, selected_snap):
    def _run_check(name, sql, params=()):
        try:
            result = query(sql, params)
            count = int(result.iloc[0, 0]) if len(result) > 0 else 0
            return {
                "Check": name,
                "Count": count,
                "Status": "PASS" if count == 0 else "FAIL",
            }
        except Exception as e:
            return {"Check": name, "Count": -1, "Status": f"ERROR: {e}"}


    _checks = [
        _run_check(
            "Missing rent",
            "SELECT COUNT(*) FROM listings WHERE snapshot_id = ? AND rent IS NULL",
            (selected_snap,),
        ),
        _run_check(
            "Zero rent",
            "SELECT COUNT(*) FROM listings WHERE snapshot_id = ? AND rent = 0",
            (selected_snap,),
        ),
        _run_check(
            "Missing coordinates (markets table)",
            "SELECT COUNT(*) FROM markets WHERE snapshot_id = ? AND (lat IS NULL OR lon IS NULL)",
            (selected_snap,),
        ),
        _run_check(
            "Duplicate units in snapshot",
            """SELECT COUNT(*) FROM (
                SELECT snapshot_id, unit_number FROM listings
                WHERE snapshot_id = ?
                GROUP BY snapshot_id, unit_number HAVING COUNT(*) > 1
            )""",
            (selected_snap,),
        ),
        _run_check(
            "Partial snapshots",
            "SELECT COUNT(*) FROM snapshots WHERE is_partial = 1",
        ),
        _run_check(
            "Snapshots with validation errors",
            "SELECT COUNT(*) FROM snapshots WHERE validation_errors > 0",
        ),
        _run_check(
            "Extreme rents (< $500 or > $5000)",
            "SELECT COUNT(*) FROM listings WHERE snapshot_id = ? AND (rent < 500 OR rent > 5000)",
            (selected_snap,),
        ),
        _run_check(
            "Future listing_date",
            "SELECT COUNT(*) FROM listings WHERE snapshot_id = ? AND listing_date > date('now')",
            (selected_snap,),
        ),
        _run_check(
            "Snapshot integrity mismatch",
            """SELECT COUNT(*) FROM snapshots s
               WHERE s.total_listings IS NOT NULL
               AND s.total_listings != (SELECT COUNT(*) FROM listings l WHERE l.snapshot_id = s.id)""",
        ),
    ]

    _dq_df = pd.DataFrame(_checks)
    _fails = _dq_df[_dq_df["Status"] == "FAIL"]

    _callout = (
        mo.callout(
            mo.md(
                f"**{len(_fails)} check(s) failed:** "
                + ", ".join(_fails["Check"].tolist())
            ),
            kind="danger",
        )
        if len(_fails) > 0
        else mo.callout(mo.md("All checks passed."), kind="success")
    )

    mo.vstack([_callout, _dq_df])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # 14  Occupancy Analysis
    """)
    return


@app.cell(hide_code=True)
def _(alt, mo, pd, query, selected_snap):
    _occ_snap = query(
        """
        SELECT
            SUM(m.total)                                    AS portfolio_total,
            SUM(m.list_total)                               AS total_listed,
            SUM(m.total) - SUM(m.list_total)                AS total_occupied,
            ROUND(
                100.0 * (SUM(m.total) - SUM(m.list_total)) / NULLIF(SUM(m.total), 0),
                1
            )                                               AS occupancy_pct
        FROM markets m
        WHERE m.snapshot_id = ?
        """,
        (selected_snap,),
    ).iloc[0]

    _occ_metro = query(
        """
        SELECT
            m.metro_code,
            m.name,
            m.total,
            m.list_total,
            m.total - m.list_total                          AS occupied,
            ROUND(
                100.0 * (m.total - m.list_total) / NULLIF(m.total, 0),
                1
            )                                               AS occupancy_pct
        FROM markets m
        WHERE m.snapshot_id = ?
          AND m.total > 0
        ORDER BY occupancy_pct DESC
        """,
        (selected_snap,),
    )

    _occ_trend = query(
        """
        SELECT
            s.fetched_at,
            SUM(m.total)                                    AS portfolio_total,
            SUM(m.list_total)                               AS total_listed,
            ROUND(
                100.0 * (SUM(m.total) - SUM(m.list_total)) / NULLIF(SUM(m.total), 0),
                1
            )                                               AS occupancy_pct
        FROM markets m
        JOIN snapshots s ON s.id = m.snapshot_id
        GROUP BY m.snapshot_id
        ORDER BY s.fetched_at
        """
    )
    _occ_trend["fetched_at"] = pd.to_datetime(_occ_trend["fetched_at"])

    # KPI row
    _occ_kpis = mo.hstack(
        [
            mo.stat(
                label="Portfolio Homes",
                value=f"{int(_occ_snap['portfolio_total']):,}",
            ),
            mo.stat(
                label="Listed / Vacant",
                value=f"{int(_occ_snap['total_listed']):,}",
            ),
            mo.stat(
                label="Occupied",
                value=f"{int(_occ_snap['total_occupied']):,}",
            ),
            mo.stat(
                label="Occupancy Rate",
                value=f"{_occ_snap['occupancy_pct']:.1f}%",
            ),
        ],
        gap="1rem",
        wrap=True,
    )

    # Bar chart — occupancy % by metro (top 30 by portfolio size)
    _top_metros = _occ_metro.nlargest(30, "total")[
        ["metro_code", "name", "total", "list_total", "occupied", "occupancy_pct"]
    ]
    _bar = (
        alt.Chart(_top_metros)
        .mark_bar()
        .encode(
            x=alt.X(
                "occupancy_pct:Q",
                title="Occupancy %",
                scale=alt.Scale(domain=[0, 100]),
            ),
            y=alt.Y("metro_code:N", sort="-x", title="Metro"),
            color=alt.Color(
                "occupancy_pct:Q",
                scale=alt.Scale(scheme="greens"),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("name:N", title="Metro"),
                alt.Tooltip("total:Q", title="Portfolio Homes"),
                alt.Tooltip("list_total:Q", title="Listed"),
                alt.Tooltip("occupied:Q", title="Occupied"),
                alt.Tooltip("occupancy_pct:Q", title="Occupancy %", format=".1f"),
            ],
        )
        .properties(
            title="Occupancy Rate by Metro (top 30 by portfolio size)",
            height=600,
            width=500,
        )
    )

    # Line chart — portfolio-wide occupancy over time
    _line = (
        alt.Chart(_occ_trend)
        .mark_line(point=True)
        .encode(
            x=alt.X("fetched_at:T", title="Snapshot Date"),
            y=alt.Y(
                "occupancy_pct:Q", title="Occupancy %", scale=alt.Scale(zero=False)
            ),
            tooltip=[
                alt.Tooltip("fetched_at:T", title="Date", format="%Y-%m-%d %H:%M"),
                alt.Tooltip("portfolio_total:Q", title="Portfolio Homes"),
                alt.Tooltip("total_listed:Q", title="Listed"),
                alt.Tooltip("occupancy_pct:Q", title="Occupancy %", format=".1f"),
            ],
        )
        .properties(
            title="Portfolio Occupancy Rate Over Time", width=700, height=250
        )
    )

    mo.vstack(
        [
            _occ_kpis,
            mo.md("### Occupancy by Metro"),
            mo.md(
                "> **Note:** `list_total` in the `markets` table ties exactly to the "
                "count of rows in `listings` per snapshot/metro (verified: 0 discrepancies "
                "across all 1,441 snapshot-metro pairs)."
            ),
            _bar,
            mo.md("### Occupancy Trend"),
            _line,
        ]
    )
    return


if __name__ == "__main__":
    app.run()
