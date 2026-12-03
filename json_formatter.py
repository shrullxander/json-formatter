#!/usr/bin/env python3
"""json-formatter — validate, pretty-print, minify, and sort JSON.

Usage:
    python json_formatter.py [FILE] [--minify] [--sort-keys] [--indent N] [--check]
    python json_formatter.py [FILE] --jsonl [--minify] [--sort-keys] [--indent N] [--check]

If FILE is omitted, JSON is read from stdin. Output goes to stdout.

With --jsonl, input is JSON Lines: one JSON document per line. Blank lines
are skipped; a line that fails to parse is reported on stderr with its line
number and processing continues with the next line.

Exit codes:
    0  success (or valid JSON with --check)
    1  invalid JSON / unreadable input (in --jsonl mode: at least one line invalid)
    2  argument error (argparse default)
"""

import argparse
import json
import signal
import sys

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
    return parser.parse_args(argv)


def read_input(path):
    """Return the raw text of the input, or exit 1 with a clean error."""
    try:
        if path is None:
            return sys.stdin.read()
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError as exc:
        print(f"error: cannot read input: {exc}", file=sys.stderr)
        sys.exit(1)
    except UnicodeDecodeError as exc:
        # A file (or stdin) that is not valid UTF-8 used to crash with an
        # uncaught traceback; report it like any other unreadable input.
        print(f"error: cannot read input: invalid UTF-8: {exc}", file=sys.stderr)
        sys.exit(1)


def format_json(data, args):
    """Serialize one parsed JSON value according to the formatting flags."""
    if args.minify:
        return json.dumps(data, ensure_ascii=False, sort_keys=args.sort_keys,
                          separators=(",", ":"))
    return json.dumps(data, ensure_ascii=False, sort_keys=args.sort_keys,
                      indent=args.indent)


def process_jsonl(raw, args):
    """Process JSON Lines input.

    Blank lines are skipped. Each non-blank line is parsed on its own;
    a bad line is reported on stderr with its line number and does not
    stop the rest of the file. Returns 0 if every line was valid, else 1.
    """
    had_error = False
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"error: line {lineno}: invalid JSON: {exc}", file=sys.stderr)
            had_error = True
            continue
        if not args.check:
            print(format_json(data, args))
    return 1 if had_error else 0


def main(argv=None):
    args = parse_args(argv)

    if args.indent < 0:
        print("error: --indent must be >= 0", file=sys.stderr)
        return 2

    raw = read_input(args.input)

    if args.jsonl:
        # An empty/blank-only stream is a valid stream with zero documents.
        return process_jsonl(raw, args)

    if not raw.strip():
        print("error: invalid JSON: empty input", file=sys.stderr)
        return 1

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON: {exc}", file=sys.stderr)
        return 1

    if args.check:
        return 0

    print(format_json(data, args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
