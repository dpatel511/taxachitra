"""The data embedded in the chart page, and the page itself.

Design: docs/chart-design.md and docs/metaphlan-design.md.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Union

from taxachitra import __version__
from taxachitra.kraken2 import Report
from taxachitra.metaphlan import Profile, format_units

WEB = Path(__file__).parent / "web"
SCRIPTS = ("model", "view", "tables", "export", "app")  # inlined in this order, if present

# The JSON escapes are built from chr(92) so that no tool can decode them in this source.
_JSON_ESCAPES = {c: chr(92) + "u%04x" % ord(c) for c in "<>&"}
_PLACEHOLDER = re.compile(r"\{\{(style|data|script)\}\}")


UNITS = {"kraken2": "fragments", "bracken": "count (Bracken estimate)",
         "centrifuge": "reads (a mate pair counts once)", "metaphlan": "relative abundance (%)"}


def build_data(samples: list[tuple[str, Union[Report, Profile]]], fmt: str) -> dict:
    """One record per report row, in file order; values exactly as in the report."""
    return {
        "format_version": 2,
        "tool_version": __version__,
        "format": fmt,
        "samples": [_mpa_sample(name, rep) if isinstance(rep, Profile) else _sample(name, rep, fmt)
                    for name, rep in samples],
    }


def _sample(name: str, rep: Report, fmt: str) -> dict:
    unclassified = rep.by_taxid.get(0)
    return {
        "name": name,
        "sha256": rep.sha256,
        "unit": UNITS[fmt],
        "scale": 0,
        "total": rep.total,
        "unclassified": None if unclassified is None else unclassified.clade_count,
        "lines": {"total": rep.lines_total, "used": rep.lines_used,
                  "blank": rep.lines_skipped, "rejected": rep.lines_rejected},
        "warnings": [{"line": p.line_no, "code": p.code, "delta": p.delta, "message": p.message}
                     for p in rep.problems if p.severity == "warning"],
        "nodes": [[n.taxid, n.name, n.rank, None if n.parent is None else n.parent.line_no,
                   n.clade_count, n.direct_count, n.line_no] for n in rep.nodes],
    }


def _mpa_sample(name: str, prof: Profile) -> dict:
    """Values are integers in units of 10**-scale percent; ``text`` is each value as written.
    Placeholders (groups with no row of their own) have no line, value or text, and ids
    after the file's last line."""
    ids, next_id = {}, prof.lines_total + 1
    for n in prof.nodes:
        if n.line_no is None:
            ids[n.key], next_id = next_id, next_id + 1
        else:
            ids[n.key] = n.line_no
    unclassified = prof.unclassified
    return {
        "name": name,
        "sha256": prof.sha256,
        "unit": UNITS["metaphlan"],
        "scale": prof.scale,
        "total": prof.total,
        "unclassified": None if unclassified is None else unclassified.value,
        "lines": {"total": prof.lines_total, "used": prof.lines_used, "blank": prof.lines_blank,
                  "header": prof.lines_header, "rejected": prof.lines_rejected},
        "warnings": [{"line": p.line_no, "code": p.code, "delta": p.delta, "message": p.message}
                     for p in prof.problems if p.severity == "warning"],
        "database": prof.database,
        "reads_processed": prof.reads_processed,
        "sample_line": None if prof.sample_line is None else list(prof.sample_line),
        "other_headers": len(prof.other_headers),
        "placeholders": sum(1 for n in prof.nodes if n.status == "placeholder"),
        "rounding": {"rows": prof.rounding_rows, "max": format_units(prof.rounding_max, prof.scale)},
        "nodes": [[ids[n.key], n.line_no, n.key, n.taxid, n.name, n.rank,
                   None if n.parent is None else ids[n.parent.key], n.value, n.delta, n.status,
                   n.text, n.taxid_path, n.additional_species] for n in prof.nodes],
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
