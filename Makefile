# Convenience commands. Run `make <target>`, e.g. `make setup`.
# Note: `run` and `eval` point at files we haven't built yet — they'll work
# once we reach those stages.

.PHONY: setup load dbt run test eval

# Install all dependencies into the .venv (creates it if missing).
setup:
	uv sync

# Load raw taxi data from data/raw into the DuckDB warehouse.
load:
	uv run python scripts/load_data.py

# Build the dbt staging models and marts.
dbt:
	./scripts/run_dbt.sh

# Launch the Streamlit web app (built in Stage 2+).
run:
	uv run streamlit run src/ui/app.py

# Run the test suite.
test:
	uv run pytest

# Run the evaluation harness (built in Stage 5).
eval:
	uv run python evals/run_eval.py
