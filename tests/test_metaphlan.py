"""MetaPhlAn profile parsing and checks (docs/metaphlan-design.md).

Expected numbers are written by hand from the synthetic inputs, not taken from
another converter's output.
"""

import hashlib
from pathlib import Path

import pytest

from taxachitra.metaphlan import format_units, parse_profile, read_profile

DATA = Path(__file__).parent / "data"
BASIC = DATA / "synthetic_basic.metaphlan"
COLUMNS = "#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species"


def profile(*rows, header=("#mpa_vTest", "#SampleID\tsyn", COLUMNS)):
    """A profile from data rows given as (clade, taxid_path, value) tuples or raw strings."""
    lines = list(header)
    for r in rows:
        lines.append(r if isinstance(r, str) else "\t".join(map(str, r)) + "\t")
    return parse_profile([line + "\n" for line in lines])


def codes(prof, severity="error"):
    return sorted(p.code for p in prof.problems if p.severity == severity)


def accounted(prof):
    return prof.lines_total == (prof.lines_used + prof.lines_blank + prof.lines_header
                                + prof.lines_rejected)


# --- the fixture on disk -----------------------------------------------------

def test_basic_fixture():
    prof = read_profile(BASIC)
    assert prof.ok
    assert prof.scale == 5
    assert (prof.lines_total, prof.lines_header, prof.lines_used, prof.lines_blank,
            prof.lines_rejected) == (12, 4, 8, 0, 0)
    assert prof.total == 10000000
    assert format_units(prof.total, prof.scale) == "100.00000"
    assert prof.unclassified.text == "10.0"
    assert prof.unclassified.rank == "U" and prof.unclassified.taxid is None
    assert prof.unclassified.status == "unclassified"
    assert prof.database == "#mpa_vTest_202611"
    assert prof.reads_processed == "1000"
    assert prof.sample_line == ("SampleID", "syn")
    assert prof.other_headers == []

    bacilli = prof.by_key["k__Bacteria|p__Firmicutes|c__Bacilli"]
    assert (bacilli.name, bacilli.rank, bacilli.taxid, bacilli.line_no) == ("Bacilli", "c", 91061, 10)
    assert (bacilli.value, bacilli.text, bacilli.taxid_path) == (6000000, "60.0", "2|1239|91061")
    assert bacilli.additional_species == "s__Other_species"
    assert bacilli.status == "leaf" and bacilli.delta is None

    placeholder = prof.by_key["k__Archaea|p__Euryarchaeota"]
    assert placeholder.status == "placeholder"
    assert (placeholder.value, placeholder.line_no, placeholder.text) == (None, None, None)
    assert (placeholder.name, placeholder.rank) == ("Euryarchaeota", "p")
    assert placeholder.parent is prof.by_key["k__Archaea"]
    assert [c.key for c in placeholder.children] == ["k__Archaea|p__Euryarchaeota|c__Methanobacteria"]
    assert prof.nodes[-1] is placeholder and len(prof.nodes) == 9

    status = {n.key: (n.status, n.delta) for n in prof.nodes}
    assert status["k__Bacteria"] == ("rounding", -1)
    assert status["k__Bacteria|p__Firmicutes"] == ("rounding", 1)
    assert status["k__Bacteria|p__Bacteroidetes"] == ("ok", 0)
    assert status["k__Archaea"] == ("ok", 0)
    assert (prof.rounding_rows, prof.rounding_max) == (2, 1)

    assert [(p.code, p.severity, p.line_no) for p in prof.problems] == [("missing_row", "warning", None)]
    assert "k__Archaea|p__Euryarchaeota" in prof.problems[0].message
    assert "1 row" in prof.problems[0].message
    assert [r.key for r in prof.roots] == ["UNCLASSIFIED", "k__Bacteria", "k__Archaea"]


def test_sha256_matches_bytes():
    assert read_profile(BASIC).sha256 == hashlib.sha256(BASIC.read_bytes()).hexdigest()


def test_crlf_gives_same_result():
    lf = parse_profile(BASIC.read_text(encoding="utf-8").splitlines(keepends=True))
    crlf = parse_profile([line.rstrip("\n") + "\r\n" for line in BASIC.read_text(encoding="utf-8").splitlines(keepends=True)])
    assert [(n.key, n.value, n.text, n.status, n.delta) for n in lf.nodes] == \
           [(n.key, n.value, n.text, n.status, n.delta) for n in crlf.nodes]
    assert crlf.ok and crlf.sample_line == ("SampleID", "syn")


