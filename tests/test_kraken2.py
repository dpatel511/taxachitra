"""Kraken2 report parsing and reconciliation.

Expected numbers are written by hand from the synthetic input files, not taken
from another converter's output.
"""

from pathlib import Path

import pytest

from taxachitra.kraken2 import parse_report, read_report

DATA = Path(__file__).parent / "data"


def tsv(*rows):
    return "\n".join("\t".join(map(str, r)) for r in rows) + "\n"


def codes(rep, severity="error"):
    return sorted(p.code for p in rep.problems if p.severity == severity)


# --- the synthetic file on disk -------------------------------------------

def test_basic_file_totals_and_accounting():
    rep = read_report(DATA / "synthetic_basic.kreport")
    assert rep.ok and rep.problems == []
    assert (rep.lines_total, rep.lines_used, rep.lines_skipped, rep.lines_rejected) == (10, 10, 0, 0)
    assert rep.total == 1000
    assert rep.by_taxid[0].clade_count == 200      # unclassified
    assert rep.by_taxid[1].clade_count == 800      # root
    assert rep.by_taxid[2].clade_count == 600      # Bacteria
    assert rep.by_taxid[2759].clade_count == 190   # Eukaryota
    assert rep.by_taxid[562].direct_count == 200


def test_basic_file_tree_and_numbered_rank():
    rep = read_report(DATA / "synthetic_basic.kreport")
    k12 = rep.by_taxid[83333]
    assert k12.rank == "S1" and k12.parent is rep.by_taxid[562]
    assert [r.taxid for r in rep.roots] == [0, 1]
    assert [c.taxid for c in rep.by_taxid[2].children] == [1224, 1239]


# --- input quirks that must not lose rows ---------------------------------

def test_last_line_without_newline_is_counted():
    text = (DATA / "synthetic_basic.kreport").read_text().rstrip("\n")
    rep = parse_report(text.split("\n"))
    assert rep.lines_used == 10 and rep.by_taxid[2759].clade_count == 190


def test_crlf_line_endings():
    text = (DATA / "synthetic_basic.kreport").read_text().replace("\n", "\r\n")
    rep = parse_report(text.splitlines(keepends=True))
    assert rep.ok and rep.lines_used == 10 and rep.total == 1000


@pytest.mark.parametrize("odd", [chr(0x0C), chr(0x2028)])
def test_form_feed_or_line_separator_in_name_is_not_a_line_break(tmp_path, odd):
    text = tsv((100.0, 5, 0, "R", 1, "root"), (100.0, 5, 5, "S", 562, f"  E{odd}coli"))
    assert len(text.splitlines()) == 3      # str.splitlines would break this row in two
    p = tmp_path / "r"
    p.write_bytes(text.encode("utf-8"))
    rep = read_report(p)
    assert (rep.lines_total, rep.lines_used) == (2, 2)
    assert rep.by_taxid[562].name == f"E{odd}coli"


def test_blank_lines_are_skipped_and_counted():
    rep = parse_report(["\n"] + tsv((100.0, 5, 5, "R", 1, "root")).splitlines(True) + ["   \n"])
    assert (rep.lines_total, rep.lines_used, rep.lines_skipped) == (3, 1, 2)
    assert rep.ok


# --- cases that must be handled explicitly ---------------------------------

def test_single_leaf_holds_100_percent():
    # KrakenTools #110 / taxprofiler #746: the leaf count must stay 100, not 0.
    rep = parse_report(tsv(
        ("100.00", 100, 0, "R", 1, "root"),
        ("100.00", 100, 100, "S", 562, "  Escherichia coli"),
    ).splitlines(True))
    assert rep.ok and rep.total == 100
    assert rep.by_taxid[562].clade_count == 100
    assert rep.by_taxid[1].direct_count == 0


def test_report_without_unclassified_row():
    rep = parse_report(tsv(
        ("100.00", 50, 0, "R", 1, "root"),
        ("100.00", 50, 50, "G", 561, "  Escherichia"),
    ).splitlines(True))
    assert rep.ok and rep.total == 50 and 0 not in rep.by_taxid


