"""The "main ranks only" switch (web/app.js, web/view.js, web/model.js).

Expected numbers are written by hand from the inputs. The switch is driven through the
page's checkbox, not through App.set, so that the control itself is tested.
"""

from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

BASIC_PATH = Path(__file__).parents[1] / "data" / "synthetic_basic.kreport"
BASIC = BASIC_PATH.read_text(encoding="utf-8")
# Same lineage for taxid 562 as in BASIC, without numbered ranks; total 200.
SECOND = ("25.00\t50\t50\tU\t0\tunclassified\n"
          "75.00\t150\t0\tR\t1\troot\n"
          "75.00\t150\t0\tD\t2\t  Bacteria\n"
          "75.00\t150\t0\tP\t1224\t    Pseudomonadota\n"
          "75.00\t150\t150\tS\t562\t      Escherichia coli\n")
# Taxid 83333 is a species here (shown) and a strain, S1, in BASIC (hidden).
THIRD = ("100.00\t10\t0\tR\t1\troot\n"
         "100.00\t10\t10\tS\t83333\t  Escherichia coli K-12\n")
# Bracken: the hidden row H (R1) is short by 3.
HIDDEN_UNACCOUNTED = ("100.00\t10\t0\tR\t1\troot\n"
                      "90.00\t9\t9\tS\t10\t  A\n"
                      "50.00\t5\t0\tR1\t20\t  H\n"
                      "20.00\t2\t2\tS\t30\t    B\n")
# Bracken: the hidden row H (R1) is exceeded by its child B by 2.
HIDDEN_OVER = ("100.00\t10\t0\tR\t1\troot\n"
               "30.00\t3\t0\tR1\t20\t  H\n"
               "50.00\t5\t5\tS\t30\t    B\n")
# Bracken: tiny is merged into a small box; its hidden child tiny1 (G1) is exceeded by 2.
SMALL_HIDDEN_OVER = ("100.00\t10000\t0\tR\t1\troot\n"
                     "99.90\t9990\t9990\tS\t10\t  big\n"
                     "0.10\t10\t0\tG\t20\t  tiny\n"
                     "0.10\t10\t0\tG1\t21\t    tiny1\n"
                     "0.12\t12\t12\tS\t30\t      tinier\n")
# A zero-count numbered rank with zero-count rows below it: sub (G1) and zs1 (S1) are hidden.
ZERO_NUMBERED = ("100.00\t10\t0\tG\t5\tgenus\n"
                 "100.00\t10\t10\tS\t6\t  alpha\n"
                 "0.00\t0\t0\tG1\t7\t  sub\n"
                 "0.00\t0\t0\tS\t8\t    zspec\n"
                 "0.00\t0\t0\tS1\t9\t      zs1\n")
# Root, then 39 numbered levels, each the only child of the one before.
DEEP = "".join(f"100.00\t10\t{10 if i == 40 else 0}\t{'R' if i == 1 else 'S' + str(i)}\t{i}\t"
               f"{'  ' * (i - 1)}level {i}\n" for i in range(1, 41))

T = 2000  # ms: a missing control fails fast instead of waiting 30 s


def box(page, line, kind="taxon"):
    return page.locator(f'#icicle g[data-line="{line}"][data-kind="{kind}"]')


def state(page):
    return page.evaluate("App.state()")


def switch(page, on):
    page.locator("#main-ranks").set_checked(on, timeout=T)


def hidden_count(page):
    c = page.locator("#hidden-count")
    return c.inner_text(timeout=T), c.get_attribute("data-value", timeout=T)


def column(page, line, kind="taxon"):
    """Column index of a box, from its x and the chart width."""
    return page.evaluate(f"""() => {{
        var svg = document.getElementById('icicle'), w = Number(svg.getAttribute('viewBox').split(' ')[2]);
        var g = svg.querySelector('g[data-line="{line}"][data-kind="{kind}"]');
        return Math.round(Number(g.querySelector('rect').getAttribute('x')) / (w / App.state().columns));
    }}""")


def table_lines(page):
    return page.evaluate("() => Array.from(document.querySelectorAll('#rows tbody tr[data-line]'))"
                         ".map(tr => Number(tr.dataset.line))")


