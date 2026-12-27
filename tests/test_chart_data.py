"""The data embedded in the chart page must equal the input report.

Expected values come from the report files, never from another converter.
"""

import builtins
import hashlib
import json
import os
import re
from pathlib import Path

from taxachitra import chart
from taxachitra.chart import build_data, render_html
from taxachitra.kraken2 import read_report
from taxachitra.metaphlan import read_profile

DATA = Path(__file__).parent / "data"
BASIC = DATA / "synthetic_basic.kreport"
MISMATCH = "100.00\t100\t0\tR\t1\troot\n97.00\t97\t97\tS\t562\t  Escherichia coli\n"
DATA_RE = re.compile(r'<script type="application/json" id="data">(.*?)</script>', re.S)


def embedded_raw(html: str) -> str:
    (raw,) = DATA_RE.findall(html)
    return raw


def embedded(html: str) -> dict:
    return json.loads(embedded_raw(html))


def report(tmp_path, name, text):
    p = tmp_path / name
    p.write_bytes(text.encode("utf-8"))
    return p


def test_nodes_equal_the_report():
    s = embedded(render_html(build_data([("a", read_report(BASIC))], "kraken2")))["samples"][0]
    assert (s["total"], s["unclassified"], s["lines"]["used"], len(s["nodes"])) == (1000, 200, 10, 10)
    raw = [l.split("\t") for l in BASIC.read_text(encoding="utf-8").splitlines()]
    assert [(n[0], n[1], n[2], n[4], n[5], n[6]) for n in s["nodes"]] == [
        (int(r[4]), r[5].lstrip(" "), r[3], int(r[1]), int(r[2]), i) for i, r in enumerate(raw, 1)]
    by_line = {n[6]: n for n in s["nodes"]}
    assert [by_line[n[3]][0] for n in s["nodes"] if n[0] == 562] == [561]
    assert [n[3] for n in s["nodes"] if n[0] in (0, 1)] == [None, None]
    assert s["sha256"] == hashlib.sha256(BASIC.read_bytes()).hexdigest()
    assert s["lines"] == {"total": 10, "used": 10, "blank": 0, "rejected": 0}
    assert s["warnings"] == [] and s["name"] == "a"


def test_top_level_fields():
    d = embedded(render_html(build_data([("a", read_report(BASIC))], "kraken2")))
    assert d["format_version"] == 2 and d["format"] == "kraken2"
    from taxachitra import __version__
    assert d["tool_version"] == __version__


def test_no_unclassified_row_gives_null(tmp_path):
    p = report(tmp_path, "r", "100.00\t5\t5\tR\t1\troot\n")
    s = embedded(render_html(build_data([("r", read_report(p))], "kraken2")))["samples"][0]
    assert s["unclassified"] is None and s["total"] == 5


def test_a_nested_taxid_0_row_is_not_unclassified(tmp_path):
    # #64
    p = report(tmp_path, "r", "100.00\t100\t90\tR\t1\troot\n10.00\t10\t10\tS\t0\t  zero\n")
    s = embedded(render_html(build_data([("r", read_report(p))], "kraken2")))["samples"][0]
    assert s["unclassified"] is None and s["total"] == 100


def test_bracken_warning_is_carried(tmp_path):
    rep = read_report(report(tmp_path, "mm", MISMATCH), bracken=True)
    s = embedded(render_html(build_data([("mm", rep)], "bracken")))["samples"][0]
    assert s["warnings"] == [{
        "line": 1, "code": "clade_mismatch", "delta": 3,
        "message": "'root' (taxid 1): clade count 100 != direct 0 + children 97 (delta +3)"}]
    assert s["total"] == 100 and [n[4] for n in s["nodes"]] == [100, 97]


def test_hostile_name_cannot_end_the_script(tmp_path):
    name = '</script><b>&"' + chr(0xE9) + chr(0x2028) + chr(0x2029) + "{{data}}"
    p = report(tmp_path, "h", f"100.00\t5\t5\tR\t1\t{name}\n")
    html = render_html(build_data([("<s>&", read_report(p))], "kraken2"))
    assert html.count("</script>") == html.count("<script")
    raw = embedded_raw(html)
    assert not set("<>&") & set(raw)
    assert chr(0x2028) not in raw and chr(0x2029) not in raw
    bs = chr(92)
    assert bs + "u003c/script" + bs + "u003e" in raw and bs + "u0026" in raw
    s = embedded(html)["samples"][0]
    assert s["nodes"][0][1] == name and s["name"] == "<s>&"


