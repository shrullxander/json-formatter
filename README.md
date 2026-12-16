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

# Syntax-highlighted output (ANSI colours; NO_COLOR disables)
python json_formatter.py data.json --color
python json_formatter.py data.json --color | less -R

# Validate only (no output; exit 0 = valid, 1 = invalid)
python json_formatter.py data.json --check
echo '{"a": 1}' | python json_formatter.py --check && echo OK

# JSON Lines mode: one JSON document per line
printf '{"a": 1}\n{"b": 2}\n' | python json_formatter.py --jsonl
printf '{"a": 1}\n{"b": 2}\n' | python json_formatter.py --jsonl --minify
printf '{"a": 1}\nnot json\n{"b": 2}\n' | python json_formatter.py --jsonl
python json_formatter.py data.jsonl --jsonl --check

# Extract a value by key path (output is still formatted JSON)
echo '{"a": {"b": [10, 20, 30]}}' | python json_formatter.py --query a.b[1]
# 20
echo '{"users": [{"name": "ada"}, {"name": "bob"}]}' | python json_formatter.py --query users[0].name
# "ada"
echo '{"a": 1}' | python json_formatter.py --query a
# 1
echo '{"a": {"b": 2}}' | python json_formatter.py --query a.b --minify
# 2

# Select several key paths at once, keeping their structure
echo '{"user": {"name": "ada", "age": 36, "pw": "x"}, "city": "Paris"}' | python json_formatter.py --pick user.name --pick user.age --pick city
# {
#   "user": {
#     "name": "ada",
#     "age": 36
#   },
#   "city": "Paris"
# }

# Top-level keys / values of an object, as an array
echo '{"b": 2, "a": 1}' | python json_formatter.py --keys-only --minify
# ["b","a"]
echo '{"b": 2, "a": 1}' | python json_formatter.py --values-only --sort-keys --minify
# [1,2]  (values in sorted-key order)

# Remove several key paths at once (the inverse of --pick)
echo '{"user": {"name": "ada", "pw": "x"}, "city": "Paris", "xs": [10, 20, 30]}' | python json_formatter.py --omit user.pw --omit xs[0] --minify
# {"user":{"name":"ada"},"city":"Paris","xs":[20,30]}

# Compare two JSON files structurally
python json_formatter.py --diff old.json new.json
# - $.removed: "gone"
# + $.added: "new"
# ~ $.a.b: 1 -> 2
# (exit 0 if identical — prints "identical" — else 1)

# Warn about duplicate object keys instead of silently collapsing them
echo '{"a": 1, "a": 2}' | python json_formatter.py --dup-keys
# warning: duplicate key 'a' at $ (kept last value)
# { "a": 2 }

# Print a summary of the document instead of the formatted JSON
echo '{"a": {"b": [1, "x", true, null]}, "c": 2}' | python json_formatter.py --stats
# {
#   "top_level_type": "object",
#   "key_count": 3,
#   "max_depth": 3,
#   "value_types": {"object": 2, "array": 1, "string": 1,
#                   "number": 2, "boolean": 1, "null": 1},
#   "size_bytes": 43
# }
printf '{"a": 1}\n[1, 2]\n' | python json_formatter.py --jsonl --stats
# {"top_level_type":"object","key_count":1,"max_depth":1,...,"size_bytes":8}
# {"top_level_type":"array","key_count":0,"max_depth":1,...,"size_bytes":6}

# Accept trailing commas (JSON copied from a JavaScript config)
echo '{"a": 1, "b": [2, 3,],}' | python json_formatter.py --tolerant
# {
#   "a": 1,
#   "b": [2, 3]
# }

# Flatten nested objects/arrays to dot-notation keys
echo '{"a": {"b": 1, "c": [2, 3]}, "d": 4}' | python json_formatter.py --flatten
# {
#   "a.b": 1,
#   "a.c[0]": 2,
#   "a.c[1]": 3,
#   "d": 4
# }
# (empty containers are kept as values; two paths flattening to the
# same key are an error, not a silent overwrite)

