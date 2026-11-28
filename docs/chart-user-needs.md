# What people ask of taxonomic charts and reports

Collected 2026-11-27 to inform the chart design.

## How to read this

- **Issues** are GitHub issue reports. 531 were retrieved from `marbl/Krona`, `taxburst/taxburst`, `fbreitwieser/pavian`, `khyox/recentrifuge` and keyword searches of `MultiQC/MultiQC`, `nf-core/taxprofiler` and `jenniferlu717/KrakenTools`. Titles were scanned; a hand-picked set of about 60 was opened, reading excerpts of the body and of at most the first three comments.
- An issue shows that someone asked. It does not measure how many users want it. The selection was not systematic.
- **Literature** items marked *(summary)* were seen only through automated summaries or abstracts and have not been re-read.
- No user study of hierarchical charts on taxonomic or metagenomic data was found in a short search (five queries). The evidence does not establish which layout is better.

## Needs seen in issue reports

| Need | Reports | Notes |
|---|---|---|
| Several samples in one file | Krona #3, #32, #96, #125; taxburst #46 | One taxburst commenter says they maintain a copy of Krona's `multiView` branch for this |
| Compare samples | Krona #116; taxburst #47 | Asks to see differences and what is shared |
| Export figures that works | Krona #5, #25, #71, #83, #85, #160, #167, #180, #193; Pavian #7; Recentrifuge #3 | Mostly reports of Krona's snapshot button failing in browsers (titles); comments on #167 mention falling back to screenshots and PDF printing |
| Get the numbers out | Krona #41, #128, #173; Pavian #3; Recentrifuge #41 | A Krona maintainer wrote on #41 that export "has been a common request for a while" |
| Counts, not only percentages | Krona #80, #30; Pavian #67, #104, #135 | Also the reverse: percentages where only counts are shown |
| Say what each number is | Krona #115 (what "Total" refers to); Pavian #89 (clade against taxon counts), #42 (direct counts in comparison) | |
| Say what "no hits", "unassigned" and "other" mean | Krona #6, #107, #172, #181 | #172 asks to hide the "no hits" wedge |
| Do not hide levels unannounced | Krona #175, #182 | A commenter on #175 explains that a `collapse` box, ticked by default, hid levels that users thought were missing |
| Control depth and rank | taxburst #52; Krona #19 | |
| Readable labels, nothing cut off | Pavian #78, #103 | Sankey nodes and species labels off screen |
| Colour that can be changed and read by colour-blind readers | Krona #147 (journal editor's request), #14; Pavian #120 | |
| Case-insensitive search | Pavian #101 | |
| One file that stays usable at size | Krona #37 (1.9 million side files), #92; Recentrifuge #38 (HTML too large) | MultiQC #3413 reports about 2 GB of browser memory for its own reports |
| Embed in other pages | Krona #109 | |
| Cope with unusual reports | MultiQC #1440, #1753, #1637, #1379; Pavian #131 | No unclassified reads, only unclassified reads, empty report, minimizer columns |

## Literature and guidance

| Source | Finding | Weight here |
|---|---|---|
| Woodburn et al. 2019, arXiv:1908.01277 (abstract and result sentences read) | A 6-person pilot ranked the sunburst least preferred. The 12-person study, without sunburst, found treemap slower than icicle and a semicircular chart on several tasks, less accurate on one (p = .0498), and less preferred than icicle (p = .0218). Icicle and semicircular did not differ significantly | Weak: small, not taxonomy data |
| Ondov et al. 2011 (Krona paper) | Radial charts make comparing many samples difficult; heatmaps and differential bar charts suit that better | Authors' own caveat |
| de Vries et al. 2021, ESCV recommendations, https://hdl.handle.net/1887/3249096 *(summary)* | For clinical virology: judge hits by how reads are distributed across the genome, not by counts alone; check negative controls; report tool and database versions and parameters; keep clinician reports compact | Expert guidance, virus-specific |
| KrakenUniq paper, PMC6238331 *(summary)* | Report unique k-mers beside reads; some true pathogens had very few reads | Needs data a six-column report lacks |
| Pavian, Recentrifuge, IDseq, Metabuli App, TaxonReportViewer *(summary)* | Offer cross-sample tables or comparison views, search, filtering and export | Tool authors' choices, not measured demand |

## What this does and does not support

**Reasonably supported:** counts and percentages with their meaning stated; unclassified reads visible and explained; no silently hidden levels; working figure and table export; several samples in one file.

**Wanted but outside the agreed scope:** difference views, thresholds and filtering, negative-control handling.

**Not available from a Kraken2 or Bracken report:** genome coverage and unique k-mers, so the chart cannot judge whether a hit is real and should not suggest that it has.

**Not established:** that any one chart layout is better for this data.
