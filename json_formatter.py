#!/usr/bin/env python3
"""json-formatter — validate, pretty-print, minify, and sort JSON.

Usage:
    python json_formatter.py [FILE] [--minify] [--sort-keys] [--indent N] [--check]
    python json_formatter.py [FILE] --jsonl [--minify] [--sort-keys] [--indent N] [--check]
    python json_formatter.py [FILE] --query a.b[0]
    python json_formatter.py [FILE] --pick a.b --pick c[0]
    python json_formatter.py [FILE] --omit a.b --omit c[0]
    python json_formatter.py [FILE] --keys-only
    python json_formatter.py [FILE] --values-only
    python json_formatter.py [FILE] --dup-keys
    python json_formatter.py FILE --in-place
    python json_formatter.py [FILE] --stats
    python json_formatter.py [FILE] --tolerant
    python json_formatter.py [FILE] --flatten
    python json_formatter.py --merge base.json override.json
    python json_formatter.py --diff OLD.json NEW.json
    python json_formatter.py FILE --validate-schema-lite SCHEMA.json
    python json_formatter.py [FILE] --color

If FILE is omitted, JSON is read from stdin. Output goes to stdout.

With --in-place, the input FILE is rewritten with the formatted
output (atomically: a temp file in the same directory, then renamed
over the original, keeping its permissions). It needs a FILE, not
stdin, and cannot be combined with --check, --query, --pick, --keys-only,
--values-only, or --diff (but
--omit does combine: the file keeps everything except the omitted
paths). In
--jsonl mode the file is only rewritten when every line is valid; a
bad line leaves the file untouched and exits 1.

Strict JSON: NaN, Infinity, and -Infinity are rejected as invalid
input. Python's json module accepts them by default, but they are not
valid JSON, and a validator that passes them (or re-emits them) is
lying about the document. A number literal that overflows a float
(``1e999``) is rejected the same way (v1.14.0 fix): it used to parse
to infinity and be re-emitted as the invalid JSON ``Infinity``, so
--check passed a document whose formatted output this tool itself
would reject.

With --jsonl, input is JSON Lines: one JSON document per line. Blank lines
are skipped; a line that fails to parse is reported on stderr with its line
number and processing continues with the next line.

With --query PATH, only the value at PATH is printed (still as formatted
JSON). PATH is a dot-separated key path with optional array indexes, e.g.
"a.b[0]", "a[1].b", "users[0].name", or a plain key such as "name". A missing
key, an out-of-range index, or a lookup through the wrong type is an error
(exit 1; in --jsonl mode the offending line is reported and the rest continue).

With --pick PATH (repeatable), several key paths are selected at once
and printed as one document that keeps their structure:
``--pick user.name --pick user.age --pick city`` prints
``{"user": {"name": ..., "age": ...}, "city": ...}``. Array indexes
keep their position, with null filling the gaps (``--pick xs[2]`` gives
``{"xs": [null, null, ...]}``). Paths use the --query syntax and fail
the same way when they do not resolve (exit 1; per line in --jsonl
mode). Duplicate paths, overlapping paths (``--pick a --pick a.b`` —
the second is already inside the first), and paths that would need
one node to be both an object and an array (``--pick a.b --pick
a[0]``) are usage errors (exit 2), never silently merged. It composes
with --minify, --sort-keys, --indent, --color, --jsonl (per line),
--merge (picked from the merged document), --tolerant, --dup-keys,
--flatten (the pick runs first, then the result is flattened),
--stats (the summary describes the picked value),
--keys-only/--values-only (applied to the picked document),
--validate-schema-lite (the picked value is validated) and --check
(every picked path must resolve); it cannot be combined with --query
(both extract a sub-value), --diff, or --in-place (which would
replace the file with only the picked paths) — exit 2.

With --omit PATH (repeatable), the value at each PATH is removed
from the document and the rest is printed — the inverse of --pick,
with the same path syntax. Omitting an object key deletes the key;
omitting an array element removes the element, so later elements
shift down (``--omit xs[0]`` on ``[10, 20, 30]`` gives ``[20, 30]``,
not ``[null, 20, 30]`` — unlike --pick, which keeps positions with
null gaps). Several paths are resolved against the original
document at once, so ``--omit xs[0] --omit xs[2]`` removes the
original first and third elements even though the first removal
shifts the indexes. A parent left empty stays (omitting ``a.b``
from ``{"a": {"b": 1}}`` gives ``{"a": {}}``). A path that does not
resolve fails exactly like --pick (exit 1; per line in --jsonl
mode), and duplicate, overlapping, or conflicting paths are a usage
error (exit 2), also like --pick. It composes with --minify,
--sort-keys, --indent, --color, --jsonl (per line), --merge
(omitted from the merged document), --tolerant, --dup-keys,
--flatten (the omit runs first, then the result is flattened),
--stats (the summary describes the document after omitting),
--keys-only/--values-only (applied after omitting),
--validate-schema-lite (the document after omitting is validated),
--check (every omitted path must resolve) and --in-place (the file
is rewritten without the omitted paths — handy for redacting a
secret key); it cannot be combined with --pick or --query (select
or remove, not both) or --diff — exit 2.

With --keys-only / --values-only (v1.14.0), an object document is
replaced by an array of its top-level keys / values, in document
order: ``{"b": 2, "a": 1}`` gives ``["b", "a"]`` / ``[2, 1]``. Only
the top level is touched — nested objects inside the values are kept
whole. With --sort-keys the keys come out sorted, and the values come
out in sorted-key order (``[1, 2]`` above), so the two flags stay
consistent with each other. An empty object gives ``[]``. A top-level
array or scalar has no keys/values to take, so it is an error (exit
1; per line in --jsonl mode, the rest still process) rather than a
silently invented answer. The transform runs after --query/--pick/
--omit, --merge and --flatten, so ``--query user --keys-only`` lists
the keys of the extracted object and ``--flatten --keys-only`` lists
the flattened dot-notation keys; it composes with --minify,
--sort-keys, --indent, --color, --jsonl (per line), --tolerant,
--dup-keys, --stats (the summary describes the resulting array) and
--check (the document must be an object). --keys-only and
--values-only cannot be combined with each other, and neither can be
combined with --diff, --in-place (which would replace the file with
only the keys/values, losing the rest) or --validate-schema-lite
(whose schemas describe objects, and the result is always an array)
— exit 2.

With --dup-keys, duplicate object keys are reported as warnings on
stderr (``warning: duplicate key "a" at $.obj (kept last value)``) —
otherwise they are silently collapsed, as usual. Warnings never
change the exit code; the output still keeps the last value.

With --tolerant, trailing commas are accepted: a comma directly before
``}`` or ``]`` (outside strings) is dropped before parsing, so JSON
copied out of a JavaScript config or a hand-edited file parses instead
of failing. Nothing else is tolerated — no comments, no single quotes,
no unquoted keys — and a comma inside a string (``"a,b"``) is untouched.
It composes with --check, --jsonl, --query, --stats, --diff and
--in-place (which writes the canonical form back, trailing commas gone).

A UTF-8 byte-order mark at the start of the input (written by some
editors, notably on Windows) is stripped before parsing instead of
being rejected as invalid JSON; the BOM bytes are not counted in
--stats size_bytes.

With --flatten, nested objects and arrays are flattened to
dot-notation keys: ``{"a": {"b": 1, "c": [2, 3]}, "d": 4}`` becomes
``{"a.b": 1, "a.c[0]": 2, "a.c[1]": 3, "d": 4}``. A top-level array
flattens to keys like ``"[0].a"``; a top-level scalar is unchanged.
Empty objects and arrays are kept as values (``{"a": {}}`` stays
``{"a": {}}``) so flattening never silently drops a key, and two
paths that flatten to the same key (``{"a.b": 1, "a": {"b": 2}}``)
are an error instead of one value silently overwriting the other.
It composes with --query/--pick (the extraction runs first, then the
extracted value is flattened), --jsonl (per line), --minify/--sort-keys/--indent,
--in-place (which writes the flattened form back), --stats (whose
summary then describes the flattened value) and
--keys-only/--values-only (applied to the flattened object); it
cannot be combined with --diff. An empty-string key keeps its own segment: ``{"": {"a":
1}}`` flattens to ``{".a": 1}``, not ``{"a": 1}`` — the empty key used
to vanish, silently merging its contents into the top level and
reporting a spurious collision against a real top-level ``"a"``.

With --merge FILE [FILE ...], the JSON objects from two or more files
are deep-merged into one document: later files win on scalar
conflicts, nested objects merge recursively, and lists are replaced,
not concatenated. Each input's top level must be a JSON object
(anything else is a usage error, exit 2, naming the file); a missing,
unreadable, or invalid file is reported like any other bad input
(exit 1). The merged result is then handled like a single document:
--minify, --sort-keys, --indent, --stats, --query, --pick,
--keys-only/--values-only and --check all apply to it. --merge cannot be combined with --jsonl, --diff or
--in-place, and takes its files as its own arguments (do not also
pass a positional FILE).

With --stats, a summary of the document is printed instead of the
formatted JSON: the top-level type, the total number of object keys
at every depth, the maximum nesting depth, a count of values by JSON
type, and the size in bytes. In --jsonl mode one compact summary line
is printed per document; with --query/--pick/--keys-only/--values-only
the summary describes the extracted/transformed value. --stats cannot be combined with --check, --diff, or
--in-place.

With --diff OLD.json NEW.json, the two files are compared structurally
and every difference is printed, one per line, as a path plus the values:

    - $.removed: "gone"        (key only in the first file)
    + $.added: "new"           (key only in the second file)
    ~ $.a.b: 1 -> 2             (value changed)
    ~ $.list[1]: "x" -> "y"    (array element changed)

Exit code is 0 when the documents are identical (prints "identical"),
1 when they differ (or the input is invalid), 2 on a usage error.

With --validate-schema-lite SCHEMA.json, the document is checked
against a tiny schema file and either "valid" is printed (exit 0)
or one violation per line (exit 1). The schema is a JSON object
with optional "required" (a list of top-level keys that must be
present) and "types" (a mapping from key to a type name — "string",
"number", "integer", "boolean", "array", "object", "null", or "any";
"number" accepts ints and floats but not booleans, and "integer"
accepts ints but not booleans). A type may also be a nested schema
({"required": [...], "types": {...}}) for an object value, or
{"items": <type>} to check every element of an array. It composes
with --query/--pick (the extracted value is validated), --jsonl (each line
is validated, violations reported with line numbers, valid lines
print nothing), --merge (the merged document is validated),
--tolerant and --dup-keys; it cannot be combined with --diff,
--check, --stats, --flatten, --keys-only, --values-only, --in-place,
--minify, --sort-keys, or
a non-default --indent. A missing, unreadable, invalid, or
malformed schema file is a usage error (exit 2) naming the file.

With --color, the formatted JSON printed to stdout is syntax-highlighted
with ANSI escapes (keys, string values, numbers, booleans, and null each
get their own colour; stripping the escapes yields exactly the plain
output). Colour is opt-in only: without the flag the output is never
coloured, even on a terminal, and with the flag it is coloured even when
stdout is a pipe (so ``--color | less -R`` works) — except that the
NO_COLOR environment variable, set to any value including empty,
disables it, per the NO_COLOR convention. It composes with --minify,
--sort-keys, --indent, --jsonl, --query, --pick, --omit, --flatten,
--keys-only/--values-only and --merge; it
cannot be combined with --check, --stats, --diff, --in-place or
--validate-schema-lite (exit 2), since those do not print formatted
JSON to stdout and colour would either be silently ignored or, worse,
written into the file by --in-place.

Exit codes:
    0  success (or valid JSON with --check; identical documents with --diff; a document passing --validate-schema-lite)
    1  invalid JSON / unreadable input (in --jsonl mode: at least one line invalid); also a document that violates --validate-schema-lite, or a non-object document given --keys-only/--values-only
    2  argument error (argparse default); also a --merge input whose top level is not a JSON object, fewer than two --merge files, a --merge/--diff/--in-place conflict, a --pick conflict (with --query/--diff/--in-place, or duplicate/overlapping/conflicting paths), an --omit conflict (with --query/--pick/--diff, or duplicate/overlapping/conflicting paths), a --validate-schema-lite conflict, a --color conflict, --keys-only combined with --values-only/--diff/--in-place/--validate-schema-lite (likewise --values-only), or a missing/invalid/malformed schema file
"""

