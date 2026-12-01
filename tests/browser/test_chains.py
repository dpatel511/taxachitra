"""Rows that repeat their parent's value (docs/chain-design.md): equal chains drawn as one box,
and the opening number of columns chosen from the report.

Expected numbers are written by hand from the inputs.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

T = 2000
SVG_NS = "{http://www.w3.org/2000/svg}"
# root, A, B and C all hold 10 with nothing of their own; C splits into D1 and D2.
CHAIN = ("100.00\t10\t0\tR\t1\troot\n"
         "100.00\t10\t0\tD\t2\t  A\n"
         "100.00\t10\t0\tP\t3\t    B\n"
         "100.00\t10\t0\tC\t4\t      C\n"
         "60.00\t6\t6\tO\t5\t        D1\n"
         "40.00\t4\t4\tO\t6\t        D2\n")
# root has a direct count of 1, so the chain starts at A.
DIRECT = ("100.00\t11\t1\tR\t1\troot\n"
          "90.91\t10\t0\tD\t2\t  A\n"
          "90.91\t10\t0\tP\t3\t    B\n"
          "54.55\t6\t6\tO\t5\t      D1\n"
          "36.36\t4\t4\tO\t6\t      D2\n")
# All ranks: root, A and A1 hold 10 (A1 has 4 of its own). Main ranks: A1 is hidden and A
# holds its 4 at a hidden level, so only root and A merge.
HIDDEN = ("100.00\t10\t0\tR\t1\troot\n"
          "100.00\t10\t0\tD\t2\t  A\n"
          "100.00\t10\t4\tD1\t3\t    A1\n"
          "60.00\t6\t6\tP\t4\t      B\n")
MPA_HEAD = "#mpa_vTest\n#SampleID\tm\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
# k__A and p__B both hold 100.0; p__B splits.
MPA_CHAIN = MPA_HEAD + ("k__A\t1\t100.0\t\nk__A|p__B\t1|2\t100.0\t\n"
                        "k__A|p__B|c__C\t1|2|3\t60.0\t\nk__A|p__B|c__D\t1|2|4\t40.0\t\n")
# p__X has no row (a placeholder): nothing merges.
MPA_PLACEHOLDER = MPA_HEAD + "k__A\t1\t100.0\t\nk__A|p__X|c__Y\t1||3\t100.0\t\n"


def chains(page):
    return page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-chain]'))"
                         ".map(g => [Number(g.dataset.line), g.dataset.chain])")


def label(page, line):
    return page.locator(f'#icicle g[data-line="{line}"][data-kind="taxon"] text').first.text_content(timeout=T)


def column(page, line):
    return page.evaluate(f"""() => {{
        var svg = document.getElementById('icicle'), w = Number(svg.getAttribute('viewBox').split(' ')[2]);
        var g = svg.querySelector('g[data-line="{line}"][data-kind="taxon"]');
        return Math.round(Number(g.querySelector('rect').getAttribute('x')) / (w / App.state().columns));
    }}""")


def test_equal_chain_is_one_box_and_the_next_column_holds_its_split(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    assert chains(page) == [[4, "1 2 3 4"]]
    assert page.locator('#icicle g[data-kind="taxon"][data-line="1"]').count() == 0
    assert label(page, 4) == "root › A › B › C"
    assert column(page, 5) == 1 and column(page, 6) == 1
    title = page.locator('#icicle g[data-line="4"][data-kind="taxon"] title').text_content()
    assert all(f"line {n}" in title for n in (1, 2, 3, 4))
    assert "drawn as one box" in page.locator("#icicle-note").inner_text()


def test_a_direct_count_breaks_the_chain(open_chart):
    page = open_chart({"d.kreport": DIRECT})
    assert chains(page) == [[3, "2 3"]]


def test_main_ranks_merges_after_hiding(open_chart):
    page = open_chart({"h.kreport": HIDDEN})
    assert chains(page) == [[3, "1 2 3"]]
    page.locator("#main-ranks").set_checked(True, timeout=T)
    assert chains(page) == [[2, "1 2"]]


def test_metaphlan_equal_chain_merges_but_never_a_placeholder(open_chart):
    page = open_chart({"m.metaphlan": MPA_CHAIN}, fmt="metaphlan")
    assert chains(page) == [[5, "4 5"]]  # file lines 4 and 5, after three header lines
    page = open_chart({"p.metaphlan": MPA_PLACEHOLDER}, fmt="metaphlan")
    assert chains(page) == []


def test_click_zooms_to_the_last_row_and_search_marks_the_box(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    page.evaluate("App.set({search: 'B'})")
    assert page.locator('#icicle g[data-line="4"][data-kind="taxon"]').get_attribute("data-match") == "true"
    page.locator('#icicle g[data-line="4"][data-kind="taxon"] rect').click(timeout=T)
    assert page.evaluate("App.state().focusLine") == 4
    crumbs = page.locator("#breadcrumb button").all_text_contents()
    assert crumbs == ["All", "root", "A", "B", "C"]


def test_a_long_chain_label_names_its_ends(open_chart):
    long = CHAIN.replace("  A\n", "  Alphaproteobacteria group\n").replace("    B\n", "    Betaproteobacteria group\n")
    page = open_chart({"l.kreport": long})
    page.set_viewport_size({"width": 700, "height": 700})
    page.evaluate("App.set({columns: 3})")
    text = label(page, 4)
    assert text.startswith("root › … › C (4 levels)") or text.startswith("root › …")


def test_caption_counts_merged_chains(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    assert "1 run of rows with the same value is drawn as one box" in page.evaluate("Export.svg()")


# Bacteria's value differs from its only child's by rounding only, so both are drawn at 90.00000;
# their values differ, so they are not one box.
MPA_ROUNDING = MPA_HEAD + ("k__Bacteria\t2\t89.99999\t\nk__Bacteria|p__Firmicutes\t2|1239\t90.00000\t\n"
                           "k__Bacteria|p__Firmicutes|c__A\t2|1239|3\t50.00000\t\n"
                           "k__Bacteria|p__Firmicutes|c__B\t2|1239|4\t40.00000\t\n")


def test_rows_of_the_same_drawn_size_but_different_values_are_not_merged(open_chart):
    page = open_chart({"r.metaphlan": MPA_ROUNDING}, fmt="metaphlan")
    assert chains(page) == []
    assert page.locator('#icicle g[data-line="4"][data-kind="taxon"]').count() == 1  # Bacteria, file line 4
    assert "89.99999" in page.locator('#icicle g[data-line="4"][data-kind="taxon"] title').text_content()
    assert "90.00000" in page.locator('#icicle g[data-line="5"][data-kind="taxon"] title').text_content()


def test_tooltip_and_details_give_each_members_value(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    title = page.locator('#icicle g[data-line="4"][data-kind="taxon"] title').text_content()
    for line, name, rank, taxid in ((1, "root", "R", 1), (2, "A", "D", 2), (3, "B", "P", 3), (4, "C", "C", 4)):
        assert f"  {name} (rank {rank}, taxid {taxid}, line {line}): 10 fragments\n" in title
    page.evaluate("App.set({selectedLine: 2})")
    assert page.locator('#details [data-field="chain"]').inner_text() == (
        "Drawn in one box with the rows of the same value: "
        "root (10 fragments) › A (10 fragments) › B (10 fragments) › C (10 fragments)")
    page = open_chart({"m.metaphlan": MPA_CHAIN}, fmt="metaphlan")
    title = page.locator('#icicle g[data-line="5"][data-kind="taxon"] title').text_content()
    assert "  A (rank k, taxid 1, line 4): 100.0%\n" in title and "  B (rank p, taxid 2, line 5): 100.0%\n" in title
    page.evaluate("App.set({selectedLine: 4})")
    assert page.locator('#details [data-field="chain"]').inner_text() == (
        "Drawn in one box with the rows of the same value: A (100.0%) › B (100.0%)")


def caption_text(page):
    """The exported figure's caption as one string (wrapped lines joined without a separator)."""
    root = ET.fromstring(page.evaluate("Export.svg()").encode("utf-8"))
    g = [e for e in root.iter(SVG_NS + "g") if e.get("id") == "caption"]
    return "".join("".join(t.itertext()) for t in g[0].iter(SVG_NS + "text"))