def test_unclassified_is_the_top_level_u_row_only():
    # #64: a nested row with taxid 0 is not the unclassified row; the top-level U row is,
    # whatever its taxid.
    nested = parse_report(tsv(
        ("100.00", 100, 0, "R", 1, "root"),
        ("100.00", 100, 90, "D", 2, "  Bacteria"),
        ("10.00", 10, 10, "S", 0, "    weird zero taxid"),
    ).splitlines(True))
    assert nested.ok and nested.unclassified is None
    top_s = parse_report(tsv(("40.00", 4, 4, "S", 0, "zero"), ("60.00", 6, 6, "R", 1, "root")).splitlines(True))
    assert codes(top_s, "warning") == ["unexpected_top_level"] and top_s.unclassified is None
    u7 = parse_report(tsv(("40.00", 4, 4, "U", 7, "unclassified"), ("60.00", 6, 6, "R", 1, "root")).splitlines(True))
    assert u7.ok and u7.unclassified.clade_count == 4


def test_same_name_at_different_ranks_kept_apart():
    rep = parse_report(tsv(
        ("100.00", 10, 0, "R", 1, "root"),
        ("100.00", 10, 0, "P", 100, "  Actinobacteria"),
        ("100.00", 10, 10, "C", 200, "    Actinobacteria"),
    ).splitlines(True))
    assert rep.ok
    assert rep.by_taxid[100].rank == "P" and rep.by_taxid[200].rank == "C"
    assert rep.by_taxid[200].parent is rep.by_taxid[100]
    assert len(rep.nodes) == 3


def test_zero_count_rows_are_kept():
    rep = parse_report(tsv(
        ("100.00", 10, 10, "R", 1, "root"),
        ("0.00", 0, 0, "D", 2, "  Bacteria"),
    ).splitlines(True))
    assert rep.ok and rep.lines_used == 2 and rep.by_taxid[2].clade_count == 0


# --- problems are reported, not repaired ----------------------------------

def test_clade_mismatch_is_an_error():
    rep = parse_report(tsv(
        ("100.00", 10, 0, "R", 1, "root"),
        ("100.00", 9, 9, "S", 562, "  Escherichia coli"),   # root says 10, children give 9
    ).splitlines(True))
    assert not rep.ok and codes(rep) == ["clade_mismatch"]
    assert rep.lines_used == 2                       # rows still counted, not dropped


def test_bracken_clade_mismatch_is_a_warning_with_delta():
    # The Bracken sample report has clade counts above direct + children
    # (docs/research.md section 6); here root holds 3 reads no row accounts for.
    rep = parse_report(tsv(
        ("100.00", 100, 0, "R", 1, "root"),
        ("97.00", 97, 97, "S", 562, "  Escherichia coli"),
    ).splitlines(True), bracken=True)
    assert rep.ok
    [warning] = rep.problems
    assert (warning.code, warning.severity, warning.line_no) == ("clade_mismatch", "warning", 1)
    assert warning.delta == 3                        # clade - (direct + children)
    assert "delta +3" in warning.message
    assert rep.by_taxid[1].clade_count == 100        # the file's number is kept


def test_bracken_negative_delta_keeps_its_sign():
    rep = parse_report(tsv(
        ("100.00", 10, 0, "R", 1, "root"),
        ("120.00", 12, 12, "S", 562, "  Escherichia coli"),
    ).splitlines(True), bracken=True)
    [warning] = [p for p in rep.problems if p.code == "clade_mismatch"]
    assert warning.severity == "warning" and warning.delta == -2


def test_kraken2_clade_mismatch_error_carries_delta():
    rep = parse_report(tsv(
        ("100.00", 100, 0, "R", 1, "root"),
        ("97.00", 97, 97, "S", 562, "  Escherichia coli"),
    ).splitlines(True))
    assert not rep.ok and [p.delta for p in rep.errors] == [3]


def test_bracken_mode_does_not_soften_other_errors():
    rep = parse_report(tsv(
        ("100.00", 10, 10, "R", 1, "root"),
        ("100.00", 10, "S", "S", 562, "  x"),
    ).splitlines(True), bracken=True)
    assert not rep.ok and codes(rep) == ["bad_number"]


def test_read_report_passes_bracken_flag(tmp_path):
    path = tmp_path / "sample.bracken.report"
    path.write_text(tsv(
        ("100.00", 100, 0, "R", 1, "root"),
        ("97.00", 97, 97, "S", 562, "  Escherichia coli"),
    ))
    assert read_report(path, bracken=True).ok
    assert not read_report(path).ok                  # the file name decides nothing


def test_non_utf8_line_is_rejected_not_raised(tmp_path):
    path = tmp_path / "latin1.kreport"
    path.write_bytes(b"100.00\t10\t10\tR\t1\troot\n"
                     b"0.00\t0\t0\tS\t562\t  caf\xe9\n")   # Latin-1 byte in a name
    rep = read_report(path)
    assert not rep.ok and codes(rep) == ["bad_encoding"]
    assert (rep.lines_total, rep.lines_used, rep.lines_rejected) == (2, 1, 1)
    assert rep.problems[0].line_no == 2


