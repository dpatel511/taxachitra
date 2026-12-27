"""Figure and table exports (web/export.js), taken through the page's buttons and the
browser's download event.

Expected numbers and percentages are written by hand from the inputs.
"""

import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

BASIC_PATH = Path(__file__).parents[1] / "data" / "synthetic_basic.kreport"
BASIC = BASIC_PATH.read_text(encoding="utf-8")
# Bracken: root is short by 3 (unaccounted), A's child B exceeds A by 2, and D has a count of 0.
MISMATCH = ("100.00\t100\t0\tR\t1\troot\n"
            "50.00\t50\t0\tG\t10\t  A\n"
            "52.00\t52\t52\tS\t11\t    B\n"
            "47.00\t47\t47\tG\t20\t  C\n"
            "0.00\t0\t0\tG\t30\t  D\n")
ZERO = "0.00\t0\t0\tU\t0\tunclassified\n0.00\t0\t0\tR\t1\troot\n"
# Characters XML 1.0 cannot hold (U+0001, U+000B, U+000C) and markup in one name.
HOSTILE_NAME = "a\x01b\x0bc\x0cd </svg>&<b>\"'"
HOSTILE = f"100.00\t10\t0\tR\t1\troot\n100.00\t10\t10\tS\t5\t  {HOSTILE_NAME}\n"
LONG_NAME = "Longname" * 40  # 320 characters, no space to break at
LONG = f"100.00\t10\t0\tR\t1\troot\n100.00\t10\t10\tS\t5\t  {LONG_NAME}\n"

SVG_NS = "{http://www.w3.org/2000/svg}"
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
T = 5000  # ms


def download(page, button):
    with page.expect_download(timeout=T) as info:
        page.click(f"#{button}", timeout=T)
    d = info.value
    return d.suggested_filename, Path(d.path()).read_bytes()


def caption(svg_bytes):
    """The caption lines of an exported SVG, in order."""
    root = ET.fromstring(svg_bytes)
    g = [e for e in root.iter(SVG_NS + "g") if e.get("id") == "caption"]
    assert len(g) == 1
    return ["".join(t.itertext()) for t in g[0].iter(SVG_NS + "text")]


def joined(svg_bytes):
    """The caption as one string; wrapped lines are joined without a separator, because a long
    word may be broken at any character."""
    return "".join(caption(svg_bytes))


def rect_style(root, line, kind="taxon"):
    g = [e for e in root.iter(SVG_NS + "g") if e.get("data-line") == str(line) and e.get("data-kind") == kind]
    assert len(g) == 1
    return g[0].find(SVG_NS + "rect").get("style")


# ---- SVG ------------------------------------------------------------------

