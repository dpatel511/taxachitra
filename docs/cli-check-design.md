# Design: CLI with subcommands, first command `check`

Dated 2026-11-27. Status: **approved 2026-11-27**, including the items listed as proposed below. `check` is built and was run on two real Kraken2 v2.0.8_beta reports on 2026-11-27 (research.md section 11).

This is the design as approved. Later changes are in the dated notes in the first section and in later designs: `--format centrifuge` ([centrifuge-design.md](centrifuge-design.md)), and `--format metaphlan` with the JSON summary's `format_version` 2 ([metaphlan-design.md](metaphlan-design.md)). The [README](../README.md) describes the released program, including every problem code.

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
- Added 2026-12-01: an empty `PATH`, or one whose directory does not exist, is a usage error (status 2) found before any report is read; before this it was found only when writing, after every report was read, as status 3. A write that still fails is status 3.
- Added 2026-12-01: when writing to stdout fails (a closed pipe, a full device), stdout is pointed at the null device before status 3 is returned, so Python's flush at exit cannot fail again and turn the status into 120.
- Added 2026-12-01, `chart`: `-o` and `--json` can be two spellings of one new file that compare different until the file exists (a trailing dot on Windows, letter case on a case-insensitive file system). After the chart is written and before the JSON, the two paths are compared as files; if they are one, the chart is kept, no JSON is written and the status is 2.
- Added 2026-12-01: a row rejected as `bad_encoding` has a known indentation (spaces are readable around a bad byte), so the rows beneath it are rejected as `parent_rejected` and its parent is not checked against its children, as for other rejected rows. Before this, the rows beneath it were attached to the previous row at its depth, which then failed `clade_mismatch`. A non-UTF-8 row inside a rejected subtree is reported as `bad_encoding`, not `parent_rejected`.
- Added 2026-12-01: a rejected row deeper than any row before it allows (`indent_jump`, or any rejected row at such a depth) leaves the deepest row above it unchecked against its children, because the missing count lies in that row's subtree. Before this, that row failed `clade_mismatch`.
- Added 2026-12-01: a row with an odd indentation (`odd_indent`, or any other rejected row indented by an odd number of spaces) is at depth floor(n/2) or ceil(n/2). It starts no `parent_rejected` cascade; the possible parents at both depths are not checked against their children; and rows on the stack deeper than ceil(n/2) - 1 are closed, so a later deeper row is not attached to a row before it. Before this, the row was taken to be at floor(n/2), so a correct sibling at ceil(n/2) could be rejected as `parent_rejected` and its parent fail `clade_mismatch`.
- Added 2026-12-01: a taxid above 2^63 - 1 rejects the row (`bad_number`), as a count does, and a count or taxid with more digits than Python converts gets the same message instead of Python's own text. A percentage too large to read as a finite number (hundreds of digits) rejects the row (`bad_number`); before this it was read as infinity.
- Added 2026-12-21 (#67): a file that starts with a UTF-16 byte order mark (LE or BE) is one `bad_encoding` error on line 1 that names UTF-16; its lines are counted, all as rejected, and no row is read.
- Added 2026-12-27 (#65): a row with 6 or 8 fields ends with its name in both layouts, so a row of one layout in a file of the other (`field_count`) has a known indentation and is treated as other rejected rows: the rows beneath it are rejected as `parent_rejected` and its parent is not checked against its children. A row with any other field count has no known name field and so no known depth: it starts no cascade, and no row then open above it is checked against its children. Before this, both kinds started no cascade and checked every row, so the rows beneath them were attached to a previous row, which then failed `clade_mismatch`.
- Added 2026-12-27 (#64): the unclassified row is the first top-level row with rank code `U`, whatever its taxid. Before this it was the first row with taxid 0 at any depth or rank.
- Added 2026-12-27 (#66): the JSON summary is written with LF line endings on every platform, to a file and to stdout, as the chart is. Before this it had CRLF on Windows.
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
- `unclassified`: clade count of the first top-level `U` row (taxid 0 in Kraken2, Bracken and Centrifuge output), or `null` if there is none. Never 0 to mean absent.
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
