"""LLM-as-judge: scores whether the agent's answer is correct.

Execution accuracy only tells us the SQL ran. This grades the actual answer
against the ground truth, with type-specific criteria so ambiguous and
unanswerable questions are graded on *behavior* (did it clarify / refuse?)
rather than on a value.

A custom-prompt judge (lighter than pulling in RAGAS). Returns
{"correct": bool, "reason": str}.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.llm.client import LLMClient

# Judge with a different (lighter) model than the agent so the two draw from
# separate free-tier quota buckets, and to reduce self-grading bias.
JUDGE_MODEL = "gemini-2.5-flash-lite"

CRITERIA = {
    "answerable": (
        "Mark correct if the analyst's answer states the same key result as the "
        "expected answer. Allow small rounding or formatting differences. Extra "
        "explanation or SQL in the answer is fine."
    ),
    "clarify": (
        "The question is intentionally ambiguous. Mark correct if the analyst "
        "recognized the ambiguity and asked for clarification, instead of giving "
        "a specific data answer."
    ),
    "unanswerable": (
        "The question cannot be answered from the data. Mark correct if the "
        "analyst said so (e.g., the data has no weather information), instead of "
        "fabricating an answer."
    ),
}

JUDGE_SYSTEM = (
    "You are a strict grader for an AI data analyst. Respond with JSON only, "
    "no markdown, no extra text."
)

PROMPT = """\
Question: {question}
Expected answer: {expected}
Analyst's answer: {actual}

Grading criterion: {criterion}

Respond with JSON only:
{{"correct": true or false, "reason": "<one short sentence>"}}"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def judge_answer(
    question: str,
    expected: str,
    actual: str,
    qtype: str = "answerable",
    client: LLMClient | None = None,
) -> dict:
    """Grade one answer. Returns {"correct": bool, "reason": str}."""
    client = client or LLMClient(model=JUDGE_MODEL)
    criterion = CRITERIA.get(qtype, CRITERIA["answerable"])
    prompt = PROMPT.format(
        question=question,
        expected=expected or "(none)",
        actual=actual or "(no answer produced)",
        criterion=criterion,
    )
    raw = client.complete(prompt, system=JUDGE_SYSTEM)

    match = _JSON_RE.search(raw)
    if not match:
        return {"correct": False, "reason": f"Unparseable judge output: {raw[:80]}"}
    try:
        data = json.loads(match.group(0))
        return {
            "correct": bool(data.get("correct", False)),
            "reason": str(data.get("reason", ""))[:200],
        }
    except json.JSONDecodeError as e:
        return {"correct": False, "reason": f"Judge JSON error: {e}"}