def test_oversized_count_is_rejected_not_raised(tmp_path):
    huge = "1" + "0" * 400                              # too large for the percentage check's float
    path = tmp_path / "huge.kreport"
    path.write_bytes(f"100.00\t10\t10\tR\t1\troot\n0.00\t{huge}\t0\tS\t562\t  x\n".encode())
    rep = read_report(path)
    assert codes(rep) == ["bad_number"]
    assert (rep.lines_used, rep.lines_rejected, rep.problems[0].line_no) == (1, 1, 2)


def test_largest_accepted_count_is_signed_64_bit():
    big, over = 2**63 - 1, 2**63
    assert parse_report([f"100.00\t{big}\t{big}\tR\t1\troot\n"]).ok
    assert codes(parse_report([f"100.00\t{over}\t{over}\tR\t1\troot\n"])) == ["bad_number", "empty_report"]


def test_non_ascii_utf8_name_is_kept(tmp_path):
    path = tmp_path / "utf8.kreport"
    path.write_bytes("100.00\t10\t10\tR\t1\tcafé\n".encode("utf-8"))
    rep = read_report(path)
    assert rep.ok and rep.by_taxid[1].name == "café"


def test_percentage_mismatch_is_only_a_warning():
    rep = parse_report(tsv(
        ("99.00", 10, 10, "R", 1, "root"),
    ).splitlines(True))
    assert rep.ok and codes(rep, "warning") == ["pct_mismatch"]


@pytest.mark.parametrize("row, code", [
    (("100.00", 10, "S", 10, 562, "x"), "bad_number"),              # Bracken #105-style: rank in a count column
    (("100.00", 10, 10, "X", 562, "  x"), "unknown_rank"),
    (("100.00", 10, 10, "S", 562, "   x"), "odd_indent"),
    (("100.00", 10, 10, "S", 562, "      x"), "indent_jump"),
    (("100.00", 10, 10, "S", 562, "  "), "empty_name"),
    (("100.00", -1, 0, "S", 562, "  x"), "bad_number"),
    (("100.00", 10, 10, "S", 562, "  x", "extra"), "field_count"),
])
def test_bad_row_is_rejected_and_accounted(row, code):
    good = ("100.00", 10, 0, "R", 1, "root")
    rep = parse_report(tsv(good, row).splitlines(True))
    assert code in codes(rep)
    assert not rep.ok
    assert (rep.lines_used, rep.lines_rejected) == (1, 1)
    assert rep.lines_used + rep.lines_skipped + rep.lines_rejected == rep.lines_total


# Python's int() and float() also take "+5", "1_000", " 5", "nan", "inf" and digits of other
# scripts; Kraken2 and Bracken write none of these, so each one rejects its row.
@pytest.mark.parametrize("column, value", [
    (1, "+10"), (1, "1_0"), (1, " 10"), (1, "10 "), (1, "١٠"), (1, "10.0"),
    (2, "+0"), (2, "0_0"), (2, "٠"),
    (4, "+1"), (4, "1_1"), (4, "١"), (4, "-1"),
    (0, "nan"), (0, "inf"), (0, "+100.00"), (0, "-0.00"), (0, "1_00.00"), (0, "1e2"),
    (0, "100.00 "), (0, "100."), (0, ".5"), (0, "١٠٠.00"),
])
def test_number_not_written_by_kraken2_is_rejected(column, value):
    row = ["100.00", "10", "0", "R", "1", "root"]
    row[column] = value
    rep = parse_report(["\t".join(row) + "\n"])
    assert codes(rep) == ["bad_number", "empty_report"]
    assert repr(value) in rep.problems[0].message
    assert (rep.lines_used, rep.lines_rejected) == (0, 1)


@pytest.mark.parametrize("pct", ["100.00", "  0.50", "100", "0.123456"])
def test_padded_and_plain_percentages_are_read(pct):
    rep = parse_report([f"{pct}\t10\t10\tR\t1\troot\n"])
    assert rep.lines_used == 1 and codes(rep) == []
    assert rep.by_taxid[1].pct == float(pct)


