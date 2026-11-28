# taxachitra

Check taxonomic profiler reports against their own numbers, and draw them as one interactive HTML chart that opens without a network connection.

Early and unreleased (version 0.0.0): not on PyPI or Bioconda. No licence has been chosen, so no permission to reuse the code is granted yet.

## What works

Two commands, for Kraken2 reports (six columns, from `--report`) and Kraken-style reports written by Bracken.

`check`, for every report:

- counts each line as used, blank or rejected, and says why a line was rejected;
- builds the taxonomy tree from the indentation, keyed by taxid;
- verifies that each clade count equals its direct count plus its children's clade counts;
- warns when a percentage disagrees with its counts.

`chart` runs the same check on every report and, if no report has an error, writes all of them as one self-contained HTML file (see [The chart page](#the-chart-page)).

No count is changed or filled in.

## Run it

Nothing needs to be installed to run the commands: they use only the Python standard library. Run them from the repository root.

```bash
PYTHONPATH=src python3 -m taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
PYTHONPATH=src python3 -m taxachitra chart --format kraken2 -o basic.html tests/data/synthetic_basic.kreport
```

In PowerShell:

```powershell
$env:PYTHONPATH='src'; py -3 -m taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
$env:PYTHONPATH='src'; py -3 -m taxachitra chart --format kraken2 -o basic.html tests/data/synthetic_basic.kreport
```

Each command prints, on stderr:

```text
tests/data/synthetic_basic.kreport: ok; lines total=10 used=10 blank=0 rejected=0; total=1000 unclassified=200; errors=0 warnings=0
```

`chart` then writes `basic.html`; open it in a browser.

## Options

```
taxachitra check --format {kraken2,bracken} [--json PATH|-] [--quiet] FILE...
taxachitra chart --format {kraken2,bracken} -o PATH|- [--names A,B,...] [--json PATH|-] [--quiet] FILE...
```

| Option | Meaning |
|---|---|
| `--format` | Required. Applies to every file in the run. |
| `--json PATH` | Write a JSON summary (`format_version` 1) to a new or regular file, or to stdout with `-`. `chart` writes the summary `check` writes; a report with a count above 2^53 - 1, which the chart cannot hold exactly, is listed there with the error `count_too_large`. |
| `--quiet` | Print errors, plus one warning count line for each file with warnings. |
| `-o PATH` | `chart` only, required. Write the HTML to a new or regular file, or to stdout with `-`. It must not be an input or the `--json` file, and `-o -` cannot be combined with `--json -`. The file is complete or untouched. |
| `--names A,B,...` | `chart` only. Sample names, one per file, separated by commas (so a name cannot contain a comma). By default the file name without its directory; two samples with the same name are a usage error, so the same file twice needs `--names`. |

| Exit status | Meaning |
|---|---|
| 0 | No errors; warnings are allowed |
| 1 | Invalid input; `chart` writes no HTML |
| 2 | Usage error |
| 3 | Runtime failure, such as a file that cannot be read or written; `chart` writes no HTML for an unreadable input |

The same inputs, names and version give a byte-identical HTML file; it holds no timestamp.

### Bracken reports

A report written by Bracken need not add up: in the sample report shipped with Bracken, some clade counts are larger than direct plus children. With `--format bracken` such a mismatch is a warning that states the difference, and `chart` draws it (below). With `--format kraken2` it is an error. The format is never guessed.

## The chart page

One HTML file with every report row embedded and no external reference; a content security policy forbids network loading. It shows:

- a header per sample: total with its unit (Kraken2: fragments; Bracken: count, Bracken estimate), unclassified count and percentage, the check result with its warnings, the file's SHA-256 and the tool version;
- an icicle chart, all ranks shown, six columns by default; click or Enter zooms, a breadcrumb returns, arrow keys move between boxes. Direct counts, boxes too thin to draw (merged as "k smaller taxa") and, for Bracken, "unaccounted" counts and "children exceed this clade" marks are drawn and labelled where they fit;
- a "main ranks only" switch that states how many rows it hides and shows their counts in the nearest shown ancestor;
- details of the selected row: lineage, rank code, taxid, report line, clade and direct counts, percentage of total and of the report's parent row, and its warnings;
- a table of every row of the current sample, sortable and searchable (part of a name, ignoring case, or an exact taxid); search also marks matches in the chart;
- with more than one sample, a cross-sample table: one row per taxid, clade count and percentage per sample, direct counts on request. A taxid missing from a report is "not listed", never 0; a taxid whose name, rank or lineage differs between samples is flagged with each variant shown;
- export: SVG and PNG of the chart with a caption, TSV of the current sample and of the cross-sample table (`NA` where a taxid is not listed).

Percentages are computed from the counts (clade count over the sum of the top-level rows), not copied from the report's rounded column.

### What the chart cannot show, and what has not been checked

- It carries no evidence that a hit is real. A six-column report holds no coverage or k-mer data, and no database or run parameters, so the page cannot show them.
- Samples are joined by taxid. Reports made with different databases or taxonomies may use the same taxid for different taxa.
- In the cross-sample table, a renamed ancestor flags every descendant, because a lineage is compared by its ancestors' names.
- The colour of a taxon follows its phylum in that sample's own report, so it can differ between samples; six colours are shared among all phyla, so two phyla can have the same colour.
- The sample TSV does not state the unit of its counts.
- Text that does not fit a box is shortened with "…" or left out; a narrow box can show a count cut short. The full numbers are in the box's tooltip, the details and the table.
- The exported SVG fixes the length of each text line. A viewer that ignores that length and uses a wider font may clip the text.
- Only headless Chromium has been tested.
- The largest inputs tested are those under [Measurements](#measurements): 1 sample of 100,000 rows and 50 samples of 5,000 rows, synthetic. Real reports tested: Bracken's sample report and two Kraken2 v2.0.8_beta reports ([docs/research.md](docs/research.md), section 11).

## Measurements

Measured 2026-11-28 with `tests/measure_chart.py` on synthetic Kraken2 reports (a complete tree with branching 5; the script's docstring gives the shape and what each timing includes). Each value is the median of 5 runs, with the range. One machine: Intel Core i5-13500H (12 cores, 16 threads), 15.7 GiB RAM, SSD, Windows 11 (10.0.26200), Python 3.13.14, Playwright 1.65.2, Chromium headless shell 159.0.8154.6.

```powershell
.venv\Scripts\python.exe tests\measure_chart.py
```

| | 1 sample x 100,000 rows | 50 samples x 5,000 rows |
|---|---|---|
| Input | 4.6 MB | 10.2 MB |
| HTML file | 4,654,622 bytes (4.4 MiB) | 10,390,874 bytes (9.9 MiB) |
| Writing, inside `main()` | 0.991 s (0.926-1.04) | 2.22 s (1.96-4.67) |
| Writing, whole process, including Python start-up | 1.29 s (1.21-1.32) | 2.68 s (2.33-5.34) |
| Writer peak working set | 99.3 MiB (96.9-100) | 201 MiB (199-202) |
| First chart in Chromium (until the first box exists) | 0.267 s (0.218-1.24) | 0.287 s (0.253-1.43) |
| Zoom | 27.5 ms (24.6-29.5) | 27.3 ms (21.2-32.4) |
| Opening the cross-sample tab | - | 222 ms (194-231) |

Zoom and the cross-sample tab are timed until the next frame after the click. The first run was the slowest for the first chart (1.24 s and 1.43 s) and for the 50-sample write; later runs were close to the median. The same script with `--writer-only` under WSL 2 (Ubuntu 24.04.1, Python 3.12.3) on the same machine gave medians of 0.803 s inside `main()` and 94.2 MiB (`ru_maxrss`) for one sample, 1.95 s and 198 MiB for 50 samples. These numbers say nothing about other machines or browsers.

## Not supported

Eight-column `--report-minimizer-data` reports, `--use-mpa-style` reports, Bracken's `.bracken` table, other profilers, standard input and compressed files. Each report is held in memory.

## Testing

Tested with Python 3.13 on Windows and Python 3.12 on Linux. The automated tests use synthetic data. Two real Kraken2 v2.0.8_beta reports and Bracken's sample report were also run by hand; see section 11 of [docs/research.md](docs/research.md).

```bash
python3 -m pip install pytest
python3 -m pytest
```

The browser tests in `tests/browser` need Playwright and its headless Chromium; without Playwright they are skipped. They are development-only dependencies, pinned in `requirements-dev.txt`:

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m playwright install --only-shell chromium
python3 -m pytest
```

For Playwright 1.65.2 on Windows, the headless shell was a download of about 130 MB.

## Background

[Krona](https://github.com/marbl/Krona) (Ondov, Bergman and Phillippy, *BMC Bioinformatics* 12:385, 2011) draws interactive hierarchical charts of such data. taxachitra is an independent project, not affiliated with Krona.

- [Research notes](docs/research.md)
- [Design of `check`](docs/cli-check-design.md)
- [Design of `chart`](docs/chart-design.md)