# Rewrite the file in place with the formatted output (needs a FILE,
# not stdin; cannot combine with --check, --query, --pick, or --diff)
python json_formatter.py data.json --in-place
python json_formatter.py data.jsonl --jsonl --in-place
# (in --jsonl mode the file is only rewritten when every line is valid;
# a bad line leaves the file untouched)

# Deep-merge the JSON objects from two or more files into one document
python json_formatter.py --merge base.json override.json
python json_formatter.py --merge defaults.json env.json user.json --sort-keys
# (later files win on scalar conflicts; nested objects merge
# recursively; lists are replaced, not concatenated)

# Validate against a small schema file (required keys + types)
cat > schema.json <<'EOF'
{"required": ["name", "age"], "types": {"name": "string", "age": "integer"}}
EOF
echo '{"name": "ada", "age": 36}' | python json_formatter.py --validate-schema-lite schema.json
# valid
echo '{"name": "ada"}' | python json_formatter.py --validate-schema-lite schema.json
# $.age: missing required key
# (exit 1; "# 1 violation" goes to stderr)
```

## In-place editing (`--in-place`)

`--in-place` rewrites the input file with the formatted output instead of
printing it, so `data.json --in-place` is the one-step version of
`data.json > data.json.tmp && mv data.json.tmp data.json`. The rewrite is
atomic — a temp file in the same directory is renamed over the original —
and the file's permissions are kept. All the formatting flags
(`--minify`, `--sort-keys`, `--indent`) apply to the rewritten file.

- It needs a **FILE**: reading from stdin has nothing to write back to.
- It cannot be combined with `--check` (which prints nothing),
  `--query`/`--pick` (which would replace the file with only the
  extracted value / picked paths), `--keys-only`/`--values-only`
  (which would replace it with only the keys/values), `--stats`,
  or `--diff` (which compares two files). `--omit` does combine: the file is rewritten without the
  omitted paths (handy for redacting a secret key in place), and a
  path that does not resolve leaves the file untouched.
- In `--jsonl` mode the file is only rewritten when **every** line is
  valid; a single bad line leaves the file untouched and exits 1.
- If the input file is a symlink, the file it points to is rewritten
  and the link itself is left alone (replacing the link would silently
  turn it into a regular file).

Strict JSON: `NaN`, `Infinity`, and `-Infinity` are rejected as invalid
input — Python's `json` module accepts them by default, but they are not
valid JSON, so `--check` used to pass a document no other JSON parser
would accept. An integer literal with more digits than Python's
integer-string limit (4300 digits by default) is likewise a clean
invalid-input error (exit 1; exit 2 in a schema file) instead of an
uncaught traceback (v1.13.0 fix — `json.loads` raises a bare
`ValueError` for it, not a `JSONDecodeError`). A number literal that
overflows a float (`1e999`) is likewise rejected (v1.14.0 fix): it
used to parse to infinity and be re-emitted as the invalid JSON
`Infinity`, so `--check` passed a document whose formatted output
this tool itself would reject. Underflow (`1e-999` → `0.0`) is still
accepted, as ordinary float precision loss.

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
- Lines are split on `\n` only, so a U+2028/U+2029 character inside a JSON
  string does not split the document (previously `splitlines()` broke such
  a valid line into two invalid fragments).

## Key-path extraction (`--query`)

`--query PATH` prints only the value at `PATH`, still as formatted JSON
(scalars print as JSON: `20`, `"ada"`, `true`, `null`; objects and arrays
print pretty or minified like any other output, and `--sort-keys` /
`--indent` still apply). `PATH` is a dot-separated key path with optional
array indexes:

| Path | Meaning |
|------|---------|
| `name` | top-level key `name` |
| `a.b` | nested object keys |
| `a.b[0]` | first element of array `a.b` |
| `a[1].b` | key `b` of the second element of `a` |
| `[0].name` | key `name` of the first element of a top-level array |
| `a[0][1]` | chained indexes |

Errors are reported on stderr with a specific message and exit code 1
(in `--jsonl` mode the offending line is reported with its line number and
the remaining lines still process):

- **Missing key:** `error: --query 'a.x': key 'x' not found`
- **Index out of range:** `error: --query 'a[5]': index [5] out of range (array length 2)`
- **Wrong type:** `error: --query 'a.b': cannot get key 'b' from list (expected object)`,
  or `cannot index [0] into dict (expected array)`
- **Malformed path** (empty path, `a..b`, `.a`, `a.`, `a[`, `a[x]`, `a[-1]`,
  `a[0]b`, `a.[0]`, `a]b`):
  exit code 2, e.g. `error: invalid --query path 'a..b': unexpected '.'`

  (v1.6.0 fix: `a[0]b`, `a.[0]`, and `a]b` used to be silently accepted —
  a key right after an index, or an index right after a dot, is not a
  valid path, and a key may not contain `]`.)

With `--check`, `--query` also validates that the path resolves: exit 0
only if the JSON is valid *and* the path exists. Keys containing `.`, `[`,
or `]` cannot be addressed by a path.

An array index with more than 15 significant digits is a malformed path
(exit 2) — no real array is that long (v1.12.0 fix: an index with
thousands of digits, or a non-ASCII digit like `²`, used to crash with
an uncaught `ValueError` traceback instead of a clean error; leading
zeros are still fine, however many there are).

## Selecting several paths (`--pick`) (v1.12.0)

`--pick PATH` is repeatable: it selects several key paths at once
(same syntax as `--query`) and prints them as one document that keeps
their structure, in pick order:

```bash
echo '{"user": {"name": "ada", "age": 36, "pw": "x"}, "city": "Paris", "xs": [10, 20, 30]}' \
  | python json_formatter.py --pick user.name --pick user.age --pick xs[2]
