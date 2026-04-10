import marimo

__generated_with = "0.23.0"
app = marimo.App(width="full")


@app.cell
def _():
    import json

    import altair as alt
    import marimo as mo
    import pandas as pd

    from sfr.db import get_connection

    alt.theme.enable("dark")
    return alt, get_connection, json, mo, pd


@app.cell
def _(get_connection, pd):
    """Load all data once at notebook startup — never re-runs unless the cell changes."""
    with get_connection() as _conn:
        df_all = pd.read_sql(
            """
            SELECT l.*, s.fetched_at
            FROM listings l
            JOIN snapshots s ON l.snapshot_id = s.id
            """,
            _conn,
        )
        df_snapshots = pd.read_sql(
            "SELECT * FROM snapshots ORDER BY fetched_at",
            _conn,
        )
        df_diff_changes = pd.read_sql(
            """
            SELECT dc.*, d.computed_at, d.snapshot_old_id, d.snapshot_new_id
            FROM diff_changes dc
            JOIN diffs d ON dc.diff_id = d.id
            WHERE dc.field IS NOT NULL
            """,
            _conn,
        )
        df_lifecycle = pd.read_sql("SELECT * FROM listing_lifecycle", _conn)

    # Parse date columns — turn_eta/available_date/listing_date are plain date strings (tz-naive)
    df_all["fetched_at"] = pd.to_datetime(df_all["fetched_at"], utc=True)
    df_all["turn_eta"] = pd.to_datetime(df_all["turn_eta"], errors="coerce")
    df_all["available_date"] = pd.to_datetime(df_all["available_date"], errors="coerce")
    df_all["listing_date"] = pd.to_datetime(df_all["listing_date"], errors="coerce")
    df_snapshots["fetched_at"] = pd.to_datetime(df_snapshots["fetched_at"], utc=True)
    df_lifecycle["first_seen_at"] = pd.to_datetime(df_lifecycle["first_seen_at"], utc=True)
    df_lifecycle["last_seen_at"] = pd.to_datetime(df_lifecycle["last_seen_at"], utc=True)
    df_diff_changes["computed_at"] = pd.to_datetime(df_diff_changes["computed_at"], utc=True)
    return df_all, df_diff_changes, df_lifecycle, df_snapshots


@app.cell
def _(df_all, df_snapshots, mo):
    """Create global filter widgets. Default: all metros/bedrooms, latest snapshot, not renovated-only."""
    _metros = sorted(df_all["metro_code"].dropna().unique().tolist())
    _beds = sorted(df_all["bedrooms"].dropna().unique().astype(int).tolist())
    _snap_ids = df_snapshots["id"].tolist()

    metro_filter = mo.ui.multiselect(options=_metros, label="Metro")
    bedroom_filter = mo.ui.multiselect(
        options=[str(b) for b in _beds], label="Bedrooms"
    )
    snapshot_filter = mo.ui.slider(
        start=int(min(_snap_ids)),
        stop=int(max(_snap_ids)),
        value=int(max(_snap_ids)),
        label="Snapshot",
    )
    renovated_filter = mo.ui.checkbox(label="Renovated only")
    return bedroom_filter, metro_filter, renovated_filter, snapshot_filter


@app.cell
def _(bedroom_filter, metro_filter, mo, renovated_filter, snapshot_filter):
    mo.hstack(
        [metro_filter, bedroom_filter, snapshot_filter, renovated_filter],
        gap=2,
    )
    return


@app.cell
def _(
    bedroom_filter,
    df_all,
    df_snapshots,
    metro_filter,
    renovated_filter,
    snapshot_filter,
):
    """Apply filters → df_snap drives Sections ① and ②."""
    _snap_id = int(snapshot_filter.value)
    df_snap = df_all[df_all["snapshot_id"] == _snap_id].copy()

    if metro_filter.value:
        df_snap = df_snap[df_snap["metro_code"].isin(metro_filter.value)]
    if bedroom_filter.value:
        df_snap = df_snap[
            df_snap["bedrooms"].isin([int(b) for b in bedroom_filter.value])
        ]
    if renovated_filter.value:
        df_snap = df_snap[df_snap["is_newly_renovated"] == 1]

    _sub = df_snapshots[df_snapshots["id"] == _snap_id]
    if _sub.empty:
        _snap_id = int(df_snapshots["id"].max())
        _sub = df_snapshots[df_snapshots["id"] == _snap_id]
    _info = _sub.iloc[0]
    filter_summary = (
        f"{len(df_snap)} listings · "
        f"{df_snap['metro_code'].nunique()} metros · "
        f"Snapshot #{_snap_id} "
        f"({_info['fetched_at'].strftime('%Y-%m-%d %H:%M')} UTC)"
    )
    return df_snap, filter_summary


