# taxachitra

Check taxonomic profiler reports against their own numbers.

Interactive, standalone HTML charts of those reports are planned. **No chart exists yet.**

Early and unreleased (version 0.0.0): not on PyPI or Bioconda. No licence has been chosen, so no permission to reuse the code is granted yet.

## What works

One command, `check`, for Kraken2 reports (six columns, from `--report`) and Kraken-style reports written by Bracken. For every report it:

- counts each line as used, blank or rejected, and says why a line was rejected;
- builds the taxonomy tree from the indentation, keyed by taxid;
- verifies that each clade count equals its direct count plus its children's clade counts;
- warns when a percentage disagrees with its counts.

No count is changed or filled in.

## Run it

There is nothing to install. The command uses only the Python standard library; run it from the repository root.

```bash
PYTHONPATH=src python3 -m taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
```

In PowerShell:

```powershell
$env:PYTHONPATH='src'; python -m taxachitra check --format kraken2 tests/data/synthetic_basic.kreport
```

Output, on stderr:

```text
tests/data/synthetic_basic.kreport: ok; lines total=10 used=10 blank=0 rejected=0; total=1000 unclassified=200; errors=0 warnings=0
```

## Options

```
taxachitra check --format {kraken2,bracken} [--json PATH|-] [--quiet] FILE...
```

| Option | Meaning |
|---|---|
| `--format` | Required. Applies to every file in the run. |
| `--json PATH` | Write a JSON summary (`format_version` 1) to a new or regular file, or to stdout with `-`. |
| `--quiet` | Print errors, plus one warning count line for each file with warnings. |

| Exit status | Meaning |
|---|---|
| 0 | No errors; warnings are allowed |
| 1 | Invalid input |
| 2 | Usage error |
| 3 | Runtime failure, such as a file that cannot be read |

### Bracken reports

A report written by Bracken need not add up: in the sample report shipped with Bracken, some clade counts are larger than direct plus children. With `--format bracken` such a mismatch is a warning that states the difference. With `--format kraken2` it is an error. The format is never guessed.

## Not supported

Eight-column `--report-minimizer-data` reports, `--use-mpa-style` reports, Bracken's `.bracken` table, other profilers, standard input and compressed files. Each report is held in memory.

## Testing

Tested with Python 3.13 on Windows and Python 3.12 on Linux. The automated tests use synthetic data. Two real Kraken2 v2.0.8_beta reports and Bracken's sample report were also run by hand; see section 11 of [docs/research.md](docs/research.md).

```bash
python3 -m pip install pytest
python3 -m pytest
```

## Background

[Krona](https://github.com/marbl/Krona) (Ondov, Bergman and Phillippy, *BMC Bioinformatics* 12:385, 2011) draws interactive hierarchical charts of such data. taxachitra is an independent project, not affiliated with Krona.

- [Research notes](docs/research.md)
- [Design of `check`](docs/cli-check-design.md)