# {
#   "user": {
#     "name": "ada",
#     "age": 36
#   },
#   "xs": [
#     null,
#     null,
#     30
#   ]
# }
```

- **Array indexes keep their position**, with `null` filling the gaps
  nobody picked (`--pick xs[2]` above; `--pick [1].name` on a top-level
  array gives `[null, {"name": ...}]`).
- **A path that does not resolve** (missing key, index out of range,
  wrong type) is exit 1 naming the path, exactly like `--query`; in
  `--jsonl` mode the offending line is reported with its line number
  and the rest still process.
- **Duplicate, overlapping, or conflicting paths are a usage error**
  (exit 2), never silently merged: `--pick city --pick city` (given
  twice), `--pick user --pick user.name` (one is already inside the
  other), `--pick user.name --pick user[0]` (one needs `user` to be an
  object, the other an array). A malformed path is exit 2 too, like
  `--query`.
- It composes with `--minify`, `--sort-keys`, `--indent`, `--color`,
  `--jsonl` (picked per line), `--merge` (picked from the merged
  document), `--tolerant`, `--dup-keys`, `--flatten` (the pick runs
  first, then the result is flattened), `--stats` (the summary
  describes the picked value), `--validate-schema-lite` (the picked
  value is validated), `--check` (every picked path must resolve),
  and `--keys-only`/`--values-only` (applied to the picked document).
- It cannot be combined with `--query` (both extract a sub-value —
  `--query` exactly one, `--pick` several), `--diff`, or `--in-place`
  (which would replace the file with only the picked paths): exit 2.

## Removing several paths (`--omit`) (v1.13.0)

`--omit PATH` is repeatable: it removes the value at each path (same
syntax as `--query`) and prints the rest of the document — the inverse
of `--pick`:

```bash
echo '{"user": {"name": "ada", "age": 36, "pw": "x"}, "city": "Paris", "xs": [10, 20, 30]}' \
  | python json_formatter.py --omit user.pw --omit xs[0]
