# Display all recipes
default:
    @just --list

# Setup the project (venv and dependencies)
setup:
    uv venv
    uv pip install -e ".[dev]"

# Install standard and dev dependencies
install:
    uv pip install -e ".[dev]"

# Run unit tests
test:
    uv run pytest

# Run linter checks (Ruff)
lint:
    uv run ruff check .

# Auto-format codebase (Ruff)
format:
    uv run ruff format .
    uv run ruff check --fix .

# Run static type checking (MyPy)
typecheck:
    uv run mypy src/ tests/

# Run lint -> typecheck -> test
ci: lint typecheck test

# Remove temporary files and directories
clean:
    rm -rf .venv .mypy_cache .ruff_cache .pytest_cache htmlcov coverage.xml
    find . -type d -name __pycache__ -exec rm -rf {} +

# Run tests in watch mode
watch:
    uv run ptw -- --tb=short