import argparse
import copy
import json
import math
import os
import signal
import sys
import tempfile

__version__ = "1.14.0"

# Die quietly with SIGPIPE (exit 141) when downstream closes the pipe,
# like a normal Unix tool, instead of a BrokenPipeError traceback.
signal.signal(signal.SIGPIPE, signal.SIG_DFL)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="json-formatter",
        description="Validate, pretty-print, minify, and sort JSON.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        metavar="FILE",
        help="JSON file to read (default: read from stdin)",
    )
    parser.add_argument(
        "--minify",
        action="store_true",
        help="output compact JSON with no extra whitespace",
    )
    parser.add_argument(
        "--sort-keys",
        action="store_true",
        help="sort object keys alphabetically",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        metavar="N",
        help="number of spaces per indent level (default: 2)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate only: print nothing, exit 0 if valid, 1 if invalid",
    )
    parser.add_argument(
        "--jsonl",
        action="store_true",
        help="JSON Lines mode: one JSON document per line; "
             "blank lines are skipped, bad lines are reported "
             "with their line number without aborting",
    )
    parser.add_argument(
        "--query",
        metavar="PATH",
        default=None,
        help="extract the value at key path PATH, e.g. a.b[0], a[1].b, "
             "users[0].name, or a plain key; output is still formatted JSON",
    )
    parser.add_argument(
        "--pick",
        metavar="PATH",
        action="append",
        default=None,
        help="select the value at key path PATH (same syntax as "
             "--query), keeping its structure; repeatable to select "
             "several paths at once, printed as one document "
             "(--pick user.name --pick city); duplicate, overlapping "
             "(--pick a --pick a.b) or conflicting (--pick a.b "
             "--pick a[0]) paths are a usage error; composes with "
             "--minify, --sort-keys, --indent, --color, --jsonl, "
             "--merge, --flatten, --stats, --validate-schema-lite, "
             "--keys-only/--values-only and --check; cannot be "
             "combined with --query, --diff "
             "or --in-place",
    )
    parser.add_argument(
        "--omit",
        metavar="PATH",
        action="append",
        default=None,
        help="remove the value at key path PATH (same syntax as "
             "--query) from the output; repeatable to remove several "
             "paths at once, all resolved against the original "
             "document (--omit user.pw --omit xs[0]); omitting an "
             "array element removes it and shifts later elements "
             "down; duplicate, overlapping (--omit a --omit a.b) or "
             "conflicting (--omit a.b --omit a[0]) paths are a usage "
             "error; composes with --minify, --sort-keys, --indent, "
             "--color, --jsonl, --merge, --flatten, --stats, "
             "--validate-schema-lite, --keys-only/--values-only, "
             "--check and --in-place; "
             "cannot be combined with --query, --pick or --diff",
    )
    parser.add_argument(
        "--keys-only",
        action="store_true",
        help="print only the top-level object's keys, as an array, "
             "in document order (sorted with --sort-keys); nested "
             "values are untouched; a top-level array or scalar is "
             "an error (exit 1, per line in --jsonl mode); runs "
             "after --query/--pick/--omit, --merge and --flatten; "
             "composes with --minify, --sort-keys, --indent, "
             "--color, --jsonl, --stats and --check; cannot be "
             "combined with --values-only, --diff, --in-place or "
             "--validate-schema-lite",
    )
    parser.add_argument(
        "--values-only",
        action="store_true",
        help="print only the top-level object's values, as an array, "
             "in document order (in sorted-key order with "
             "--sort-keys); nested values are kept whole; a "
             "top-level array or scalar is an error (exit 1, per "
             "line in --jsonl mode); runs after --query/--pick/"
             "--omit, --merge and --flatten; composes with "
             "--minify, --sort-keys, --indent, --color, --jsonl, "
             "--stats and --check; cannot be combined with "
             "--keys-only, --diff, --in-place or "
             "--validate-schema-lite",
    )
    parser.add_argument(
        "--diff",
        nargs=2,
        metavar=("OLD", "NEW"),
        default=None,
        help="compare two JSON files structurally and print every "
             "difference (exit 0 if identical, 1 if different); "
             "do not pass FILE as well",
    )
    parser.add_argument(
        "--dup-keys",
        action="store_true",
        help="warn on stderr about duplicate object keys (the last "
             "value wins, as usual); warnings only, the exit code is "
             "unchanged; also applies in --jsonl and --diff modes",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="rewrite the input FILE with the formatted output instead "
             "of printing it (needs a FILE, not stdin; cannot be "
             "combined with --check, --query, --pick, --keys-only, "
             "--values-only, --stats, or --diff)",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="print a summary of the document instead of the formatted "
             "JSON: top-level type, total key count, max depth, "
             "value-type counts, and size in bytes (cannot be combined "
             "with --check, --diff, or --in-place)",
    )
    parser.add_argument(
        "--tolerant",
        action="store_true",
        help="accept trailing commas: a comma directly before '}' or "
             "']' (outside strings) is dropped before parsing, so JSON "
             "copied from a JavaScript config parses; nothing else is "
             "tolerated (no comments, no single quotes)",
    )
    parser.add_argument(
        "--flatten",
        action="store_true",
        help="flatten nested objects/arrays to dot-notation keys "
             "({\"a\": {\"b\": 1}} -> {\"a.b\": 1}; arrays become "
             "a[0], a[1]; empty containers are kept as values; two "
             "paths flattening to the same key are an error)",
    )
    parser.add_argument(
        "--merge",
        nargs="+",
        metavar="FILE",
        default=None,
        help="deep-merge the JSON objects from two or more files into "
             "one document (later files win on scalar conflicts; "
             "nested objects merge recursively; lists are replaced, "
             "not concatenated); composes with --minify, --sort-keys, "
             "--indent, --stats, --query, --pick, --omit, "
             "--keys-only/--values-only and --check; cannot be "
             "combined with --jsonl, --diff or --in-place",
    )
    parser.add_argument(
        "--validate-schema-lite",
        metavar="SCHEMA",
        default=None,
        help="validate the document against a small schema file "
             "({\"required\": [...], \"types\": {\"key\": \"string\"}}; "
             "types: string, number, integer, boolean, array, object, "
             "null, any; a nested schema or {\"items\": ...} is allowed "
             "as a type); prints \"valid\" or one violation per line "
             "(exit 1); composes with --query, --jsonl, --merge, "
             "--tolerant and --dup-keys; cannot be combined with "
             "--diff, --check, --stats, --flatten, --keys-only, "
             "--values-only, --in-place, --minify, --sort-keys or "
             "a non-default --indent",
    )
    parser.add_argument(
        "--color",
        action="store_true",
        help="syntax-highlight the formatted JSON on stdout with ANSI "
             "escapes (keys, strings, numbers, booleans, null); forces "
             "colour even when stdout is a pipe, but the NO_COLOR "
             "environment variable (any value, even empty) disables "
             "it; without this flag output is never coloured; cannot "
             "be combined with --check, --stats, --diff, --in-place "
             "or --validate-schema-lite",
    )
    return parser.parse_args(argv)


