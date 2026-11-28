"""Measure the `chart` command and the page it writes. Not a test: pytest does not collect it.

Run from the repository root, with Playwright and its headless Chromium installed
(requirements-dev.txt):

    .venv/Scripts/python.exe tests/measure_chart.py            (Windows)
    python3 tests/measure_chart.py                              (Linux)

Options: --runs N (default 5), --case single|multi|all (default all), --writer-only.

Inputs are synthetic Kraken2 reports written to a temporary directory and removed
afterwards. Each report is an unclassified row plus a complete tree with branching 5 in
heap order (row k's parent is row (k-1)//5), written depth first; rank codes R, D, P, C, O,
F, G, S, S1 by depth. Every tree row has a direct count from 1 to 1000 and the unclassified
row 1000 x (sample index + 1); clade counts are summed from them and percentages are printed
to two decimals, so `check` finds no problem.

- single: 1 sample of 100,000 rows (depth 0 to 8 below root).
- multi: 50 samples of 5,000 rows each (depth 0 to 6 below root), the same taxids and names
  in every sample (5,000 distinct taxids in all, none flagged); direct counts differ between
  samples.

What is measured (each repeated --runs times; median and range printed):

- size: bytes of the HTML file.
- write: wall time of a child process running `taxachitra chart` (`main()` inside it,
  timed with perf_counter), and the wall time of the whole child including Python start-up.
- peak memory: of that child process, read by the child itself at the end. Windows: peak
  working set (GetProcessMemoryInfo). Linux: VmHWM from /proc/self/status, the peak resident
  set of the process's own address space; ru_maxrss is not used, because a child's value can
  include its parent's earlier peak. It includes the interpreter's own baseline.
- first chart: a new Chromium page per run; the clock starts before page.goto and stops when
  page.goto has returned (the load event; the page reads its data and draws the chart during
  load) and one further driver round trip has confirmed that an icicle box exists. Measured
  from Python, so it includes the driver's round trips.
- zoom: in the page, from dispatching a click on the box of the root's first child until a
  timer after the next animation frame; then the focus is checked.
- cross tab (multi only): the same, for a click on the "All samples" tab.

Before a timing is kept, the page must show the report's total and unclassified count (and,
for the cross tab, every sample's total) and must have logged no console or page error.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
RANKS = ["R", "D", "P", "C", "O", "F", "G", "S", "S1", "S2", "S3"]
BRANCHING = 5

# Runs inside the child process: time main(), then read this process's peak memory.
CHILD = r"""
import json, sys, time
from taxachitra.cli import main
t = time.perf_counter()
status = main(sys.argv[1:])
seconds = time.perf_counter() - t
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize",
            "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
            "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        raise OSError("GetProcessMemoryInfo failed")
    peak, measure = c.PeakWorkingSetSize, "peak working set"
else:
    with open("/proc/self/status") as f:
        kib = next(int(s.split()[1]) for s in f if s.startswith("VmHWM:"))
    peak, measure = kib * 1024, "VmHWM"
