"""The cross-sample table and its TSV (web/model.js, web/tables.js, web/export.js).

Expected numbers and percentages are written by hand from the inputs.
"""

import re
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

# Total 10. Taxid 99 is listed with a count of 0.
S1 = ("20.00\t2\t2\tU\t0\tunclassified\n"
      "80.00\t8\t0\tR\t1\troot\n"
      "80.00\t8\t3\tD\t2\t  Bacteria\n"
      "50.00\t5\t5\tS\t562\t    Escherichia coli\n"
      "0.00\t0\t0\tS\t99\t    zero here\n")
# Total 150; no unclassified row. Taxid 562 has another name; 1239 is not in S1.
S2 = ("100.00\t150\t0\tR\t1\troot\n"
      "100.00\t150\t0\tD\t2\t  Bacteria\n"
      "66.67\t100\t100\tS\t562\t    Escherichia coli O157\n"
      "33.33\t50\t50\tP\t1239\t    Bacillota\n")
TWO = {"s1.kreport": S1, "s2.kreport": S2}
UNION = [0, 1, 2, 562, 99, 1239]  # first listing: sample order, then report line
HEADER = ("taxid\tname\trank\tflagged\ts1.kreport_clade\ts1.kreport_direct\ts1.kreport_percent_of_total"
          "\ts2.kreport_clade\ts2.kreport_direct\ts2.kreport_percent_of_total\tunit")
ROWS = [
    "0\tunclassified\tU\tno\t2\t2\t20.000000\tNA\tNA\tNA",
    "1\troot\tR\tno\t8\t0\t80.000000\t150\t0\t100.000000",
    "2\tBacteria\tD\tno\t8\t3\t80.000000\t150\t0\t100.000000",
    "562\tEscherichia coli; Escherichia coli O157\tS\tyes\t5\t5\t50.000000\t100\t100\t66.666667",
    "99\tzero here\tS\tno\t0\t0\t0.000000\tNA\tNA\tNA",
    "1239\tBacillota\tP\tno\tNA\tNA\tNA\t50\t50\t33.333333",
]
ROWS = [r + "\tfragments" for r in ROWS]
ZERO = "0.00\t0\t0\tU\t0\tunclassified\n0.00\t0\t0\tR\t1\troot\n"
T = 5000  # ms


def cross_taxids(page):
    return page.evaluate("() => Array.from(document.querySelectorAll('#cross tbody tr[data-taxid]'))"
                         ".map(tr => Number(tr.dataset.taxid))")


def cell(page, taxid, sample, field):
    return page.locator(f'#cross tr[data-taxid="{taxid}"] td[data-sample="{sample}"][data-field="{field}"]')


def show_cross(page):
    page.click("#tab-cross", timeout=T)


def state(page):
    return page.evaluate("App.state()")


