"""Unit tests for the semantic layer loader."""

from src.data.semantic import SemanticLayer


def test_loads_expected_tables():
    layer = SemanticLayer()
    names = {t["name"] for t in layer.tables}
    assert {"yellow_trips", "green_trips", "taxi_zones", "daily_zone_stats"} <= names


def test_every_table_has_columns():
    layer = SemanticLayer()
    for table in layer.tables:
        assert table.get("columns"), f"{table['name']} has no columns"


def test_prompt_includes_business_meaning():
    prompt = SemanticLayer().to_prompt()
    # Key business context the raw schema lacks.
    assert "yellow_trips" in prompt
    assert "payment_type" in prompt
    assert "Credit card" in prompt  # payment_type code meaning
