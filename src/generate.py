"""Naive natural-language -> SQL generation (Stage 2).

Deliberately simple: one LLM call with the schema and question. No semantic
layer, no validation, no retries yet. Accuracy here is expected to be modest
(~50-60%); later stages improve it measurably.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from src.llm.client import LLMClient

EXAMPLES_PATH = Path(__file__).resolve().parent.parent / "semantic_layer" / "examples.yaml"

SYSTEM_PROMPT = """\
You are an expert data analyst who writes SQL for a DuckDB database of NYC taxi
trips. Given a database schema and a question, write a single SQL query that
answers it.

Rules:
- Output ONLY the SQL query. No explanation, no markdown code fences.
- Use valid DuckDB SQL syntax.
- Only use tables and columns that appear in the schema.
- When a question is about a place/borough, join trip tables to taxi_zones on
  the location id.
"""

PROMPT_TEMPLATE = """\
Database schema:
{schema}

Here are example questions and the correct SQL for this database:
{examples}

Question: {question}

SQL:"""


def _load_examples() -> str:
    """Load few-shot examples and format them as 'Q / SQL' blocks."""
    data = yaml.safe_load(EXAMPLES_PATH.read_text())
    blocks = []
    for ex in data.get("examples", []):
        sql = " ".join(ex["sql"].split())  # collapse YAML folding into one line
        blocks.append(f"Q: {ex['question']}\nSQL: {sql}")
    return "\n\n".join(blocks)


# Loaded once at import; the examples are static.
FEW_SHOT = _load_examples()

# Matches an opening ```sql / ``` fence and a closing ``` fence.
_FENCE_RE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE)


def _strip_fences(text: str) -> str:
    """Remove surrounding markdown code fences if the model added them."""
    text = text.strip()
    text = _FENCE_RE.sub("", text)
    return text.strip()


def generate_sql(question: str, schema: str, client: LLMClient | None = None) -> str:
    """Turn a natural-language question + schema into a SQL string."""
    client = client or LLMClient()
    prompt = PROMPT_TEMPLATE.format(schema=schema, examples=FEW_SHOT, question=question)
    raw = client.complete(prompt, system=SYSTEM_PROMPT)
    return _strip_fences(raw)