def read_input(path):
    """Return the raw text of the input, or exit 1 with a clean error.

    A leading UTF-8 byte-order mark is stripped: some editors (notably
    on Windows) write one, and json.loads rejects it ("Unexpected
    UTF-8 BOM"), so a BOM-prefixed file used to fail validation even
    though the document itself is fine. Files are opened as plain
    UTF-8 and the BOM stripped explicitly (rather than utf-8-sig) so
    stdin gets the same treatment — stdin has no encoding knob.
    """
    try:
        if path is None:
            text = sys.stdin.read()
        else:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
    except OSError as exc:
        print(f"error: cannot read input: {exc}", file=sys.stderr)
        sys.exit(1)
    except UnicodeDecodeError as exc:
        # A file (or stdin) that is not valid UTF-8 used to crash with an
        # uncaught traceback; report it like any other unreadable input.
        print(f"error: cannot read input: invalid UTF-8: {exc}", file=sys.stderr)
        sys.exit(1)
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


class QueryError(ValueError):
    """A --query path is malformed or does not resolve against a document."""


class _DupKeyDict(dict):
    """A dict that remembers which keys appeared more than once.

    Used as the ``object_pairs_hook`` for --dup-keys: ``json.loads``
    keeps the last value for a duplicate key (as usual), but the
    earlier occurrences are recorded here so they can be reported
    instead of silently dropped.
    """

    def __init__(self, pairs):
        super().__init__()
        self.duplicates: list[str] = []
        for key, value in pairs:
            if key in self:
                self.duplicates.append(key)
            dict.__setitem__(self, key, value)


def _object_pairs_hook(pairs):
    return _DupKeyDict(pairs)


def collect_dup_warnings(data, path="$"):
    """Walk parsed JSON and list duplicate-key warnings as strings.

    Each warning names the JSON path of the object holding the
    duplicate and the key, e.g. ``duplicate key "a" at $.obj (kept
    last value)``.
    """
    warnings: list[str] = []
    if isinstance(data, _DupKeyDict):
        for key in data.duplicates:
            warnings.append(
                f"duplicate key {key!r} at {path} (kept last value)")
        for key, value in data.items():
            warnings.extend(collect_dup_warnings(value, f"{path}.{key}"))
    elif isinstance(data, list):
        for i, value in enumerate(data):
            warnings.extend(collect_dup_warnings(value, f"{path}[{i}]"))
    return warnings


def _reject_constant(name):
    """Reject NaN/Infinity/-Infinity as invalid JSON.

    ``json.loads`` accepts these by default, but they are not valid
    JSON. Raising JSONDecodeError here makes every parse path
    (single document, --jsonl lines, --diff files) report them like
    any other invalid input instead of passing or re-emitting them.
    """
    raise json.JSONDecodeError(
        f"invalid constant {name!r}: not valid JSON", name, 0)


