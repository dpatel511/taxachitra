"""Tables, search, cross-sample table and exports of MetaPhlAn charts, in Chromium.

Expected text is written by hand from the synthetic inputs.
"""

import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

DATA = Path(__file__).parents[1] / "data"
BASIC = (DATA / "synthetic_basic.metaphlan").read_text(encoding="utf-8")
WITHOUT_DATABASE = BASIC.split("\n", 1)[1]
COLUMNS = "#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
# A second sample from another database: Firmicutes renamed Bacillota, Bacteroidetes with
# another taxid, and Euryarchaeota listed where the first sample has no row for it.
OTHER = ("#mpa_vOther_202403\n#SampleID\tb\n" + COLUMNS +
         "k__Bacteria\t2\t99.0\t\nk__Archaea\t2157\t1.0\t\n"
         "k__Archaea|p__Euryarchaeota\t2157|28890\t1.0\t\n"
         "k__Bacteria|p__Bacillota\t2|1239\t59.0\t\nk__Bacteria|p__Bacteroidetes\t2|999\t40.0\t\n"
         "k__Bacteria|p__Bacillota|c__Bacilli\t2|1239|91061\t59.0\t\n")
COUNT_WORD = re.compile(r"\bcounts?\b|fragments", re.I)
T = 5000


def cell(page, key, sample):
    return page.locator(f'#cross tr[data-key="{key}"] td[data-sample="{sample}"]').first.inner_text()


@pytest.fixture
def basic(open_chart):
    return open_chart({"syn.metaphlan": BASIC}, fmt="metaphlan")


@pytest.fixture
def two(open_chart):
    page = open_chart({"syn.metaphlan": BASIC, "b.metaphlan": OTHER}, fmt="metaphlan", names=["syn", "b"])
    page.click("#tab-cross", timeout=T)
    return page


def test_sample_table(basic):
    rows = basic.locator("#rows tbody tr[data-line]")
    assert rows.count() == 8
    heads = [h for h in basic.locator("#rows thead th:visible").all_inner_texts() if h.strip()]
    assert [h.split("\n")[0].strip(" ▲▼") for h in heads] == ["Line", "Name", "Rank", "Taxid", "Relative abundance (%)"]
    bacilli = basic.locator('#rows tr[data-line="10"]')
    assert bacilli.locator('td[data-field="clade"]').inner_text() == "60.0"
    assert bacilli.locator('td[data-field="clade"]').get_attribute("data-value") == "6000000"
    assert basic.locator('#rows tr[data-line="5"] td[data-field="taxid"]').inner_text() == ""
    assert "1 group with no row in this file is in the chart only" in basic.locator("#rows-note").inner_text()
    assert COUNT_WORD.findall(basic.locator("#sample-table").inner_text()) == []


@pytest.mark.parametrize("query, n", [("firmicutes", 2), ("p__Firmicutes|c__", 1), ("91061", 1), ("BACILLI", 1)])
def test_search(basic, query, n):
    basic.evaluate("q => App.set({search: q})", query)
    assert basic.locator("#match-count").get_attribute("data-value") == str(n)
    assert basic.locator("#rows tbody tr[data-line]").count() == n


def test_search_null_matches_no_missing_taxid(basic):
    basic.evaluate("App.set({search: 'null'})")
    assert basic.locator("#search-status").inner_text() == "No row of this report matches."


def test_search_marks_boxes_by_clade_name(basic):
    basic.evaluate("App.set({search: 'p__firmicutes'})")
    assert basic.locator('#icicle g[data-match]').count() == 2


def test_cross_table_joins_on_clade_name(two):
    assert cell(two, "k__Bacteria|p__Firmicutes", 0) == "60.00001"
    assert cell(two, "k__Bacteria|p__Firmicutes", 1) == "not listed"
    assert cell(two, "k__Bacteria|p__Bacillota", 0) == "not listed"
    assert cell(two, "k__Archaea|p__Euryarchaeota", 0) == "no row in this file"
    assert cell(two, "k__Archaea|p__Euryarchaeota", 1) == "1.0"
    flagged = two.locator('#cross tr[data-key="k__Bacteria|p__Bacteroidetes"]')
    assert flagged.get_attribute("data-flagged") == "yes"
    assert two.locator('#cross tr[data-key="k__Bacteria|p__Firmicutes"]').get_attribute("data-flagged") == "no"
    assert not two.locator("#cross-direct").is_visible()
    heads = two.locator("#cross thead").inner_text()
    assert "relative abundance (%)" in heads and "sum of top-level rows 100.00000%" in heads
    assert COUNT_WORD.findall(two.locator("#cross-table").inner_text()) == []


def test_databases_differ_warning(two):
    warning = two.locator("#db-warning").inner_text()
    assert "#mpa_vTest_202611" in warning and "#mpa_vOther_202403" in warning


