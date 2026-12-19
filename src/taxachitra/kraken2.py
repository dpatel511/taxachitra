"""Parse a Kraken2 report into a tree and reconcile it with its own numbers.

Format source: Kraken2 manual (docs/research.md section 6). Six tab-separated
fields: percentage of fragments in the clade, clade fragments, fragments
assigned directly, rank code, NCBI taxid, name indented by two spaces per
level. The hierarchy is only the indentation.

Reports written with ``--report-minimizer-data`` have eight fields: the minimizer count and
the estimated distinct minimizer count come fourth and fifth (Kraken2 manual, "Distinct
minimizer count information"). They are checked to be whole numbers but not kept; a warning
says so. Every row of a file must have the field count of its first row.

Not supported (reported as a problem, never guessed): ``--use-mpa-style`` reports.

Nothing here raises on bad data. Every input line is counted as used, skipped
or rejected, and every inconsistency is returned as a Problem.

Bracken-written reports use the same six fields but need not reconcile: in
Bracken's sample report some clade counts exceed direct + children
(docs/research.md section 6). Pass ``bracken=True`` to report clade mismatches
as warnings; the caller decides, the format is not guessed. Counts are never
adjusted.

Centrifuge's ``centrifuge-kreport`` (docs/centrifuge-design.md) writes the same six
fields with Kraken 1's rank codes: U, D, K, P, C, O, F, G, S, and ``-`` for every
other rank, root included. Pass ``centrifuge=True`` to accept exactly those codes;
clade mismatches stay errors.
"""

from __future__ import annotations

import codecs
import hashlib
import io
import math
import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

RANK_RE = re.compile(r"^(U|R|D|K|P|C|O|F|G|S)([0-9]*)$")
CENTRIFUGE_RANK_RE = re.compile(r"[UDKPCOFGS-]")  # fullmatch: one character
PCT_TOLERANCE = 0.005 + 1e-9  # the report prints two decimals
MAX_COUNT = 2**63 - 1  # no real read count is larger; also keeps float arithmetic safe
# Numbers as Kraken2 and Bracken write them: ASCII digits, and for the percentage left padding
# and an optional fraction. int() and float() alone would also take signs, underscores,
# surrounding spaces, nan, inf, exponents and digits of other scripts.
DIGITS_RE = re.compile(r"[0-9]+")
PCT_RE = re.compile(r" *[0-9]+(\.[0-9]+)?")
# A byte that is not valid UTF-8, as decoded with errors="surrogateescape".
BAD_BYTE_RE = re.compile(r"[\udc80-\udcff]")


@dataclass
class Problem:
    line_no: Optional[int]  # 1-based; None for whole-report problems
    code: str
    message: str
    severity: str = "error"  # "error" or "warning"
    delta: Optional[int] = None  # clade_mismatch: clade - (direct + children)


@dataclass
class Node:
    line_no: int
    taxid: int
    name: str
    rank: str
    depth: int
    pct: float
    clade_count: int
    direct_count: int
    parent: Optional["Node"] = field(default=None, repr=False)
    children: list["Node"] = field(default_factory=list, repr=False)
    rejected_child: bool = False  # a row beneath it was rejected, so its children cannot be summed


