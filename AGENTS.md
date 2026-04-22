# AGENTS.md

Guidance for AI coding agents working in this repository.

## Fast Start

- Preferred setup: just setup
- Install deps only: just install
- Full validation before handing off changes: just ci
- Individual checks: just lint, just typecheck, just test
- Focused test runs:
  - uv run pytest tests/test_diff.py
  - uv run pytest -k "test_rent_change"

## What This Project Is

CLI pipeline that fetches SFR listings from American Avenue, stores raw JSON snapshots, validates/parses with Pydantic, persists flattened rows to SQLite, and computes diffs across snapshots.

For full architecture and rationale, see [CLAUDE.md](CLAUDE.md).

## Code Map

- [src/sfr/cli.py](src/sfr/cli.py): Click commands (fetch, import, snapshots, diff, search, stats, markets)
- [src/sfr/client.py](src/sfr/client.py): HTTP fetch + raw snapshot writes
- [src/sfr/snapshot.py](src/sfr/snapshot.py): Flattening and ingest
- [src/sfr/diff.py](src/sfr/diff.py): Snapshot-to-snapshot comparison
- [src/sfr/db.py](src/sfr/db.py): SQLite schema, migrations, and data access
- [src/sfr/models.py](src/sfr/models.py): Pydantic API schema mirror
- [src/sfr/config.py](src/sfr/config.py): Paths, URLs, headers, tracked fields
- [src/sfr/rentcast.py](src/sfr/rentcast.py): RentCast market data client

## Repository Conventions (Critical)

- Keep complete type hints on functions. MyPy strict mode is enforced.
- Use import ordering: stdlib, third-party, local.
- CLI errors should raise click.ClickException, not sys.exit.
- Library modules should use logging.getLogger(__name__), not print.
- Do not create directories at import time. Use config.ensure_dirs() at CLI startup.
- Treat config constants as source of truth for paths, API URLs, and tracked fields.
- Keep DB changes in db._migrate() so init_db() applies migrations automatically.
- Preserve raw sqlite3 + executemany approach (no ORM introduction unless requested).

## Testing Rules

- Never use the real data/sfr.db in tests.
- Use tmp_path and pass db_path explicitly to DB helpers.
- Reuse test helper patterns that create API-shaped listing payloads.
- CLI tests should use existing fixtures that patch DB path and suppress ensure_dirs side effects.

See [tests/test_diff.py](tests/test_diff.py) and [tests/test_cli.py](tests/test_cli.py) for examples.

## Data and Environment

- Runtime data layout is documented in [README.md](README.md) and [data/DATABASE.md](data/DATABASE.md).
- RENTCAST_API_KEY in .env is required only for markets-related commands.
- American Avenue fetches do not require an API key.

## Change Scope Guidance

- Keep edits minimal and local to the request.
- Avoid refactoring unrelated areas while implementing a fix.
- If modifying behavior that affects diffs or ingestion, add or update tests in tests/ accordingly.

## Additional References

- [README.md](README.md): setup, CLI usage, examples
- [data/DATABASE.md](data/DATABASE.md): schema and table-level details
- [data/ANALYSIS.md](data/ANALYSIS.md): data analysis notes
