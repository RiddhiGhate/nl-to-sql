"""Eval dashboard page: loads an eval result CSV and visualizes it.

Streamlit auto-discovers files in src/ui/pages/ as extra pages of the app.
Run the main app (`make run`) and pick "Eval Dashboard" in the sidebar.
"""

import glob
import sys
from pathlib import Path

# This file lives in src/ui/pages/, so the project root is 3 levels up.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st

RESULTS_DIR = PROJECT_ROOT / "evals" / "results"

st.set_page_config(page_title="Eval Dashboard", page_icon="📊")
st.title("📊 Eval Dashboard")


def _to_bool(series: pd.Series) -> pd.Series:
    """CSV stores booleans as 'True'/'False' strings (and '' for missing)."""
    return series.map({"True": True, True: True, "False": False, False: False})


# --- pick a results file ---
files = sorted(glob.glob(str(RESULTS_DIR / "eval_*.csv")), key=lambda f: Path(f).stat().st_mtime, reverse=True)
if not files:
    st.info("No eval results yet. Run `make eval` (or `uv run python evals/run_eval.py`).")
    st.stop()

choice = st.selectbox("Result file", files, format_func=lambda f: Path(f).name)
df = pd.read_csv(choice)
df["executed_bool"] = _to_bool(df["executed"])
df["correct_bool"] = _to_bool(df["correct"])
df["latency_s"] = pd.to_numeric(df["latency_s"], errors="coerce")
df["total_tokens"] = pd.to_numeric(df["total_tokens"], errors="coerce")

answerable = df[df["type"] == "answerable"]
judged = df[df["correct_bool"].notna()]

# --- headline metrics ---
c1, c2, c3, c4 = st.columns(4)
exec_acc = answerable["executed_bool"].mean() * 100 if len(answerable) else 0
ans_acc = judged["correct_bool"].mean() * 100 if len(judged) else 0
c1.metric("Execution accuracy", f"{exec_acc:.0f}%")
c2.metric("Answer accuracy", f"{ans_acc:.0f}%")
c3.metric("Avg latency", f"{df['latency_s'].mean():.1f}s")
c4.metric("Avg tokens", f"{df['total_tokens'].mean():.0f}")

# --- accuracy by category ---
st.subheader("Answer accuracy by category")
by_cat = (
    judged.groupby("category")["correct_bool"].mean().mul(100).reset_index(name="accuracy")
)
if len(by_cat):
    fig = px.bar(by_cat, x="category", y="accuracy", range_y=[0, 100], text_auto=".0f")
    st.plotly_chart(fig, use_container_width=True)

# --- latency distribution ---
st.subheader("Latency distribution")
lat = df["latency_s"].dropna()
if len(lat):
    fig2 = px.histogram(lat, nbins=20, labels={"value": "latency (s)"})
    fig2.update_layout(showlegend=False)
    st.plotly_chart(fig2, use_container_width=True)

# --- raw results ---
st.subheader("Per-question results")
cols = ["id", "category", "difficulty", "type", "executed_bool", "correct_bool",
        "latency_s", "total_tokens", "question", "judge_reason"]
st.dataframe(df[[c for c in cols if c in df.columns]], use_container_width=True)
