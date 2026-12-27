# Design: MetaPhlAn input

Dated 2026-11-28. Status: **approved 2026-11-28; built 2026-11-29** on branch `feat/metaphlan`, including the comparison with Krona (research.md section 11). Related: [chart-design.md](chart-design.md) (the page this extends), [research.md](research.md).

This is the design as approved; it was first released in 0.1.0 (2026-12-01), where every TSV export ends with a `unit` column. The [README](../README.md) describes the released program.

## Intent

Let `check` and `chart` read MetaPhlAn profiles, so that MetaPhlAn users get the same checked, offline chart that Kraken2 and Bracken users get now. nf-core/taxprofiler draws no Krona chart for MetaPhlAn (research.md section 2), and the converter MetaPhlAn ships (below) appears to drop rows.

This is one step towards the project's aim: a maintained successor to Krona that is more correct and faster than the alternatives. "More correct" and "faster" are claims, so they are measured before they are made (section "Comparison").

## Decided

- Approach: MetaPhlAn becomes a third input format of the existing page (icicle, tables, search, exports, cross-sample table), with relative abundance as the unit. Chosen 2026-11-28.
- Rejected: a separate, simpler page for percentage profiles (two pages to keep correct, and it loses zoom, search and exports); turning percentages into read counts with the "reads processed" header line (invents counts, and two of the four files below lack that line).

## Goals

1. Every value shown equals the value written in the file.
2. Nothing in the file is dropped, and nothing absent from the file is given a value. Rows the file implies but does not contain are shown as such.
3. Relative abundance is never called a count; its unit is stated everywhere.
4. Differences between a row and the rows beneath it are stated, separating rounding from real differences.

## Non-goals

Converting to counts; MetaPhlAn's read-statistics table and MetaPhlAn 2 output (refused until a real file is read); merging taxonomies between MetaPhlAn database versions; mixing MetaPhlAn and Kraken-family reports in one chart (one `--format` per run, as now); everything listed as a non-goal in chart-design.md.

## Anti-goals

The feature fails, even if it works, if a reader can take a percentage for a read count, if a group with no row in the file shows a number, or if a value is rounded, summed or renormalised without saying so.

## Evidence

Four public files, downloaded 2026-11-28, not committed:

| File | Source (licence) | Bytes | SHA-256 | Database line |
|---|---|---|---|---|
| `lil_bub_pe_SRR22078166_metaphlan3-db.metaphlan_profile.txt` | MultiQC/test-data at `76d68e699f4d`, `data/modules/metaphlan/` (MIT) | 37,136 | `f0b8f2d6…71c470` | `#mpa_v31_CHOCOPhlAn_201901` |
| `ERR7569997.txt` | taxprofiler/taxpasta at `a9b2e581a0a9`, `tests/data/metaphlan/` (Apache-2.0) | 136,776 | `ba344f5f…a6e07f` | `#mpa_vOct22_CHOCOPhlAnSGB_202212` |
| `MOCK_001_Illumina_Hiseq_3000_se_metaphlan3-db.metaphlan3_profile.txt` | same (Apache-2.0) | 28,592 | `5fc8ae79…3eedee` | `#mpa_v31_CHOCOPhlAn_201901` |
| `MOCK_002_Minion_R9_se_metaphlan3-db.metaphlan3_profile.txt` | same (Apache-2.0) | 470 | `15d60c97…b6f07` | `#mpa_v31_CHOCOPhlAn_201901` |

Observed in all four:
- Lines starting `#` come first: the database, the command line, `#<N> reads processed` (two files only), a sample line (`#SampleID\tMetaphlan_Analysis` or `#<accession>\tMetaphlan_Analysis`), then the column line `#clade_name\tNCBI_tax_id\trelative_abundance\tadditional_species`.
- Every data line has four tab-separated fields; `additional_species` is often empty. LF endings, no blank lines.
- `clade_name` is a `|`-joined path; level n carries the n-th prefix of `k__ p__ c__ o__ f__ g__ s__ t__` (`t__` only in the `mpa_vOct22` file). `NCBI_tax_id` is a path of the same length, and parts can be empty in every file (10 rows in `MOCK_001`, 18 in `lil_bub`, 885 in `ERR7569997`), so taxids cannot identify rows.
- In the three `mpa_v31` files, every row with no row beneath it is a species.
- Values have at most 5 decimal places (`100.0` occurs). No zero values. Rows are sorted by depth, parents before children.
- Parent rows include their children. In the three `mpa_v31` files, a parent and the sum of its children differ by at most 0.00001.
- Unclassified: only `MOCK_002` has one, `UNKNOWN` with taxid `-1` at 100.0 and no other row. MetaPhlAn's source (read 2026-11-25) writes `UNCLASSIFIED`; the spelling appears to differ by version.

