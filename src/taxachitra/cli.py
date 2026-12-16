"""Command line. Design: docs/cli-check-design.md, docs/chart-design.md and docs/metaphlan-design.md."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import traceback
from decimal import Decimal
from typing import Optional, Union

from taxachitra import __version__
from taxachitra.chart import UNITS, build_data, render_html
from taxachitra.kraken2 import Report, read_report
from taxachitra.metaphlan import Profile, format_units, read_profile

OK, INVALID, USAGE, RUNTIME = 0, 1, 2, 3
EXIT_FOR_STATUS = {"ok": OK, "invalid": INVALID, "unreadable": RUNTIME}
MAX_EXACT = 2**53 - 1  # the largest integer the page's JavaScript holds exactly
FORMATS = ["kraken2", "bracken", "centrifuge", "metaphlan"]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="taxachitra",
        description="Check taxonomic profiler reports, and write them as interactive HTML charts.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    check = commands.add_parser(
        "check", help="check that reports reconcile with their own numbers",
        description="Check that reports reconcile with their own numbers. Exit status: "
                    "0 ok, 1 invalid input, 2 usage error, 3 runtime failure.")
    check.add_argument("--format", required=True, choices=FORMATS,
                       help="kind of report; applies to every FILE")
    check.add_argument("--json", metavar="PATH", help="write a JSON summary to PATH, or '-' for stdout")
    check.add_argument("--quiet", action="store_true",
                       help="print only errors, plus one warning count line per file")
    check.add_argument("files", metavar="FILE", nargs="+")
    chart = commands.add_parser(
        "chart", help="write reports as one interactive HTML chart",
        description="Check reports, then write them as one self-contained HTML chart; no chart is "
                    "written unless every report is ok. Exit status: "
                    "0 ok, 1 invalid input, 2 usage error, 3 runtime failure.")
    chart.add_argument("--format", required=True, choices=FORMATS,
                       help="kind of report; applies to every FILE")
    chart.add_argument("-o", dest="output", metavar="PATH", required=True,
                       help="write the HTML to PATH, or '-' for stdout")
    chart.add_argument("--names", metavar="A,B,...",
                       help="sample names, one per FILE, separated by commas (default: file names)")
    chart.add_argument("--json", metavar="PATH", help="write the check summary to PATH, or '-' for stdout")
    chart.add_argument("--quiet", action="store_true",
                       help="print only errors, plus one warning count line per file")
    chart.add_argument("files", metavar="FILE", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            _check_target(check, "--json", args.json, args.files)
            return _run_check(args)
        _check_chart_args(chart, args)
        return _run_chart(args)
    except Exception:
        traceback.print_exc()
        return RUNTIME


def _check_target(parser: argparse.ArgumentParser, flag: str, dest: Optional[str], files: list[str]) -> None:
    if dest in (None, "-"):
        return
    if dest == "":
        parser.error(f"{flag} is empty (use - for stdout)")
    parent = os.path.dirname(dest) or "."
    if not os.path.isdir(parent):
        parser.error(f"{flag}: no such directory: {parent}")
    if any(_same_file(dest, f) for f in files):
        parser.error(f"{flag} would overwrite an input file: {dest}")
    # Renaming over a device, FIFO or link would destroy it (as root, even /dev/null).
    if os.path.lexists(dest) and not stat.S_ISREG(os.lstat(dest).st_mode):
        parser.error(f"{flag} must name a regular file or a new path (use - for stdout): {dest}")


def _check_chart_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Usage errors are found before any report is read."""
    if args.output == "-" and args.json == "-":
        parser.error("-o and --json cannot both be - (stdout)")
    _check_target(parser, "-o", args.output, args.files)
    _check_target(parser, "--json", args.json, args.files)
    if "-" not in (args.output, args.json) and args.json is not None and _same_file(args.output, args.json):
        parser.error(f"-o and --json name the same file: {args.output}")
    infer_names = args.names is None
    if infer_names:
        args.names = [os.path.basename(f) for f in args.files]
    else:
        args.names = args.names.split(",")
        if len(args.names) != len(args.files):
            parser.error(f"--names gives {len(args.names)} names for {len(args.files)} files")
    seen, columns = set(), {}
    for path, name in zip(args.files, args.names):
        if not name:
            if infer_names and os.path.isdir(path):
                parser.error(f"{path} is a directory, not a file")
            parser.error("a sample name is empty")
        if name in seen:
            parser.error(f"duplicate sample name: {name}")
        seen.add(name)
        # The cross-sample TSV writes a tab, carriage return or line feed in a name as a space.
        column = re.sub(r"[\t\r\n]", " ", name)
        if column in columns:
            parser.error(f"sample names {columns[column]!r} and {name!r} would give the same TSV column names")
        columns[column] = name