def strip_trailing_commas(raw: str) -> str:
    """Remove trailing commas: a comma directly before ``}`` or ``]``.

    Walks the text once, tracking JSON string state (backslash escapes
    included), and drops a comma when the next non-whitespace character
    is a closing brace or bracket. A comma inside a string (``"a,b"``)
    is untouched, and so is a comma before anything else — only the
    trailing-comma shape is tolerated. Used by --tolerant.
    """
    out: list[str] = []
    i, n = 0, len(raw)
    in_string = False
    while i < n:
        ch = raw[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and raw[j] in " \t\r\n":
                j += 1
            if j < n and raw[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_float(text):
    """Parse a JSON number literal as a float, rejecting overflow.

    ``1e999`` is a syntactically valid JSON number, but float()
    overflows it to infinity, and json.dumps then re-emits it as
    ``Infinity`` — invalid JSON that this tool itself rejects on
    re-read (v1.14.0 fix: --check used to pass ``1e999`` while the
    formatted output was ``Infinity``). Reject it like the literal
    constants (see _reject_constant) instead of lying about the
    document. The literal is not echoed: it can be arbitrarily long.
    Underflow (``1e-999`` -> 0.0) stays accepted, as with any float
    precision loss.
    """
    value = float(text)
    if math.isinf(value):
        raise json.JSONDecodeError(
            "number literal out of range: it overflows to Infinity, "
            "which is not valid JSON", text, 0)
    return value


def _loads_json(raw, **kwargs):
    """json.loads with strict constants and a clean huge-integer error.

    An integer literal with more digits than Python's
    int_max_str_digits limit (4300 by default) makes json.loads raise
    a bare ValueError, not a JSONDecodeError (v1.13.0 fix): every
    parse path — single document, --jsonl line, --merge/--diff file,
    schema file — used to crash with an uncaught traceback on such a
    document instead of reporting invalid input. Convert it to a
    JSONDecodeError so callers handle it like any other bad input.
    The literal itself is not echoed (it is thousands of digits).
    """
    try:
        return json.loads(raw, parse_constant=_reject_constant,
                          parse_float=_parse_float, **kwargs)
    except json.JSONDecodeError:
        raise
    except ValueError:
        limit = (sys.get_int_max_str_digits()
                 if hasattr(sys, "get_int_max_str_digits") else 4300)
        raise json.JSONDecodeError(
            f"integer literal has too many digits (over the "
            f"{limit}-digit limit)", raw, 0) from None


def parse_json(raw, *, dup_keys=False, tolerant=False):
    """Parse *raw* JSON; returns ``(data, dup_warnings)``.

    With ``dup_keys=True`` the parser records duplicate object keys
    and returns one warning string per duplicate (an empty list
    otherwise). With ``tolerant=True`` trailing commas are stripped
    first (see strip_trailing_commas). ``JSONDecodeError`` /
    ``RecursionError`` propagate to the caller, which reports them like
    any other invalid input.
    """
    if tolerant:
        raw = strip_trailing_commas(raw)
    if dup_keys:
        data = _loads_json(raw, object_pairs_hook=_object_pairs_hook)
        return data, collect_dup_warnings(data)
    return _loads_json(raw), []


def parse_query(path, flag="--query"):
    """Parse a key path like "a.b[0]" into [('key', 'a'), ('key', 'b'), ('index', 0)].

    Raises QueryError on a malformed path (empty path, leading/trailing or
    doubled '.', missing ']', non-numeric index). Keys may not contain '.',
    '[' or ']'; use bracket indexes only for arrays. A key directly after
    an index (``a[0]b``) or an index directly after a dot (``a.[0]``) is
    also malformed: an index must follow a key or another index, and a
    key after an index needs a '.' separator. *flag* names the option in
    error messages ("--query", "--pick" or "--omit", which share
    this syntax).

    An index with more than 15 significant digits is malformed too
    (v1.12.0 fix): converting it with int() used to crash with an
    uncaught ValueError once the digit count passed Python's
    int_max_str_digits limit (4300), and a non-ASCII digit like '²'
    (which str.isdigit() accepts but int() rejects) crashed the same
    way. Leading zeros are fine however many there are: they are
    stripped before the length check, so a[000...01] still means [1].
    No real array is anywhere near 10**15 long, so such an index could
    only ever be out of range.
    """
    if not path:
        raise QueryError(f"empty {flag} path")
    tokens = []
    i, n = 0, len(path)
    # What the previous token was: None at the start, then "key",
    # "index", or "dot" (a '.' separator just consumed).
    prev = None
    while i < n:
        ch = path[i]
        if ch == ".":
            if prev in (None, "dot"):
                raise QueryError(
                    f"invalid {flag} path {path!r}: unexpected '.'")
            i += 1
            if i >= n:
                raise QueryError(
                    f"invalid {flag} path {path!r}: must not end with '.'")
            prev = "dot"
            continue
        if ch == "[":
            if prev == "dot":
                raise QueryError(
                    f"invalid {flag} path {path!r}: unexpected '[' after '.'")
            j = path.find("]", i)
            if j == -1:
                raise QueryError(f"invalid {flag} path {path!r}: missing ']'")
            inner = path[i + 1:j]
            if not inner.isascii() or not inner.isdigit():
                raise QueryError(
                    f"invalid {flag} path {path!r}: bad array index {inner!r}")
            significant = inner.lstrip("0") or "0"
            if len(significant) > 15:
                # No {path!r} here: the path is the huge digit string
                # itself, and echoing it would flood stderr.
                raise QueryError(
                    f"invalid {flag} path: array index too large "
                    f"({len(significant)} digits)")
            tokens.append(("index", int(significant)))
            prev = "index"
            i = j + 1
            continue
        if prev == "index":
            raise QueryError(
                f"invalid {flag} path {path!r}: expected '.' after ']'")
        j = i
        while j < n and path[j] not in ".[":
            j += 1
        if "]" in path[i:j]:
            raise QueryError(
                f"invalid {flag} path {path!r}: key may not contain ']'")
        tokens.append(("key", path[i:j]))
        prev = "key"
        i = j
    return tokens


def extract_query(data, tokens, path, flag="--query"):
    """Walk *data* along parsed *tokens*; return the value found.

    Raises QueryError with a specific message when a key is missing, an
    index is out of range, or a step meets the wrong JSON type. *flag*
    names the option in error messages ("--query", "--pick" or
    "--omit").
    """
    current = data
    for kind, step in tokens:
        if kind == "key":
            if not isinstance(current, dict):
                raise QueryError(
                    f"{flag} {path!r}: cannot get key {step!r} from "
                    f"{type(current).__name__} (expected object)")
            if step not in current:
                raise QueryError(f"{flag} {path!r}: key {step!r} not found")
            current = current[step]
        else:  # index
            if not isinstance(current, list):
                raise QueryError(
                    f"{flag} {path!r}: cannot index [{step}] into "
                    f"{type(current).__name__} (expected array)")
            if step >= len(current):
                raise QueryError(
                    f"{flag} {path!r}: index [{step}] out of range "
                    f"(array length {len(current)})")
            current = current[step]
    return current


def validate_pick_paths(picks, flag="--pick"):
    """Reject duplicate, overlapping, or conflicting paths.

    *picks* is a list of ``(path, tokens)`` pairs (see parse_query);
    *flag* is "--pick" or "--omit", which share this validation and
    differ only in the name used in error messages. Two paths
    conflict when one is a prefix of the other (a duplicate is the
    equal case: ``--pick a --pick a.b`` asks for a value and then
    for part of it again; ``--omit a --omit a.b`` asks to remove a
    value and then part of the already-removed value), or when,
    under a shared prefix, one continues with a key and the other
    with an index (``--pick a.b --pick a[0]`` would need ``a`` to be
    both an object and an array). Both are usage errors — silently
    merging them would hide which selection the user actually meant.
    Raises QueryError; the caller reports it as exit 2, like a
    malformed path.
    """
    for x in range(len(picks)):
        for y in range(x + 1, len(picks)):
            path_a, tokens_a = picks[x]
            path_b, tokens_b = picks[y]
            shared = 0
            for token_a, token_b in zip(tokens_a, tokens_b):
                if token_a[0] != token_b[0]:
                    raise QueryError(
                        f"{flag} paths {path_a!r} and {path_b!r} conflict: "
                        f"one needs a value to be an object and the other "
                        f"needs it to be an array")
                if token_a != token_b:
                    break
                shared += 1
            else:
                # Every token of the shorter path matched: it is a
                # prefix of the longer one (or they are identical).
                if shared == min(len(tokens_a), len(tokens_b)):
                    if len(tokens_a) == len(tokens_b):
                        raise QueryError(
                            f"{flag} path {path_a!r} is given twice")
                    raise QueryError(
                        f"{flag} paths {path_a!r} and {path_b!r} overlap: "
                        f"one is already inside the other")


def pick_paths(data, picks):
    """Select several key paths from *data* as one document (--pick).

    *picks* is a list of ``(path, tokens)`` pairs, already checked by
    validate_pick_paths(). Each path is resolved like --query (a
    missing key or out-of-range index raises QueryError naming the
    --pick path), and the values are rebuilt into a fresh document
    that keeps their structure: picking ``user.name``, ``user.age``
    and ``city`` yields ``{"user": {"name": ..., "age": ...},
    "city": ...}``, in pick order. Array indexes keep their
    position, with None filling gaps nobody picked (picking ``xs[2]``
    yields ``{"xs": [None, None, value]}``). Picked values are
    deep-copied, so the result owns its structure.
    """
    values = [(tokens, extract_query(data, tokens, path, flag="--pick"))
              for path, tokens in picks]
    root = {} if picks[0][1][0][0] == "key" else []
    for tokens, value in values:
        current = root
        for depth, (kind, step) in enumerate(tokens):
            last = depth == len(tokens) - 1
            if kind == "key":
                if last:
                    current[step] = copy.deepcopy(value)
                else:
                    if step not in current:
                        current[step] = (
                            {} if tokens[depth + 1][0] == "key" else [])
                    current = current[step]
            else:  # index
                while len(current) <= step:
                    current.append(None)
                if last:
                    current[step] = copy.deepcopy(value)
                else:
                    # A None here is a gap placeholder from an earlier
                    # pick, never a picked value: validate_pick_paths
                    # rejects picking an ancestor of another path, so
                    # no picked leaf can sit where a container is
                    # now needed.
                    if current[step] is None:
                        current[step] = (
                            {} if tokens[depth + 1][0] == "key" else [])
                    current = current[step]
    return root


def _omit_from(node, token_lists):
    """Remove every path in *token_lists* from *node*; return the result.

    Each entry is the remaining tokens of one --omit path below
    *node*; an empty entry means *node* itself is omitted, which the
    caller (the parent container) handles, so entries here are
    non-empty. Paths are applied simultaneously against the original
    structure: for an array, the indexes to delete and the sub-paths
    under kept indexes all refer to original positions, and the
    result is rebuilt without the deleted elements (later elements
    shift down). Deleting one by one instead would make
    ``--omit xs[0] --omit xs[2]`` remove the original first element
    and then whatever had shifted into position 2 — not what was
    asked. Dicts are mutated in place (the caller passes a deep
    copy); arrays return a fresh list for the parent to store.
    """
    if isinstance(node, dict):
        grouped: dict = {}
        for tokens in token_lists:
            grouped.setdefault(tokens[0][1], []).append(tokens[1:])
        for key, rests in grouped.items():
            if any(not rest for rest in rests):
                del node[key]
            else:
                node[key] = _omit_from(node[key], rests)
        return node
    # Array: validate_pick_paths guarantees every first token here is
    # an index (a key/index mix under one prefix is a conflict), and
    # omit_paths resolved every path first, so indexes are in range.
    grouped = {}
    for tokens in token_lists:
        grouped.setdefault(tokens[0][1], []).append(tokens[1:])
    kept = []
    for i, item in enumerate(node):
        rests = grouped.get(i)
        if rests is None:
            kept.append(item)
        elif any(not rest for rest in rests):
            continue  # element omitted; later elements shift down
        else:
            kept.append(_omit_from(item, rests))
    return kept


def omit_paths(data, omits):
    """Remove several key paths from *data* (--omit), returning a copy.

    *omits* is a list of ``(path, tokens)`` pairs, already checked by
    validate_pick_paths(..., flag="--omit"). Every path is resolved
    against the original document first, like --query/--pick: a
    missing key or out-of-range index raises QueryError naming the
    --omit path, and nothing is removed. The removals then happen
    simultaneously (see _omit_from), so array indexes always refer
    to the original document. Omitting an object key deletes the
    key; omitting an array element removes it and shifts later
    elements down (no null gap, unlike --pick). A parent container
    left empty stays. The input is not mutated: the result is built
    from a deep copy. May raise RecursionError on a document nested
    past Python's recursion limit; callers report that like any
    other too-deep input.
    """
    for path, tokens in omits:
        extract_query(data, tokens, path, flag="--omit")
    result = copy.deepcopy(data)
    return _omit_from(result, [tokens for _, tokens in omits])


class KeysValuesError(ValueError):
    """--keys-only/--values-only given a non-object top-level value."""


def keys_or_values(data, mode, sort_keys=False):
    """Return the top-level keys or values of an object as a list.

    *mode* is "keys" or "values" (--keys-only / --values-only).
    Document order is kept; with *sort_keys* the keys are sorted and
    the values follow sorted-key order, so the two modes stay
    consistent under --sort-keys (the output array itself has no
    keys for format_json's sort_keys to order). Only the top level
    is touched: nested objects inside the values are kept whole,
    and the values are deep-copied so the result owns its structure
    (like pick_paths). An empty object gives []. Anything that is
    not an object — array or scalar — raises KeysValuesError: it
    has no keys/values to take, and inventing an answer (indexes?
    an empty list?) would silently hide a wrong-shaped document.
    May raise RecursionError deep-copying a too-deep value; callers
    report that like any other too-deep input.
    """
    if mode not in ("keys", "values"):
        raise ValueError(f"unknown mode {mode!r}: expected 'keys' "
                         f"or 'values'")
    if not isinstance(data, dict):
        raise KeysValuesError(
            f"--{mode}-only: top-level value must be a JSON object "
            f"(got {_top_level_type(data)})")
    items = (sorted(data.items(), key=lambda item: item[0])
             if sort_keys else data.items())
    if mode == "keys":
        return [key for key, _ in items]
    return [copy.deepcopy(value) for _, value in items]


class FlattenError(ValueError):
    """A --flatten collision: two paths flatten to the same key."""


def _flatten_set(out: dict, key: str, value) -> None:
    """Set one flattened key, rejecting a collision.

    Two different paths flattening to the same key (``{"a.b": 1, "a":
    {"b": 2}}``) must be an error: silently keeping one value and
    dropping the other would lose data the user never asked to lose.
    """
    if key in out:
        raise FlattenError(
            f"--flatten: key {key!r} would collide: two different paths "
            f"in the document flatten to the same key")
    out[key] = value


def _flatten_into(value, prefix, out: dict) -> None:
    """Recursively flatten *value* into *out* under *prefix*.

    Objects contribute ``prefix.key`` entries, arrays ``prefix[n]``
    entries. An empty object/array is kept as a value at its own key
    (``{"a": {}}`` stays ``{"a": {}}``) so flattening never silently
    drops a key; only a top-level empty container has no key to keep
    and flattens to ``{}``. *prefix* is None at the top level (no key
    yet); an empty-string key contributes its own segment, so ``{"": 
    {"a": 1}}`` flattens to ``{".a": 1}``. It used to be flattened
    with ``""`` as the prefix, which is indistinguishable from "no
    prefix yet": the empty key vanished, ``{"": {"b": 2}, "a": 1}``
    silently became ``{"b": 2, "a": 1}``, and ``{"": {"a": 1}, "a": 2}``
    raised a spurious collision for two genuinely different paths.
    """
    if isinstance(value, dict):
        if not value:
            if prefix is not None:
                _flatten_set(out, prefix, value)
            return
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix is not None else key
            _flatten_into(child, child_prefix, out)
        return
    if isinstance(value, list):
        if not value:
            if prefix is not None:
                _flatten_set(out, prefix, value)
            return
        for i, child in enumerate(value):
            child_prefix = (f"{prefix}[{i}]" if prefix is not None
                            else f"[{i}]")
            _flatten_into(child, child_prefix, out)
        return
    _flatten_set(out, prefix, value)


def flatten_json(data):
    """Flatten nested objects/arrays to dot-notation keys.

    ``{"a": {"b": 1, "c": [2, 3]}, "d": 4}`` becomes ``{"a.b": 1,
    "a.c[0]": 2, "a.c[1]": 3, "d": 4}``. A top-level array flattens
    to keys like ``"[0].a"``; a top-level scalar is returned
    unchanged, and a top-level empty container becomes ``{}``. Empty
    nested containers are kept as values, and colliding keys raise
    FlattenError (see _flatten_set). An empty-string key keeps its own
    segment: ``{"": {"a": 1}}`` becomes ``{".a": 1}``.

    May raise RecursionError on a document nested past Python's
    recursion limit; callers report that like any other too-deep input.
    """
    if isinstance(data, (dict, list)):
        out: dict = {}
        _flatten_into(data, None, out)
        return out
    return data


class MergeError(ValueError):
    """A --merge input problem, carrying the exit code to report it with:

    1 for an unreadable or invalid file, 2 for a non-object top level.
    """

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def deep_merge(base, override):
    """Return a new dict merging *override* into *base* (both objects).

    Nested dicts merge recursively; every other value — scalars,
    lists, null — is replaced by the later file's value, so lists are
    replaced, not concatenated. Neither input is mutated: merged dicts
    are built fresh, and replaced values are deep-copied so the result
    owns its own structure.
    """
    # Deep-copy the base: a plain dict(base) shares nested dicts and
    # lists with the input, so mutating the merged result used to reach
    # back into the base for keys the override never touched (only
    # overridden keys were detached, via the recursion / deepcopy
    # below). The result must own its whole structure.
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if (key in merged and isinstance(merged[key], dict)
                and isinstance(value, dict)):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_merge_files(paths, dup_keys=False, tolerant=False):
    """Parse each --merge file and deep-merge them into one document.

    Every file must contain a JSON object at the top level. Raises
    MergeError: code 1 for a missing, unreadable, or invalid file
    (naming the file, like the tool's other input errors — a file
    that cannot be read exits inside read_input the same way), code 2
    for a non-object top level.
    """
    merged: dict = {}
    for path in paths:
        raw = read_input(path)
        try:
            data, dup_warnings = parse_json(raw, dup_keys=dup_keys,
                                            tolerant=tolerant)
        except json.JSONDecodeError as exc:
            raise MergeError(f"{path}: invalid JSON: {exc}", 1)
        except RecursionError:
            raise MergeError(f"{path}: invalid JSON: document is nested "
                             f"too deeply", 1)
        for warning in dup_warnings:
            print(f"warning: {path}: {warning}", file=sys.stderr)
        if not isinstance(data, dict):
            raise MergeError(
                f"{path}: top-level value must be a JSON object for "
                f"--merge (got {_top_level_type(data)})", 2)
        merged = deep_merge(merged, data)
    return merged


class SchemaError(ValueError):
    """A --validate-schema-lite schema file problem (exit 2)."""


SCHEMA_TYPES = frozenset(
    {"string", "number", "integer", "boolean", "array", "object",
     "null", "any"})


def _validate_type_spec(spec, where):
    """Check one type spec's shape; raise SchemaError if malformed.

    A spec is a type name ("string", "number", ...), a nested schema
    (an object with "required" and/or "types"), or {"items": <spec>}
    for an array whose elements must all match <spec>. Anything else
    — an unknown type name, a dict mixing "items" with schema keys,
    an empty dict, a list, a number — is a schema error, reported
    before any document is validated so a typo'd schema fails fast
    instead of silently passing documents.
    """
    if isinstance(spec, str):
        if spec not in SCHEMA_TYPES:
            raise SchemaError(
                f"schema {where}: unknown type {spec!r} (expected one of "
                f"{', '.join(sorted(SCHEMA_TYPES))})")
        return
    if isinstance(spec, dict):
        if set(spec) == {"items"}:
            _validate_type_spec(spec["items"], f"{where} items")
            return
        if spec and set(spec) <= {"required", "types"}:
            _validate_schema(spec, where)
            return
        raise SchemaError(
            f"schema {where}: invalid type spec {spec!r}: expected a "
            f"type name, {{\"items\": ...}} or a nested schema "
            f"({{\"required\": [...], \"types\": {{...}}}})")
    raise SchemaError(
        f"schema {where}: invalid type spec {spec!r}: expected a type "
        f"name, {{\"items\": ...}} or a nested schema")


def _validate_schema(schema, where="$schema"):
    """Check a schema object's shape; raise SchemaError if malformed.

    Only "required" (a list of strings) and "types" (an object mapping
    keys to type specs) are known keys; anything else is a typo worth
    failing on rather than silently ignoring.
    """
    if not isinstance(schema, dict):
        raise SchemaError(
            f"schema {where}: must be a JSON object (got "
            f"{_top_level_type(schema)})")
    for key in schema:
        if key not in ("required", "types"):
            raise SchemaError(
                f"schema {where}: unknown key {key!r} (expected "
                f'"required" and/or "types")')
    if "required" in schema:
        required = schema["required"]
        if (not isinstance(required, list)
                or not all(isinstance(k, str) for k in required)):
            raise SchemaError(
                f"schema {where}: \"required\" must be a list of key "
                f"names (got {required!r})")
    if "types" in schema:
        types = schema["types"]
        if not isinstance(types, dict):
            raise SchemaError(
                f"schema {where}: \"types\" must be an object mapping "
                f"keys to type specs (got {types!r})")
        for key, spec in types.items():
            _validate_type_spec(spec, f"{where} types.{key}")


def load_schema_file(path):
    """Read and validate a --validate-schema-lite schema file.

    Raises SchemaError (naming the file) when it cannot be read, is
    not valid JSON, or is malformed — all usage errors, exit 2. A
    leading UTF-8 BOM is stripped, like the input document.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError as exc:
        raise SchemaError(f"cannot read schema file {path}: {exc}")
    except UnicodeDecodeError as exc:
        raise SchemaError(
            f"cannot read schema file {path}: invalid UTF-8: {exc}")
    if raw.startswith("\ufeff"):
        raw = raw[1:]
    try:
        schema = _loads_json(raw)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"schema file {path}: invalid JSON: {exc}")
    _validate_schema(schema)
    return schema


def _check_value(value, spec, path):
    """Return violation strings for *value* against one type *spec*.

    A plain type name checks the JSON type ("number" is int/float but
    not bool; "integer" is int but not bool — JSON true is not a
    number here, matching --diff's bool-vs-int care). A nested schema
    dict requires an object and validates it recursively; {"items":
    <spec>} requires an array and checks every element. "any" always
    passes.
    """
    if isinstance(spec, str):
        if spec == "any":
            return []
        if spec == "string" and isinstance(value, str):
            return []
        if (spec == "number" and isinstance(value, (int, float))
                and not isinstance(value, bool)):
            return []
        if (spec == "integer" and isinstance(value, int)
                and not isinstance(value, bool)):
            return []
        if spec == "boolean" and isinstance(value, bool):
            return []
        if spec == "array" and isinstance(value, list):
            return []
        if spec == "object" and isinstance(value, dict):
            return []
        if spec == "null" and value is None:
            return []
        return [f"{path}: expected {spec}, got {_top_level_type(value)}"]
    if "items" in spec:
        if not isinstance(value, list):
            return [f"{path}: expected array, got "
                    f"{_top_level_type(value)}"]
        violations = []
        for i, item in enumerate(value):
            violations.extend(
                _check_value(item, spec["items"], f"{path}[{i}]"))
        return violations
    # A nested schema: the value must be an object, then it is
    # validated recursively; a non-object is one violation, not a
    # cascade of missing-key complaints about the wrong type.
    if not isinstance(value, dict):
        return [f"{path}: expected object, got {_top_level_type(value)}"]
    return validate_against_schema(value, spec, path)


def validate_against_schema(data, schema, path="$"):
    """Return violation strings for *data* against *schema*.

    "required" keys must be present; "types" entries are checked only
    when the key is present (an absent optional key is not a
    violation). A schema with required/types only makes sense for an
    object, so a non-object document is a single violation. An empty
    schema ({} or one with neither key) accepts any document.
    """
    if "required" in schema or "types" in schema:
        if not isinstance(data, dict):
            return [f"{path}: expected object, got "
                    f"{_top_level_type(data)}"]
    violations = []
    for key in schema.get("required", []):
        if key not in data:
            violations.append(f"{path}.{key}: missing required key")
    for key, spec in schema.get("types", {}).items():
        if key in data:
            violations.extend(
                _check_value(data[key], spec, f"{path}.{key}"))
    return violations


def _json_equal(old, new):
    """JSON equality with type care: true != 1 (bool is not int here),
    while 1 == 1.0 (both JSON numbers)."""
    if isinstance(old, bool) or isinstance(new, bool):
        return type(old) is type(new) and old == new
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return old == new
    return type(old) is type(new) and old == new


def _escape_lone_surrogates(text):
    """Escape lone UTF-16 surrogates in serialized JSON as ``\\uXXXX``.

    ``json.loads`` accepts a lone surrogate escape (``"\\ud800"``) and
    produces a Python string holding that code point, but it is not
    encodable as UTF-8: with ``ensure_ascii=False`` the output used to
    crash with an uncaught UnicodeEncodeError traceback on print (and
    on the --in-place file write). A valid astral character is a
    single Python code point, never a surrogate, so every code point
    in D800-DFFF in serialized output is a lone surrogate; writing it
    back as its ``\\uXXXX`` escape keeps the output valid, encodable
    JSON that round-trips to the same value, while real non-ASCII
    text stays unescaped as before.
    """
    if not any("\ud800" <= ch <= "\udfff" for ch in text):
        return text
    return "".join(
        f"\\u{ord(ch):04x}" if "\ud800" <= ch <= "\udfff" else ch
        for ch in text)


def _diff_value(value):
    """One value rendered compactly for a diff line (truncated if long)."""
    text = _escape_lone_surrogates(
        json.dumps(value, ensure_ascii=False, sort_keys=True))
    if len(text) > 120:
        text = text[:117] + "..."
    return text


def diff_json(old, new, path="$"):
    """Structural diff of two parsed JSON values.

    Returns a list of lines: ``- <path>: <value>`` for keys/elements
    only in *old*, ``+ <path>: <value>`` for ones only in *new*, and
    ``~ <path>: <old> -> <new>`` for changed values. Equal values
    produce no lines. Dicts recurse per key, lists per index.
    """
    diffs = []
    if isinstance(old, dict) and isinstance(new, dict):
        for key in old:
            if key not in new:
                diffs.append(f"- {path}.{key}: {_diff_value(old[key])}")
        for key in new:
            if key not in old:
                diffs.append(f"+ {path}.{key}: {_diff_value(new[key])}")
        for key in old:
            if key in new:
                diffs.extend(diff_json(old[key], new[key], f"{path}.{key}"))
        return diffs
    if isinstance(old, list) and isinstance(new, list):
        shared = min(len(old), len(new))
        for i in range(shared):
            diffs.extend(diff_json(old[i], new[i], f"{path}[{i}]"))
        for i in range(shared, len(old)):
            diffs.append(f"- {path}[{i}]: {_diff_value(old[i])}")
        for i in range(shared, len(new)):
            diffs.append(f"+ {path}[{i}]: {_diff_value(new[i])}")
        return diffs
    if not _json_equal(old, new):
        diffs.append(f"~ {path}: {_diff_value(old)} -> {_diff_value(new)}")
    return diffs


def format_json(data, args):
    """Serialize one parsed JSON value according to the formatting flags."""
    if args.minify:
        text = json.dumps(data, ensure_ascii=False,
                          sort_keys=args.sort_keys,
                          separators=(",", ":"))
    else:
        text = json.dumps(data, ensure_ascii=False,
                          sort_keys=args.sort_keys, indent=args.indent)
    return _escape_lone_surrogates(text)


# ANSI colours for --color, one per token kind.
_COLORS = {
    "key": "\x1b[36m",      # cyan
    "string": "\x1b[32m",   # green
    "number": "\x1b[33m",   # yellow
    "boolean": "\x1b[35m",  # magenta
    "null": "\x1b[90m",     # bright black / grey
}
_COLOR_RESET = "\x1b[0m"


def colorize_json(text):
    """Wrap the tokens of formatted JSON *text* in ANSI colour escapes.

    Keys, string values, numbers, booleans, and null each get their
    own colour; punctuation and whitespace are left plain. The scan
    tracks string state (backslash escapes included), so braces,
    colons, or digits inside a string are never mistaken for syntax,
    and a string is coloured as a key only when the next
    non-whitespace character is ``:``. Stripping the escapes yields
    exactly the input text.
    """
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    j += 1
                    break
                j += 1
            k = j
            while k < n and text[k] in " \t\r\n":
                k += 1
            kind = "key" if k < n and text[k] == ":" else "string"
            out.append(_COLORS[kind] + text[i:j] + _COLOR_RESET)
            i = j
            continue
        if ch == "-" or ch.isdigit():
            j = i
            while j < n and text[j] in "-+0123456789.eE":
                j += 1
            out.append(_COLORS["number"] + text[i:j] + _COLOR_RESET)
            i = j
            continue
        if ch.isalpha():
            j = i
            while j < n and text[j].isalpha():
                j += 1
            word = text[i:j]
            kind = "null" if word == "null" else "boolean"
            out.append(_COLORS[kind] + word + _COLOR_RESET)
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def color_enabled(args):
    """Whether --color output should actually be coloured.

    Colour is opt-in: only an explicit --color enables it (never
    merely because stdout is a terminal), and --color forces it even
    when stdout is a pipe. The one override is NO_COLOR: set to any
    value, including empty, it disables colour, per the NO_COLOR
    convention (https://no-color.org).
    """
    return bool(getattr(args, "color", False)) and "NO_COLOR" not in os.environ


def maybe_colorize(text, args):
    """Colour *text* when --color is in effect, else return it plain."""
    return colorize_json(text) if color_enabled(args) else text


def _top_level_type(data):
    if data is None:
        return "null"
    if isinstance(data, bool):
        return "boolean"
    if isinstance(data, dict):
        return "object"
    if isinstance(data, list):
        return "array"
    if isinstance(data, str):
        return "string"
    return "number"


def compute_stats(data, size_bytes):
    """Summarize a parsed JSON value as a dict.

    ``key_count`` counts every object key at every depth; ``max_depth``
    is 0 for a scalar top-level value, 1 for an empty/flat container,
    and one more per nesting level; ``value_types`` counts every value
    node by JSON type (containers included); ``size_bytes`` is the byte
    length of the input the value came from (or, with --query, of the
    extracted value serialized as compact JSON).

    May raise RecursionError on a document nested past Python's
    recursion limit; callers report that like any other too-deep input.
    """
    counts = {"object": 0, "array": 0, "string": 0,
              "number": 0, "boolean": 0, "null": 0}
    key_count = 0

    def walk(value, depth):
        nonlocal key_count
        if isinstance(value, bool):
            counts["boolean"] += 1
            return depth
        if isinstance(value, dict):
            counts["object"] += 1
            key_count += len(value)
            if not value:
                return depth + 1
            return max(walk(v, depth + 1) for v in value.values())
        if isinstance(value, list):
            counts["array"] += 1
            if not value:
                return depth + 1
            return max(walk(v, depth + 1) for v in value)
        if isinstance(value, str):
            counts["string"] += 1
        elif isinstance(value, (int, float)):
            counts["number"] += 1
        elif value is None:
            counts["null"] += 1
        return depth

    max_depth = walk(data, 0)
    return {
        "top_level_type": _top_level_type(data),
        "key_count": key_count,
        "max_depth": max_depth,
        "value_types": counts,
        "size_bytes": size_bytes,
    }


def process_jsonl(raw, args, query_tokens=None, out_lines=None,
                  schema=None, picks=None, omits=None):
    """Process JSON Lines input.

    Blank lines are skipped. Each non-blank line is parsed on its own;
    a bad line is reported on stderr with its line number and does not
    stop the rest of the file. With --query/--pick, a line whose
    document does not resolve the path is reported the same way. With *schema* given
    (--validate-schema-lite), each line is validated instead of
    printed: a valid line prints nothing (like --check) and a line with
    violations is reported per violation on stderr. Returns 0 if every
    line was valid, else 1.

    Formatted lines are printed to stdout, unless *out_lines* is given
    (the --in-place path): then they are collected there instead, so
    the caller can write the file only when the whole stream was valid.

    Lines are split on '\\n' only. str.splitlines() would also split on
    U+2028/U+2029 and other Unicode line boundaries, which are legal
    inside a JSON string, silently breaking a valid document into two
    invalid fragments.
    """
    had_error = False
    for lineno, line in enumerate(raw.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            data, dup_warnings = parse_json(line, dup_keys=args.dup_keys,
                                            tolerant=args.tolerant)
        except json.JSONDecodeError as exc:
            print(f"error: line {lineno}: invalid JSON: {exc}", file=sys.stderr)
            had_error = True
            continue
        except RecursionError:
            # A line nested past Python's recursion limit used to crash
            # the whole run with a traceback; report it like any other
            # invalid line and keep going.
            print(f"error: line {lineno}: invalid JSON: document is nested "
                  f"too deeply", file=sys.stderr)
            had_error = True
            continue
        for warning in dup_warnings:
            print(f"warning: line {lineno}: {warning}", file=sys.stderr)
        if query_tokens is not None:
            try:
                data = extract_query(data, query_tokens, args.query)
            except QueryError as exc:
                print(f"error: line {lineno}: {exc}", file=sys.stderr)
                had_error = True
                continue
        if picks is not None:
            try:
                data = pick_paths(data, picks)
            except QueryError as exc:
                print(f"error: line {lineno}: {exc}", file=sys.stderr)
                had_error = True
                continue
        if omits is not None:
            try:
                data = omit_paths(data, omits)
            except QueryError as exc:
                print(f"error: line {lineno}: {exc}", file=sys.stderr)
                had_error = True
                continue
            except RecursionError:
                print(f"error: line {lineno}: invalid JSON: document is "
                      f"nested too deeply", file=sys.stderr)
                had_error = True
                continue
        if schema is not None:
            # Schema mode prints nothing for a valid line (like
            # --check); violations are reported per line on stderr
            # and the rest of the file still processes.
            violations = validate_against_schema(data, schema)
            for violation in violations:
                print(f"error: line {lineno}: {violation}",
                      file=sys.stderr)
            if violations:
                had_error = True
            continue
        if args.flatten:
            try:
                data = flatten_json(data)
            except FlattenError as exc:
                print(f"error: line {lineno}: {exc}", file=sys.stderr)
                had_error = True
                continue
            except RecursionError:
                print(f"error: line {lineno}: invalid JSON: document is "
                      f"nested too deeply", file=sys.stderr)
                had_error = True
                continue
        if args.keys_only or args.values_only:
            # After --query/--pick/--omit/--flatten, before --stats
            # and the --check print suppression, so --check also
            # verifies the (transformed) document is an object.
            # --validate-schema-lite is rejected with these flags in
            # main(), so the schema branch above never sees them.
            try:
                data = keys_or_values(
                    data, "keys" if args.keys_only else "values",
                    sort_keys=args.sort_keys)
            except KeysValuesError as exc:
                print(f"error: line {lineno}: {exc}", file=sys.stderr)
                had_error = True
                continue
            except RecursionError:
                print(f"error: line {lineno}: invalid JSON: document is "
                      f"nested too deeply", file=sys.stderr)
                had_error = True
                continue
        if args.stats:
            try:
                if (query_tokens is not None or picks is not None
                        or omits is not None or args.keys_only
                        or args.values_only):
                    size = len(_escape_lone_surrogates(json.dumps(
                        data, ensure_ascii=False,
                        separators=(",", ":"))).encode("utf-8"))
                else:
                    size = len(line.encode("utf-8"))
                stats = compute_stats(data, size)
            except RecursionError:
                print(f"error: line {lineno}: invalid JSON: document is "
                      f"nested too deeply", file=sys.stderr)
                had_error = True
                continue
            # One compact line per document, so the output stays
            # line-delimited like the rest of --jsonl mode.
            text = json.dumps(stats, ensure_ascii=False,
                              sort_keys=args.sort_keys,
                              separators=(",", ":"))
            if out_lines is not None:
                out_lines.append(text)
            else:
                print(text)
            continue
        if not args.check:
            try:
                text = format_json(data, args)
            except RecursionError:
                # json.loads accepted this line (the C scanner recurses
                # less deeply than the pure-Python encoder), but
                # serializing it back out blows the stack. Same clean
                # error, same per-line handling, rest of the file continues.
                print(f"error: line {lineno}: invalid JSON: document is "
                      f"nested too deeply", file=sys.stderr)
                had_error = True
                continue
            if out_lines is not None:
                out_lines.append(text)
            else:
                print(maybe_colorize(text, args))
    return 1 if had_error else 0


def run_diff(old_path, new_path, dup_keys=False, tolerant=False):
    """Compare two JSON files; print differences, exit 0 if identical.

    Diff lines go to stdout, the summary count to stderr; unreadable or
    invalid files are a clean exit 1 like any other bad input.
    """
    docs = []
    for label, path in (("first", old_path), ("second", new_path)):
        raw = read_input(path)
        try:
            data, dup_warnings = parse_json(raw, dup_keys=dup_keys,
                                            tolerant=tolerant)
        except json.JSONDecodeError as exc:
            print(f"error: {label} file {path}: invalid JSON: {exc}",
                  file=sys.stderr)
            return 1
        except RecursionError:
            print(f"error: {label} file {path}: invalid JSON: document is "
                  f"nested too deeply", file=sys.stderr)
            return 1
        for warning in dup_warnings:
            print(f"warning: {label} file: {warning}", file=sys.stderr)
        docs.append(data)
    diffs = diff_json(docs[0], docs[1])
    if not diffs:
        print("identical")
        return 0
    for line in diffs:
        print(line)
    n = len(diffs)
    print(f"# {n} difference{'s' if n != 1 else ''}", file=sys.stderr)
    return 1


def _write_in_place(path, text):
    """Atomically replace *path* with *text* (--in-place).

    Writes a temp file in the same directory, copies the original
    file's permissions onto it, then renames it over the original, so
    a crash mid-write never leaves a half-written file behind. A
    failure is a clean exit 1 like any other unreadable input; the
    original file is left untouched.

    When *path* is a symlink, the rename target is the file the link
    points to, not the link itself: replacing the link would silently
    turn it into a regular file and leave the real file unformatted.
    The temp file is created in the target's directory, so the rename
    stays on one filesystem.
    """
    if os.path.islink(path):
        path = os.path.realpath(path)
    try:
        mode = os.stat(path).st_mode
    except OSError:
        mode = None
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(prefix=".json-formatter-",
                                    dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if mode is not None:
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except OSError as exc:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        print(f"error: cannot write {path}: {exc}", file=sys.stderr)
        sys.exit(1)


def main(argv=None):
    args = parse_args(argv)

    if args.indent < 0:
        print("error: --indent must be >= 0", file=sys.stderr)
        return 2

    if args.keys_only and args.values_only:
        print("error: --keys-only cannot be combined with "
              "--values-only (print the keys or the values, not both)",
              file=sys.stderr)
        return 2

    if args.color:
        # --color only colourizes formatted JSON printed to stdout.
        # The modes below print something else (or nothing, or write
        # the file), so combining them would silently ignore the flag
        # — or, with --in-place, bake ANSI escapes into the file.
        # Reject the combination, like the other mode conflicts.
        conflicts = []
        if args.check:
            conflicts.append("--check")
        if args.stats:
            conflicts.append("--stats")
        if args.diff is not None:
            conflicts.append("--diff")
        if args.in_place:
            conflicts.append("--in-place")
        if args.validate_schema_lite is not None:
            conflicts.append("--validate-schema-lite")
        if conflicts:
            print(f"error: --color cannot be combined with "
                  f"{', '.join(conflicts)} (they do not print "
                  f"formatted JSON to stdout)", file=sys.stderr)
            return 2

    query_tokens = None
    if args.query is not None:
        try:
            query_tokens = parse_query(args.query)
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    picks = None
    if args.pick is not None:
        if args.query is not None:
            print("error: --pick cannot be combined with --query "
                  "(both extract a sub-value; --pick selects several "
                  "paths at once, --query exactly one)",
                  file=sys.stderr)
            return 2
        try:
            picks = [(path, parse_query(path, flag="--pick"))
                     for path in args.pick]
            validate_pick_paths(picks)
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    omits = None
    if args.omit is not None:
        if args.query is not None:
            print("error: --omit cannot be combined with --query "
                  "(--query extracts one value, --omit removes paths "
                  "from the whole document)", file=sys.stderr)
            return 2
        if args.pick is not None:
            print("error: --omit cannot be combined with --pick "
                  "(--pick selects the paths to keep, --omit the "
                  "paths to remove; use one or the other)",
                  file=sys.stderr)
            return 2
        try:
            omits = [(path, parse_query(path, flag="--omit"))
                     for path in args.omit]
            validate_pick_paths(omits, flag="--omit")
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    schema = None
    if args.validate_schema_lite is not None:
        # Schema validation prints its own verdict, not formatted
        # JSON, so the output-shaping flags and the other report modes
        # would be silently ignored if allowed — reject them, the
        # same way --diff rejects its own conflicts below.
        conflicts = []
        if args.diff is not None:
            conflicts.append("--diff")
        if args.check:
            conflicts.append("--check")
        if args.stats:
            conflicts.append("--stats")
        if args.flatten:
            conflicts.append("--flatten")
        if args.keys_only:
            conflicts.append("--keys-only")
        if args.values_only:
            conflicts.append("--values-only")
        if args.in_place:
            conflicts.append("--in-place")
        if args.minify:
            conflicts.append("--minify")
        if args.sort_keys:
            conflicts.append("--sort-keys")
        if args.indent != 2:
            conflicts.append("--indent")
        if conflicts:
            print(f"error: --validate-schema-lite cannot be combined "
                  f"with {', '.join(conflicts)} (it prints its own "
                  f"validation verdict, not formatted JSON)",
                  file=sys.stderr)
            return 2
        try:
            schema = load_schema_file(args.validate_schema_lite)
        except SchemaError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    if args.diff is not None:
        if args.input is not None:
            print("error: --diff takes two files; do not also pass FILE",
                  file=sys.stderr)
            return 2
        # The formatting/query flags only apply to a single document;
        # with --diff they used to be silently ignored, so a typo'd
        # `--diff a b --query x` quietly diffed without extracting
        # anything. Reject the combination instead.
        conflicts = []
        if args.query is not None:
            conflicts.append("--query")
        if args.pick is not None:
            conflicts.append("--pick")
        if args.omit is not None:
            conflicts.append("--omit")
        if args.keys_only:
            conflicts.append("--keys-only")
        if args.values_only:
            conflicts.append("--values-only")
        if args.jsonl:
            conflicts.append("--jsonl")
        if args.check:
            conflicts.append("--check")
        if args.minify:
            conflicts.append("--minify")
        if args.sort_keys:
            conflicts.append("--sort-keys")
        if args.indent != 2:
            conflicts.append("--indent")
        if args.in_place:
            conflicts.append("--in-place")
        if args.stats:
            conflicts.append("--stats")
        if args.flatten:
            conflicts.append("--flatten")
        if args.merge is not None:
            conflicts.append("--merge")
        if conflicts:
            print(f"error: --diff cannot be combined with "
                  f"{', '.join(conflicts)} (they only apply when "
                  f"formatting a single document)", file=sys.stderr)
            return 2
        return run_diff(args.diff[0], args.diff[1],
                        dup_keys=args.dup_keys, tolerant=args.tolerant)

    if args.merge is not None:
        # --merge takes its files as its own arguments; --jsonl and
        # --in-place only make sense for a single input file, so they
        # are rejected here (--diff is rejected by its own guard above).
        if args.input is not None:
            print("error: --merge takes its files as arguments; do not "
                  "also pass FILE", file=sys.stderr)
            return 2
        if len(args.merge) < 2:
            print("error: --merge needs at least two files",
                  file=sys.stderr)
            return 2
        conflicts = []
        if args.jsonl:
            conflicts.append("--jsonl")
        if args.in_place:
            conflicts.append("--in-place")
        if conflicts:
            print(f"error: --merge cannot be combined with "
                  f"{', '.join(conflicts)} (they only apply when "
                  f"formatting a single document)", file=sys.stderr)
            return 2

    if args.in_place:
        # Rewriting only makes sense for a file; --check validates
        # without output and --query/--pick extract a sub-value, so
        # none of them combines with replacing the file.
        if args.input is None:
            print("error: --in-place needs a FILE (input is stdin)",
                  file=sys.stderr)
            return 2
        if args.check:
            print("error: --in-place cannot be combined with --check "
                  "(--check prints nothing to write back)", file=sys.stderr)
            return 2
        if args.query is not None:
            print("error: --in-place cannot be combined with --query "
                  "(it would replace the file with the extracted value)",
                  file=sys.stderr)
            return 2
        if args.pick is not None:
            print("error: --in-place cannot be combined with --pick "
                  "(it would replace the file with only the picked "
                  "paths)", file=sys.stderr)
            return 2
        if args.stats:
            print("error: --in-place cannot be combined with --stats "
                  "(--stats prints a summary instead of formatted JSON)",
                  file=sys.stderr)
            return 2
        if args.keys_only:
            print("error: --in-place cannot be combined with "
                  "--keys-only (it would replace the file with only "
                  "the keys, losing the values)", file=sys.stderr)
            return 2
        if args.values_only:
            print("error: --in-place cannot be combined with "
                  "--values-only (it would replace the file with only "
                  "the values, losing the keys)", file=sys.stderr)
            return 2

    if args.stats and args.check:
        print("error: --stats cannot be combined with --check "
              "(--check prints nothing)", file=sys.stderr)
        return 2

    if args.merge is not None:
        try:
            data = load_merge_files(args.merge, dup_keys=args.dup_keys,
                                    tolerant=args.tolerant)
        except MergeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return exc.code
        # No single input text: --stats sizes the merged value below,
        # like it sizes a --query result.
        raw = None
    else:
        raw = read_input(args.input)

        if args.jsonl:
            # An empty/blank-only stream is a valid stream with zero documents.
            if args.in_place:
                out_lines: list[str] = []
                code = process_jsonl(raw, args, query_tokens, out_lines,
                                     schema=schema, picks=picks,
                                     omits=omits)
                if code == 0:
                    # Only rewrite when every line was valid; a bad line
                    # leaves the file untouched rather than half-rewritten.
                    _write_in_place(args.input,
                                    "".join(line + "\n" for line in out_lines))
                return code
            return process_jsonl(raw, args, query_tokens, schema=schema,
                                 picks=picks, omits=omits)

        if not raw.strip():
            print("error: invalid JSON: empty input", file=sys.stderr)
            return 1

        try:
            data, dup_warnings = parse_json(raw, dup_keys=args.dup_keys,
                                            tolerant=args.tolerant)
        except json.JSONDecodeError as exc:
            print(f"error: invalid JSON: {exc}", file=sys.stderr)
            return 1
        except RecursionError:
            # A document nested past Python's recursion limit used to crash
            # with an uncaught RecursionError traceback; it is invalid input
            # for this tool, so report it cleanly like any other bad JSON.
            print("error: invalid JSON: document is nested too deeply",
                  file=sys.stderr)
            return 1

        for warning in dup_warnings:
            print(f"warning: {warning}", file=sys.stderr)

    if query_tokens is not None:
        try:
            data = extract_query(data, query_tokens, args.query)
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if picks is not None:
        try:
            data = pick_paths(data, picks)
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if omits is not None:
        try:
            data = omit_paths(data, omits)
        except QueryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        except RecursionError:
            print("error: invalid JSON: document is nested too deeply",
                  file=sys.stderr)
            return 1

    if args.flatten:
        try:
            data = flatten_json(data)
        except FlattenError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        except RecursionError:
            print("error: invalid JSON: document is nested too deeply",
                  file=sys.stderr)
            return 1

    if args.keys_only or args.values_only:
        # After --query/--pick/--omit/--merge/--flatten, before
        # --check/--stats, so --check verifies the transformed
        # document is an object and --stats describes the resulting
        # array. --validate-schema-lite is rejected with these
        # flags above, so the schema branch never sees them.
        try:
            data = keys_or_values(
                data, "keys" if args.keys_only else "values",
                sort_keys=args.sort_keys)
        except KeysValuesError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        except RecursionError:
            print("error: invalid JSON: document is nested too deeply",
                  file=sys.stderr)
            return 1

    if schema is not None:
        violations = validate_against_schema(data, schema)
        if not violations:
            print("valid")
            return 0
        for violation in violations:
            print(violation)
        n = len(violations)
        print(f"# {n} violation{'s' if n != 1 else ''}", file=sys.stderr)
        return 1

    if args.check:
        return 0

    if args.stats:
        if (query_tokens is not None or picks is not None
                or omits is not None or args.merge is not None
                or args.keys_only or args.values_only):
            # The summary describes the extracted/merged value; its size
            # is the byte length of that value serialized as compact JSON.
            size = len(_escape_lone_surrogates(json.dumps(
                data, ensure_ascii=False,
                separators=(",", ":"))).encode("utf-8"))
        else:
            size = len(raw.encode("utf-8"))
        try:
            stats = compute_stats(data, size)
        except RecursionError:
            print("error: invalid JSON: document is nested too deeply",
                  file=sys.stderr)
            return 1
        print(format_json(stats, args))
        return 0

    try:
        text = format_json(data, args)
    except RecursionError:
        # json.loads accepted this document (the C scanner recurses less
        # deeply than the pure-Python encoder), but serializing it back
        # out blows the stack. Same clean error as a too-deep parse.
        print("error: invalid JSON: document is nested too deeply",
              file=sys.stderr)
        return 1
    if args.in_place:
        _write_in_place(args.input, text + "\n")
    else:
        print(maybe_colorize(text, args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
