"""SQL validation: safety + correctness gate before execution.

The validator:
  1. Parses the SQL with sqlglot (rejects unparseable input).
  2. Allows only a single read-only SELECT statement (blocks DROP/DELETE/etc.
     and stacked statements like "SELECT 1; DROP TABLE x").
  3. Injects a LIMIT if none is present (prevents runaway result sets).
  4. Runs EXPLAIN against DuckDB to catch bad column/table names cheaply.

Returns a ValidationResult so callers get both the verdict and the (possibly
rewritten) safe SQL. In Stage 4 the agent calls this as a tool and recovers
from the errors it reports.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from src.data.warehouse import get_connection

DEFAULT_LIMIT = 1000

# Statement / clause types we never allow.
FORBIDDEN = (
    exp.Drop,
    exp.Delete,
    exp.Update,
    exp.Insert,
    exp.Alter,
    exp.Create,
    exp.TruncateTable,
    exp.Command,  # catches anything sqlglot can't classify (e.g. PRAGMA, CALL)
)

# Root expression types that represent a read-only query.
ALLOWED_ROOTS = (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)


@dataclass
class ValidationResult:
    ok: bool
    sql: str  # the safe (possibly LIMIT-injected) SQL; original if invalid
    error: str | None = None


def validate_sql(sql: str) -> ValidationResult:
    """Validate a SQL string and return the verdict + safe SQL."""
    # 1. Parse. sqlglot.parse returns one entry per statement.
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        return ValidationResult(ok=False, sql=sql, error=f"Could not parse SQL: {e}")

    if len(statements) == 0:
        return ValidationResult(ok=False, sql=sql, error="No SQL statement found.")
    if len(statements) > 1:
        return ValidationResult(
            ok=False, sql=sql, error="Only a single statement is allowed."
        )

    expr = statements[0]

    # 2a. Block forbidden statement/clause types anywhere in the tree.
    forbidden = expr.find(*FORBIDDEN)
    if forbidden is not None:
        return ValidationResult(
            ok=False,
            sql=sql,
            error=f"Statement type not allowed: {forbidden.key.upper()}. Only SELECT queries are permitted.",
        )

    # 2b. The root must be a read-only query.
    if not isinstance(expr, ALLOWED_ROOTS):
        return ValidationResult(
            ok=False, sql=sql, error="Only SELECT queries are permitted."
        )

    # 3. Inject a LIMIT if the top-level query has none.
    if expr.args.get("limit") is None:
        expr = expr.limit(DEFAULT_LIMIT)
    safe_sql = expr.sql(dialect="duckdb")

    # 4. EXPLAIN to catch binding errors (unknown columns/tables) without running.
    con = get_connection(read_only=True)
    try:
        con.execute(f"EXPLAIN {safe_sql}")
    except Exception as e:
        return ValidationResult(ok=False, sql=safe_sql, error=str(e).strip())
    finally:
        con.close()

    return ValidationResult(ok=True, sql=safe_sql, error=None)
