# Design: rows that repeat their parent's value

Dated 2026-12-01. Status: **approved and built 2026-12-01** on branch `feat/chains`. Related: [chart-design.md](chart-design.md).

## Problem

Found in a first-use walkthrough of charts made from real reports (research.md section 11): a run of rows that each hold almost all of their parent fills the six opening columns before the first row that splits, so the first view shows the same number six times.

- MetaPhlAn `mpa_vOct22` profile `ERR7569997`: the six rows from `c__CFGB8514` down to `t__SGB37835` (class to strain level) all hold 24.16898. Each is the only row beneath the one before, and none has a value of its own. The same happens for every SGB lineage in the file and deeper in the tree, not only at the top.
- Bracken 2.6.0 sample report (MultiQC test data): root 1,188,381, then cellular organisms, Bacteria, Proteobacteria, Gammaproteobacteria, Enterobacterales, Enterobacteriaceae and Salmonella from 1,188,380 down to 1,176,144. The first row that splits its count is not visible until the ninth column. The numbers are close but not equal, and most rows have tiny siblings.

## Decided

- Merge chains whose values are exactly equal, and choose the opening number of columns from the report (2026-12-01).

## Proposal

### 1. Equal chains become one box

- A **chain** is a run of rows v0, v1, …, vk (k ≥ 1) in the view tree where each vi before vk:
  - has exactly one row beneath it, vi+1;
  - has a value equal to vi+1's, and a drawn size equal to vi+1's;
  - has no direct count, no unaccounted or hidden counts, no mismatch and no warning.
- So every row in the chain has the same value, and merging loses no number. Equal drawn sizes alone are not enough: a MetaPhlAn row that differs from its only child by rounding only (for example 89.99999 above 90.00000) is drawn at the child's size, and is not merged (added 2026-12-01). Placeholders (MetaPhlAn groups with no row in the file) are never part of a chain: they have no value.
- A chain is drawn as **one box in one column**:
  - its label is the names joined by " › ";
  - if they do not fit, the label is the first and last name with the number of levels between them, "CFGB8514 › … › SGB37835 (6 levels)";
  - its value line is the value of the chain;
  - the next column holds vk's children.
- Columns then count branching levels, not rows. A row's column can differ from that of a row at the same depth elsewhere; the note above the chart says so when a chain is drawn.
- **Clicking** the box zooms to vk, and the breadcrumb lists every member.
- **The tooltip and the details panel** list every member, with rank, taxid, line and value (the details give each member's name and value). The table is unchanged: every row keeps its own line there.
- **The search status** counts every matching row in a drawn box, so each member of a chain counts once.
- **The thin-row note** finds a top-level row's box by the chain's first member, and **the caption's selected row** is the row selected, not the chain's last member.
- **Search** marks the box if any member matches.
- **The exported figure's caption** says how many chains were merged.
- Chains are found in the view tree, so the main-ranks switch first hides rows, then merges what remains equal.
- It is always on, with no new control. A switch to turn it off can be added later if needed.

### 2. Opening number of columns

- From the largest top-level row, follow the largest row beneath each row until one of two things happens:
  - a row whose largest child holds less than 90% of it (the first real split);
  - a row with nothing beneath it.
- Count columns along that path after chains are merged. The opening number of columns is enough to show that row and two levels beyond a split, between 6 and 12.
  - Bracken sample report: Salmonella enterica, a row with nothing beneath it, sits in the ninth column, so 9 columns.
  - Reports that split early keep 6.
- It is computed once, from the first sample, when the page opens. **Reset** returns to it. Switching samples does not change it, and the Columns box still overrides it.

## Tests

- Model:
  - a chain is merged only when values and sizes are equal (not when a value differs by rounding only);
  - it is not merged when there is a direct count, a mismatch, a second child or a placeholder;
  - every member is listed;
  - the next column holds the last member's children;
  - the main-ranks view merges after hiding.
- Page:
  - the label and its shortened form;
  - a click zooms to the last member;
  - search marks the box;
  - the tooltip, details and caption.
- Opening columns:
  - the Bracken-shaped synthetic report opens at 9;
  - an early split opens at 6;
  - the cap is 12;
  - Reset returns to the computed value.
- Real files by hand: the MetaPhlAn `mpa_vOct22` profile and the Bracken sample report, before and after.

## Not covered

- Chains whose values are close but not equal (Bracken's): drawn as now, made visible by the opening column count.
- Choosing columns again on sample switch or window resize.
