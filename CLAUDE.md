# SFR Listings Tracker — Claude Context

## What this project does
CLI tool that fetches SFR listing data from the American Avenue API, stores raw JSON
snapshots to disk, validates with Pydantic, persists flattened rows to SQLite, and
computes granular diffs between consecutive snapshots to surface rent changes,
availability changes, and new/removed listings over time.

## Architecture

```
src/sfr/
  config.py    — paths, API URL, DEFAULT_HEADERS, TRACKED_FIELDS, ensure_dirs()
  models.py    — Pydantic v2 models mirroring API schema (Metro → Listing → Unit)
  db.py        — SQLite schema + data access layer (no ORM, raw executemany)
  client.py    — HTTP client (httpx), saves raw JSON to data/snapshots/
  snapshot.py  — flattens Pydantic models → dicts, batch-inserts into DB
  diff.py      — compares two snapshot listing maps, emits DiffResult dataclass
  cli.py       — Click commands: fetch, import, snapshots, diff, search, stats
```

## Key design decisions
- Listings are **flattened** into SQL columns for query speed; `raw_json` preserves full fidelity per-listing
- Diffs are **keyed on `unit_number`** — the stable natural key from the API
- Raw JSON snapshots saved to `data/snapshots/` for archival alongside SQLite
- No ORM — raw `sqlite3` with `executemany` for batch efficiency
- WAL mode + foreign keys enabled on every connection via `init_db()`

## Dev commands
```bash
uv run pytest              # run tests with coverage (≥80% enforced)
uv run mypy src/ tests/    # strict type checking
uv run ruff check .        # lint (E, F, I, UP, B, N rules)
uv run ruff format .       # format
just ci                    # lint → typecheck → test
```

## Conventions
- All functions have complete type hints; mypy strict mode must pass
- Import order: stdlib → third-party → local (enforced by ruff `I` rule)
- CLI errors use `raise click.ClickException(...)`, never `sys.exit()` directly
- Library code uses `logging.getLogger(__name__)`, never `print()`
- Magic numbers extracted as module-level `_SCREAMING_SNAKE` constants in `cli.py`
- Directory creation happens in `config.ensure_dirs()`, called at CLI startup — not at import time
- `config.py` constants (paths, URL, headers, TRACKED_FIELDS) are the single source of truth

## Data layout
```
data/
  sfr.db              — SQLite database (gitignored)
  snapshots/*.json    — raw API responses (gitignored)
```
