# Design: CLI with subcommands, first command `check`

Dated 2026-11-27. Status: **approved 2026-11-27**, including the items listed as proposed below. `check` is built and was run on two real Kraken2 v2.0.8_beta reports on 2026-11-27 (research.md section 11).

The command is `taxachitra` (name chosen 2026-11-27).

## Intent

Let someone, or a pipeline, ask whether a Kraken2 or Bracken report reconciles with its own numbers, before any chart exists. The input report is the reference: every line is counted and no count is changed.

## What is decided and what is proposed

| Item | State |
|---|---|
| Subcommands | Decided |
| Clade-sum mismatch: warning with delta for a declared Bracken report, error otherwise | Decided |
| Python; a new renderer later | Decided |
| Everything under "Behaviour of `check`" | Proposed |
| Whether replacing `kreport2krona.py` in pipelines is a goal | Open. Does not affect `check`; if yes, `krona-text` is built before `chart` |

## Goals

- `check` over one or more report files, using the existing parser.
- Human-readable diagnostics, a versioned JSON summary, and stable exit statuses.

## Non-goals

`chart`, `krona-text`, an installable package or console script, reading stdin, compressed input, format detection, minimizer-data or mpa-style reports, other profilers, a licence.

## Approaches considered

| Approach | Trade-off | Outcome |
|---|---|---|
| Subcommands (`taxachitra check`, later `taxachitra chart`) | Slightly longer to type; each command has one job and later commands leave earlier ones unchanged | **Chosen** |
| One command with output flags | Short, but behaviour depends on which flags are present, and flags accumulate | Rejected |
| Drop-in for `kreport2krona.py` | Easy to swap into pipelines, but ties the interface to a tool whose arguments have not been read | Not chosen; could be added as a subcommand |

## Behaviour of `check`

```
taxachitra check --format {kraken2,bracken} [--json PATH|-] [--quiet] FILE...
taxachitra --version
taxachitra -h | --help
taxachitra check -h
```

### Arguments

- `--format` is required. It applies to every file in the run, so mixed sets need two runs. `bracken` maps to `read_report(path, bracken=True)`.
- `--json PATH` writes the summary to a file; `--json -` writes it to stdout. A file is written to a temporary file in the same directory and renamed, so it is complete or absent. An existing output file is replaced. If `PATH` is one of the inputs, that is a usage error and nothing is read or written.
- Added after review, 2026-11-27: `PATH` must be a regular file or not exist. A directory, device, FIFO or symbolic link is a usage error, because renaming over it would destroy it (as root, even `/dev/null`).
- Added after review, 2026-11-27: a count above 2^63 - 1 rejects the row (`bad_number`).
- Added 2026-11-30: counts and taxids are ASCII digits only; a percentage is ASCII digits with optional spaces before it and an optional fraction. A sign, underscore, other space, `nan`, `inf`, exponent or a digit from another script rejects the row (`bad_number`). Before this, Python's `int()` and `float()` read `1_000` as 1000 and accepted `+5` and `nan`.
- Added 2026-11-30: a report may have eight fields (`--report-minimizer-data`). The fourth and fifth, the minimizer counts, must be whole numbers and are not kept; one `minimizer_columns` warning for the whole file says so. Every row of a file must have the field count of its first row (`field_count`).
- Added 2026-11-30: `--format centrifuge` reads `centrifuge-kreport` output (docs/centrifuge-design.md): six fields only, rank codes U, D, K, P, C, O, F, G, S and `-`, root expected as `-`, mismatches are errors. Under `kraken2` and `bracken` the rank code `-` stays `unknown_rank`, with a message naming `--format centrifuge`.
- Added 2026-11-30: when a row is rejected and its indentation is known, every row beneath it is rejected as `parent_rejected` (naming the first rejected line) until a row at the same or a shallower depth, and its parent row is not checked against its children (`clade_mismatch`). Before this, such a row could be attached to an earlier row at the rejected row's depth, which then failed `clade_mismatch` although the file's numbers for it were right.
- Options are validated before any file is read.