def test_one_row_per_taxid_in_any_sample(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    assert state(page)["tab"] == "cross"
    assert page.locator("#cross").is_visible() and not page.locator("#rows").is_visible()
    assert cross_taxids(page) == UNION
    model = page.evaluate("""() => Model.cross([App.tree(0), App.tree(1)]).map(r => [r.taxid, r.flagged,
        r.per.map(p => p && [p.clade, p.direct])])""")
    assert model == [
        [0, False, [[2, 2], None]],
        [1, False, [[8, 0], [150, 0]]],
        [2, False, [[8, 3], [150, 0]]],
        [562, True, [[5, 5], [100, 100]]],
        [99, False, [[0, 0], None]],
        [1239, False, [None, [50, 50]]],
    ]


def test_counts_and_percentages_of_each_sample(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    assert cell(page, 562, 0, "clade").get_attribute("data-value") == "5"
    assert cell(page, 562, 1, "clade").get_attribute("data-value") == "100"
    assert cell(page, 562, 0, "pct").text_content() == "50.00%"
    assert cell(page, 562, 1, "pct").text_content() == "66.67%"
    assert cell(page, 1, 1, "clade").text_content() == "150"


def test_a_missing_taxon_is_not_listed_and_a_listed_zero_is_0(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    for taxid, sample in ((1239, 0), (0, 1), (99, 1)):
        for field in ("clade", "pct"):
            c = cell(page, taxid, sample, field)
            assert c.text_content() == "not listed"
            assert c.get_attribute("data-value") is None
    assert cell(page, 99, 0, "clade").text_content() == "0"
    assert cell(page, 99, 0, "clade").get_attribute("data-value") == "0"
    assert cell(page, 99, 0, "pct").text_content() == "0.00%"


def test_column_heads_name_each_sample_and_its_total_with_the_unit(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    for i, (name, total) in enumerate((("s1.kreport", 10), ("s2.kreport", 150))):
        t = page.locator(f'#cross thead [data-total="{i}"]')
        assert t.get_attribute("data-value") == str(total)
        head = page.locator(f'#cross thead th[data-sample="{i}"][data-col="clade"]').text_content()
        assert name in head and f"{total:,} fragments" in head and "clade count" in head


def test_bracken_unit_in_the_heads(open_chart):
    page = open_chart(TWO, fmt="bracken")
    show_cross(page)
    head = page.locator('#cross thead th[data-sample="1"][data-col="clade"]').text_content()
    assert "150 count (Bracken estimate)" in head


def test_direct_counts_appear_on_request(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    assert page.locator('#cross td[data-field="direct"]').count() == 0
    assert page.locator('#cross th[data-col="direct"]').count() == 0
    page.locator("#cross-direct").set_checked(True, timeout=T)
    assert state(page)["crossDirect"] is True
    assert cell(page, 2, 0, "direct").get_attribute("data-value") == "3"
    assert cell(page, 2, 1, "direct").get_attribute("data-value") == "0"
    assert cell(page, 1239, 0, "direct").text_content() == "not listed"
    assert "direct count" in page.locator('#cross th[data-sample="0"][data-col="direct"]').text_content()


def test_hiding_direct_counts_moves_a_direct_sort_to_the_clade_column(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    page.locator("#cross-direct").set_checked(True, timeout=T)
    page.click('#cross thead button[data-sort="direct:0"]', timeout=T)
    assert (state(page)["crossSort"], state(page)["crossDesc"]) == ("direct:0", True)
    assert cross_taxids(page) == [562, 2, 0, 1, 99, 1239]  # s1 direct counts 5, 3, 2, 0, 0; not listed last
    page.locator("#cross-direct").set_checked(False, timeout=T)
    assert (state(page)["crossSort"], state(page)["crossDesc"]) == ("clade:0", True)
    assert cross_taxids(page) == [1, 2, 562, 0, 99, 1239]  # s1 clade counts 8, 8, 5, 2, 0; not listed last
    head = page.locator('#cross thead button[data-sort="clade:0"]')
    assert head.get_attribute("data-mark") == " ▼"
    assert head.evaluate("b => b.parentNode.getAttribute('aria-sort')") == "descending"


def test_no_difference_ratio_or_normalised_column(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    page.locator("#cross-direct").set_checked(True, timeout=T)
    heads = page.locator("#cross thead th")
    assert heads.count() == 3 + 2 * 3  # taxid, name, rank; clade, direct, % per sample
    cols = page.evaluate("() => Array.from(document.querySelectorAll('#cross thead th'))"
                         ".map(th => th.dataset.col || th.dataset.field)")
    assert cols == ["taxid", "name", "rank"] + ["clade", "direct", "pct"] * 2
    text = page.locator("#cross thead").text_content().lower()
    for word in ("diff", "ratio", "fold", "log", "normal", "change"):
        assert word not in text


def test_a_taxid_with_another_name_is_flagged_and_shows_every_variant(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    row = page.locator('#cross tr[data-taxid="562"]')
    assert row.get_attribute("data-flagged") == "yes"
    assert page.locator('#cross tr[data-flagged="yes"]').count() == 1
    variants = page.locator('#cross tr[data-variant-of="562"]')
    assert variants.count() == 2
    got = page.evaluate("""() => Array.from(document.querySelectorAll('#cross tr[data-variant-of="562"]')).map(tr =>
        ['name', 'rank', 'lineage', 'samples'].map(f => tr.querySelector('[data-field="' + f + '"]').textContent))""")
    assert got == [["Escherichia coli", "S", "root > Bacteria", "s1.kreport"],
                   ["Escherichia coli O157", "S", "root > Bacteria", "s2.kreport"]]
    assert page.locator('#cross tr[data-variant-of="1"]').count() == 0
    assert "flagged" in row.locator('td[data-field="name"]').text_content().lower()
    flagged = page.evaluate("Model.cross([App.tree(0), App.tree(1)])[3].variants"
                            ".map(v => [v.name, v.rank, v.lineage, v.samples])")
    assert flagged == [["Escherichia coli", "S", "root > Bacteria", [0]],
                       ["Escherichia coli O157", "S", "root > Bacteria", [1]]]


LINEAGE_A = ("100.00\t10\t0\tR\t1\troot\n"
             "100.00\t10\t0\tD\t2\t  Bacteria\n"
             "100.00\t10\t10\tS\t562\t    Escherichia coli\n")
LINEAGE_B = ("100.00\t10\t0\tR\t1\troot\n"
             "100.00\t10\t0\tD\t2\t  Bacteria\n"
             "100.00\t10\t0\tG\t561\t    Escherichia\n"
             "100.00\t10\t10\tS\t562\t      Escherichia coli\n")
RANK_B = LINEAGE_A.replace("\tS\t562", "\tS1\t562")


@pytest.mark.parametrize("other, field, values", [
    (LINEAGE_B, "lineage", ["root > Bacteria", "root > Bacteria > Escherichia"]),
    (RANK_B, "rank", ["S", "S1"]),
], ids=["lineage", "rank"])
def test_a_taxid_with_another_lineage_or_rank_is_flagged(open_chart, other, field, values):
    page = open_chart({"a.kreport": LINEAGE_A, "b.kreport": other, "c.kreport": LINEAGE_A})
    show_cross(page)
    assert page.evaluate("() => Array.from(document.querySelectorAll('#cross tr[data-flagged=\"yes\"]'))"
                         ".map(tr => Number(tr.dataset.taxid))") == [562]
    got = page.evaluate(f"""() => Array.from(document.querySelectorAll('#cross tr[data-variant-of="562"]'))
        .map(tr => [tr.querySelector('[data-field="{field}"]').textContent,
                    tr.querySelector('[data-field="samples"]').textContent])""")
    assert got == [[values[0], "a.kreport, c.kreport"], [values[1], "b.kreport"]]


DEEP_A = "".join(f"100.00\t10\t{10 if i == 40 else 0}\t{'R' if i == 1 else 'S' + str(i)}\t{i}\t"
                 f"{'  ' * (i - 1)}level number {i}\n" for i in range(1, 41))
DEEP_B = DEEP_A.replace("level number 40", "level number 40 renamed")


def test_variant_text_is_not_cut_off(open_chart):
    page = open_chart({"a.kreport": DEEP_A, "b.kreport": DEEP_B})
    show_cross(page)
    page.evaluate("() => { var w = document.getElementById('cross-wrap'); w.scrollTop = w.scrollHeight; }")
    page.locator('#cross tr[data-taxid="40"]').wait_for(timeout=T)
    lineage = page.locator('#cross tr[data-variant-of="40"] [data-field="lineage"]').first
    assert lineage.text_content().count(" > ") == 38
    # Nothing between the text and the scroll area clips it, and the scroll area reaches its end.
    clipped = page.evaluate("""() => {
        var wrap = document.getElementById('cross-wrap'), out = [];
        document.querySelectorAll('#cross tr[data-variant-of] [data-field]').forEach(el => {
            for (var a = el; a !== wrap; a = a.parentElement) {
                var cs = getComputedStyle(a);
                if (cs.overflowX !== 'visible' || cs.textOverflow === 'ellipsis') out.push(el.textContent);
            }
            var r = el.getBoundingClientRect(), w = wrap.getBoundingClientRect();
            // scrollWidth is a whole number of pixels; the text's right edge is not.
            if (r.right - w.left + wrap.scrollLeft > wrap.scrollWidth + 2) out.push('beyond: ' + el.textContent);
        });
        return out;
    }""")
    assert clipped == []


@pytest.mark.parametrize("sample, desc, order", [
    (1, True, [1, 2, 562, 1239, 0, 99]),
    (1, False, [1239, 562, 1, 2, 0, 99]),
    (0, True, [1, 2, 562, 0, 99, 1239]),
    (0, False, [99, 0, 562, 1, 2, 1239]),
])
def test_sorting_by_a_sample_column_puts_not_listed_last(open_chart, sample, desc, order):
    page = open_chart(TWO)
    show_cross(page)
    page.evaluate(f"App.set({{crossSort: 'clade:{sample}', crossDesc: {str(desc).lower()}}})")
    assert cross_taxids(page) == order


def test_head_buttons_sort_and_toggle(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    button = '#cross thead button[data-sort="clade:1"]'
    page.click(button)
    assert (state(page)["crossSort"], state(page)["crossDesc"]) == ("clade:1", True)
    assert page.locator(button).evaluate("b => b.parentNode.getAttribute('aria-sort')") == "descending"
    page.locator(button).press("Enter")  # the head keeps focus after a sort
    assert (state(page)["crossSort"], state(page)["crossDesc"]) == ("clade:1", False)
    assert cross_taxids(page) == [1239, 562, 1, 2, 0, 99]
    page.click('#cross thead button[data-sort="name"]')
    assert cross_taxids(page) == [1239, 2, 562, 1, 0, 99]  # bacillota, bacteria, escherichia, root, unc, zero
    page.click('#cross thead button[data-sort="taxid"]')
    assert cross_taxids(page) == sorted(UNION)
    page.evaluate("App.set({crossSort: 'clade:7'})")  # no such sample: the sort is kept
    assert state(page)["crossSort"] == "taxid"


def test_search_filters_by_any_variant_name_or_the_taxid(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    full = page.evaluate("Export.crossTsv()")
    for query, expected in (("coli", [562]), ("O157", [562]), ("1239", [1239]), ("23", []), ("  BACT ", [2])):
        page.fill("#search", query)
        assert cross_taxids(page) == expected, query
        assert page.locator("#cross-match").get_attribute("data-value") == str(len(expected))
        assert page.evaluate("Export.crossTsv()") == full
    assert "of 6 taxa match" in page.locator("#cross-note").text_content()
    page.fill("#search", "")
    assert cross_taxids(page) == UNION
    assert page.locator("#cross-match").count() == 0


def test_one_sample_has_no_cross_tab(open_chart):
    page = open_chart({"s1.kreport": S1})
    assert not page.locator("#tab-cross").is_visible()
    assert not page.locator("#export-cross-tsv").is_visible()
    assert not page.locator("#cross").is_visible()
    page.evaluate("App.set({tab: 'cross'})")
    assert state(page)["tab"] == "sample"
    assert page.locator("#rows").is_visible()


def test_tabs_work_by_keyboard_and_the_table_scrolls_by_keyboard(open_chart):
    page = open_chart(TWO)
    assert page.locator("#tab-sample").get_attribute("aria-selected") == "true"
    page.locator("#tab-sample").focus()
    page.keyboard.press("ArrowRight")
    assert state(page)["tab"] == "cross"
    assert page.evaluate("document.activeElement.id") == "tab-cross"
    assert page.locator("#tab-cross").get_attribute("aria-selected") == "true"
    assert page.locator("#cross").is_visible()
    page.keyboard.press("ArrowLeft")
    assert state(page)["tab"] == "sample"
    page.locator("#tab-cross").focus()
    page.keyboard.press("Enter")
    assert state(page)["tab"] == "cross"
    # Cross rows are not selectable; the scroll area itself takes focus and scrolls by key.
    assert page.locator("#cross tbody [tabindex]").count() == 0
    wrap = page.locator("#cross-wrap")
    assert wrap.get_attribute("tabindex") == "0"
    page.set_viewport_size({"width": 500, "height": 700})
    wrap.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    # A function, not an expression: Playwright re-polls an expression with eval, which the page's CSP refuses.
    page.wait_for_function("() => document.getElementById('cross-wrap').scrollLeft > 0", timeout=T)


HOSTILE_NAME = '</script><img src=x onerror="window.pwned=1"> & <b>x</b>'


def test_names_are_text(open_chart):
    other = S2.replace("Escherichia coli O157", HOSTILE_NAME)
    page = open_chart({"a.kreport": S1, "b.kreport": other}, names=["<b>one</b>", "two\ttab"])
    show_cross(page)
    assert page.locator(f'#cross tr[data-variant-of="562"] [data-field="name"]').nth(1).text_content() == HOSTILE_NAME
    assert page.locator('#cross thead th[data-sample="0"][data-col="clade"]').text_content().startswith("<b>one</b>")
    assert page.locator("#cross img, #cross b").count() == 0
    assert page.evaluate("window.pwned") is None
    header = page.evaluate("Export.crossTsv()").split("\n")[0].split("\t")
    assert header[4:] == ["<b>one</b>_clade", "<b>one</b>_direct", "<b>one</b>_percent_of_total",
                          "two tab_clade", "two tab_direct", "two tab_percent_of_total", "unit"]


def test_tsv_lists_all_taxa_with_na_for_not_listed(open_chart):
    page = open_chart(TWO)
    show_cross(page)
    page.fill("#search", "coli")
    page.evaluate("App.set({crossSort: 'clade:1', crossDesc: true, crossDirect: true})")
    with page.expect_download(timeout=T) as info:
        page.click("#export-cross-tsv", timeout=T)
    d = info.value
    body = Path(d.path()).read_bytes()
    assert re.match(r"^[A-Za-z0-9._-]+\.tsv$", d.suggested_filename)
    assert d.suggested_filename != page.evaluate("Export.safeName(App.data.samples[0].name, 'x')") + "_table.tsv"
    assert b"\r" not in body and body.endswith(b"\n")
    assert body.decode("utf-8").split("\n")[:-1] == [HEADER] + ROWS


def test_tsv_and_page_of_a_zero_total_sample(open_chart):
    page = open_chart({"s1.kreport": S1, "z.kreport": ZERO})
    show_cross(page)
    assert cell(page, 1, 1, "clade").get_attribute("data-value") == "0"
    assert cell(page, 1, 1, "pct").text_content() == "-"
    assert cell(page, 2, 1, "pct").text_content() == "not listed"
    rows = page.evaluate("Export.crossTsv()").split("\n")
    assert rows[1] == "0\tunclassified\tU\tno\t2\t2\t20.000000\t0\t0\tNA\tfragments"
    assert rows[2] == "1\troot\tR\tno\t8\t0\t80.000000\t0\t0\tNA\tfragments"
    assert rows[3] == "2\tBacteria\tD\tno\t8\t3\t80.000000\tNA\tNA\tNA\tfragments"


def flagged_pairs(n):
    a = ["100.00\t%d\t0\tR\t1\troot\n" % n] + [f"0.00\t1\t1\tS\t{i + 10}\t  taxon {i}\n" for i in range(n)]
    b = ["100.00\t%d\t0\tR\t1\troot\n" % n] + [f"0.00\t1\t1\tS\t{i + 10}\t  taxon {i} b\n" for i in range(n)]
    return {"a.kreport": "".join(a), "b.kreport": "".join(b)}


def test_rows_of_different_heights_scroll_to_the_end(open_chart):
    n = 2000
    page = open_chart(flagged_pairs(n))
    show_cross(page)
    # root takes one line; each flagged taxon its own line plus one per variant.
    heights = page.evaluate("""() => { var w = document.getElementById('cross-wrap');
        return [w.scrollHeight, document.querySelector('#cross thead').offsetHeight]; }""")
    assert abs(heights[0] - (heights[1] + 24 * (1 + 3 * n))) <= 1
    assert page.locator("#cross tbody tr").count() <= 400
    page.evaluate("() => { var w = document.getElementById('cross-wrap'); w.scrollTop = w.scrollHeight; }")
    page.locator(f'#cross tr[data-taxid="{n + 9}"]').wait_for(timeout=T)
    assert page.locator(f'#cross tr[data-variant-of="{n + 9}"]').count() == 2
    assert page.locator("#cross tbody tr").count() <= 400
    page.evaluate("() => { document.getElementById('cross-wrap').scrollTop = 24 * 3 * 1000; }")
    page.locator('#cross tr[data-taxid="1009"]').wait_for(timeout=T)


def test_50_samples_of_5000_rows(open_chart):
    texts = {}
    for k in range(50):
        rows = ["100.00\t4999\t0\tR\t1\troot\n"]
        rows += [f"0.02\t1\t1\tS\t{k * 20 + i + 2}\t  taxon {k * 20 + i + 2}\n" for i in range(4999)]
        texts[f"sample{k:02d}.kreport"] = "".join(rows)
    page = open_chart(texts)
    start = time.perf_counter()
    show_cross(page)
    print(f"cross table of 50 samples x 5,000 rows shown in {time.perf_counter() - start:.2f} s")
    assert page.locator("#cross-note [data-value]").first.get_attribute("data-value") == str(1 + 4999 + 49 * 20)
    assert page.locator("#cross tbody tr").count() <= 200
    sizes = page.evaluate("""() => { var w = document.getElementById('cross-wrap'), d = document.documentElement;
        return [w.scrollWidth, w.clientWidth, d.scrollWidth, d.clientWidth]; }""")
    assert sizes[0] > sizes[1]  # the table scrolls sideways
    assert sizes[2] <= sizes[3]  # the page does not
    assert page.locator('#cross thead th[data-sample="49"][data-col="clade"]').count() == 1
    page.evaluate("() => { var w = document.getElementById('cross-wrap'); w.scrollTop = w.scrollHeight;"
                  " w.scrollLeft = w.scrollWidth; }")
    last = 49 * 20 + 4999 + 1
    page.locator(f'#cross tr[data-taxid="{last}"]').wait_for(timeout=T)
    assert cell(page, last, 49, "clade").get_attribute("data-value") == "1"
    assert cell(page, last, 0, "clade").text_content() == "not listed"
    start = time.perf_counter()
    page.evaluate("App.set({crossSort: 'clade:49', crossDesc: true})")
    page.fill("#search", "taxon 99")
    print(f"sort and search: {time.perf_counter() - start:.2f} s")
    assert page.locator("#cross tbody tr").count() <= 200