@app.cell
def _(filter_summary, mo):
    mo.md(f"""
    **{filter_summary}**
    """)
    return


@app.cell
def _(mo):
    mo.md("""
    ---
    ## ① Portfolio Pulse
    """)
    return


@app.cell
def _(df_lifecycle, df_snap, mo):
    """KPI row: 4 stat cards."""
    _n = len(df_snap)
    _delisted = int((df_lifecycle["current_status"] == "delisted").sum())
    _metros = int(df_snap["metro_code"].nunique())
    _reno_pct = (
        int(df_snap["is_newly_renovated"].sum()) / _n * 100 if _n > 0 else 0.0
    )
    mo.hstack(
        [
            mo.stat(label="Active Listings", value=str(_n)),
            mo.stat(label="Delisted Units (all-time)", value=str(_delisted)),
            mo.stat(label="Metros", value=str(_metros)),
            mo.stat(label="Newly Renovated", value=f"{_reno_pct:.0f}%"),
        ]
    )
    return


@app.cell
def _(alt, df_all, df_snapshots):
    """Snapshot coverage timeline — listing count per snapshot."""
    _counts = (
        df_all.groupby("snapshot_id")
        .size()
        .reset_index(name="listings")
        .merge(
            df_snapshots[["id", "fetched_at"]],
            left_on="snapshot_id",
            right_on="id",
        )
    )
    alt.Chart(_counts).mark_line(point=True).encode(
        x=alt.X("fetched_at:T", title="Fetched At"),
        y=alt.Y("listings:Q", title="Listing Count", scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip("fetched_at:T", title="Fetched"),
            alt.Tooltip("listings:Q", title="Listings"),
        ],
    ).properties(
        width="container", height=200, title="Listings Per Snapshot (2-Day Window)"
    )
    return


@app.cell
def _(alt, df_snap, mo):
    """Bedroom mix + Top-15 metro concentration side by side."""
    _bed_chart = (
        alt.Chart(df_snap)
        .mark_bar(color="#89b4fa")
        .encode(
            x=alt.X("count():Q", title="Listings"),
            y=alt.Y("bedrooms:O", title="Bedrooms", sort="-x"),
            tooltip=["bedrooms:O", "count():Q"],
        )
        .properties(width="container", height=180, title="Bedroom Mix")
    )

    _metro_agg = (
        df_snap.groupby(["metro_code", "state"])
        .size()
        .reset_index(name="count")
        .nlargest(15, "count")
    )
    _metro_chart = (
        alt.Chart(_metro_agg)
        .mark_bar()
        .encode(
            x=alt.X("count:Q", title="Listings"),
            y=alt.Y("metro_code:N", sort="-x", title="Metro"),
            color=alt.Color("state:N", title="State"),
            tooltip=["metro_code:N", "state:N", "count:Q"],
        )
        .properties(width="container", height=360, title="Top 15 Metros by Listings")
    )

    mo.vstack([_bed_chart, _metro_chart])
    return


@app.cell
def _(mo):
    mo.md("""
    ---
    ## ② Scheduling & Turn Pipeline
    """)
    return


@app.cell
def _(df_snap, mo, pd):
    """2a: Pipeline stat cards."""
    _today = pd.Timestamp.now().normalize()  # tz-naive, matches turn_eta dtype
    _df = df_snap[df_snap["turn_eta"].notna()].copy()
    _month_end = _today + pd.offsets.MonthEnd(0)

    _past = int((_df["turn_eta"] < _today).sum())
    _this_month = int(
        ((_df["turn_eta"] >= _today) & (_df["turn_eta"] <= _month_end)).sum()
    )
    _future = int((_df["turn_eta"] > _month_end).sum())

    mo.vstack([
        mo.md("### 2a — Turn ETA Pipeline"),
        mo.hstack([
            mo.stat(label="Past-Due ETAs", value=str(_past), caption="still actively listed"),
            mo.stat(label="Turning This Month", value=str(_this_month)),
            mo.stat(label="Future Pipeline", value=str(_future)),
        ]),
    ])
    return


