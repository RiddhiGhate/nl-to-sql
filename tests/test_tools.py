"""Unit tests for the agent tools. These hit the real warehouse but make no
LLM calls, so they're fast and free."""

from src.agent.tools import (
    execute_sql,
    get_sample_rows,
    inspect_table,
    validate_sql,
)


def test_inspect_table_known():
    out = inspect_table("yellow_trips")
    assert "Table: yellow_trips" in out
    assert "tpep_pickup_datetime" in out


def test_inspect_table_unknown_lists_available():
    out = inspect_table("does_not_exist")
    assert "Unknown table" in out
    assert "yellow_trips" in out  # available tables listed


def test_get_sample_rows():
    out = get_sample_rows("taxi_zones", n=2)
    assert "Borough" in out  # column header present


def test_get_sample_rows_unknown_table():
    assert "Unknown table" in get_sample_rows("nope")


def test_validate_sql_ok():
    out = validate_sql("SELECT count(*) FROM yellow_trips")
    assert out.startswith("OK")


def test_validate_sql_rejects_drop():
    assert validate_sql("DROP TABLE yellow_trips").startswith("ERROR")


def test_execute_sql_returns_rows():
    out = execute_sql("SELECT count(*) AS n FROM taxi_zones")
    assert "Returned" in out
    assert "265" in out  # taxi_zones row count


def test_execute_sql_rejects_unsafe():
    assert execute_sql("DELETE FROM yellow_trips").startswith("ERROR")
