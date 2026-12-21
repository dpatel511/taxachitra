"""Parse a MetaPhlAn profile into a tree and check it against its own numbers.

Design: docs/metaphlan-design.md. Format facts: four real profiles read on
2026-11-28 (MetaPhlAn databases mpa_v31_CHOCOPhlAn_201901 and
mpa_vOct22_CHOCOPhlAnSGB_202212) and MetaPhlAn's source, listed in that design.

Values are relative abundances (percent), and a parent row already includes
the rows beneath it. They are kept exactly: parsed as decimals, then stored as
integers in units of 10**-scale percent, where scale is the largest number of
decimal places in the file. Nothing is rounded, summed into a row or
renormalised. A group that has rows beneath it but no row of its own becomes a
placeholder node with no value.

Nothing here raises on bad data. Every line is counted as used, blank, header
or rejected, and every inconsistency is returned as a Problem.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Iterable, Optional

from taxachitra.kraken2 import Problem, utf16_error

RANKS = "kpcofgst"
UNCLASSIFIED_NAMES = ("UNKNOWN", "UNCLASSIFIED")
COLUMNS = ["clade_name", "NCBI_tax_id", "relative_abundance"]
OPTIONAL_COLUMN = "additional_species"
MAX_PLACES = 9
_PART_RE = re.compile(r"^([a-z])__(.*)$")
# At most three exponent digits and 18 taxid digits, so that no value or taxid is too large to
# convert: anything longer is rejected as a problem, not raised.
_NUMBER_RE = re.compile(r"^[0-9]+(\.[0-9]+)?([eE]-?[0-9]{1,3})?$")
_TAXID_RE = re.compile(r"^[0-9]{0,18}$")
_READS_RE = re.compile(r"^#([0-9]+) reads processed$")


@dataclass
class MpaNode:
    key: str  # full clade name; for the unclassified row, its name
    name: str  # part after the rank prefix, as written
    rank: str  # one of RANKS, or "U" for the unclassified row
    line_no: Optional[int]  # None for placeholders
    value: Optional[int]  # units of 10**-scale percent; None for placeholders
    text: Optional[str]  # the value as written
    taxid: Optional[int]  # last part of the taxid path; None if empty or -1
    taxid_path: str = ""
    additional_species: str = ""
    parent: Optional["MpaNode"] = field(default=None, repr=False)
    children: list["MpaNode"] = field(default_factory=list, repr=False)
    status: str = "leaf"  # ok, rounding, mismatch, no_rows_beneath, leaf, placeholder, unclassified
    delta: Optional[int] = None  # value minus nearest listed rows beneath, in units
    exact: Optional[Decimal] = field(default=None, repr=False)


@dataclass
class Profile:
    nodes: list[MpaNode] = field(default_factory=list)  # file rows in file order, then placeholders
    roots: list[MpaNode] = field(default_factory=list)
    by_key: dict[str, MpaNode] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    scale: int = 0
    total: int = 0  # sum of the top-level rows, in units
    lines_total: int = 0
    lines_used: int = 0
    lines_blank: int = 0
    lines_header: int = 0
    lines_rejected: int = 0
    database: Optional[str] = None
    reads_processed: Optional[str] = None
    sample_line: Optional[tuple[str, str]] = None
    other_headers: list[str] = field(default_factory=list)
    rounding_rows: int = 0
    rounding_max: int = 0  # largest |delta| of a rounding row, in units
    sha256: str = ""

    @property
    def unclassified(self) -> Optional[MpaNode]:
        return next((n for n in self.roots if n.rank == "U"), None)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.severity == "error"]

    @property
    def ok(self) -> bool:
        return not self.errors


def format_units(units: int, scale: int) -> str:
    """An exact decimal string, with ``scale`` decimal places, for a value in units."""
    sign = "-" if units < 0 else ""
    digits = str(abs(units)).rjust(scale + 1, "0")
    return sign + (digits if scale == 0 else digits[:-scale] + "." + digits[-scale:])


def read_profile(path: str) -> Profile:
    """Parse the file; ``sha256`` is the hash of the same bytes that were parsed."""
    with open(path, "rb") as fh:
        data = fh.read()
    if error := utf16_error(data):
        problem, count = error
        return Profile(problems=[problem], lines_total=count, lines_rejected=count,
                      sha256=hashlib.sha256(data).hexdigest())
    # newline="" splits on \n, \r and \r\n only, unlike str.splitlines().
    text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline="")
    prof = parse_profile(text)
    prof.sha256 = hashlib.sha256(data).hexdigest()
    return prof


def parse_profile(lines: Iterable[str]) -> Profile:
    prof = Profile()
    headers: list[tuple[int, str]] = []
    columns: Optional[list[str]] = None
    data_seen = False

    for line_no, raw in enumerate(lines, start=1):
        prof.lines_total += 1
        line = raw.rstrip("\r\n")
        if line_no == 1 and line.startswith("\ufeff"):
            # Reported, then read as if absent, so that it is not also a missing header.
            _problem(prof, line_no, "byte_order_mark",
                     "the file starts with a byte order mark (U+FEFF), which MetaPhlAn does not write")
            line = line[1:]
        if any("\udc80" <= c <= "\udcff" for c in line):  # surrogateescape'd byte
            _problem(prof, line_no, "bad_encoding", "line is not valid UTF-8")
            prof.lines_rejected += 1
            continue
        if not line.strip():
            prof.lines_blank += 1
            continue
        if line.startswith("#"):
            if data_seen:
                _problem(prof, line_no, "misplaced_header", "a '#' line after the first data line")
                prof.lines_rejected += 1
            else:
                prof.lines_header += 1
                headers.append((line_no, line))
            continue
        if not data_seen:
            data_seen = True
            columns = _read_headers(prof, headers)
        if columns is None or not _add_row(prof, line, line_no, columns):
            prof.lines_rejected += 1
            continue
        prof.lines_used += 1

    if not data_seen:
        columns = _read_headers(prof, headers)
    if columns is not None and not prof.nodes:
        _problem(prof, None, "empty_report", "no data rows")
    _scale_values(prof)
    _build_tree(prof)
    _check(prof)
    return prof


def _problem(prof: Profile, line_no, code, message, severity="error", delta=None) -> None:
    prof.problems.append(Problem(line_no, code, message, severity, delta))


def _read_headers(prof: Profile, headers: list[tuple[int, str]]) -> Optional[list[str]]:
    """Interpret the header lines; return the data columns, or None if the file is refused."""
    column_at = next((i for i, (_, h) in enumerate(headers) if h.startswith("#clade_name")), None)
    if column_at is None:
        _problem(prof, None, "missing_header", "no '#clade_name' column line before the data")
        return None
    line_no, column_line = headers[column_at]
    columns = column_line[1:].split("\t")
    if columns not in (COLUMNS, COLUMNS + [OPTIONAL_COLUMN]):
        _problem(prof, line_no, "unsupported_table",
                 f"columns {columns!r} are not supported; expected {COLUMNS + [OPTIONAL_COLUMN]!r}")
        return None
    for i, (_, h) in enumerate(headers):
        reads = _READS_RE.match(h)
        if i == column_at:
            continue
        if i == 0 and h.startswith("#mpa_"):
            prof.database = h
        elif reads:
            prof.reads_processed = reads.group(1)
        elif i == column_at - 1 and len(h[1:].split("\t")) == 2:
            first, second = h[1:].split("\t")
            prof.sample_line = (first, second)
        else:
            prof.other_headers.append(h)
    return columns


def _add_row(prof: Profile, line: str, line_no: int, columns: list[str]) -> bool:
    fields = line.split("\t")
    if len(fields) != len(columns):
        _problem(prof, line_no, "field_count",
                 f"expected {len(columns)} tab-separated fields, found {len(fields)}")
        return False
    clade, taxid_path, text = fields[0], fields[1], fields[2]
    extra = fields[3] if len(fields) > 3 else ""

    if clade in UNCLASSIFIED_NAMES:
        if taxid_path != "-1":
            _problem(prof, line_no, "bad_taxid_path", f"{clade} must have taxid -1, found {taxid_path!r}")
            return False
        name, rank, taxid = clade, "U", None
    else:
        parts = clade.split("|")
        matches = [_PART_RE.match(p) for p in parts]
        if not all(m and m.group(1) in RANKS for m in matches):
            _problem(prof, line_no, "bad_clade_name", f"{clade!r} is not a '|'-joined path of x__name parts")
            return False
        if len(parts) > len(RANKS):
            _problem(prof, line_no, "bad_rank_order",
                     f"{clade!r} has {len(parts)} levels; at most {len(RANKS)} ({RANKS[0]}__ to {RANKS[-1]}__)")
            return False
        for depth, m in enumerate(matches):
            if m.group(1) != RANKS[depth] or not m.group(2):
                _problem(prof, line_no, "bad_rank_order",
                         f"part {depth + 1} of {clade!r} must be a non-empty {RANKS[depth]}__ name")
                return False
        ids = taxid_path.split("|")
        if len(ids) != len(parts) or not all(_TAXID_RE.match(i) for i in ids):
            _problem(prof, line_no, "bad_taxid_path",
                     f"taxid path {taxid_path!r} does not match {len(parts)} levels of empty or whole numbers")
            return False
        name, rank = matches[-1].group(2), matches[-1].group(1)
        taxid = int(ids[-1]) if ids[-1] else None

    exact = _number(text)
    if exact is None:
        _problem(prof, line_no, "bad_number",
                 f"relative abundance {text!r} is not a number from 0 to 100 with at most {MAX_PLACES} decimal places")
        return False
    if clade in prof.by_key:
        _problem(prof, line_no, "duplicate_clade",
                 f"{clade!r} already seen on line {prof.by_key[clade].line_no}")
        return False
    if rank == "U":
        other = next((prof.by_key[u] for u in UNCLASSIFIED_NAMES if u in prof.by_key), None)
        if other is not None:
            _problem(prof, line_no, "duplicate_unclassified",
                     f"{clade} on line {line_no} and {other.key} on line {other.line_no}: "
                     "a profile has one unclassified row")
            return False
    node = MpaNode(clade, name, rank, line_no, None, text, taxid, taxid_path, extra, exact=exact)
    prof.nodes.append(node)
    prof.by_key[clade] = node
    return True


def _number(text: str) -> Optional[Decimal]:
    if not _NUMBER_RE.match(text):
        return None
    value = Decimal(text)
    if value > 100 or _places(value) > MAX_PLACES:
        return None
    return value


def _places(value: Decimal) -> int:
    return max(0, -value.as_tuple().exponent)


def _scale_values(prof: Profile) -> None:
    prof.scale = max((_places(n.exact) for n in prof.nodes), default=0)
    for n in prof.nodes:
        n.value = int(n.exact.scaleb(prof.scale))


def _build_tree(prof: Profile) -> None:
    """Link rows by clade name, after all rows are read, so file order does not matter."""
    for node in list(prof.nodes):
        if node.rank == "U" or "|" not in node.key:
            prof.roots.append(node)
            continue
        parts = node.key.split("|")
        missing = []
        for depth in range(len(parts) - 1, 0, -1):
            up = "|".join(parts[:depth])
            if up in prof.by_key:
                break
            missing.append(up)
        for up in reversed(missing):  # shallowest first
            up_parts = up.split("|")
            m = _PART_RE.match(up_parts[-1])
            placeholder = MpaNode(up, m.group(2), m.group(1), None, None, None, None, status="placeholder")
            prof.nodes.append(placeholder)
            prof.by_key[up] = placeholder
            _attach(prof, placeholder)
        _attach(prof, node)
    for node in prof.nodes:
        if node.status == "placeholder":
            beneath = sum(1 for d in _descendants(node) if d.status != "placeholder")
            _problem(prof, None, "missing_row",
                     f"{node.key!r} has no row of its own; {beneath} row{'' if beneath == 1 else 's'} beneath it",
                     severity="warning")


def _attach(prof: Profile, node: MpaNode) -> None:
    if "|" not in node.key:
        prof.roots.append(node)
        return
    node.parent = prof.by_key[node.key.rsplit("|", 1)[0]]
    node.parent.children.append(node)


def _descendants(node: MpaNode):
    stack = list(reversed(node.children))
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _nearest_listed(children: list[MpaNode]) -> list[MpaNode]:
    """Rows beneath, passing through placeholders, without recursion."""
    found, stack = [], list(reversed(children))
    while stack:
        n = stack.pop()
        if n.status == "placeholder":
            stack.extend(reversed(n.children))
        else:
            found.append(n)
    return found


def _check(prof: Profile) -> None:
    listed = [n for n in prof.nodes if n.status != "placeholder"]
    deepest = max((RANKS.index(n.rank) for n in listed if n.rank != "U"), default=-1)
    for n in listed:
        if n.rank == "U":
            n.status = "unclassified"
            continue
        beneath = _nearest_listed(n.children)
        if not beneath:
            if RANKS.index(n.rank) < deepest:
                n.status = "no_rows_beneath"
                _problem(prof, n.line_no, "no_rows_beneath",
                         f"{n.key!r} has no row beneath it, although the file lists rows down to "
                         f"{RANKS[deepest]}__", severity="warning")
            continue
        n.delta = n.value - sum(b.value for b in beneath)
        if abs(n.delta) * 2 <= len(beneath) + 1:
            n.status = "ok" if n.delta == 0 else "rounding"
            if n.delta:
                prof.rounding_rows += 1
                prof.rounding_max = max(prof.rounding_max, abs(n.delta))
        else:
            n.status = "mismatch"
            delta = format_units(n.delta, prof.scale)
            _problem(prof, n.line_no, "clade_mismatch",
                     f"{n.key!r}: {n.text} differs from the rows beneath it "
                     f"({format_units(n.value - n.delta, prof.scale)}) by {delta}",
                     severity="warning", delta=delta)

    top = _nearest_listed(prof.roots)
    prof.total = sum(n.value for n in top)
    hundred = 100 * 10 ** prof.scale
    if top and abs(prof.total - hundred) * 2 > len(top):
        delta = format_units(prof.total - hundred, prof.scale)
        _problem(prof, None, "total_not_100",
                 f"top-level rows sum to {format_units(prof.total, prof.scale)}, not 100",
                 severity="warning", delta=delta)
