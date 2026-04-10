"""CLI entry points for the SFR listings tracker."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

import click
import httpx
from rich.console import Console
from rich.table import Table

from sfr import config, db
from sfr.client import fetch_listings, load_from_file
from sfr.diff import compute_diff, persist_diff
from sfr.snapshot import ingest_snapshot

console = Console()

_MAX_DIFF_DISPLAY = 20  # listings shown per diff section
_TOP_METROS_COUNT = 15  # metros shown in stats table


@click.group()
def cli() -> None:
    """SFR Listings Tracker — track and diff American Avenue rental listings."""
    config.ensure_dirs()
    db.init_db()


# ── fetch ────────────────────────────────────────────────────────────────────


@cli.command()
def fetch() -> None:
    """Fetch latest listings from the API, snapshot, and auto-diff."""
    console.print("\n[bold cyan]⟳ Fetching listings from API...[/]")

    try:
        raw_data, snapshot_path = fetch_listings()
    except httpx.HTTPError as e:
        raise click.ClickException(f"Network error during fetch: {e}") from e
    except Exception as e:
        raise click.ClickException(f"Unexpected error: {e}") from e

    console.print(f"  Saved snapshot → [dim]{snapshot_path}[/]")

    with db.get_db() as conn:
        # Get previous snapshot for auto-diff
        prev = db.get_latest_snapshot(conn)

        snapshot_id = ingest_snapshot(conn, raw_data, file_path=str(snapshot_path))
        snap = db.get_snapshot_by_id(conn, snapshot_id)
        if snap is None:
            raise click.ClickException(
                f"Snapshot #{snapshot_id} not found after insert — this is a bug."
            )

        _print_snapshot_summary(snapshot_id, snap)

        # Auto-diff against previous
        if prev:
            _run_diff(conn, prev["id"], snapshot_id)
        else:
            console.print("  [dim]No previous snapshot to diff against (first run).[/]")

    console.print()


# ── import ───────────────────────────────────────────────────────────────────


@cli.command("import")
@click.argument("file_path", type=click.Path(exists=True))
def import_file(file_path: str) -> None:
    """Import an existing JSON file as a snapshot."""
    path = Path(file_path).resolve()
    console.print(f"\n[bold cyan]📥 Importing[/] {path.name}")

    raw_data = load_from_file(path)

    with db.get_db() as conn:
        prev = db.get_latest_snapshot(conn)

        snapshot_id = ingest_snapshot(conn, raw_data, file_path=str(path))
        snap = db.get_snapshot_by_id(conn, snapshot_id)
        if snap is None:
            raise click.ClickException(
                f"Snapshot #{snapshot_id} not found after insert — this is a bug."
            )

        _print_snapshot_summary(snapshot_id, snap)

        if prev:
            _run_diff(conn, prev["id"], snapshot_id)

    console.print()


# ── snapshots ────────────────────────────────────────────────────────────────


@cli.command()
def snapshots() -> None:
    """List all snapshots."""
    with db.get_db() as conn:
        rows = db.get_all_snapshots(conn)

    if not rows:
        console.print("[dim]No snapshots yet. Run 'sfr fetch' or 'sfr import'.[/]")
        return

    table = Table(title="Snapshots", show_lines=True)
    table.add_column("ID", style="bold cyan", justify="right")
    table.add_column("Fetched At", style="white")
    table.add_column("Listings", justify="right", style="green")
    table.add_column("Metros", justify="right", style="yellow")
    table.add_column("File", style="dim")

    for row in rows:
        table.add_row(
            str(row["id"]),
            row["fetched_at"][:19],
            str(row["total_listings"]),
            str(row["total_metros"]),
            Path(row["file_path"]).name,
        )

    console.print()
    console.print(table)
    console.print()


# ── diff ─────────────────────────────────────────────────────────────────────


@cli.command()
@click.option("--old", "old_id", type=int, default=None, help="Old snapshot ID")
@click.option("--new", "new_id", type=int, default=None, help="New snapshot ID")
def diff(old_id: int | None, new_id: int | None) -> None:
    """Show diff between two snapshots (defaults to the two most recent)."""
    with db.get_db() as conn:
        all_snaps = db.get_all_snapshots(conn)

        if len(all_snaps) < 2:
            console.print("[dim]Need at least 2 snapshots to diff. Run 'sfr fetch' again.[/]")
            return

        # Default to two most recent
        if new_id is None:
            new_id = all_snaps[0]["id"]
        if old_id is None:
            old_id = all_snaps[1]["id"]

        _run_diff(conn, old_id, new_id)

    console.print()


# ── search ───────────────────────────────────────────────────────────────────


@cli.command()
@click.option("--unit", required=True, help="Unit number to search for")
def search(unit: str) -> None:
    """Show history for a specific unit across all snapshots."""
    with db.get_db() as conn:
        rows = db.get_unit_history(conn, unit)

    if not rows:
        console.print(f"[dim]No records found for unit {unit}.[/]")
        return

    table = Table(title=f"History for Unit {unit}", show_lines=True)
    table.add_column("Snapshot", style="bold cyan", justify="right")
    table.add_column("Fetched At", style="white")
    table.add_column("Rent", justify="right", style="green")
    table.add_column("Available", style="yellow")
    table.add_column("Reserved", style="red")
    table.add_column("Metro", style="blue")
    table.add_column("Address", style="dim")

    for row in rows:
        table.add_row(
            str(row["snapshot_id"]),
            row["fetched_at"][:19],
            f"${row['rent']:,.0f}",
            "✓" if row["is_available"] else "✗",
            "✓" if row["is_reserved"] else "✗",
            row["metro_code"],
            row["address_line1"],
        )

    console.print()
    console.print(table)
    console.print()


# ── stats ────────────────────────────────────────────────────────────────────


@cli.command()
@click.option(
    "--snapshot", "snapshot_id", type=int, default=None, help="Snapshot ID (latest if omitted)"
)
def stats(snapshot_id: int | None) -> None:
    """Show summary statistics for a snapshot."""
    with db.get_db() as conn:
        if snapshot_id is None:
            snap = db.get_latest_snapshot(conn)
            if not snap:
                console.print("[dim]No snapshots yet.[/]")
                return
            snapshot_id = snap["id"]

        listings = db.get_listings_for_snapshot(conn, snapshot_id)

    if not listings:
        console.print(f"[dim]No listings in snapshot #{snapshot_id}.[/]")
        return

    # Compute stats
    rents = [r["rent"] for r in listings if r["rent"]]
    metros: dict[str, int] = {}
    available_count = 0
    reserved_count = 0

    for row in listings:
        metros[row["metro_code"]] = metros.get(row["metro_code"], 0) + 1
        if row["is_available"]:
            available_count += 1
        if row["is_reserved"]:
            reserved_count += 1

    console.print(f"\n[bold cyan]📊 Stats for Snapshot #{snapshot_id}[/]\n")
    console.print(f"  Total listings:   [bold]{len(listings)}[/]")
    console.print(f"  Total metros:     [bold]{len(metros)}[/]")
    console.print(f"  Available:        [green]{available_count}[/]")
    console.print(f"  Reserved:         [red]{reserved_count}[/]")

    if rents:
        console.print(f"  Avg rent:         [yellow]${sum(rents) / len(rents):,.0f}[/]")
        console.print(f"  Min rent:         [yellow]${min(rents):,.0f}[/]")
        console.print(f"  Max rent:         [yellow]${max(rents):,.0f}[/]")

    # Top metros table
    console.print()
    metro_table = Table(title=f"Listings by Metro (Top {_TOP_METROS_COUNT})", show_lines=True)
    metro_table.add_column("Metro", style="blue")
    metro_table.add_column("Listings", justify="right", style="green")

    for code, count in sorted(metros.items(), key=lambda x: x[1], reverse=True)[:_TOP_METROS_COUNT]:
        metro_table.add_row(code, str(count))

    console.print(metro_table)
    console.print()


# ── markets ──────────────────────────────────────────────────────────────────


@cli.group()
def markets() -> None:
    """Manage market data from RentCast."""
    config.ensure_dirs()


@markets.command("fetch")
@click.option("--zip", "zips", multiple=True, help="Specific zip codes to fetch")
@click.option("--file", "zip_file", type=click.Path(exists=True), help="File containing zip codes")
@click.option("--output", "output_file", type=click.Path(), help="Custom output CSV path")
def markets_fetch(
    zips: tuple[str, ...] | None, zip_file: str | None, output_file: str | None
) -> None:
    """Fetch rent averages for zip codes and export to CSV."""
    import pandas as pd

    from sfr.rentcast import RentCastClient

    # Determine zip codes to fetch
    zip_list: list[str] = list(zips) if zips else []
    if zip_file:
        with open(zip_file, encoding="utf-8") as f:
            zip_list.extend([line.strip() for line in f if line.strip()])

    # fallback to example ones if none provided
    if not zip_list:
        zip_list = ["78701", "78702", "78703", "90210", "10001"]

    if not config.RENTCAST_API_KEY:
        raise click.ClickException(
            "RENTCAST_API_KEY not found. Please set it in your .env file."
        )

    client = RentCastClient()
    all_data: list[dict[str, Any]] = []

    console.print(f"\n[bold cyan]⟳ Fetching market data for {len(zip_list)} zip codes...[/]")

    with console.status("[bold green]Processing...") as status:
        for zip_code in zip_list:
            status.update(f"[bold green]Fetching data for {zip_code}...")
            results = client.get_market_averages(zip_code)
            if results:
                all_data.extend(results)
                console.print(f"  [green]✓[/] {zip_code}")
            else:
                console.print(f"  [red]✗[/] {zip_code} (no data)")

    if not all_data:
        console.print("\n[yellow]No data retrieved. CSV not created.[/]")
        return

    # Export to CSV
    df = pd.DataFrame(all_data)
    if output_file:
        out_path = Path(output_file)
    else:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        out_path = config.MARKETS_DIR / f"rentcast_averages_{timestamp}.csv"

    df.to_csv(out_path, index=False)
    console.print(f"\n[bold green]Success![/] Data exported to [dim]{out_path}[/]")
    console.print(df.head(10))


# ── Helpers ──────────────────────────────────────────────────────────────────


def _print_snapshot_summary(snapshot_id: int, snap: sqlite3.Row) -> None:
    """Print a one-line summary line after a snapshot is ingested."""
    console.print(
        f"  [green]✓ Snapshot #{snapshot_id}[/] — "
        f"{snap['total_listings']} listings across {snap['total_metros']} metros"
    )


def _run_diff(conn: sqlite3.Connection, old_id: int, new_id: int) -> None:
    """Compute, persist, and display a diff between two snapshots."""
    result = compute_diff(conn, old_id, new_id)
    diff_id = persist_diff(conn, result)
    s = result.summary

    console.print(f"\n  [bold]Diff #{diff_id}[/] — Snapshot #{old_id} → #{new_id}")
    console.print(
        f"    [green]+{s.total_added} added[/]  "
        f"[red]-{s.total_removed} removed[/]  "
        f"[yellow]~{s.total_modified} modified[/]  "
        f"({s.total_field_changes} field changes)"
    )

    if s.rent_increases or s.rent_decreases:
        console.print(
            f"    Rent: [red]↑{s.rent_increases}[/] increases, "
            f"[green]↓{s.rent_decreases}[/] decreases "
            f"(avg change: ${s.avg_rent_change:+,.0f})"
        )

    # Fetch listing maps once — avoids N+1 queries when displaying added/removed units
    new_map = db.get_listings_map_for_snapshot(conn, new_id) if result.added else {}
    old_map = db.get_listings_map_for_snapshot(conn, old_id) if result.removed else {}

    # Show added listings
    if result.added:
        console.print(f"\n    [bold green]New listings ({len(result.added)}):[/]")
        for unit in result.added[:_MAX_DIFF_DISPLAY]:
            new_row = new_map.get(unit)
            if new_row:
                console.print(
                    f"      + {unit} — {new_row['address_line1']}, "
                    f"{new_row['city']} {new_row['state']} — "
                    f"${new_row['rent']:,.0f}"
                )
            else:
                console.print(f"      + {unit}")
        if len(result.added) > _MAX_DIFF_DISPLAY:
            console.print(f"      ... and {len(result.added) - _MAX_DIFF_DISPLAY} more")

    # Show removed listings
    if result.removed:
        console.print(f"\n    [bold red]Removed listings ({len(result.removed)}):[/]")
        for unit in result.removed[:_MAX_DIFF_DISPLAY]:
            old_row = old_map.get(unit)
            if old_row:
                console.print(
                    f"      - {unit} — {old_row['address_line1']}, "
                    f"{old_row['city']} {old_row['state']} — "
                    f"${old_row['rent']:,.0f}"
                )
            else:
                console.print(f"      - {unit}")
        if len(result.removed) > _MAX_DIFF_DISPLAY:
            console.print(f"      ... and {len(result.removed) - _MAX_DIFF_DISPLAY} more")

    # Show modified listings
    if result.modified:
        console.print(f"\n    [bold yellow]Modified listings ({len(result.modified)}):[/]")
        shown = 0
        for unit, changes in sorted(result.modified.items()):
            if shown >= _MAX_DIFF_DISPLAY:
                console.print(f"      ... and {len(result.modified) - _MAX_DIFF_DISPLAY} more")
                break
            change_strs = [f"{c.field}: {c.old_value} → {c.new_value}" for c in changes]
            console.print(f"      ~ {unit}: {'; '.join(change_strs)}")
            shown += 1
