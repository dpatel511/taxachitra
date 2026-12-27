# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/); before 1.0 the interface listed under "Public interface" in the README may change in any minor release, and every such change is listed below.

## 0.1.4 (2026-12-27)

Fixes from an audit of 0.1.3. The interface is unchanged: no new flag, problem code or JSON field, and every exit status is as before.

### Fixed

- Kraken2, Bracken, Centrifuge: a row with taxid 0 anywhere in the report, for example a nested one, could be reported as the unclassified count, in the JSON summary and on the chart page. Unclassified is now the first top-level row with rank code `U`, whatever its taxid (#64).
- Kraken2, Bracken, Centrifuge: after a row rejected as `field_count`, the rows beneath it could be attached to an earlier row, and correct rows got false `clade_mismatch` errors. Where the rejected row's depth can be read, the rows beneath it are now rejected as `parent_rejected`; where it cannot, the rows that could be its parent are not checked against their children (#65).
- A UTF-16 file with a byte order mark gave an error for each piece of a line and never named the cause. It now gives one `bad_encoding` error that says the file looks like UTF-16 (status 1, as before) (#67).
- TSV exports: a taxon, clade or sample name that starts with `=`, `+`, `-` or `@` is written with a `'` before it, so that a spreadsheet reads it as text and not as a formula. Scripts that match such names in the exported files need to allow for the `'` (#68).
- The JSON summary (`--json`) had CRLF line endings on Windows; it now has LF on every platform, to a file and to stdout, as the chart has (#66).

### Documentation

- README: a table of every problem code, with its severity, formats and meaning, and MetaPhlAn's behaviour on the chart page described separately (#69).
- Corrections in the README, `docs/research.md` and the design documents, which now say that they show the design as approved (#69).

Thanks to @hunkyukang (#67) for the fix.

## 0.1.3 (2026-12-17)

Speed, tests and documentation. The interface is unchanged: no new flag, problem code or JSON field, and every exit status is as before.

### Performance

- Kraken2, Bracken, Centrifuge: reading a report checked every character in turn for bytes that are not valid UTF-8; it is now one pattern search per line. Writing a chart of 1,000,000 rows took 11.2 s instead of 15.0 s (median of 3 runs on one machine; README, Measurements), and the charts are byte-identical. The reported slowdown with many samples was not reproduced: the writing time follows the total number of rows, not the number of samples (#40).

### Tests

- The browser tests can also run in Firefox and WebKit (`TAXACHITRA_BROWSERS`), and CI runs them in both, on Linux and Windows (#41).

### Documentation

- `docs/audits/converter_study.py` repeats the comparison with the nf-core/taxprofiler chart path from pinned sources, each input checked by its SHA-256 (#44).
- README: writing times and memory for one large report and for many samples, the largest inputs tested, and the browsers tested.

## 0.1.2 (2026-12-16)

Fixes from a review of 0.1.1. The interface is unchanged: no new flag, problem code or JSON field, and every exit status is as before.

### Fixed

- MetaPhlAn: the database line (`#mpa_…`) was not recognised when blank lines came before it, so the JSON summary gave `database` as null and the chart named no database (#37).
- Kraken2, Bracken, Centrifuge: a rejected first row still set the report's field count, so when it had 8 fields every valid 6-field row was rejected as `field_count`. The count now comes from the first accepted row, and the message says so (#38).
- A directory given as input was reported as "Permission denied" on Windows; it is now "is a directory, not a file" on every system (`unreadable`, status 3, as before) (#39).
- `chart`: a directory path ending in a separator (`reports/`) gave "a sample name is empty"; the message now names the path and says it is a directory (status 2, as before) (#55).
- Chart page: when only some MetaPhlAn samples had a database line, no warning was shown; the page now names the samples without one (#52).

### Documentation

- README and docs/research.md: a comparison with the nf-core/taxprofiler chart path (KrakenTools `kreport2krona.py`, then Krona `ktImportText`) on 13 reports.

Thanks to @PandaHUN777 (#39), @maoji-y (#52) and @AyushPaul26 (#55) for their fixes.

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
