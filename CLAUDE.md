# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does
CLI tool that fetches SFR listing data from the American Avenue API, stores raw JSON
snapshots to disk, validates with Pydantic, persists flattened rows to SQLite, and
computes granular diffs between consecutive snapshots to surface rent changes,
availability changes, and new/removed listings over time. A secondary `markets` subcommand
fetches rental market averages from the RentCast API and exports them to CSV.

## Architecture

```
src/sfr/
  config.py    — paths, API URLs, DEFAULT_HEADERS, TRACKED_FIELDS, ensure_dirs()
  models.py    — Pydantic v2 models mirroring API schema (Metro → Listing → Unit)
  db.py        — SQLite schema + data access layer (no ORM, raw executemany)
  client.py    — HTTP client (httpx), saves raw JSON to data/snapshots/
  snapshot.py  — flattens Pydantic models → dicts, batch-inserts into DB
  diff.py      — compares two snapshot listing maps, emits DiffResult dataclass
  rentcast.py  — RentCastClient for fetching market rent averages by zip code
  cli.py       — Click commands: fetch, import, snapshots, diff, search, stats, markets
```

## Key design decisions
- Listings are **flattened** into SQL columns for query speed; the nested Pydantic models are the source of truth for field names
- Diffs are **keyed on `unit_number`** — the stable natural key from the API
- Raw JSON snapshots saved to `data/snapshots/` for archival alongside SQLite
- No ORM — raw `sqlite3` with `executemany` for batch efficiency
- WAL mode + foreign keys enabled on every connection via `init_db()`
- `listing_lifecycle` table tracks first/last seen timestamps and current status (`active`, `reserved`, `delisted`) per unit across all snapshots — updated via `db.upsert_lifecycle()` on every ingest
- `market_trends` is a SQL view (not a table) joining `markets`, `snapshots`, and `listings`
- DB schema migrations live in `db._migrate()`, called automatically by `init_db()`

## Dev commands
```bash
uv run pytest                          # run all tests
uv run pytest tests/test_diff.py       # run a single test file
uv run pytest -k "test_rent_change"    # run tests matching a pattern
uv run mypy src/ tests/                # strict type checking
uv run ruff check .                    # lint (E, F, I, UP, B, N rules)
uv run ruff format .                   # format
just ci                                # lint → typecheck → test
just watch                             # run tests in watch mode (ptw)
```

## Environment
`RENTCAST_API_KEY` must be set in a `.env` file in the project root for the `sfr markets fetch`
command. The key is loaded via `python-dotenv` at import time in `config.py`. The American Avenue
API requires no key.

## Conventions
- All functions have complete type hints; mypy strict mode must pass
- Import order: stdlib → third-party → local (enforced by ruff `I` rule)
- CLI errors use `raise click.ClickException(...)`, never `sys.exit()` directly
- Library code uses `logging.getLogger(__name__)`, never `print()`
- Magic numbers extracted as module-level `_SCREAMING_SNAKE` constants in `cli.py`
- Directory creation happens in `config.ensure_dirs()`, called at CLI startup — not at import time
- `config.py` constants (paths, URLs, headers, TRACKED_FIELDS) are the single source of truth

## Data layout
```
data/
  sfr.db              — SQLite database (gitignored)
  snapshots/*.json    — raw API responses (gitignored)
  markets/*.csv       — RentCast market average exports (gitignored)
```

## Testing patterns
- Tests use `tmp_path` fixtures and pass `db_path` explicitly to `db.init_db()` / `db.get_connection()` — never touch the real `data/sfr.db`
- CLI tests use Click's `CliRunner` with a `patched_db` fixture that monkeypatches `sfr.db.DB_PATH` and suppresses `ensure_dirs()`
- Test helpers `_make_listing()` / `_make_response()` in `test_diff.py` produce valid API-shaped dicts — reuse this pattern for new tests