Observed only in the `mpa_vOct22` file (`ERR7569997.txt`, 1,111 rows):
- 27 groups have rows beneath them but no row of their own; 16 listed rows have no listed parent.
- Three groups appear under two different phyla, in different ways:
  - `CFGB24425`: class, order and family rows under `p__Firmicutes` (lines 138, 274, 422), genus and below under `p__Bacteroidetes`; 0.00247 in both places.
  - `CFGB42551`: class, order and family under `p__Candidatus_Melainabacteria`, a phylum with no row of its own; genus and below under `p__Ignavibacteriae`; 0.00065 in both.
  - `CFGB27402`: a full chain to species and `t__` under `p__Candidatus_Cryosericota` (0.01071); under `p__Firmicutes` only a species and its `t__` row (`SGB80181`, 0.06592).
- So two listed rows above the deepest rank have no row beneath them (the family rows of the first two groups, lines 422 and 447).
- Comparing each row with its nearest listed descendants (skipping the missing groups), two differ by more than 0.0001: `p__Firmicutes` (−0.00247) and `k__Bacteria` (−0.00063). Top-level rows sum to 100.00000.
- Whether MetaPhlAn's taxonomy fix file for this database (`metaphlan/utils/oct22_fix_tax.tsv`) is related was not checked.

MetaPhlAn's own Krona converter, `metaphlan/utils/metaphlan2krona.py` at `612a852fa5ed` (read 2026-11-28, **not run**): it keeps only lines containing `s__`, stops at the first line containing `t__`, converts the abundance to a float and writes `abundance`, the last taxid and the lineage. Read from the code, it appears to drop the unclassified row and rows above species with no species below them, ignore the parent values in the file, and put the taxid in the first lineage column. Running it is part of the comparison below.

MetaPhlAn's source on `master` (seen 2026-11-28 through a summarising fetch, so unverified) writes each value as `str(round(value, r))` with r of 5, 6 or 7 depending on the mapped fraction, which gives exponent form such as `5e-05` for small values, and `100` without a decimal point in one fallback. It writes the sample line as `#<sample_id_key>\t<sample_id>` (defaults `SampleID` and `Metaphlan_Analysis`). `ERR7569997.txt` confirms the second point: its command line passes `--sample_id_key ERR7569997` and its sample line is `#ERR7569997\tMetaphlan_Analysis`. None of the four files has a value below 0.0001, an exponent or 6 or more decimals.

Not verified: output of current MetaPhlAn 4.x releases other than `mpa_vOct22`, including exponent values and 6 or 7 decimals; the read-statistics table; MetaPhlAn 2 output; the `UNCLASSIFIED` spelling in a real file.

## Input accepted (`--format metaphlan`)

- Read as for Kraken2: one read, UTF-8 with `surrogateescape`, the same line splitting and line accounting (used, blank, rejected).
- **Header lines** start with `#` and come before the first data line.
  - The first header line, if it starts with `#mpa_`, is the database; kept and shown.
  - `#<integer> reads processed` is kept and shown as written. It is never used in any calculation.
  - The header line just before the column line, if it has exactly two tab-separated fields, is the sample line: both fields are shown as written ("sample line in the file"). Sample names still come from file names or `--names`.
  - The column line is required: `#clade_name`, `NCBI_tax_id`, `relative_abundance`, optionally `additional_species`, tab-separated, in that order.
  - Other header lines are counted and listed in the details, not interpreted.