def test_no_external_reference():
    html = render_html(build_data([("a", read_report(BASIC))], "kraken2"))
    assert set(re.findall(r"https?://[^\s\"')]+", html)) <= {"http://www.w3.org/2000/svg"}
    assert ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:\">") in html
    assert html.index("Content-Security-Policy") < min(html.index("<style"), html.index("<script"))


def test_web_sources_have_no_url_or_markup_terminator():
    web = Path(chart.__file__).parent / "web"
    for path in [*web.glob("*.js"), web / "page.css"]:
        text = path.read_text(encoding="utf-8").lower()
        for bad in ("http://", "https://", "</script", "</style", "<!--"):
            assert bad not in text, (path.name, bad)


def test_output_is_identical_twice():
    a = render_html(build_data([("a", read_report(BASIC))], "kraken2"))
    b = render_html(build_data([("a", read_report(BASIC))], "kraken2"))
    assert a == b
    assert "\r" not in a


def test_css_and_javascript_are_inlined():
    html = render_html(build_data([("a", read_report(BASIC))], "kraken2"))
    web = Path(chart.__file__).parent / "web"
    assert (web / "page.css").read_text(encoding="utf-8") in html
    assert (web / "app.js").read_text(encoding="utf-8") in html
    assert "{{" not in html.replace(embedded_raw(html), "")


def test_sha256_and_rows_come_from_one_read(monkeypatch):
    calls = []
    real_open = builtins.open

    def counting_open(file, *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and os.fspath(file) == os.fspath(BASIC):
            calls.append(args)
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting_open)
    rep = read_report(BASIC)
    assert len(calls) == 1
    assert rep.sha256 == hashlib.sha256(BASIC.read_bytes()).hexdigest()
    assert rep.lines_used == 10


# --- format_version 2: units, scale, and MetaPhlAn rows --------------------------

MPA = Path(__file__).parent / "data" / "synthetic_basic.metaphlan"


def test_kraken_samples_gain_unit_and_scale():
    s = embedded(render_html(build_data([("a", read_report(BASIC))], "kraken2")))["samples"][0]
    assert (s["unit"], s["scale"]) == ("fragments", 0)
    assert s["lines"] == {"total": 10, "used": 10, "blank": 0, "rejected": 0}
    b = embedded(render_html(build_data([("a", read_report(BASIC))], "bracken")))["samples"][0]
    assert b["unit"] == "count (Bracken estimate)"


def test_metaphlan_rows_equal_the_file():
    s = embedded(render_html(build_data([("syn", read_profile(MPA))], "metaphlan")))["samples"][0]
    assert (s["unit"], s["scale"], s["total"], s["unclassified"]) == ("relative abundance (%)", 5, 10000000, 1000000)
    assert s["lines"] == {"total": 12, "used": 8, "blank": 0, "header": 4, "rejected": 0}
    assert (s["database"], s["reads_processed"], s["sample_line"]) == ("#mpa_vTest_202611", "1000", ["SampleID", "syn"])
    assert (s["other_headers"], s["placeholders"], s["rounding"]) == (0, 1, {"rows": 2, "max": "0.00001"})
    assert s["sha256"] == hashlib.sha256(MPA.read_bytes()).hexdigest()
    assert [(w["code"], w["line"], w["delta"]) for w in s["warnings"]] == [("missing_row", None, None)]

    rows = {r[2]: r for r in s["nodes"]}
    assert len(s["nodes"]) == 9
    lines = MPA.read_text(encoding="utf-8").splitlines()
    for line_no, line in enumerate(lines[4:], start=5):
        clade, taxids, text, extra = line.split("\t")
        r = rows[clade]
        assert (r[0], r[1], r[2], r[11], r[10], r[12]) == (line_no, line_no, clade, taxids, text, extra)
    bacilli = rows["k__Bacteria|p__Firmicutes|c__Bacilli"]
    assert bacilli == [10, 10, "k__Bacteria|p__Firmicutes|c__Bacilli", 91061, "Bacilli", "c", 8,
                       6000000, None, "leaf", "60.0", "2|1239|91061", "s__Other_species"]
    assert rows["k__Bacteria"][7:10] == [8900000, -1, "rounding"]
    assert rows["UNCLASSIFIED"][3:10] == [None, "UNCLASSIFIED", "U", None, 1000000, None, "unclassified"]
    placeholder = rows["k__Archaea|p__Euryarchaeota"]
    assert placeholder == [13, None, "k__Archaea|p__Euryarchaeota", None, "Euryarchaeota", "p", 7,
                           None, None, "placeholder", None, "", ""]
    assert rows["k__Archaea|p__Euryarchaeota|c__Methanobacteria"][6] == 13
