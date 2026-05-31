"""Pick a sensible Plotly chart for a query result, or None if not chartable.

Heuristic (deliberately simple):
  - need >= 2 rows and >= 2 columns, with at least one numeric column
  - x-axis = the first non-numeric column (label/category/date)
  - line chart if the x column looks like a date/time, else a bar chart
  - cap to the top 25 rows so charts stay readable
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px

MAX_BARS = 25


def auto_chart(df: pd.DataFrame):
    """Return a Plotly figure for df, or None if a chart doesn't make sense."""
    if df is None or df.shape[0] < 2 or df.shape[1] < 2:
        return None

    numeric_cols = df.select_dtypes("number").columns.tolist()
    if not numeric_cols:
        return None

    # x = first non-numeric column if there is one, else the first column.
    non_numeric = [c for c in df.columns if c not in numeric_cols]
    x_col = non_numeric[0] if non_numeric else df.columns[0]
    y_col = next((c for c in numeric_cols if c != x_col), numeric_cols[0])

    plot_df = df.head(MAX_BARS)

    # Treat datetime dtypes or date-ish column names as a time series.
    is_datetime = pd.api.types.is_datetime64_any_dtype(df[x_col])
    looks_like_date = any(k in x_col.lower() for k in ("date", "day", "month", "hour", "time"))

    if is_datetime or looks_like_date:
        return px.line(plot_df, x=x_col, y=y_col, markers=True)
    return px.bar(plot_df, x=x_col, y=y_col)