def _run_check(args: argparse.Namespace) -> int:
    status = OK
    entries = []
    for path in args.files:
        entry, _ = _check_file(path, args.format)
        _print_diagnostics(entry, args.quiet)
        entries.append(entry)
        status = max(status, EXIT_FOR_STATUS[entry["status"]])
    if args.json is not None and not _write_summary(entries, args.json):
        return RUNTIME
    return status


def _write_summary(entries: list[dict], dest: str) -> bool:
    """The JSON summary of check and chart --json; False (after logging) if it cannot be written."""
    summary = {"format_version": 2, "tool_version": __version__, "inputs": entries}
    try:
        _write_text(json.dumps(summary, indent=2) + "\n", dest)
    except OSError as exc:
        _log(f"{dest}: error write_failed: {exc}")
        return False
    return True


def _run_chart(args: argparse.Namespace) -> int:
    status = OK
    entries, samples = [], []
    for path, name in zip(args.files, args.names):
        entry, rep = _check_file(path, args.format)
        if rep is not None and _too_large(rep):
            entry["problems"].append({
                "line": None, "severity": "error", "code": "count_too_large", "delta": None,
                "message": f"a count, a taxid or the total exceeds {MAX_EXACT}, "
                           "the largest the chart holds exactly"})
            entry["errors"] += 1
            entry["status"] = "invalid"
        _print_diagnostics(entry, args.quiet)
        entries.append(entry)
        samples.append((name, rep))
        status = max(status, EXIT_FOR_STATUS[entry["status"]])
    # build_data does not validate, so it only ever sees reports without errors.
    if status == OK:
        try:
            _write_text(render_html(build_data(samples, args.format)), args.output, lf=True)
        except OSError as exc:
            _log(f"{args.output}: error write_failed: {exc}")
            status = RUNTIME
    # Two spellings that neither existed can name one file (a trailing dot on Windows, case on a
    # case-insensitive file system); only now that the chart exists can the file system tell.
    if (args.json not in (None, "-") and args.output != "-" and os.path.exists(args.json)
            and os.path.exists(args.output) and os.path.samefile(args.output, args.json)):
        _log(f"taxachitra chart: error: -o and --json name the same file: {args.output}; "
             "the chart was written and the JSON summary was not")
        return USAGE
    if args.json is not None and not _write_summary(entries, args.json):
        return RUNTIME
    return status


def _too_large(rep: Union[Report, Profile]) -> bool:
    if isinstance(rep, Profile):
        return rep.total > MAX_EXACT or any(
            (n.value or 0) > MAX_EXACT or abs(n.delta or 0) > MAX_EXACT or (n.taxid or 0) > MAX_EXACT
            for n in rep.nodes)
    # The page keys rows by taxid across samples, so a taxid must be exact as well.
    return rep.total > MAX_EXACT or any(
        n.clade_count > MAX_EXACT or n.direct_count > MAX_EXACT or n.taxid > MAX_EXACT for n in rep.nodes)


def _same_file(a: str, b: str) -> bool:
    if os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b)):
        return True
    return os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b)


def _write_text(text: str, dest: str, lf: bool = False) -> None:
    """Write to stdout for "-"; otherwise the file at dest is complete or untouched.

    With lf, the text is written as UTF-8 bytes with its LF line endings on every platform.
    """
    if dest == "-":
        try:
            sys.stdout.flush()
            if lf:
                sys.stdout.buffer.write(text.encode("utf-8"))
                sys.stdout.buffer.flush()
            else:
                sys.stdout.write(text)
                sys.stdout.flush()
        except OSError:
            _discard_stdout()
            raise
        return
    # open(..., "x") rather than tempfile: the result keeps the usual file permissions.
    tmp = f"{dest}.{os.getpid()}.tmp"
    handle = open(tmp, "x", encoding="utf-8", newline="\n" if lf else None)
    try:
        with handle:
            handle.write(text)
        os.replace(tmp, dest)
    except BaseException:
        os.remove(tmp)
        raise