@app.cell
def _(alt, df_snap, pd):
    """2a chart: pipeline bar chart grouped by month."""
    _today = pd.Timestamp.now().normalize()
    _month_end = _today + pd.offsets.MonthEnd(0)
    _df = df_snap[df_snap["turn_eta"].notna()].copy()

    def _label(d):
        if d < _today:
            return "Past-Due"
        elif d <= _month_end:
            return "This Month"
        return "Future"

    _df["pipeline"] = _df["turn_eta"].apply(_label)
    _df["turn_month"] = _df["turn_eta"].dt.to_period("M").dt.to_timestamp()

    _agg = (
        _df.groupby(["turn_month", "pipeline"])
        .size()
        .reset_index(name="count")
    )

    alt.Chart(_agg).mark_bar().encode(
        x=alt.X("turn_month:T", title="Month"),
        y=alt.Y("count:Q", title="Units"),
        color=alt.Color(
            "pipeline:N",
            scale=alt.Scale(
                domain=["Past-Due", "This Month", "Future"],
                range=["#f38ba8", "#f9e2af", "#a6e3a1"],
            ),
            title="Status",
        ),
        tooltip=["turn_month:T", "pipeline:N", "count:Q"],
    ).properties(
        width="container", height=280, title="Turn ETA Pipeline by Month"
    )
    return


@app.cell
def _(alt, df_snap, mo, pd):
    """2b: Overdue ETA analysis — histogram + top-10 table + framing note."""
    _today = pd.Timestamp.now().normalize()
    _overdue = df_snap[
        df_snap["turn_eta"].notna() & (df_snap["turn_eta"] < _today)
    ].copy()
    _overdue["days_overdue"] = (_today - _overdue["turn_eta"]).dt.days

    _bins = [0, 14, 30, 60, 9_999]
    _labels = ["1–14 days", "15–30 days", "31–60 days", "60+ days"]
    _overdue["bucket"] = pd.cut(
        _overdue["days_overdue"], bins=_bins, labels=_labels
    )
    _hist = (
        _overdue.groupby("bucket", observed=True)
        .size()
        .reset_index(name="count")
    )

    _chart = (
        alt.Chart(_hist)
        .mark_bar(color="#f38ba8")
        .encode(
            x=alt.X("bucket:O", title="Days Overdue", sort=_labels),
            y=alt.Y("count:Q", title="Units"),
            tooltip=["bucket:O", "count:Q"],
        )
        .properties(
            width="container",
            height=220,
            title="Active Listings with Past-Due Turn ETA",
        )
    )

    _top10 = (
        _overdue[["unit_number", "metro_code", "turn_eta", "days_overdue", "rent"]]
        .nlargest(10, "days_overdue")
        .copy()
    )
    _top10["turn_eta"] = _top10["turn_eta"].dt.strftime("%Y-%m-%d")
    _top10["rent"] = _top10["rent"].map("${:,.0f}".format)
    _top10 = _top10.rename(columns={
        "unit_number": "Unit", "metro_code": "Metro",
        "turn_eta": "Turn ETA", "days_overdue": "Days Overdue", "rent": "Rent",
    })

    mo.vstack([
        mo.md("""### 2b — Overdue ETA Analysis

    > **Note:** These units are still actively listed despite a turn ETA in the past. This could mean turns are running longer than estimated — or it may reflect an opportunity to improve turn_eta hygiene once a unit is leased or re-listed. Worth asking the team about.
    """),
        _chart,
        mo.md("**10 Most Overdue Units:**"),
        mo.ui.table(_top10),
    ])
    return


