"""Load raw NYC taxi Parquet/CSV files into a local DuckDB warehouse.

Step 1b: loads all downloaded data into three raw tables:
  - yellow_trips : yellow cab trips (all months found)
  - green_trips  : green cab trips (all months found)
  - taxi_zones   : LocationID -> borough/zone lookup

Re-running is safe (CREATE OR REPLACE rebuilds each table from the files).

Run from the project root:  uv run python scripts/load_data.py
"""

from pathlib import Path

import duckdb

# Resolve paths relative to the project root (this file lives in scripts/).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
WAREHOUSE = PROJECT_ROOT / "warehouse" / "nyc.duckdb"


def load_parquet_glob(con: duckdb.DuckDBPyConnection, table: str, pattern: str) -> None:
    """Build `table` from every Parquet file matching `pattern` in data/raw.

    union_by_name=true aligns columns by name, so small schema differences
    between months don't break the load.
    """
    glob = RAW_DIR / pattern
    con.execute(
        f"CREATE OR REPLACE TABLE {table} AS "
        f"SELECT * FROM read_parquet('{glob}', union_by_name=true)"
    )
    count = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(f"  {table:<12} {count:>12,} rows")


def load_zones(con: duckdb.DuckDBPyConnection) -> None:
    """Build the taxi_zones lookup table from the CSV."""
    csv = RAW_DIR / "taxi_zone_lookup.csv"
    con.execute(
        f"CREATE OR REPLACE TABLE taxi_zones AS "
        f"SELECT * FROM read_csv_auto('{csv}')"
    )
    count = con.execute("SELECT count(*) FROM taxi_zones").fetchone()[0]
    print(f"  {'taxi_zones':<12} {count:>12,} rows")


def main() -> None:
    con = duckdb.connect(str(WAREHOUSE))
    print(f"Loading into {WAREHOUSE.relative_to(PROJECT_ROOT)}:")

    load_parquet_glob(con, "yellow_trips", "yellow_tripdata_*.parquet")
    load_parquet_glob(con, "green_trips", "green_tripdata_*.parquet")
    load_zones(con)

    con.close()
    print("Done.")


if __name__ == "__main__":
    main()