@dataclass
class Report:
    nodes: list[Node] = field(default_factory=list)  # file order
    roots: list[Node] = field(default_factory=list)  # depth-0 rows (U, R)
    by_taxid: dict[int, Node] = field(default_factory=dict)  # first occurrence
    problems: list[Problem] = field(default_factory=list)
    lines_total: int = 0
    lines_used: int = 0
    lines_skipped: int = 0  # blank lines only
    lines_rejected: int = 0
    sha256: str = ""  # of the file's bytes; set by read_report
    columns: Optional[int] = None  # 6, or 8 with minimizer columns; set by the first such row
    centrifuge: bool = False  # rank codes and field count of centrifuge-kreport

    @property
    def total(self) -> int:
        """Total fragments: sum of the clade counts of the top-level rows."""
        return sum(n.clade_count for n in self.roots)

    @property
    def unclassified(self) -> Optional[Node]:
        """The first top-level row with rank code U, whatever its taxid; None if there is none."""
        return next((n for n in self.roots if n.rank == "U"), None)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.severity == "error"]

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_report(lines: Iterable[str], bracken: bool = False, centrifuge: bool = False) -> Report:
    rep = Report(centrifuge=centrifuge)
    stack: list[Node] = []
    # (depth, line) of the last rejected row whose depth is known. Rows deeper than it are its
    # subtree: they are rejected too, never attached to a row that happens to be on the stack.
    barrier: Optional[tuple[int, int]] = None

    for line_no, raw in enumerate(lines, start=1):
        rep.lines_total += 1
        line = raw.rstrip("\r\n")
        if not line.strip():
            rep.lines_skipped += 1
            continue
        # The indentation is plain spaces, readable even when the name holds a bad byte.
        indent = _row_indent(line)
        depth = indent // 2 if indent is not None and indent % 2 == 0 else None
        bad_encoding = BAD_BYTE_RE.search(line) is not None
        if barrier is not None and depth is not None:
            if depth > barrier[0]:
                if bad_encoding:
                    _problem(rep, line_no, "bad_encoding", "line is not valid UTF-8")
                else:
                    _problem(rep, line_no, "parent_rejected",
                             f"row is beneath line {barrier[1]}, which was rejected")
                rep.lines_rejected += 1
                continue
            barrier = None

        if bad_encoding:
            _problem(rep, line_no, "bad_encoding", "line is not valid UTF-8")
            node = None
        else:
            node = _parse_row(line, line_no, rep, stack)
        if node is None:
            rep.lines_rejected += 1
            if depth is not None:
                barrier = (depth, line_no)
                _mark_parent(stack, depth)
                del stack[depth:]
            elif indent is not None:
                # Odd indentation: depth indent // 2 or the next one. Start no cascade, but check
                # neither candidate parent, and close the rows below both depths.
                _mark_parent(stack, indent // 2)
                _mark_parent(stack, indent // 2 + 1)
                del stack[indent // 2 + 1:]
            else:
                # Depth unknown (the name field cannot be found): any row on the stack could be
                # its parent, so none of them is checked against its children.
                for n in stack:
                    n.rejected_child = True
            continue
        rep.lines_used += 1
        rep.nodes.append(node)
        if node.parent is None:
            rep.roots.append(node)
        else:
            node.parent.children.append(node)
        if node.taxid in rep.by_taxid:
            _problem(rep, line_no, "duplicate_taxid",
                     f"taxid {node.taxid} already seen on line "
                     f"{rep.by_taxid[node.taxid].line_no}")
        else:
            rep.by_taxid[node.taxid] = node
        stack[node.depth:] = [node]

    if not rep.nodes:
        _problem(rep, None, "empty_report", "no data rows")
    if rep.columns == 8:
        _problem(rep, None, "minimizer_columns",
                 "the report has Kraken2's two minimizer columns (--report-minimizer-data); "
                 "they were checked to be whole numbers but are not shown", "warning")
    _reconcile(rep, "warning" if bracken else "error")
    return rep


def utf16_error(data: bytes) -> Optional[tuple[Problem, int]]:
    if not data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) or data.startswith(codecs.BOM_UTF32_LE):
        return None
    problem = Problem(1, "bad_encoding", "file looks like UTF-16; convert it to UTF-8 or ASCII")
    # Decode only to count rejected lines: splitting the raw bytes breaks UTF-16 CRLF pairs.
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-16", errors="replace", newline="") as text:
        return problem, sum(1 for _ in text)


def read_report(path: str, bracken: bool = False, centrifuge: bool = False) -> Report:
    """Parse the file; ``sha256`` is the hash of the same bytes that were parsed."""
    with open(path, "rb") as fh:
        data = fh.read()
    if error := utf16_error(data):
        problem, count = error
        return Report(centrifuge=centrifuge, problems=[problem], lines_total=count, lines_rejected=count,
                      sha256=hashlib.sha256(data).hexdigest())
    # newline="" splits on \n, \r and \r\n only, unlike str.splitlines().
    text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline="")
    rep = parse_report(text, bracken, centrifuge)
    rep.sha256 = hashlib.sha256(data).hexdigest()
    return rep


def _problem(rep: Report, line_no, code, message, severity="error", delta=None) -> None:
    rep.problems.append(Problem(line_no, code, message, severity, delta))


def _field_count_ok(fields: list[str], rep: Report) -> bool:
    counts = (6,) if rep.centrifuge else (6, 8)
    return len(fields) in counts and not (rep.columns and len(fields) != rep.columns)


def _row_indent(line: str) -> Optional[int]:
    """Spaces before the name; None when the field count leaves the name field unknown.

    Both layouts (6 and 8 fields) end with the name, so a row of either layout has a known
    indentation, also in a file of the other layout, where it is rejected as field_count.
    """
    fields = line.split("\t")
    if len(fields) not in (6, 8):
        return None
    return len(fields[-1]) - len(fields[-1].lstrip(" "))


def _mark_parent(stack: list[Node], depth: int) -> None:
    """A row rejected at this depth: its count is missing from the nearest row above it."""
    if depth > 0 and stack:
        stack[min(depth, len(stack)) - 1].rejected_child = True


def _parse_row(line: str, line_no: int, rep: Report, stack: list[Node]) -> Optional[Node]:
    fields = line.split("\t")
    if not _field_count_ok(fields, rep):
        expected = (f"{rep.columns} tab-separated fields, as in the first accepted row" if rep.columns
                    else "6 tab-separated fields" if rep.centrifuge
                    else "6 tab-separated fields (8 with minimizer columns)")
        _problem(rep, line_no, "field_count", f"expected {expected}, found {len(fields)}")
        return None
    minimizers = fields[3:5] if len(fields) == 8 else []
    pct_s, clade_s, direct_s, rank, taxid_s, name_field = fields[:3] + fields[-3:]

    try:
        for s in minimizers:
            if not DIGITS_RE.fullmatch(s):
                raise ValueError(f"minimizer count {s!r} is not a whole number")
        if not PCT_RE.fullmatch(pct_s):
            raise ValueError(f"percentage {pct_s!r} is not a decimal number")
        pct = float(pct_s)
        if math.isinf(pct):
            raise ValueError("percentage is too large to read")
        clade = _count(clade_s, "clade count")
        direct = _count(direct_s, "direct count")
        taxid = _count(taxid_s, "taxid", "taxid")
    except ValueError as exc:
        _problem(rep, line_no, "bad_number", str(exc))
        return None

    if not (CENTRIFUGE_RANK_RE.fullmatch(rank) if rep.centrifuge else RANK_RE.match(rank)):
        hint = (" (the rank code of Centrifuge reports, --format centrifuge, and of Kraken 1 reports)"
                if rank == "-" else " (a Kraken2 rank code, --format kraken2)" if RANK_RE.match(rank) else "")
        _problem(rep, line_no, "unknown_rank", f"unrecognised rank code {rank!r}{hint}")
        return None

    name = name_field.lstrip(" ")
    indent = len(name_field) - len(name)
    if not name:
        _problem(rep, line_no, "empty_name", "empty name field")
        return None
    if indent % 2:
        _problem(rep, line_no, "odd_indent", f"indentation of {indent} spaces is not a multiple of 2")
        return None
    depth = indent // 2
    if depth > len(stack):
        _problem(rep, line_no, "indent_jump",
                 f"depth {depth} has no parent (previous row reaches depth {len(stack) - 1})")
        return None

    parent = stack[depth - 1] if depth else None
    rep.columns = len(fields)  # set by the first accepted row, so a rejected row cannot fix it
    return Node(line_no, taxid, name, rank, depth, pct, clade, direct, parent)


def _count(s: str, what: str, short: str = "count") -> int:
    if not DIGITS_RE.fullmatch(s):
        raise ValueError(f"{what} {s!r} is not a whole number")
    digits = s.lstrip("0") or "0"
    # Checked before int(), which refuses strings over Python's own digit limit with its own text.
    if len(digits) > len(str(MAX_COUNT)) or int(digits) > MAX_COUNT:
        raise ValueError(f"{short} is larger than a signed 64-bit integer")
    return int(digits)


def _reconcile(rep: Report, mismatch_severity: str) -> None:
    for n in rep.nodes:
        child_sum = sum(c.clade_count for c in n.children)
        delta = n.clade_count - n.direct_count - child_sum
        if delta and not n.rejected_child:
            _problem(rep, n.line_no, "clade_mismatch",
                     f"{n.name!r} (taxid {n.taxid}): clade count {n.clade_count} != "
                     f"direct {n.direct_count} + children {child_sum} (delta {delta:+d})",
                     severity=mismatch_severity, delta=delta)
        # In Centrifuge "-" is every unranked rank, so only taxid 1 marks root.
        is_root = (n.rank == "-" and n.taxid == 1) if rep.centrifuge else n.rank == "R"
        if n.depth == 0 and n.rank != "U" and not is_root:
            expected = "U, or - with taxid 1 (root)" if rep.centrifuge else "U or R"
            _problem(rep, n.line_no, "unexpected_top_level",
                     f"top-level row {n.name!r}{f' (taxid {n.taxid})' if rep.centrifuge else ''} "
                     f"has rank {n.rank!r}, expected {expected}",
                     severity="warning")

    total = rep.total
    if total:
        for n in rep.nodes:
            expected = 100.0 * n.clade_count / total
            if abs(n.pct - expected) > PCT_TOLERANCE:
                _problem(rep, n.line_no, "pct_mismatch",
                         f"{n.name!r}: percentage {n.pct} != {expected:.4f} "
                         f"(clade {n.clade_count} of total {total})",
                         severity="warning")
