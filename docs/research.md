# Research: a maintained successor to Krona for taxonomic profiles

Collected 2026-11-25. The project name is taxachitra (chosen 2026-11-27). Evidence is marked **[read]** (page text read in full or in the relevant part), **[partial]** (part of the page was seen only as an automated summary, or only search snippets were seen) or **[not read]** (named but not opened). Except where section 11 says otherwise, nothing here has been run or tested.

## 1. Question
Is there room for a maintained tool that turns the output of taxonomic profilers (Kraken2, Bracken, sylph-tax, MetaPhlAn, GTDB-based tools and others) into interactive, standalone HTML charts like Krona's? What exactly fails today, and what would a replacement have to get right?

## 2. Summary of what the evidence says
1. **Krona shows no recent maintenance.** Last code commit 2021-12-22; 119 open issues; no maintainer reply on any Krona issue that was read. [read: commits page, issues list and six issues]
2. **The database problem is narrow.** Krona's own Installing page lists the importers that need the NCBI taxonomy database (ktClassifyBLAST, ktGetLCA, ktGetTaxInfo, ktImportBLAST, ktImportMETAREP-BLAST, ktImportTaxonomy). `ktImportText` and `ktImportXML` are not on that list. [read] nf-core/taxprofiler turns Kraken2, Kraken2+Bracken, Centrifuge and Centrifuger reports into Krona text with KrakenTools' `kreport2krona.py` and then uses `ktImportText`, so those paths need no taxonomy database. Only its MALT path uses `ktImportTaxonomy`, and only when `krona_taxonomy_directory` is set. [read: subworkflows/local/visualization_krona/main.nf on dev]
3. **For Kraken-family users the failures are in the converter, not in the database.** KrakenTools `kreport2krona.py` has open count bugs (see 4.3), and taxprofiler #746 traced a blank Krona sample to one of them. [read]
4. **Coverage gaps.** taxprofiler's Krona subworkflow branches only on kraken2/kraken2-bracken, centrifuge, centrifuger, kaiju and malt. [read] Other profilers in its module list (for example sylph-tax, MetaPhlAn, ganon, KrakenUniq) get no Krona chart there. [inference from the subworkflow; the module list was read earlier from modules.json]
5. **The Python successor has had no recent commits.** taxburst: last commit and release (0.3.2) on 2025-08-19; 30 open issues; one open WIP PR (#70, Sep 2025); one maintainer. Inputs: sourmash tax_annotate and csv_summary, SingleM, Krona text, JSON. No Kraken, Bracken, MetaPhlAn or GTDB-Tk. [read]
6. **Comparison is not a Krona strength, and the Krona authors say so.** The 2011 paper says direct comparison of many samples is difficult with radial charts and is better left to heatmaps and differential bar charts. Krona 2.0 XML can hold several datasets in one chart and compare by colouring, with no difference view documented. [read] So a radial "compare view" is not a differentiator by itself.

## 3. Krona
**Paper**: Ondov, Bergman, Phillippy. *Interactive metagenomic visualization in a Web browser.* BMC Bioinformatics 12:385 (2011). [read, PMC3190407]
- Problem stated: existing tools omit or distort quantitative hierarchy and cannot show secondary variables. Design: radial space-filling layout with polar zooming, parametric colouring, HTML5/JavaScript, single-file charts; Perl "KronaTools" build the charts; classifier-independent.
- Stated limits: none in a limitations section. The only caveats are the multi-sample comparison remark above and that results are predictions, not true abundances.
- The paper describes "XML data embedded in XHTML, JavaScript hosted externally". How current charts behave was not checked.
- Features listed: sibling sort by magnitude, depth-consistent hue, optional colouring by a second variable, click-to-zoom, ancestor summary pies, details panel with links, text search, collapsing of linear subgraphs, SVG export. [read]
- Licence: BSD (3-clause); template files carry a Battelle National Biodefense Institute 2011 notice. [read, via taxburst LICENSE.txt]

**Wiki** [read]: text format: "an optional quantity ... followed by list of wedges ... separated by tabs"; quantity first, then lineage from the highest level; repeated lineages are added up. XML 2.0: `<krona>`, optional `<attributes magnitude=...>`, `<color ...>`, `<datasets>`, nested `<node name=...>` with one `<val>` per dataset. Taxonomy database: "less than 100Mb" after `./install.pl` and `./updateTaxonomy.sh`; accession database about 16 GB plus 16 GB scratch. No Windows instructions on the Installing page. Not read: ktImportText/ktImportTaxonomy pages (the wiki has none), Getting-around, Taking-snapshots, Requirements.

**Issues** (marbl/Krona) [read unless noted]
- #191 ktUpdateTaxonomy.sh stopped working (2024-03; ftp:// URLs; workaround: edit to https://; upstream PR #198 open).
- #192 update script killed or "panic: memory wrap" at about 268 GB RSS (2024-04; no answer).
- #186 KrakenUniq report: taxonomy IDs not found (2023-09; no details, no answer).
- #182 a taxonomy level skipped for one phylum from Centrifuge input (2023-05; cause unknown).
- #193 snapshot from the Excel template fails in Safari, later also Firefox, Chrome, Edge.
- #196 taxburst announced; a comment (2026-01) points to taxplore.
- #187/#188 "can't locate KronaTools.pm", #178 install on Windows, #168 missing `make`, #169 scripts missing in 2.8.1 [titles only, from the issue list].

## 4. Converters and failure modes
### 4.1 taxprofiler #746 [read]
Kraken2 gives 100% of reads to one leaf; `kreport2krona.py` writes 0 in the first column; the Krona sample appears greyed out. Closed 2026-06-12 by the taxprofiler maintainer after the cause was traced to KrakenTools.

### 4.2 taxprofiler's Krona subworkflow [read]
`KRAKENTOOLS_KREPORT2KRONA` (kraken2, kraken2-bracken, centrifuge, centrifuger) and `KAIJU_KAIJU2KRONA` (needs the Kaiju database) feed `KRONA_KTIMPORTTEXT`, grouped per database and tool, which gives one multi-sample chart. MALT goes through `MEGAN_RMA2INFO` and `KRONA_KTIMPORTTAXONOMY` only when a Krona taxonomy directory is supplied.

### 4.3 KrakenTools issues [read, jenniferlu717/KrakenTools]
- #44 (2021, open): Bracken report counts come out as 0 for many reads (genus Ligilactobacillus example); the same problem is confirmed in comments dated 2024-06 and 2024-08.
- #102 (2025-01, open): Krona totals 3–7% lower than the Kraken total (SILVA database).
- #105 (2025-06, open): `ValueError: invalid literal for int() with base 10: 'S'` on a Bracken report; the owner asked for the file on 2025-08-01; no resolution recorded.
- #110 (2026-06, open): 100% single leaf becomes 0.
- #99 (closed by the reporter): `ktImportTaxonomy` and `kreport2krona.py` outputs differ a lot; unanswered.
- #34 and #2 [titles only]: "does not check last line in the report"; "not working properly in default mode".
- None of these has a maintainer fix in the threads read.

### 4.4 Forum and community notes [partial]
Seen only as search results (not opened): a Biostars thread on Kraken2 output with Krona not showing viruses (p/9489331, p/9487977); a Galaxy forum thread "Different totals depending on database used for Krona pie chart" (13874); Andrea Telatin's Kraken-to-Krona guide, which says to import a Kraken report with `ktImportTaxonomy -t 5 -m 3` (taxid in column 5, counts in column 3) and notes that Bracken loses the unclassified count. Two Biostars threads (p/9594554, p/423165) returned HTTP 403 and were not read. The themes match the issue evidence: wrong or missing totals, unclassified handling, and taxonomy setup. Reddit, Slack and mailing lists were not searched.

## 5. Competing and neighbouring tools
| Tool | What it is | Evidence |
|---|---|---|
| **taxburst** | Python fork of Krona, BSD-3, one maintainer, alpha | [read] repo, issues, docs. Open issues that overlap this idea: #63 sylph parser, #64 taxpasta input, #47 "krona compare", #46 several datasets in one HTML, #35 parser plugin framework; bug #69 `AssertionError: duplicate name: 'Actinobacteria'` when phylum and class share a name. Template check: the verified parts of its HTML header load nothing from a fixed external host; about 40,000 of 225,449 characters were not verified. |
| **Recentrifuge** | Python; Krona-based per-sample charts, shared/exclusive/control-subtracted comparison charts | [read: PLoS Comput Biol 2019 paper (back half seen only as an automated summary), wiki]. Needs the NCBI taxdump (`retaxdump`). Supports Kraken 1/2 (not `--use-names`, not `--quick`), Centrifuge, Centrifuger, LMAT, CLARK, generic CSV/TSV. Bracken and MetaPhlAn not mentioned. Wiki says v2.0.0 released Jan 2026 [not verified]. Whether its HTML needs internet is not stated. |
| **Pavian** | R/Shiny app: Sankey, sample comparison table, BAM alignment viewer | [read: Bioinformatics 36(4):1303, 2020, full text]. Inputs: Kraken, KrakenUniq, Centrifuge, MetaPhlAn. GPL-3. 372 citations on the OUP page. The authors state no limitations. Not a standalone file. |
| **taxplore** | R package that writes Krona-style HTML with an unmodified copy of Krona's JavaScript | [read: README]. MIT plus a separate Krona licence file; 13 commits, 3 stars. Offline use is inferred, not stated. |
| **taxpasta** | Standardises profiler output to `taxonomy_id` and `count` | [read: docs]. Drops names and lineages; no option to add them was seen; warns it "will happily join taxa by their identifier even if they stem from different taxonomies". |

## 6. Output formats (only what was read)
| Format | What the sources show |
|---|---|
| **Kraken2 report** [read: manual] | Six tab-separated fields: percentage of fragments in the clade; clade fragments; fragments assigned directly; rank code; NCBI taxid; indented name. Rank codes U, R, D, K, P, C, O, F, G, S, plus a nearest-ancestor code with a distance number for other ranks (the manual's example is G2). No lineage string; hierarchy is only the indentation. Zero-count taxa are omitted unless `--report-zero-counts`. `--report-minimizer-data` gives eight fields. `--use-mpa-style` writes `d__Viruses|o_Caudovirales` style names; the manual is inconsistent about one versus two underscores. |
| **Bracken** [partial: README; sample file read in part] | Kraken-style report with the same six fields; the README says unclassified reads are not included and levels below the estimate level are not printed. The sample report nevertheless contains a `U 0 unclassified` line (observed discrepancy). Numbered rank codes such as G1, F1, O1, C1, C2, P1 appear in the sample. Not compatible with mpa-style reports. **`.bracken` table** [read: `sample_data/sample_output_species_abundance.txt`, raw file, 2026-11-25]: header `name, taxonomy_id, taxonomy_lvl, kraken_assigned_reads, added_reads, new_est_reads, fraction_total_reads`, seven tab-separated fields, one row per taxon at the chosen level only (this sample: 175 rows, all `S`). In every row `new_est_reads = kraken_assigned_reads + added_reads`; the fractions sum to 0.99992 (rounding), and there is no unclassified row. The README does not document these columns; they come from the sample file. **Observed in the sample report** [read: `sample_data/sample_output_bracken.report`, 968 rows, all six-field, no parse problems]: the report's own numbers do not reconcile. In 88 of the nodes, clade count exceeds direct plus the sum of the children's clade counts (never less; by 1 to 15, 176 reads in total); the root clade count is 26,241,408 while the species rows sum to 26,241,219. The cause was not investigated (rounding in Bracken's redistribution is a guess). The `.bracken` sample sums to 26,240,381 new reads, which matches neither report figure, so the two sample files may come from different runs (not checked). |
| **GTDB-Tk** [read: docs] | `*.bac120.summary.tsv` / `*.ar53.summary.tsv`: one row per genome, 20 columns; `classification` is one `;`-separated lineage with `d__ p__ c__ o__ f__ g__ s__` prefixes; empty ranks allowed (`g__`, `s__`); "Unclassified" values exist; N/A for empty fields. It lists genomes, not abundances, so it is not a profile. **Scope question.** |
| **sylph-tax** [read: docs] | `*.sylphmpa`: TSV, rows starting with `#` are comments; header lines include the sample and `Taxonomies_used`. Columns: `clade_name` (rank-prefixed names joined by `|`), `relative_abundance`, `sequence_abundance` (percentage of reads), `ANI`, `Coverage`. Percentages, not counts. **Parent rows are cumulative** [read: `sylph_tax/sylph_to_taxprof.py` on `main`, 2026-11-25]: for each genome the code walks the lineage and adds the genome's abundance to every ancestor prefix (`tax_abundance[cur_tax] += rel_abundance`, same for `seq_abundance`), so a parent row is the sum over its descendants, not a direct count. Empty lineage levels are written as `UNKNOWN`. Source code only; no real `.sylphmpa` file was read, and the wiki's MetaPhlAn-style `#mpa_v3_sylphmock` variant (with a taxid column) was seen in code but not checked against output. |
| **MetaPhlAn** | [read: `metaphlan/metaphlan.py` on `master`, 2026-11-25; **source code, not documentation and not a real output file**.] The wiki pages for 4 and 4.2 have no format section. Lines starting `#` are headers (database index, command line, `N reads processed`, a sample-id line). Default (`rel_ab`) columns: `#clade_name`, `NCBI_tax_id`, `relative_abundance`, plus `additional_species` unless group representatives are used. `rel_ab_w_read_stats` columns: `#clade_name`, `clade_taxid`, `relative_abundance`, `coverage`, `estimated_number_of_reads_from_the_clade` (reads or bases), with a `#Estimated reads mapped to known clades` header line. `clade_name` is the full lineage joined by `|`; `NCBI_tax_id` is a `|`-joined path of taxids, not one id. One row per clade at every level (`--tax_lev a`), written when coverage is above 0. An `UNCLASSIFIED` row with taxid `-1` is written unless `--skip_unclassified_estimation`. **Parent rows are cumulative**: a clade's coverage is the sum of its children's, and `relative_abundance` is `100 * coverage / total_ab` where `total_ab` sums only the leaf clades with coverage above 0 (values are then multiplied by the mapped fraction on output). Relative abundance is a percentage; read counts exist only in the `rel_ab_w_read_stats` table. Not checked: the exact rank letters and level naming in the shipped databases, older output versions (2, 3), and any real file. |
| **taxpasta standardise** [read] | `taxonomy_id`, `count`; unclassified is taxonomy_id 0. |
| **Krona text / XML** | See section 3. |

## 7. Visualisation literature [partial]
- Woodburn et al., *Interactive Visualisation of Hierarchical Quantitative Data: An Evaluation* (arXiv:1908.01277v3; [read: abstract and result sentences of the HTML full text, 2026-11-27]): a 6-person pilot compared four charts and the sunburst was the least preferred. The sunburst was not in the 12-person controlled study, where treemap was slower than icicle and a semicircular "sundown" chart on several tasks, less accurate on one (Friedman p = .0498) and less preferred than icicle (p = .0218); icicle and sundown did not differ significantly. Small study; not about taxonomy data. More on user needs: [chart-user-needs.md](chart-user-needs.md).
- Macquisten et al., *Evaluation of Hierarchical Visualization for Large and Small Hierarchies* (2020): found by the same search, abstract not read.
- Each Consensus search returned three papers, so this is not a systematic review.

## 8. What the evidence does and does not support
- "No taxonomy database" is not a general advantage. It removes a real problem only for taxid-only inputs (BLAST/MALT-style, Kaiju without its database) and for formats whose lineage must be rebuilt from taxids. For Kraken-family reports the tree is already in the file, and Krona's own `ktImportText` path needs no database.
- "Several samples in one HTML" is not new: `ktImportText` with several files (as taxprofiler uses it) and Krona 2.0 XML both do it.
- What the evidence does support: correct, tested conversion of Kraken-family reports; coverage of profilers that currently get no Krona chart; non-NCBI (GTDB) lineages; a maintained tool with tests; and a comparison view that does not rely on a radial layout.

## 9. Design implications
1. **The input report is the oracle.** The root total and each clade total in the chart must equal the numbers in the file, with all rows accounted for. Agreement with `kreport2krona.py` is not a correctness test while it has open count bugs; comparing with it is secondary and needs documented departures.
2. Do not treat names as unique keys (taxburst #69). Key nodes by taxid where present, otherwise by the full lineage path.
3. Handle explicitly: `U` and root rows, numbered rank codes, zero counts, 100% single-leaf reports, Bracken reports with or without an unclassified line, empty GTDB ranks, `NA` values.
4. Label units (counts, percent, relative abundance). Do not turn percentages into counts without a stated denominator. Check cumulative versus direct counts for every format before writing a summing rule.
5. Output must be one self-contained file with no external URLs. If Krona's JavaScript is reused, keep the BSD-3 notices.
6. Test the data model (parsed tree and totals) and add a headless-browser smoke test; do not test pixels.
7. A Kraken-style report can fail its own clade-sum check without being corrupt: the Bracken sample report does (section 6). A strict "clade = direct + children" error would reject real Bracken reports, so the check differs per format. Decided 2026-11-27: for Bracken reports a clade mismatch is a warning that carries the measured delta (no tolerance, counts unchanged); for Kraken2 reports it stays an error. The caller says which kind of report it is; it is not detected.
8. MetaPhlAn and sylph-tax parent rows are cumulative percentages, so a chart must use the row values at each level as given (or derive direct values by subtraction, stating that it does) and must not sum rows across levels.

## 10. Decisions and open questions
1. **Name.** Decided 2026-11-27: taxachitra. "Krona 2" was avoided because it would imply an official successor and collides with Krona's own "2.0" XML spec.
2. **Language and renderer.** Decided 2026-11-25: Python and a new renderer, built as the `chart` command (2026-11-28, unreleased).
3. **Scope:** whether GTDB-Tk genome tables count as input is open. A non-radial comparison view was agreed on 2026-11-27 as the cross-sample table (reported counts and percentages side by side, no differences or normalisation) and built on 2026-11-28 (chart-design.md); a difference view stays a non-goal.
4. **Licence:** BSD 3-Clause (chosen 2026-11-30). CLI: `check` and `chart` are designed and built (cli-check-design.md, chart-design.md). Repository: `github.com/dpatel511/taxachitra` (public, 2026-11-27).

## 11. Coverage limits
- Most web pages were read through a tool that can return automated summaries; items known to be affected are marked partial.
- Not opened: both 403 Biostars pages, KrakenTools #34 and #2, taxprofiler #775 and #776, and most of the many nf-core issues that match the word "krona".
- Not verified: any real `.sylphmpa` output file (its format above comes from source code); MetaPhlAn output other than the four profiles below; the cause of the Bracken sample's count mismatches; Recentrifuge's CDN behaviour; taxburst template (about 18% unread); the second Consensus paper.
- No other tool has been run or benchmarked, except Krona for the MetaPhlAn comparison below. This project's own `chart` command was measured on synthetic reports only (README, "Measurements"). Bracken's `sample_output_bracken.report` run through `check` (raw file from `master`, fetched 2026-11-27, 50,856 bytes, SHA-256 `334a923c7f6fb53bda8ea64f43eaedc7d6b2123918f5b3e82857f279a77f475d`, not committed): 968 lines, all used; 88 clade mismatches summing to 176 (each 1 to 15), reported as warnings in Bracken mode and errors otherwise; no other problems.
- Real Kraken2 reports run through `check --format kraken2` on 2026-11-27, from `github.com/MultiQC/test-data` (`main`, `data/modules/kraken`, MIT licence), not committed. The folder README gives Kraken2 v2.0.8_beta and a `--report` command for `sample1` (human database); `sample2.kraken2.report.txt` is not described under that file name.
  - `v2.0.8_beta/sample1.kraken2.report.txt` (2,116 bytes, SHA-256 `1269c40799f51955036e14a3fe6beb394216b956be75895ac5bd05e256ecd952`): 33 rows, all used, no errors or warnings; total 1,360,552 (unclassified 1,356,396); numbered ranks up to `P9`; depth up to 31.
  - `v2.0.8_beta/sample2.kraken2.report.txt` (3,040 bytes, SHA-256 `44b5e4270b373619fc7e60272bcf0252705ef2fa9d43aa3f5a2610166ab17a84`): 61 rows, all used, no errors or warnings; total 1,360,552 (unclassified 3,628).
  - For both, every parsed column equals the raw column, and the sum of direct counts over all rows equals the sum of the top-level clade counts.
  - `v2.1.1/metagenome-with-minimizers.kreport.txt` (1,213 bytes, SHA-256 `a61d9bee210239786134901ea349e2347b9d163bf6c76c5f7323c931cec51d5b`; eight columns): rejected with exit status 1, 22 `field_count` errors and one `empty_report`.
  - Not covered by these files: `--report-zero-counts` rows (none present), CRLF line endings, large reports, and any Kraken2 version other than v2.0.8_beta for the six-column format.
- The same four files run through `chart` on 2026-11-28 (SHA-256 and sizes rechecked first; all equal the values above). Each file was compared with a separate parse of its raw text (split on line feeds and tabs, parent taken from the indentation, no code shared with the parser):
  - Bracken's sample report, `--format bracken`: exit status 0, one quiet warning line (88 `clade_mismatch`, summed delta 176). All 968 embedded rows equal the file in taxid, name, rank code, parent line, clade count, direct count and line number; the embedded SHA-256, total 26,667,003 and unclassified 425,595 equal the file's. With `--format kraken2`: exit status 1, 88 errors, no HTML written.
  - `sample1` and `sample2`, each alone and both in one chart: exit status 0, no warnings; all 33 and 61 rows equal as above; totals 1,360,552 each, unclassified 1,356,396 and 3,628.
  - `metagenome-with-minimizers.kreport.txt`: exit status 1, no HTML written.
  - Opened in headless Chromium (Playwright 1.65.2, headless shell 159.0.8154.6): each page shows the total and unclassified count above for every sample, the check line ("968 of 968 lines used, 88 warnings" for Bracken), and, for the two-sample chart, both totals in the cross-sample table's heads; no console or page error, and no request other than the file itself. No chart file contains an `http://` or `https://` reference apart from the SVG namespace.
- Four real MetaPhlAn profiles run through `check --format metaphlan` and `chart --format metaphlan` on 2026-11-29 (SHA-256 rechecked against [metaphlan-design.md](metaphlan-design.md), "Evidence"; not committed): `lil_bub_pe_SRR22078166` from MultiQC/test-data (MIT), and `ERR7569997`, `MOCK_001_Illumina_Hiseq_3000` and `MOCK_002_Minion_R9` from taxprofiler/taxpasta's test data (Apache-2.0). Each embedded row was compared with a separate parse of the file text (clade name, line, value as written, taxid path, additional species, parent), with placeholders, rounding and mismatches recomputed there with exact decimals:
  - `lil_bub`: 166 rows, all equal; no warnings; 12 rows differ from the rows beneath them by rounding only (largest 0.00001).
  - `ERR7569997` (`mpa_vOct22`): 1,111 rows, all equal; 27 groups with no row of their own, 2 mismatches (`k__Bacteria` −0.00063, `p__Firmicutes` −0.00247), 2 family rows with nothing beneath them; 18 rows differ by rounding only (largest 0.00002).
  - `MOCK_001`: 206 rows, all equal; 3 rounding rows. `MOCK_002`: one row, `UNKNOWN` at 100.0.
  - Each chart, and one chart of `lil_bub` with `ERR7569997`, opened in headless Chromium (Playwright 1.65.2, headless shell 159.0.8154.6) with the total from the file in the header, no console or page error and no request other than the file; no `http://` or `https://` reference apart from the SVG namespace.
  - Compared with Krona on 2026-11-29: the same four files through MetaPhlAn's own converter, `metaphlan/utils/metaphlan2krona.py` (MetaPhlAn commit `612a852fa5ed`, 1,610 bytes, SHA-256 `a6808bdb…de6d3b`), then Krona 2.8.1's `ktImportText` (`KronaTools-2.8.1.tar`, 852,992 bytes, SHA-256 `f3ab44bf…a6bfd10`, installed with `./install.pl --prefix` under WSL 2, Ubuntu 24.04.1, Perl 5.38.2, Python 3.12.3). What the Krona charts show, read from the tree embedded in each HTML file:
    - The converter writes each species' taxid as the first lineage column, so the top level of every chart is one wedge per species, named by its taxid (64 of 64 wedges for `lil_bub`, 48 of 48 for `MOCK_001`, 60 of 62 for `ERR7569997`, where 2 species have no taxid). No wedge holds a whole kingdom or phylum; a parent's value is recovered only by adding its species across those wedges, and then equals the file's value to within 0.00003.
    - Rows not shown: the unclassified row (the `MOCK_002` chart is empty: its only row is `UNKNOWN` at 100.0), the 229 `t__` rows of `ERR7569997` (the converter stops at the first `t__` line) and the 6 class, order and family rows of `ERR7569997` with no species beneath them.
    - Each Krona HTML file contains a reference to `http://marbl.github.io/Krona/img/logo-med.png`; no request was seen when opening it in headless Chromium.
  - Sizes and times on the same machine (Intel Core i5-13500H, Windows 11, WSL 2), medians of 5 runs with range. Writing is one whole process per tool from the profile to HTML: Krona's path is `python3 -I metaphlan2krona.py` then `ktImportText`; taxachitra is `python3 -m taxachitra chart --format metaphlan`, both under WSL. Opening is `page.goto` to the load event in Playwright 1.65.2, headless shell 159.0.8154.6, on Windows.

    | File | Krona write | taxachitra write | Krona HTML | taxachitra HTML | Krona open | taxachitra open |
    |---|---|---|---|---|---|---|
    | `lil_bub` | 0.071 s (0.065-0.095) | 0.380 s (0.349-0.921) | 273,878 B | 162,007 B | 0.042 s | 0.082 s |
    | `ERR7569997` | 0.095 s (0.066-0.107) | 0.435 s (0.342-0.516) | 339,867 B | 325,325 B | 0.059 s | 0.104 s |
    | `MOCK_001` | 0.069 s (0.061-0.085) | 0.317 s (0.276-0.386) | 262,058 B | 155,746 B | 0.037 s | 0.091 s |
    | `MOCK_002` | 0.070 s (0.055-0.085) | 0.458 s (0.298-0.556) | 226,412 B | 114,415 B | 0.034 s | 0.055 s |

    On these small files Krona's path writes and opens faster; taxachitra's files are smaller. These numbers say nothing about large files, other machines or other browsers.

## Sources
- Krona paper: https://pmc.ncbi.nlm.nih.gov/articles/PMC3190407/ ; wiki: https://github.com/marbl/Krona/wiki (Installing, Importing-text-and-XML-data, Krona-2.0-XML-Specification, KronaTools) ; issues: https://github.com/marbl/Krona/issues ; commits: https://github.com/marbl/Krona/commits/master
- taxburst: https://github.com/taxburst/taxburst , https://taxburst.github.io/taxburst , https://pypi.org/project/taxburst/
- taxplore: https://github.com/markschl/taxplore
- Recentrifuge: https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1006967 , https://github.com/khyox/recentrifuge/wiki
- Pavian: https://academic.oup.com/bioinformatics/article/36/4/1303/5576250
- KrakenTools issues: https://github.com/jenniferlu717/KrakenTools/issues?q=kreport2krona
- taxprofiler: https://github.com/nf-core/taxprofiler/issues/746 , https://github.com/nf-core/taxprofiler/blob/dev/subworkflows/local/visualization_krona/main.nf
- Formats: https://github.com/DerrickWood/kraken2/wiki/Manual , https://github.com/jenniferlu717/Bracken , https://ecogenomics.github.io/GTDBTk/files/summary.tsv.html , https://sylph-docs.github.io/sylph-tax-output-format/ , https://taxpasta.readthedocs.io/en/latest/
- Visualisation: Woodburn et al. 2019 via https://consensus.app/papers/details/w:9fbc5a9a-7fa8-418b-b209-ad0f5dfa25d4/ ; Macquisten et al. 2020 (id w:2552ca4e-3486-487c-ad24-f6dc7220392d)
- Community (search results only): https://www.biostars.org/p/9489331 , https://www.biostars.org/p/9487977 , https://help.galaxyproject.org/t/different-totals-depending-on-database-used-for-krona-pie-chart/13874 , https://telatin.github.io/microbiome-bioinformatics//Kraken-to-Krona/
