"""DuckDB warehouse helpers: connections and a text schema description.

`get_schema_text()` produces a compact, prompt-friendly listing of tables and
columns that we feed to the LLM so it knows what it can query.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE = PROJECT_ROOT / "warehouse" / "nyc.duckdb"
SAMPLE_DIR = PROJECT_ROOT / "data" / "sample"

# Tables/views worth showing the LLM. We hide the raw staging views and expose
# the friendly trip tables plus the zone lookup and the mart.
DEFAULT_TABLES = ["yellow_trips", "green_trips", "taxi_zones", "daily_zone_stats"]

# Builds daily_zone_stats directly from the raw tables. Mirrors the dbt staging
# filters + mart aggregation so the deployed (dbt-less) app gets the same mart.
_MART_SQL = """
CREATE OR REPLACE TABLE daily_zone_stats AS
WITH trips AS (
    SELECT 'yellow' AS cab_type, tpep_pickup_datetime AS pickup_datetime,
           trip_distance, PULocationID AS pickup_location_id, total_amount
    FROM yellow_trips
    WHERE trip_distance > 0 AND fare_amount >= 0
      AND tpep_pickup_datetime >= '2024-01-01' AND tpep_pickup_datetime < '2024-04-01'
    UNION ALL
    SELECT 'green', lpep_pickup_datetime, trip_distance, PULocationID, total_amount
    FROM green_trips
    WHERE trip_distance > 0 AND fare_amount >= 0
      AND lpep_pickup_datetime >= '2024-01-01' AND lpep_pickup_datetime < '2024-04-01'
)
SELECT cast(t.pickup_datetime AS date) AS trip_date, t.pickup_location_id,
       z.Borough AS borough, z.Zone AS zone, t.cab_type,
       count(*) AS trips, sum(t.total_amount) AS total_revenue,
       avg(t.trip_distance) AS avg_distance
FROM trips t
LEFT JOIN taxi_zones z ON t.pickup_location_id = z.LocationID
GROUP BY 1, 2, 3, 4, 5
"""


def ensure_warehouse() -> None:
    """If the full warehouse is missing but a committed sample exists, build a
    lightweight warehouse from the sample (used on Streamlit Cloud)."""
    if WAREHOUSE.exists() or not SAMPLE_DIR.exists():
        return
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE))
    try:
        con.execute(f"CREATE TABLE yellow_trips AS SELECT * FROM read_parquet('{SAMPLE_DIR / 'yellow_sample.parquet'}')")
        con.execute(f"CREATE TABLE green_trips AS SELECT * FROM read_parquet('{SAMPLE_DIR / 'green_sample.parquet'}')")
        con.execute(f"CREATE TABLE taxi_zones AS SELECT * FROM read_parquet('{SAMPLE_DIR / 'taxi_zones.parquet'}')")
        con.execute(_MART_SQL)
    finally:
        con.close()


def get_connection(read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Open a connection to the warehouse. Read-only by default for safety.
    Builds the warehouse from the sample first if it doesn't exist yet."""
    ensure_warehouse()
    return duckdb.connect(str(WAREHOUSE), read_only=read_only)


def get_schema_text(tables: list[str] | None = None) -> str:
    """Return a plain-text schema description for the given tables.

    Example output:

        Table: taxi_zones
          - LocationID (BIGINT)
          - Borough (VARCHAR)
          ...
    """
    tables = tables or DEFAULT_TABLES
    con = get_connection(read_only=True)
    try:
        blocks = []
        for table in tables:
            rows = con.execute(f"DESCRIBE {table}").fetchall()
            cols = "\n".join(f"  - {name} ({dtype})" for name, dtype, *_ in rows)
            blocks.append(f"Table: {table}\n{cols}")
        return "\n\n".join(blocks)
    finally:
        con.close()


if __name__ == "__main__":
    print(get_schema_text())