- **Refused, whole file, error:** no column line (`missing_header`); a column line with any other names, such as the read-statistics table's `clade_taxid` and `estimated_number_of_reads_from_the_clade` (`unsupported_table`); no data lines (`empty_report`).
- **Line accounting:** header lines are counted as a fourth category, `header`, beside used, blank and rejected (every line is in exactly one). A `#` line after the first data line is rejected (`misplaced_header`).
- **Data line errors** (line rejected, file invalid): field count different from the column line (`field_count`); `clade_name` neither a valid path nor an unclassified name (`bad_clade_name`); a path whose n-th part does not carry the n-th prefix, or an empty part (`bad_rank_order`); a taxid path of a different length, or a part that is neither empty nor a non-negative integer (`bad_taxid_path`); an abundance that is not a number, is negative or above 100, or needs more than 9 decimal places (`bad_number`); a clade name seen before (`duplicate_clade`).
- **Numbers:** decimals, integers (`100`) and exponent form (`5e-05`) are accepted and converted exactly (no floating point); sign characters, `nan`, `inf` and digit separators are not. The number of decimal places of a value is that of its exact decimal (`5e-05` has 5).
- **Unclassified:** a top-level row named `UNKNOWN` or `UNCLASSIFIED` with taxid `-1`. Any other use of `-1` is a `bad_taxid_path` error.
- Added 2026-12-01: a profile has at most one unclassified row. A second one under the other spelling is rejected as an error naming both lines (`duplicate_unclassified`); the same spelling twice stays `duplicate_clade`.
- Added 2026-12-01: a file that starts with a byte order mark (U+FEFF) is an error on line 1 (`byte_order_mark`). The mark is then dropped and line 1 is read as usual, so the rest of the file is checked as if it were absent, without a false `missing_header` or `misplaced_header`. Kraken2-style reports keep rejecting such a first line (`bad_number`).
- Added 2026-12-01: a clade name with more than eight parts is `bad_rank_order` with a message giving its number of levels; before this the message asked for a ninth `t__` part.
- Row order is not relied on.

## Hierarchy and identity

- A row's parent is the row whose clade name is its own without the last part.
- **Missing groups:** where a listed row's ancestor has no row, a placeholder node is created with its name and rank from the path, no value and no line. Each placeholder is a warning (`missing_row`) stating how many listed rows lie beneath it. Placeholders are never given a value.
- **Identity:** the full clade name. The taxid shown and searched is the last part of the taxid path when it is not empty.
- Names are shown as the part after the rank prefix, exactly as written (underscores kept). Ranks come from the prefix: kingdom, phylum, class, order, family, genus, species, and `t` (the level below species; SGB in MetaPhlAn 4).

## Checks

- Let d be the largest number of decimal places in the file. Each value may be off from its exact value by half a unit in its last place, so a row with k nearest listed descendants (placeholders are passed through) can differ from their sum by up to (k + 1) × 0.5 × 10^−d through rounding alone.
- **Rows with rows beneath them:** delta = value − sum of nearest listed descendants.
  - |delta| within that bound: counted as rounding. No warning per row; the check line and the page state the number of such rows and the largest |delta|.
  - Beyond it: `clade_mismatch` warning with the delta, as for Bracken (positive: part of the row is in no listed row beneath; negative: the rows beneath exceed it).
- **Rows with nothing beneath them** are not compared: MetaPhlAn assigns nothing directly, so a row's whole value belongs to the levels below, and the deepest listed rank in the file has no level below. A row with nothing beneath it at a rank above the deepest rank in the file is a `no_rows_beneath` warning (in `ERR7569997.txt`, the two family rows above); it is drawn as an ordinary box with the warning mark, without an "unaccounted" area.
- **Top level:** the k top-level rows (including the unclassified row) are summed; if the sum differs from 100 by more than k × 0.5 × 10^−d, `total_not_100` warning with the sum.
- **Exact limits:** a value above 100 is a `bad_number` error, so a value is at most 100 × 10^9 units. A computed sum above 2^53 − 1 units makes the file invalid (`count_too_large`, as for Kraken2), so the page holds every number exactly.
- Deltas, sums and the largest rounding difference are reported as exact decimal strings in JSON, in messages and in the page; `--quiet`'s summed |delta| is printed the same way.
- Warnings never block a chart; errors do, as now.

## Values