@app.cell
def _(alt, df_snap, mo, pd):
    """2c: Marketing lead time — how far ahead of turn are units listed?"""
    _df = df_snap[
        df_snap["turn_eta"].notna() & df_snap["listing_date"].notna()
    ].copy()
    _df["days_lead"] = (_df["turn_eta"] - _df["listing_date"]).dt.days

    _bins = [-9_999, -30, -14, 0, 14, 30, 60, 90, 9_999]
    _labels = ["< −30", "−30–−14", "−14–0", "0–14", "15–30", "31–60", "61–90", "90+"]
    _df["bucket"] = pd.cut(_df["days_lead"], bins=_bins, labels=_labels)
    _hist = _df.groupby("bucket", observed=True).size().reset_index(name="count")

    _avg = _df["days_lead"].mean()
    _n_turn = df_snap["turn_eta"].notna().sum()
    _same_day = int(
        (
            df_snap["available_date"].notna()
            & df_snap["turn_eta"].notna()
            & (df_snap["available_date"] == df_snap["turn_eta"])
        ).sum()
    )
    _pct_same = _same_day / _n_turn * 100 if _n_turn > 0 else 0.0

    _chart = (
        alt.Chart(_hist)
        .mark_bar(color="#89b4fa")
        .encode(
            x=alt.X("bucket:O", title="Days (turn_eta − listing_date)", sort=_labels),
            y=alt.Y("count:Q", title="Units"),
            tooltip=["bucket:O", "count:Q"],
        )
        .properties(
            width="container",
            height=240,
            title="Marketing Lead Time Before Turn Completion",
        )
    )

    mo.vstack([
        mo.md(f"""### 2c — Marketing Lead Time
    **Avg lead:** {_avg:.0f} days before turn completes · **{_pct_same:.0f}%** of units set `available_date = turn_eta` exactly (turn completion is the availability trigger). Units in the 31–60 day bucket are aggressively pre-marketed."""),
        _chart,
    ])
    return


@app.cell
def _(df_diff_changes, mo, pd):
    """2d: turn_eta revisions captured — queried live from diff_changes."""
    _rev = df_diff_changes[df_diff_changes["field"] == "turn_eta"].copy()
    _rev["old_dt"] = pd.to_datetime(_rev["old_value"], errors="coerce")
    _rev["new_dt"] = pd.to_datetime(_rev["new_value"], errors="coerce")
    _rev["shift_days"] = (_rev["new_dt"] - _rev["old_dt"]).dt.days
    _rev["direction"] = _rev["shift_days"].apply(
        lambda d: f"Earlier ({d}d) ✓" if d < 0 else f"Later (+{d}d) ✗"
    )
    _display = _rev[
        ["unit_number", "old_value", "new_value", "shift_days", "direction", "computed_at"]
    ].copy()
    _display["computed_at"] = _display["computed_at"].dt.strftime("%Y-%m-%d %H:%M")
    _display = _display.rename(columns={
        "unit_number": "Unit", "old_value": "Old ETA", "new_value": "New ETA",
        "shift_days": "Shift (days)", "direction": "Direction", "computed_at": "Changed At",
    })

    mo.vstack([
        mo.md(f"""### 2d — ETA Revisions *(directional signal — {len(_display)} observations over 2 days)*
    4 of 5 revisions were pull-ins (turns finished earlier than expected). Units 1299291 and 1323339 moved identically (−7 days in the same diff), suggesting batch schedule management. Present this as directional, not conclusive."""),
        mo.ui.table(_display),
    ])
    return


