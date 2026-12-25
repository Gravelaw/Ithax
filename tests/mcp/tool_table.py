"""Spec 4's "MCP tools" table, read from ``docs/specs/4-content-and-ai.md`` (AKS-115).

Apart from ``mcp_support.py``, which every MCP test imports, so that only the tests that read
the spec run for a change to documents only (``DOCS_TESTS`` in ``scripts/check.sh``; #775).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC_4 = ROOT / "docs" / "specs" / "4-content-and-ai.md"


def spec_4_tool_rows() -> dict[str, tuple[str, list[tuple[str, str]]]]:
    """The "MCP tools" table of spec 4, in its row order: tool name to its Input cell and
    the endpoints of its Calls cell."""
    text = SPEC_4.read_text(encoding="utf-8")
    section = text[text.index("### MCP tools") : text.index("Behaviour an assistant can rely on")]
    rows: dict[str, tuple[str, list[tuple[str, str]]]] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        match = re.fullmatch(r"`(\w+)`", cells[0]) if len(cells) == 4 else None
        if match:
            calls = re.findall(r"`(GET|POST|PUT|PATCH|DELETE) (/v1/[^`?]*)", cells[3])
            rows[match.group(1)] = (cells[1], calls)
    return rows