# {
#   "user": {
#     "name": "ada",
#     "age": 36
#   },
#   "city": "Paris",
#   "xs": [
#     20,
#     30
#   ]
# }
```

- **Omitting an array element removes it** and later elements shift
  down (`--omit xs[0]` above gives `[20, 30]`, not `[null, 20, 30]` —
  unlike `--pick`, which keeps positions with `null` gaps).
- **All paths resolve against the original document at once**, so
  `--omit xs[0] --omit xs[2]` removes the original first and third
  elements even though the first removal shifts the indexes.
- **A parent left empty stays**: omitting `a.b` from `{"a": {"b": 1}}`
  gives `{"a": {}}`.
- **A path that does not resolve** (missing key, index out of range,
  wrong type) is exit 1 naming the path, exactly like `--pick`; in
  `--jsonl` mode the offending line is reported with its line number
  and the rest still process.
- **Duplicate, overlapping, or conflicting paths are a usage error**
  (exit 2), like `--pick`: `--omit city --omit city` (given twice),
  `--omit user --omit user.name` (one is already inside the other),
  `--omit user.name --omit user[0]` (one needs `user` to be an
  object, the other an array). A malformed path is exit 2 too.
- It composes with `--minify`, `--sort-keys`, `--indent`, `--color`,
  `--jsonl` (omitted per line), `--merge` (omitted from the merged
  document), `--tolerant`, `--dup-keys`, `--flatten` (the omit runs
  first, then the result is flattened), `--stats` (the summary
  describes the document after omitting), `--validate-schema-lite`
  (the document after omitting is validated), `--check` (every
  omitted path must resolve), `--keys-only`/`--values-only` (applied
  after omitting), and `--in-place` (the file is rewritten
  without the omitted paths).
- It cannot be combined with `--query` or `--pick` (select or remove,
  not both), or `--diff`: exit 2.

## Top-level keys / values (`--keys-only` / `--values-only`) (v1.14.0)

`--keys-only` replaces an object document with an array of its
top-level keys, `--values-only` with an array of its top-level
values, both in document order:

```bash
echo '{"b": 2, "a": {"x": 1}, "c": [3]}' | python json_formatter.py --keys-only
# ["b", "a", "c"]  (pretty-printed, one per line)
echo '{"b": 2, "a": {"x": 1}, "c": [3]}' | python json_formatter.py --values-only --sort-keys --minify
# [{"x":1},2,[3]]
```

- **Top level only.** Nested objects inside the values are kept
  whole; nothing is recursed into. An empty object gives `[]`.
- **`--sort-keys` sorts the keys, and the values follow sorted-key
  order** (second example above), so `--keys-only --sort-keys` and
  `--values-only --sort-keys` always line up with each other.
- **A top-level array or scalar is an error** (exit 1, e.g.
  `error: --keys-only: top-level value must be a JSON object (got array)`;
  in `--jsonl` mode the offending line is reported with its line
  number and the rest still process) — it has no keys/values to
  take, and inventing an answer would hide a wrong-shaped document.
- **The transform runs last**, after `--query`/`--pick`/`--omit`,
  `--merge`, and `--flatten`: `--query user --keys-only` lists the
  keys of the extracted object, `--flatten --keys-only` lists the
  flattened dot-notation keys. It composes with `--minify`,
  `--sort-keys`, `--indent`, `--color`, `--jsonl` (per line),
  `--tolerant`, `--dup-keys`, `--stats` (the summary describes the
  resulting array, `size_bytes` its compact serialization), and
  `--check` (the document must be an object).
- `--keys-only` and `--values-only` **cannot be combined with each
  other**, and neither combines with `--diff`, `--in-place` (which
  would replace the file with only the keys/values, losing the
  rest), or `--validate-schema-lite` (whose schemas describe
  objects, and the result is always an array): exit 2.

## Comparing two files (`--diff`)

`--diff OLD.json NEW.json` compares two JSON files structurally and prints
every difference, one per line:

| Prefix | Meaning |
|--------|---------|
| `- $.key: value` | key/element only in the first file |
| `+ $.key: value` | key/element only in the second file |
| `~ $.path: old -> new` | value changed (objects recurse per key, arrays per index) |

Exit code is 0 when the documents are identical (prints `identical`), 1
when they differ — the summary count (`# 3 differences`) goes to stderr.
`true` vs `1` counts as a change (different JSON types), while `1` vs
`1.0` does not (both JSON numbers). Long values are truncated in the
output. `--diff` takes exactly two files; do not pass a positional FILE
as well. `--diff` cannot be combined with `--query`, `--pick`, `--omit`,
`--keys-only`, `--values-only`, `--jsonl`,
`--check`, `--minify`, `--sort-keys`, or a non-default `--indent` — those
flags only apply when formatting a single document, and combining them
used to silently ignore the flag. `--dup-keys` does combine with
`--diff`: duplicate keys in either file are warned about (naming the
file) before the comparison runs.

