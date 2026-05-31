"""Streamlit UI driven by the agentic loop.

Type a question -> the agent inspects, validates, and runs SQL -> you see its
answer, the SQL, the data + a chart, the tool trajectory, and can rate it.

Run with:  make run     (or: uv run streamlit run src/ui/app.py)
"""

import os
import sys
from pathlib import Path

# `streamlit run` puts this file's folder (src/ui) on sys.path, not the project
# root, so `import src...` fails. Add the project root so the imports resolve.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st

# On Streamlit Cloud, secrets are configured in the app settings. Bridge them to
# environment variables so the LLM client (which reads os.environ / .env) works.
try:
    for _key in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if _key in st.secrets:
            os.environ.setdefault(_key, str(st.secrets[_key]))
except Exception:
    pass  # no secrets configured (local dev reads .env instead)

from src.agent.graph import (
    get_final_answer,
    get_last_sql,
    get_tool_exchanges,
    run_agent,
)
from src.data.warehouse import get_connection
from src.ui.charts import auto_chart
from src.ui.feedback import log_feedback

st.set_page_config(page_title="NYC Taxi Data Analyst", page_icon="🚕")
st.title("🚕 NYC Taxi Data Analyst")
st.caption("Ask a question in plain English. The agent writes & runs SQL, then shows the answer, data, and a chart.")


def render_result(result: dict) -> None:
    """Render a stored agent result: answer, SQL, data, chart, trajectory, feedback."""
    st.subheader("Answer")
    st.markdown(result["answer"])

    sql = result["sql"]
    if sql:
        st.subheader("SQL")
        st.code(sql, language="sql")
        # Re-run the agent's SQL (a free DuckDB query) to show the data + a chart.
        try:
            con = get_connection()
            df = con.execute(sql).df()
            con.close()
            st.dataframe(df, use_container_width=True)
            fig = auto_chart(df)
            if fig is not None:
                st.plotly_chart(fig, use_container_width=True)
        except Exception as e:
            st.caption(f"(Couldn't re-run SQL for table/chart: {e})")

    exchanges = result["exchanges"]
    with st.expander(f"🔧 Agent trajectory ({len(exchanges)} tool calls)"):
        for i, ex in enumerate(exchanges, 1):
            st.markdown(f"**{i}. `{ex['name']}`**")
            st.json(ex["args"], expanded=False)
            st.code(ex["result"], language="text")

    # --- feedback ---
    st.subheader("Was this answer helpful?")
    up, down, _ = st.columns([1, 1, 8])
    if up.button("👍", key="thumbs_up"):
        log_feedback(result["question"], sql, result["answer"], "up")
        st.session_state["feedback_done"] = "up"
    if down.button("👎", key="thumbs_down"):
        log_feedback(result["question"], sql, result["answer"], "down")
        st.session_state["feedback_done"] = "down"
    if st.session_state.get("feedback_done"):
        st.success("Thanks — your feedback was logged.")


question = st.text_input(
    "Your question",
    placeholder="e.g. Which 3 boroughs had the highest average daily revenue?",
)

if st.button("Ask", type="primary") and question:
    with st.spinner("Agent is thinking…"):
        state = run_agent(question)
    # Store the result so it survives the reruns triggered by feedback buttons.
    st.session_state["result"] = {
        "question": question,
        "answer": get_final_answer(state),
        "sql": get_last_sql(state),
        "exchanges": get_tool_exchanges(state),
    }
    st.session_state.pop("feedback_done", None)

if "result" in st.session_state:
    render_result(st.session_state["result"])