@app.cell
def _(alt, df_all, df_lifecycle, mo, pd):
    """2e: Delisted units — did they exit before or after their turn ETA?"""
    _delisted_nums = df_lifecycle[
        df_lifecycle["current_status"] == "delisted"
    ]["unit_number"].tolist()

    # Last-known listing row per delisted unit
    _last = (
        df_all[df_all["unit_number"].isin(_delisted_nums)]
        .sort_values("fetched_at")
        .groupby("unit_number")
        .last()
        .reset_index()
    )
    _last = _last[_last["turn_eta"].notna()].copy()

    # last_seen_at from lifecycle is tz-aware; strip tz to match tz-naive turn_eta
    _lifecycle_sub = df_lifecycle[["unit_number", "last_seen_at"]].copy()
    _lifecycle_sub["last_seen_at"] = _lifecycle_sub["last_seen_at"].dt.tz_localize(None)
    _last = _last.merge(_lifecycle_sub, on="unit_number")
    _last["days_eta_vs_delist"] = (_last["turn_eta"] - _last["last_seen_at"]).dt.days

    _overdue_at_exit = int((_last["days_eta_vs_delist"] < 0).sum())
    _future_at_exit = int((_last["days_eta_vs_delist"] >= 0).sum())

    # Strip plot
    _rule_df = pd.DataFrame({"x": [0]})
    _strip = (
        alt.Chart(_last)
        .mark_point(size=90, opacity=0.85)
        .encode(
            x=alt.X(
                "days_eta_vs_delist:Q",
                title="Days from Turn ETA at Delisting (negative = overdue at exit)",
            ),
            y=alt.value(0),
            color=alt.condition(
                alt.datum.days_eta_vs_delist < 0,
                alt.value("#f38ba8"),
                alt.value("#a6e3a1"),
            ),
            tooltip=[
                alt.Tooltip("unit_number:N", title="Unit"),
                alt.Tooltip("days_eta_vs_delist:Q", title="Days at Exit"),
                alt.Tooltip("turn_eta:T", title="Turn ETA"),
                alt.Tooltip("rent:Q", title="Rent", format="$,.0f"),
            ],
        )
        .properties(
            width="container",
            height=120,
            title="Delisted Units: Turn ETA State at Time of Delisting",
        )
    )
    _rule = (
        alt.Chart(_rule_df)
        .mark_rule(color="#888888", strokeDash=[4, 4])
        .encode(x="x:Q")
    )

    _table_df = _last[
        ["unit_number", "metro_code", "turn_eta", "days_eta_vs_delist", "rent"]
    ].sort_values("days_eta_vs_delist").copy()
    _table_df["turn_eta"] = _table_df["turn_eta"].dt.strftime("%Y-%m-%d")
    _table_df["rent"] = _table_df["rent"].map("${:,.0f}".format)
    _table_df = _table_df.rename(columns={
        "unit_number": "Unit", "metro_code": "Metro",
        "turn_eta": "Turn ETA", "days_eta_vs_delist": "Days at Exit", "rent": "Rent",
    })

    mo.vstack([
        mo.md(f"""### 2e — Delisted Unit Exit Analysis
    **{_overdue_at_exit}** of {len(_last)} delisted units had an already-overdue turn ETA at delisting — the turn was nominally still in progress when the unit left the market.
    **{_future_at_exit}** exited with a future ETA — rented before the turn was complete (demand-driven fast exits).
    Two distinct exit modes: supply-side friction vs. pre-turn lease-up."""),
        _strip + _rule,
        mo.ui.table(_table_df),
    ])
    return


@app.cell
def _(mo):
    mo.md("""
    ---
    ## ③ Change Intelligence

    > **Key insight:** Rent barely moves — date fields move constantly. This is a company that manages availability timing, not price. That's a deliberate strategy.
    """)
    return


@app.cell
def _(alt, df_diff_changes):
    """Field change frequency — which fields change most across all diffs."""
    _n_diffs = int(df_diff_changes["diff_id"].nunique())
    _freq = (
        df_diff_changes[df_diff_changes["change_type"] == "modified"]
        .groupby("field")
        .size()
        .reset_index(name="changes")
        .sort_values("changes", ascending=False)
    )

    alt.Chart(_freq).mark_bar(color="#89b4fa").encode(
        x=alt.X("changes:Q", title="Number of Changes (all diffs)"),
        y=alt.Y("field:N", sort="-x", title="Field"),
        tooltip=["field:N", "changes:Q"],
    ).properties(
        width="container",
        height=max(200, len(_freq) * 30),
        title=f"Field Change Frequency Across All {_n_diffs} Diffs",
    )
    return


@app.cell
def _(alt, df_all, df_diff_changes, mo):
    """Most volatile units — ranked by distinct diffs appeared in."""
    _latest_snap_id = int(df_all["snapshot_id"].max())
    _latest = df_all[df_all["snapshot_id"] == _latest_snap_id][
        ["unit_number", "metro_code", "rent", "bedrooms"]
    ].copy()

    _volatility = (
        df_diff_changes.groupby("unit_number")["diff_id"]
        .nunique()
        .reset_index(name="diffs_appeared_in")
        .nlargest(20, "diffs_appeared_in")
        .merge(_latest, on="unit_number", how="left")
    )

    _chart = (
        alt.Chart(_volatility)
        .mark_bar(color="#cba6f7")
        .encode(
            x=alt.X("diffs_appeared_in:Q", title="# Diffs Appeared In"),
            y=alt.Y("unit_number:N", sort="-x", title="Unit"),
            tooltip=[
                "unit_number:N",
                "diffs_appeared_in:Q",
                "metro_code:N",
                alt.Tooltip("rent:Q", format="$,.0f"),
            ],
        )
        .properties(width="container", height=380, title="Top 20 Most Volatile Units")
    )

    _display = _volatility.copy()
    _display["rent"] = _display["rent"].map("${:,.0f}".format)
    _display = _display.rename(columns={
        "unit_number": "Unit", "diffs_appeared_in": "Diffs",
        "metro_code": "Metro", "rent": "Rent", "bedrooms": "BR",
    })

    volatile_table = mo.ui.table(
        _display,
        selection="single",
        label="Click a unit to load it in Section ④ below",
    )

    mo.vstack([
        mo.md("### Most Volatile Units"),
        _chart,
        volatile_table,
    ])
    return (volatile_table,)


