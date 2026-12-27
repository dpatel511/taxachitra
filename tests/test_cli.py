"""The `check` command: streams, exit statuses and the JSON summary.

Expected numbers are written by hand from the synthetic inputs.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from taxachitra.cli import main

SRC = Path(__file__).parents[1] / "src"


def run_module(*args, **env):
    return subprocess.run([sys.executable, "-m", "taxachitra", *args], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(SRC), **env})


# --- entry point ------------------------------------------------------------

def test_version_through_python_m():
    r = run_module("--version")
    assert (r.returncode, r.stdout, r.stderr) == (0, "taxachitra 0.1.3\n", "")


@pytest.mark.parametrize("argv", [["-h"], ["check", "-h"]])
def test_help_goes_to_stdout(argv, capsys):
    with pytest.raises(SystemExit) as e:
        main(argv)
    out = capsys.readouterr()
    assert e.value.code == 0 and "usage:" in out.out and out.err == ""


@pytest.mark.parametrize("argv", [[], ["check"], ["check", "x"],
                                  ["check", "--format", "mpa", "x"], ["check", "--format", "kraken2"]])
def test_usage_errors_exit_2_on_stderr(argv, capsys):
    with pytest.raises(SystemExit) as e:
        main(argv)
    out = capsys.readouterr()
    assert e.value.code == 2 and "usage:" in out.err and out.out == ""


# --- checking files ---------------------------------------------------------

GOOD = "20.00\t2\t2\tU\t0\tunclassified\n80.00\t8\t8\tR\t1\troot\n"
MISMATCH = "100.00\t100\t0\tR\t1\troot\n97.00\t97\t97\tS\t562\t  Escherichia coli\n"


def report(tmp_path, name, text):
    p = tmp_path / name
    p.write_bytes(text.encode("utf-8"))
    return str(p)


@pytest.mark.parametrize("fmt", ["kraken2", "metaphlan"])
@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_utf16_bom_reports_one_encoding_error(tmp_path, capsys, fmt, encoding):
    p = tmp_path / "report"
    p.write_bytes(("\ufeff" + GOOD.replace("\n", "\r\n")).encode(encoding))
    assert main(["check", "--format", fmt, str(p)]) == 1
    err = capsys.readouterr().err
    assert err.count(": error ") == 1
    assert f"{p}:1: error bad_encoding:" in err
    assert "UTF-16" in err and "convert" in err and "UTF-8" in err
    assert "lines total=2" in err and "rejected=2" in err


def test_good_file_exit_0_summary_on_stderr(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    assert main(["check", "--format", "kraken2", p]) == 0
    out = capsys.readouterr()
    assert out.out == ""
    assert f"{p}: ok; lines total=2 used=2 blank=0 rejected=0; total=10 unclassified=2; errors=0 warnings=0" in out.err


def test_mismatch_is_invalid_for_kraken2_and_ok_for_bracken(tmp_path, capsys):
    p = report(tmp_path, "mm", MISMATCH)
    assert main(["check", "--format", "kraken2", p]) == 1
    assert f"{p}:1: error clade_mismatch:" in capsys.readouterr().err
    assert main(["check", "--format", "bracken", p]) == 0
    assert f"{p}:1: warning clade_mismatch:" in capsys.readouterr().err


def test_quiet_keeps_one_warning_count_line(tmp_path, capsys):
    p = report(tmp_path, "mm", MISMATCH)
    assert main(["check", "--format", "bracken", "--quiet", p]) == 0
    assert capsys.readouterr().err == f"{p}: warnings: 1 (clade_mismatch: 1, summed |delta| 3)\n"


def test_quiet_is_silent_for_clean_file_and_prints_errors(tmp_path, capsys):
    good, bad = report(tmp_path, "good", GOOD), report(tmp_path, "mm", MISMATCH)
    assert main(["check", "--format", "kraken2", "--quiet", good, bad]) == 1
    err = capsys.readouterr().err
    assert good not in err and "error clade_mismatch" in err


def test_all_files_processed_highest_status_wins(tmp_path, capsys):
    bad, good = report(tmp_path, "mm", MISMATCH), report(tmp_path, "good", GOOD)
    missing = str(tmp_path / "nope")
    assert main(["check", "--format", "kraken2", missing, str(tmp_path), bad, good]) == 3
    err = capsys.readouterr().err
    assert f"{missing}: error unreadable:" in err and f"{tmp_path}: error unreadable:" in err
    assert f"{bad}: invalid;" in err and f"{good}: ok;" in err


@pytest.mark.parametrize("command", ["check", "chart"])
def test_directory_input_reports_a_portable_unreadable_error(command, tmp_path):
    directory = tmp_path / "reports"
    directory.mkdir()
    chart = tmp_path / "chart.html"
    output = ["-o", str(chart)] if command == "chart" else []
    result = run_module(command, "--format", "kraken2", "--json", "-", *output, str(directory))
    message = "is a directory, not a file"

    assert result.returncode == 3
    assert result.stderr == f"{directory}: error unreadable: {message}\n"
    entry, = json.loads(result.stdout)["inputs"]
    assert entry["status"] == "unreadable"
    assert entry["problems"] == [
        {"line": None, "severity": "error", "code": "unreadable", "delta": None, "message": message},
    ]
    assert not chart.exists()


@pytest.mark.parametrize("directory", [True, False])
def test_permission_error_only_reports_a_directory_if_the_path_is_one(directory, tmp_path, monkeypatch, capsys):
    path = tmp_path / "input"
    if directory:
        path.mkdir()
    else:
        path.touch()

    def deny_read(*args, **kwargs):
        raise PermissionError("test permission error")

    monkeypatch.setattr("taxachitra.cli.read_report", deny_read)
    assert main(["check", "--format", "kraken2", str(path)]) == 3
    message = "is a directory, not a file" if directory else "test permission error"
    assert capsys.readouterr().err == f"{path}: error unreadable: {message}\n"


def test_utf8_bom_is_reported_not_accepted(tmp_path, capsys):
    p = report(tmp_path, "bom", "\ufeff" + GOOD)
    assert main(["check", "--format", "kraken2", p]) == 1
    assert f"{p}:1: error bad_number:" in capsys.readouterr().err


def test_non_ascii_name_with_ascii_console(tmp_path):
    p = report(tmp_path, "u", "100.00\t10\t5\tR\t1\tcafé\n")   # mismatch, so the name is printed
    r = run_module("check", "--format", "kraken2", p, PYTHONIOENCODING="ascii")
    assert r.returncode == 1 and "caf\\xe9" in r.stderr and "Traceback" not in r.stderr


def test_internal_error_exit_3(tmp_path, capsys, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr("taxachitra.cli.read_report", boom)
    assert main(["check", "--format", "kraken2", report(tmp_path, "good", GOOD)]) == 3
    assert "Traceback" in capsys.readouterr().err


# --- JSON summary -----------------------------------------------------------

def test_json_stdout_fields_and_values(tmp_path, capsys):
    p = report(tmp_path, "mm", MISMATCH)
    assert main(["check", "--format", "bracken", "--json", "-", p]) == 0
    doc = json.loads(capsys.readouterr().out)
    problem = doc["inputs"][0]["problems"][0]
    assert problem.pop("message")
    assert doc == {"format_version": 2, "tool_version": "0.1.3", "inputs": [{
        "path": p, "format": "bracken", "unit": "count (Bracken estimate)", "status": "ok",
        "lines": {"total": 2, "used": 2, "blank": 0, "header": 0, "rejected": 0},
        "total": 100, "unclassified": None, "errors": 0, "warnings": 1,
        "problems": [{"line": 1, "severity": "warning", "code": "clade_mismatch", "delta": 3}]}]}


def test_a_nested_taxid_0_row_is_not_unclassified(tmp_path, capsys):
    # #64
    p = report(tmp_path, "n0", "100.00\t100\t90\tR\t1\troot\n10.00\t10\t10\tS\t0\t  zero\n")
    assert main(["check", "--format", "kraken2", "--json", "-", p]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)["inputs"][0]["unclassified"] is None
    assert "total=100 unclassified=none;" in out.err


def test_json_unreadable_entry_and_order(tmp_path, capsys):
    good, missing = report(tmp_path, "good", GOOD), str(tmp_path / "nope")
    assert main(["check", "--format", "kraken2", "--json", "-", missing, good]) == 3
    first, second = json.loads(capsys.readouterr().out)["inputs"]
    assert (first["status"], first["lines"], first["total"], first["unclassified"], first["errors"]) == (
        "unreadable", None, None, None, 1)
    assert (second["path"], second["total"], second["unclassified"]) == (good, 10, 2)


def test_json_file_written_and_replaced(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "s.json"
    out.write_text("old")
    assert main(["check", "--format", "kraken2", "--json", str(out), p]) == 0
    assert json.loads(out.read_text())["format_version"] == 2
    assert capsys.readouterr().out == ""
    assert sorted(f.name for f in tmp_path.iterdir()) == ["good", "s.json"]


def test_json_has_lf_line_endings_on_every_platform(tmp_path):
    # #66: to a file and to stdout, as the HTML.
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "s.json"
    assert main(["check", "--format", "kraken2", "--json", str(out), p]) == 0
    data = out.read_bytes()
    assert data.startswith(b"{\n") and b"\r" not in data
    run = subprocess.run([sys.executable, "-m", "taxachitra", "check", "--format", "kraken2", "--json", "-", p],
                         capture_output=True, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0 and run.stdout == data


def test_json_naming_an_input_is_refused(tmp_path, monkeypatch):
    p = report(tmp_path, "good", GOOD)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        main(["check", "--format", "kraken2", "--json", "good", p])
    assert e.value.code == 2 and Path(p).read_bytes() == GOOD.encode()


def test_failed_write_leaves_old_file_and_no_temp(tmp_path, capsys, monkeypatch):
    p = report(tmp_path, "good", GOOD)
    out = tmp_path / "s.json"
    out.write_text("old")

    def fail(*a):
        raise OSError("disk full")
    monkeypatch.setattr("taxachitra.cli.os.replace", fail)
    assert main(["check", "--format", "kraken2", "--quiet", "--json", str(out), p]) == 3
    assert f"{out}: error write_failed: disk full" in capsys.readouterr().err
    assert out.read_text() == "old"
    assert sorted(f.name for f in tmp_path.iterdir()) == ["good", "s.json"]


def refused(argv):
    with pytest.raises(SystemExit) as e:
        main(argv)
    return e.value.code


def test_json_refuses_a_directory(tmp_path):
    p = report(tmp_path, "good", GOOD)
    (tmp_path / "d").mkdir()
    assert refused(["check", "--format", "kraken2", "--json", str(tmp_path / "d"), p]) == 2


@pytest.mark.skipif(os.name != "nt", reason="Windows device name; never aim a test at /dev")
def test_json_refuses_a_windows_device(tmp_path, capsys):
    p = report(tmp_path, "good", GOOD)
    assert refused(["check", "--format", "kraken2", "--json", "NUL", p]) == 2
    assert "regular file" in capsys.readouterr().err


def test_json_refuses_a_symlink(tmp_path):
    p = report(tmp_path, "good", GOOD)
    target, link = tmp_path / "target", tmp_path / "link"
    target.write_text("old")
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("cannot create symlinks here")
    assert refused(["check", "--format", "kraken2", "--json", str(link), p]) == 2
    assert link.is_symlink() and target.read_text() == "old"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs on this platform")
def test_json_refuses_a_fifo(tmp_path):
    p = report(tmp_path, "good", GOOD)
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    assert refused(["check", "--format", "kraken2", "--json", str(fifo), p]) == 2
    assert fifo.is_fifo()


@pytest.mark.parametrize("dest, fragment", [("", "--json is empty"), ("{nodir}", "--json: no such directory")],
                         ids=["empty", "no-dir"])
def test_json_target_is_validated_before_reading(tmp_path, capsys, monkeypatch, dest, fragment):
    def boom(*a, **k):
        raise AssertionError("a report was read")
    monkeypatch.setattr("taxachitra.cli.read_report", boom)
    p = report(tmp_path, "good", GOOD)
    dest = dest.format(nodir=str(tmp_path / "no" / "s.json"))
    assert refused(["check", "--format", "kraken2", "--json", dest, p]) == 2
    streams = capsys.readouterr()
    assert streams.out == "" and "usage:" in streams.err and fragment in streams.err
    assert sorted(f.name for f in tmp_path.iterdir()) == ["good"]


@pytest.mark.parametrize("separator", [sep for sep in (os.sep, os.altsep) if sep is not None])
def test_chart_reports_directory_with_trailing_separator_as_usage_error(separator, tmp_path):
    directory = tmp_path / "reports"
    directory.mkdir()
    path = str(directory) + separator
    chart = tmp_path / "chart.html"

    result = run_module("chart", "--format", "kraken2", "--json", "-", "-o", str(chart), path)

    assert result.returncode == 2
    assert result.stdout == ""
    assert f"{path} is a directory, not a file" in result.stderr
    assert not chart.exists()


def test_chart_retains_empty_sample_name_error_for_missing_path_with_separator(tmp_path):
    path = str(tmp_path / "missing") + os.sep
    result = run_module("chart", "--format", "kraken2", "-o", "-", path)

    assert result.returncode == 2
    assert result.stdout == ""
    assert "a sample name is empty" in result.stderr