def _discard_stdout() -> None:
    """Point stdout at the null device, as Python's documentation on SIGPIPE advises, so the
    flush at exit cannot fail again on what was not written (and turn status 3 into 120)."""
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull, sys.stdout.fileno())
        finally:
            os.close(devnull)
    except (OSError, ValueError):   # stdout without a file descriptor, for example when captured
        pass


def _check_file(path: str, fmt: str) -> tuple[dict, Optional[Union[Report, Profile]]]:
    """One entry of the JSON summary's "inputs" (diagnostics are printed from it too),
    and the report, or None if the file could not be read."""
    try:
        rep = (read_profile(path) if fmt == "metaphlan"
               else read_report(path, bracken=fmt == "bracken", centrifuge=fmt == "centrifuge"))
    except OSError as exc:
        # Windows can refuse an attempt to open a directory with PermissionError.
        is_directory = isinstance(exc, IsADirectoryError) or (
            isinstance(exc, PermissionError) and os.path.isdir(path))
        message = "is a directory, not a file" if is_directory else str(exc)
        problem = {"line": None, "severity": "error", "code": "unreadable",
                   "delta": None, "message": message}
        return {"path": path, "format": fmt, "unit": UNITS[fmt], "status": "unreadable", "lines": None,
                "total": None, "unclassified": None, "errors": 1, "warnings": 0,
                "problems": [problem]}, None
    entry = {"path": path, "format": fmt, "unit": UNITS[fmt], "status": "ok" if rep.ok else "invalid"}
    if isinstance(rep, Profile):
        unclassified = rep.unclassified
        entry.update({
            "lines": {"total": rep.lines_total, "used": rep.lines_used, "blank": rep.lines_blank,
                      "header": rep.lines_header, "rejected": rep.lines_rejected},
            "total": format_units(rep.total, rep.scale),
            "unclassified": None if unclassified is None else unclassified.text,
        })
    else:
        unclassified = rep.by_taxid.get(0)
        entry.update({
            "lines": {"total": rep.lines_total, "used": rep.lines_used, "blank": rep.lines_skipped,
                      "header": 0, "rejected": rep.lines_rejected},
            "total": rep.total,
            "unclassified": None if unclassified is None else unclassified.clade_count,
        })
    entry.update({
        "errors": len(rep.errors),
        "warnings": len(rep.problems) - len(rep.errors),
        "problems": [{"line": p.line_no, "severity": p.severity, "code": p.code,
                      "delta": p.delta, "message": p.message} for p in rep.problems],
    })
    if isinstance(rep, Profile):
        entry.update({
            "database": rep.database,
            "reads_processed": rep.reads_processed,
            "sample_line": None if rep.sample_line is None else list(rep.sample_line),
            "placeholders": sum(1 for n in rep.nodes if n.status == "placeholder"),
            "rounding": {"rows": rep.rounding_rows, "max": format_units(rep.rounding_max, rep.scale)},
        })
    return entry, rep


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
        mpa = entry["format"] == "metaphlan"
        lines = " ".join(f"{k}={v}" for k, v in entry["lines"].items() if mpa or k != "header")
        unclassified = "none" if entry["unclassified"] is None else entry["unclassified"]
        extra = ""
        if mpa:
            rounding = entry["rounding"]
            extra = f"placeholders={entry['placeholders']} rounding={rounding['rows']} (max {rounding['max']}); "
        _log(f"{path}: {entry['status']}; lines {lines}; total={entry['total']} "
             f"unclassified={unclassified}; {extra}errors={entry['errors']} warnings={entry['warnings']}")


def _warning_counts(problems: list[dict]) -> str:
    warnings = [p for p in problems if p["severity"] == "warning"]
    parts = []
    for code in sorted({p["code"] for p in warnings}):
        group = [p for p in warnings if p["code"] == code]
        part = f"{code}: {len(group)}"
        # MetaPhlAn deltas are exact decimal strings; Kraken2 and Bracken deltas are integers.
        deltas = [abs(Decimal(p["delta"]) if isinstance(p["delta"], str) else p["delta"])
                  for p in group if p["delta"] is not None]
        if deltas:
            part += f", summed |delta| {sum(deltas)}"
        parts.append(part)
    return "; ".join(parts)


def _log(message: str) -> None:
    print(message, file=sys.stderr)
