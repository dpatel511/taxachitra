"""A top-level row too thin to see (for example root beside 99.9% unclassified) is named above the
chart with a button that zooms to it, so the classified part is never only reachable from the table.

Expected numbers are written by hand from the inputs.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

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