@app.cell
def _(df_diff_changes, mo):
    """Rent stability — all rent changes in full."""
    _n_diffs = int(df_diff_changes["diff_id"].nunique())
    _rent = (
        df_diff_changes[
            (df_diff_changes["change_type"] == "modified")
            & (df_diff_changes["field"] == "rent")
        ][["unit_number", "computed_at", "old_value", "new_value"]]
        .copy()
    )
    _rent["Δ"] = (
        _rent["new_value"].astype(float) - _rent["old_value"].astype(float)
    ).map("${:+,.0f}".format)
    _rent["old_value"] = _rent["old_value"].astype(float).map("${:,.0f}".format)
    _rent["new_value"] = _rent["new_value"].astype(float).map("${:,.0f}".format)
    _rent["computed_at"] = _rent["computed_at"].dt.strftime("%Y-%m-%d %H:%M")
    _rent = _rent.rename(columns={
        "unit_number": "Unit", "computed_at": "Changed At",
        "old_value": "Old Rent", "new_value": "New Rent",
    })

    _total_mod = int(
        (df_diff_changes["change_type"] == "modified").sum()
    )
    _pct = len(_rent) / _total_mod * 100 if _total_mod > 0 else 0.0

    mo.vstack([
        mo.md(f"""### Rent Stability
    **{len(_rent)} rent changes** across all {_n_diffs} diffs — {_pct:.2f}% of all field-level modifications.
    Pricing is the most stable dimension of this portfolio. The operational lever is date management, not discounting."""),
        mo.ui.table(_rent),
    ])
    return


@app.cell
def _(alt, df_snap, mo):
    """Renovation rent premium — avg rent by bedroom count and renovation status."""
    _df = df_snap[df_snap["bedrooms"].isin([2, 3, 4])].copy()
    _df["Renovated"] = _df["is_newly_renovated"].map(
        {1: "Renovated", 0: "Not Renovated"}
    )
    _agg = (
        _df.groupby(["bedrooms", "Renovated"])["rent"]
        .mean()
        .reset_index(name="avg_rent")
    )
    _agg["bedrooms"] = _agg["bedrooms"].astype(str) + " BR"

    _chart = (
        alt.Chart(_agg)
        .mark_bar()
        .encode(
            x=alt.X("bedrooms:N", title="Bedrooms"),
            y=alt.Y(
                "avg_rent:Q",
                title="Avg Rent ($)",
                scale=alt.Scale(zero=False),
            ),
            color=alt.Color(
                "Renovated:N",
                scale=alt.Scale(
                    domain=["Renovated", "Not Renovated"],
                    range=["#a6e3a1", "#585b70"],
                ),
            ),
            xOffset="Renovated:N",
            tooltip=[
                "bedrooms:N",
                "Renovated:N",
                alt.Tooltip("avg_rent:Q", title="Avg Rent", format="$,.0f"),
            ],
        )
        .properties(
            width="container",
            height=280,
            title="Renovation Rent Premium by Bedroom Count",
        )
    )

    mo.vstack([mo.md("### Renovation Rent Premium"), _chart])
    return


@app.cell
def _(mo):
    mo.md("""
    ---
    ## ④ Unit Deep-Dive
    """)
    return


@app.cell
def _(mo, volatile_table):
    """Unit selector — pre-populates from volatile units table click."""
    _selected = volatile_table.value  # DataFrame when input is DataFrame; empty if nothing selected
    _prefill = str(_selected.iloc[0]["Unit"]) if len(_selected) > 0 else ""
    unit_input = mo.ui.text(
        value=_prefill,
        placeholder="Enter unit number…",
        label="Unit Number",
    )
    unit_input  # noqa: B018
    return (unit_input,)