print(json.dumps({"status": status, "seconds": seconds, "peak_bytes": peak, "measure": measure}))
"""


def report(rows: int, seed: int) -> tuple[str, int, int]:
    """(report text, total, unclassified) of a synthetic report with `rows` rows."""
    n = rows - 1  # tree rows; the first row is unclassified
    direct = [(k * 7919 + seed * 104729) % 1000 + 1 for k in range(n)]
    clade = direct[:]
    for k in range(n - 1, 0, -1):  # a parent's index is below its children's
        clade[(k - 1) // BRANCHING] += clade[k]
    unclassified = 1000 * (seed + 1)
    total = unclassified + clade[0]

    def line(pct_of: int, cl: int, di: int, rank: str, taxid: int, indent: int, name: str) -> str:
        return f"{100.0 * pct_of / total:.2f}\t{cl}\t{di}\t{rank}\t{taxid}\t{'  ' * indent}{name}\n"

    out = [line(unclassified, unclassified, unclassified, "U", 0, 0, "unclassified")]
    stack = [(0, 0)]
    while stack:  # depth first, children in index order
        k, depth = stack.pop()
        out.append(line(clade[k], clade[k], direct[k], RANKS[depth], k + 1, depth,
                        "root" if k == 0 else f"taxon {k + 1}"))
        first = BRANCHING * k + 1
        stack.extend((c, depth + 1) for c in reversed(range(first, min(first + BRANCHING, n))))
    return "".join(out), total, unclassified


def summary(values: list[float], scale: float = 1.0, unit: str = "") -> str:
    v = [x * scale for x in values]
    return (f"median {statistics.median(v):.3g}{unit} (range {min(v):.3g}-{max(v):.3g}{unit}, n={len(v)}; "
            f"in run order {', '.join(f'{x:.3g}' for x in v)})")


def write_chart(files: list[Path], out: Path) -> dict:
    if out.exists():
        out.unlink()
    env = dict(os.environ, PYTHONPATH=str(SRC))
    args = ["chart", "--format", "kraken2", "-o", str(out), *map(str, files)]
    t = time.perf_counter()
    proc = subprocess.run([sys.executable, "-c", CHILD, *args], env=env, capture_output=True, text=True)
    wall = time.perf_counter() - t
    if proc.returncode != 0:
        sys.exit(f"writer failed ({proc.returncode}):\n{proc.stderr}")
    result = json.loads(proc.stdout)
    lines = proc.stderr.splitlines()
    # check's line for each file must say ok with no errors or warnings.
    if result["status"] != 0 or len(lines) != len(files) or not all(
            ": ok;" in s and s.endswith("errors=0 warnings=0") for s in lines):
        sys.exit(f"unexpected writer result {result} / {proc.stderr}")
    result["wall"] = wall
    return result


def measure_writer(name: str, files: list[Path], out: Path, runs: int) -> None:
    results = [write_chart(files, out) for _ in range(runs)]
    print(f"[{name}] html size: {out.stat().st_size} bytes ({out.stat().st_size / 2**20:.1f} MiB)")
    print(f"[{name}] write, main(): {summary([r['seconds'] for r in results], 1, ' s')}")
    print(f"[{name}] write, whole process: {summary([r['wall'] for r in results], 1, ' s')}")
    print(f"[{name}] writer peak memory ({results[0]['measure']}): "
          f"{summary([r['peak_bytes'] for r in results], 2**-20, ' MiB')}")


CLICK = """async ([selector, line]) => {
  const el = line === null ? document.querySelector(selector)
    : document.querySelector(`#icicle g[data-line="${line}"][data-kind="taxon"]`);
  if (!el) return null;
  const t = performance.now();
  el.dispatchEvent(new MouseEvent("click", {bubbles: true}));
  await new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));
  return performance.now() - t;
}"""


def measure_page(name: str, out: Path, totals: list[tuple[int, int]], runs: int) -> None:
    from importlib.metadata import version

    from playwright.sync_api import sync_playwright

    first, zoom, cross = [], [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        print(f"[{name}] playwright {version('playwright')}, chromium {browser.version}")
        for _ in range(runs):
            page = browser.new_page()
            errors = []
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.on("pageerror", lambda e: errors.append(str(e)))
            t = time.perf_counter()
            page.goto(out.as_uri(), timeout=600_000)
            # A function, not an expression: an expression re-polled by Playwright needs eval,
            # which the page's CSP refuses.
            page.wait_for_function("() => document.querySelector('#icicle g[data-kind=\"taxon\"]') !== null",
                                   timeout=600_000)
            first.append(time.perf_counter() - t)
            shown = (int(page.locator("#total").get_attribute("data-value")),
                     int(page.locator("#unclassified").get_attribute("data-value")))
            if shown != totals[0]:
                sys.exit(f"page shows total, unclassified {shown}, expected {totals[0]}")
            # Line 3 is the root's first child (line 1 unclassified, line 2 root).
            ms = page.evaluate(CLICK, [None, 3])
            if ms is None or page.evaluate("App.state().focusLine") != 3:
                sys.exit("zoom did not focus line 3")
            zoom.append(ms / 1000)
            if len(totals) > 1:
                ms = page.evaluate(CLICK, ["#tab-cross", None])
                heads = page.evaluate("""() => Array.from(document.querySelectorAll(
                    '#cross thead [data-total]'), e => Number(e.dataset.value))""")
                rows = page.locator("#cross tbody tr[data-taxid]").count()
                if ms is None or heads != [t for t, _ in totals] or rows == 0:
                    sys.exit(f"cross tab: totals {heads[:3]}..., {rows} rows drawn")
                cross.append(ms / 1000)
            if errors:
                sys.exit(f"page errors: {errors}")
            page.close()
        browser.close()
    print(f"[{name}] first chart (page load with first render, plus one driver round trip): "
          f"{summary(first, 1, ' s')}")
    print(f"[{name}] zoom: {summary(zoom, 1000, ' ms')}")
    if cross:
        print(f"[{name}] cross tab: {summary(cross, 1000, ' ms')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--case", choices=["single", "multi", "all"], default="all")
    parser.add_argument("--writer-only", action="store_true", help="skip the browser measures")
    args = parser.parse_args()
    print(f"python {platform.python_version()} on {platform.platform()}; machine {platform.machine()}")
    cases = {"single": (1, 100_000), "multi": (50, 5_000)}
    work = Path(tempfile.mkdtemp(prefix="measure_chart_"))
    try:
        for name, (samples, rows) in cases.items():
            if args.case not in (name, "all"):
                continue
            files, totals = [], []
            for s in range(samples):
                text, total, unclassified = report(rows, s)
                assert text.count("\n") == rows
                f = work / f"{name}{s:02d}.kreport"
                f.write_text(text, encoding="utf-8", newline="\n")
                files.append(f)
                totals.append((total, unclassified))
            print(f"[{name}] {samples} sample(s) x {rows} rows; "
                  f"input {sum(f.stat().st_size for f in files)} bytes")
            out = work / f"{name}.html"
            measure_writer(name, files, out, args.runs)
            if not args.writer_only:
                measure_page(name, out, totals, args.runs)
    finally:
        shutil.rmtree(work)


if __name__ == "__main__":
    main()