def field(page, name):
    return page.locator(f'#details [data-field="{name}"]')


def test_switch_is_off_by_default(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert page.locator("#main-ranks").is_checked(timeout=T) is False
    assert state(page)["mainOnly"] is False
    text, value = hidden_count(page)
    assert value == "0"
    assert text == "all ranks shown; main ranks only would hide 2 rows"
    assert box(page, 3).count() == 1  # cellular organisms, R1


def test_switch_on_hides_numbered_rows_and_attaches_children_upward(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert column(page, 4) == 2  # Bacteria under cellular organisms
    switch(page, True)
    assert state(page)["mainOnly"] is True
    assert hidden_count(page) == ("2 rows hidden", "2")
    assert box(page, 3).count() == 0 and box(page, 8).count() == 0
    assert column(page, 4) == 1 and column(page, 10) == 1  # now directly under root
    hidden = box(page, 7, "hidden-direct")
    assert hidden.get_attribute("data-value") == "100"
    assert "at hidden levels: 100" in hidden.locator("title").text_content()
    assert "at hidden levels: 100 fragments" in box(page, 7).locator("title").text_content()
    switch(page, False)
    assert state(page)["mainOnly"] is False
    assert box(page, 3).count() == 1
    assert hidden_count(page)[1] == "0"


def test_one_row_hidden_is_singular(open_chart):
    page = open_chart({"b.kreport": HIDDEN_OVER}, fmt="bracken")
    switch(page, True)
    assert hidden_count(page) == ("1 row hidden", "1")


def test_the_hidden_count_does_not_build_the_main_ranks_view(open_chart):
    # #73: that view is a second copy of every row; it is built when the switch is first used.
    page = open_chart({"a.kreport": "100.00\t5\t5\tR\t1\troot\n", "b.kreport": BASIC})
    assert hidden_count(page) == ("all ranks shown; main ranks only would hide 0 rows", "0")
    page.evaluate("""() => { const real = Model.viewTree; window.built = [];
        Model.viewTree = (tree, mainOnly) => { window.built.push(mainOnly); return real(tree, mainOnly); }; }""")
    page.evaluate("App.set({sampleIndex: 1})")
    assert hidden_count(page) == ("all ranks shown; main ranks only would hide 2 rows", "0")
    assert page.evaluate("window.built") == [False]
    switch(page, True)
    assert hidden_count(page) == ("2 rows hidden", "2")
    assert page.evaluate("window.built") == [False, True]


def test_the_table_still_lists_every_row(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    switch(page, True)
    assert table_lines(page) == list(range(1, 11))


@pytest.mark.parametrize("text, kind, title, hidden_line", [
    (HIDDEN_UNACCOUNTED, "hidden-unaccounted", "unaccounted at hidden levels: 3", 3),
    (HIDDEN_OVER, None, "children exceed a hidden level by 2", 2),
], ids=["unaccounted", "over"])
def test_hidden_mismatches_stay_visible_with_their_warnings(open_chart, text, kind, title, hidden_line):
    page = open_chart({"b.kreport": text}, fmt="bracken")
    switch(page, True)
    root = box(page, 1)
    assert "warn" in root.get_attribute("class")
    assert title in root.locator("title").text_content()
    assert f"warning, line {hidden_line}: " in root.locator("title").text_content()
    if kind:
        area = box(page, 1, kind)
        assert "warn" in area.get_attribute("class") and area.get_attribute("data-value") == "3"
    else:
        assert root.get_attribute("data-over") == "2"
    page.evaluate("App.set({selectedLine: 1})")
    assert title in field(page, "mismatch").inner_text()
    assert f"line {hidden_line}: " in field(page, "warnings").inner_text()
    assert any(t.startswith(f"line {hidden_line}: ") for t in page.locator("#check li").all_text_contents())


def test_small_box_names_mismatches_at_hidden_levels(open_chart):
    page = open_chart({"b.kreport": SMALL_HIDDEN_OVER}, fmt="bracken")
    small = box(page, 1, "small")
    assert "children exceed" not in small.locator("title").text_content()  # tiny1 is a row further below
    switch(page, True)
    small = box(page, 1, "small")
    assert "warn" in small.get_attribute("class")
    assert ("in these merged rows themselves, and in rows at hidden levels folded into them"
            " (not other rows further below): children exceed their clade by 2") in small.locator("title").text_content()


def test_selecting_a_hidden_row_zooms_to_its_shown_ancestor(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    switch(page, True)
    page.click('#rows tr[data-line="8"]')  # K-12, rank S1
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (7, 8)
    assert page.locator("#breadcrumb button").all_inner_texts()[-1] == "Escherichia coli"
    assert page.locator("#details h2").inner_text() == "Escherichia coli K-12"
    assert "this row is at a hidden level" in field(page, "mismatch").inner_text()
    assert page.locator('#icicle g.selected').count() == 0  # no other box takes the selection
    page.evaluate("App.set({focusLine: 3})")  # cellular organisms, R1
    assert state(page)["focusLine"] == 2


def test_switching_on_while_zoomed_on_a_hidden_row(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({focusLine: 3, selectedLine: 3})")
    switch(page, True)
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (2, 3)
    assert page.locator("#breadcrumb button").all_inner_texts() == ["All", "root"]


def test_a_long_hidden_chain_reaches_the_root(open_chart):
    page = open_chart({"deep.kreport": DEEP})
    page.evaluate("App.set({focusLine: 40})")
    switch(page, True)
    assert hidden_count(page) == ("39 rows hidden", "39")
    assert state(page)["focusLine"] == 1
    assert box(page, 1, "hidden-direct").get_attribute("data-value") == "10"


def test_percentage_of_a_hidden_parent_says_so(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({selectedLine: 4})")  # Bacteria, under cellular organisms
    assert field(page, "pct-parent").inner_text() == "75.95% of cellular organisms (line 3)"
    switch(page, True)
    assert field(page, "pct-parent").inner_text() == (
        "75.95% of cellular organisms (line 3, at a hidden level)")
    page.evaluate("App.set({selectedLine: 8})")  # K-12: its parent is shown
    assert field(page, "pct-parent").inner_text() == "33.33% of Escherichia coli (line 7)"


def test_zero_rows_at_hidden_levels_are_counted(open_chart):
    page = open_chart({"z.kreport": ZERO_NUMBERED})
    note = "3 listed rows have a count of 0 and no box."
    assert note in page.locator("#icicle-note").inner_text()
    switch(page, True)
    assert note in page.locator("#icicle-note").inner_text()
    assert "3 rows below it have a count of 0 and no box" in box(page, 1).locator("title").text_content()
    page.evaluate("App.set({focusLine: 4})")  # zspec: zs1 is hidden below it
    assert "every row below it have a count of 0. 1 listed row has" in page.locator("#icicle-note").inner_text()


def test_search_status_stays_exact_with_hidden_rows(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    switch(page, True)
    page.fill("#search", "coli")
    count = [int(page.locator(f"#{i}").get_attribute("data-value")) for i in ("match-count", "match-boxed")]
    assert count == [2, 1]  # E. coli has a box; K-12 is at a hidden level
    assert "1 is in the table only" in page.locator("#search-status").inner_text()


def test_switching_samples_keeps_the_setting_and_states_the_new_count(open_chart):
    page = open_chart({"a.kreport": BASIC, "b.kreport": SECOND, "c.kreport": THIRD})
    switch(page, True)
    page.select_option("#sample-select", "1")
    assert page.locator("#main-ranks").is_checked() is True
    assert state(page)["mainOnly"] is True
    assert hidden_count(page) == ("0 rows hidden", "0")
    page.select_option("#sample-select", "0")
    assert hidden_count(page) == ("2 rows hidden", "2")


def test_a_taxid_shown_in_one_sample_and_hidden_in_another(open_chart):
    page = open_chart({"a.kreport": BASIC, "c.kreport": THIRD})
    page.evaluate("App.set({sampleIndex: 1})")
    switch(page, True)
    page.evaluate("App.set({focusLine: 2, selectedLine: 2})")  # K-12, a species here
    assert state(page)["focusLine"] == 2
    page.select_option("#sample-select", "0")  # K-12 is an S1 row there: hidden
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (7, 8)
    assert page.locator("#details h2").inner_text() == "Escherichia coli K-12"