## Duplicate keys (`--dup-keys`)

By default duplicate object keys are silently collapsed — only the last
value is kept, like Python's `json` module. With `--dup-keys`, every
duplicate is reported on stderr with its JSON path:

```
warning: duplicate key 'a' at $.obj (kept last value)
```

The output is unchanged (last value still wins) and the exit code is
unchanged — warnings only. It also works in `--jsonl` mode (each warning
carries its line number) and with `--diff` (each warning names the file).

## Document summary (`--stats`)

`--stats` prints a summary of the document as JSON instead of the
formatted output:

| Field | Meaning |
|-------|---------|
| `top_level_type` | `object`, `array`, `string`, `number`, `boolean`, or `null` |
| `key_count` | total number of object keys at every depth |
| `max_depth` | 0 for a scalar top-level value, 1 for a flat/empty container, +1 per nesting level |
| `value_types` | count of every value node by JSON type (containers included) |
| `size_bytes` | byte length of the raw input (UTF-8) |

The summary respects `--indent` and `--sort-keys` (`--stats --minify`
prints it on one line). In `--jsonl` mode one compact summary line is
printed per document, so the output stays line-delimited; a bad line is
still reported with its line number and exits 1. With
`--query`/`--pick`/`--omit`/`--keys-only`/`--values-only`
the summary describes the extracted/remaining/transformed value, and
`size_bytes` is the byte length of that value serialized as compact JSON.

`--stats` cannot be combined with `--check`, `--diff`, or `--in-place`
(exit 2); invalid input still exits 1 with no output.

## Trailing commas (`--tolerant`)

`--tolerant` accepts one specific piece of almost-JSON: a trailing
comma, i.e. a comma directly before `}` or `]` outside strings, as
produced by JavaScript configs and hand-edited files. It composes with
`--check`, `--jsonl`, `--query`, `--pick`, `--omit`, `--stats`, `--diff` and `--in-place`
(which writes the canonical form back, trailing commas gone). Nothing
else is tolerated — no comments, no single quotes, no unquoted keys —
and a comma inside a string (`"a,b"`) is left alone. Without the flag,
a trailing comma is invalid JSON, as before.

A UTF-8 byte-order mark at the start of the input is stripped before
parsing (some editors write one; `json.loads` would otherwise reject
the file as invalid). The BOM bytes are not counted in `--stats`
`size_bytes`.

## Merging files (`--merge`) (v1.9.0)

`--merge FILE [FILE ...]` deep-merges the JSON objects from two or
more files into a single document, which is then handled like any
other input — formatted, queried, summarized, or validated:

| Rule | Meaning |
|------|---------|
| Later file wins | on a scalar conflict the later file's value replaces the earlier one |
| Objects merge recursively | `{"a": {"x": 1}}` + `{"a": {"y": 2}}` becomes `{"a": {"x": 1, "y": 2}}` |
| Lists are replaced | `{"xs": [1, 2]}` + `{"xs": [7]}` becomes `{"xs": [7]}`, not `[1, 2, 7]` |
| Object vs scalar | a dict only merges into a dict; otherwise the later value wins whole |

```bash
echo '{"a": {"x": 1, "y": 2}, "xs": [1, 2], "keep": 1}' > base.json
echo '{"a": {"y": 9, "z": 3}, "xs": [7]}' > override.json
python json_formatter.py --merge base.json override.json
# {
#   "a": {"x": 1, "y": 9, "z": 3},
#   "xs": [7],
#   "keep": 1
# }
```

- **Every input's top level must be a JSON object.** An array, string,
  number, or `null` at the top level of any file is a usage error
  (exit 2) naming the file, e.g.
  `error: other.json: top-level value must be a JSON object for --merge (got array)`.
- **At least two files are required** (exit 2 otherwise), and the files
  are given to `--merge` itself — do not also pass a positional FILE.
- A missing, unreadable, or invalid file is reported like any other
  bad input (exit 1, naming the file).