- Stored exactly as integers in units of 10^−d percent (d at most 9, so at most 10^11, well inside 2^53). Never as floating point in Python.
- Each value is shown as written in the file. Sums and differences computed by the tool are shown with d decimal places and said to be computed.
- The value is already a share of the sample, so no percentage of total is recomputed. A share of the parent is computed (value over the parent's value) and labelled as such. When the parent is a placeholder, the share is of the nearest listed ancestor, named in the label. Top-level rows have no share of parent.
- The unit is "relative abundance (%)" in every label, table head, caption and TSV header.

## The page (differences from chart-design.md)

- **Header:** database line; reads processed as stated in the file, if present; the file's sample id; the top-level sum ("sum of top-level rows: 100.00000%"); the unclassified row or "no unclassified row in this file"; the check line, including placeholders and rounding.
- **Several samples:** if their database lines differ, the header says so and that names may not correspond.
- **Icicle:** box height is relative abundance. MetaPhlAn has no direct assignments, so no direct areas are drawn, and a row with nothing beneath it is a whole box. A row's value beyond its rows beneath is drawn as the existing "unaccounted" area; rows beneath exceeding it use the existing "exceed" mark. Rounding differences get no marks: the page data carries each row's classification (rounding or mismatch) from the check, so the page does not decide this itself. Placeholders are dashed boxes labelled "no row in this file", sized by the rows beneath them, with no number.
- **Main-ranks switch:** hidden (MetaPhlAn has no numbered ranks).
- **Details:** full clade name, taxid path, `additional_species` text, share of parent, warnings.
- **Sample table:** one row per data line: name, rank, taxid (blank if none), relative abundance, line. Placeholders are not lines, so they are not rows; a note under the table gives their number. Search: case-insensitive substring of the name or the full clade name, or exact taxid.
- **Cross-sample table:** rows join on the full clade name. Absent from a file: "not listed"; a placeholder: "no row in this file". A clade whose taxid differs between files is flagged.
- **Colour:** by the phylum-level ancestor's clade name.
- **Exports:** figures as now, with the unit in the caption. Sample TSV: `clade_name, rank, taxid, relative_abundance, line`, values as written. Cross TSV: `clade_name, rank, flagged`, then `<sample>_relative_abundance`; `NA` when not listed or a placeholder.

## Command and output formats

- `check --format metaphlan` and `chart --format metaphlan`. Options and exit statuses unchanged.
- The JSON summary written by `--json` goes to `format_version` 2 for every format: each input gains `unit`, and `lines` gains `header` (0 for Kraken2 and Bracken). For MetaPhlAn, `total`, `unclassified`, each problem's `delta` and `rounding.max` are exact decimal strings, and `database`, `reads_processed` (string or null), `sample_line` (two strings or null), `placeholders` and `rounding` (`rows`, `max`) are added. Kraken2 and Bracken entries are otherwise unchanged.
- The data embedded in the page goes to `format_version` 2: nodes gain a key, exact values with the file's scale, and the rounding or mismatch classification.

## Changes to what was approved earlier

- The `check` JSON summary changes version (1 to 2), for all formats.
- The page data changes version (1 to 2).
- Cross-sample rows join on the clade name for MetaPhlAn; on taxid for Kraken2 and Bracken, as before.

## Comparison with the alternatives

Before any public claim that taxachitra is more correct or faster for MetaPhlAn:

- Run the four files through `metaphlan2krona.py` + Krona's `ktImportText`, record which rows and values each chart shows, against the file.
- Note which other tools read MetaPhlAn at all (research.md section 5: Pavian does, as an R/Shiny app rather than a file; taxburst does not).
- Measure, on the same files and machine: time to write, file size, time to open in headless Chromium; with hardware, versions and exact commands.
- Publish the results in research.md whatever they show.

This needs Krona (Perl) installed; that is asked for before installing. The rest of this design does not depend on it.

## Done when

1. Tests with synthetic profiles cover every rule above: placeholders (including a group under two parents), rounding inside and outside the bound, rows with nothing beneath them at and above the deepest rank, both unclassified spellings, zero values, exponent and integer values, 6- and 7-decimal files, each error code, CRLF input, the read-statistics header refused. Kraken2 and Bracken tests still pass unchanged apart from the summary version.
2. The four real files go through `check` and `chart`; every value embedded and shown equals the file text; placeholder and rounding counts equal those computed independently. Recorded in research.md section 11.
3. Browser tests for the MetaPhlAn page: header, placeholders, no direct areas, hidden rank switch, tables, both TSVs, cross-sample join and the database warning.
4. The comparison above is run and published, or its absence is stated in the README.

## Left to the builder

Module layout (a `metaphlan.py` beside `kraken2.py`, and how much they share); how the page code branches on format; visual styling of placeholders; wording of notes within the rules above.

## Differences from this design

As built, checked against the code:

- `count_too_large` applies to `chart` only, as for Kraken2; `check` reports such a file without that error.
- The `check` diagnostics line for MetaPhlAn adds the header line count, placeholders and rounding (`placeholders=1 rounding=2 (max 0.00001)`). Kraken2 and Bracken lines are unchanged; their JSON entries gain `unit` and `lines.header`.
- In the page, a placeholder's id is a number after the file's last line; it is never shown as a line.
- A box's drawn height can exceed its value where the rows beneath it exceed it by rounding only (for example 89.00001 drawn for a row of 89.0), so that nothing overlaps; its labels keep the file's value.
- The cross-sample table shows the full clade name in its name column, with the taxids in its taxid column; the sample table shows the name and gives the full clade name as the cell's tooltip.
- The share of a parent is computed in the browser and shown with the file's decimal places.
- Rows with nothing beneath them above the deepest rank carry the warning outline, as the design says.