### Streams

- stdout: only help, version, and the JSON when `--json -` is given.
- stderr, per file: one line per problem (`path:line: severity code: message`, without `:line` for whole-report problems), then one summary line with status, lines total/used/blank/rejected, total, unclassified, and error and warning counts. The wording of these lines is not a stable interface; the JSON is.
- `--quiet`: drops warning lines and the summary line. Errors are still printed. **A file with warnings still prints one line** giving the number per code and, for clade mismatches, the summed absolute delta, so a Bracken report that does not reconcile is never silent.

### Exit statuses

| Status | Meaning |
|---|---|
| 0 | Every file read; no errors (warnings allowed) |
| 1 | Invalid input: at least one error problem, including a line that is not valid UTF-8 |
| 2 | Usage error (missing or bad arguments); usage is printed to stderr |
| 3 | Runtime failure: a file cannot be opened or read, the JSON cannot be written, or an unexpected internal error (traceback on stderr) |

All files are processed even if one fails. The highest status across files is returned.

A percentage that disagrees with its counts stays a warning, as in the parser: the counts are the reference and the percentage is rounded from them.

### JSON summary, `format_version` 1

```json
{
  "format_version": 1,
  "tool_version": "0.0.0",
  "inputs": [
    {
      "path": "sample.report",
      "format": "bracken",
      "status": "ok",
      "lines": {"total": 968, "used": 968, "blank": 0, "rejected": 0},
      "total": 26667003,
      "unclassified": 425595,
      "errors": 0,
      "warnings": 88,
      "problems": [
        {"line": 4, "severity": "warning", "code": "clade_mismatch",
         "delta": 7, "message": "..."}
      ]
    }
  ]
}
```

The example shows one of the 88 problems of Bracken's sample report; real output lists all of them.

- `path`: as given on the command line. `inputs` is in command-line order.
- `status`: `ok`, `invalid` or `unreadable`.
- `total`: the sum of the clade counts of the top-level rows that were used (`Report.total`), including the unclassified row. It is not the root row's count. In an `invalid` file it covers only the used rows.
- `unclassified`: clade count of the taxid 0 row, or `null` if there is none. Never 0 to mean absent.
- `line` and `delta` are `null` when they do not apply.
- For an `unreadable` file, `lines`, `total` and `unclassified` are `null`, and `problems` holds one error with code `unreadable`.
- Any change to the fields increases `format_version`.
- No unit field in version 1: the Kraken2 manual gives fragments, but the unit of a Bracken report has not been verified. Open.

## How it runs for now

Added 2026-12-01: `pyproject.toml` defines the package and a `taxachitra` command (`taxachitra.cli:main`); with `src` on `PYTHONPATH` it also runs as `python -m taxachitra check ...`. `--version` prints `taxachitra X.Y.Z`; the value comes from `taxachitra.__version__`, which also fills `tool_version` and the package version. It was `0.0.0` until the first release, 0.1.0.

Standard library only (`argparse`, `json`).

## Done when

Tests, listed by name by the runner, show:

1. Each exit status (0, 1, 2, 3) from a case that causes it, including at least one run through `python -m` in a subprocess.
2. stdout is empty unless `--json -`, help or version is requested.
3. The JSON parses, carries `format_version` 1, and its line counts and totals equal hand-written values for the synthetic inputs.
4. With several files, all are processed and the highest status is returned.
5. `--quiet` still prints errors and the warning count line.
6. `--json` naming an input file leaves that file unchanged.
7. A failed JSON write leaves no partial file.

Before `check` is called usable on Kraken2 input, a real Kraken2 report must be run through it. Met on 2026-11-27 for v2.0.8_beta only; the files and limits are in research.md section 11.

## Not fixed by this design

Module layout inside the package, the wording of stderr lines and help text.
