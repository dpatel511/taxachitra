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
    assert len(marks) == page.locator("#icicle path.match-mark").count() == 1
    cap = joined(body)
    assert "Search \u201ccoli\u201d: 1 box marked by a bar at its left edge" in cap
    assert "Selected (outlined): Escherichia coli (line 7)" in cap


def test_bracken_caption_states_warnings_zero_rows_and_mismatch(open_chart):
    page = open_chart({"m.bracken": MISMATCH}, fmt="bracken")
    _, body = download(page, "export-svg")
    cap = joined(body)
    assert "Total: 100 count (Bracken estimate)" in cap
    assert "Report warnings: 2 (listed in the chart file; \"!\" and a dashed outline mark the boxes they concern)" in cap
    assert "1 listed row has a count of 0 and no box." in cap
    assert ("Where the report does not add up, a box is drawn tall enough to hold its children; "
            "its labels keep the report's numbers.") in cap
    text = body.decode("utf-8")
    assert set(re.findall(r"url\([^)]*\)", text)) == {"url(#hatch)"}
    # The hatch pattern carries resolved fills too.
    root = ET.fromstring(body)
    pattern = next(root.iter(SVG_NS + "pattern"))
    assert all("fill: rgb" in r.get("style") for r in pattern.iter(SVG_NS + "rect"))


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
    page.wait_for_function("document.getElementById('export-status').textContent.indexOf('failed') !== -1",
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

HEADER = "taxid\tname\trank\tclade\tdirect\tpercent_of_total\tline"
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
    assert tsv == HEADER + "\n0\tunclassified\tU\t0\t0\tNA\t1\n1\troot\tR\t0\t0\tNA\t2\n"


def test_tsv_of_a_bracken_report_keeps_its_numbers_and_small_percentages(open_chart):
    small = ("100.00\t3000000\t0\tR\t1\troot\n"
             "99.99\t2999999\t2999999\tS\t10\t  big\n"
             "0.00\t1\t1\tS\t20\t  one\n")
    page = open_chart({"s.bracken": small}, fmt="bracken")
    assert page.evaluate("Export.sampleTsv()").split("\n")[1:4] == [
        "1\troot\tR\t3000000\t0\t100.000000\t1",
        "10\tbig\tS\t2999999\t2999999\t99.999967\t2",
        "20\tone\tS\t1\t1\t0.000033\t3",
    ]


def test_tsv_names_are_written_as_they_are(open_chart):
    page = open_chart({"h.kreport": HOSTILE})
    row = page.evaluate("Export.sampleTsv()").split("\n")[2]
    assert row == f"5\t{HOSTILE_NAME}\tS\t10\t10\t100.000000\t2"
    # A tab, carriage return or newline in a name would break the row; they become spaces.
    assert page.evaluate("Export.cell('a\\tb\\rc\\nd')") == "a b c d"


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