# --report-minimizer-data adds two columns, fourth and fifth (Kraken2 manual, "Distinct minimizer
# count information"); the species row is the manual's own example.
SIX = [("54.00", 54, 54, "U", 0, "unclassified"),
       ("46.00", 46, 0, "R", 1, "root"),
       ("46.00", 46, 0, "D", 10239, "  Viruses"),
       ("46.00", 46, 46, "S2", 211044, "    Influenza A virus (A/Puerto Rico/8/1934(H1N1))")]
MINIMIZERS = [(5, 0), (1990, 40), (1990, 40), (1688, 18)]


def with_minimizers(rows=SIX, minimizers=MINIMIZERS):
    return [r[:3] + m + r[3:] for r, m in zip(rows, minimizers)]


def tree(rep):
    return [(n.line_no, n.taxid, n.name, n.rank, n.depth, n.pct, n.clade_count, n.direct_count,
             None if n.parent is None else n.parent.line_no) for n in rep.nodes]


def test_minimizer_report_gives_the_same_tree_as_six_columns():
    six = parse_report(tsv(*SIX).splitlines(True))
    eight = parse_report(tsv(*with_minimizers()).splitlines(True))
    assert tree(eight) == tree(six)
    assert (eight.total, eight.lines_used, eight.lines_rejected) == (six.total, 4, 0)
    assert six.problems == [] and codes(eight) == []


def test_minimizer_columns_are_named_as_not_shown():
    rep = parse_report(tsv(("100.00", 10, 10, 5, 4, "R", 1, "root")).splitlines(True))
    assert rep.ok and rep.lines_used == 1
    [w] = [p for p in rep.problems if p.code == "minimizer_columns"]
    assert (w.severity, w.line_no) == ("warning", None)
    assert "--report-minimizer-data" in w.message and "not shown" in w.message
    assert codes(parse_report(tsv(("100.00", 10, 10, "R", 1, "root")).splitlines(True)), "warning") == []


@pytest.mark.parametrize("column, value", [(3, "+5"), (3, "5.0"), (3, ""), (4, "1_0"), (4, "٤"), (4, "-4")])
def test_minimizer_counts_must_be_whole_numbers(column, value):
    row = ["100.00", "10", "10", "5", "4", "R", "1", "root"]
    row[column] = value
    rep = parse_report(["\t".join(row) + "\n"])
    assert codes(rep) == ["bad_number", "empty_report"]
    assert repr(value) in rep.problems[0].message


def test_a_file_keeps_one_field_count():
    rows = with_minimizers()
    mixed = parse_report(tsv(rows[0], SIX[1]).splitlines(True))
    assert codes(mixed) == ["field_count"] and (mixed.lines_used, mixed.lines_rejected) == (1, 1)
    assert "expected 8 tab-separated fields" in mixed.problems[0].message
    mixed = parse_report(tsv(SIX[0], rows[1]).splitlines(True))
    assert codes(mixed) == ["field_count"]
    assert "expected 6 tab-separated fields" in mixed.problems[0].message


def test_a_rejected_first_row_does_not_fix_the_field_count():
    # #38: an 8-field first row with a bad number must not make the valid 6-field rows field_count.
    bad = ("54.00", "54x", 54, 5, 0, "U", 0, "unclassified")
    rep = parse_report(tsv(bad, *SIX[1:]).splitlines(True))
    assert codes(rep) == ["bad_number"]
    assert (rep.lines_used, rep.lines_rejected, rep.columns) == (3, 1, 6)
    assert "minimizer_columns" not in codes(rep, "warning")
    rep = parse_report(tsv(("54.00", 54, "54x", "U", 0, "unclassified"), *with_minimizers()[1:]).splitlines(True))
    assert codes(rep) == ["bad_number"] and rep.columns == 8 and rep.lines_used == 3
    assert "minimizer_columns" in codes(rep, "warning")


def test_field_count_is_set_by_the_first_accepted_row():
    rows = with_minimizers()
    rep = parse_report(tsv(("54.00", "54x", 54, "U", 0, "unclassified"), rows[1], SIX[2]).splitlines(True))
    assert rep.columns == 8 and rep.lines_used == 1
    [fc] = [p for p in rep.problems if p.code == "field_count"]
    assert (fc.line_no, fc.message) == (3, "expected 8 tab-separated fields, as in the first accepted row, found 6")


@pytest.mark.parametrize("count", [5, 7, 9])
def test_other_field_counts_are_rejected(count):
    rep = parse_report(["\t".join(["1"] * (count - 1) + ["x"]) + "\n"])
    assert codes(rep) == ["empty_report", "field_count"]
    assert f"found {count}" in rep.problems[0].message


