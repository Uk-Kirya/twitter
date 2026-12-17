#!/bin/sh
set -eu

export DATABASE_URL="${TEST_DATABASE_URL:?Specify the test database}"
export COVERAGE_FILE=/tmp/.coverage
export MYPY_CACHE_DIR=/tmp/.mypy_cache
export RUFF_CACHE_DIR=/tmp/.ruff_cache

ruff check
ruff format --check
mypy
alembic upgrade head
alembic check
pytest -o cache_dir=/tmp/.pytest_cache --cov=app --cov-report=term-missing
