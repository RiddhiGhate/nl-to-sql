"""Build a small sampled dataset for the deployed demo.

The full warehouse (~336MB) is too big for GitHub / Streamlit Cloud. This writes
a few small Parquet files into data/sample/ (committed to the repo). At startup
the deployed app builds a lightweight warehouse from these (see
src/data/warehouse.py: ensure_warehouse).

Run locally (needs the full warehouse):  uv run python scripts/build_sample.py
"""

from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FULL_WAREHOUSE = PROJECT_ROOT / "warehouse" / "nyc.duckdb"
SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"

YELLOW_SAMPLE = 100_000
GREEN_SAMPLE = 80_000


def main() -> None:
    if not FULL_WAREHOUSE.exists():
        raise SystemExit("Full warehouse not found. Run `make load` and `make dbt` first.")

    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(FULL_WAREHOUSE), read_only=True)
    try:
        con.execute(
            f"COPY (SELECT * FROM yellow_trips USING SAMPLE {YELLOW_SAMPLE} ROWS) "
            f"TO '{SAMPLE_DIR / 'yellow_sample.parquet'}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY (SELECT * FROM green_trips USING SAMPLE {GREEN_SAMPLE} ROWS) "
            f"TO '{SAMPLE_DIR / 'green_sample.parquet'}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY (SELECT * FROM taxi_zones) "
            f"TO '{SAMPLE_DIR / 'taxi_zones.parquet'}' (FORMAT PARQUET)"
        )
    finally:
        con.close()

    for f in sorted(SAMPLE_DIR.glob("*.parquet")):
        print(f"  {f.name}: {f.stat().st_size / 1e6:.1f} MB")
    print(f"Sample written to {SAMPLE_DIR.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
