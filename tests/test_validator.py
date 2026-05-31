"""Unit tests for the SQL validator."""

from src.data.validator import DEFAULT_LIMIT, validate_sql


def test_simple_select_is_ok():
    result = validate_sql("SELECT count(*) FROM yellow_trips")
    assert result.ok
    assert result.error is None


def test_limit_is_injected_when_missing():
    result = validate_sql("SELECT * FROM taxi_zones")
    assert result.ok
    assert f"LIMIT {DEFAULT_LIMIT}" in result.sql.upper()


def test_existing_limit_is_preserved():
    result = validate_sql("SELECT * FROM taxi_zones LIMIT 5")
    assert result.ok
    # We should not add a second limit.
    assert result.sql.upper().count("LIMIT") == 1
    assert "LIMIT 5" in result.sql.upper()


def test_drop_is_rejected():
    result = validate_sql("DROP TABLE yellow_trips")
    assert not result.ok
    assert "not allowed" in result.error.lower() or "permitted" in result.error.lower()


def test_delete_is_rejected():
    result = validate_sql("DELETE FROM yellow_trips")
    assert not result.ok


def test_stacked_statements_are_rejected():
    result = validate_sql("SELECT 1; DROP TABLE yellow_trips")
    assert not result.ok


def test_unknown_column_is_caught_by_explain():
    result = validate_sql("SELECT nonexistent_column FROM yellow_trips")
    assert not result.ok
    assert result.error  # DuckDB binding error message


def test_unparseable_sql_is_rejected():
    result = validate_sql("SELECT FROM WHERE)(")
    assert not result.ok