def test_rows_out_of_order_give_same_tree():
    lines = BASIC.read_text(encoding="utf-8").splitlines(keepends=True)
    forward = parse_profile(lines)
    backward = parse_profile(lines[:4] + lines[4:][::-1])

    def shape(prof):
        return sorted((n.key, None if n.parent is None else n.parent.key, n.value, n.status, n.delta)
                      for n in prof.nodes)
    assert shape(forward) == shape(backward)
    assert [(p.code, p.severity) for p in backward.problems] == [("missing_row", "warning")]


# --- numbers -------------------------------------------------------------------

def test_numbers_exact():
    prof = profile(("k__A", "1", "100"), ("k__A|p__B", "1|2", "0.1234567"), ("k__A|p__C", "1|3", "5e-05"))
    assert prof.scale == 7
    assert [n.value for n in prof.nodes] == [1000000000, 1234567, 500]
    assert [n.text for n in prof.nodes] == ["100", "0.1234567", "5e-05"]


@pytest.mark.parametrize("text", ["-1.0", "+1.0", "nan", "inf", "1_0", "100.00001", "1e-10", "abc", "", " 1.0"])
def test_bad_numbers(text):
    prof = profile(("k__A", "1", "1.0"), ("k__B", "2", text))
    assert codes(prof) == ["bad_number"]
    assert prof.lines_rejected == 1 and accounted(prof)
    assert "k__B" not in prof.by_key


def test_format_units():
    assert format_units(-247, 5) == "-0.00247"
    assert format_units(10000000, 5) == "100.00000"
    assert format_units(0, 5) == "0.00000"
    assert format_units(42, 0) == "42"


# --- checks ----------------------------------------------------------------------

def three_children(parent_value):
    return profile(("k__A", "1", parent_value), ("k__A|p__B", "1|2", "1.00001"),
                   ("k__A|p__C", "1|3", "1.00001"), ("k__A|p__D", "1|4", "1.00000"))


def test_rounding_bound():
    within = three_children("3.0")          # children 3.00002: delta -2 units, bound (3 + 1) / 2
    assert within.by_key["k__A"].status == "rounding"
    assert within.by_key["k__A"].delta == -2
    assert [p for p in within.problems if p.code == "clade_mismatch"] == []

    beyond = three_children("2.99999")      # delta -3 units
    assert beyond.by_key["k__A"].status == "mismatch"
    mismatch = [p for p in beyond.problems if p.code == "clade_mismatch"]
    assert [(p.severity, p.delta, p.line_no) for p in mismatch] == [("warning", "-0.00003", 4)]


def test_leaf_above_deepest_rank():
    lines = BASIC.read_text(encoding="utf-8").splitlines(keepends=True)
    lines.append("k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales\t2|976|200643|171549\t29.0\t\n")
    prof = parse_profile(lines)
    assert sorted((p.code, p.line_no) for p in prof.problems if p.code == "no_rows_beneath") == \
        [("no_rows_beneath", 10), ("no_rows_beneath", 12)]
    assert prof.by_key["k__Bacteria|p__Firmicutes|c__Bacilli"].status == "no_rows_beneath"
    assert prof.by_key["k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales"].status == "leaf"
    assert prof.by_key["k__Bacteria|p__Bacteroidetes|c__Bacteroidia"].status == "ok"


def test_total_not_100():
    lines = BASIC.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[4] = "UNCLASSIFIED\t-1\t11.0\t\n"
    prof = parse_profile(lines)
    total = [p for p in prof.problems if p.code == "total_not_100"]
    assert [(p.severity, p.delta, p.line_no) for p in total] == [("warning", "1.00000", None)]
    assert prof.ok


def test_group_under_two_parents():
    prof = profile(("k__B", "1", "2.0"), ("k__B|p__X", "1|2", "1.0"), ("k__B|p__Y", "1|3", "1.0"),
                   ("k__B|p__X|c__G", "1|2|9", "1.0"), ("k__B|p__Y|c__G|o__H", "1|3|9|8", "1.0"),
                   ("k__B|p__X|c__G|o__H", "1|2|9|8", "1.0"))
    placeholders = [n.key for n in prof.nodes if n.status == "placeholder"]
    assert placeholders == ["k__B|p__Y|c__G"]
    assert prof.by_key["k__B|p__X|c__G"] is not prof.by_key["k__B|p__Y|c__G"]
    assert prof.by_key["k__B|p__Y"].status == "ok" and prof.by_key["k__B|p__Y"].delta == 0


