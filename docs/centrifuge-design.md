# Design: Centrifuge input

Dated 2026-11-30. Status: **approved and built 2026-11-30** on branch `feat/centrifuge`. Related: [chart-design.md](chart-design.md), [cli-check-design.md](cli-check-design.md), [research.md](research.md) sections 6 and 11.

## Intent

Let `check` and `chart` read the Kraken-style reports written by Centrifuge's `centrifuge-kreport`, so that Centrifuge users get the same checked, offline chart as Kraken2 and Bracken users. nf-core has a `centrifuge/kreport` module, and taxpasta reads these files.

The format is that of Kraken 1's `kraken-report`, which writes the rank code `-` for unranked rows. Kraken 1 itself is not a goal (last commit 2021-09); a Kraken 1 report that follows the same rules is read the same way, but is not tested and the page names Centrifuge.

## Evidence

Read 2026-11-30:

- `centrifuge-kreport` source, `DaehwanKimLab/centrifuge` commit `ef1b13b07662` (2026-04-15): six tab-separated fields printed with `%6.2f\t%d\t%d\t%s\t%d\t%s%s`: percentage, clade count, direct count, rank code, taxid, name indented by two spaces per level. Rank codes: `S`, `G`, `F`, `O`, `C`, `P`, `K`, `D` (superkingdom), `U` for the unclassified row (taxid 0), and `-` for every other rank, root (taxid 1) included. Children are printed largest first. Counting: by default a read with several matches is counted once, at the lowest common ancestor of its matches, and clade counts are sums of direct counts, so every row adds up. With `--no-lca`, each match gets 1/(number of matches) of a read and the counts are printed truncated to whole numbers, so rows need not add up. A taxid missing from the taxonomy is counted at root. `--show-zeros` prints rows with count 0.
- Centrifuge manual (same commit), "Kraken-style report" and "Centrifuge classification output": one classification record per read; its length field is "the length of a read or the combined length of mate pairs", so a mate pair is one record and is counted once.
- Kraken 1 manual, `DerrickWood/kraken` commit `e75654f70c3d`: the same six fields, counts of reads, rank codes U, D, K, P, C, O, F, G, S, and "All other ranks are simply '-'".

Real files, read with a separate parse (str.split only), not committed:

| File | Source (licence) | Bytes | SHA-256 | Rows | Total | Unclassified |
|---|---|---|---|---|---|---|
| `AD_pe-db1.centrifuge.txt` (paired-end) | `taxprofiler/taxpasta` `a9b2e581a0a9`, `tests/data/centrifuge` (Apache-2.0) | 13,664 | `6a4bff437f1c2b0a93ae60874393437bf807e6afcd329401ad02d1319b81d58d` | 249 | 99 | 0 |
| `barcode52_se-db1.centrifuge.txt` (single-end) | same | 23,747 | `82ef3ccc14abb98b34480ce510ab10749ca53c5a3b610648fa94ff1a960b8926` | 438 | 203 | 0 |
| `AD_pe-db1-invalid.centrifuge.txt` | same | 44 | `eb5744b8e0eeb3e39c37b2c2b8a40247c9f1b20828bedbb786ab21e968163e30` | 2 | | |
| `sample_01` to `sample_04.report.txt` (tool not recorded) | `MultiQC/test-data` `76d68e699f4d` (MIT); research.md section 11 | 9,389 to 12,585 | listed there | 172 to 228 | 693,693 to 842,018 | 64,231 to 120,098 |

In all six valid files: only the codes U, D, K, P, C, O, F, G, S and `-`; the top level is exactly the `U` row (taxid 0) and a `-` row with taxid 1 named root; every clade count equals its direct count plus its children's clade counts; every percentage is within 0.005 of 100 × clade / total; children are largest first; no duplicate taxid, odd indentation or depth jump; depth up to 31. Both taxpasta files have a `U` row with count 0. The invalid file's root row has five fields.

## Decided

- Support Centrifuge's report, not Kraken 1 as such (2026-11-30).

## Proposal

1. **Flag.** `--format centrifuge` for `check` and `chart`: a new value of an existing flag.
2. **Rows.** As for Kraken2: six fields only (no minimizer columns), the same strict number rule, the same indentation rules, nodes keyed by taxid, every line counted as used, blank or rejected.
3. **Rank codes.** Exactly `U`, `D`, `K`, `P`, `C`, `O`, `F`, `G`, `S` and `-`. `R` and numbered codes (`G1`) are `unknown_rank` under `centrifuge`, and `-` stays `unknown_rank` under `kraken2` and `bracken`, so a wrong `--format` fails instead of drawing a mislabelled chart. The `unknown_rank` message for `-` under `kraken2` or `bracken` says that `-` is the rank code of Centrifuge (`--format centrifuge`) and Kraken 1 reports.
4. **Top level.** The unclassified row (`U`, taxid 0) and root (`-`, taxid 1) are expected; any other top-level row is the existing `unexpected_top_level` warning, worded for this format.
5. **Sums.** A row that does not add up is an error (`clade_mismatch`), as for Kraken2: all six real files add up, and the default mode guarantees it. A report written with `--no-lca` will usually be refused; the README says so and why. Alternative, not proposed: a warning with its difference, as for Bracken, which would accept `--no-lca` reports but also any damaged file.
6. **Unit.** "reads (a mate pair counts once)", in the page, the figure caption and the JSON summary's `unit` (the TSVs state no unit for any format yet), from the manual's description of a classification record.
7. **Page.** The same page as for Kraken2. Root is treated like `R`: kept at the top, not coloured as a phylum. The main-ranks switch hides `-` rows below the top, as it hides numbered ranks today. Colour by phylum uses `P`, unchanged.
8. **Summaries.** The JSON summary and the page data keep `format_version` 2: `format` gains the value `centrifuge` and no field changes.

## Tests

- Synthetic fixture `tests/data/synthetic_basic.centrifuge`: unclassified, root as `-`, `-` rows at several depths, `D`, `K` and the main ranks, a zero-count row, a duplicate name at two ranks.
- Parser: totals and accounting from the fixture; each refused rank code in each direction; the top-level rule; a mismatch as an error; the `-` hint under `kraken2`.
- CLI: `check` and `chart` exit statuses, unit in the summary and page data.
- Browser: root at the top and not coloured as a phylum; main-ranks view hides `-` rows; header states the unit.
- Real files, by hand, as for MetaPhlAn: every embedded row equal to a separate parse; pages opened in headless Chromium. Recorded in research.md section 11.

## Not covered

- `--no-lca` reports: no real one has been read.
- Kraken 1 reports: read only through the four MultiQC files, whose tool is not recorded.
- Centrifuge's own `centrifuge_report.tsv` summary and its per-read output: different formats, not proposed.
- Centrifuger, a separate tool: not read.
- `centrifuge-kreport` maps only the rank name `superkingdom` to `D`; a taxonomy that names that rank `domain` would give `-` there, and the main-ranks switch would then hide those rows. Whether current Centrifuge indexes use `domain` has not been checked; both real taxpasta files have `D` rows.
- A mismatch is an error, so `chart` never draws the "unaccounted" or "children exceed" marks for Centrifuge.
