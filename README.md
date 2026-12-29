# taxachitra

Check taxonomic profiler reports against their own numbers, and draw them as one interactive HTML chart that opens without a network connection.

Version 0.1.4, alpha: the interface may still change before 1.0 (see [Public interface](#public-interface)). Published on PyPI (`pip install taxachitra`); not on Bioconda. Licence: BSD 3-Clause ([LICENSE](LICENSE)). Changes: [CHANGELOG.md](CHANGELOG.md).

## What works

Two commands, for Kraken2 reports (six columns, from `--report`; or eight, from `--report-minimizer-data`, whose two minimizer columns are checked to be whole numbers but not shown), Kraken-style reports written by Bracken and by Centrifuge's `centrifuge-kreport`, and MetaPhlAn profiles (relative abundance; see [MetaPhlAn profiles](#metaphlan-profiles)).

`check`, for every report:

- counts each line as used, blank or rejected, and says why a line was rejected;
- reads numbers only as Kraken2 and Bracken write them: a count, taxid or percentage in any other form (`+5`, `1_000`, `nan`) rejects its row instead of being converted, and so does a count or taxid above 2^63 - 1 or a percentage too large to read;
- builds the taxonomy tree from the indentation, keyed by taxid. When a row is rejected, every row beneath it is rejected too (`parent_rejected`, naming the rejected line) rather than attached elsewhere, and the row above it is not checked against its children; this holds for a row rejected because it is not valid UTF-8, whose indentation can still be read. A row rejected for its field count has no known indentation, so the rows after it are read as usual. A row indented by an odd number of spaces (`odd_indent`) could be at either of two depths: neither possible parent is checked against its children, no later row is attached beneath either depth to a row before it, and the rows after it are otherwise read as usual;
- verifies that each clade count equals its direct count plus its children's clade counts;
- warns when a percentage disagrees with its counts.

`chart` runs the same check on every report and, if no report has an error, writes all of them as one self-contained HTML file (see [The chart page](#the-chart-page)).

No count is changed or filled in.

## Install and run

Python 3.12 or later; no other package is needed. Install the `taxachitra` command from PyPI:

```bash
python3 -m pip install taxachitra
```

or the latest version from this repository:

```bash
python3 -m pip install "git+https://github.com/dpatel511/taxachitra"
```

Then, from a clone of the repository (for its test reports):

```bash
taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
taxachitra chart --format kraken2 -o basic.html tests/data/synthetic_basic.kreport
```

Without installing, the same commands run from the repository root as `PYTHONPATH=src python3 -m taxachitra ...`. In PowerShell:

```powershell
$env:PYTHONPATH='src'; py -3 -m taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
```

Each command prints, on stderr:

```text
tests/data/synthetic_basic.kreport: ok; lines total=10 used=10 blank=0 rejected=0; total=1000 unclassified=200; errors=0 warnings=0
```

`chart` then writes `basic.html`; open it in a browser.

## Options

```
taxachitra check --format {kraken2,bracken,centrifuge,metaphlan} [--json PATH|-] [--quiet] FILE...
taxachitra chart --format {kraken2,bracken,centrifuge,metaphlan} -o PATH|- [--names A,B,...] [--json PATH|-] [--quiet] FILE...
```

| Option | Meaning |
|---|---|
| `--format` | Required. Applies to every file in the run. |
| `--json PATH` | Write a JSON summary (`format_version` 2) to a new or regular file in an existing directory, or to stdout with `-`. Every entry states its unit and counts header lines; MetaPhlAn totals, unclassified values and differences are exact decimal strings. `chart` writes the summary `check` writes; a report with a count, a taxid or a total above 2^53 - 1, which the chart cannot hold exactly, is listed there with the error `count_too_large`. |
| `--quiet` | Print errors, plus one warning count line for each file with warnings. |
| `-o PATH` | `chart` only, required. Write the HTML to a new or regular file in an existing directory, or to stdout with `-`. It must not be an input or the `--json` file, and `-o -` cannot be combined with `--json -`. The file is complete or untouched. On Windows, two spellings that differ only in letter case are found before anything is written. Where two spellings name the same new file only on this file system (a trailing dot on Windows; letter case on a case-insensitive file system elsewhere, such as macOS's default, not tested), `chart` finds it after writing the chart: it keeps the chart, writes no JSON and exits 2. |
| `--names A,B,...` | `chart` only. Sample names, one per file, separated by commas (so a name cannot contain a comma). By default the file name without its directory; two samples with the same name are a usage error, so the same file twice needs `--names`. So are two names that differ only by a tab, carriage return or line feed in place of a space, because the cross-sample TSV writes those characters as spaces. |

| Exit status | Meaning |
|---|---|
| 0 | No errors; warnings are allowed |
| 1 | Invalid input; `chart` writes no HTML |
| 2 | Usage error, such as an empty `-o` or `--json` or one in a directory that does not exist; found before any report is read, except `-o` and `--json` found to be one file after the chart is written (above) |
| 3 | Runtime failure, such as a file that cannot be read or written, including stdout; `chart` writes no HTML for an unreadable input |

The same inputs, names and version give a byte-identical HTML file; it holds no timestamp.

### Bracken reports

A report written by Bracken need not add up: in the sample report shipped with Bracken, some clade counts are larger than direct plus children. With `--format bracken` such a mismatch is a warning that states the difference, and `chart` draws it (below). With `--format kraken2` it is an error. The format is never guessed.

### Centrifuge reports

`--format centrifuge` reads the Kraken-style report written by Centrifuge's `centrifuge-kreport` ([docs/centrifuge-design.md](docs/centrifuge-design.md)). It has the same six columns as a Kraken2 report, but its rank codes are those of Kraken 1: `U`, `D`, `K`, `P`, `C`, `O`, `F`, `G`, `S`, and `-` for every other rank, root included. Counts are reads; a mate pair is one Centrifuge record, so it counts once. Every row must add up, as for Kraken2: `centrifuge-kreport` guarantees this by default, but with `--no-lca` it splits a read between its matches and prints the parts truncated to whole numbers, so such a report is usually refused. `R` and numbered rank codes are refused under `centrifuge`, and `-` is refused under `kraken2` and `bracken`, with a message naming `--format centrifuge`. The "main ranks only" switch hides `-` rows below the top level.

### MetaPhlAn profiles

`--format metaphlan` reads MetaPhlAn's default table (`#clade_name`, `NCBI_tax_id`, `relative_abundance`, optionally `additional_species`). Its values are relative abundances (%), not counts, and a parent row already includes the rows beneath it. Values are kept exactly as written: nothing is rounded, summed into a row or renormalised.

- A group that has rows beneath it but no row of its own is drawn as a dashed box labelled "no row in this file", with no value, and counted as a warning.
- A row that differs from the rows beneath it by no more than rounding to the file's decimal places can explain is counted, not marked; a larger difference is a warning that states it, and the chart marks it.
- A row with nothing beneath it above the deepest rank in the file, and top-level rows that do not sum to 100, are warnings.
- Rows are identified, and samples joined, by the full clade name: taxids are blank in many MetaPhlAn rows.
- The header shows the database line, the reads processed and the sample line as written in the file.

Refused: MetaPhlAn's read-statistics table (`estimated_number_of_reads_from_the_clade`) and files without the `#clade_name` column line. A file that starts with a byte order mark is an error (`byte_order_mark`), reported once on line 1; the rest of the file is still checked as if the mark were absent. A profile with both an `UNKNOWN` and an `UNCLASSIFIED` row is an error (`duplicate_unclassified`, naming both lines).

## Public interface

These are what scripts and pipelines may rely on. Before 1.0 any of them may change; every change is listed in [CHANGELOG.md](CHANGELOG.md).

- The subcommands `check` and `chart`, and the options listed under [Options](#options).
- Exit statuses: 0 ok, 1 invalid input, 2 usage error, 3 runtime failure.
- Results on stdout only where asked (`-o -`, `--json -`); diagnostics, warnings and the per-file line accounting on stderr.
- The `--json` summary, versioned by its `format_version` (now 2), and its problem codes (below).
- `taxachitra --version` prints `taxachitra X.Y.Z`.
- The page is one HTML file with no outside reference, and the same inputs, names and version give a byte-identical file.

### Problem codes

"Kraken-style" is `kraken2`, `bracken` and `centrifuge`. An error makes the file invalid (exit status 1), except `unreadable`, a runtime failure (exit status 3); with any error, `chart` writes no HTML. A warning changes neither. With several files, the exit status is the highest of theirs.

| Code | Severity | Formats | Meaning |
|---|---|---|---|
| `unreadable` | error | all | The file cannot be read (exit status 3). |
| `count_too_large` | error | all, `chart` only | A count, a taxid or the total is above 2^53 - 1, which the page cannot hold exactly. |
| `empty_report` | error | all | No data rows. |
| `bad_encoding` | error | all | A line is not valid UTF-8; or the file starts with a UTF-16 byte order mark (one error for the file). |
| `field_count` | error | all | A row does not have the number of tab-separated fields expected. |
| `bad_number` | error | all | A count, taxid, percentage, minimizer count or relative abundance is not a number of the accepted form and size. |
| `unknown_rank` | error | Kraken-style | A rank code the format does not use. |
| `empty_name` | error | Kraken-style | The name field is empty. |
| `odd_indent` | error | Kraken-style | The name is indented by an odd number of spaces. |
| `indent_jump` | error | Kraken-style | A row is more than one level deeper than any row that could be its parent. |
| `parent_rejected` | error | Kraken-style | A row beneath a rejected row. |
| `duplicate_taxid` | error | Kraken-style | A taxid already seen on an earlier line. |
| `clade_mismatch` | error; warning for `bracken` and `metaphlan` | all | A row's value differs from its direct count plus the rows beneath it (MetaPhlAn: from the rows beneath it, by more than rounding); the difference is in `delta`. |
| `unexpected_top_level` | warning | Kraken-style | A top-level row is neither the unclassified row nor root. |
| `pct_mismatch` | warning | Kraken-style | The percentage column differs from the clade count over the total by more than its rounding. |
| `minimizer_columns` | warning | `kraken2`, `bracken` | The report has Kraken2's two minimizer columns, which are checked but not shown. |
| `byte_order_mark` | error | `metaphlan` | The file starts with a UTF-8 byte order mark. |
| `missing_header` | error | `metaphlan` | No `#clade_name` column line before the data. |
| `misplaced_header` | error | `metaphlan` | A `#` line after the first data line. |
| `unsupported_table` | error | `metaphlan` | The columns are not those of MetaPhlAn's default table. |
| `bad_clade_name` | error | `metaphlan` | A clade name is not a `\|`-joined path of `x__name` parts. |
| `bad_rank_order` | error | `metaphlan` | A clade name's levels are not in rank order, or there are too many. |
| `bad_taxid_path` | error | `metaphlan` | The taxid path does not match the clade name's levels, or an `UNKNOWN` or `UNCLASSIFIED` row's taxid is not `-1`. |
| `duplicate_clade` | error | `metaphlan` | A clade name already seen on an earlier line. |
| `duplicate_unclassified` | error | `metaphlan` | Both an `UNKNOWN` and an `UNCLASSIFIED` row. |
| `missing_row` | warning | `metaphlan` | A group with rows beneath it has no row of its own. |
| `no_rows_beneath` | warning | `metaphlan` | A row with nothing beneath it above the deepest rank in the file. |
| `total_not_100` | warning | `metaphlan` | The top-level rows do not sum to 100. |

## The chart page

One HTML file with every report row embedded and no external reference; a content security policy forbids network loading. It shows:

- a header per sample: total with its unit (Kraken2: fragments; Bracken: count, Bracken estimate; Centrifuge: reads, a mate pair counting once; MetaPhlAn: relative abundance, %), unclassified count and percentage (MetaPhlAn: the value in the file), the check result with its warnings, and, folded into the check result, the file's SHA-256, the tool version and (MetaPhlAn) the header lines read from the file;
- an icicle chart, all ranks shown, six to twelve columns on opening (below); click or Enter zooms, a breadcrumb returns, arrow keys move between boxes. Direct counts (not repeated for a row with nothing beneath it), boxes too thin to draw (merged as "k smaller taxa") and, for Bracken, "unaccounted" counts and "children exceed this clade" marks (worded "direct + children exceed" when the row's direct count is part of the excess) are drawn and labelled where they fit;
- rows with the same value, each the only row beneath the one before and holding nothing of its own, drawn as one box with their names joined by "›" (every row stays in the table, and the tooltip and details give each row's value), so a column holds the next split; the chart opens with enough columns (6 to 12) to reach the first real split of its largest lineage ([docs/chain-design.md](docs/chain-design.md));
- above the chart, any top-level row drawn too thin to read (for example root beside 99% unclassified reads) is named with its count and a Show button that zooms to it, and the exported figure's caption names it too; where there are more than ten, the ten largest are named and the rest counted; the chart itself stays to scale;
- a "main ranks only" switch that states how many rows it hides and shows their counts in the nearest shown ancestor;
- details of the selected row: lineage, rank code, taxid, report line, clade and direct counts, percentage of total and of the report's parent row, and its warnings (MetaPhlAn: the clade name, the relative abundance as written and its share of the nearest ancestor that has a row, in place of the counts and percentages);
- a table of every row of the current sample, sortable and searchable (part of a name, or of the full clade name for MetaPhlAn, ignoring case, or an exact taxid); search also marks matches in the chart and states how many matching rows have a box there (each row in a box of rows with the same value counts) and how many are in the table only;
- with more than one sample, a cross-sample table. Kraken2, Bracken and Centrifuge: one row per taxid, clade count and percentage per sample, direct counts on request; a taxid missing from a report is "not listed", never 0, and a taxid whose name, rank or lineage differs between samples is flagged with each variant shown. MetaPhlAn: one row per clade name, with the relative abundance as written per sample; a clade missing from a file is "not listed", never 0, a group with rows beneath it but no row of its own is "no row in this file", and a clade whose taxid differs between samples is flagged with each variant shown;
- export: SVG and PNG of the chart with a caption, TSV of the current sample and of the cross-sample table (`NA` where a sample does not list the taxid or, for MetaPhlAn, has no row for the clade name). Every TSV ends with a `unit` column holding the unit shown in the page header (for example `fragments`), the same on every row. A name or sample name that starts with `=`, `+`, `-` or `@` is written with a `'` before it, so that a spreadsheet reads it as text, not as a formula.

For Kraken2, Bracken and Centrifuge, percentages are computed from the counts (clade count over the sum of the top-level rows), not copied from the report's rounded column. MetaPhlAn's relative abundances are shown as written in the file.

### What the chart cannot show, and what has not been checked

- It carries no evidence that a hit is real. A six-column report holds no coverage or k-mer data, and no database or run parameters, so the page cannot show them.
- Samples are joined by taxid (MetaPhlAn: by clade name). Reports made with different databases or taxonomies may use the same taxid for different taxa.
- In the cross-sample table (not for MetaPhlAn), a renamed ancestor flags every descendant, because a lineage is compared by its ancestors' names.
- The colour of a taxon follows its phylum in that sample's own report, or, where it has no phylum above it (often in virus-only reports), its class, then its order; so it can differ between samples. Six colours are shared among all of them, so two lineages can have the same colour.
- The Bracken unit, shown as "count (Bracken estimate)" in the page and the TSVs, has not been verified.
- Taxon names in both TSVs, and sample names in the cross-sample TSV's head, are written unquoted and unchanged, except that a tab, carriage return or line feed becomes a space, that one starting with `=`, `+`, `-` or `@` gets a `'` before it (above), and that in the cross-sample TSV the differing names of a flagged taxid are joined with "; ". Read the files with quoting turned off (pandas `quoting=3`, R `quote=""`).
- Label widths are measured in the page's font. A name that does not fit a box is shortened with "…"; a line with a number (a count and percentage, a remainder or merged-block label, a mismatch) is shown whole or left out. The full number of any box is in its tooltip; a row's counts are also in the details and the table; the sums of merged blocks are only in the tooltip.
- The exported SVG fixes the length of each text line. A viewer that ignores that length and uses a wider font may clip the text, including a count, with no mark that it was cut.
- MetaPhlAn values are relative abundances. The page shows no read counts for them, and a profile from one database version may name clades differently from another, so the cross-sample table may not join them.
- Tested on four real MetaPhlAn profiles (databases `mpa_v31_CHOCOPhlAn_201901` and `mpa_vOct22_CHOCOPhlAnSGB_202212`; [docs/research.md](docs/research.md), section 11). Not checked: output of other MetaPhlAn 4 releases, values written in exponent form or with 6 or 7 decimal places, the `UNCLASSIFIED` row in a real file.
- Compared with Krona on the four MetaPhlAn profiles ([docs/research.md](docs/research.md), section 11): with MetaPhlAn's own converter, Krona's chart puts each species at the top level under its taxid, and leaves out the unclassified row, the `t__` rows and groups with no species beneath them. On these small files Krona's path wrote and opened faster; taxachitra's files were smaller.
- The page is tested with Playwright 1.65.2's own headless builds of Chromium 159, Firefox 159.0 and WebKit 27.2, on Windows and Linux. These are not the released browsers; Safari, other WebKit browsers on macOS and mobile browsers have not been tested.
- The largest inputs tested are those under [Measurements](#measurements), all synthetic: 1 sample of 1,000,000 rows, 50 samples of 20,000 rows and 200 samples of 5,000 rows. Real reports, all small, charted and compared row by row with the file: 9 Kraken2 reports, 3 Bracken reports and 6 Centrifuge-format reports; others were refused as expected ([docs/research.md](docs/research.md), section 11).

## Measurements

Compared with the nf-core/taxprofiler chart path (KrakenTools 1.2.1 `kreport2krona.py`, then Krona 2.8.1 `ktImportText`) on 13 reports, 2026-12-02 ([docs/research.md](docs/research.md), section 11): for the 6 Kraken2, 2 Centrifuge and 2 synthetic reports both give the report's own total; for 3 Bracken reports the Krona chart lost 176, 45 and all 44,576 reads, because only direct counts reach it, while taxachitra shows each report's totals and states each difference as a warning.

Writing large inputs, measured 2026-12-16 with [docs/audits/measure_many_samples.py](docs/audits/measure_many_samples.py) on synthetic Kraken2 reports of the shape described below, the same taxids in every sample. Before: `main` at `f48f3dd` (0.1.2); after: the same with one pattern search per line for bytes that are not valid UTF-8 (issue #40). Each run was pinned to one performance core at high priority, before and after alternating, 3 rounds; the time is inside `main()`, as the median with the range. Unpinned, one run of the same input took between 14 and 34 s. Same machine as below, Python 3.13.14. Before and after wrote byte-identical charts.

```powershell
cmd /c 'start "" /b /wait /high /affinity 3 .venv\Scripts\python.exe docs\audits\measure_many_samples.py WORK --src SRC --runs 1'
```

| Input | Input size | HTML file | Writing, before | Writing, after | Writer peak working set |
|---|---|---|---|---|---|
| 1 sample x 200,000 rows | 9.4 MiB | 9.3 MiB | 2.81 s (2.47-2.99) | 1.93 s (1.81-1.97) | 183 MiB |
| 1 sample x 1,000,000 rows | 50.1 MiB | 48.3 MiB | 14.97 s (13.23-17.06) | 11.24 s (9.55-12.62) | 830-831 MiB |
| 50 samples x 20,000 rows | 41.5 MiB | 41.9 MiB | 13.57 s (13.24-17.88) | 10.37 s (9.60-11.32) | 759-772 MiB |
| 200 samples x 5,000 rows | 38.8 MiB | 39.4 MiB | 14.27 s (12.38-14.43) | 11.31 s (10.80-12.01) | 750-767 MiB |

The writing time follows the total number of rows, not the number of samples: 1,000,000 rows take about the same time as one sample, 50 or 200. Peak memory also follows the rows (about 75 to 92 MiB per 100,000 rows) and did not change.

Measured 2026-11-28 at commit `b89570d` with `tests/measure_chart.py` on synthetic Kraken2 reports (a complete tree with branching 5; the script's docstring gives the shape and what each timing includes). The 50-sample input lists the same 5,000 taxids, with the same names, in every sample, so no taxid is flagged; only the counts differ. Each value is the median of 5 runs, with the range. One machine: Intel Core i5-13500H (12 cores, 16 threads), 15.7 GiB RAM, SSD, Windows 11 (10.0.26200), Python 3.13.14, Playwright 1.65.2, Chromium headless shell 159.0.8154.6.

```powershell
.venv\Scripts\python.exe tests\measure_chart.py
```

| | 1 sample x 100,000 rows | 50 samples x 5,000 rows |
|---|---|---|
| Input | 4,640,853 bytes (4.4 MiB) | 10,163,141 bytes (9.7 MiB) |
| HTML file | 4,657,422 bytes (4.4 MiB) | 10,393,674 bytes (9.9 MiB) |
| Writing, inside `main()` | 0.903 s (0.866-1.05) | 2.12 s (2.02-4.66) |
| Writing, whole process, including Python start-up | 1.18 s (1.13-1.32) | 2.50 s (2.37-5.29) |
| Writer peak working set | 100 MiB (97.3-100) | 201 MiB (200-203) |
| First chart in Chromium (page load, which includes the first render, plus one driver round trip) | 0.293 s (0.256-1.22) | 0.326 s (0.285-1.29) |
| Zoom | 29.1 ms (28.2-31.8) | 27.7 ms (22.1-33.6) |
| Opening the cross-sample tab | - | 220 ms (209-228) |

Zoom and the cross-sample tab are timed until the next frame after the click. The first run was the slowest for the first chart (1.22 s and 1.29 s) and for both writes (1.05 s and 4.66 s inside `main()`); later runs were close to the median. The same script with `--writer-only` under WSL 2 (Ubuntu 24.04.1, Python 3.12.3) on the same machine, at the same commit, gave medians of 0.758 s inside `main()` and a peak of 94.2 MiB (VmHWM, the process's own peak resident set) for one sample, 2.20 s and 198 MiB for 50 samples; the browser was not measured there. These numbers say nothing about other machines or browsers.

## Not supported

`--use-mpa-style` reports, Bracken's `.bracken` table, MetaPhlAn's read-statistics table and MetaPhlAn 2 output, other profilers, standard input and compressed files. Each report is held in memory.

## Testing

Tested with Python 3.13 on Windows and Python 3.12 on Linux (WSL 2), where the browser tests were not run. CI runs the whole suite, browser tests included, on Linux and Windows. The automated tests use synthetic data. Two real Kraken2 v2.0.8_beta reports and Bracken's sample report were also run by hand; see section 11 of [docs/research.md](docs/research.md).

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

The browser tests run in Chromium unless `TAXACHITRA_BROWSERS` names others (`chromium`, `firefox`, `webkit`, comma-separated). For Playwright 1.65.2 on Windows, Firefox was a download of 132 MB and WebKit 65 MB:

```bash
python3 -m playwright install firefox webkit
TAXACHITRA_BROWSERS=firefox,webkit python3 -m pytest tests/browser
```

## Background

[Krona](https://github.com/marbl/Krona) (Ondov, Bergman and Phillippy, *BMC Bioinformatics* 12:385, 2011) draws interactive hierarchical charts of such data. taxachitra is an independent project, not affiliated with Krona.

- [Research notes](docs/research.md)
- [Design of `check`](docs/cli-check-design.md)
- [Design of `chart`](docs/chart-design.md)
- [Design of MetaPhlAn input](docs/metaphlan-design.md)
