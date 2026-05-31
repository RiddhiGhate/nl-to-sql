"""Log user thumbs-up/down feedback to a local SQLite table."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "feedback.sqlite"


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS feedback (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            ts        TEXT,
            question  TEXT,
            sql       TEXT,
            answer    TEXT,
            rating    TEXT
        )
        """
    )
    return con


def log_feedback(question: str, sql: str, answer: str, rating: str) -> None:
    """Record one feedback row. `rating` is 'up' or 'down'."""
    con = _connect()
    try:
        con.execute(
            "INSERT INTO feedback (ts, question, sql, answer, rating) VALUES (?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), question, sql, answer, rating),
        )
        con.commit()
    finally:
        con.close()


def count_feedback() -> dict:
    """Return {'up': n, 'down': m} totals (handy for tests/debugging)."""
    con = _connect()
    try:
        rows = con.execute("SELECT rating, count(*) FROM feedback GROUP BY rating").fetchall()
    finally:
        con.close()
    return {rating: n for rating, n in rows}