def test_two_missing_levels():
    prof = profile(("k__B", "1", "1.0"), ("k__B|p__X|c__Y|o__Z", "1|2|3|4", "1.0"))
    assert [n.key for n in prof.nodes if n.status == "placeholder"] == ["k__B|p__X", "k__B|p__X|c__Y"]
    assert prof.by_key["k__B|p__X|c__Y"].parent is prof.by_key["k__B|p__X"]
    assert prof.by_key["k__B"].status == "ok" and prof.by_key["k__B"].delta == 0
    missing = [p for p in prof.problems if p.code == "missing_row"]
    assert len(missing) == 2 and all("1 row" in p.message for p in missing)


def test_zero_values_are_kept():
    prof = profile(("k__A", "1", "0.0"), ("k__B", "2", "100.0"))
    assert prof.by_key["k__A"].value == 0 and prof.ok


def test_unknown_spelling_is_unclassified():
    prof = profile(("UNKNOWN", "-1", "100.0"))
    assert prof.ok and prof.unclassified.key == "UNKNOWN" and prof.total == 1000


# --- errors -----------------------------------------------------------------------

@pytest.mark.parametrize("row, code", [
    ("k__A\t1\t1.0", "field_count"),
    ("k__A\t1\t1.0\t\textra", "field_count"),
    ("Bacteria\t1\t1.0\t", "bad_clade_name"),
    ("k__A|x__B\t1|2\t1.0\t", "bad_clade_name"),
    ("p__A\t1\t1.0\t", "bad_rank_order"),
    ("k__A|c__B\t1|2\t1.0\t", "bad_rank_order"),
    ("k__\t1\t1.0\t", "bad_rank_order"),
    ("k__A|p__B\t1\t1.0\t", "bad_taxid_path"),
    ("k__A\tx\t1.0\t", "bad_taxid_path"),
    ("k__A\t-1\t1.0\t", "bad_taxid_path"),
    ("UNKNOWN\t5\t1.0\t", "bad_taxid_path"),
    ("k__A|UNKNOWN\t1|-1\t1.0\t", "bad_clade_name"),
    ("k__Z\t1\t1.0\t", "duplicate_clade"),
])
def test_data_line_errors(row, code):
    prof = profile(("k__Z", "1", "99.0"), row)
    assert codes(prof) == [code]
    assert prof.lines_rejected == 1 and accounted(prof)


def test_missing_header():
    prof = parse_profile(["k__A\t1\t100.0\t\n"])
    assert codes(prof) == ["missing_header"] and not prof.ok


def test_read_statistics_table_is_refused():
    columns = "#clade_name\tclade_taxid\trelative_abundance\tcoverage\testimated_number_of_reads_from_the_clade"
    prof = profile(("k__A", "1", "100.0", "1.0", "5"), header=("#mpa_vTest", columns))
    assert codes(prof) == ["unsupported_table"] and not prof.ok


def test_misplaced_header():
    prof = profile(("k__A", "1", "100.0"), "#late header")
    assert codes(prof) == ["misplaced_header"]
    assert prof.lines_rejected == 1 and prof.lines_header == 3 and accounted(prof)


def test_empty_report():
    prof = profile()
    assert codes(prof) == ["empty_report"]


def test_non_utf8_line_is_rejected_not_raised():
    data = (COLUMNS + "\n").encode() + b"k__\xe9\t1\t100.0\t\nk__A\t2\t100.0\t\n"
    import io
    text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="surrogateescape", newline="")
    prof = parse_profile(text)
    assert codes(prof) == ["bad_encoding"] and accounted(prof)


BOM = chr(0xFEFF)


def test_byte_order_mark_is_one_error_and_the_file_is_read_without_it(tmp_path):
    path = tmp_path / "bom.metaphlan"
    path.write_bytes(b"\xef\xbb\xbf" + BASIC.read_bytes())
    prof = read_profile(path)
    plain = read_profile(BASIC)
    assert [(p.line_no, p.code, p.severity) for p in prof.errors] == [(1, "byte_order_mark", "error")]
    assert "byte order mark" in prof.errors[0].message
    assert prof.database == "#mpa_vTest_202611"
    assert [p for p in prof.problems if p.code != "byte_order_mark"] == plain.problems
    assert [(n.key, n.value, n.status) for n in prof.nodes] == [(n.key, n.value, n.status) for n in plain.nodes]
    assert (prof.lines_header, prof.lines_used, prof.lines_rejected) == (4, 8, 0) and accounted(prof)


