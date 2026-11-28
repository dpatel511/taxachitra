"""The data embedded in the chart page, and the page itself. Design: docs/chart-design.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

from taxachitra import __version__
from taxachitra.kraken2 import Report

WEB = Path(__file__).parent / "web"
SCRIPTS = ("model", "view", "tables", "export", "app")  # inlined in this order, if present

# The JSON escapes are built from chr(92) so that no tool can decode them in this source.
_JSON_ESCAPES = {c: chr(92) + "u%04x" % ord(c) for c in "<>&"}
_PLACEHOLDER = re.compile(r"\{\{(style|data|script)\}\}")


def build_data(samples: list[tuple[str, Report]], fmt: str) -> dict:
    """One record per report row, in file order; counts exactly as in the report."""
    return {
        "format_version": 1,
        "tool_version": __version__,
        "format": fmt,
        "samples": [_sample(name, rep) for name, rep in samples],
    }


def _sample(name: str, rep: Report) -> dict:
    unclassified = rep.by_taxid.get(0)
    return {
        "name": name,
        "sha256": rep.sha256,
        "total": rep.total,
        "unclassified": None if unclassified is None else unclassified.clade_count,
        "lines": {"total": rep.lines_total, "used": rep.lines_used,
                  "blank": rep.lines_skipped, "rejected": rep.lines_rejected},
        "warnings": [{"line": p.line_no, "code": p.code, "delta": p.delta, "message": p.message}
                     for p in rep.problems if p.severity == "warning"],
        "nodes": [[n.taxid, n.name, n.rank, None if n.parent is None else n.parent.line_no,
                   n.clade_count, n.direct_count, n.line_no] for n in rep.nodes],
    }


def render_html(data: dict) -> str:
    """The page as text with LF line endings; no external references."""
    text = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    # ensure_ascii already escapes U+2028 and U+2029; these three could end the element.
    for char, escape in _JSON_ESCAPES.items():
        text = text.replace(char, escape)
    style = _web("page.css")
    script = "".join(_web(f"{name}.js") for name in SCRIPTS if (WEB / f"{name}.js").exists())
    if "</style" in style.lower() or "</script" in script.lower():
        raise ValueError("web source would end its own element")
    parts = {"style": style, "data": text, "script": script}
    # One pass, so text inserted for one placeholder is never scanned for another.
    return _PLACEHOLDER.sub(lambda m: parts[m.group(1)], _web("page.html"))


def _web(name: str) -> str:
    # Universal newlines: LF output even from a CRLF working copy.
    return (WEB / name).read_text(encoding="utf-8")
