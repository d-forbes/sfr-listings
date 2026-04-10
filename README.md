# SFR Listings Tracker

Track and diff [American Avenue](https://www.americanave.com/) Single Family Rental (SFR) listings over time. This project is a robust, production-ready CLI pipeline that ingests daily snapshots, processes changes, and computes granular property lifecycle histories.

## Features
- **Deterministic Snapshots**: Fetch structured listings directly from the API or import custom JSON payloads.
- **Granular Diffs**: Track modifications securely stored in SQLite across multiple tracking dimensions like `rent`, `availability` and `amenities`.
- **High Performance**: Employs raw SQLite in WAL mode alongside Pydantic typing for highly efficient batch data ingestion.
- **Clean Architecture**: Adheres to strict linting (Ruff) and static type analysis (MyPy).

## Architecture Approach

- **SQLite + WAL Mode:** For a local scripting tool tracking diffs, using SQLite natively without the overhead of an ORM allows us to lean completely on `.executemany` parameter bindings, offering maximum insertion efficiency.
- **Pydantic**: Mirrors and validates the external API structure safely before ingesting it into our standardized data model.
- **UV Tooling**: Engineered to utilize `uv` for sub-second virtual environments, test runner coordination, and reproducible builds.

## Fast Setup

This repository uses [uv](https://github.com/astral-sh/uv) to manage environments and dependencies rapidly.

```bash
# 1. Install uv globally
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Setup the project and install all dependencies via the Makefile
make setup
```

## Development & Operations

The project ships with a `Makefile` that wraps `uv run` commands, establishing simple developer ergonomics.

```bash
make install     # Install standard and dev dependencies
make typecheck   # Run static type checking (MyPy strict mode)
make lint        # Run linter checks (Ruff)
make format      # Auto-format codebase (Ruff)
make test        # Run unit tests (Pytest)
make ci          # Run lint -> typecheck -> test
```

## Usage

### Activate virtual environment
```bash
source .venv/bin/activate
```

### Import an existing snapshot
```bash
sfr import all_listings.json
```

### Fetch latest from the API
```bash
# Fetches data, snapshots it, and computes a diff against previous snapshot
sfr fetch
```

### View all snapshots
```bash
sfr snapshots
```

### Diff two snapshots
```bash
# Defaults to diffing the two most recent snapshots
sfr diff

# Or explicitly declare IDs
sfr diff --old 1 --new 2
```

### Accessing Histories and Stats
```bash
# Follow a single unit's pricing and availability over time
sfr search --unit 874046

# View aggregate performance statistics of a snapshot
sfr stats
sfr stats --snapshot 1
```

## Example Output

```
$ sfr fetch
⟳ Fetching listings from API...
  Saved snapshot → 20260408_205041.json
  ✓ Snapshot #4 — 506 listings across 42 metros

  Diff #3 — Snapshot #3 → #4
    +6 added  -13 removed  ~3 modified  (7 field changes)
    Rent: ↑2 increases, ↓1 decreases (avg change: +$45)

    New listings (6):
      + 891234 — 412 Maple St, Austin TX — $1,450
      + 874021 — 88 River Rd, Charlotte NC — $1,295
      ... and 4 more

$ sfr stats
📊 Stats for Snapshot #4

  Total listings:   506
  Total metros:     42
  Available:        506
  Reserved:         0
  Avg rent:         $1,294
  Min rent:         $772
  Max rent:         $2,125

$ sfr search --unit 874046
  History for Unit 874046
  ┌──────────┬─────────────────────┬────────┬───────────┬──────────┐
  │ Snapshot │ Fetched At          │ Rent   │ Available │ Reserved │
  ├──────────┼─────────────────────┼────────┼───────────┼──────────┤
  │        1 │ 2026-04-07 15:51:05 │ $1,100 │ ✓         │ ✗        │
  │        2 │ 2026-04-07 18:22:11 │ $1,100 │ ✓         │ ✗        │
  │        3 │ 2026-04-08 09:14:33 │ $1,150 │ ✓         │ ✗        │
  └──────────┴─────────────────────┴────────┴───────────┴──────────┘
```

## Project Structure

```
src/sfr/
  config.py    — global constants and configuration
  models.py    — strict Pydantic models for API validation
  db.py        — SQLite schema and highly optimized data access
  client.py    — HTTP communication layer
  snapshot.py  — API payload flattening and ingestion engine
  diff.py      — deterministic lifecycle diff calculator
  cli.py       — robust Click CLI entries
```

## Data Storage

By default, all managed assets reside in the `data/` directory at the project root:
- **Database**: `data/sfr.db` — flattened tracking properties locally.
- **Snapshots**: `data/snapshots/*.json` — historic full-fidelity responses.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
