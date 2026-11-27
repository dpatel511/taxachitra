"""Command line. Design: docs/cli-check-design.md."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import traceback
from typing import Optional

from taxachitra import __version__
from taxachitra.kraken2 import read_report

OK, INVALID, USAGE, RUNTIME = 0, 1, 2, 3
EXIT_FOR_STATUS = {"ok": OK, "invalid": INVALID, "unreadable": RUNTIME}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="taxachitra", description="Check taxonomic profiler reports.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    check = commands.add_parser(
        "check", help="check that reports reconcile with their own numbers",
        description="Check that reports reconcile with their own numbers. Exit status: "
                    "0 ok, 1 invalid input, 2 usage error, 3 runtime failure.")
    check.add_argument("--format", required=True, choices=["kraken2", "bracken"],
                       help="kind of report; applies to every FILE")
    check.add_argument("--json", metavar="PATH", help="write a JSON summary to PATH, or '-' for stdout")
    check.add_argument("--quiet", action="store_true",
                       help="print only errors, plus one warning count line per file")
    check.add_argument("files", metavar="FILE", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.json not in (None, "-"):
            if any(_same_file(args.json, f) for f in args.files):
                check.error(f"--json would overwrite an input file: {args.json}")
            # Renaming over a device, FIFO or link would destroy it (as root, even /dev/null).
            if os.path.lexists(args.json) and not stat.S_ISREG(os.lstat(args.json).st_mode):
                check.error(f"--json must name a regular file or a new path (use - for stdout): {args.json}")
        return _run_check(args)
    except Exception:
        traceback.print_exc()
        return RUNTIME


def _run_check(args: argparse.Namespace) -> int:
    status = OK
    entries = []
    for path in args.files:
        entry = _check_file(path, args.format)
        _print_diagnostics(entry, args.quiet)
        entries.append(entry)
        status = max(status, EXIT_FOR_STATUS[entry["status"]])
    if args.json is not None:
        summary = {"format_version": 1, "tool_version": __version__, "inputs": entries}
        try:
            _write_json(summary, args.json)
        except OSError as exc:
            _log(f"{args.json}: error write_failed: {exc}")
            return RUNTIME
    return status


def _same_file(a: str, b: str) -> bool:
    if os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b)):
        return True
    return os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b)


def _write_json(summary: dict, dest: str) -> None:
    """Write to stdout for "-"; otherwise the file at dest is complete or untouched."""
    text = json.dumps(summary, indent=2) + "\n"
    if dest == "-":
        sys.stdout.write(text)
        sys.stdout.flush()
        return
    # open(..., "x") rather than tempfile: the result keeps the usual file permissions.
    tmp = f"{dest}.{os.getpid()}.tmp"
    handle = open(tmp, "x", encoding="utf-8")
    try:
        with handle:
            handle.write(text)
        os.replace(tmp, dest)
    except BaseException:
        os.remove(tmp)
        raise


def _check_file(path: str, fmt: str) -> dict:
    """One entry of the JSON summary's "inputs"; diagnostics are printed from it too."""
    try:
        rep = read_report(path, bracken=fmt == "bracken")
    except OSError as exc:
        problem = {"line": None, "severity": "error", "code": "unreadable",
                   "delta": None, "message": str(exc)}
        return {"path": path, "format": fmt, "status": "unreadable", "lines": None,
                "total": None, "unclassified": None, "errors": 1, "warnings": 0,
                "problems": [problem]}
    unclassified = rep.by_taxid.get(0)
    return {
        "path": path,
        "format": fmt,
        "status": "ok" if rep.ok else "invalid",
        "lines": {"total": rep.lines_total, "used": rep.lines_used,
                  "blank": rep.lines_skipped, "rejected": rep.lines_rejected},
        "total": rep.total,
        "unclassified": None if unclassified is None else unclassified.clade_count,
        "errors": len(rep.errors),
        "warnings": len(rep.problems) - len(rep.errors),
        "problems": [{"line": p.line_no, "severity": p.severity, "code": p.code,
                      "delta": p.delta, "message": p.message} for p in rep.problems],
    }


def _print_diagnostics(entry: dict, quiet: bool) -> None:
    path = entry["path"]
    for p in entry["problems"]:
        if quiet and p["severity"] == "warning":
            continue
        where = path if p["line"] is None else f"{path}:{p['line']}"
        _log(f"{where}: {p['severity']} {p['code']}: {p['message']}")
    if quiet:
        if entry["warnings"]:
            _log(f"{path}: warnings: {entry['warnings']} ({_warning_counts(entry['problems'])})")
    elif entry["lines"] is not None:
        lines = " ".join(f"{k}={v}" for k, v in entry["lines"].items())
        unclassified = "none" if entry["unclassified"] is None else entry["unclassified"]
        _log(f"{path}: {entry['status']}; lines {lines}; total={entry['total']} "
             f"unclassified={unclassified}; errors={entry['errors']} warnings={entry['warnings']}")


def _warning_counts(problems: list[dict]) -> str:
    warnings = [p for p in problems if p["severity"] == "warning"]
    parts = []
    for code in sorted({p["code"] for p in warnings}):
        group = [p for p in warnings if p["code"] == code]
        part = f"{code}: {len(group)}"
        deltas = [abs(p["delta"]) for p in group if p["delta"] is not None]
        if deltas:
            part += f", summed |delta| {sum(deltas)}"
        parts.append(part)
    return "; ".join(parts)


def _log(message: str) -> None:
    print(message, file=sys.stderr)
