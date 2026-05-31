"""Tools the agent can call.

Each is a plain function that takes simple arguments and returns a STRING --
the agent reads these strings as observations. They never raise on bad input;
instead they return an error string so the agent can see it and recover.

Tools:
  - inspect_table(table_name)      -> schema + business description
  - get_sample_rows(table_name, n) -> a few real rows
  - validate_sql(sql)              -> "OK ..." or "ERROR: ..."
  - execute_sql(sql)               -> result preview + row count, or error
"""

from __future__ import annotations

from src.data.semantic import SemanticLayer
from src.data.validator import validate_sql as _validate
from src.data.warehouse import get_connection

# Load the semantic layer once and build the set of tables the agent may touch.
_LAYER = SemanticLayer()
_TABLES: dict[str, dict] = {t["name"]: t for t in _LAYER.tables}
_ALLOWED = sorted(_TABLES)


def inspect_table(table_name: str) -> str:
    """Return the columns and business description for one table."""
    table = _TABLES.get(table_name)
    if table is None:
        return f"Unknown table '{table_name}'. Available tables: {', '.join(_ALLOWED)}"

    lines = [f"Table: {table_name}"]
    description = (table.get("description") or "").strip()
    if description:
        lines.append(f"Description: {description}")
    lines.append("Columns:")
    for col in table.get("columns", []):
        col_desc = (col.get("description") or "").strip()
        lines.append(f"  - {col['name']} ({col['type']}): {col_desc}")
    return "\n".join(lines)


def get_sample_rows(table_name: str, n: int = 3) -> str:
    """Return up to n sample rows from a table as text."""
    if table_name not in _TABLES:
        return f"Unknown table '{table_name}'. Available tables: {', '.join(_ALLOWED)}"
    n = max(1, min(int(n), 10))  # clamp to a sane range

    con = get_connection(read_only=True)
    try:
        df = con.execute(f"SELECT * FROM {table_name} LIMIT {n}").df()
    finally:
        con.close()
    return df.to_string(index=False)


def validate_sql(sql: str) -> str:
    """Validate SQL without running it. Returns the safe SQL or an error."""
    result = _validate(sql)
    if result.ok:
        return f"OK. Validated SQL (run this):\n{result.sql}"
    return f"ERROR: {result.error}"


def execute_sql(sql: str, max_rows: int = 20) -> str:
    """Validate then execute SQL, returning a preview and the total row count."""
    result = _validate(sql)
    if not result.ok:
        return f"ERROR: {result.error}"

    con = get_connection(read_only=True)
    try:
        df = con.execute(result.sql).df()
    except Exception as e:
        return f"ERROR: {str(e).strip()}"
    finally:
        con.close()

    total = len(df)
    preview = df.head(max_rows).to_string(index=False)
    return f"Returned {total} row(s). Showing up to {max_rows}:\n{preview}"