# --- rows beneath a rejected row ---------------------------------------------

# C (line 4) is rejected; D (line 5) is its child. B adds up in the file and must not be
# blamed: D was once attached to B, the last row seen at C's depth.
CASCADE = [("100.00", 10, 0, "R", 1, "root"),
           ("100.00", 10, 0, "D", 2, "  A"),
           ("50.00", 5, 5, "P", 3, "    B"),
           ("50.00", 5, 0, "X", 4, "    C"),
           ("50.00", 5, 5, "S", 5, "      D")]


def problems(rep):
    return [(p.line_no, p.code) for p in rep.problems if p.severity == "error"]


def test_child_of_a_rejected_row_is_rejected_not_attached_elsewhere():
    rep = parse_report(tsv(*CASCADE).splitlines(True))
    assert problems(rep) == [(4, "unknown_rank"), (5, "parent_rejected")]
    assert "line 4" in rep.problems[1].message
    assert (rep.lines_used, rep.lines_rejected) == (3, 2)
    assert [n.line_no for n in rep.by_taxid[3].children] == []


def test_whole_subtree_names_the_first_rejected_row_and_ends_at_its_depth():
    rows = CASCADE + [("10.00", 1, 1, "S1", 6, "        E"),   # grandchild of C
                      ("0.00", 0, 0, "P", 7, "    F")]        # C's sibling: accepted again
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(4, "unknown_rank"), (5, "parent_rejected"), (6, "parent_rejected")]
    assert all("line 4" in p.message for p in rep.problems[1:])
    assert rep.by_taxid[7].parent.taxid == 2 and rep.lines_used == 4


def test_rejected_indent_jump_rejects_its_children_too():
    rows = [("100.00", 10, 10, "R", 1, "root"),
            ("0.00", 0, 0, "S", 2, "      jumped"),
            ("0.00", 0, 0, "S1", 3, "        below")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(2, "indent_jump"), (3, "parent_rejected")]


def test_row_of_unknown_depth_does_not_start_a_cascade():
    rows = [("100.00", 10, 0, "R", 1, "root"), ("x",), ("100.00", 10, 10, "S", 2, "  A")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(2, "field_count")]
    assert rep.by_taxid[2].parent.taxid == 1


def test_rows_beneath_a_row_of_the_other_layout_are_rejected():
    # #65: a 6-field row in an 8-field report still ends with its name, so its depth is known.
    rows = with_minimizers()
    rows[2] = SIX[2]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(3, "field_count"), (4, "parent_rejected")]


def test_a_row_without_its_name_field_leaves_no_false_mismatch():
    # #65: with 5 fields the depth is unknown, so no row that could be its parent is checked.
    rows = [("100.00", 100, 0, "R", 1, "root"), ("100.00", 100, 0, "D", 2, "  Bacteria"),
            ("40.00", 40, 40, "S", 3, "    B one"), ("60.00", 60, 0, "G", 4),
            ("60.00", 60, 60, "S", 5, "      child of the rejected row")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(4, "field_count")]


def test_rows_beneath_a_non_utf8_row_are_rejected_and_its_parent_not_checked(tmp_path):
    # Line 3's name has a Latin-1 byte; its indentation is plain spaces, so its depth is known.
    path = tmp_path / "latin1.kreport"
    path.write_bytes(b"100.00\t10\t0\tR\t1\troot\n"
                     b"50.00\t5\t5\tS\t2\t  sp1\n"
                     b"50.00\t5\t0\tS\t3\t  M\xfcller\n"
                     b"50.00\t5\t5\tS1\t4\t    strain\n")
    rep = read_report(path)
    assert problems(rep) == [(3, "bad_encoding"), (4, "parent_rejected")]
    assert "line 3" in rep.problems[1].message
    assert rep.by_taxid[2].children == [] and (rep.lines_used, rep.lines_rejected) == (2, 2)


def test_non_utf8_row_inside_a_rejected_subtree_keeps_its_own_reason(tmp_path):
    path = tmp_path / "latin1.kreport"
    path.write_bytes(b"100.00\t10\t0\tR\t1\troot\n"
                     b"100.00\t10\t0\tX\t2\t  A\n"
                     b"100.00\t10\t10\tS\t3\t    caf\xe9\n"
                     b"100.00\t10\t10\tS1\t4\t      below\n")
    rep = read_report(path)
    assert problems(rep) == [(2, "unknown_rank"), (3, "bad_encoding"), (4, "parent_rejected")]
    assert "line 2" in rep.problems[2].message


