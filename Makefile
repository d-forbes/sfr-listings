.PHONY: install test lint format typecheck ci clean watch setup

setup:
	uv venv
	uv pip install -e ".[dev]"

install:
	uv pip install -e ".[dev]"

test:
	uv run pytest

lint:
	uv run ruff check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy src/ tests/

ci: lint typecheck test

clean:
	rm -rf .venv .mypy_cache .ruff_cache .pytest_cache htmlcov coverage.xml
	find . -type d -name __pycache__ -exec rm -rf {} +

watch:
	uv run ptw -- --tb=short
