"""Loads the semantic layer (semantic_layer/tables.yaml) and renders it as a
prompt-friendly string for the LLM.

The semantic layer adds *business meaning* on top of the raw schema: what
columns mean, units, code values, and which table to prefer.
"""

from __future__ import annotations

from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = PROJECT_ROOT / "semantic_layer" / "tables.yaml"


class SemanticLayer:
    """In-memory view of the semantic layer YAML."""

    def __init__(self, path: Path | str = DEFAULT_PATH) -> None:
        self.path = Path(path)
        with open(self.path) as f:
            data = yaml.safe_load(f)
        self.tables: list[dict] = data.get("tables", [])

    def to_prompt(self) -> str:
        """Render the semantic layer as text to embed in a prompt."""
        blocks = []
        for table in self.tables:
            lines = [f"Table: {table['name']}"]

            description = (table.get("description") or "").strip()
            if description:
                lines.append(f"  Description: {description}")

            synonyms = table.get("synonyms")
            if synonyms:
                lines.append(f"  Also referred to as: {', '.join(synonyms)}")

            lines.append("  Columns:")
            for col in table.get("columns", []):
                col_desc = (col.get("description") or "").strip()
                lines.append(f"    - {col['name']} ({col['type']}): {col_desc}")

            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)


if __name__ == "__main__":
    print(SemanticLayer().to_prompt())
