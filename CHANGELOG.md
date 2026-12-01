# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/); before 1.0 the interface listed under "Public interface" in the README may change in any minor release, and every such change is listed below.

## 0.1.1 (2026-12-02)

Fixes from a review of 0.1.0 that ran every command and page state against real and adversarial reports.

### Fixed

- `chart`: when `-o` and `--json` were two spellings of one new file (a case difference on a case-insensitive file system, or a trailing dot on Windows), the JSON summary silently replaced the chart and the exit status was 0. The JSON is now not written, and the exit status is 2.
- A failed write to standard output (`--json -` into a full disk or a closed pipe) exited with status 120 instead of 3.
- Kraken2, Bracken, Centrifuge: rows beneath a row rejected as `bad_encoding`, or beneath a row indented by an odd number of spaces, could still be attached to an earlier row, so correct rows got false `clade_mismatch` errors. A rejected row that is too deep no longer leaves the deepest row checked against an incomplete set of children.
- A count or taxid of thousands of digits no longer gives Python's own error text, and a percentage too large to read is rejected.
- MetaPhlAn: a file starting with a byte order mark was reported as missing its column line; a profile with both `UNKNOWN` and `UNCLASSIFIED` rows was accepted and only one of them was shown as unclassified.
- Chart page: a MetaPhlAn row could be drawn in one box with its only child although their values differ by rounding, so its own value appeared nowhere. Runs are now merged only when values are equal, and the tooltip and details give every merged row's value.
- Chart page: a top-level row that starts a merged run was called "too thin to see" in the page and in the figure caption; the caption's "Selected" line named the run's last row instead of the selected one; the search status undercounted rows inside merged boxes; the cross-sample search missed a MetaPhlAn taxid listed only by a later sample; two samples whose names make the same safe file name got the same export file name.

### Changed

- New problem codes: `byte_order_mark` and `duplicate_unclassified` (MetaPhlAn, errors).
- A taxid above 2^63 − 1 is rejected as `bad_number`, like a count.
- An empty `-o` or `--json` path, or one in a directory that does not exist, is a usage error (status 2) found before any report is read; it was status 3 after reading them.
- The search status says "have a box" instead of "have a box of their own".

## 0.1.0 (2026-12-01)

First release.

### Commands

- `check`: reads reports and checks them against their own numbers. Every line is counted as used, blank or rejected, with the reason; clade counts are reconciled with their direct counts and children; numbers are read only as the profilers write them. Optional `--json` summary (`format_version` 2). Exit statuses 0 ok, 1 invalid input, 2 usage error, 3 runtime failure.
- `chart`: writes one self-contained, offline HTML file for one or more reports, byte-identical for the same inputs, names and version.

### Input formats (`--format`)

- `kraken2`: Kraken2 reports, six columns, or eight with `--report-minimizer-data` (the minimizer columns are checked but not shown).
- `bracken`: Kraken-style reports written by Bracken; clade mismatches are warnings with their difference.
- `centrifuge`: Kraken-style reports written by Centrifuge's `centrifuge-kreport` (rank code `-`; reads, a mate pair counting once).
- `metaphlan`: MetaPhlAn profiles (relative abundance kept exactly as written; groups the file implies but does not list are shown as such).

### The chart page

- Icicle chart with zoom and breadcrumb; several samples with a switcher and a cross-sample table; sortable table with search; "main ranks only" switch; details panel.
- Units stated everywhere; rows that do not add up are marked and their differences stated.
- Top-level rows too thin to see are named with a button that shows them; runs of rows with the same value are drawn as one box; the opening number of columns is chosen to reach the first real split.
- Export: SVG and PNG with a caption, and TSV (with a unit column) of the current sample and of the cross-sample table.

### Known limits

- Tested in headless Chromium only.
- Not read: Bracken's `.bracken` abundance table, `--use-mpa-style` reports, Krona text, KrakenUniq, sylph, Kaiju and other profilers; standard input and compressed files.
- The largest input tested is 100,000 rows; a 190,000-row MetaPhlAn profile takes about 17 s to chart.
