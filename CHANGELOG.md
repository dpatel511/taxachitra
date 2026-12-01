# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/); before 1.0 the interface listed under "Public interface" in the README may change in any minor release, and every such change is listed below.

## 0.1.0 (unreleased)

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
