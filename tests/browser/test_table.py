"""The table of the current sample and the search (web/tables.js and web/app.js).

Expected rows and orders are computed from the input text or written by hand from it.
"""

import time
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

BASIC_PATH = Path(__file__).parents[1] / "data" / "synthetic_basic.kreport"
BASIC = BASIC_PATH.read_text(encoding="utf-8")
# Bracken: A (line 2, taxid 10) is exceeded by its child by 2.
MISMATCH = ("100.00\t100\t0\tR\t1\troot\n"
            "50.00\t50\t0\tG\t10\t  A\n"
            "52.00\t52\t52\tS\t11\t    B\n"
            "47.00\t47\t47\tG\t20\t  C\n")
# A tiny genus and its child are merged into one small box.
SMALL = ("100.00\t10000\t0\tR\t1\troot\n"
         "99.90\t9990\t9990\tS\t10\t  big\n"
         "0.10\t10\t0\tG\t20\t  tiny\n"
         "0.10\t10\t10\tS\t30\t    tinier\n")
ZERO_CHILDREN = ("100.00\t10\t0\tR\t1\troot\n"
                 "100.00\t10\t0\tG\t5\t  genus\n"
                 "100.00\t10\t10\tS\t6\t    alpha\n"
                 "0.00\t0\t0\tS\t7\t    beta\n"
                 "0.00\t0\t0\tS\t8\t    gamma\n")
ZERO = "0.00\t0\t0\tU\t0\tunclassified\n0.00\t0\t0\tR\t1\troot\n"
HOSTILE_NAME = '</script><img src=x onerror="window.pwned=1"> & <b>x</b>'
HOSTILE = f"100.00\t10\t0\tR\t1\troot\n100.00\t10\t10\tS\t10\t  {HOSTILE_NAME}\n"


def report_rows(text):
    """[(line, name, rank, taxid, clade, direct)] of a report, in file order."""
    out = []
    for i, raw in enumerate(text.splitlines(), start=1):
        f = raw.split("\t")
        out.append((i, f[5].strip(), f[3], int(f[4]), int(f[1]), int(f[2])))
    return out


def table_lines(page):
    return page.evaluate("() => Array.from(document.querySelectorAll('#rows tbody tr[data-line]'))"
                         ".map(tr => Number(tr.dataset.line))")


def cell(page, line, name):
    return page.locator(f'#rows tr[data-line="{line}"] [data-field="{name}"]')


def state(page):
    return page.evaluate("App.state()")


def status(page):
    """[rows matching, rows matching that are in a box in the chart] from beside the search."""
    return [int(page.locator(f"#{i}").get_attribute("data-value")) for i in ("match-count", "match-boxed")]


def active_row(page):
    return page.evaluate("() => { var e = document.activeElement;"
                         " return e && e.tagName === 'TR' ? Number(e.dataset.line) : null; }")


