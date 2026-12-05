#!/usr/bin/env python3
"""Tests for json_formatter.py (stdlib unittest, no third-party deps).

Run:  python3 -m unittest test_json_formatter -v
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import json_formatter as jf  # noqa: E402


def run_cli(*argv, stdin=None):
    """Run the tool as a subprocess; return (exit_code, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parent / "json_formatter.py"),
         *argv],
        input=stdin, capture_output=True, text=True, timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _write_json(tmp, name, value):
    path = Path(tmp) / name
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _diff(self, old, new):
        a = _write_json(self.tmp.name, "old.json", old)
        b = _write_json(self.tmp.name, "new.json", new)
        return run_cli("--diff", a, b)

    def test_identical(self):
        code, out, _ = self._diff({"a": 1, "b": [1, 2]}, {"a": 1, "b": [1, 2]})
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "identical")

    def test_changed_scalar(self):
        code, out, err = self._diff({"a": 1}, {"a": 2})
        self.assertEqual(code, 1)
        self.assertIn("~ $.a: 1 -> 2", out)
        self.assertIn("1 difference", err)

    def test_added_and_removed_keys(self):
        code, out, err = self._diff({"gone": 1, "same": 2},
                                    {"same": 2, "new": 3})
        self.assertEqual(code, 1)
        self.assertIn('- $.gone: 1', out)
        self.assertIn('+ $.new: 3', out)
        self.assertIn("2 differences", err)

    def test_nested_change(self):
        code, out, _ = self._diff({"a": {"b": {"c": 1}}},
                                  {"a": {"b": {"c": 9}}})
        self.assertEqual(code, 1)
        self.assertIn("~ $.a.b.c: 1 -> 9", out)

    def test_list_element_change(self):
        code, out, _ = self._diff({"xs": [1, 2, 3]}, {"xs": [1, 5, 3]})
        self.assertEqual(code, 1)
        self.assertIn("~ $.xs[1]: 2 -> 5", out)

    def test_list_length_change(self):
        code, out, _ = self._diff({"xs": [1, 2]}, {"xs": [1, 2, 3]})
        self.assertEqual(code, 1)
        self.assertIn("+ $.xs[2]: 3", out)
        code, out, _ = self._diff({"xs": [1, 2, 3]}, {"xs": [1, 2]})
        self.assertIn("- $.xs[2]: 3", out)

    def test_type_change(self):
        code, out, _ = self._diff({"a": {"b": 1}}, {"a": [1]})
        self.assertEqual(code, 1)
        self.assertIn('~ $.a: {"b": 1} -> [1]', out)

    def test_bool_vs_int_is_a_change(self):
        # true != 1 in JSON; a naive `!=` in Python would miss this.
        code, out, _ = self._diff({"a": True}, {"a": 1})
        self.assertEqual(code, 1)
        self.assertIn("~ $.a: true -> 1", out)

    def test_int_vs_float_is_not_a_change(self):
        code, out, _ = self._diff({"a": 1}, {"a": 1.0})
        self.assertEqual(code, 0)

    def test_missing_file(self):
        code, _, err = run_cli("--diff", "/nonexistent/a.json",
                               "/nonexistent/b.json")
        self.assertEqual(code, 1)
        self.assertIn("cannot read input", err)

    def test_invalid_json(self):
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        good = _write_json(self.tmp.name, "good.json", {"a": 1})
        code, _, err = run_cli("--diff", str(bad), good)
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)

    def test_diff_with_positional_is_usage_error(self):
        a = _write_json(self.tmp.name, "a.json", {"x": 1})
        b = _write_json(self.tmp.name, "b.json", {"x": 1})
        code, _, err = run_cli(a, "--diff", a, b)
        self.assertEqual(code, 2)
        self.assertIn("--diff takes two files", err)

    def test_diff_needs_two_files(self):
        a = _write_json(self.tmp.name, "a.json", {"x": 1})
        code, _, err = run_cli("--diff", a)
        self.assertEqual(code, 2)

    def test_diff_unit_direct(self):
        self.assertEqual(jf.diff_json({"a": 1}, {"a": 1}), [])
        self.assertEqual(jf.diff_json([1, 2], [1, 3]),
                         ["~ $[1]: 2 -> 3"])
        self.assertEqual(jf.diff_json({"a": {"b": 1}}, {"a": {}}),
                         ["- $.a.b: 1"])


class RegressionTests(unittest.TestCase):
    def test_pretty_print(self):
        code, out, _ = run_cli(stdin='{"b":1,"a":2}')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"a": 2, "b": 1})

    def test_minify_and_sort_keys(self):
        code, out, _ = run_cli("--minify", "--sort-keys", stdin='{"b":1,"a":2}')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), '{"a":2,"b":1}')

    def test_check_valid_and_invalid(self):
        code, _, _ = run_cli("--check", stdin='{"a": 1}')
        self.assertEqual(code, 0)
        code, _, err = run_cli("--check", stdin='{bad')
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)

    def test_empty_input_rejected(self):
        code, _, err = run_cli(stdin='   ')
        self.assertEqual(code, 1)
        self.assertIn("empty input", err)

    def test_jsonl_mixed_lines(self):
        code, out, err = run_cli("--jsonl", "--minify",
                                 stdin='{"a": 1}\n{bad}\n{"a": 2}\n')
        self.assertEqual(code, 1)
        self.assertIn("line 2", err)
        self.assertEqual([json.loads(line) for line in out.splitlines()],
                         [{"a": 1}, {"a": 2}])

    def test_query_extraction(self):
        code, out, _ = run_cli("--query", "a.b[0]", stdin='{"a": {"b": [7, 8]}}')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "7")

    def test_query_missing_key(self):
        code, _, err = run_cli("--query", "a.zz", stdin='{"a": {}}')
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_indent_negative_rejected(self):
        code, _, err = run_cli("--indent", "-1", stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("--indent must be >= 0", err)

    def test_deep_nesting_clean_error(self):
        # 1500 levels used to crash with an uncaught RecursionError
        # traceback; it must now be a clean exit 1, no traceback.
        deep = "[" * 1500 + "]" * 1500
        code, _, err = run_cli(stdin=deep)
        self.assertEqual(code, 1)
        self.assertIn("nested too deeply", err)
        self.assertNotIn("Traceback", err)

    def test_deep_nesting_jsonl_line_clean_error(self):
        deep = "[" * 1500 + "]" * 1500
        code, out, err = run_cli("--jsonl",
                                 stdin='{"a": 1}\n' + deep + '\n')
        self.assertEqual(code, 1)
        self.assertIn("line 2", err)
        self.assertIn("nested too deeply", err)
        self.assertNotIn("Traceback", err)
        # The good line before it still printed.
        self.assertIn('"a": 1', out)

    def test_moderate_nesting_still_works(self):
        # 100 levels is well within the recursion limit: must format fine.
        doc = "[" * 100 + "]" * 100
        code, out, _ = run_cli(stdin=doc)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), json.loads(doc))


if __name__ == "__main__":
    unittest.main()
