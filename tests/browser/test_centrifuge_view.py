"""Centrifuge reports in the page: unit, root ("-" at the top level) and the main-ranks switch.

Expected numbers are written by hand from tests/data/synthetic_basic.centrifuge.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from test_export import download, joined  # noqa: E402  (after the skip: it imports Playwright)

BASIC = (Path(__file__).parents[1] / "data" / "synthetic_basic.centrifuge").read_text(encoding="utf-8")
UNIT = "reads (a mate pair counts once)"
NEUTRAL, UNCLASSIFIED = "#B8B8B8", "#999999"
T = 2000


def hue(page, line):
    return page.evaluate(f"""() => document.querySelector('#icicle g[data-line="{line}"][data-kind="taxon"]')
                             .style.getPropertyValue('--hue')""")


def test_header_states_the_unit(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    assert page.locator("#total").inner_text(timeout=T) == "1,000"
    assert page.locator("#unit").inner_text(timeout=T) == UNIT


def test_root_and_unranked_rows_above_a_main_rank_are_not_coloured_as_taxa(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    # Lines: 1 unclassified, 2 root (-), 3 cellular organisms (-), 4 Bacteria (D), 18 Viruses (D).
    assert hue(page, 1) == UNCLASSIFIED
    assert hue(page, 2) == NEUTRAL and hue(page, 3) == NEUTRAL
    assert hue(page, 4) not in (NEUTRAL, UNCLASSIFIED) and hue(page, 18) not in (NEUTRAL, UNCLASSIFIED)
    assert hue(page, 4) != hue(page, 18)
    # A "-" row below a main rank takes its ancestors' colour: Terrabacteria group (12) under Bacteria.
    # A "-" row below a main rank takes its ancestors' colour: Escherichia coli K-12 (11) under
    # E. coli (10). (Terrabacteria group, 12, shares a box with Bacillota, 13: same value.)
    assert hue(page, 11) == hue(page, 10) and hue(page, 11) not in (NEUTRAL, UNCLASSIFIED)


def test_hidden_rows_add_their_direct_counts_to_the_shown_ancestor(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    view = page.evaluate("""() => { var v = App.view(0, true);
        return [10, 13].map(l => [l, v.byLine[l].hiddenDirect, v.byLine[l].size,
                                  v.byLine[l].parent ? v.byLine[l].parent.line : null]); }""")
    # E. coli (10) holds K-12's 50 direct reads; Bacillota (13) attaches to Bacteria (4).
    assert view == [[10, 50, 500, 9], [13, 0, 95, 4]]


def test_main_ranks_hides_unranked_rows_below_the_top(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    page.locator("#main-ranks").set_checked(True, timeout=T)
    # Hidden: cellular organisms (3), Escherichia coli K-12 (11), Terrabacteria group (12),
    # unclassified sequences (19). Root (2) stays: it is a top-level row.
    assert page.locator("#hidden-count").get_attribute("data-value", timeout=T) == "4"
    shown = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-kind=\"taxon\"]'))"
                          ".map(g => Number(g.dataset.line))")
    assert 2 in shown and 4 in shown
    assert not {3, 11, 12, 19} & set(shown)


def test_exported_figure_states_unit_and_hidden_rows(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    page.locator("#main-ranks").set_checked(True, timeout=T)
    _, body = download(page, "export-svg")
    cap = joined(body)
    assert f"Total: 1,000 {UNIT}" in cap
    assert 'Main ranks only: 4 rows with rank "-" hidden' in cap


def test_tsvs_state_the_unit(open_chart):
    page = open_chart({"b.centrifuge": BASIC}, fmt="centrifuge")
    lines = page.evaluate("Export.sampleTsv()").split("\n")
    assert lines[0].endswith("\tline\tunit") and lines[2] == "1\troot\t-\t900\t10\t90.000000\t2\t" + UNIT
    assert page.evaluate("Export.crossTsv()").split("\n")[2].endswith("\t" + UNIT)
