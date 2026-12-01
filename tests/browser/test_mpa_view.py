"""Header, icicle and details of a MetaPhlAn chart, in Chromium.

Expected text is written by hand from the synthetic inputs.
"""

import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

DATA = Path(__file__).parents[1] / "data"
BASIC = (DATA / "synthetic_basic.metaphlan").read_text(encoding="utf-8")
HEADER = "#mpa_vTest\n#SampleID\tsyn\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
# k__A exceeds its row beneath by 0.5; k__C falls short of its row beneath by 0.25.
DELTAS = HEADER + ("k__A\t1\t50.50000\t\nk__A|p__B\t1|2\t50.00000\t\n"
                   "k__C\t3\t49.50000\t\nk__C|p__D\t3|4\t49.75000\t\n")
# Two missing levels between k__B and o__Z.
CHAIN = HEADER + "k__B\t1\t100.0\t\nk__B|p__X|c__Y|o__Z\t1|2|3|4\t100.0\t\n"
NO_UNCLASSIFIED = HEADER + "k__A\t1\t100.0\t\n"
COUNT_WORD = re.compile(r"\bcounts?\b|fragments", re.I)


def box(page, line, kind="taxon"):
    return page.locator(f'#icicle g[data-line="{line}"][data-kind="{kind}"]')


def details(page, field):
    return page.locator(f'#details [data-field="{field}"]').inner_text()


@pytest.fixture
def basic(open_chart):
    return open_chart({"syn.metaphlan": BASIC}, fmt="metaphlan")


def test_header_states_the_file(basic):
    assert basic.locator("#source").is_hidden()  # folded into the check summary
    basic.locator("#check summary").click()
    header = basic.locator("header").inner_text()
    assert "#mpa_vTest_202611" in header
    assert "1000 reads processed (as stated in the file)" in header
    assert "SampleID syn" in header
    assert "sum of top-level rows: 100.00000%" in header
    assert basic.locator("#total").get_attribute("data-value") == "10000000"
    assert basic.locator("#unclassified").inner_text() == "10.0%"
    assert basic.locator("#unclassified").get_attribute("data-value") == "1000000"
    summary = basic.locator("#check summary").inner_text()
    assert summary.startswith("8 of 12 lines used (4 header lines), 1 warning")
    assert "1 group with no row in this file" in summary
    assert "2 rows differ from the rows beneath them by rounding only (largest 0.00001)" in summary
    item = basic.locator("#check li").first.inner_text()  # the check summary is open (above)
    assert item.startswith("whole file: ") and "line null" not in item


def test_no_unclassified_row(open_chart):
    page = open_chart({"a.metaphlan": NO_UNCLASSIFIED}, fmt="metaphlan")
    assert page.locator("#unclassified").inner_text() == "no unclassified row in this file"


def test_unit_everywhere_and_no_count_wording(basic):
    note = basic.locator("#icicle-note").inner_text()
    assert "Box height: relative abundance (%)." in note
    titles = basic.locator("#icicle title").all_text_contents()
    taxa = basic.locator('#icicle g[data-kind="taxon"]:not(.placeholder) title').all_text_contents()
    assert taxa and all("relative abundance (%)" in t for t in taxa)
    basic.evaluate("App.set({selectedLine: 10})")
    shown = " ".join([basic.locator("header").inner_text(), note, " ".join(titles),
                      basic.locator("#details").inner_text()])
    assert "relative abundance (%)" in basic.locator("#details").inner_text()
    assert COUNT_WORD.findall(shown) == []


def test_labels_show_values_as_written(basic):
    assert "60.00001%" in box(basic, 8).locator("text").all_text_contents()
    assert "60.0%" in box(basic, 10).locator("text").all_text_contents()
    assert box(basic, 10).get_attribute("data-value") == "6000000"


def test_placeholder_box(basic):
    ph = box(basic, 13)
    assert "placeholder" in ph.get_attribute("class")
    assert ph.get_attribute("data-value") is None
    assert "no row in this file" in ph.locator("title").text_content()
    basic.evaluate("App.set({focusLine: 13})")
    assert "Euryarchaeota" in basic.locator("#breadcrumb").inner_text()
    assert box(basic, 13).get_attribute("data-value") is None
    assert box(basic, 12).count() == 1


def test_chain_of_two_placeholders(open_chart):
    page = open_chart({"c.metaphlan": CHAIN}, fmt="metaphlan")
    placeholders = page.locator("#icicle g.placeholder")
    assert placeholders.count() == 2
    assert all(placeholders.nth(i).get_attribute("data-value") is None for i in range(2))
    line = placeholders.first.get_attribute("data-line")
    page.evaluate(f"App.set({{focusLine: {line}}})")
    assert box(page, 5).count() == 1   # o__Z, line 5


def test_rank_switch_hidden(basic):
    assert not basic.locator("#main-ranks").is_visible()
    assert not basic.locator("#hidden-count").is_visible()