def test_svg_is_xml_with_a_caption_and_no_external_reference(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.evaluate("App.set({focusLine: 4, selectedLine: 6})")  # Bacteria
    page.locator("#main-ranks").set_checked(True, timeout=T)
    name, body = download(page, "export-svg")
    text = body.decode("utf-8")
    root = ET.fromstring(body)
    assert root.tag == SVG_NS + "svg"
    w, h = float(root.get("width")), float(root.get("height"))
    assert root.get("viewBox") == f"0 0 {root.get('width')} {root.get('height')}"
    assert w > 0 and h > 0
    cap = joined(body)
    assert "Sample: basic.kreport" in cap
    assert "Total: 1,000 fragments" in cap
    assert "Focus: Bacteria (rank D, taxid 2, line 4)" in cap
    assert "Main ranks only: 2 rows at numbered ranks hidden" in cap
    assert "Percentages are of the report total" in cap
    assert "warning" not in cap and "Search" not in cap and "count of 0" not in cap
    # Standalone: no link, no unresolved variable, no stylesheet, no image.
    assert re.findall(r"https?://[^\s\"'<>]+", text) == ["http://www.w3.org/2000/svg"]
    for bad in ("var(", "href", "<image", "file:", "<style", "class=", "tabindex"):
        assert bad not in text, bad
    assert set(re.findall(r"url\([^)]*\)", text)) <= {"url(#hatch)"}
    # The drawn boxes are in the file, with colours resolved.
    assert len([g for g in root.iter(SVG_NS + "g") if g.get("data-kind")]) == \
        page.locator("#icicle g[data-kind]").count()
    assert "fill: rgb(" in rect_style(root, 6)


def test_all_ranks_are_stated(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    _, body = download(page, "export-svg")
    cap = joined(body)
    assert "Focus: all rows (top level)" in cap
    assert "All ranks shown" in cap


def test_svg_matches_the_page_colours_without_the_focus_ring(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.locator('#icicle g[data-line="6"][data-kind="taxon"]').focus()
    shown = page.evaluate("""() => {
        var g = document.querySelector('#icicle g[data-line="6"][data-kind="taxon"]');
        g.blur();
        var s = getComputedStyle(g.querySelector('rect'));
        var r = [s.fill, s.stroke, s.strokeWidth];
        g.focus();
        return r;
    }""")
    svg = page.evaluate("Export.svg()")
    # Focus is kept on the page.
    assert page.evaluate("document.activeElement.getAttribute('data-line')") == "6"
    style = rect_style(ET.fromstring(svg.encode("utf-8")), 6)
    assert f"fill: {shown[0]}" in style and f"stroke: {shown[1]}" in style
    assert f"stroke-width: {shown[2]}" in style and shown[2] == "1px"


@pytest.mark.parametrize("scheme, background", [("light", "rgb(255, 255, 255)"), ("dark", "rgb(22, 22, 22)")])
def test_svg_has_the_page_background(open_chart, scheme, background):
    page = open_chart({"basic.kreport": BASIC})
    page.emulate_media(color_scheme=scheme)
    root = ET.fromstring(page.evaluate("Export.svg()").encode("utf-8"))
    first = root[0]
    assert first.tag == SVG_NS + "rect" and first.get("width") == root.get("width")
    assert f"fill: {background}" in first.get("style")


def test_search_marks_and_selection_are_in_the_figure(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "coli", timeout=T)
    page.evaluate("App.set({selectedLine: 7})")
    _, body = download(page, "export-svg")
    root = ET.fromstring(body)
    marks = [p for p in root.iter(SVG_NS + "path") if p.get("data-mark") == "match"]
    # Pseudomonadota and Escherichia share one box, so K-12 (line 8) is drawn and matches too.
    assert len(marks) == page.locator("#icicle path.match-mark").count() == 2
    cap = joined(body)
    assert "Search \u201ccoli\u201d: 2 boxes marked by a bar at their left edge" in cap
    assert "Selected (outlined): Escherichia coli (line 7)" in cap


def test_bracken_caption_states_warnings_zero_rows_and_mismatch(open_chart):
    page = open_chart({"m.bracken": MISMATCH}, fmt="bracken")
    _, body = download(page, "export-svg")
    cap = joined(body)
    assert "Total: 100 count (Bracken estimate)" in cap
    assert warnings_sentence(2, "2 where the report does not add up, all " + MARKED) in cap
    assert "1 listed row has a count of 0 and no box." in cap
    assert ("Where the report does not add up, a box is drawn tall enough to hold its direct count and its children; "
            "its labels keep the report's numbers.") in cap
    text = body.decode("utf-8")
    assert set(re.findall(r"url\([^)]*\)", text)) == {"url(#hatch)"}
    # The hatch pattern carries resolved fills too.
    root = ET.fromstring(body)
    pattern = next(root.iter(SVG_NS + "pattern"))
    assert all("fill: rgb" in r.get("style") for r in pattern.iter(SVG_NS + "rect"))


MARKED = 'marked by a dashed outline (and "!" where the label fits)'
# Kraken2: the root row's percentage column says 50.00 where 800 of 1,000 is 80%.
PCT_WRONG = BASIC.replace("80.00\t800\t10\tR\t1\troot", "50.00\t800\t10\tR\t1\troot")
# Kraken2: a top-level row that is neither U nor R.
TOP_D = "100.00\t10\t10\tD\t2\tBacteria\n"
# Bracken: tiny (line 3) is exceeded by its child by 2 and is merged into a small box.
SMALL_OVER = ("100.00\t10000\t0\tR\t1\troot\n"
              "99.90\t9990\t9990\tS\t10\t  big\n"
              "0.10\t10\t0\tG\t20\t  tiny\n"
              "0.12\t12\t12\tS\t30\t    tinier\n")
# Bracken: root is short by 7, and the row H (R1), hidden under main ranks, is exceeded by its
# child B by 2.
HIDDEN_OVER = ("100.00\t10\t0\tR\t1\troot\n"
               "30.00\t3\t0\tR1\t20\t  H\n"
               "50.00\t5\t5\tS\t30\t    B\n")


def warnings_sentence(n, parts):
    return (f"Warnings in the whole report: {n} (listed in the HTML chart this figure was exported from). "
            f"{parts}.")


@pytest.mark.parametrize("report, fmt, setup, n, parts", [
    (PCT_WRONG, "kraken2", "{}", 1, "1 percentage-column mismatch (not marked in the chart)"),
    (TOP_D, "kraken2", "{}", 1, "1 other warning (not marked in the chart)"),
    (MISMATCH, "bracken", "{focusLine: 4}", 2, "2 where the report does not add up, on rows this figure does not draw"),
    (MISMATCH, "bracken", "{columns: 1}", 2,
     "2 where the report does not add up: 1 " + MARKED + ", 1 on rows this figure does not draw"),
    (SMALL_OVER, "bracken", "{}", 1, "1 where the report does not add up, " + MARKED),
    (HIDDEN_OVER, "bracken", "{mainOnly: true}", 2, "2 where the report does not add up, all " + MARKED),
    (HIDDEN_OVER, "bracken", "{mainOnly: true, columns: 1, focusLine: 1}", 2,
     "2 where the report does not add up, all " + MARKED),
    (HIDDEN_OVER, "bracken", "{columns: 1, focusLine: 1}", 2,
     "2 where the report does not add up: 1 " + MARKED + ", 1 on rows this figure does not draw"),
    (MISMATCH.replace("100.00\t100\t0\tR", "90.00\t100\t0\tR"), "bracken", "{}", 3,
     "2 where the report does not add up, all " + MARKED + "; 1 percentage-column mismatch (not marked in the chart)"),
], ids=["pct", "top-level", "zoomed-away", "beyond-columns", "merged", "hidden", "hidden-last-column",
                        "hidden-row-beyond-columns", "mixed"])
def test_caption_states_only_the_marks_the_figure_has(open_chart, report, fmt, setup, n, parts):
    page = open_chart({"r.kreport": report}, fmt=fmt)
    page.evaluate(f"App.set({setup})")
    cap = joined(page.evaluate("Export.svg()").encode("utf-8"))
    assert warnings_sentence(n, parts) in cap
    if MARKED not in parts:
        assert "dashed" not in cap and '"!"' not in cap


def test_names_xml_cannot_hold_are_replaced_and_markup_stays_text(open_chart):
    assert "\x01" in HOSTILE and "\x0b" in HOSTILE and "\x0c" in HOSTILE  # the escapes survived
    page = open_chart({"h.kreport": HOSTILE})
    page.evaluate("App.set({focusLine: 2})")
    _, body = download(page, "export-svg")
    root = ET.fromstring(body)  # raises on a character XML 1.0 cannot hold
    assert not [e for e in root.iter() if e.tag in (SVG_NS + "b", "b")]
    expected = "a\ufffdb\ufffdc\ufffdd </svg>&<b>\"'"
    assert f"Focus: {expected} (rank S, taxid 5, line 2)" in joined(body)
    titles = ["".join(t.itertext()) for t in root.iter(SVG_NS + "title")]
    assert any(t.startswith(expected) for t in titles)


def test_caption_lines_fit_inside_the_image(open_chart, browser, tmp_path):
    page = open_chart({"l.kreport": LONG})
    page.evaluate("App.set({focusLine: 2})")
    page.set_viewport_size({"width": 500, "height": 700})
    page.evaluate("App.set({})")
    _, body = download(page, "export-svg")
    assert LONG_NAME in joined(body)
    assert len(caption(body)) > 3  # the name was wrapped
    f = tmp_path / "figure.svg"
    f.write_bytes(body)
    doc = browser.new_page()
    try:
        doc.goto(f.as_uri())
        boxes = doc.evaluate("""() => {
            var root = document.documentElement;
            return [Number(root.getAttribute('width')), Number(root.getAttribute('height')),
                    Array.from(document.querySelectorAll('#caption text')).map(t => {
                        var b = t.getBBox(); return [b.x, b.y, b.width, b.height]; })];
        }""")
    finally:
        doc.close()
    w, h, lines = boxes
    assert lines
    for x, y, bw, bh in lines:
        assert x >= 0 and y >= 0 and x + bw <= w and y + bh <= h


# Bracken: seven-digit counts, so count and "children exceed" lines are long; A is exceeded by 1,234,567.
BIG = ("100.00\t4938268\t0\tR\t1\troot\n"
       "25.00\t1234567\t0\tG\t10\t  A\n"
       "50.00\t2469134\t2469134\tS\t11\t    B\n"
       "75.00\t3703701\t3703701\tG\t20\t  C\n")


@pytest.mark.parametrize("family", ["Verdana", "Arial", "monospace", "Courier New"])
def test_labels_stay_inside_their_boxes_in_another_font(open_chart, browser, tmp_path, family):
    page = open_chart({"big.bracken": BIG}, fmt="bracken")
    # The narrowest width that draws A's "children exceed" line, so the line ends close to its box
    # edge. It depends on the default font (686 px with Segoe UI on Windows; wider with DejaVu Sans).
    for width in range(686, 1400, 4):
        page.set_viewport_size({"width": width, "height": 800})
        page.evaluate("App.set({columns: 3})")
        labels = page.evaluate("() => Array.from(document.querySelectorAll('#icicle g[data-kind] text'))"
                               ".map(t => t.textContent)")
        if "children exceed this clade by 1,234,567" in labels:
            break
    assert "children exceed this clade by 1,234,567" in labels
    f = tmp_path / "figure.svg"
    f.write_bytes(page.evaluate("Export.svg()").encode("utf-8"))
    doc = browser.new_page()
    try:
        doc.goto(f.as_uri())
        out = doc.evaluate("""(family) => {
            document.querySelectorAll('text').forEach(t => { t.style.fontFamily = family; });
            var root = document.documentElement, W = Number(root.getAttribute('width'));
            var inBoxes = Array.from(document.querySelectorAll('g[data-kind] text')).map(t => {
                var clip = t.closest('svg:not(:root)'), b = t.getBBox();
                return [t.textContent, b.x + b.width, Number(clip.getAttribute('width'))];
            });
            var caption = Array.from(document.querySelectorAll('#caption text')).map(t => {
                var b = t.getBBox(); return [t.textContent, b.x + b.width, W];
            });
            return inBoxes.concat(caption);
        }""", family)
    finally:
        doc.close()
    assert len(out) > 10
    for text, right, width in out:
        assert right <= width + 0.5, (family, text, right, width)


# Kraken2, total 7,509: root's count line is "7,509 (100.00%)", A's "3,265 (43.48%)", and root has
# a direct area "direct: 4,244". A's name is long enough to be shortened.
WIDE_NAME = "Escherichia coli with a long name"
WIDE = ("100.00\t7509\t4244\tR\t1\troot\n"
        f"43.48\t3265\t3265\tS\t562\t  {WIDE_NAME}\n")
WIDE_FULL = {1: ("root", "7,509 (100.00%)"), 2: (WIDE_NAME, "3,265 (43.48%)")}

# Every label line in the chart: [line, kind, index in its box, text, right edge, box width].
LABELS = """() => Array.from(document.querySelectorAll('g[data-kind] text')).map(t => {
    var g = t.closest('g[data-kind]'), clip = t.closest('svg:not(:root):not(#icicle)');
    var texts = Array.from(g.querySelectorAll('text'));
    return [Number(g.getAttribute('data-line')), g.getAttribute('data-kind'), texts.indexOf(t), t.textContent,
            Number(t.getAttribute('x')) + t.getBBox().width, Number(clip.getAttribute('width'))];
})"""


def assert_labels_whole(labels):
    """Names may be shortened with an ellipsis; a line with a number is whole. Every line ends inside its box."""
    for line, kind, i, text, right, width in labels:
        assert right <= width, (text, right, width)
        if kind != "taxon":
            assert (line, kind, text) in ((1, "direct", "direct: 4,244"), (2, "direct", "direct: 3,265")), text
        elif i == 0:
            name = WIDE_FULL[line][0]
            assert text == name or (text.endswith("…") and name.startswith(text[:-1]) and len(text) > 1), text
        else:
            assert (i, text) == (1, WIDE_FULL[line][1]), text


@pytest.mark.parametrize("family", ["Verdana", "Courier New"])
def test_count_lines_are_whole_or_absent_in_a_wider_font(open_chart, browser, tmp_path, family):
    page = open_chart({"wide.kreport": WIDE})
    page.set_viewport_size({"width": 1600, "height": 800})
    length = "() => document.querySelector('#icicle g[data-line=\"2\"] text').getComputedTextLength()"
    page.evaluate("App.set({columns: 3})")
    before = page.evaluate(length)
    page.evaluate(f"document.getElementById('icicle').style.fontFamily = {family!r}")
    page.evaluate("App.set({})")
    if page.evaluate(length) <= before * 1.05:
        # Without the font installed the browser falls back to another font, which may be narrower
        # than the default (Verdana on Linux falls back to a serif font).
        pytest.skip(f"{family} is not wider than the default font on this machine")
    seen, without_count = set(), 0
    for columns in range(5, 21):
        for width in range(1100, 1601, 25):
            page.set_viewport_size({"width": width, "height": 800})
            page.evaluate(f"App.set({{columns: {columns}}})")
            labels = page.evaluate(LABELS)
            assert_labels_whole(labels)
            seen.update((line, i, t.endswith("…")) for line, kind, i, t, _, _ in labels if kind == "taxon")
            without_count += not any(line == 2 and i == 1 for line, kind, i, _, _, _ in labels)
    # The sweep covered A's box with and without room for its count line and its whole name.
    assert {(2, 1, False), (2, 0, True), (2, 0, False)} <= seen, seen
    assert without_count > 0
    # In the exported figure, drawn in yet another font, the same lines stay whole and inside.
    page.set_viewport_size({"width": 1300, "height": 800})
    page.evaluate("App.set({columns: 11})")
    f = tmp_path / "figure.svg"
    f.write_bytes(page.evaluate("Export.svg()").encode("utf-8"))
    doc = browser.new_page()
    try:
        doc.goto(f.as_uri())
        doc.evaluate("document.querySelectorAll('text').forEach(t => { t.style.fontFamily = 'Courier New, monospace';"
                     " t.style.fontSize = '13px'; })")
        assert_labels_whole(doc.evaluate(LABELS))
    finally:
        doc.close()


# ---- PNG ------------------------------------------------------------------

def test_png_is_drawn_at_twice_the_size(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    root = ET.fromstring(page.evaluate("Export.svg()").encode("utf-8"))
    name, body = download(page, "export-png")
    assert body[:8] == b"\x89PNG\r\n\x1a\n" and len(body) > 100
    assert body[12:16] == b"IHDR"
    pw, ph = struct.unpack(">II", body[16:24])
    assert (pw, ph) == (2 * int(root.get("width")), 2 * int(root.get("height")))
    assert page.locator("#export-status").inner_text().startswith("Saved")


def test_a_failed_png_export_is_stated_and_downloads_nothing(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    downloads = []
    page.on("download", lambda d: downloads.append(d))
    page.evaluate("() => { HTMLCanvasElement.prototype.toBlob = function (cb) { cb(null); }; }")
    page.click("#export-png", timeout=T)
    # A function, not an expression: Playwright re-polls an expression with eval, which the page's CSP refuses.
    page.wait_for_function("() => document.getElementById('export-status').textContent.indexOf('failed') !== -1",
                           timeout=T)
    assert "PNG export failed" in page.locator("#export-status").inner_text()
    page.wait_for_timeout(300)
    assert downloads == []


def test_a_failed_svg_export_is_stated(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    downloads = []
    page.on("download", lambda d: downloads.append(d))
    page.evaluate("() => { XMLSerializer.prototype.serializeToString = function () { return ''; }; }")
    page.click("#export-svg", timeout=T)
    assert "SVG export failed" in page.locator("#export-status").inner_text(timeout=T)
    page.wait_for_timeout(300)
    assert downloads == []


# ---- TSV ------------------------------------------------------------------

HEADER = "taxid\tname\trank\tclade\tdirect\tpercent_of_total\tline\tunit"
# Every row of BASIC in report order; percentages of 1,000 by hand.
BASIC_ROWS = [
    "0\tunclassified\tU\t200\t200\t20.000000\t1",
    "1\troot\tR\t800\t10\t80.000000\t2",
    "131567\tcellular organisms\tR1\t790\t0\t79.000000\t3",
    "2\tBacteria\tD\t600\t50\t60.000000\t4",
    "1224\tPseudomonadota\tP\t400\t0\t40.000000\t5",
    "561\tEscherichia\tG\t400\t100\t40.000000\t6",
    "562\tEscherichia coli\tS\t300\t200\t30.000000\t7",
    "83333\tEscherichia coli K-12\tS1\t100\t100\t10.000000\t8",
    "1239\tBacillota\tP\t150\t150\t15.000000\t9",
    "2759\tEukaryota\tD\t190\t190\t19.000000\t10",
]
BASIC_ROWS = [r + "\tfragments" for r in BASIC_ROWS]


def test_tsv_lists_every_report_row_whatever_the_page_shows(open_chart):
    page = open_chart({"basic.kreport": BASIC})
    page.fill("#search", "coli", timeout=T)
    page.locator("#main-ranks").set_checked(True, timeout=T)
    page.evaluate("App.set({focusLine: 6, sortKey: 'name', sortDesc: true, columns: 2})")
    name, body = download(page, "export-tsv")
    assert b"\r" not in body and body.endswith(b"\n")
    assert body.decode("utf-8").split("\n")[:-1] == [HEADER] + BASIC_ROWS
    assert page.evaluate("Export.sampleTsv()").encode("utf-8") == body


def test_tsv_of_a_zero_total_says_na(open_chart):
    page = open_chart({"z.kreport": ZERO})
    tsv = page.evaluate("Export.sampleTsv()")
    assert tsv == HEADER + "\n0\tunclassified\tU\t0\t0\tNA\t1\tfragments\n1\troot\tR\t0\t0\tNA\t2\tfragments\n"


def test_tsv_of_a_bracken_report_keeps_its_numbers_and_small_percentages(open_chart):
    small = ("100.00\t3000000\t0\tR\t1\troot\n"
             "99.99\t2999999\t2999999\tS\t10\t  big\n"
             "0.00\t1\t1\tS\t20\t  one\n")
    page = open_chart({"s.bracken": small}, fmt="bracken")
    assert page.evaluate("Export.sampleTsv()").split("\n")[1:4] == [
        "1\troot\tR\t3000000\t0\t100.000000\t1\tcount (Bracken estimate)",
        "10\tbig\tS\t2999999\t2999999\t99.999967\t2\tcount (Bracken estimate)",
        "20\tone\tS\t1\t1\t0.000033\t3\tcount (Bracken estimate)",
    ]


def test_tsv_names_are_written_as_they_are(open_chart):
    page = open_chart({"h.kreport": HOSTILE})
    row = page.evaluate("Export.sampleTsv()").split("\n")[2]
    assert row == f"5\t{HOSTILE_NAME}\tS\t10\t10\t100.000000\t2\tfragments"
    # A tab, carriage return or newline in a name would break the row; they become spaces.
    assert page.evaluate("Export.cell('a\\tb\\rc\\nd')") == "a b c d"


# #68: a spreadsheet reads a cell that starts with =, +, - or @ as a formula (OWASP, "CSV
# Injection"); such a name or sample name is written with a ' before it, and nothing else is.
FORMULA_NAMES = ["=1+2", "+1", "-2+3", "@SUM(1)"]
FORMULAS = "100.00\t40\t0\tR\t1\troot\n" + "".join(
    f"25.00\t10\t10\tS\t{i + 2}\t  {n}\n" for i, n in enumerate(FORMULA_NAMES))


def test_names_a_spreadsheet_would_read_as_formulas_are_written_as_text(open_chart):
    page = open_chart({"f.kreport": FORMULAS, "g.kreport": FORMULAS}, names=["=f", "g"])
    rows = [r.split("\t") for r in page.evaluate("Export.sampleTsv()").split("\n")[1:-1]]
    assert [r[1] for r in rows] == ["root"] + ["'" + n for n in FORMULA_NAMES]
    cross = [r.split("\t") for r in page.evaluate("Export.crossTsv()").split("\n")[:-1]]
    assert cross[0][4:7] == ["'=f_clade", "'=f_direct", "'=f_percent_of_total"]
    assert cross[0][7] == "g_clade"
    assert [r[1] for r in cross[1:]] == ["root"] + ["'" + n for n in FORMULA_NAMES]


def test_a_centrifuge_rank_dash_stays_as_it_is(open_chart):
    page = open_chart({"c.txt": "100.00\t10\t0\t-\t1\troot\n100.00\t10\t10\tS\t2\t  -x\n"}, fmt="centrifuge")
    rows = [r.split("\t") for r in page.evaluate("Export.sampleTsv()").split("\n")[1:-1]]
    assert [r[1:3] for r in rows] == [["root", "-"], ["'-x", "S"]]


# ---- file names -----------------------------------------------------------

@pytest.mark.parametrize("sample", ["my sample (1) \u00e9.kreport", "\u00e9\u00e9\u00e9", "..x..", "basic.kreport"])
def test_file_names_are_safe_and_differ(open_chart, sample):
    page = open_chart({sample: BASIC})
    names = [download(page, b)[0] for b in ("export-svg", "export-png", "export-tsv")]
    for n in names:
        assert SAFE_NAME.match(n), n
        assert not n.startswith(".") and not n.startswith("-")
    assert len(set(names)) == 3
    assert [n.rsplit(".", 1)[1] for n in names] == ["svg", "png", "tsv"]


def test_samples_whose_names_map_to_one_safe_name_get_different_file_names(open_chart):
    # "a b" and "a_b" both become a_b; a third sample is literally a_b_1.
    page = open_chart({"1.kreport": BASIC, "2.kreport": BASIC, "3.kreport": BASIC}, names=["a b", "a_b", "a_b_1"])
    names = []
    for i in range(3):
        page.select_option("#sample-select", str(i))
        names += [download(page, b)[0] for b in ("export-svg", "export-png", "export-tsv")]
    assert all(SAFE_NAME.match(n) for n in names), names
    assert len(set(names)) == 9, names
