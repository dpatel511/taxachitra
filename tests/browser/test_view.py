"""The visible page: header, icicle, details and zoom (web/view.js and web/app.js).

Expected numbers are written by hand from the inputs.
"""

import hashlib
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from taxachitra import __version__  # noqa: E402

BASIC_PATH = Path(__file__).parents[1] / "data" / "synthetic_basic.kreport"
BASIC = BASIC_PATH.read_text(encoding="utf-8")
# Same lineage for taxid 562 as in BASIC; total 200.
SECOND = ("25.00\t50\t50\tU\t0\tunclassified\n"
          "75.00\t150\t0\tR\t1\troot\n"
          "75.00\t150\t0\tD\t2\t  Bacteria\n"
          "75.00\t150\t0\tP\t1224\t    Pseudomonadota\n"
          "75.00\t150\t150\tS\t562\t      Escherichia coli\n")
NO_UNCLASSIFIED = "100.00\t10\t0\tR\t1\troot\n100.00\t10\t10\tS\t562\t  Escherichia coli\n"
# Bracken: root is short by 3 (unaccounted), and A's child exceeds A by 2.
MISMATCH = ("100.00\t100\t0\tR\t1\troot\n"
            "50.00\t50\t0\tG\t10\t  A\n"
            "52.00\t52\t52\tS\t11\t    B\n"
            "47.00\t47\t47\tG\t20\t  C\n")
# Bracken: a tiny sibling whose child exceeds it by 2 is merged into a small box.
SMALL_OVER = ("100.00\t10000\t0\tR\t1\troot\n"
              "99.90\t9990\t9990\tS\t10\t  big\n"
              "0.10\t10\t0\tG\t20\t  tiny\n"
              "0.12\t12\t12\tS\t30\t    tinier\n")
# Bracken: the hidden row H (R1) is short by 3.
HIDDEN_UNACCOUNTED = ("100.00\t10\t0\tR\t1\troot\n"
                      "90.00\t9\t9\tS\t10\t  A\n"
                      "50.00\t5\t0\tR1\t20\t  H\n"
                      "20.00\t2\t2\tS\t30\t    B\n")
ZERO = "0.00\t0\t0\tU\t0\tunclassified\n0.00\t0\t0\tR\t1\troot\n"
# A genus with one counted child and two listed children of count 0.
ZERO_CHILDREN = ("100.00\t10\t0\tR\t1\troot\n"
                 "100.00\t10\t0\tG\t5\t  genus\n"
                 "100.00\t10\t10\tS\t6\t    alpha\n"
                 "0.00\t0\t0\tS\t7\t    beta\n"
                 "0.00\t0\t0\tS\t8\t    gamma\n")
# A zero-count species with two zero-count strains under a counted genus.
ZERO_SUBTREE = ("100.00\t10\t0\tR\t1\troot\n"
                "100.00\t10\t0\tG\t5\t  genus\n"
                "100.00\t10\t10\tS\t6\t    alpha\n"
                "0.00\t0\t0\tS\t7\t    zspec\n"
                "0.00\t0\t0\tS1\t8\t      zs1\n"
                "0.00\t0\t0\tS1\t9\t      zs2\n")
# A zero-count numbered rank with zero-count rows below it.
ZERO_NUMBERED = ("100.00\t10\t0\tG\t5\tgenus\n"
                 "100.00\t10\t10\tS\t6\t  alpha\n"
                 "0.00\t0\t0\tG1\t7\t  sub\n"
                 "0.00\t0\t0\tS\t8\t    zspec\n"
                 "0.00\t0\t0\tS1\t9\t      zs1\n")
# Every row 0, five levels deep.
ZERO_DEEP = ("0.00\t0\t0\tU\t0\tunclassified\n"
             "0.00\t0\t0\tR\t1\troot\n"
             "0.00\t0\t0\tD\t2\t  Bacteria\n"
             "0.00\t0\t0\tP\t1224\t    Pseudomonadota\n"
             "0.00\t0\t0\tS\t562\t      Escherichia coli\n")