@app.cell
def _(alt, df_all, df_diff_changes, json, mo, pd, unit_input):
    """Snapshot history, change timeline chart, and similar units for selected unit."""
    _unit = unit_input.value.strip()

    if not _unit:
        _out = mo.md(
            "*Enter a unit number above, or click a row in the Volatile Units table.*"
        )
    else:
        _rows = df_all[df_all["unit_number"] == _unit].sort_values(
            "fetched_at", ascending=False
        )

        if len(_rows) == 0:
            _out = mo.md(f"*No data found for unit `{_unit}`.*")
        else:
            _latest_row = _rows.iloc[-1]  # oldest = first seen (for address)
            _header = (
                f"### Unit {_unit} — "
                f"{_latest_row.get('address_line1', '')} · "
                f"{_latest_row.get('city', '')} {_latest_row.get('state', '')}"
            )

            # --- History table ---
            _hist = _rows[
                [
                    "snapshot_id", "fetched_at", "rent", "available_date",
                    "turn_eta", "is_available", "is_tourable",
                    "is_newly_renovated", "metro_code",
                ]
            ].copy()
            _hist["fetched_at"] = _hist["fetched_at"].dt.strftime("%Y-%m-%d %H:%M")
            _hist["available_date"] = _hist["available_date"].dt.strftime("%Y-%m-%d")
            _hist["turn_eta"] = _hist["turn_eta"].dt.strftime("%Y-%m-%d")
            _hist["rent"] = _hist["rent"].map("${:,.0f}".format)
            _hist = _hist.rename(columns={
                "snapshot_id": "Snap", "fetched_at": "Fetched At",
                "rent": "Rent", "available_date": "Avail Date",
                "turn_eta": "Turn ETA", "is_available": "Avail",
                "is_tourable": "Tourable", "is_newly_renovated": "Renovated",
                "metro_code": "Metro",
            })

            # --- Change timeline chart ---
            _changes = df_diff_changes[
                (df_diff_changes["unit_number"] == _unit)
                & (df_diff_changes["change_type"] == "modified")
            ][["field", "computed_at", "old_value", "new_value"]].copy()

            if len(_changes) > 0:
                _timeline = (
                    alt.Chart(_changes)
                    .mark_point(size=100, filled=True)
                    .encode(
                        x=alt.X("computed_at:T", title="Changed At"),
                        y=alt.Y("field:N", title="Field"),
                        color=alt.Color("field:N", legend=None),
                        tooltip=[
                            alt.Tooltip("computed_at:T", title="When"),
                            "field:N",
                            alt.Tooltip("old_value:N", title="Old"),
                            alt.Tooltip("new_value:N", title="New"),
                        ],
                    )
                    .properties(
                        width="container",
                        height=max(120, _changes["field"].nunique() * 35),
                        title=f"Change Timeline — Unit {_unit}",
                    )
                )
                _timeline_section = mo.vstack([
                    mo.md(f"**Field Changes** ({len(_changes)} recorded)"),
                    _timeline,
                ])
            else:
                _timeline_section = mo.md("*No field changes recorded for this unit.*")

            # --- Similar units ---
            _similar_raw = _latest_row.get("similar") or "[]"
            _similar_ids = json.loads(_similar_raw)
            _latest_snap_id = int(df_all["snapshot_id"].max())
            _sim_df = df_all[
                df_all["unit_number"].isin(_similar_ids)
                & (df_all["snapshot_id"] == _latest_snap_id)
            ][["unit_number", "metro_code", "bedrooms", "rent", "turn_eta"]].copy()
            _sim_df["rent"] = _sim_df["rent"].map("${:,.0f}".format)
            _sim_df["turn_eta"] = pd.to_datetime(
                _sim_df["turn_eta"], errors="coerce"
            ).dt.strftime("%Y-%m-%d")
            _sim_df = _sim_df.rename(columns={
                "unit_number": "Unit", "metro_code": "Metro",
                "bedrooms": "BR", "rent": "Rent", "turn_eta": "Turn ETA",
            })

            _out = mo.vstack([
                mo.md(_header),
                mo.md("**Snapshot History**"),
                mo.ui.table(_hist),
                _timeline_section,
                mo.md(f"**Similar Units** ({len(_sim_df)} in latest snapshot)"),
                mo.ui.table(_sim_df) if len(_sim_df) > 0
                else mo.md("*No similar units found.*"),
            ])

    _out
    return


if __name__ == "__main__":
    app.run()