- It composes with `--minify`, `--sort-keys`, `--indent`, `--stats`
  (whose summary describes the merged document; `size_bytes` is the
  byte length of the merged value serialized as compact JSON),
  `--query`/`--pick`/`--omit` (which run against the merged result),
  `--keys-only`/`--values-only`, `--check`,
  `--tolerant`, `--dup-keys`, `--flatten`, and
  `--validate-schema-lite` (which validates the merged document). It
  cannot be combined with `--jsonl`, `--diff`, or `--in-place`
  (exit 2).
- **(v1.10.0 fix)** Values that came only from the base file used to
  be shared by reference with the merged result, so mutating the
  result mutated the input; the merged result now fully owns its
  structure.

## Flattening (`--flatten`)

`--flatten` turns nested objects and arrays into dot-notation keys:
`{"a": {"b": 1, "c": [2, 3]}, "d": 4}` becomes `{"a.b": 1,
"a.c[0]": 2, "a.c[1]": 3, "d": 4}`. A top-level array flattens to
keys like `"[0].a"`; a top-level scalar is unchanged. Empty objects
and arrays are kept as values (`{"a": {}}` stays `{"a": {}}`), so
flattening never silently drops a key, and two paths that flatten to
the same key (`{"a.b": 1, "a": {"b": 2}}`) are an error instead of
one value silently overwriting the other. An empty-string key keeps
its own segment: `{"": {"a": 1}}` flattens to `{".a": 1}` (v1.9.0 fix —
the empty key used to vanish, silently merging its contents into the
top level). It composes with `--query`/`--pick`/`--omit`
(the extraction/removal runs first, then the result is flattened),
`--jsonl` (per line), `--minify`/`--sort-keys`/`--indent`, `--in-place`
(which writes the flattened form back), `--stats` (whose summary
then describes the flattened value), and `--keys-only`/`--values-only`
(applied to the flattened object); it cannot be combined with
`--diff`.

## Validating against a small schema (`--validate-schema-lite`) (v1.10.0)

`--validate-schema-lite SCHEMA.json` checks the document against a
tiny schema file — required keys plus per-key types — and prints
either `valid` (exit 0) or one violation per line (exit 1, with a
`# N violation(s)` count on stderr). The schema is a JSON object:

```json
{
  "required": ["name", "age"],
  "types": {
    "name": "string",
    "age": "integer",
    "score": "number",
    "admin": "boolean",
    "tags": {"items": "string"},
    "address": {
      "required": ["city"],
      "types": {"city": "string", "zip": "string"}
    }
  }
}
```