HOSTILE_NAMES = ['</script><img src=x onerror="window.pwned=1">', '<b>bold</b> & "q" Ü菌']
HOSTILE = ("100.00\t10\t0\tR\t1\troot\n"
           f"60.00\t6\t6\tS\t10\t  {HOSTILE_NAMES[0]}\n"
           f"40.00\t4\t4\tS\t20\t  {HOSTILE_NAMES[1]}\n")
DEEP = "".join(f"100.00\t10\t{10 if i == 40 else 0}\t{'R' if i == 1 else 'S' + str(i)}\t{i}\t"
               f"{'  ' * (i - 1)}level {i}\n" for i in range(1, 41))

DEFAULT = {"focusLine": None, "selectedLine": None, "mainOnly": False, "columns": 6, "search": "",
           "sortKey": "line", "sortDesc": False, "tab": "sample", "crossSort": "order", "crossDesc": False,
           "crossDirect": False}


def box(page, line, kind="taxon"):
    return page.locator(f'#icicle g[data-line="{line}"][data-kind="{kind}"]')


def state(page):
    return page.evaluate("App.state()")


def column0_lines(page):
    return page.evaluate("""() => Array.from(document.querySelectorAll('#icicle g[data-kind="taxon"]'))
        .filter(g => Number(g.querySelector('rect').getAttribute('x')) === 0)
        .map(g => Number(g.dataset.line))""")


def active(page):
    return page.evaluate("() => { var e = document.activeElement;"
                         " return e && e.dataset ? [Number(e.dataset.line), e.dataset.kind] : null; }")


def field(page, name):
    return page.locator(f'#details [data-field="{name}"]')