def test_details_of_a_row(basic):
    basic.evaluate("App.set({selectedLine: 10})")
    assert details(basic, "clade-name") == "k__Bacteria|p__Firmicutes|c__Bacilli"
    assert details(basic, "taxid-path") == "2|1239|91061"
    assert details(basic, "additional-species") == "s__Other_species"
    assert details(basic, "value") == "60.0 relative abundance (%)"
    assert details(basic, "line") == "10"
    assert details(basic, "pct-parent") == "99.99998% of Firmicutes (line 8)"


def test_share_of_nearest_listed_ancestor(basic):
    basic.evaluate("App.set({selectedLine: 12})")
    assert details(basic, "pct-parent") == "100.00000% of Archaea (nearest listed ancestor, line 7)"
    basic.evaluate("App.set({selectedLine: 13})")
    assert details(basic, "value") == "no row in this file"
    assert details(basic, "line") == "no row in this file"
    assert details(basic, "taxid") == "none in the file"
    basic.evaluate("App.set({selectedLine: 6})")
    assert details(basic, "pct-parent") == "- (top-level row)"


def test_mismatch_and_rounding_styles(open_chart, basic):
    assert "warn" not in box(basic, 6).get_attribute("class")      # k__Bacteria: rounding only
    page = open_chart({"d.metaphlan": DELTAS}, fmt="metaphlan")
    assert "warn" in box(page, 4).get_attribute("class")
    assert "unaccounted: 0.50000" in box(page, 4).locator("title").text_content()
    assert box(page, 4, "unaccounted").get_attribute("data-value") == "50000"
    assert "rows beneath exceed it by 0.25000" in box(page, 6).locator("title").text_content()
    assert box(page, 6).get_attribute("data-over") == "25000"


def test_colour_follows_the_phylum(basic):
    hue = "g => g.style.getPropertyValue('--hue')"
    assert box(basic, 10).evaluate(hue) == box(basic, 8).evaluate(hue)


def test_hostile_names_are_text(open_chart):
    name = 'c__</b><img src=x onerror="window.pwned=1">&"é'
    text = HEADER + f"k__A\t1\t100.0\t\nk__A|p__B\t1|2\t100.0\t\nk__A|p__B|{name}\t1|2|3\t100.0\t\n"
    page = open_chart({"h.metaphlan": text}, fmt="metaphlan")
    page.evaluate("App.set({selectedLine: 6})")
    assert page.locator("#icicle img, #details img").count() == 0
    assert page.evaluate("window.pwned") is None
    assert name[3:] in page.locator("#details h2").inner_text()


ONLY_PLACEHOLDER_MERGED = HEADER + "k__A\t1\t100.0\t\nk__A|p__P0\t1|2\t99.0\t\nk__A|p__Q|c__R\t1||3\t0.00001\t\n"


def test_merged_block_of_placeholders_shows_no_number(open_chart):
    page = open_chart({"m.metaphlan": ONLY_PLACEHOLDER_MERGED}, fmt="metaphlan")
    small = page.locator('#icicle g[data-kind="small"]')
    assert small.count() == 1
    assert small.get_attribute("data-value") is None
    title = small.locator("title").text_content()
    assert "0.00000" not in title and "no row in this file" in title


def test_row_with_nothing_beneath_carries_the_warning_mark(open_chart):
    text = BASIC + "k__Bacteria|p__Bacteroidetes|c__Bacteroidia|o__Bacteroidales\t2|976|200643|171549\t29.0\t\n"
    page = open_chart({"n.metaphlan": text}, fmt="metaphlan")
    assert "warn" in box(page, 10).get_attribute("class")     # c__Bacilli: nothing beneath, above o__
    assert "warn" not in box(page, 13).get_attribute("class")  # o__Bacteroidales: the deepest rank


def test_sample_switch_keeps_the_clade(open_chart):
    nulls = HEADER + "k__A\t\t50.0\t\nk__B\t\t50.0\t\nk__B|p__Y\t|\t50.0\t\n"
    page = open_chart({"a.metaphlan": nulls, "b.metaphlan": nulls}, fmt="metaphlan", names=["a", "b"])
    page.evaluate("App.set({focusLine: 4, selectedLine: 4})")
    page.evaluate("App.set({sampleIndex: 1})")
    assert page.evaluate("[App.state().focusLine, App.state().selectedLine]") == [4, 4]
    two = open_chart({"s.metaphlan": BASIC, "t.metaphlan": BASIC}, fmt="metaphlan", names=["s", "t"])
    two.evaluate("App.set({focusLine: 5, selectedLine: 5})")   # UNCLASSIFIED
    two.evaluate("App.set({sampleIndex: 1})")
    assert two.evaluate("[App.state().focusLine, App.state().selectedLine]") == [5, 5]
