#!/usr/bin/env python3
"""json-formatter — validate, pretty-print, minify, and sort JSON.

Usage:
    python json_formatter.py [FILE] [--minify] [--sort-keys] [--indent N] [--check]

If FILE is omitted, JSON is read from stdin. Output goes to stdout.

Exit codes:
    0  success (or valid JSON with --check)
    1  invalid JSON / unreadable input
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


def main(argv=None):
    args = parse_args(argv)

    if args.indent < 0:
        print("error: --indent must be >= 0", file=sys.stderr)
        return 2

    raw = read_input(args.input)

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

    if args.minify:
        output = json.dumps(data, ensure_ascii=False, sort_keys=args.sort_keys,
                            separators=(",", ":"))
    else:
        output = json.dumps(data, ensure_ascii=False, sort_keys=args.sort_keys,
                            indent=args.indent)

    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