def test_a_top_level_row_that_starts_a_chain_is_not_called_thin(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    assert page.locator("#thin").is_hidden(timeout=T)
    assert "Too thin" not in caption_text(page)


def test_caption_names_the_selected_row_not_the_last_member(open_chart):
    page = open_chart({"c.kreport": CHAIN})
    page.evaluate("App.set({selectedLine: 1})")
    assert "Selected (outlined): root (line 1)" in caption_text(page)
    page.evaluate("App.set({selectedLine: 3})")
    assert "Selected (outlined): B (line 3)" in caption_text(page)


# Every row but root matches "x"; root, Xa, Xb and Xc are one box.
CHAIN_X = ("100.00\t10\t0\tR\t1\troot\n"
           "100.00\t10\t0\tD\t2\t  Xa\n"
           "100.00\t10\t0\tP\t3\t    Xb\n"
           "100.00\t10\t0\tC\t4\t      Xc\n"
           "60.00\t6\t6\tO\t5\t        Xd1\n"
           "40.00\t4\t4\tO\t6\t        Xd2\n")


def test_search_status_counts_every_matching_row_in_a_chain_box(open_chart):
    page = open_chart({"x.kreport": CHAIN_X})
    page.evaluate("App.set({search: 'x'})")
    count = [int(page.locator(f"#{i}").get_attribute("data-value")) for i in ("match-count", "match-boxed")]
    assert count == [5, 5]
    text = page.locator("#search-status").inner_text()
    assert text == "5 rows match; 5 have a box in the chart, marked by a bar at the left edge."


# ---- opening columns ----------------------------------------------------------

def near_chain(levels):
    """Bracken report: each row holds one less than its parent; the last has nothing beneath it."""
    rows = [f"100.00\t{1000 - i}\t{1000 - i if i == levels - 1 else 0}\tS\t{i + 1}\t{'  ' * i}level {i}\n"
            for i in range(levels)]
    rows[0] = rows[0].replace("\tS\t", "\tR\t", 1)
    return "".join(rows)


def test_opening_columns_reach_the_end_of_a_dominant_lineage(open_chart):
    page = open_chart({"n.bracken": near_chain(9)}, fmt="bracken")
    assert page.evaluate("App.state().columns") == 9
    page.evaluate("App.set({columns: 3})")
    page.click("#reset", timeout=T)
    assert page.evaluate("App.state().columns") == 9


def test_opening_columns_are_capped_at_12(open_chart):
    page = open_chart({"n.bracken": near_chain(20)}, fmt="bracken")
    assert page.evaluate("App.state().columns") == 12


def test_a_report_that_splits_early_opens_at_6(open_chart):
    basic = (Path(__file__).parents[1] / "data" / "synthetic_basic.kreport").read_text(encoding="utf-8")
    page = open_chart({"b.kreport": basic})
    assert page.evaluate("App.state().columns") == 6
