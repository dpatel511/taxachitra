"""The `chart` command: output targets, exit statuses and the page written.

Expected numbers are written by hand from the synthetic inputs.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from taxachitra.chart import build_data, render_html
from taxachitra.cli import main
from taxachitra.kraken2 import read_report
from test_chart_data import embedded
from test_cli import GOOD, MISMATCH, SRC, refused, report

INVALID = "100.00\t10\t5\tR\t1\troot\n"   # clade 10 != direct 5 + no children


def chart(*args):
    return main(["chart", "--format", "kraken2", *args])


def expected_html(*samples, fmt="kraken2"):
    reps = [(name, read_report(path, bracken=fmt == "bracken")) for name, path in samples]
    return render_html(build_data(reps, fmt)).encode("utf-8")


def listing(d):
    return sorted(f.name for f in Path(d).iterdir())


# --- success ----------------------------------------------------------------

def test_minimizer_report_is_charted_with_its_warning(tmp_path, capsys):
    p = report(tmp_path, "mini", "100.00\t10\t10\t5\t4\tR\t1\troot\n")
    out = tmp_path / "c.html"
    assert chart("-o", str(out), p) == 0
    err = capsys.readouterr().err
    assert f"{p}: warning minimizer_columns: " in err
    assert f"{p}: ok; lines total=1 used=1 blank=0 rejected=0; total=10" in err
    [s] = embedded(out.read_text(encoding="utf-8"))["samples"]
    assert s["nodes"] == [[1, "root", "R", None, 10, 10, 1]]
    assert [(w["line"], w["code"]) for w in s["warnings"]] == [(None, "minimizer_columns")]


def test_success_writes_html_and_nothing_on_stdout(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "c.html"
    assert chart("-o", str(out), p) == 0
    streams = capsys.readouterr()
    assert streams.out == ""
    assert f"{p}: ok; lines total=2 used=2 blank=0 rejected=0" in streams.err
    assert out.read_bytes() == expected_html(("good", p))
    assert listing(tmp_path) == ["c.html", "good"]


def test_html_file_is_utf8_with_lf_only(tmp_path):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "c.html"
    assert chart("--names", "café", "-o", str(out), p) == 0
    data = out.read_bytes()
    assert b"\r" not in data and b"\n" in data
    assert embedded(data.decode("utf-8"))["samples"][0]["name"] == "café"


def test_dash_puts_only_the_html_on_stdout(tmp_path):
    p = report(tmp_path, "good", GOOD)
    r = subprocess.run([sys.executable, "-m", "taxachitra", "chart", "--format", "kraken2", "-o", "-", p],
                       capture_output=True, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert r.returncode == 0
    assert r.stdout == expected_html(("good", p))
    assert b"\r" not in r.stdout
    assert f"{p}: ok;".encode() in r.stderr


def test_bracken_warnings_still_write(tmp_path, capsys):
    p = report(tmp_path, "mm", MISMATCH)
    out = tmp_path / "c.html"
    assert main(["chart", "--format", "bracken", "-o", str(out), p]) == 0
    assert f"{p}:1: warning clade_mismatch:" in capsys.readouterr().err
    assert out.read_bytes() == expected_html(("mm", p), fmt="bracken")


def test_names_appear_in_the_data(tmp_path):
    a, b = report(tmp_path, "a", GOOD), report(tmp_path, "b", GOOD)
    out = tmp_path / "c.html"
    assert chart("--names", "x,y", "-o", str(out), a, b) == 0
    assert [s["name"] for s in embedded(out.read_text(encoding="utf-8"))["samples"]] == ["x", "y"]


def test_default_names_are_basenames(tmp_path):
    (tmp_path / "d1").mkdir()
    a = report(tmp_path / "d1", "s1.kreport", GOOD)
    out = tmp_path / "c.html"
    assert chart("-o", str(out), a) == 0
    assert embedded(out.read_text(encoding="utf-8"))["samples"][0]["name"] == "s1.kreport"


def test_html_replaces_an_existing_file(tmp_path):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "c.html"
    out.write_text("old")
    assert chart("-o", str(out), p) == 0
    assert out.read_bytes() == expected_html(("good", p))


# --- failures ---------------------------------------------------------------

def test_one_invalid_file_writes_no_html_and_the_check_json(tmp_path, capsys):
    good, bad = report(tmp_path, "good", GOOD), report(tmp_path, "bad", INVALID)
    out, js = tmp_path / "c.html", tmp_path / "s.json"
    assert chart("-o", str(out), "--json", str(js), good, bad) == 1
    assert not out.exists()
    assert f"{bad}:1: error clade_mismatch:" in capsys.readouterr().err
    assert main(["check", "--format", "kraken2", "--json", "-", good, bad]) == 1
    assert json.loads(js.read_text()) == json.loads(capsys.readouterr().out)
    assert listing(tmp_path) == ["bad", "good", "s.json"]


def test_json_to_stdout_with_html_to_a_file(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "c.html"
    assert chart("-o", str(out), "--json", "-", p) == 0
    doc = json.loads(capsys.readouterr().out)
    assert main(["check", "--format", "kraken2", "--json", "-", p]) == 0
    assert doc == json.loads(capsys.readouterr().out)
    assert out.read_bytes() == expected_html(("good", p))


def test_unreadable_file_exit_3_no_html(tmp_path, capsys):
    good, missing = report(tmp_path, "good", GOOD), str(tmp_path / "nope")
    out = tmp_path / "c.html"
    assert chart("-o", str(out), good, missing) == 3
    assert f"{missing}: error unreadable:" in capsys.readouterr().err
    assert not out.exists()


def test_quiet_keeps_errors(tmp_path, capsys):
    good, bad = report(tmp_path, "good", GOOD), report(tmp_path, "bad", INVALID)
    assert chart("--quiet", "-o", str(tmp_path / "c.html"), good, bad) == 1
    err = capsys.readouterr().err
    assert good not in err and "error clade_mismatch" in err


def test_failed_html_write_keeps_old_file_writes_json_exit_3(tmp_path, capsys, monkeypatch):
    p = report(tmp_path, "good", GOOD)
    out, js = tmp_path / "c.html", tmp_path / "s.json"
    out.write_text("old")
    real_replace = os.replace

    def fail_html(src, dst):
        if str(dst).endswith(".html"):
            raise OSError("disk full")
        real_replace(src, dst)
    monkeypatch.setattr("taxachitra.cli.os.replace", fail_html)
    assert chart("--quiet", "-o", str(out), "--json", str(js), p) == 3
    assert f"{out}: error write_failed: disk full" in capsys.readouterr().err
    assert out.read_text() == "old"
    assert json.loads(js.read_text())["inputs"][0]["status"] == "ok"
    assert listing(tmp_path) == ["c.html", "good", "s.json"]


@pytest.mark.parametrize("spelling", ["x.html.", "X.HTML"], ids=["trailing-dot", "case"])
def test_output_and_json_aliased_by_the_file_system_never_lose_the_chart(tmp_path, capsys, spelling):
    # Windows drops a trailing dot, and a case-insensitive file system ignores case, so two spellings
    # can name one file that does not exist yet; only the file system can tell, once it exists.
    p = report(tmp_path, "good", GOOD)
    out, alias = tmp_path / "x.html", str(tmp_path / spelling)
    out.write_text("probe")
    try:
        aliased = os.path.samefile(out, alias)
    except OSError:
        aliased = False
    out.unlink()
    if not aliased:
        pytest.skip(f"{spelling} and x.html are different files here")
    try:
        code = chart("-o", str(out), "--json", alias, p)
    except SystemExit as e:   # refused before reading, where the spellings compare equal
        code = e.code
    assert code == 2
    assert "-o and --json name the same file" in capsys.readouterr().err
    assert [f for f in listing(tmp_path) if f != "good"] in ([], ["x.html"])
    if out.exists():
        assert out.read_bytes() == expected_html(("good", p))


@pytest.mark.parametrize("sink", ["closed-pipe", "dev-full"])
@pytest.mark.parametrize("args", [["check", "--json", "-"], ["chart", "-o", "{out}", "--json", "-"],
                                  ["chart", "-o", "-"]], ids=["check-json", "chart-json", "chart-html"])
def test_failed_write_to_stdout_exits_3(tmp_path, args, sink):
    p = report(tmp_path, "good", GOOD)
    command, *rest = [a.format(out=str(tmp_path / "c.html")) for a in args]
    if sink == "dev-full":
        if not os.path.exists("/dev/full"):
            pytest.skip("no /dev/full here")
        fd = os.open("/dev/full", os.O_WRONLY)
    else:
        r, fd = os.pipe()
        os.close(r)
    try:
        proc = subprocess.run([sys.executable, "-m", "taxachitra", command, "--format", "kraken2", *rest, p],
                              stdout=fd, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONPATH=str(SRC)))
    finally:
        os.close(fd)
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 3, err
    assert "-: error write_failed:" in err and "Exception ignored" not in err and "Traceback" not in err


def test_html_into_missing_directory_is_a_usage_error(tmp_path, capsys, no_reading):
    p = report(tmp_path, "good", GOOD)
    assert refused(["chart", "--format", "kraken2", "-o", str(tmp_path / "no" / "c.html"), p]) == 2
    assert "-o: no such directory" in capsys.readouterr().err
    assert not (tmp_path / "no").exists()


# --- counts the chart cannot hold exactly -----------------------------------

LIMIT = 2**53 - 1


def one_row(n):
    return f"100.00\t{n}\t{n}\tR\t1\troot\n"


@pytest.mark.parametrize("text, check_status", [
    (one_row(LIMIT + 1), 0),
    # each row fits; the total does not
    (f"50.00\t{2**52}\t{2**52}\tU\t0\tunclassified\n50.00\t{2**52}\t{2**52}\tR\t1\troot\n", 0),
    # direct count alone exceeds (the report is also invalid for its clade sum)
    (f"100.00\t5\t{LIMIT + 1}\tR\t1\troot\n", 1),
    # the counts fit; the taxid does not (the page joins and selects rows by taxid)
    (f"100.00\t10\t10\tR\t{LIMIT + 1}\troot\n", 0),
], ids=["row", "total", "direct", "taxid"])
def test_count_too_large_is_an_error(tmp_path, capsys, text, check_status):
    p = report(tmp_path, "big", text)
    out, js = tmp_path / "c.html", tmp_path / "s.json"
    assert chart("-o", str(out), "--json", str(js), p) == 1
    assert f"{p}: error count_too_large:" in capsys.readouterr().err
    assert not out.exists()
    entry = json.loads(js.read_text())["inputs"][0]
    assert main(["check", "--format", "kraken2", "--json", "-", p]) == check_status
    plain = json.loads(capsys.readouterr().out)["inputs"][0]
    assert not any(q["code"] == "count_too_large" for q in plain["problems"])
    (extra,) = [q for q in entry["problems"] if q["code"] == "count_too_large"]
    assert (extra["line"], extra["severity"], extra["delta"]) == (None, "error", None)
    assert "count" in extra["message"] and "taxid" in extra["message"] and "total" in extra["message"]
    assert entry["problems"] == plain["problems"] + [extra]
    assert entry["status"] == "invalid" and entry["errors"] == plain["errors"] + 1
    assert entry["lines"] == plain["lines"] and entry["total"] == plain["total"]
    assert entry["lines"]["rejected"] == 0   # the large row was used, not rejected
    assert entry["warnings"] == plain["warnings"]


def test_check_is_unaffected_by_large_counts(tmp_path, capsys):
    p = report(tmp_path, "big", one_row(LIMIT + 1))
    assert main(["check", "--format", "kraken2", p]) == 0
    assert "count_too_large" not in capsys.readouterr().err


def test_largest_exact_count_is_accepted(tmp_path):
    p = report(tmp_path, "big", one_row(LIMIT))
    out = tmp_path / "c.html"
    assert chart("-o", str(out), p) == 0
    s = embedded(out.read_text(encoding="utf-8"))["samples"][0]
    assert s["total"] == LIMIT and s["nodes"][0][4] == LIMIT and s["nodes"][0][5] == LIMIT


def test_largest_exact_taxid_is_accepted(tmp_path):
    p = report(tmp_path, "big", f"100.00\t10\t10\tR\t{LIMIT}\troot\n")
    out = tmp_path / "c.html"
    assert chart("-o", str(out), p) == 0
    text = out.read_text(encoding="utf-8")
    assert embedded(text)["samples"][0]["nodes"][0][0] == LIMIT
    assert f"[{LIMIT}," in text  # written as an integer, not in exponent form


def test_check_accepts_a_taxid_above_the_chart_limit(tmp_path, capsys):
    p = report(tmp_path, "big", f"100.00\t10\t10\tR\t{LIMIT + 1}\troot\n")
    assert main(["check", "--format", "kraken2", p]) == 0
    assert "count_too_large" not in capsys.readouterr().err


# --- usage errors: nothing read or written ----------------------------------

@pytest.fixture
def no_reading(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a report was read")
    monkeypatch.setattr("taxachitra.cli.read_report", boom)


def refused_with(argv, capsys, fragment):
    code = refused(argv)
    streams = capsys.readouterr()
    assert streams.out == "" and "usage:" in streams.err and fragment in streams.err
    return code


@pytest.mark.parametrize("extra, fragment", [
    (["--names", "a"], "2 files"),
    (["--names", "a,b,c"], "2 files"),
    (["--names", "a,"], "empty"),
    (["--names", ",b"], "empty"),
    (["--names", "a,a"], "duplicate sample name: a"),
    (["--names", "a\tb,a b"], "same TSV column names"),
    (["--names", "a\rb,a b"], "same TSV column names"),
    (["--names", "a b,a\nb"], "same TSV column names"),
    (["-o", "-", "--json", "-"], "both"),
    (["-o", "{a}"], "-o would overwrite an input file"),
    (["--json", "{b}"], "--json would overwrite an input file"),
    (["--json", "{out}"], "same file"),
    (["-o", "{dir}"], "-o must name a regular file"),
    (["--json", "{dir}"], "--json must name a regular file"),
    (["-o", ""], "-o is empty"),
    (["--json", ""], "--json is empty"),
    (["-o", "{nodir}"], "-o: no such directory"),
    (["--json", "{nodir}"], "--json: no such directory"),
], ids=["names-short", "names-long", "names-empty-last", "names-empty-first", "names-duplicate",
        "names-tab", "names-cr", "names-lf", "both-stdout", "o-is-input", "json-is-input", "o-is-json", "o-is-dir",
        "json-is-dir", "o-empty", "json-empty", "o-no-dir", "json-no-dir"])
def test_usage_errors_read_and_write_nothing(tmp_path, capsys, no_reading, extra, fragment):
    a, b = report(tmp_path, "a", GOOD), report(tmp_path, "b", GOOD)
    (tmp_path / "d").mkdir()
    out = str(tmp_path / "c.html")
    fill = {"a": a, "b": b, "out": out, "dir": str(tmp_path / "d"), "nodir": str(tmp_path / "no" / "x")}
    extra = [x.format(**fill) for x in extra]
    if "-o" not in extra:
        extra = ["-o", out, *extra]
    assert refused_with(["chart", "--format", "kraken2", *extra, a, b], capsys, fragment) == 2
    assert Path(a).read_bytes() == Path(b).read_bytes() == GOOD.encode()
    assert listing(tmp_path) == ["a", "b", "d"]


def test_duplicate_default_names_are_refused(tmp_path, capsys, no_reading):
    (tmp_path / "d1").mkdir()
    (tmp_path / "d2").mkdir()
    a, b = report(tmp_path / "d1", "s", GOOD), report(tmp_path / "d2", "s", GOOD)
    argv = ["chart", "--format", "kraken2", "-o", str(tmp_path / "c.html"), a, b]
    assert refused_with(argv, capsys, "duplicate sample name: s") == 2
    assert not (tmp_path / "c.html").exists()


def test_empty_default_name_is_refused(tmp_path, capsys, no_reading):
    p = report(tmp_path, "good", GOOD)
    argv = ["chart", "--format", "kraken2", "-o", str(tmp_path / "c.html"), p + os.sep]
    assert refused_with(argv, capsys, "empty") == 2


def test_relative_spelling_of_an_input_is_refused(tmp_path, monkeypatch, capsys, no_reading):
    p = report(tmp_path, "good", GOOD)
    monkeypatch.chdir(tmp_path)
    argv = ["chart", "--format", "kraken2", "-o", os.path.join(".", "good"), p]
    assert refused_with(argv, capsys, "-o would overwrite an input file") == 2
    assert Path(p).read_bytes() == GOOD.encode()


def test_output_equal_to_json_by_another_spelling(tmp_path, monkeypatch, capsys, no_reading):
    p = report(tmp_path, "good", GOOD)
    monkeypatch.chdir(tmp_path)
    argv = ["chart", "--format", "kraken2", "-o", "c.html", "--json", str(tmp_path / "c.html"), p]
    assert refused_with(argv, capsys, "same file") == 2
    assert listing(tmp_path) == ["good"]


@pytest.mark.parametrize("argv", [["chart", "--format", "kraken2", "x"],
                                  ["chart", "-o", "c.html", "x"],
                                  ["chart", "--format", "kraken2", "-o", "c.html"]])
def test_missing_arguments_exit_2(argv, capsys):
    assert refused(argv) == 2
    assert "usage:" in capsys.readouterr().err


def test_top_level_help_names_both_commands(capsys):
    assert refused(["-h"]) == 0
    out = capsys.readouterr().out
    description = out.split("\n\n")[1]
    assert "Check" in description and "chart" in description


def test_chart_help_goes_to_stdout(capsys):
    assert refused(["chart", "-h"]) == 0
    out = capsys.readouterr()
    assert "usage:" in out.out and "-o" in out.out and out.err == ""


@pytest.mark.skipif(os.name != "nt", reason="Windows device name; never aim a test at /dev")
def test_output_refuses_a_windows_device(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    assert refused(["chart", "--format", "kraken2", "-o", "NUL", p]) == 2
    assert "regular file" in capsys.readouterr().err


def test_output_refuses_a_symlink(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    target, link = tmp_path / "target", tmp_path / "link"
    target.write_text("old")
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("cannot create symlinks here")
    argv = ["chart", "--format", "kraken2", "-o", str(link), p]
    assert refused_with(argv, capsys, "-o must name a regular file") == 2
    assert link.is_symlink() and target.read_text() == "old"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs on this platform")
def test_output_refuses_a_fifo(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    argv = ["chart", "--format", "kraken2", "-o", str(fifo), p]
    assert refused_with(argv, capsys, "-o must name a regular file") == 2
    assert fifo.is_fifo()