| Type | Meaning |
|------|---------|
| `string`, `boolean`, `array`, `object`, `null` | the matching JSON type |
| `number` | int or float — but not a boolean (`true` is not a number here, same care as `--diff`'s bool/int split) |
| `integer` | int — but not a boolean |
| `any` | always passes |
| `{"items": <type>}` | value must be an array and every element must match `<type>` |
| `{"required": [...], "types": {...}}` | value must be an object, validated against that nested schema |

Rules:

- **`required` keys must be present.** A `types` entry is only checked
  when the key is present — an absent optional key is not a violation.
- **A schema with `required`/`types` needs an object document.** A
  scalar or array document is a single violation
  (`$: expected object, got array`), not a cascade of missing keys.
- **A non-object value against a nested schema is one violation**
  (`$.address: expected object, got string`).
- **The schema file itself is validated first.** An unknown type name,
  an unknown top-level key, a `required` that is not a list of strings,
  or a malformed type spec is a usage error (exit 2) naming the
  problem — a typo'd schema fails fast instead of silently passing
  documents. A missing, unreadable, or invalid-JSON schema file is
  also exit 2.
- **It composes with `--query`/`--pick`/`--omit`** (the extracted/remaining value is validated),
  **`--jsonl`** (each line is validated; a valid line prints nothing,
  violations are reported per line on stderr with the line number, and
  the rest still process), **`--merge`** (the merged document is
  validated), `--tolerant`, and `--dup-keys`. It cannot be combined
  with `--diff`, `--check`, `--stats`, `--flatten`, `--keys-only`,
  `--values-only`, `--in-place`, `--minify`, `--sort-keys`, or a
  non-default `--indent` (exit 2) —
  schema mode prints its own verdict, not formatted JSON, so those
  flags would be silently ignored, the same reason `--diff` rejects
  them.

## Colour output (`--color`) (v1.11.0)

`--color` syntax-highlights the formatted JSON printed to stdout with ANSI
escapes: keys cyan, string values green, numbers yellow, booleans magenta,
`null` grey; punctuation and whitespace stay plain. Stripping the escapes
gives exactly the plain output, and text inside strings (colons, braces,
digits) is never mistaken for syntax.

- **Opt-in only.** Without the flag the output is never coloured, even on
  a terminal — scripts and pipes see exactly what they saw before.
- **`--color` forces colour**, even when stdout is a pipe, so
  `--color | less -R` works.
- **`NO_COLOR` wins.** If the `NO_COLOR` environment variable is set — to
  any value, including empty, per the [NO_COLOR convention](https://no-color.org)
  — colour is disabled even with `--color`.
- It composes with `--minify`, `--sort-keys`, `--indent`, `--jsonl`
  (each document is coloured), `--query`, `--pick`, `--omit`,
  `--flatten`, `--keys-only`/`--values-only`, and `--merge`.
- It cannot be combined with `--check`, `--stats`, `--diff`,
  `--in-place`, or `--validate-schema-lite` (exit 2): those do not print
  formatted JSON to stdout, so colour would be silently ignored — or, with
  `--in-place`, baked into the file.

A lone surrogate escape in the input (`"\ud800"`, which Python's parser
accepts but UTF-8 cannot encode) no longer crashes the tool with a
traceback (v1.11.0 fix): it is written back as its `\ud800` escape, while
real non-ASCII text stays unescaped.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success (or valid JSON with `--check`; identical documents with `--diff`; a document passing `--validate-schema-lite`, which prints `valid`) |
| 1 | Invalid JSON, or input could not be read (in `--jsonl` mode: at least one line invalid); also a `--query`/`--pick`/`--omit` path that does not resolve; also a non-object document given `--keys-only`/`--values-only`; also documents that differ with `--diff`; also a `--flatten` key collision; also a document that violates `--validate-schema-lite` |
| 2 | Bad argument (e.g. negative `--indent`, malformed `--query`/`--pick`/`--omit` path, duplicate/overlapping/conflicting `--pick`/`--omit` paths, `--pick` combined with `--query`/`--diff`/`--in-place`, `--omit` combined with `--query`/`--pick`/`--diff`,
`--keys-only` combined with `--values-only`/`--diff`/`--in-place`/`--validate-schema-lite`
(likewise `--values-only`), `--diff` with a positional FILE, `--diff` combined with `--query`/`--pick`/`--omit`/`--jsonl`/`--check`/`--minify`/`--sort-keys`/`--indent`/`--flatten`, `--merge` with fewer than two files or combined with `--jsonl`/`--diff`/`--in-place`, a `--merge` input whose top level is not a JSON object, a `--validate-schema-lite` conflict, `--color` combined with `--check`/`--stats`/`--diff`/`--in-place`/`--validate-schema-lite`, or a missing/invalid/malformed schema file) |

Invalid JSON produces a clean one-line error on stderr, e.g.:

```
error: invalid JSON: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)
```

## Honest limits

- **Single JSON value only in normal mode.** Input must be one complete JSON document; use `--jsonl` for newline-delimited JSON (one document per line).
- **No comments or trailing commas.** Strict JSON only — JSONC/JSON5 input is rejected.
- **Whole document in memory.** The entire input is read and parsed at once, so very large files (multiple GB) may use a lot of RAM.
- **Duplicate keys are silently collapsed by default.** Like Python's `json` module, if an object contains the same key twice, only the last value is kept. Pass `--dup-keys` to get a warning per duplicate instead.
- **Numbers are parsed as Python `int`/`float`.** Extremely large integers keep full precision, but very precise decimals may lose precision when re-serialized as floats, and a literal that overflows a float (`1e999`) is rejected rather than re-emitted as invalid `Infinity`.
- **Output goes to stdout by default.** Use shell redirection
  (`> out.json`) to save it, or `--in-place` to rewrite the input file.
