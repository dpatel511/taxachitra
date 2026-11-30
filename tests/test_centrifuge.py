"""Centrifuge's Kraken-style report (centrifuge-kreport), read with --format centrifuge.

Format facts: docs/centrifuge-design.md. Expected numbers are written by hand from the
synthetic input, not taken from another converter's output.
"""

import json
from pathlib import Path

import pytest

from taxachitra.cli import main
from taxachitra.kraken2 import parse_report, read_report
from test_chart_data import embedded

DATA = Path(__file__).parent / "data"
BASIC = DATA / "synthetic_basic.centrifuge"


def tsv(*rows):
    return "\n".join("\t".join(map(str, r)) for r in rows) + "\n"


def codes(rep, severity="error"):
    return sorted(p.code for p in rep.problems if p.severity == severity)


def test_basic_file_totals_and_accounting():
    rep = read_report(BASIC, centrifuge=True)
    assert rep.ok and rep.problems == []
    assert (rep.lines_total, rep.lines_used, rep.lines_skipped, rep.lines_rejected) == (19, 19, 0, 0)
    assert rep.total == 1000
    assert [(n.taxid, n.rank, n.clade_count, n.direct_count) for n in rep.roots] == [
        (0, "U", 100, 100), (1, "-", 900, 10)]
    assert rep.by_taxid[131567].parent.taxid == 1 and rep.by_taxid[131567].rank == "-"
    assert rep.by_taxid[83333].parent.taxid == 562 and rep.by_taxid[83333].depth == 9
    assert rep.by_taxid[12908].clade_count == 0
    assert [n.rank for n in rep.nodes if n.name == "Bacillota"] == ["P", "C"]


@pytest.mark.parametrize("rank", ["R", "R1", "G1", "S2", "X", "", "--"])
def test_ranks_centrifuge_never_writes_are_rejected(rank):
    rep = parse_report(tsv(("100.00", 10, 10, "-", 1, "root"), ("100.00", 10, 10, rank, 2, "  x")).splitlines(True),
                       centrifuge=True)
    assert "unknown_rank" in codes(rep)
    assert rep.lines_rejected == 1


@pytest.mark.parametrize("rank, named", [("R", True), ("R1", True), ("G1", True), ("X", False), ("--", False)])
def test_kraken2_rank_code_under_centrifuge_names_the_kraken2_format(rank, named):
    rep = parse_report(tsv(("100.00", 10, 10, rank, 1, "root")).splitlines(True), centrifuge=True)
    [p] = [p for p in rep.problems if p.code == "unknown_rank"]
    assert ("--format kraken2" in p.message) == named


@pytest.mark.parametrize("bracken", [False, True])
def test_dash_under_kraken2_or_bracken_names_the_centrifuge_format(bracken):
    rep = parse_report(tsv(("100.00", 10, 10, "-", 1, "root")).splitlines(True), bracken=bracken)
    assert codes(rep) == ["empty_report", "unknown_rank"]
    [p] = [p for p in rep.problems if p.code == "unknown_rank"]
    assert "--format centrifuge" in p.message and "Kraken 1" in p.message


# "-" is every unranked rank in Centrifuge, so only taxid 1 marks it as root; an excerpt that
# starts below root is flagged.
@pytest.mark.parametrize("rank, taxid, name", [("D", 2, "Bacteria"), ("-", 131567, "cellular organisms")])
def test_unexpected_top_level_row_is_a_warning(rank, taxid, name):
    rep = parse_report(tsv(("100.00", 10, 10, rank, taxid, name)).splitlines(True), centrifuge=True)
    assert rep.ok and codes(rep, "warning") == ["unexpected_top_level"]
    assert "expected U, or - with taxid 1 (root)" in rep.problems[0].message


def test_mismatch_is_an_error():
    rep = parse_report(tsv(("100.00", 10, 5, "-", 1, "root")).splitlines(True), centrifuge=True)
    assert codes(rep) == ["clade_mismatch"] and not rep.ok


def test_minimizer_columns_are_not_centrifuge():
    rep = parse_report(tsv(("100.00", 10, 10, 5, 4, "-", 1, "root")).splitlines(True), centrifuge=True)
    assert codes(rep) == ["empty_report", "field_count"]
    assert "expected 6 tab-separated fields, found 8" in rep.problems[0].message


def test_numbers_are_read_strictly():
    rep = parse_report(tsv(("100.00", "1_0", 10, "-", 1, "root")).splitlines(True), centrifuge=True)
    assert codes(rep) == ["bad_number", "empty_report"]


# --- commands -----------------------------------------------------------------

UNIT = "reads (a mate pair counts once)"


def test_check_json_states_format_and_unit(capsys):
    assert main(["check", "--format", "centrifuge", "--json", "-", str(BASIC)]) == 0
    [entry] = json.loads(capsys.readouterr().out)["inputs"]
    assert (entry["format"], entry["unit"], entry["status"], entry["total"], entry["unclassified"]) == (
        "centrifuge", UNIT, "ok", 1000, 100)


def test_check_refuses_a_centrifuge_report_as_kraken2(capsys):
    assert main(["check", "--format", "kraken2", str(BASIC)]) == 1
    assert "--format centrifuge" in capsys.readouterr().err


def test_chart_page_data_states_format_and_unit(tmp_path):
    out = tmp_path / "c.html"
    assert main(["chart", "--format", "centrifuge", "--quiet", "-o", str(out), str(BASIC)]) == 0
    data = embedded(out.read_text(encoding="utf-8"))
    [s] = data["samples"]
    assert (data["format_version"], data["format"], s["unit"], s["total"]) == (2, "centrifuge", UNIT, 1000)
    assert s["nodes"][1] == [1, "root", "-", None, 900, 10, 2]
