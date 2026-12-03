# json-formatter

A small, dependency-free CLI that validates, pretty-prints, minifies, and sorts JSON. Reads from a file or stdin, writes to stdout.

## Requirements

- Python 3.10+
- No third-party dependencies (stdlib only)

## Usage

```bash
# Pretty-print a file (2-space indent by default)
python json_formatter.py data.json

# Pretty-print from a pipe
cat data.json | python json_formatter.py

# Minify
python json_formatter.py data.json --minify

# Sort object keys alphabetically
python json_formatter.py data.json --sort-keys

# Custom indent
python json_formatter.py data.json --indent 4

# Combine flags
cat data.json | python json_formatter.py --minify --sort-keys

# Validate only (no output; exit 0 = valid, 1 = invalid)
python json_formatter.py data.json --check
echo '{"a": 1}' | python json_formatter.py --check && echo OK

# JSON Lines mode: one JSON document per line
printf '{"a": 1}\n{"b": 2}\n' | python json_formatter.py --jsonl
printf '{"a": 1}\n{"b": 2}\n' | python json_formatter.py --jsonl --minify
printf '{"a": 1}\nnot json\n{"b": 2}\n' | python json_formatter.py --jsonl
python json_formatter.py data.jsonl --jsonl --check
```

## JSON Lines mode (`--jsonl`)

With `--jsonl`, the input is treated as JSON Lines: one JSON document per
line, each formatted independently (same `--minify`, `--sort-keys`, and
`--indent` flags apply to every line).

- **Blank lines are skipped** silently (including a trailing newline).
- **A bad line does not abort the file.** It is reported on stderr with its
  line number and processing continues with the next line:

  ```
  error: line 2: invalid JSON: Expecting value: line 1 column 1 (char 0)
  ```

  The exit code is 1 if any line was invalid, 0 if all lines were valid —
  valid lines are still printed even when another line fails.
- **An empty or blank-only input is valid** in JSONL mode (zero documents,
  no output, exit 0).
- With `--check`, nothing is printed; exit 0 means every line is valid.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success (or valid JSON with `--check`) |
| 1 | Invalid JSON, or input could not be read (in `--jsonl` mode: at least one line invalid) |
| 2 | Bad argument (e.g. negative `--indent`) |

Invalid JSON produces a clean one-line error on stderr, e.g.:

```
error: invalid JSON: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)
```

## Honest limits

- **Single JSON value only in normal mode.** Input must be one complete JSON document; use `--jsonl` for newline-delimited JSON (one document per line).
- **No comments or trailing commas.** Strict JSON only — JSONC/JSON5 input is rejected.
- **Whole document in memory.** The entire input is read and parsed at once, so very large files (multiple GB) may use a lot of RAM.
- **Duplicate keys are silently collapsed.** Like Python's `json` module, if an object contains the same key twice, only the last value is kept.
- **Numbers are parsed as Python `int`/`float`.** Extremely large integers keep full precision, but very precise decimals may lose precision when re-serialized as floats.
- **No in-place editing.** Output always goes to stdout; use shell redirection (`> out.json`) to save it.
