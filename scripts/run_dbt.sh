#!/usr/bin/env bash
# Build all dbt models against the DuckDB warehouse.
# Usage: ./scripts/run_dbt.sh   (or: make dbt)
set -euo pipefail

# Run from inside dbt_project/ so the relative warehouse path resolves, and
# use the project-local profiles.yml.
cd "$(dirname "$0")/../dbt_project"
uv run dbt build --profiles-dir .
