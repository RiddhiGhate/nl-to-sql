"""Evaluation harness for the agent.

Runs the agent over the benchmark in test_set.yaml and records, per question:
generated SQL, final answer, whether SQL executed, tool calls, latency, tokens.
Writes a timestamped CSV + a Markdown summary into evals/results/.

Step 5b scores EXECUTION accuracy (did the SQL run?). Answer-correctness via
LLM-as-judge is added in 5c.

Usage:
    uv run python evals/run_eval.py                # full set, default model
    uv run python evals/run_eval.py --limit 3      # smoke test
    uv run python evals/run_eval.py --model gemini-2.5-flash-lite
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

# Allow `python evals/run_eval.py` to find the `src` package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml

from evals.judge import JUDGE_MODEL, judge_answer
from src.agent.graph import (
    build_agent,
    get_final_answer,
    get_token_usage,
    get_tool_exchanges,
    run_agent,
)
from src.llm.client import LLMClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_SET = PROJECT_ROOT / "evals" / "test_set.yaml"
RESULTS_DIR = PROJECT_ROOT / "evals" / "results"

FIELDNAMES = [
    "id", "category", "difficulty", "type", "question", "expected_answer",
    "generated_sql", "answer", "executed", "correct", "judge_reason",
    "num_tool_calls", "tools", "latency_s", "total_tokens", "error",
]


def load_questions() -> list[dict]:
    return yaml.safe_load(TEST_SET.read_text())["questions"]


def _extract_sql(exchanges: list[dict]) -> str:
    """The SQL the agent ultimately ran (last execute_sql, else last validate_sql)."""
    sql = ""
    for ex in exchanges:
        if ex["name"] in ("execute_sql", "validate_sql"):
            sql = ex["args"].get("sql", sql)
    return sql.strip()


def _executed_ok(exchanges: list[dict]) -> bool:
    """True if some execute_sql call returned a non-error result."""
    return any(
        ex["name"] == "execute_sql" and not ex["result"].lstrip().startswith("ERROR")
        for ex in exchanges
    )


def run_one(q: dict, agent, judge_client: LLMClient | None) -> dict:
    """Run the agent on a single question and collect metrics."""
    row = {k: "" for k in FIELDNAMES}
    row.update(
        id=q["id"], category=q["category"], difficulty=q["difficulty"],
        type=q["type"], question=q["question"],
        expected_answer=q.get("expected_answer", ""),
    )
    try:
        start = time.perf_counter()
        state = run_agent(q["question"], agent=agent)
        latency = time.perf_counter() - start

        exchanges = get_tool_exchanges(state)
        answer = get_final_answer(state)
        row.update(
            answer=answer,
            generated_sql=_extract_sql(exchanges),
            executed=_executed_ok(exchanges),
            num_tool_calls=len(exchanges),
            tools=" > ".join(ex["name"] for ex in exchanges),
            latency_s=round(latency, 2),
            total_tokens=get_token_usage(state),
        )
        if judge_client is not None:
            verdict = judge_answer(
                q["question"], q.get("expected_answer", ""), answer,
                q["type"], client=judge_client,
            )
            row["correct"] = verdict["correct"]
            row["judge_reason"] = verdict["reason"]
    except Exception as e:  # keep the run going even if one question explodes
        row["error"] = str(e)[:200]
        row["executed"] = False
    return row


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, round((pct / 100) * (len(s) - 1))))
    return s[k]


def write_outputs(rows: list[dict], model_label: str) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_model = re.sub(r"[^A-Za-z0-9._-]", "_", model_label)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = RESULTS_DIR / f"eval_{safe_model}_{ts}.csv"
    md_path = RESULTS_DIR / f"eval_{safe_model}_{ts}.md"

    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    # --- metrics ---
    answerable = [r for r in rows if r["type"] == "answerable"]
    n_exec_ok = sum(1 for r in answerable if r["executed"])
    exec_acc = (n_exec_ok / len(answerable) * 100) if answerable else 0.0

    judged = [r for r in rows if isinstance(r["correct"], bool)]
    n_correct = sum(1 for r in judged if r["correct"])
    answer_acc = (n_correct / len(judged) * 100) if judged else None

    latencies = [r["latency_s"] for r in rows if isinstance(r["latency_s"], (int, float))]
    tokens = [r["total_tokens"] for r in rows if isinstance(r["total_tokens"], int)]
    avg_latency = statistics.mean(latencies) if latencies else 0.0
    avg_tokens = statistics.mean(tokens) if tokens else 0

    md = [
        f"# Eval summary — model: `{model_label}`",
        f"_Run: {ts}_  ·  {len(rows)} questions",
        "",
        "## Metrics",
        f"- **Execution accuracy** (answerable): **{exec_acc:.0f}%** ({n_exec_ok}/{len(answerable)})",
    ]
    if answer_acc is not None:
        md.append(f"- **Answer accuracy** (judged): **{answer_acc:.0f}%** ({n_correct}/{len(judged)})")
    md += [
        f"- Avg latency: {avg_latency:.2f}s · p90: {_percentile(latencies, 90):.2f}s",
        f"- Avg tokens/query: {avg_tokens:.0f}" if tokens else "- Avg tokens/query: n/a",
        "",
        "## Per-question",
        "| id | category | diff | executed | correct | latency | tokens |",
        "|----|----------|------|----------|---------|---------|--------|",
    ]
    for r in rows:
        ex_mark = "✅" if r["executed"] else "❌"
        co_mark = {True: "✅", False: "❌"}.get(r["correct"], "–")
        md.append(
            f"| {r['id']} | {r['category']} | {r['difficulty']} | {ex_mark} | "
            f"{co_mark} | {r['latency_s']}s | {r['total_tokens']} |"
        )
    md_path.write_text("\n".join(md) + "\n")

    # Print the metrics block (everything up to the per-question table).
    table_start = md.index("## Per-question")
    print("\n" + "\n".join(md[:table_start]))
    print(f"\nWrote {csv_path.relative_to(PROJECT_ROOT)} and {md_path.name}")
    return csv_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N questions")
    parser.add_argument("--model", default=None, help="Gemini model (default: agent default)")
    parser.add_argument("--no-judge", action="store_true", help="Skip LLM-as-judge scoring")
    parser.add_argument("--sleep", type=float, default=0.0,
                        help="Seconds to wait between questions (helps with rate limits)")
    args = parser.parse_args()

    questions = load_questions()
    if args.limit:
        questions = questions[: args.limit]

    agent = build_agent(args.model) if args.model else None
    model_label = args.model or "default"
    judge_client = None if args.no_judge else LLMClient(model=JUDGE_MODEL)

    rows = []
    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q['id']}: {q['question'][:60]}")
        row = run_one(q, agent, judge_client)
        status = "ok" if row["executed"] else (row["error"] or "no-exec")
        print(f"    -> executed={row['executed']} correct={row['correct']} "
              f"latency={row['latency_s']}s tokens={row['total_tokens']} ({status})")
        rows.append(row)
        if args.sleep and i < len(questions):
            time.sleep(args.sleep)

    write_outputs(rows, model_label)


if __name__ == "__main__":
    main()
