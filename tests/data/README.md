# Test data

`synthetic_basic.kreport` is hand-written (synthetic), not output of any Kraken2 run. Layout follows the six-field format in docs/research.md section 6; the taxids are illustrative. Totals are chosen by hand: 1000 fragments (200 unclassified, 800 root), so each clade count can be checked against the file by inspection. No licence or fetch date applies because it is not third-party data.

No real Kraken2 report has been used in tests yet.

`synthetic_basic.metaphlan` is hand-written (synthetic), not output of any MetaPhlAn run. Its layout follows four real MetaPhlAn profiles described in docs/metaphlan-design.md (header lines, then `clade_name`, `NCBI_tax_id`, `relative_abundance`, `additional_species`); the taxids are illustrative. Values are chosen so that every number can be checked by hand: top-level rows sum to 100.00000; `k__Bacteria` and `p__Firmicutes` differ from the rows beneath them by 0.00001 (rounding only); `k__Archaea|p__Euryarchaeota` has a row beneath it but none of its own.