def test_database_line_is_the_first_header_line_after_blank_lines():
    # #37: the database line was recognised only on line 1 of the file.
    plain = BASIC.read_text(encoding="utf-8").splitlines(True)
    prof = parse_profile(["\n", "\n"] + plain)
    assert prof.database == "#mpa_vTest_202611" and prof.lines_blank == 2 and accounted(prof)
    assert prof.problems == parse_profile(plain).problems
    assert "#mpa_vTest_202611" not in prof.other_headers


def test_database_line_must_be_the_first_header_line():
    prof = profile(("k__Bacteria", "2", "100.0"), header=("#SampleID\tsyn", "#mpa_vTest", COLUMNS))
    assert prof.database is None and "#mpa_vTest" in prof.other_headers


def test_byte_order_mark_before_the_column_line():
    prof = parse_profile([BOM + COLUMNS + "\n", "k__A\t1\t100.0\t\n"])
    assert [(p.line_no, p.code) for p in prof.errors] == [(1, "byte_order_mark")]
    assert prof.by_key["k__A"].value == 1000 and accounted(prof)


def test_byte_order_mark_before_a_data_row_without_header():
    prof = parse_profile([BOM + "k__A\t1\t100.0\t\n"])
    assert codes(prof) == ["byte_order_mark", "missing_header"]


def test_byte_order_mark_after_line_1_is_not_stripped():
    prof = profile(("k__A", "1", "100.0"), BOM + "k__B\t2\t1.0\t")
    assert codes(prof) == ["bad_clade_name"]


def test_unknown_and_unclassified_rows_together_are_an_error():
    prof = profile(("UNKNOWN", "-1", "10.0"), ("k__A", "1", "80.0"), ("UNCLASSIFIED", "-1", "10.0"))
    assert codes(prof) == ["duplicate_unclassified"] and not prof.ok
    [error] = prof.errors
    assert error.line_no == 6 and "line 4" in error.message and "line 6" in error.message
    assert "UNKNOWN" in error.message and "UNCLASSIFIED" in error.message
    assert prof.lines_rejected == 1 and accounted(prof)
    assert prof.unclassified.key == "UNKNOWN"


def test_same_unclassified_spelling_twice_stays_duplicate_clade():
    prof = profile(("UNKNOWN", "-1", "10.0"), ("k__A", "1", "90.0"), ("UNKNOWN", "-1", "10.0"))
    assert codes(prof) == ["duplicate_clade"]


def test_too_many_levels_says_so():
    clade = "k__A|p__B|c__C|o__D|f__E|g__F|s__G|t__H|k__I"
    prof = profile((clade, "1|2|3|4|5|6|7|8|9", "1.0"))
    [error] = [p for p in prof.errors if p.code == "bad_rank_order"]
    assert "9 levels" in error.message and "at most 8" in error.message
    assert "part 9" not in error.message


def test_other_headers_are_kept():
    prof = profile(("k__A", "1", "100.0"),
                   header=("#mpa_vTest", "#/usr/bin/metaphlan in.fq", "#SampleID\tsyn", COLUMNS))
    assert prof.other_headers == ["#/usr/bin/metaphlan in.fq"]
    assert prof.sample_line == ("SampleID", "syn") and prof.reads_processed is None


def test_blank_lines_are_counted():
    prof = profile(("k__A", "1", "100.0"), "")
    assert prof.lines_blank == 1 and prof.ok and accounted(prof)


def test_hostile_names_kept_exact():
    name = 's__</script>&"é'
    prof = profile(("k__A", "1", "100.0"), ("k__A|p__B", "1|2", "100.0"), ("k__A|p__B|c__C", "1|2|3", "100.0"),
                   ("k__A|p__B|c__C|o__D", "1|2|3|4", "100.0"), ("k__A|p__B|c__C|o__D|f__E", "1|2|3|4|5", "100.0"),
                   ("k__A|p__B|c__C|o__D|f__E|g__F", "1|2|3|4|5|6", "100.0"),
                   (f"k__A|p__B|c__C|o__D|f__E|g__F|{name}", "1|2|3|4|5|6|7", "100.0"))
    assert prof.ok
    assert prof.nodes[-1].name == name[3:]


def test_huge_exponent_is_rejected_not_raised():
    prof = profile(("k__A", "1", "1e-99999999999999999999"), ("k__B", "2", "100.0"))
    assert codes(prof) == ["bad_number"] and accounted(prof)


def test_oversized_taxid_is_rejected_not_raised():
    prof = profile(("k__A", "9" * 5000, "100.0"), ("k__B", "2", "100.0"))
    assert codes(prof) == ["bad_taxid_path"] and accounted(prof)