def test_rejected_indent_jump_does_not_blame_the_deepest_row():
    rows = [("100.00", 10, 0, "R", 1, "root"),
            ("100.00", 10, 0, "D", 2, "  A"),
            ("100.00", 10, 10, "S", 3, "      jumped")]   # depth 3 under A, depth 2 missing
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(3, "indent_jump")]


def test_odd_indent_row_starts_no_cascade_and_both_parents_are_not_checked():
    rows = [("100.00", 10, 0, "R", 1, "root"),
            ("50.00", 5, 5, "S", 2, " sp1"),              # depth 0 or 1
            ("50.00", 5, 0, "S", 3, "  sp2"),
            ("50.00", 5, 5, "S1", 4, "    strain")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(2, "odd_indent")]
    assert rep.by_taxid[3].parent is rep.by_taxid[1]
    assert rep.by_taxid[4].parent is rep.by_taxid[3]


def test_odd_indent_row_with_another_error_starts_no_cascade():
    rows = [("100.00", 10, 0, "R", 1, "root"),
            ("50.00", "x", 5, "S", 2, " sp1"),            # bad_number, found before odd_indent
            ("50.00", 5, 0, "S", 3, "  sp2"),
            ("50.00", 5, 5, "S1", 4, "    strain")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(2, "bad_number")]
    assert rep.by_taxid[3].parent is rep.by_taxid[1]


def test_odd_indent_row_ends_the_subtree_of_deeper_rows():
    rows = [("100.00", 10, 0, "R", 1, "root"),
            ("100.00", 10, 0, "D", 2, "  A"),
            ("50.00", 5, 5, "P", 3, "    B"),
            ("50.00", 5, 5, "P", 4, "   odd"),            # depth 1 or 2: B can have no more children
            ("50.00", 5, 5, "C", 5, "      C")]
    rep = parse_report(tsv(*rows).splitlines(True))
    assert [c for _, c in problems(rep)] == ["odd_indent", "indent_jump"]
    assert rep.by_taxid[3].children == []


def test_odd_indent_row_too_deep_marks_the_deepest_row():
    rows = [("100.00", 10, 0, "R", 1, "root"),
            ("100.00", 10, 0, "D", 2, "  A"),
            ("100.00", 10, 10, "S", 3, "         deep")]  # 9 spaces: depth 4 or 5, under A
    rep = parse_report(tsv(*rows).splitlines(True))
    assert problems(rep) == [(3, "odd_indent")]


def test_count_or_taxid_too_long_for_python_has_project_wording():
    for row in (["100.00", "1" * 5000, "0", "R", "1", "root"],
                ["100.00", "10", "10", "R", "1" * 5000, "root"]):
        rep = parse_report(["\t".join(row) + "\n"])
        assert codes(rep) == ["bad_number", "empty_report"]
        assert "signed 64-bit integer" in rep.problems[0].message
        assert "set_int_max_str_digits" not in rep.problems[0].message


def test_count_with_many_leading_zeros_is_read():
    rep = parse_report([f"100.00\t{'0' * 5000}10\t10\tR\t1\troot\n"])
    assert rep.ok and rep.by_taxid[1].clade_count == 10


def test_taxid_above_signed_64_bit_is_rejected():
    assert parse_report([f"100.00\t10\t10\tR\t{2**63 - 1}\troot\n"]).ok
    rep = parse_report([f"100.00\t10\t10\tR\t{2**63}\troot\n"])
    assert codes(rep) == ["bad_number", "empty_report"]
    assert rep.problems[0].message == "taxid is larger than a signed 64-bit integer"


def test_percentage_too_large_for_a_float_is_rejected():
    rep = parse_report(["1" * 400 + "\t10\t10\tR\t1\troot\n"])
    assert codes(rep) == ["bad_number", "empty_report"]
    assert "too large" in rep.problems[0].message


def test_duplicate_taxid_is_an_error():
    rep = parse_report(tsv(
        ("100.00", 20, 0, "R", 1, "root"),
        ("50.00", 10, 10, "S", 562, "  a"),
        ("50.00", 10, 10, "S", 562, "  b"),
    ).splitlines(True))
    assert "duplicate_taxid" in codes(rep)
    assert rep.by_taxid[562].name == "a"            # first occurrence wins; both rows kept
    assert len(rep.nodes) == 3


def test_empty_input_is_not_ok():
    rep = parse_report([])
    assert not rep.ok and codes(rep) == ["empty_report"]
