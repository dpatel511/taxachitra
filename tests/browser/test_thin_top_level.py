"""A top-level row too thin to see (for example root beside 99.9% unclassified) is named above the
chart with a button that zooms to it, so the classified part is never only reachable from the table.

Expected numbers are written by hand from the inputs.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from test_chains import caption_text  # noqa: E402  (after the skip: it imports Playwright)

# Total 10,000: root is 10 (0.10%), a fraction of a pixel at any chart height.
MOSTLY_UNCLASSIFIED = ("99.90\t9990\t9990\tU\t0\tunclassified\n"
                       "0.10\t10\t0\tR\t1\troot\n"
                       "0.10\t10\t10\tS\t562\t  Escherichia coli\n")
BASIC = (Path(__file__).parents[1] / "data" / "synthetic_basic.kreport").read_text(encoding="utf-8")
T = 2000


def thin(page):
    return page.locator("#thin")


def test_thin_root_is_named_with_its_count_and_a_show_button(open_chart):
    page = open_chart({"m.kreport": MOSTLY_UNCLASSIFIED})
    note = thin(page)
    assert note.is_visible(timeout=T)
    assert note.inner_text(timeout=T).startswith("Too thin to see at this scale: root, 10 fragments (0.10% of total)")
    note.locator('button[data-line="2"]').click(timeout=T)
    assert page.evaluate("App.state().focusLine") == 2
    assert not note.is_visible()  # zoomed: the focused row fills the chart


def test_exported_figure_names_the_thin_row(open_chart):
    page = open_chart({"m.kreport": MOSTLY_UNCLASSIFIED})
    assert "Too thin to see at this scale: root, 10 fragments (0.10% of total)" in page.evaluate("Export.svg()")
    page.evaluate("App.set({focusLine: 2})")
    assert "Too thin to see" not in page.evaluate("Export.svg()")


def test_no_note_when_every_top_level_row_can_be_seen(open_chart):
    page = open_chart({"b.kreport": BASIC})
    assert page.locator("#thin").is_hidden(timeout=T)


def test_metaphlan_value_is_shown_as_written(open_chart):
    text = ("#mpa_vTest\n#SampleID\tm\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
            "UNCLASSIFIED\t-1\t99.99\t\nk__Bacteria\t2\t0.01\t\nk__Bacteria|p__Firmicutes\t2|1239\t0.01\t\n")
    page = open_chart({"m.metaphlan": text}, fmt="metaphlan")
    assert thin(page).inner_text(timeout=T).startswith("Too thin to see at this scale: Bacteria, 0.01%")


def test_note_returns_on_going_back_to_all(open_chart):
    page = open_chart({"m.kreport": MOSTLY_UNCLASSIFIED})
    page.evaluate("App.set({focusLine: 2})")
    assert thin(page).is_hidden(timeout=T)
    page.locator('#breadcrumb button[data-line=""]').click(timeout=T)
    assert thin(page).is_visible(timeout=T)


# --- many top-level rows (#71): thin ones are merged as at every other level -----------------

def flat(n):
    """n top-level species of 1 read each, line i holding taxid i."""
    return "".join(f"{100 / n:.2f}\t1\t1\tS\t{i}\tsp{i}\n" for i in range(1, n + 1))


# Total 100,000: A fills the column but for B and C, 20 and 10 reads, each far below 2 px. C's
# clade count is 3 more than its direct count.
TWO_THIN = "99.97\t99970\t99970\tS\t11\tA\n0.02\t20\t20\tS\t12\tB\n0.01\t10\t7\tS\t13\tC\n"


def boxes(page):
    return page.locator("#icicle g[data-kind]").evaluate_all(
        "gs => gs.map(g => [g.dataset.kind, g.dataset.line, Number(g.dataset.value)])")


def test_thin_top_level_rows_are_merged_and_their_sum_is_kept(open_chart):
    page = open_chart({"f.kreport": flat(2000)})
    assert boxes(page) == [["small", "", 2000]]
    title = page.locator("#icicle g title").text_content()
    assert title.startswith("2000 smaller taxa: 2,000 fragments at the top level, merged because each is under 2 px high")
    assert "report lines: 1, 2, 3" in title and "and 1980 more" in title


def test_a_merged_top_level_block_carries_its_rows_mismatch(open_chart):
    page = open_chart({"b.kreport": TWO_THIN}, fmt="bracken")
    assert boxes(page) == [["taxon", "1", 99970], ["small", "", 30]]
    small = page.locator('#icicle g[data-kind="small"]')
    assert "warn" in small.get_attribute("class")
    assert "in these merged rows themselves (not rows further below): unaccounted: 3" in small.locator("title").text_content()
    note = thin(page).inner_text(timeout=T)
    assert "B, 20 count (Bracken estimate) (0.02% of total)" in note and "C, 10 count" in note and "more" not in note
    thin(page).locator('button[data-line="3"]').click(timeout=T)
    assert page.evaluate("App.state().focusLine") == 3


def test_choosing_the_merged_top_level_block_changes_nothing(open_chart):
    page = open_chart({"b.kreport": TWO_THIN}, fmt="bracken")
    page.evaluate("App.set({selectedLine: 1})")
    page.locator('#icicle g[data-kind="small"]').dispatch_event("click")
    assert page.evaluate("[App.state().focusLine, App.state().selectedLine]") == [None, 1]


def test_the_note_names_ten_thin_rows_and_counts_the_rest(open_chart):
    page = open_chart({"f.kreport": flat(2000)})
    assert thin(page).locator("button").count() == 10
    text = thin(page).inner_text(timeout=T)
    assert text.startswith("Too thin to see at this scale: sp1, 1 fragments") and text.endswith("; and 1,990 more top-level rows")
    figure = caption_text(page)  # lines joined: where they break depends on the font
    assert "sp10, 1 fragments" in figure and "sp11, 1 fragments" not in figure
    assert "; and 1,990 more top-level rows" in figure
    page.evaluate("App.set({search: 'sp1999'})")  # every row stays in the table
    assert page.locator('#rows tr[data-line="1999"]').count() == 1