@pytest.mark.parametrize(
    ("known_profiles", "missing_names"),
    [
        pytest.param([BASIC], ["sample A"], id="one-known-database"),
        pytest.param([BASIC, OTHER], ["sample A", "sample B"], id="different-known-databases"),
    ],
)
def test_missing_database_warning(open_chart, known_profiles, missing_names):
    profiles = [WITHOUT_DATABASE] * len(missing_names) + known_profiles
    inputs = {f"report-{i}.metaphlan": profile for i, profile in enumerate(profiles)}
    names = missing_names + [f"known-{i}" for i in range(len(known_profiles))]
    page = open_chart(inputs, fmt="metaphlan", names=names)
    warning = page.locator("#db-warning")
    assert warning.is_visible()
    text = warning.inner_text()
    assert "No database line was found for " + ", ".join(missing_names) + "." in text
    assert "known-" not in text
    assert ("different databases" in text) == (len(known_profiles) > 1)


@pytest.mark.parametrize("profile", [BASIC, WITHOUT_DATABASE], ids=["same-database", "all-unknown"])
def test_database_warning_hidden_without_mixed_input(open_chart, profile):
    page = open_chart({"a.metaphlan": profile, "b.metaphlan": profile}, fmt="metaphlan")
    assert page.locator("#db-warning").is_hidden()


def test_cross_search(two):
    two.evaluate("App.set({search: 'bacillota'})")
    assert two.locator("#cross-match").get_attribute("data-value") == "2"


def test_cross_search_finds_a_taxid_only_a_later_sample_lists(two):
    # p__Bacteroidetes is 976 in the first sample and 999 in the second.
    for query in ("976", "999"):
        two.evaluate("q => App.set({search: q})", query)
        assert two.locator("#cross-match").get_attribute("data-value") == "1", query
        assert two.locator("#cross tr[data-key]").evaluate_all("rs => rs.map(r => r.dataset.key)") == [
            "k__Bacteria|p__Bacteroidetes"], query


def test_sample_tsv(basic):
    lines = basic.evaluate("Export.sampleTsv()").split("\n")
    assert lines[0] == "clade_name\trank\ttaxid\trelative_abundance\tline\tunit"
    assert "UNCLASSIFIED\tU\t\t10.0\t5\trelative abundance (%)" in lines
    assert "k__Bacteria|p__Firmicutes|c__Bacilli\tc\t91061\t60.0\t10\trelative abundance (%)" in lines
    assert len([l for l in lines if l]) == 9 and lines[-1] == ""


def test_cross_tsv(two):
    lines = two.evaluate("Export.crossTsv()").split("\n")
    assert lines[0] == "clade_name\trank\tflagged\tsyn_relative_abundance\tb_relative_abundance\tunit"
    assert "k__Bacteria|p__Firmicutes\tp\tno\t60.00001\tNA\trelative abundance (%)" in lines
    assert "k__Archaea|p__Euryarchaeota\tp\tno\tNA\t1.0\trelative abundance (%)" in lines
    assert "k__Bacteria|p__Bacteroidetes\tp\tyes\t29.0\t40.0\trelative abundance (%)" in lines


def test_svg_caption_has_the_unit(basic):
    svg = basic.evaluate("Export.svg()")
    assert "relative abundance (%)" in svg
    assert COUNT_WORD.findall(re.sub(r"<[^>]+>", " ", svg)) == []


def test_hostile_names_exact_in_tsv(open_chart):
    name = 'c__</script>&"é'
    text = ("#mpa_vTest\n#SampleID\th\n" + COLUMNS + "k__A\t1\t100.0\t\nk__A|p__B\t1|2\t100.0\t\n"
            f"k__A|p__B|{name}\t1|2|3\t100.0\t\n")
    page = open_chart({"h.metaphlan": text, "g.metaphlan": text}, fmt="metaphlan", names=["h", "g"])
    assert f"k__A|p__B|{name}\tc\t3\t100.0\t6\trelative abundance (%)" in page.evaluate("Export.sampleTsv()").split("\n")
    assert f"k__A|p__B|{name}\tc\tno\t100.0\t100.0\trelative abundance (%)" in page.evaluate("Export.crossTsv()").split("\n")


def test_a_sample_name_a_spreadsheet_would_read_as_a_formula_is_written_as_text(open_chart):
    # #68
    page = open_chart({"h.metaphlan": BASIC, "g.metaphlan": BASIC}, fmt="metaphlan", names=["@h", "g"])
    head = page.evaluate("Export.crossTsv()").split("\n")[0].split("\t")
    assert head[3:5] == ["'@h_relative_abundance", "g_relative_abundance"]


def test_search_status_ignores_placeholder_boxes(basic):
    basic.evaluate("App.set({search: 'eury'})")
    status = basic.locator("#search-status").inner_text()
    assert basic.locator("#match-boxed").get_attribute("data-value") == "1"
    assert "-1" not in status and COUNT_WORD.findall(status) == [] and "hidden level" not in status
    basic.evaluate("App.set({search: 'bacilli'})")
    basic.evaluate("App.set({columns: 1})")
    status = basic.locator("#search-status").inner_text()
    assert "in the table only" in status and COUNT_WORD.findall(status) == []
