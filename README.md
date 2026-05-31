# 🚕 Agentic Data Analyst over a Warehouse

Ask questions about NYC taxi data in plain English. An LLM **agent** reads a
semantic layer, writes SQL, validates it for safety, runs it against a local
DuckDB warehouse, and answers with data, a chart, and an explanation —
**recovering from its own SQL errors** along the way.

> _Demo GIF placeholder — record a short clip of the app and embed it here._

---

## The problem

Text-to-SQL demos usually fail the moment a question gets real: the model
hallucinates column names, writes unsafe SQL, or returns a wrong answer with
total confidence. This project tackles that with three levers:

1. **A semantic layer** — business meaning (units, code values, which table to
   prefer) injected into the prompt, not just bare column names.
2. **A validation gate** — SQL is parsed, checked for safety (no `DROP`/`DELETE`,
   row limits enforced), and `EXPLAIN`-checked before it ever runs.
3. **An agent loop** — the model has tools and retries: if SQL fails, it reads
   the error, inspects the schema, and tries again instead of giving up.

## Architecture

```mermaid
flowchart TD
    UI["Streamlit UI<br/>(question, SQL, chart, feedback)"] --> AG["LangGraph Agent<br/>(LLM ⇄ tools loop, 6-step limit)"]
    AG -->|LLM calls| LLM["Gemini (swappable)"]
    AG -->|tool calls| TOOLS["Tools:<br/>inspect_table · get_sample_rows<br/>validate_sql · execute_sql"]
    TOOLS --> SEM["Semantic Layer<br/>(tables.yaml)"]
    TOOLS --> VAL["SQL Validator<br/>(sqlglot + EXPLAIN)"]
    TOOLS --> WH[("DuckDB Warehouse")]
    DBT["dbt<br/>staging + marts"] --> WH
```

## Tech stack

| Layer | Choice |
|-------|--------|
| Warehouse | DuckDB (in-process analytical DB) |
| Transformations | dbt (staging models + `daily_zone_stats` mart) |
| Semantic layer | Hand-written YAML |
| Agent framework | LangGraph |
| LLM (dev) | Gemini 2.5 Flash / Flash-Lite (free tier) |
| SQL parsing/validation | sqlglot |
| UI + charts | Streamlit + Plotly |
| Eval | Custom harness + LLM-as-judge |
| Deps / tooling | uv, pytest |

## Quickstart

```bash
# 1. Install dependencies (creates .venv, pins Python 3.11)
make setup

# 2. Add your free Gemini key (https://aistudio.google.com)
cp .env.example .env        # then edit .env and set GEMINI_API_KEY

# 3. Download NYC TLC data into data/raw/ (yellow + green + zone lookup)
#    Yellow/green Jan–Mar 2024 from:
#    https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet  (etc.)
#    https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv

# 4. Load raw data into DuckDB, then build the dbt models
make load
make dbt

# 5. Run the app
make run        # opens http://localhost:8501

# Other commands
make test       # unit tests (validator, semantic layer, tools)
make eval       # run the evaluation harness
```

## Evaluation

The differentiator: quality is **measured**, not asserted. `evals/run_eval.py`
runs the agent over a 42-question benchmark ([evals/test_set.yaml](evals/test_set.yaml))
covering aggregates, filters, time, joins, computations, and deliberately
tricky **ambiguous** (should clarify) and **unanswerable** (should refuse) cases.

For each question it records: generated SQL, answer, **execution accuracy**
(did the SQL run?), **answer accuracy** (LLM-as-judge vs. verified ground truth),
latency, tool calls, and tokens. Results land in `evals/results/` as CSV +
Markdown, and there's a Streamlit **Eval Dashboard** page that charts them.

> **Results (preliminary).** Validated on a small subset; the full 42-question,
> multi-model run is pending a free-tier quota window (Gemini free tier caps at
> ~20 requests/day on `gemini-2.5-flash`). Early numbers on `gemini-2.5-flash-lite`:
> 100% execution & answer accuracy on the first 3 questions, ~3.9s avg latency.
> _Full benchmark numbers and a model comparison (Gemini / Llama-via-Groq /
> Claude Haiku) to be filled in here._

## Design decisions & trade-offs

- **DuckDB over a hosted warehouse** — zero setup, fast on Parquet, runs locally
  and on Streamlit Cloud. Trade-off: single-writer, not for concurrent prod use.
- **Hand-written semantic layer (YAML)** instead of a framework — full control
  and it shows the engineering intent; the cost is manual upkeep as schema grows.
- **LangGraph over plain LangChain** — explicit graph + step limit, easy to trace.
- **Tools return error _strings_, never raise** — so the agent can read failures
  and recover, which is the whole point of "agentic."
- **Validate-before-execute** — safety (`SELECT`-only, auto `LIMIT`) and cheap
  error detection via `EXPLAIN` before touching millions of rows.
- **LLM-as-judge with a different model than the agent** — reduces self-grading
  bias and spreads free-tier quota across buckets.

## Known limitations

- Raw trip tables contain outliers (GPS-error distances, stray timestamps);
  the dbt staging models filter some, but raw-table questions can still skew.
- Free-tier rate limits make full multi-model benchmarking slow.
- Conversation memory (follow-up questions) and Langfuse tracing are not yet wired in.
- Data scope is Jan–Mar 2024 (yellow + green) — questions outside that return empty.

## What I'd do differently

- Add Langfuse tracing from the start for per-run observability.
- Build the eval harness right after the naive baseline (Stage 2) to measure
  every improvement, rather than after the agent.
- Add a small retrieval step to surface only the relevant tables/columns for
  very wide schemas, keeping prompts tight.

## Project status

- [x] Stage 0: Project setup
- [x] Stage 1: Data layer (DuckDB + dbt)
- [x] Stage 2: Naive SQL generator
- [x] Stage 3: Semantic layer + validation
- [x] Stage 4: Agentic loop (LangGraph)  _(Langfuse tracing deferred)_
- [x] Stage 5: Evaluation harness  _(full benchmark numbers pending quota)_
- [ ] Stage 6: Polish, deploy, document  _(in progress)_
