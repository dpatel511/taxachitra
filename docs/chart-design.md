# Design: the `chart` command

Dated 2026-11-27. Status: **approved 2026-11-27**, including the proposals below. **Built 2026-11-28** (not released): the command, the embedded data, the page (header, controls, icicle, details, current-sample table, cross-sample table, exports) and the measurements of "Done when" item 5, which are in the README. Departures are listed under [Differences from this design](#differences-from-this-design). Evidence: [chart-user-needs.md](chart-user-needs.md) and [research.md](research.md).

This is the design as approved; the command was first released in 0.1.0 (2026-12-01). Later designs added `--format centrifuge` and `--format metaphlan` and moved the embedded data to `format_version` 2 ([metaphlan-design.md](metaphlan-design.md)), and every TSV export ends with a `unit` column. The [README](../README.md) describes the released page.

## Intent

Turn one or more Kraken2 or Bracken reports into one HTML file that shows the taxonomy and its counts, opens without a network connection, and agrees with the reports. Someone should be able to see where the reads went, look up a taxon, compare the numbers of several samples side by side, and take a figure or table away.

## Decided

- Icicle chart with a table (not radial).
- Version 1 holds several samples per file, with a sample switcher and a cross-sample table. The table shows reported counts and their percentages; no differences, no normalisation between samples.
- The chart opens with **all ranks** shown. A switch collapses to main ranks.
- Playwright may be used for browser tests, as a development-only dependency.
- Own renderer; Python; subcommands.
- `chart` is built before any Krona text output; whether replacing `kreport2krona.py` is a goal stays open.

Everything below that is not in this list was proposed, and approved with the design.

## Goals

1. Every count shown equals the number in the report. Nothing is dropped, rescaled or hidden without saying so on screen.
2. Direct and clade counts, units and the denominator of every percentage are labelled.
3. One self-contained file; no network access when viewed.
4. Figure and table export that works.

## Non-goals

Difference views, thresholds or filtering by abundance, negative-control subtraction, a radial view, other profilers (MetaPhlAn, sylph-tax, GTDB-Tk), links to external sites, editing data, a server.

## Anti-goals

The chart fails, even if it works technically, if it suggests a hit has been verified, if a reader can believe a taxon is absent when it was only hidden or not listed, or if a total differs from the report without a visible warning.

## Approaches considered

| Approach | Trade-off | Outcome |
|---|---|---|
| A. Icicle with a table | Horizontal labels and aligned parent and child; less familiar to Krona users; deep trees need zooming | **Chosen** |
| B. Radial (sunburst) with a table | Familiar from Krona; small labels; its authors note radial charts make comparing many samples difficult | Rejected |
| C. Table first with a small chart | Exact numbers and easy comparison; hierarchy harder to see | Rejected; its table is part of A |

No user study of these layouts on taxonomy data was found. The choice is a judgement.

## Command

```
taxachitra chart --format {kraken2,bracken} -o PATH|- [--names A,B,...] [--json PATH] [--quiet] FILE...
```

- `--format`, `--quiet`, diagnostics and exit statuses are those of `check`, which `chart` runs first on every file.
- If any file is invalid or unreadable, **no HTML is written** (exit 1 or 3). Warnings do not block.
- `-o` is required; `-` writes the HTML to stdout. A path must be a new or regular file, not an input, and not the `--json` path. Writing is atomic: the file is complete or untouched.
- Sample names are the file names without directories. `--names` replaces them, one per file, split on commas, so a name given this way cannot contain a comma. Two samples with the same name are a usage error.
- `--json` writes exactly the summary `check` writes. The data inside the page is not a second public format.
- `--json -` with `-o -` is a usage error.
- The same inputs, names and tool version give a byte-identical file: no timestamps.
- `chart` cannot hold a count above 2^53 - 1 exactly. If any row's count or a report's total exceeds it, that is an error for the whole report (`count_too_large`): exit 1, listed in the problems, line accounting unchanged.

## Data in the file

JSON in a `<script type="application/json">` element, `format_version` 1:

- tool version and report format;
- per sample: name, input SHA-256, total, unclassified count or null, line accounting, warnings (line, code, delta, message);
- per sample, one record per report row, in file order: taxid, name, rank code, parent, clade count, direct count, line number.

Within a sample a row is identified by its line number, which also names its parent. Taxids join rows across samples. A taxid appearing twice in one report stays an error, so no chart is written.

The hash and the parsed rows come from the same read of the file. `<`, `>`, `&`, U+2028 and U+2029 are escaped so that no name can end the element. The page inserts names only as text, never as markup.

## The page

From top to bottom.

### Header

Sample switcher; total, with its unit; unclassified count and percentage, or "no unclassified row in this report"; check result ("n of n lines used, n warnings", expandable to the warning list); file hash and tool version.

### Controls

Search, "main ranks only" switch, number of visible columns, export, reset.

### Icicle

- Left to right: the first column is the focused node, further columns its descendants. Height is proportional to clade count, except where a report does not add up (below). At the top level, unclassified and root are stacked.
- Child order: clade count, largest first, then taxid.
- Six columns by default. A node with descendants beyond the last column shows that there are more.
- Click, or Enter on a focused box, zooms to that node. A breadcrumb returns. Arrow keys move between boxes.
- The part of a node not covered by children is its **direct** count, drawn as a distinct area and labelled where it fits. Added 2026-11-30: a row with nothing beneath it whose direct count equals its clade count gets no separate direct area, which would repeat its own box; MetaPhlAn box labels end with "%".
- Added 2026-11-30: at the top level, a row drawn under 14 px (one label line), such as root beside a 99% unclassified row, is named above the chart with its count and a button that zooms to it; the figure caption names it too. The chart stays to scale.
- Added 2026-12-01 ([chain-design.md](chain-design.md)): rows with the same value, each the only row beneath the one before and holding nothing of its own, are drawn as one box, and the opening number of columns (6 to 12) is chosen to reach the first real split.
- Boxes too thin to draw (under 2 px) are merged into one block per parent, "k smaller taxa: n", which zooms to the parent. They remain in the table. Added 2026-12-29: top-level rows are merged in the same way, into one block that has no parent to zoom to, and the line above the chart names the ten largest thin top-level rows and counts the rest, so that a report with thousands of top-level rows stays usable.
- **Report does not add up (Bracken):** a clade count above direct plus children is drawn as a separate "unaccounted: n" area in a warning style. If children exceed the parent, the parent is marked "children exceed this clade by n". Each box's drawn size is the larger of its clade count and its direct count plus its children's drawn sizes, applied up the tree, so that nothing overlaps. Every label and percentage keeps the report's numbers, so a share of parent can exceed 100%.
- **Main ranks only** (codes without a number: U R D K P C O F G S; for Centrifuge reports, added 2026-11-30, rows with the code `-` below the top level are removed too): numbered levels are removed, their children attach to the nearest shown ancestor, and their direct counts appear in that ancestor as "at hidden levels: n". Mismatches of hidden rows are shown there too, as "unaccounted at hidden levels: n" or the "children exceed" mark, with their warnings listed. The switch states how many rows are hidden.
- Colour follows the phylum-level ancestor (added 2026-11-30: else the class, then the order, so that a report without phylum rows is not one colour; else the highest ancestor available), the same for a taxid in every sample. The palette is colour-blind safe; names, outlines and labels carry meaning too. Light and dark themes follow the browser setting.

### Details

For the selected node: lineage, rank code, taxid with a copy button, report line, clade count, direct count, percentage of total and of parent, and its warnings.

### Table (current sample)

Every row of the report: name, rank, taxid, clade count, direct count, percentage of total. Sortable. Search is case-insensitive over name and taxid; it filters the table and highlights the chart. Selecting a row focuses the chart.

### Cross-sample table

A second tab. One row per taxid found in any sample; for each sample the clade count and percentage, with direct counts on request. Column heads show each sample's total.

- A taxon missing from a report is shown as **"not listed"**, never as 0. A listed zero is 0.
- If a taxid has a different name, rank or lineage in different samples, the row is flagged and each variant is shown. This can happen when databases differ.
- No differences, ratios or normalisation.

### Export

SVG and PNG of the chart as shown, each with a caption naming the sample, unit, total, focus and whether ranks are hidden. TSV of the current sample (all rows) and of the cross-sample table (all rows, whatever the search shows). In the cross-sample TSV a taxon not listed in a sample is `NA`, never 0. Added 2026-11-30: every TSV ends with a `unit` column, the page's unit on every row, so the column names are the same in every format.

## Units and percentages

- Kraken2: "fragments" (Kraken2 manual).
- Bracken: "count (Bracken estimate)". The exact unit has not been verified.
- Percentages are computed from the counts as clade count over the report's total (the sum of its top-level rows), not copied from the report's rounded column. The page says so.

## Constraints

- No third-party JavaScript, CSS or fonts, and no JavaScript build step. The renderer's source files are inlined when the chart is written.
- A content security policy in the page forbids all network loading.
- Python standard library only at run time. Reports are held in memory.

## Done when

1. Tests extract the embedded data and match every count to the input report, for synthetic reports and by hand for the real reports listed in research.md.
2. The page has no external reference; a name containing `</script>` or markup is shown as text.
3. Browser tests (Playwright): the page loads with no console error and no network request; shown totals equal the report; zoom, rank switch, sample switch, search and each export work; the Bracken warning styles appear for a mismatching report.
4. The output is byte-identical on a second run.
5. File size, open time and zoom response are **measured and published** for one sample of 100,000 rows and for 50 samples of 5,000 rows. No speed claim before that.

## Delivery order

1. Command, embedded data, icicle, details, current-sample table.
2. Rank switch, search, exports.
3. Cross-sample table.
4. Measurements.

## Not fixed by this design

Visual styling, palette values, label truncation, how the table copes with many rows, module layout.

## Differences from this design

As built on 2026-11-28:

- Colour follows the taxid of the phylum-level ancestor in each sample's own report, so a taxid can change colour between samples. The cross-sample table flags a taxid whose own name or rank, or whose ancestors' names, differ; it does not flag one whose ancestor has another taxid or rank under the same name, although its colour can differ. Six colours are shared among all phyla.
- Top-level rows are ordered like children, by clade count, largest first, so unclassified and root can swap places between samples.
- The number of columns is limited to 1 to 20.
- Box labels carry no unit; the unit is in the header, the note above the chart, each box's tooltip and the details. Label widths are measured in the page's font. A line that carries a number (count and percentage, a remainder or merged-block label, a mismatch) is shown whole or left out; only a name is shortened, with "…" inside the box.
- The mark is "children exceed this clade by n" only when the excess holds no direct count. n is direct plus children minus the clade count, so when the row has a direct count the mark reads "direct + children exceed this clade by n"; the same holds for the hidden-level and merged-block forms. Where a report does not add up, the note says a box is drawn tall enough to hold its direct count and its children.
- The current-sample table has a Line column (the report line) as well as the columns listed above.
- Search matches part of a name, ignoring case, or a taxid exactly. It filters the cross-sample table too.
- The cross-sample tab, and its TSV export, appear only when the file holds more than one sample.
- In the cross-sample TSV, the differing names or ranks of a flagged taxid are joined with "; " in sample order, so the name column can hold more than one name.
- A lineage is compared by its ancestors' names, so renaming one ancestor flags every taxid below it.
- The percentage of parent is over the report's own parent row, also when the main-ranks view hides that row.
- `chart --json` does not write "exactly the summary `check` writes" (Command): for a report with a count, a taxid or a total above 2^53 - 1 it adds a `count_too_large` problem. The Command section names only counts and totals; taxids are included because the page joins samples and keeps the selection by taxid, and a larger taxid would be changed there.
- Two `--names` values that differ only by a tab, carriage return or line feed in place of a space are a usage error, because the cross-sample TSV writes those characters as spaces and would give both samples the same column names.

## Known limits

- A six-column report carries no coverage or k-mer evidence, so the page cannot judge a hit. It records no database or run parameters, because the report does not contain them.
- Taxids join samples; reports made with different taxonomies may not correspond.
