r"""Measure `taxachitra chart` on one large report and on many samples (issue #40).

Usage, from the repository root:

    .venv/Scripts/python.exe docs/audits/measure_many_samples.py WORK [--src SRC] [--runs N] [--cases C ...]

WORK   Directory for the synthetic reports (reused when present) and the charts.
--src  The taxachitra source directory to measure (default: this checkout's src), so that two
       checkouts can be compared on the same inputs.
--runs Runs per case (default 3); the median and range are printed.
--cases One or more of SAMPLESxROWS (default: 1x200000 1x1000000 50x20000 200x5000).

The reports are the synthetic Kraken2 reports of tests/measure_chart.py (a complete tree with
branching 5, the same taxids in every sample, no problem for `check`), and each run is a child
process timed and measured as there: `main()` wall time inside the child, and the child's peak
memory (Windows: peak working set; Linux: VmHWM). Each case also prints the size and SHA-256 of
the chart, which must be the same for two checkouts of the same version that are meant to write
the same page.

On a laptop with performance and efficiency cores, wall times can vary twofold between runs.
Pin the run to one performance core at high priority, and alternate the two checkouts with
--runs 1 rather than running all of one first. From PowerShell on Windows:

    cmd /c 'start "" /b /wait /high /affinity 3 .venv\Scripts\python.exe docs\audits\measure_many_samples.py WORK --src SRC --runs 1'
"""
import argparse
import hashlib
import os
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
import measure_chart  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("work", type=Path)
    parser.add_argument("--src", type=Path, default=measure_chart.SRC)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cases", nargs="+", default=["1x200000", "1x1000000", "50x20000", "200x5000"])
    args = parser.parse_args()
    measure_chart.SRC = args.src.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    imported = subprocess.run([sys.executable, "-c", "import taxachitra; print(taxachitra.__file__)"],
                              env=dict(os.environ, PYTHONPATH=str(measure_chart.SRC)),
                              capture_output=True, text=True, check=True).stdout.strip()
    print(f"taxachitra imported from {imported}; Python {sys.version.split()[0]}; runs {args.runs}")
    for case in args.cases:
        samples, rows = map(int, case.split("x"))
        files = []
        for i in range(samples):
            f = args.work / f"{case}_{i:03d}.kreport"
            if not f.exists():
                f.write_text(measure_chart.report(rows, i)[0], encoding="utf-8", newline="\n")
            files.append(f)
        out = args.work / f"chart_{case}.html"
        results = [measure_chart.write_chart(files, out) for _ in range(args.runs)]
        seconds = [r["seconds"] for r in results]
        peak = [r["peak_bytes"] / 2**20 for r in results]
        data = out.read_bytes()
        print(f"{case:>10s}: main() {statistics.median(seconds):.2f} s ({min(seconds):.2f}-{max(seconds):.2f}), "
              f"peak {statistics.median(peak):.0f} MiB ({min(peak):.0f}-{max(peak):.0f}) {results[0]['measure']}, "
              f"chart {len(data)} bytes sha256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