def test_header_shows_the_report_numbers(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert page.locator("#total").get_attribute("data-value") == "1000"
    assert page.locator("#unclassified").get_attribute("data-value") == "200"
    assert "fragments" in page.locator("header").inner_text()
    assert "20.00%" in page.locator("#unclassified").inner_text()
    assert page.locator("#check summary").inner_text() == "10 of 10 lines used, 0 warnings"


def test_no_unclassified_row(open_chart):
    page = open_chart({"r.kreport": NO_UNCLASSIFIED})
    assert page.locator("#unclassified").inner_text() == "no unclassified row in this report"
    assert page.locator("#unclassified").get_attribute("data-value") is None


def test_bracken_unit_text(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    assert "count (Bracken estimate)" in page.locator("header").inner_text()
    assert "fragments" not in page.locator("body").inner_text()


def test_unclassified_does_not_repeat_the_unit(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert page.locator("#unclassified").inner_text() == "200, 20.00% of total"
    assert page.locator("#unit").inner_text() == "fragments"


def test_file_details_are_folded_into_the_check_summary(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert page.locator("#sha256").is_hidden()
    page.locator("#check summary").click()
    assert page.locator("#sha256").is_visible()


def test_header_shows_the_file_hash_and_tool_version(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.locator("#check summary").click()
    text = page.locator("header").inner_text()
    assert hashlib.sha256(BASIC_PATH.read_bytes()).hexdigest() in text
    assert __version__ in text


def test_page_states_how_percentages_are_computed(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    text = page.locator("body").inner_text()
    assert "Percentages are computed from the counts" in text
    assert "report total" in text


def test_check_line_expands_to_every_warning(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    items = page.locator("#check li")
    assert page.locator("#check summary").inner_text() == "4 of 4 lines used, 2 warnings"
    assert not items.first.is_visible()
    page.locator("#check summary").click()
    assert items.count() == 2
    texts = items.all_inner_texts()
    assert texts[0].startswith("line 1: ") and "delta +3" in texts[0]
    assert texts[1].startswith("line 2: ") and "delta -2" in texts[1]
    assert all(items.nth(i).is_visible() for i in range(2))


def test_the_warning_list_is_built_once_per_sample(open_chart):
    # #71: not again on every zoom, search or resize; a page can hold thousands of warnings.
    page = open_chart({"b.kreport": MISMATCH, "c.kreport": BASIC}, fmt="bracken")
    first = page.locator("#check li").first
    first.evaluate("e => { e.dataset.kept = 'yes'; }")
    page.evaluate("App.set({focusLine: 1, search: 'a'}); window.dispatchEvent(new Event('resize'))")
    assert first.get_attribute("data-kept") == "yes"
    page.evaluate("App.set({sampleIndex: 1})")
    assert page.locator("#check li").all_text_contents() == ["No warnings."]
    page.evaluate("App.set({sampleIndex: 0})")
    texts = page.locator("#check li").all_text_contents()
    assert len(texts) == 2 and texts[0].startswith("line 1: ") and texts[1].startswith("line 2: ")


def test_check_line_counts_blank_lines(open_chart):
    page = open_chart({"basic.kreport": BASIC + "\n"})
    assert page.locator("#check summary").inner_text() == "10 of 11 lines used (1 blank), 0 warnings"


def test_sample_switch_changes_totals_and_keeps_the_focused_taxid(open_chart):
    page = open_chart({"a.kreport": BASIC, "b.kreport": SECOND})
    assert page.locator("#sample-select option").all_inner_texts() == ["a.kreport", "b.kreport"]
    page.evaluate("App.set({focusLine: 7, selectedLine: 7})")  # taxid 562
    page.select_option("#sample-select", "1")
    assert page.locator("#total").get_attribute("data-value") == "200"
    assert page.locator("#unclassified").get_attribute("data-value") == "50"
    assert state(page)["sampleIndex"] == 1
    assert state(page)["focusLine"] == 5 and state(page)["selectedLine"] == 5
    assert column0_lines(page) == [5]
    page.select_option("#sample-select", "0")
    assert state(page)["focusLine"] == 7
    page.evaluate("App.set({focusLine: 9, selectedLine: 9})")  # taxid 1239, absent from b
    page.evaluate("App.set({sampleIndex: 1})")
    assert state(page)["focusLine"] is None and state(page)["selectedLine"] is None
    assert page.locator("#sample-select").input_value() == "1"
    # root, Bacteria, Pseudomonadota and E. coli all hold 150: one box, drawn for E. coli (line 5).
    assert sorted(column0_lines(page)) == [1, 5]


def test_click_zooms_and_the_breadcrumb_returns(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert column0_lines(page) == [2, 1]  # root (800) above unclassified (200)
    # Click the box's rectangle, as a user does. Firefox's bounding box of the group also covers
    # the label text that the nested svg clips, so the group's centre lies in the next column.
    box(page, 4).locator("rect").click()  # Bacteria
    assert state(page)["focusLine"] == 4 and state(page)["selectedLine"] == 4
    assert column0_lines(page) == [4]
    crumbs = page.locator("#breadcrumb button")
    assert crumbs.all_inner_texts() == ["All", "root", "cellular organisms", "Bacteria"]
    crumbs.nth(1).click()
    assert column0_lines(page) == [2]
    crumbs.nth(0).click()
    assert state(page)["focusLine"] is None
    assert column0_lines(page) == [2, 1]


def test_enter_zooms(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    box(page, 4).focus()
    page.keyboard.press("Enter")
    assert state(page)["focusLine"] == 4
    assert column0_lines(page) == [4]
    assert active(page) == [4, "taxon"]


def test_arrow_keys_move_between_boxes(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    box(page, 2).focus()
    page.keyboard.press("ArrowDown")
    assert active(page) == [1, "taxon"]
    page.keyboard.press("ArrowUp")
    assert active(page) == [2, "taxon"]
    page.keyboard.press("ArrowRight")
    assert active(page) == [3, "taxon"]
    page.keyboard.press("ArrowRight")
    assert active(page) == [4, "taxon"]
    page.keyboard.press("ArrowDown")
    assert active(page) == [10, "taxon"]  # Eukaryota, below Bacteria
    page.keyboard.press("ArrowLeft")
    assert active(page) == [3, "taxon"]
    assert state(page)["focusLine"] is None  # moving does not zoom


def test_details_show_the_selected_row(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert "Select a box" in page.locator("#details").inner_text()
    page.evaluate("App.set({selectedLine: 7})")
    assert field(page, "lineage").inner_text() == (
        "root > cellular organisms > Bacteria > Pseudomonadota > Escherichia > Escherichia coli")
    assert field(page, "rank").inner_text() == "S"
    assert field(page, "taxid").inner_text() == "562"
    assert field(page, "line").inner_text() == "7"
    assert field(page, "clade").get_attribute("data-value") == "300"
    assert field(page, "direct").get_attribute("data-value") == "200"
    assert "fragments" in field(page, "clade").inner_text()
    assert field(page, "pct-total").inner_text() == "30.00%"
    assert field(page, "pct-parent").inner_text() == "75.00% of Escherichia (line 6)"
    assert field(page, "warnings").inner_text() == "none"


def test_details_list_the_row_warnings(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    page.evaluate("App.set({selectedLine: 2})")
    text = field(page, "warnings").inner_text()
    assert "delta -2" in text
    assert "children exceed this clade by 2" in page.locator("#details").inner_text()
    assert field(page, "pct-parent").inner_text() == "50.00% of root (line 1)"
    page.evaluate("App.set({selectedLine: 1})")
    assert field(page, "pct-parent").inner_text() == "- (top-level row)"
    assert "unaccounted: 3" in page.locator("#details").inner_text()


def test_copy_button_holds_the_taxid(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({selectedLine: 7})")
    copy = page.locator("#details button.copy")
    assert copy.get_attribute("data-taxid") == "562"
    copy.click()  # the clipboard may be refused for a file page; that is not a page error


def test_columns_limit_depth_and_mark_more(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({columns: 2})")
    assert page.locator("#columns").input_value() == "2"
    xs = page.evaluate("""() => Array.from(document.querySelectorAll('#icicle g rect'))
        .map(r => Number(r.getAttribute('x')))""")
    assert len(set(xs)) == 2
    assert box(page, 3).get_attribute("data-more") == "true"  # cellular organisms has children
    assert box(page, 2).get_attribute("data-more") is None
    assert "more" in box(page, 3).locator("title").text_content()
    page.fill("#columns", "3")
    page.dispatch_event("#columns", "change")
    assert state(page)["columns"] == 3
    assert box(page, 4).get_attribute("data-more") == "true"


def test_mismatch_boxes_carry_the_warning_class(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    unacc = box(page, 1, "unaccounted")
    assert "warn" in unacc.get_attribute("class")
    assert unacc.get_attribute("data-value") == "3"
    assert "unaccounted: 3" in unacc.locator("title").text_content()
    over = box(page, 2)
    assert over.get_attribute("data-over") == "2"
    assert "children exceed this clade by 2" in over.locator("title").text_content()
    for g in page.locator("#icicle g[data-over]").all():
        assert "warn" in g.get_attribute("class")
    # In the last column the unaccounted area is not drawn; the box itself carries it.
    page.evaluate("App.set({columns: 1})")
    root = box(page, 1)
    assert "warn" in root.get_attribute("class")
    assert "unaccounted: 3" in root.locator("title").text_content()


def test_selection_and_focus_keep_the_warning_outline(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    stroke = "g => { var s = getComputedStyle(g.querySelector('rect')); return [s.stroke, s.strokeDasharray]; }"
    plain = box(page, 2).evaluate(stroke)
    assert plain == ["rgb(213, 94, 0)", "6px, 3px"]
    page.evaluate("App.set({selectedLine: 2})")
    assert "selected" in box(page, 2).get_attribute("class")
    assert box(page, 2).evaluate(stroke) == plain
    box(page, 1, "unaccounted").focus()
    assert box(page, 1, "unaccounted").evaluate(stroke) == plain
    box(page, 2).focus()
    assert box(page, 2).evaluate(stroke) == plain


def test_zero_count_rows_that_are_not_drawn_are_stated(open_chart):
    page = open_chart({"z.kreport": ZERO_CHILDREN})
    assert box(page, 3).count() == 1
    assert box(page, 2, "small").count() == 0  # zero height: not drawn, not enlarged
    note = page.locator("#icicle-note").inner_text()
    assert "2 listed rows have a count of 0 and no box." in note
    assert "2 rows below it have a count of 0 and no box" in box(page, 2).locator("title").text_content()
    page.evaluate("App.set({focusLine: 4})")
    assert "The focused row and every row below it have a count of 0." in page.locator("#icicle-note").inner_text()


def zero_note(page):
    return page.locator("#icicle-note").inner_text()


def test_zero_rows_below_a_zero_row_are_counted(open_chart):
    page = open_chart({"z.kreport": ZERO_SUBTREE})
    assert "3 listed rows have a count of 0 and no box." in zero_note(page)
    page.evaluate("App.set({focusLine: 2})")  # genus
    assert "3 listed rows have a count of 0 and no box." in zero_note(page)
    assert "3 rows below it have a count of 0 and no box" in box(page, 2).locator("title").text_content()


def test_zero_rows_below_a_numbered_rank_are_counted(open_chart):
    page = open_chart({"z.kreport": ZERO_NUMBERED})
    assert "3 listed rows have a count of 0 and no box." in zero_note(page)


def test_deep_all_zero_report_counts_every_row(open_chart):
    page = open_chart({"z.kreport": ZERO_DEEP})
    assert "5 listed rows have a count of 0 and no box." in zero_note(page)
    page.evaluate("App.set({focusLine: 2})")  # root
    assert "3 listed rows have a count of 0 and no box." in zero_note(page)
    page.evaluate("App.set({focusLine: null, columns: 1})")
    assert "5 listed rows have a count of 0 and no box." in zero_note(page)


def test_small_box_with_a_mismatch_carries_the_warning_class(open_chart):
    page = open_chart({"b.kreport": SMALL_OVER}, fmt="bracken")
    small = box(page, 1, "small")
    assert "warn" in small.get_attribute("class")
    title = small.locator("title").text_content()
    assert "1 smaller taxon: 10" in title
    assert "children exceed their clade by 2" in title


def test_hidden_levels_are_labelled(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({mainOnly: true})")
    hidden = box(page, 7, "hidden-direct")
    assert hidden.get_attribute("data-value") == "100"
    assert "at hidden levels: 100" in hidden.locator("title").text_content()
    assert box(page, 3).count() == 0 and box(page, 8).count() == 0


def test_hidden_unaccounted_is_labelled_as_a_warning(open_chart):
    page = open_chart({"b.kreport": HIDDEN_UNACCOUNTED}, fmt="bracken")
    page.evaluate("App.set({mainOnly: true})")
    hidden = box(page, 1, "hidden-unaccounted")
    assert "warn" in hidden.get_attribute("class")
    assert "unaccounted at hidden levels: 3" in hidden.locator("title").text_content()


def test_colour_follows_the_taxid_and_boxes_have_titles(open_chart):
    page = open_chart({"a.kreport": BASIC, "b.kreport": SECOND})
    fill = "g => getComputedStyle(g.querySelector('rect')).fill"
    first = box(page, 7).evaluate(fill)
    page.evaluate("App.set({sampleIndex: 1})")
    assert box(page, 5).evaluate(fill) == first
    page.evaluate("App.set({sampleIndex: 0})")
    assert box(page, 7).evaluate(fill) != box(page, 9).evaluate(fill)  # another phylum
    titles = page.evaluate("""() => Array.from(document.querySelectorAll('#icicle g'))
        .map(g => g.querySelector('title') ? g.querySelector('title').textContent : '')""")
    assert titles and all(t.strip() for t in titles)


def test_all_zero_report(open_chart):
    page = open_chart({"z.kreport": ZERO})
    assert page.locator("#total").get_attribute("data-value") == "0"
    assert "- of total" in page.locator("#unclassified").inner_text()
    page.evaluate("App.set({selectedLine: 2})")
    assert field(page, "pct-total").inner_text() == "-"
    body = page.locator("body").inner_text()
    assert "NaN" not in body and "Infinity" not in body
    assert "Every count in this report is 0" in body
    assert "2 listed rows have a count of 0 and no box." in body


def test_hostile_names_appear_as_text(open_chart):
    page = open_chart({"h.kreport": HOSTILE})
    assert page.evaluate("document.querySelectorAll('img, b').length") == 0
    assert page.evaluate("window.pwned") is None
    assert HOSTILE_NAMES[0] in box(page, 2).locator("title").text_content()
    assert HOSTILE_NAMES[1] in box(page, 3).locator("title").text_content()
    page.evaluate("App.set({selectedLine: 2})")
    assert field(page, "lineage").inner_text() == "root > " + HOSTILE_NAMES[0]
    assert page.evaluate("document.querySelectorAll('img, b').length") == 0


def test_forty_level_tree(open_chart):
    page = open_chart({"deep.kreport": DEEP})
    widths = "() => Array.from(document.querySelectorAll('#icicle rect')).map(r => Number(r.getAttribute('width')))"
    for _ in range(40):
        if column0_lines(page) == [40]:
            break
        assert all(w > 0 for w in page.evaluate(widths))
        last = page.locator('#icicle g[data-kind="taxon"][data-more="true"]')
        if last.count() == 0:
            box(page, 40).click()
        else:
            last.first.click()
    assert column0_lines(page) == [40]
    assert all(w > 0 for w in page.evaluate(widths))
    # All 40 rows hold 10 with one row beneath each, so they are one box; clicking selects row 40.
    box(page, 40).click()
    assert field(page, "lineage").inner_text().count(" > ") == 39


def test_reset_restores_the_state(open_chart):
    page = open_chart({"a.kreport": BASIC, "b.kreport": SECOND})
    page.evaluate("App.set({sampleIndex: 1})")
    page.evaluate("App.set({focusLine: 3, selectedLine: 5, columns: 3, mainOnly: true,"
                  " sortKey: 'name', sortDesc: true})")
    page.fill("#search", "coli")
    page.click("#tab-cross")
    page.locator("#cross-direct").check(timeout=2000)
    page.click('#cross thead button[data-sort="clade:1"]', timeout=2000)
    assert state(page)["crossSort"] == "clade:1"
    page.click("#reset")
    assert state(page) == {**DEFAULT, "sampleIndex": 1}
    assert page.locator("#tab-sample").get_attribute("aria-selected") == "true"
    assert page.locator("#rows").is_visible() and not page.locator("#cross").is_visible()
    assert page.locator("#cross-direct").is_checked() is False
    assert page.locator("#columns").input_value() == "6"
    assert page.locator("#main-ranks").is_checked(timeout=2000) is False
    assert page.locator("#hidden-count").get_attribute("data-value", timeout=2000) == "0"
    assert page.locator("#search").input_value() == ""
    assert page.evaluate("() => Array.from(document.querySelectorAll('#rows tbody tr[data-line]'))"
                         ".map(tr => Number(tr.dataset.line))") == [1, 2, 3, 4, 5]


# Bracken: the hidden row H (R1) is exceeded by its child B by 2.
HIDDEN_OVER = ("100.00\t10\t0\tR\t1\troot\n"
               "30.00\t3\t0\tR1\t20\t  H\n"
               "50.00\t5\t5\tS\t30\t    B\n")
# Bracken: mid (line 3) is exceeded by its child by 2 and is about 20 px high in the chart.
SHORT_OVER = ("100.00\t1000\t0\tR\t1\troot\n"
              "96.00\t960\t960\tS\t10\t  big\n"
              "4.00\t40\t0\tG\t20\t  mid\n"
              "4.20\t42\t42\tS\t30\t    leaf\n")
EXCEED = r"^(direct \+ )?children exceed (this clade|a hidden level) by [0-9,]+$"


def box_lines(page, line):
    """Label lines of a taxon box, each with its right edge and the box width."""
    return page.evaluate(f"""() => {{
        var g = document.querySelector('#icicle g[data-line="{line}"][data-kind="taxon"]');
        var w = Number(g.querySelector('rect').getAttribute('width'));
        return Array.from(g.querySelectorAll('text')).map(t => [t.textContent,
            Number(t.getAttribute('x')) + t.getComputedTextLength(), w]);
    }}""")


def assert_exceed_lines_whole(page):
    """Every 'children exceed' label on the page is whole and inside its box."""
    texts = page.evaluate("""() => Array.from(document.querySelectorAll('#icicle g[data-kind] text')).map(t => {
        var g = t.closest('g[data-kind]'), w = Number(g.querySelector('rect').getAttribute('width'));
        return [t.textContent, Number(t.getAttribute('x')) + t.getComputedTextLength(), w];
    })""")
    for text, right, w in texts:
        if "exceed" in text:
            assert re.match(EXCEED, text), text
            assert right <= w, (text, right, w)


def test_children_exceed_is_shown_on_the_box(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    page.set_viewport_size({"width": 1600, "height": 900})
    page.evaluate("App.set({columns: 3})")
    assert "children exceed this clade by 2" in [t for t, _, _ in box_lines(page, 2)]
    assert_exceed_lines_whole(page)


def test_children_exceed_at_a_hidden_level_is_shown_on_the_box(open_chart):
    page = open_chart({"b.kreport": HIDDEN_OVER}, fmt="bracken")
    page.set_viewport_size({"width": 1600, "height": 900})
    page.evaluate("App.set({mainOnly: true, columns: 3})")
    assert "children exceed a hidden level by 2" in [t for t, _, _ in box_lines(page, 1)]
    assert_exceed_lines_whole(page)


def test_children_exceed_is_left_out_where_it_does_not_fit(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    page.set_viewport_size({"width": 1600, "height": 900})
    page.evaluate("App.set({columns: 20})")  # 80 px wide
    lines = [t for t, _, _ in box_lines(page, 2)]
    assert lines and not any("exceed" in t for t in lines)
    assert "warn" in box(page, 2).get_attribute("class")
    page2 = open_chart({"s.kreport": SHORT_OVER}, fmt="bracken")
    page2.set_viewport_size({"width": 1600, "height": 900})
    page2.evaluate("App.set({columns: 3})")
    h = page2.evaluate("""() => Number(document.querySelector('#icicle g[data-line="3"][data-kind="taxon"] rect')
                          .getAttribute('height'))""")
    assert 16 <= h < 3 * 14 + 4  # room for the name only
    assert not any("exceed" in t for t, _, _ in box_lines(page2, 3))
    assert "warn" in box(page2, 3).get_attribute("class")
    assert_exceed_lines_whole(page2)


# ---- what "children exceed" counts ------------------------------------------

# Bracken: A (line 2) has clade 0, direct 5 and a child of 3, so direct + children exceed it by 8.
DIRECT_OVER = ("100.00\t20\t0\tR\t1\troot\n"
               "0.00\t0\t5\tG\t10\t  A\n"
               "15.00\t3\t3\tS\t11\t    B\n"
               "100.00\t20\t20\tG\t20\t  C\n")
# Bracken: the hidden row H (R1) has direct 1 and a child of 5 under a clade of 3: over by 3.
HIDDEN_DIRECT_OVER = ("100.00\t10\t0\tR\t1\troot\n"
                      "30.00\t3\t1\tR1\t20\t  H\n"
                      "50.00\t5\t5\tS\t30\t    B\n")
# Bracken: tiny (direct 4, child 12, clade 10) is merged into a small box; over by 6.
SMALL_DIRECT_OVER = ("100.00\t10000\t0\tR\t1\troot\n"
                     "99.90\t9990\t9990\tS\t10\t  big\n"
                     "0.10\t10\t4\tG\t20\t  tiny\n"
                     "0.12\t12\t12\tS\t30\t    tinier\n")


def title_lines(page, line, kind="taxon"):
    return box(page, line, kind).locator("title").text_content().split("\n")


def test_direct_counts_in_the_excess_are_named(open_chart):
    page = open_chart({"b.kreport": DIRECT_OVER}, fmt="bracken")
    page.set_viewport_size({"width": 1600, "height": 900})
    page.evaluate("App.set({columns: 3})")
    assert box(page, 2).get_attribute("data-over") == "8"
    lines = title_lines(page, 2)
    assert "direct + children exceed this clade by 8" in lines
    assert not any(t.startswith("children exceed") for t in lines)
    assert "direct + children exceed this clade by 8" in [t for t, _, _ in box_lines(page, 2)]
    assert_exceed_lines_whole(page)
    page.evaluate("App.set({selectedLine: 2})")
    assert field(page, "mismatch").inner_text() == "direct + children exceed this clade by 8"


def test_children_alone_keep_the_short_wording(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    assert "children exceed this clade by 2" in title_lines(page, 2)
    assert "direct +" not in box(page, 2).locator("title").text_content()


def test_direct_counts_in_a_hidden_excess_are_named(open_chart):
    page = open_chart({"b.kreport": HIDDEN_DIRECT_OVER}, fmt="bracken")
    page.set_viewport_size({"width": 1600, "height": 900})
    page.evaluate("App.set({mainOnly: true, columns: 3})")
    lines = title_lines(page, 1)
    assert "direct + children exceed a hidden level by 3" in lines
    assert not any(t.startswith("children exceed") for t in lines)
    assert "direct + children exceed a hidden level by 3" in [t for t, _, _ in box_lines(page, 1)]
    page.evaluate("App.set({selectedLine: 1})")
    assert "direct + children exceed a hidden level by 3" in field(page, "mismatch").inner_text()
    page.evaluate("App.set({selectedLine: 2})")  # the hidden row itself
    assert field(page, "mismatch").inner_text().startswith("direct + children exceed this clade by 3; ")


def test_direct_counts_in_a_merged_excess_are_named(open_chart):
    page = open_chart({"b.kreport": SMALL_DIRECT_OVER}, fmt="bracken")
    title = box(page, 1, "small").locator("title").text_content()
    assert "(not rows further below): direct + children exceed their clade by 6" in title


# ---- the note when the total is 0, or the focused row is 0 ----------------

# Bracken: the only top-level row has clade 0 and direct 5, so the total is 0 but a box is drawn.
ZERO_TOTAL_DRAWN = "0.00\t0\t5\tR\t1\troot\n"


def test_a_zero_total_with_drawn_boxes_is_not_called_all_zero(open_chart):
    page = open_chart({"b.kreport": ZERO_TOTAL_DRAWN}, fmt="bracken")
    assert page.locator("#total").get_attribute("data-value") == "0"
    assert box(page, 1).count() == 1 and box(page, 1, "direct").count() == 1
    note = zero_note(page)
    assert "Every count" not in note and "no height" not in note
    assert note.startswith("The report total (the sum of the top-level rows) is 0, so no percentage of the total is computed. "
                           "Box height: clade count.")
    assert "tall enough to hold its direct count and its children" in note
    cap = "".join(page.evaluate("""() => {
        var svg = new DOMParser().parseFromString(Export.svg(), 'image/svg+xml');
        return Array.from(svg.querySelectorAll('#caption text'), t => t.textContent); }"""))
    assert "Every count" not in cap
    assert "The report total (the sum of the top-level rows) is 0, so no percentage of the total is computed." in cap
    assert "tall enough to hold its direct count and its children" in cap


# Bracken: the total is 0 (root 0), but A has a clade count, so B's share of its parent is computed.
ZERO_TOTAL_PARENT = ("0.00\t0\t0\tR\t1\troot\n"
                     "0.00\t5\t0\tG\t10\t  A\n"
                     "0.00\t5\t5\tS\t11\t    B\n")


def test_a_zero_total_still_has_percentages_of_parent(open_chart):
    page = open_chart({"b.kreport": ZERO_TOTAL_PARENT}, fmt="bracken")
    page.evaluate("App.set({selectedLine: 3})")
    assert field(page, "pct-total").inner_text() == "-"
    assert field(page, "pct-parent").inner_text() == "100.00% of A (line 2)"
    assert "so no percentage of the total is computed." in zero_note(page)


def test_a_focused_row_of_count_0_is_stated_in_the_caption(open_chart):
    page = open_chart({"z.kreport": ZERO_CHILDREN})
    page.evaluate("App.set({focusLine: 4})")  # beta, count 0
    h = page.evaluate("""() => Number(document.querySelector('#icicle g[data-line="4"][data-kind="taxon"] rect')
                          .getAttribute('height'))""")
    assert h == page.evaluate("Number(document.getElementById('icicle').getAttribute('viewBox').split(' ')[3])")
    note = zero_note(page)
    statement = "The focused row and every row below it have a count of 0."
    assert note.startswith(statement)
    cap = "".join(page.evaluate("""() => {
        var svg = new DOMParser().parseFromString(Export.svg(), 'image/svg+xml');
        return Array.from(svg.querySelectorAll('#caption text'), t => t.textContent); }"""))
    assert statement in cap
    assert "Box height: clade count" not in cap


def test_an_all_zero_report_is_stated_in_the_caption(open_chart):
    page = open_chart({"z.kreport": ZERO})
    cap = "".join(page.evaluate("""() => {
        var svg = new DOMParser().parseFromString(Export.svg(), 'image/svg+xml');
        return Array.from(svg.querySelectorAll('#caption text'), t => t.textContent); }"""))
    assert "Every count in this report is 0; the boxes have no height." in cap
    assert "Box height: clade count" not in cap
