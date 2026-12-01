"""`check` and `chart` with --format metaphlan, and summary format_version 2.

Expected numbers are written by hand from the synthetic inputs.
"""

import json
from pathlib import Path

from taxachitra.cli import main

BASIC = Path(__file__).parent / "data" / "synthetic_basic.metaphlan"
HEADER = "#mpa_vTest\n#SampleID\tsyn\n#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species\n"
# k__A exceeds its row beneath by 0.5, k__C falls short of its row beneath by 0.25.
DELTAS = HEADER + ("k__A\t1\t50.50000\t\nk__A|p__B\t1|2\t50.00000\t\n"
                   "k__C\t3\t49.50000\t\nk__C|p__D\t3|4\t49.75000\t\n")


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_bytes(text.encode("utf-8"))
    return str(p)


def test_check_metaphlan_summary_line(capsys):
    assert main(["check", "--format", "metaphlan", str(BASIC)]) == 0
    err = capsys.readouterr().err.splitlines()
    assert err[-1] == (f"{BASIC}: ok; lines total=12 used=8 blank=0 header=4 rejected=0; "
                       "total=100.00000 unclassified=10.0; placeholders=1 rounding=2 (max 0.00001); "
                       "errors=0 warnings=1")
    assert err[0].startswith(f"{BASIC}: warning missing_row: ")


def test_check_metaphlan_json(capsys):
    assert main(["check", "--format", "metaphlan", "--json", "-", str(BASIC)]) == 0
    doc = json.loads(capsys.readouterr().out)
    entry = doc["inputs"][0]
    assert entry["problems"][0].pop("message")
    assert doc == {"format_version": 2, "tool_version": "0.1.1", "inputs": [{
        "path": str(BASIC), "format": "metaphlan", "unit": "relative abundance (%)", "status": "ok",
        "lines": {"total": 12, "used": 8, "blank": 0, "header": 4, "rejected": 0},
        "total": "100.00000", "unclassified": "10.0", "errors": 0, "warnings": 1,
        "problems": [{"line": None, "severity": "warning", "code": "missing_row", "delta": None}],
        "database": "#mpa_vTest_202611", "reads_processed": "1000", "sample_line": ["SampleID", "syn"],
        "placeholders": 1, "rounding": {"rows": 2, "max": "0.00001"}}]}


def test_check_metaphlan_deltas_are_exact_strings(tmp_path, capsys):
    p = write(tmp_path, "d.metaphlan", DELTAS)
    assert main(["check", "--format", "metaphlan", "--json", "-", p]) == 0
    problems = json.loads(capsys.readouterr().out)["inputs"][0]["problems"]
    assert [(q["line"], q["code"], q["delta"]) for q in problems] == [
        (4, "clade_mismatch", "0.50000"), (6, "clade_mismatch", "-0.25000")]


def test_quiet_sums_metaphlan_deltas_exactly(tmp_path, capsys):
    p = write(tmp_path, "d.metaphlan", DELTAS)
    assert main(["check", "--format", "metaphlan", "--quiet", p]) == 0
    assert capsys.readouterr().err == f"{p}: warnings: 2 (clade_mismatch: 2, summed |delta| 0.75000)\n"


def test_invalid_metaphlan_exits_1(tmp_path, capsys):
    p = write(tmp_path, "bad.metaphlan", HEADER + "k__A\t1\tnan\t\n")
    assert main(["check", "--format", "metaphlan", p]) == 1
    assert "error bad_number" in capsys.readouterr().err


def test_unreadable_metaphlan_exits_3(tmp_path, capsys):
    missing = str(tmp_path / "nope")
    assert main(["check", "--format", "metaphlan", "--json", "-", missing]) == 3
    entry = json.loads(capsys.readouterr().out)["inputs"][0]
    assert (entry["status"], entry["unit"], entry["lines"]) == ("unreadable", "relative abundance (%)", None)


def test_kraken2_summary_gains_unit_and_header(tmp_path, capsys):
    p = write(tmp_path, "good", "20.00\t2\t2\tU\t0\tunclassified\n80.00\t8\t8\tR\t1\troot\n")
    assert main(["check", "--format", "kraken2", "--json", "-", p]) == 0
    out = capsys.readouterr()
    entry = json.loads(out.out)["inputs"][0]
    assert (entry["unit"], entry["lines"]) == ("fragments", {"total": 2, "used": 2, "blank": 0, "header": 0, "rejected": 0})
    assert "header=" not in out.err   # the Kraken2 diagnostics line is unchanged


def test_chart_refuses_metaphlan_beyond_exact_range(tmp_path, capsys):
    # 90,100 top-level rows of 100 at 9 decimal places sum to 9.01e15 units, above 2**53 - 1.
    rows = "".join(f"k__T{i}\t{i}\t100.000000000\t\n" for i in range(90100))
    p = write(tmp_path, "big.metaphlan", HEADER + rows)
    out = tmp_path / "c.html"
    assert main(["chart", "--format", "metaphlan", "-o", str(out), "--quiet", p]) == 1
    assert "error count_too_large" in capsys.readouterr().err
    assert not out.exists()
    assert main(["check", "--format", "metaphlan", "--quiet", p]) == 0


def test_chart_refuses_metaphlan_taxid_beyond_exact_range(tmp_path, capsys):
    p = write(tmp_path, "t.metaphlan", HEADER + "k__A\t9007199254740995\t100.0\t\n")
    out = tmp_path / "c.html"
    assert main(["chart", "--format", "metaphlan", "-o", str(out), "--quiet", p]) == 1
    assert "error count_too_large" in capsys.readouterr().err and not out.exists()