def test_one_row_per_report_row_with_the_report_values(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    rows = report_rows(BASIC)
    assert table_lines(page) == [r[0] for r in rows]
    for line, name, rank, taxid, clade, direct in rows:
        assert cell(page, line, "name").text_content() == name
        assert cell(page, line, "rank").text_content() == rank
        assert cell(page, line, "taxid").text_content() == str(taxid)
        assert cell(page, line, "clade").get_attribute("data-value") == str(clade)
        assert cell(page, line, "direct").get_attribute("data-value") == str(direct)
        assert cell(page, line, "pct").text_content() == f"{100 * clade / 1000:.2f}%"
    assert "fragments" in page.locator("#rows thead").inner_text()


def test_bracken_unit_in_the_table_head(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    assert page.locator("#rows thead").inner_text().count("count (Bracken estimate)") == 2
    # The head text, sort mark included, is shown in full, not cut off.
    for key in ("clade", "direct"):
        page.evaluate(f"App.set({{sortKey: '{key}'}})")
        for head in ("#head-clade", "#head-direct"):
            assert page.locator(head).evaluate("b => b.scrollWidth <= b.clientWidth"), (key, head)


def test_all_zero_report_shows_dashes(open_chart):
    page = open_chart({"z.kreport": ZERO})
    assert table_lines(page) == [1, 2]
    assert [cell(page, i, "pct").text_content() for i in (1, 2)] == ["-", "-"]


def test_names_are_text(open_chart):
    page = open_chart({"h.kreport": HOSTILE})
    assert cell(page, 2, "name").text_content() == HOSTILE_NAME
    assert page.locator("#rows img, #rows b").count() == 0
    assert page.evaluate("window.pwned") is None


@pytest.mark.parametrize("key, desc, order", [
    ("clade", True, lambda r: (-r[4], r[0])),
    ("clade", False, lambda r: (r[4], r[0])),
    ("direct", True, lambda r: (-r[5], r[0])),
    ("direct", False, lambda r: (r[5], r[0])),
    ("name", False, lambda r: (r[1].lower(), r[0])),
])
def test_sort(open_chart, key, desc, order):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate(f"App.set({{sortKey: '{key}', sortDesc: {'true' if desc else 'false'}}})")
    assert table_lines(page) == [r[0] for r in sorted(report_rows(BASIC), key=order)]


def test_sort_by_name_descending(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({sortKey: 'name', sortDesc: true})")
    names = sorted(report_rows(BASIC), key=lambda r: r[1].lower(), reverse=True)
    assert table_lines(page) == [r[0] for r in names]


def test_head_buttons_sort_and_toggle(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    head = page.locator('#rows thead button[data-sort="clade"]')
    head.click()
    assert (state(page)["sortKey"], state(page)["sortDesc"]) == ("clade", True)
    assert page.locator('#rows thead th[aria-sort="descending"]').count() == 1
    head.click()
    assert state(page)["sortDesc"] is False
    assert page.locator('#rows thead th[aria-sort="ascending"]').count() == 1
    name = page.locator('#rows thead button[data-sort="name"]')
    name.focus()
    page.keyboard.press("Enter")
    assert (state(page)["sortKey"], state(page)["sortDesc"]) == ("name", False)


def test_search_filters_and_marks_the_boxes(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "ESCHERICHIA")
    assert table_lines(page) == [6, 7, 8]
    marked = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-match]'))"
                           ".map(g => Number(g.dataset.line))")
    # Pseudomonadota (5) and Escherichia (6) share one box (data-line 6), so K-12 (line 8) fits
    # in the six columns.
    assert sorted(marked) == [6, 7, 8]
    assert status(page) == [3, 3]
    text = page.locator("#search-status").inner_text()
    assert "3 rows match" in text and "in the table only" not in text


def test_search_by_taxid_is_exact(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "562")
    assert table_lines(page) == [7]
    page.fill("#search", "56")
    assert table_lines(page) == []


def test_matches(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    assert page.evaluate("""() => {
        var n = App.tree(0).byLine[7];
        return [Tables.matches(n, 'COLI'), Tables.matches(n, '562'), Tables.matches(n, '56'),
                Tables.matches(n, ' coli '), Tables.matches(n, 'x')];
    }""") == [True, True, False, True, False]


def test_blank_search_is_no_search(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "   ")
    assert len(table_lines(page)) == 10
    assert page.locator("#icicle g[data-match]").count() == 0
    assert page.locator("#search-status").inner_text() == ""


def test_no_match_is_stated(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "zzz")
    assert table_lines(page) == []
    assert "No row of this report matches" in page.locator("#search-status").inner_text()


def test_typing_keeps_the_search_text(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.locator("#search").press_sequentially("esch")
    assert page.locator("#search").input_value() == "esch"
    assert state(page)["search"] == "esch"
    assert table_lines(page) == [6, 7, 8]


@pytest.mark.parametrize("text, fmt, patch, query, n", [
    (ZERO_CHILDREN, "kraken2", "{}", "beta", 1),              # count 0, no box
    (SMALL, "bracken", "{}", "tin", 2),                       # merged into a small box
    (BASIC, "kraken2", "{columns: 1}", "coli", 2),            # beyond the last column
    (BASIC, "kraken2", "{mainOnly: true}", "K-12", 1),        # at a hidden level
    (BASIC, "kraken2", "{focusLine: 10}", "coli", 2),         # outside the zoomed part
], ids=["zero", "merged", "beyond-columns", "hidden", "outside-zoom"])
def test_matches_without_a_box_are_stated(open_chart, text, fmt, patch, query, n):
    page = open_chart({"r.kreport": text}, fmt=fmt)
    page.evaluate(f"App.set({patch})")
    page.fill("#search", query)
    assert len(table_lines(page)) == n
    assert status(page) == [n, 0]
    assert page.locator("#icicle g[data-match]").count() == 0
    assert "in the table only" in page.locator("#search-status").inner_text()


def test_highlight_keeps_the_warning_outline(open_chart):
    page = open_chart({"b.kreport": MISMATCH}, fmt="bracken")
    box = page.locator('#icicle g[data-line="2"][data-kind="taxon"]')
    stroke = "g => { var s = getComputedStyle(g.querySelector('rect')); return [s.stroke, s.strokeDasharray]; }"
    warn = ["rgb(213, 94, 0)", "6px, 3px"]
    page.fill("#search", "10")
    assert box.get_attribute("data-match") == "true"
    assert box.evaluate(stroke) == warn
    # The mark is painted before (under) the rect, so the outline is drawn over it.
    assert box.evaluate("g => g.querySelector('.match-mark').nextElementSibling.tagName") == "rect"
    page.evaluate("App.set({selectedLine: 2})")
    assert "selected" in box.get_attribute("class")
    assert box.evaluate(stroke) == warn
    box.focus()
    assert box.evaluate(stroke) == warn


def test_selecting_a_row_focuses_the_chart(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.click('#rows tr[data-line="7"]')
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (7, 7)
    assert page.locator('#rows tr[data-line="7"]').get_attribute("aria-selected") == "true"
    first = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-kind=\"taxon\"]'))"
                          ".filter(g => Number(g.querySelector('rect').getAttribute('x')) === 0)"
                          ".map(g => Number(g.dataset.line))")
    assert first == [7]


def test_rows_are_selected_with_the_keyboard(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.locator('#rows tr[data-line="4"]').focus()
    page.keyboard.press("ArrowDown")
    assert active_row(page) == 5
    page.keyboard.press("Enter")
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (5, 5)
    assert active_row(page) == 5  # focus stays in the table after the render
    page.keyboard.press("ArrowUp")
    page.keyboard.press(" ")
    assert state(page)["selectedLine"] == 4


def test_a_hidden_row_is_selected_and_its_shown_ancestor_focused(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({mainOnly: true})")
    page.click('#rows tr[data-line="8"]')  # K-12, rank S1, under Escherichia coli (line 7)
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (7, 8)


def test_string_line_numbers_are_numbers(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({selectedLine: '5', focusLine: '4'})")
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (4, 5)
    # Line 5 shares a box with line 6 (one value, one row beneath): that box is the selected one.
    assert "selected" in page.locator('#icicle g[data-chain="5 6"]').get_attribute("class")
    page.evaluate("App.set({selectedLine: '', focusLine: 'x'})")
    assert (state(page)["focusLine"], state(page)["selectedLine"]) == (None, None)


def test_marked_boxes_and_table_rows_use_one_rule(open_chart):
    # Every marked box has a table row, and the counts beside the search agree with both.
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({focusLine: 6})")
    for query in ("ESCHERICHIA", "coli", "562", " Coli  ", "a"):
        page.fill("#search", query)
        marked = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-match]'))"
                               ".map(g => Number(g.dataset.line))")
        rows = table_lines(page)
        assert set(marked) <= set(rows), query
        assert status(page) == [len(rows), len(marked)], query
    assert page.evaluate("Tables.test('562', 562, 'escherichia coli')") is True
    assert page.evaluate("Tables.test('56', 562, 'escherichia coli')") is False


def many_rows(n):
    rows = [f"100.00\t{n - 1}\t0\tR\t1\troot\n"]
    rows += [f"0.00\t1\t1\tS\t{i + 1}\t  taxon {i}\n" for i in range(1, n)]
    return "".join(rows)


def tab_rows(page):
    """Lines of the drawn rows that Tab can reach."""
    return page.evaluate("() => Array.from(document.querySelectorAll('#rows tbody tr[tabindex=\"0\"]'))"
                         ".map(tr => Number(tr.dataset.line))")


def in_table_body(page):
    return page.evaluate("document.querySelector('#rows tbody').contains(document.activeElement)")


def test_one_tab_leaves_the_table(open_chart):
    page = open_chart({"big.kreport": many_rows(2000)})
    page.locator('#rows tr[data-line="1"]').focus()
    page.keyboard.press("Tab")
    assert not in_table_body(page)
    page.locator('#rows tr[data-line="5"]').focus()
    page.keyboard.press("Shift+Tab")
    assert not in_table_body(page)


def scroll_table(page, top):
    page.evaluate("""async top => {
        document.getElementById('rows-wrap').scrollTop = top;
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    }""", top)


def visible_rows(page):
    """Lines of the rows wholly visible in the table, below its sticky head."""
    return page.evaluate("""() => {
        var w = document.getElementById('rows-wrap').getBoundingClientRect();
        var h = document.querySelector('#rows thead th').getBoundingClientRect().bottom;  // sticky
        return Array.from(document.querySelectorAll('#rows tbody tr[data-line]')).filter(tr => {
            var r = tr.getBoundingClientRect();
            return r.top >= h - 0.5 && r.bottom <= w.bottom + 0.5;
        }).map(tr => Number(tr.dataset.line));
    }""")


@pytest.mark.parametrize("top", [400, 700, 20010])
@pytest.mark.parametrize("backwards", [False, True], ids=["tab", "shift-tab"])
def test_tab_into_a_scrolled_table_stays_in_view(open_chart, top, backwards):
    page = open_chart({"big.kreport": many_rows(2000)})
    page.click('#rows tr[data-line="5"]')  # last focused and selected, then scrolled away
    page.evaluate("""() => { var b = document.createElement('button');
        b.id = 'after-table'; b.textContent = 'after';
        document.getElementById('sample-table').appendChild(b); }""")
    scroll_table(page, top)
    seen = visible_rows(page)
    assert 5 not in seen
    if backwards:
        page.locator("#after-table").focus()
        page.keyboard.press("Shift+Tab")
    else:
        page.locator("#head-direct").focus()
        page.keyboard.press("Tab")
    line = page.evaluate("document.activeElement.tagName === 'TR' ? Number(document.activeElement.dataset.line) : null")
    assert line in seen
    assert abs(page.evaluate("document.getElementById('rows-wrap').scrollTop") - top) < 24


def test_tab_after_clicking_a_row_and_wheel_scrolling_stays_in_view(open_chart):
    page = open_chart({"big.kreport": many_rows(2000)})
    page.locator("#rows-wrap").scroll_into_view_if_needed()
    page.click('#rows tr[data-line="5"]')
    box = page.locator("#rows-wrap").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 5000)
    for _ in range(50):  # the wheel scrolls smoothly; wait until it has settled
        before = page.evaluate("document.getElementById('rows-wrap').scrollTop")
        page.wait_for_timeout(50)
        if before > 3000 and page.evaluate("document.getElementById('rows-wrap').scrollTop") == before:
            break
    scroll_table(page, page.evaluate("document.getElementById('rows-wrap').scrollTop"))
    top = page.evaluate("document.getElementById('rows-wrap').scrollTop")
    seen = visible_rows(page)
    page.keyboard.press("Tab")
    line = page.evaluate("document.activeElement.tagName === 'TR' ? Number(document.activeElement.dataset.line) : null")
    assert line in seen
    assert abs(page.evaluate("document.getElementById('rows-wrap').scrollTop") - top) < 24


def test_tab_reaches_the_selected_row_when_it_is_in_view(open_chart):
    page = open_chart({"big.kreport": many_rows(2000)})
    page.evaluate("App.set({selectedLine: 30})")
    scroll_table(page, 24 * 20)
    assert 30 in visible_rows(page)
    page.locator("#head-direct").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("Number(document.activeElement.dataset.line)") == 30


def wrap_top(page):
    return page.evaluate("document.getElementById('rows-wrap').scrollTop")


def focused_line(page):
    return page.evaluate("document.activeElement.tagName === 'TR' ? Number(document.activeElement.dataset.line) : null")


def press(page, key):
    page.keyboard.press(key)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


@pytest.mark.parametrize("n", [40, 100000])
def test_a_focused_row_near_the_end_keeps_the_table_in_place(open_chart, n):
    page = open_chart({"big.kreport": many_rows(n)})
    page.locator("#rows-wrap").scroll_into_view_if_needed()
    scroll_table(page, 10 ** 9)
    end = wrap_top(page)
    assert end > 0
    row = n - 10
    page.click(f'#rows tr[data-line="{row}"]')
    assert (focused_line(page), wrap_top(page)) == (row, end)
    for key in ("Enter", " "):
        press(page, key)
        assert (focused_line(page), wrap_top(page)) == (row, end), key
    press(page, "ArrowUp")
    assert (focused_line(page), wrap_top(page)) == (row - 1, end)
    page.set_viewport_size({"width": 1100, "height": 700})
    press(page, "Shift")
    assert (focused_line(page), wrap_top(page)) == (row - 1, end)
    # The smaller window can leave the middle of the table below it; WebKit on Linux then sends
    # the wheel to the document, not the table. Bring the table into view first.
    page.locator("#rows-wrap").scroll_into_view_if_needed()
    assert wrap_top(page) == end
    box = page.locator("#rows-wrap").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -120)
    for _ in range(40):  # wait for the smooth scroll to settle
        before = wrap_top(page)
        page.wait_for_timeout(50)
        if before < end and wrap_top(page) == before:
            break
    assert end - 300 < wrap_top(page) < end
    assert focused_line(page) == row - 1


@pytest.mark.parametrize("n", [40, 2000, 100000])
def test_arrow_down_reaches_the_last_row(open_chart, n):
    page = open_chart({"big.kreport": many_rows(n)})
    start = max(1, n - 40)
    page.evaluate("App.set({})")
    page.evaluate(f"""async () => {{ var w = document.getElementById('rows-wrap');
        w.scrollTop = Math.max(0, w.scrollHeight - w.clientHeight - 41 * 24);
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }}""")
    page.locator(f'#rows tr[data-line="{start}"]').focus()
    for i in range(start, n):
        press(page, "ArrowDown")
        assert focused_line(page) == i + 1
    assert n in visible_rows(page)


def test_exactly_one_row_is_reachable_with_tab(open_chart):
    page = open_chart({"a.kreport": many_rows(2000), "b.kreport": BASIC})
    assert tab_rows(page) == [1]
    # Arrow keys cross the drawn window; the row moved to is the one Tab reaches.
    page.locator('#rows tr[data-line="1"]').focus()
    for _ in range(80):
        page.keyboard.press("ArrowDown")
    assert page.evaluate("Number(document.activeElement.dataset.line)") == 81
    assert tab_rows(page) == [81]
    for _ in range(3):
        page.keyboard.press("ArrowUp")
    assert tab_rows(page) == [78]
    # Scrolled away from that row: one drawn row is still reachable.
    page.evaluate("() => { var w = document.getElementById('rows-wrap'); w.scrollTop = w.scrollHeight; }")
    page.locator('#rows tr[data-line="2000"]').wait_for()
    assert len(tab_rows(page)) == 1
    page.evaluate("App.set({sortKey: 'name', sortDesc: true})")
    assert len(tab_rows(page)) == 1
    page.fill("#search", "taxon 19")
    assert len(tab_rows(page)) == 1
    page.fill("#search", "")
    page.evaluate("App.set({selectedLine: 1500})")
    assert len(tab_rows(page)) == 1
    page.evaluate("App.set({sampleIndex: 1})")
    assert len(tab_rows(page)) == 1
    page.fill("#search", "zzz")
    assert tab_rows(page) == []  # no rows, nothing to reach


def test_100000_rows_render_a_bounded_window(open_chart):
    n = 100000
    rows = ["100.00\t99999\t0\tR\t1\troot\n"]
    rows += [f"0.00\t1\t1\tS\t{i + 1}\t  taxon {i}\n" for i in range(1, n)]
    page = open_chart({"big.kreport": "".join(rows)})
    assert page.locator("#rows tr").count() <= 200
    assert table_lines(page)[0] == 1
    page.evaluate("() => { var w = document.getElementById('rows-wrap'); w.scrollTop = w.scrollHeight; }")
    page.locator(f'#rows tr[data-line="{n}"]').wait_for()
    assert cell(page, n, "name").text_content() == f"taxon {n - 1}"
    assert page.locator("#rows tr").count() <= 200
    page.evaluate("() => { document.getElementById('rows-wrap').scrollTop = 0; }")
    page.locator('#rows tr[data-line="1"]').wait_for()
    start = time.perf_counter()
    page.locator("#search").press_sequentially("taxon 9999")
    elapsed = time.perf_counter() - start
    print(f"typing 10 characters over {n} rows: {elapsed:.2f} s")
    assert elapsed < 10
    assert status(page)[0] == 11  # taxon 9999 and taxon 99990 .. 99999
    assert page.locator("#rows tr").count() <= 200
    page.evaluate("App.set({sortKey: 'name', sortDesc: true})")
    assert table_lines(page)[0] == n  # "taxon 99999"
