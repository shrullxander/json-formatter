#!/usr/bin/env python3
"""Tests for json_formatter.py (stdlib unittest, no third-party deps).

Run:  python3 -m unittest test_json_formatter -v
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import json_formatter as jf  # noqa: E402


def run_cli(*argv, stdin=None, env=None):
    """Run the tool as a subprocess; return (exit_code, stdout, stderr).

    *env* entries are merged over the current environment; a value of
    None removes the variable (so NO_COLOR tests are hermetic even if
    the developer's shell sets it).
    """
    full_env = dict(os.environ)
    full_env.pop("NO_COLOR", None)
    for key, value in (env or {}).items():
        if value is None:
            full_env.pop(key, None)
        else:
            full_env[key] = value
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parent / "json_formatter.py"),
         *argv],
        input=stdin, capture_output=True, text=True, timeout=30,
        env=full_env,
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


class TestDupKeys(unittest.TestCase):
    """--dup-keys warning mode (v1.4.0)."""

    def test_warnings_name_path_and_key(self):
        data, warnings = jf.parse_json(
            '{"a": {"x": 1, "x": 2}, "b": 1, "b": 2}',
            dup_keys=True)
        self.assertEqual(data, {"a": {"x": 2}, "b": 2})  # last wins
        self.assertIn('duplicate key \'x\' at $.a (kept last value)',
                      warnings)
        self.assertIn('duplicate key \'b\' at $ (kept last value)',
                      warnings)

    def test_no_duplicates_no_warnings(self):
        _, warnings = jf.parse_json('{"a": {"b": [1, 2]}}',
                                    dup_keys=True)
        self.assertEqual(warnings, [])

    def test_flag_off_is_silent(self):
        code, out, err = run_cli("--dup-keys", stdin='{"a": 1, "a": 2}')
        self.assertEqual(code, 0)
        self.assertIn('duplicate key \'a\' at $', err)
        self.assertEqual(json.loads(out), {"a": 2})
        code, _, err = run_cli(stdin='{"a": 1, "a": 2}')
        self.assertEqual(code, 0)
        self.assertNotIn("duplicate key", err)

    def test_warnings_do_not_change_exit_code(self):
        code, _, err = run_cli("--dup-keys", "--check",
                               stdin='{"a": 1, "a": 2}')
        self.assertEqual(code, 0)
        self.assertIn("duplicate key", err)

    def test_jsonl_warnings_carry_line_numbers(self):
        code, out, err = run_cli(
            "--jsonl", "--dup-keys", "--minify",
            stdin='{"a": 1}\n{"b": 1, "b": 2}\n{"c": 3}\n')
        self.assertEqual(code, 0)
        self.assertIn("warning: line 2: duplicate key 'b' at $", err)
        self.assertEqual(len(out.strip().splitlines()), 3)

    def test_diff_warnings_name_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old.json"
            new = Path(d) / "new.json"
            old.write_text('{"a": 1, "a": 2}', encoding="utf-8")
            new.write_text('{"a": 2}', encoding="utf-8")
            code, out, err = run_cli("--diff", str(old), str(new),
                                     "--dup-keys")
        self.assertEqual(code, 0)  # identical after collapse
        self.assertIn("identical", out)
        self.assertIn("warning: first file: duplicate key 'a' at $", err)


class TestDiffConflicts(unittest.TestCase):
    """--diff used to silently ignore the single-document flags."""

    def test_diff_rejects_formatting_flags(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old.json"
            new = Path(d) / "new.json"
            old.write_text('{"a": 1}', encoding="utf-8")
            new.write_text('{"a": 1}', encoding="utf-8")
            for extra in (["--query", "a"], ["--jsonl"], ["--check"],
                          ["--minify"], ["--sort-keys"], ["--indent", "4"],
                          ["--in-place"]):
                code, _, err = run_cli("--diff", str(old), str(new),
                                       *extra)
                self.assertEqual(code, 2, msg=extra)
                self.assertIn("--diff cannot be combined with", err)


class TestInPlace(unittest.TestCase):
    """--in-place (v1.5.0): rewrite the input file with formatted output."""

    def test_pretty_prints_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"b":1,"a":{"x":2,"y":[3,4]}}', encoding="utf-8")
            code, out, err = run_cli(str(p), "--in-place")
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            self.assertEqual(p.read_text(encoding="utf-8"),
                             '{\n  "b": 1,\n  "a": {\n    "x": 2,\n'
                             '    "y": [\n      3,\n      4\n    ]\n  }\n}\n')

    def test_keeps_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": 1}', encoding="utf-8")
            os.chmod(p, 0o640)
            code, _, _ = run_cli(str(p), "--in-place")
            self.assertEqual(code, 0)
            self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o640")

    def test_jsonl_rewrites_every_line(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lines.jsonl"
            p.write_text('{"b":1}\n{"a":2}\n', encoding="utf-8")
            code, out, _ = run_cli(str(p), "--jsonl", "--in-place")
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            self.assertEqual(p.read_text(encoding="utf-8"),
                             '{\n  "b": 1\n}\n{\n  "a": 2\n}\n')

    def test_jsonl_bad_line_leaves_file_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lines.jsonl"
            original = '{"b":1}\nnot json\n{"a":2}\n'
            p.write_text(original, encoding="utf-8")
            code, _, err = run_cli(str(p), "--jsonl", "--in-place")
            self.assertEqual(code, 1)
            self.assertIn("line 2", err)
            self.assertEqual(p.read_text(encoding="utf-8"), original)

    def test_invalid_json_leaves_file_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text('{"a": }', encoding="utf-8")
            code, _, err = run_cli(str(p), "--in-place")
            self.assertEqual(code, 1)
            self.assertIn("invalid JSON", err)
            self.assertEqual(p.read_text(encoding="utf-8"), '{"a": }')

    def test_rejected_with_stdin_check_and_query(self):
        code, _, err = run_cli("--in-place", stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("--in-place needs a FILE", err)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": 1}', encoding="utf-8")
            for extra in (["--check"], ["--query", "a"]):
                code, _, err = run_cli(str(p), "--in-place", *extra)
                self.assertEqual(code, 2, msg=extra)
                self.assertIn("--in-place cannot be combined with", err)
            self.assertEqual(p.read_text(encoding="utf-8"), '{"a": 1}')


class TestStrictConstants(unittest.TestCase):
    """NaN/Infinity/-Infinity are not valid JSON (v1.5.0 fix): they
    used to pass --check and be re-emitted verbatim."""

    def test_check_rejects_constants(self):
        for bad in ('{"a": NaN}', '{"a": Infinity}',
                    '{"a": -Infinity}', '[NaN]'):
            code, out, err = run_cli("--check", stdin=bad)
            self.assertEqual(code, 1, msg=bad)
            self.assertIn("invalid JSON", err)
            self.assertEqual(out, "")

    def test_valid_numbers_still_pass(self):
        for good in ('{"a": 1e3}', '{"a": 1.5}', '{"a": -0.001}',
                     '{"a": "NaN"}'):
            code, _, _ = run_cli("--check", stdin=good)
            self.assertEqual(code, 0, msg=good)

    def test_jsonl_line_with_nan_reported_per_line(self):
        code, out, err = run_cli("--jsonl", stdin='{"a": 1}\n{"b": NaN}\n')
        self.assertEqual(code, 1)
        self.assertIn('{\n  "a": 1\n}', out)
        self.assertIn("line 2", err)
        self.assertIn("invalid JSON", err)

    def test_diff_rejects_constants(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old.json"
            new = Path(d) / "new.json"
            old.write_text('{"a": NaN}', encoding="utf-8")
            new.write_text('{"a": 1}', encoding="utf-8")
            code, _, err = run_cli("--diff", str(old), str(new))
            self.assertEqual(code, 1)
            self.assertIn("invalid JSON", err)


class TestStats(unittest.TestCase):
    """--stats summary mode (v1.6.0)."""

    def test_unit_nested_document(self):
        stats = jf.compute_stats(
            {"a": {"b": [1, "x", True, None]}, "c": 2}, 42)
        self.assertEqual(stats["top_level_type"], "object")
        self.assertEqual(stats["key_count"], 3)
        self.assertEqual(stats["max_depth"], 3)
        self.assertEqual(stats["value_types"],
                         {"object": 2, "array": 1, "string": 1,
                          "number": 2, "boolean": 1, "null": 1})
        self.assertEqual(stats["size_bytes"], 42)

    def test_unit_scalar_and_empty_containers(self):
        self.assertEqual(
            jf.compute_stats(7, 1)["top_level_type"], "number")
        self.assertEqual(jf.compute_stats(7, 1)["max_depth"], 0)
        self.assertEqual(jf.compute_stats(7, 1)["key_count"], 0)
        self.assertEqual(jf.compute_stats(True, 4)["top_level_type"],
                         "boolean")
        self.assertEqual(jf.compute_stats(None, 4)["top_level_type"],
                         "null")
        self.assertEqual(jf.compute_stats({}, 2)["max_depth"], 1)
        self.assertEqual(jf.compute_stats([], 2)["max_depth"], 1)
        self.assertEqual(jf.compute_stats({"a": {}}, 8)["max_depth"], 2)

    def test_cli_stats(self):
        code, out, _ = run_cli(
            "--stats", stdin='{"a": {"b": [1, "x", true, null]}, "c": 2}')
        self.assertEqual(code, 0)
        stats = json.loads(out)
        self.assertEqual(stats["top_level_type"], "object")
        self.assertEqual(stats["key_count"], 3)
        self.assertEqual(stats["max_depth"], 3)
        self.assertEqual(stats["value_types"]["null"], 1)
        # Raw input bytes as read (no trailing newline in this input).
        self.assertEqual(stats["size_bytes"], 42)

    def test_cli_stats_respects_minify(self):
        code, out, _ = run_cli("--stats", "--minify", stdin='{"a": 1}')
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertEqual(json.loads(out)["key_count"], 1)

    def test_cli_stats_jsonl_one_line_per_document(self):
        code, out, err = run_cli("--jsonl", "--stats",
                                 stdin='{"a": 1}\n[1, 2]\n{bad}\n')
        self.assertEqual(code, 1)
        self.assertIn("line 3", err)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["top_level_type"], "object")
        self.assertEqual(json.loads(lines[1])["top_level_type"], "array")
        self.assertEqual(json.loads(lines[1])["value_types"]["number"], 2)
        self.assertEqual(json.loads(lines[1])["size_bytes"], 6)

    def test_cli_stats_of_query_result(self):
        code, out, _ = run_cli("--query", "a", "--stats",
                               stdin='{"a": {"b": [10, 20]}}')
        self.assertEqual(code, 0)
        stats = json.loads(out)
        self.assertEqual(stats["top_level_type"], "object")
        self.assertEqual(stats["key_count"], 1)
        self.assertEqual(stats["max_depth"], 2)
        # Compact serialization of {"b": [10, 20]} is 13 bytes.
        self.assertEqual(stats["size_bytes"], 13)

    def test_cli_stats_invalid_input(self):
        code, out, err = run_cli("--stats", stdin='{bad')
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)
        self.assertEqual(out, "")

    def test_cli_stats_conflicts(self):
        code, _, err = run_cli("--stats", "--check", stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("--stats cannot be combined with", err)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": 1}', encoding="utf-8")
            code, _, err = run_cli(str(p), "--in-place", "--stats")
            self.assertEqual(code, 2)
            self.assertIn("--in-place cannot be combined with --stats", err)
            self.assertEqual(p.read_text(encoding="utf-8"), '{"a": 1}')
            old = _write_json(d, "old.json", {"a": 1})
            new = _write_json(d, "new.json", {"a": 1})
            code, _, err = run_cli("--diff", old, new, "--stats")
            self.assertEqual(code, 2)
            self.assertIn("--diff cannot be combined with --stats", err)


class TestQueryMalformedPaths(unittest.TestCase):
    """Malformed --query paths used to be silently accepted (v1.6.0 fix):
    a key right after an index, an index right after a dot, and a ']'
    inside a key all parsed as if they were valid paths."""

    def test_key_after_index_rejected(self):
        for bad in ("a[0]b", "[0]a", "a[0][1]b"):
            code, _, err = run_cli("--query", bad,
                                   stdin='{"a": [{"b": 5}]}')
            self.assertEqual(code, 2, msg=bad)
            self.assertIn("invalid --query path", err)

    def test_index_after_dot_rejected(self):
        code, _, err = run_cli("--query", "a.[0]",
                               stdin='{"a": [1]}')
        self.assertEqual(code, 2)
        self.assertIn("invalid --query path", err)

    def test_bracket_in_key_rejected(self):
        code, _, err = run_cli("--query", "a]b",
                               stdin='{"a]b": 1}')
        self.assertEqual(code, 2)
        self.assertIn("invalid --query path", err)

    def test_previously_rejected_paths_still_rejected(self):
        for bad in ("a..b", ".a", "a.", "a[", "a[x]", "a[-1]"):
            code, _, err = run_cli("--query", bad, stdin='{"a": 1}')
            self.assertEqual(code, 2, msg=bad)
            self.assertIn("invalid --query path", err)
        code, _, err = run_cli("--query", "", stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("empty --query path", err)

    def test_valid_paths_still_parse(self):
        self.assertEqual(jf.parse_query("a.b[0]"),
                         [("key", "a"), ("key", "b"), ("index", 0)])
        self.assertEqual(jf.parse_query("[0].name"),
                         [("index", 0), ("key", "name")])
        self.assertEqual(jf.parse_query("a[0][1]"),
                         [("key", "a"), ("index", 0), ("index", 1)])
        code, out, _ = run_cli("--query", "a[0].b",
                               stdin='{"a": [{"b": 5}]}')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "5")


class TestTolerant(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, text):
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_trailing_comma_in_object(self):
        code, out, err = run_cli("--tolerant", stdin='{"a": 1,}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": 1})

    def test_trailing_comma_in_array_and_nested(self):
        code, out, err = run_cli("--tolerant",
                                 stdin='{"a": [1, 2,], "b": {"c": 3,},}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": [1, 2], "b": {"c": 3}})

    def test_trailing_comma_still_invalid_without_flag(self):
        code, out, err = run_cli(stdin='{"a": 1,}')
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)

    def test_comma_inside_string_untouched(self):
        code, out, err = run_cli("--tolerant",
                                 stdin='{"a": "x,y", "b": "z]",}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": "x,y", "b": "z]"})

    def test_double_comma_still_invalid(self):
        code, _, err = run_cli("--tolerant", stdin='{"a": 1,, "b": 2}')
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)

    def test_tolerant_with_check(self):
        code, out, err = run_cli("--tolerant", "--check",
                                 stdin='{"a": 1,}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, "")

    def test_tolerant_with_jsonl(self):
        code, out, err = run_cli("--tolerant", "--jsonl", "--minify",
                                 stdin='{"a": 1,}\n{"b": 2}\n')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual([json.loads(line) for line in out.splitlines()],
                         [{"a": 1}, {"b": 2}])

    def test_tolerant_with_diff(self):
        a = self._write("a.json", '{"a": 1,}')
        b = self._write("b.json", '{"a": 1}')
        code, out, _ = run_cli("--tolerant", "--diff", a, b)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "identical")

    def test_tolerant_with_query(self):
        code, out, err = run_cli("--tolerant", "--query", "a",
                                 stdin='{"a": [1, 2,],}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [1, 2])

    def test_tolerant_in_place_writes_canonical_form(self):
        path = self._write("data.json", '{"a": 1,}')
        code, _, err = run_cli("--tolerant", "--in-place", path)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(Path(path).read_text(encoding="utf-8"),
                         '{\n  "a": 1\n}\n')

    def test_strip_trailing_commas_unit(self):
        self.assertEqual(jf.strip_trailing_commas('{"a": 1,}'),
                         '{"a": 1}')
        self.assertEqual(jf.strip_trailing_commas('{"a": "x,}", "b": 1}'),
                         '{"a": "x,}", "b": 1}')
        self.assertEqual(jf.strip_trailing_commas('{"a": "esc\\" ,"}'),
                         '{"a": "esc\\" ,"}')
        self.assertEqual(jf.strip_trailing_commas('[1, 2 , ]'), '[1, 2  ]')
        # In '{"a": 1,,}' only the second comma sits before '}': it is
        # stripped, the first stays, and the result is still invalid —
        # which is why the CLI test above expects exit 1.
        self.assertEqual(jf.strip_trailing_commas('{"a": 1,,}'),
                         '{"a": 1,}')


class TestBom(unittest.TestCase):
    """A UTF-8 byte-order mark is stripped, not rejected as invalid JSON."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _write_bytes(self, name, data: bytes):
        path = Path(self.tmp.name) / name
        path.write_bytes(data)
        return str(path)

    def test_bom_file_formats(self):
        path = self._write_bytes("bom.json", b'\xef\xbb\xbf{"a": 1}\n')
        code, out, err = run_cli(path)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": 1})

    def test_bom_on_stdin_check_passes(self):
        code, out, err = run_cli("--check",
                                 stdin='\ufeff{"a": 1}')
        self.assertEqual(code, 0, msg=err)

    def test_bom_file_diffs_identical_to_plain(self):
        a = self._write_bytes("a.json", b'\xef\xbb\xbf{"a": 1}')
        b = self._write_bytes("b.json", b'{"a": 1}')
        code, out, err = run_cli("--diff", a, b)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), "identical")

    def test_bom_not_counted_in_stats_size(self):
        path = self._write_bytes("bom.json", b'\xef\xbb\xbf{"a": 1}')
        code, out, err = run_cli("--stats", path)
        self.assertEqual(code, 0, msg=err)
        # 8 bytes of JSON text; the 3 BOM bytes are not counted.
        self.assertEqual(json.loads(out)["size_bytes"], 8)


class TestFlatten(unittest.TestCase):
    """--flatten (v1.8.0): nested objects/arrays to dot-notation keys."""

    def test_flattens_nested_objects_and_arrays(self):
        self.assertEqual(
            jf.flatten_json({"a": {"b": 1, "c": [2, 3]}, "d": 4}),
            {"a.b": 1, "a.c[0]": 2, "a.c[1]": 3, "d": 4})

    def test_flattens_top_level_array(self):
        self.assertEqual(jf.flatten_json([{"a": 1}, 2]),
                         {"[0].a": 1, "[1]": 2})

    def test_scalar_and_empty_containers(self):
        self.assertEqual(jf.flatten_json(5), 5)
        self.assertEqual(jf.flatten_json("x"), "x")
        self.assertEqual(jf.flatten_json({}), {})
        self.assertEqual(jf.flatten_json([]), {})
        self.assertEqual(jf.flatten_json({"a": {}, "b": []}),
                         {"a": {}, "b": []})
        self.assertEqual(jf.flatten_json({"a": {"b": {}}}), {"a.b": {}})

    def test_collision_is_an_error(self):
        with self.assertRaisesRegex(jf.FlattenError, "would collide"):
            jf.flatten_json({"a.b": 1, "a": {"b": 2}})
        with self.assertRaisesRegex(jf.FlattenError, "would collide"):
            jf.flatten_json({"a": {"b": 1}, "a.b": 2})

    def test_cli_flatten(self):
        code, out, err = run_cli(
            "--flatten", stdin='{"a": {"b": 1, "c": [2, 3]}, "d": 4}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         {"a.b": 1, "a.c[0]": 2, "a.c[1]": 3, "d": 4})

    def test_cli_flatten_collision_is_clean_error(self):
        code, out, err = run_cli("--flatten",
                                 stdin='{"a.b": 1, "a": {"b": 2}}')
        self.assertEqual(code, 1)
        self.assertIn("would collide", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(out, "")

    def test_cli_flatten_composes_with_query(self):
        code, out, err = run_cli("--flatten", "--query", "a",
                                 stdin='{"a": {"b": 1}, "z": 9}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"b": 1})

    def test_cli_flatten_composes_with_jsonl_and_minify(self):
        code, out, err = run_cli("--flatten", "--jsonl", "--minify",
                                 stdin='{"a": {"b": 1}}\n{"x": [1, 2]}\n')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, '{"a.b":1}\n{"x[0]":1,"x[1]":2}\n')

    def test_cli_flatten_composes_with_stats(self):
        # The summary describes the flattened value: 2 keys, depth 1.
        code, out, err = run_cli("--flatten", "--stats",
                                 stdin='{"a": {"b": 1, "c": 2}}')
        self.assertEqual(code, 0, msg=err)
        stats = json.loads(out)
        self.assertEqual(stats["key_count"], 2)
        self.assertEqual(stats["max_depth"], 1)

    def test_cli_flatten_rejected_with_diff(self):
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "old.json", {"a": 1})
            b = _write_json(d, "new.json", {"a": 2})
            code, _, err = run_cli("--diff", a, b, "--flatten")
            self.assertEqual(code, 2)
            self.assertIn("--diff cannot be combined with --flatten", err)

    def test_cli_flatten_in_place_writes_flat_form(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": {"b": 1}}', encoding="utf-8")
            code, _, err = run_cli(str(p), "--flatten", "--in-place")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")),
                             {"a.b": 1})


class TestInPlaceSymlink(unittest.TestCase):
    """--in-place on a symlink (v1.8.0 fix): the write used to replace
    the link itself with a regular file, leaving the real file
    unformatted."""

    def test_in_place_follows_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "target.json"
            target.write_text('{"b":  1}', encoding="utf-8")
            link = Path(d) / "link.json"
            os.symlink(target, link)
            code, _, err = run_cli(str(link), "--in-place")
            self.assertEqual(code, 0, msg=err)
            self.assertTrue(link.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"),
                             '{\n  "b": 1\n}\n')


class TestMerge(unittest.TestCase):
    """--merge (v1.9.0): deep-merge JSON objects from two or more files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, value):
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return str(path)

    def test_deep_merge_unit(self):
        self.assertEqual(
            jf.deep_merge({"a": {"x": 1, "y": 2}, "k": 1},
                          {"a": {"y": 9, "z": 3}, "n": True}),
            {"a": {"x": 1, "y": 9, "z": 3}, "k": 1, "n": True})

    def test_deep_merge_lists_replaced_not_concatenated(self):
        self.assertEqual(jf.deep_merge({"xs": [1, 2]}, {"xs": [7]}),
                         {"xs": [7]})
        self.assertEqual(jf.deep_merge({"xs": [1]}, {"xs": []}),
                         {"xs": []})

    def test_deep_merge_scalar_overrides_and_vice_versa(self):
        # A scalar replaces a dict, and a dict replaces a scalar: only
        # dict-into-dict recurses.
        self.assertEqual(jf.deep_merge({"a": {"x": 1}}, {"a": 5}),
                         {"a": 5})
        self.assertEqual(jf.deep_merge({"a": 5}, {"a": {"x": 1}}),
                         {"a": {"x": 1}})
        self.assertEqual(jf.deep_merge({"a": None}, {"a": 1}), {"a": 1})

    def test_deep_merge_does_not_mutate_inputs(self):
        base = {"a": {"x": 1}, "xs": [1, 2]}
        override = {"a": {"y": 2}, "xs": [3]}
        merged = jf.deep_merge(base, override)
        self.assertEqual(merged, {"a": {"x": 1, "y": 2}, "xs": [3]})
        self.assertEqual(base, {"a": {"x": 1}, "xs": [1, 2]})
        self.assertEqual(override, {"a": {"y": 2}, "xs": [3]})
        # Mutating the result must not reach back into the inputs.
        merged["a"]["x"] = 99
        merged["xs"].append(4)
        self.assertEqual(base, {"a": {"x": 1}, "xs": [1, 2]})

    def test_deep_merge_result_is_detached_for_base_only_keys(self):
        # Regression (v1.10.0): values that came only from the base
        # were shared by reference with the merged result, so mutating
        # the result mutated the base input. Only overridden keys were
        # detached; a key the override never touches was aliased.
        base = {"a": {"x": 1}, "xs": [1, 2]}
        override = {"b": 2}
        merged = jf.deep_merge(base, override)
        self.assertEqual(merged, {"a": {"x": 1}, "xs": [1, 2], "b": 2})
        merged["a"]["x"] = 99
        merged["xs"].append(3)
        self.assertEqual(base, {"a": {"x": 1}, "xs": [1, 2]})
        self.assertEqual(override, {"b": 2})

    def test_cli_basic_merge_later_file_wins(self):
        a = self._write("a.json", {"a": 1, "b": 2})
        b = self._write("b.json", {"b": 20, "c": 3})
        code, out, err = run_cli("--merge", a, b, "--minify")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": 1, "b": 20, "c": 3})

    def test_cli_deep_merge_and_list_replacement(self):
        a = self._write("a.json",
                        {"a": {"x": 1, "y": 2}, "xs": [1, 2], "keep": 1})
        b = self._write("b.json",
                        {"a": {"y": 9, "z": 3}, "xs": [7]})
        code, out, err = run_cli("--merge", a, b)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         {"a": {"x": 1, "y": 9, "z": 3}, "xs": [7],
                          "keep": 1})

    def test_cli_three_files_apply_in_order(self):
        a = self._write("a.json", {"v": 1, "x": 1})
        b = self._write("b.json", {"v": 2})
        c = self._write("c.json", {"v": 3, "y": 1})
        code, out, err = run_cli("--merge", a, b, c, "--minify")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"v": 3, "x": 1, "y": 1})

    def test_cli_non_object_top_level_is_usage_error(self):
        a = self._write("a.json", {"a": 1})
        for bad in ([1, 2], "text", 5, None, True):
            b = self._write("b.json", bad)
            code, out, err = run_cli("--merge", a, b)
            self.assertEqual(code, 2, msg=bad)
            self.assertIn(b, err)
            self.assertIn("top-level value must be a JSON object", err)
            self.assertEqual(out, "")

    def test_cli_missing_file_errors_cleanly(self):
        a = self._write("a.json", {"a": 1})
        code, out, err = run_cli("--merge", a, "/nonexistent/b.json")
        self.assertEqual(code, 1)
        self.assertIn("cannot read input", err)
        self.assertIn("/nonexistent/b.json", err)
        self.assertEqual(out, "")

    def test_cli_invalid_json_names_the_file(self):
        a = self._write("a.json", {"a": 1})
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        code, out, err = run_cli("--merge", a, str(bad))
        self.assertEqual(code, 1)
        self.assertIn(str(bad), err)
        self.assertIn("invalid JSON", err)
        self.assertEqual(out, "")

    def test_cli_needs_two_files(self):
        a = self._write("a.json", {"a": 1})
        code, _, err = run_cli("--merge", a)
        self.assertEqual(code, 2)
        self.assertIn("at least two files", err)

    def test_cli_rejects_positional_file(self):
        a = self._write("a.json", {"a": 1})
        b = self._write("b.json", {"b": 2})
        code, _, err = run_cli(a, "--merge", a, b)
        self.assertEqual(code, 2)
        self.assertIn("do not also pass FILE", err)

    def test_cli_conflicts_with_jsonl_diff_and_in_place(self):
        a = self._write("a.json", {"a": 1})
        b = self._write("b.json", {"b": 2})
        code, _, err = run_cli("--merge", a, b, "--jsonl")
        self.assertEqual(code, 2)
        self.assertIn("--merge cannot be combined with --jsonl", err)
        code, _, err = run_cli("--merge", a, b, "--in-place")
        self.assertEqual(code, 2)
        self.assertIn("--merge cannot be combined with --in-place", err)
        code, _, err = run_cli("--diff", a, b, "--merge", a, b)
        self.assertEqual(code, 2)
        self.assertIn("--diff cannot be combined with --merge", err)

    def test_cli_composes_with_sort_keys_minify_and_indent(self):
        a = self._write("a.json", {"b": 1, "a": {"z": 1}})
        b = self._write("b.json", {"a": {"y": 2}})
        code, out, err = run_cli("--merge", a, b, "--minify",
                                 "--sort-keys")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), '{"a":{"y":2,"z":1},"b":1}')
        code, out, err = run_cli("--merge", a, b, "--indent", "4")
        self.assertEqual(code, 0, msg=err)
        self.assertIn('    "a": {', out)

    def test_cli_composes_with_query(self):
        a = self._write("a.json", {"a": {"x": 1}})
        b = self._write("b.json", {"a": {"x": 9, "y": 2}})
        code, out, err = run_cli("--merge", a, b, "--query", "a.x")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), "9")
        code, _, err = run_cli("--merge", a, b, "--query", "a.zz")
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_cli_composes_with_stats_and_check(self):
        a = self._write("a.json", {"a": {"x": 1}, "k": 1})
        b = self._write("b.json", {"a": {"y": 2}})
        code, out, err = run_cli("--merge", a, b, "--stats")
        self.assertEqual(code, 0, msg=err)
        stats = json.loads(out)
        self.assertEqual(stats["top_level_type"], "object")
        self.assertEqual(stats["key_count"], 4)
        # Compact serialization of the merged document.
        self.assertEqual(stats["size_bytes"],
                         len(b'{"a":{"x":1,"y":2},"k":1}'))
        code, out, err = run_cli("--merge", a, b, "--check")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, "")


class TestFlattenEmptyKey(unittest.TestCase):
    """--flatten with an empty-string key (v1.9.0 fix): the empty key
    used to vanish — ``{"": {"a": 1}}`` flattened to ``{"a": 1}``,
    silently merging its contents into the top level and reporting a
    spurious collision against a real top-level ``"a"``."""

    def test_empty_key_keeps_its_segment(self):
        self.assertEqual(jf.flatten_json({"": {"a": 1}}), {".a": 1})
        self.assertEqual(jf.flatten_json({"": 1}), {"": 1})
        self.assertEqual(jf.flatten_json({"": {"b": 2}, "a": 1}),
                         {".b": 2, "a": 1})
        self.assertEqual(jf.flatten_json({"": {}}), {"": {}})

    def test_empty_key_does_not_collide_with_top_level_key(self):
        self.assertEqual(jf.flatten_json({"": {"a": 1}, "a": 2}),
                         {".a": 1, "a": 2})

    def test_real_collision_still_reported(self):
        with self.assertRaisesRegex(jf.FlattenError, "would collide"):
            jf.flatten_json({"a.b": 1, "a": {"b": 2}})

    def test_cli_flatten_empty_key(self):
        code, out, err = run_cli("--flatten", stdin='{"": {"a": 1}}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {".a": 1})


class TestValidateSchemaLite(unittest.TestCase):
    """--validate-schema-lite (v1.10.0): tiny schema validation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _schema(self, schema):
        path = Path(self.tmp.name) / "schema.json"
        path.write_text(json.dumps(schema), encoding="utf-8")
        return str(path)

    def _validate(self, doc, schema):
        return run_cli("--validate-schema-lite", self._schema(schema),
                       stdin=doc)

    def test_valid_document_prints_valid(self):
        code, out, err = self._validate(
            '{"name": "ada", "age": 36, "admin": false}',
            {"required": ["name", "age"],
             "types": {"name": "string", "age": "integer",
                       "admin": "boolean"}})
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "valid")
        self.assertEqual(err, "")

    def test_missing_required_key(self):
        code, out, err = self._validate(
            '{"age": 36}', {"required": ["name", "age"]})
        self.assertEqual(code, 1)
        self.assertIn("$.name: missing required key", out)
        self.assertNotIn("$.age", out)
        self.assertIn("1 violation", err)

    def test_wrong_type(self):
        code, out, _ = self._validate(
            '{"age": "36"}', {"types": {"age": "integer"}})
        self.assertEqual(code, 1)
        self.assertIn("$.age: expected integer, got string", out)

    def test_bool_is_not_a_number(self):
        # JSON true is not a number — same care as --diff's bool/int split.
        for spec in ("integer", "number"):
            code, out, _ = self._validate(
                '{"a": true}', {"types": {"a": spec}})
            self.assertEqual(code, 1, msg=spec)
            self.assertIn(f"$.a: expected {spec}, got boolean", out)

    def test_number_accepts_int_and_float(self):
        for value in ("1", "1.5"):
            code, out, _ = self._validate(
                '{"a": %s}' % value, {"types": {"a": "number"}})
            self.assertEqual(code, 0, msg=value)
            self.assertEqual(out.strip(), "valid")

    def test_absent_optional_key_is_fine(self):
        code, out, _ = self._validate(
            '{"a": 1}', {"types": {"b": "string"}})
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "valid")

    def test_any_accepts_everything(self):
        for value in ('1', '"x"', 'true', 'null', '[1]', '{"k": 1}'):
            code, out, _ = self._validate(
                '{"a": %s}' % value, {"types": {"a": "any"}})
            self.assertEqual(code, 0, msg=value)

    def test_non_object_document(self):
        code, out, _ = self._validate(
            '[1, 2]', {"required": ["a"]})
        self.assertEqual(code, 1)
        self.assertIn("$: expected object, got array", out)

    def test_nested_schema(self):
        schema = {"types": {"address": {"required": ["city"],
                                        "types": {"city": "string",
                                                  "zip": "string"}}}}
        code, out, _ = self._validate(
            '{"address": {"city": "Springfield", "zip": "12345"}}',
            schema)
        self.assertEqual(code, 0)
        code, out, _ = self._validate(
            '{"address": {"zip": 12345}}', schema)
        self.assertEqual(code, 1)
        self.assertIn("$.address.city: missing required key", out)
        self.assertIn("$.address.zip: expected string, got number", out)
        code, out, _ = self._validate(
            '{"address": "nowhere"}', schema)
        self.assertEqual(code, 1)
        self.assertIn("$.address: expected object, got string", out)

    def test_items_type(self):
        schema = {"types": {"tags": {"items": "string"}}}
        code, out, _ = self._validate('{"tags": ["a", "b"]}', schema)
        self.assertEqual(code, 0)
        code, out, _ = self._validate('{"tags": ["a", 1]}', schema)
        self.assertEqual(code, 1)
        self.assertIn("$.tags[1]: expected string, got number", out)
        code, out, _ = self._validate('{"tags": "a"}', schema)
        self.assertEqual(code, 1)
        self.assertIn("$.tags: expected array, got string", out)

    def test_empty_schema_accepts_anything(self):
        for doc in ('{"a": 1}', '[1]', '"x"', '5'):
            code, out, _ = self._validate(doc, {})
            self.assertEqual(code, 0, msg=doc)

    def test_invalid_json_still_exit_1(self):
        code, out, err = self._validate('{bad', {"required": ["a"]})
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", err)
        self.assertEqual(out, "")

    def test_schema_file_problems_are_usage_errors(self):
        # Missing file.
        code, _, err = run_cli("--validate-schema-lite",
                               "/nonexistent/s.json", stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("cannot read schema file", err)
        # Invalid JSON in the schema.
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        code, _, err = run_cli("--validate-schema-lite", str(bad),
                               stdin='{"a": 1}')
        self.assertEqual(code, 2)
        self.assertIn("invalid JSON", err)
        # Malformed schema shapes.
        for schema in ({"required": "name"},
                       {"required": [1]},
                       {"types": ["string"]},
                       {"types": {"a": "date"}},
                       {"types": {"a": {"items": "date"}}},
                       {"types": {"a": {}}},
                       {"types": {"a": {"items": "string",
                                        "required": []}}},
                       {"bogus": True},
                       ["not", "an", "object"]):
            path = self._schema(schema)
            code, _, err = run_cli("--validate-schema-lite", path,
                                   stdin='{"a": 1}')
            self.assertEqual(code, 2, msg=schema)
            self.assertIn("schema", err)

    def test_conflicts(self):
        schema = self._schema({"required": ["a"]})
        for extra in (["--check"], ["--stats"], ["--flatten"],
                      ["--minify"], ["--sort-keys"], ["--indent", "4"]):
            code, _, err = run_cli("--validate-schema-lite", schema,
                                   *extra, stdin='{"a": 1}')
            self.assertEqual(code, 2, msg=extra)
            self.assertIn("--validate-schema-lite cannot be combined "
                          "with", err)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": 1}', encoding="utf-8")
            code, _, err = run_cli(str(p), "--validate-schema-lite",
                                   schema, "--in-place")
            self.assertEqual(code, 2)
            self.assertIn("--validate-schema-lite cannot be combined "
                          "with --in-place", err)
            self.assertEqual(p.read_text(encoding="utf-8"), '{"a": 1}')
            a = _write_json(d, "old.json", {"a": 1})
            b = _write_json(d, "new.json", {"a": 1})
            code, _, err = run_cli("--diff", a, b,
                                   "--validate-schema-lite", schema)
            self.assertEqual(code, 2)
            self.assertIn("--validate-schema-lite cannot be combined "
                          "with --diff", err)

    def test_composes_with_query(self):
        schema = self._schema({"required": ["b"],
                               "types": {"b": "integer"}})
        code, out, _ = run_cli("--validate-schema-lite", schema,
                               "--query", "a", stdin='{"a": {"b": 2}}')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "valid")
        code, out, _ = run_cli("--validate-schema-lite", schema,
                               "--query", "a", stdin='{"a": {"b": "x"}}')
        self.assertEqual(code, 1)
        self.assertIn("$.b: expected integer, got string", out)

    def test_composes_with_jsonl(self):
        schema = self._schema({"required": ["a"],
                               "types": {"a": "integer"}})
        code, out, err = run_cli("--validate-schema-lite", schema,
                                 "--jsonl",
                                 stdin='{"a": 1}\n{"b": 2}\n{"a": "x"}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("error: line 2: $.a: missing required key", err)
        self.assertIn("error: line 3: $.a: expected integer, got string",
                      err)

    def test_composes_with_merge(self):
        a = _write_json(self.tmp.name, "a.json", {"a": 1})
        b = _write_json(self.tmp.name, "b.json", {"b": "x"})
        schema = self._schema({"required": ["a", "b"],
                               "types": {"b": "string"}})
        code, out, _ = run_cli("--merge", a, b, "--validate-schema-lite",
                               schema)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "valid")

    def test_unit_validate_against_schema(self):
        self.assertEqual(jf.validate_against_schema(
            {"a": 1}, {"required": ["a"], "types": {"a": "integer"}}), [])
        self.assertEqual(jf.validate_against_schema(
            {"a": "x"}, {"types": {"a": "integer"}}),
            ["$.a: expected integer, got string"])

    def test_unit_schema_structure_validation(self):
        with self.assertRaisesRegex(jf.SchemaError, "unknown type"):
            jf._validate_schema({"types": {"a": "date"}})
        with self.assertRaisesRegex(jf.SchemaError, "unknown key"):
            jf._validate_schema({"bogus": True})
        with self.assertRaisesRegex(jf.SchemaError, "must be a list"):
            jf._validate_schema({"required": "a"})
        # Nested and items specs validate recursively.
        jf._validate_schema({"types": {"a": {"items": "string"},
                                     "b": {"required": ["x"]}}})
        with self.assertRaisesRegex(jf.SchemaError, "invalid type spec"):
            jf._validate_schema({"types": {"a": {"items": "string",
                                                 "required": []}}})


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text):
    return ANSI_RE.sub("", text)


class TestColor(unittest.TestCase):
    """--color (v1.11.0): ANSI syntax highlighting, opt-in only."""

    def test_unit_token_colours(self):
        text = '{\n  "a": "x",\n  "n": -1.5,\n  "b": true,\n  "z": null\n}'
        coloured = jf.colorize_json(text)
        self.assertIn('\x1b[36m"a"\x1b[0m', coloured)    # key: cyan
        self.assertIn('\x1b[32m"x"\x1b[0m', coloured)    # string: green
        self.assertIn('\x1b[33m-1.5\x1b[0m', coloured)   # number: yellow
        self.assertIn('\x1b[35mtrue\x1b[0m', coloured)   # boolean: magenta
        self.assertIn('\x1b[90mnull\x1b[0m', coloured)   # null: grey
        self.assertEqual(strip_ansi(coloured), text)

    def test_unit_string_contents_are_not_syntax(self):
        # Colons, braces, digits and keywords inside a string stay part
        # of that string token; an escaped quote does not end it.
        text = '{"k:1": "a{b} 42 true \\"q\\"", "arr": ["s", 2]}'
        coloured = jf.colorize_json(text)
        self.assertEqual(strip_ansi(coloured), text)
        self.assertIn('\x1b[36m"k:1"\x1b[0m', coloured)
        self.assertIn('\x1b[32m"a{b} 42 true \\"q\\""\x1b[0m', coloured)
        self.assertIn('\x1b[32m"s"\x1b[0m', coloured)  # array string, not key
        self.assertIn('\x1b[33m2\x1b[0m', coloured)

    def test_cli_color_forces_colour_through_a_pipe(self):
        # Subprocess stdout is a pipe, not a tty: --color still colours.
        code, out, err = run_cli("--color", stdin='{"a": 1}')
        self.assertEqual(code, 0, msg=err)
        self.assertIn("\x1b[", out)
        self.assertEqual(json.loads(strip_ansi(out)), {"a": 1})

    def test_cli_no_flag_no_colour(self):
        code, out, _ = run_cli(stdin='{"a": 1}')
        self.assertEqual(code, 0)
        self.assertNotIn("\x1b[", out)

    def test_cli_no_color_env_disables(self):
        for value in ("1", ""):  # any value, even empty, disables
            code, out, err = run_cli("--color", stdin='{"a": 1}',
                                     env={"NO_COLOR": value})
            self.assertEqual(code, 0, msg=err)
            self.assertNotIn("\x1b[", out, msg=repr(value))
            self.assertEqual(json.loads(out), {"a": 1})

    def test_cli_composes_with_minify_query_jsonl_flatten_merge(self):
        code, out, err = run_cli("--color", "--minify", "--sort-keys",
                                 stdin='{"b": [1], "a": "x"}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(strip_ansi(out).strip(), '{"a":"x","b":[1]}')
        code, out, err = run_cli("--color", "--query", "a",
                                 stdin='{"a": {"b": 2}}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(strip_ansi(out)), {"b": 2})
        code, out, err = run_cli("--color", "--jsonl", "--minify",
                                 stdin='{"a": 1}\n{"b": "x"}\n')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(strip_ansi(out), '{"a":1}\n{"b":"x"}\n')
        self.assertEqual(out.count("\x1b[36m"), 2)  # one key per line
        code, out, err = run_cli("--color", "--flatten",
                                 stdin='{"a": {"b": 1}}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(strip_ansi(out)), {"a.b": 1})
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "a.json", {"a": 1})
            b = _write_json(d, "b.json", {"b": 2})
            code, out, err = run_cli("--color", "--merge", a, b)
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(strip_ansi(out)),
                             {"a": 1, "b": 2})

    def test_cli_conflicts_are_usage_errors(self):
        for extra in (["--check"], ["--stats"]):
            code, out, err = run_cli("--color", *extra, stdin='{"a": 1}')
            self.assertEqual(code, 2, msg=extra)
            self.assertIn("--color cannot be combined with", err)
            self.assertEqual(out, "")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text('{"a": 1}', encoding="utf-8")
            code, _, err = run_cli(str(p), "--color", "--in-place")
            self.assertEqual(code, 2)
            self.assertIn("--color cannot be combined with --in-place",
                          err)
            # No ANSI escapes were baked into the file.
            self.assertEqual(p.read_text(encoding="utf-8"), '{"a": 1}')
            schema = _write_json(d, "schema.json",
                                 {"required": ["a"]})
            code, _, err = run_cli("--color", "--validate-schema-lite",
                                   schema, stdin='{"a": 1}')
            self.assertEqual(code, 2)
            self.assertIn("--validate-schema-lite", err)
            a = _write_json(d, "old.json", {"a": 1})
            b = _write_json(d, "new.json", {"a": 1})
            code, _, err = run_cli("--color", "--diff", a, b)
            self.assertEqual(code, 2)
            self.assertIn("--color cannot be combined with --diff", err)


class TestLoneSurrogates(unittest.TestCase):
    """Lone surrogate escapes (v1.11.0 fix): ``"\\ud800"`` parses, but
    the value is not UTF-8 encodable, so printing the formatted output
    used to crash with an uncaught UnicodeEncodeError traceback. The
    output now writes the surrogate back as its ``\\uXXXX`` escape."""

    def test_cli_value_and_key_round_trip(self):
        code, out, err = run_cli(stdin=r'"\ud800"')
        self.assertEqual(code, 0, msg=err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(out.strip(), r'"\ud800"')
        self.assertEqual(json.loads(out), "\ud800")
        code, out, err = run_cli("--minify", stdin=r'{"\ud800": 1}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), r'{"\ud800":1}')

    def test_cli_real_non_ascii_stays_unescaped(self):
        # Only lone surrogates are escaped; ordinary UTF-8 text and
        # astral characters keep printing as themselves.
        code, out, err = run_cli(stdin='{"a": "héllo 😀"}')
        self.assertEqual(code, 0, msg=err)
        self.assertIn("héllo 😀", out)

    def test_cli_jsonl_and_in_place(self):
        code, out, err = run_cli("--jsonl", "--minify",
                                 stdin='{"a": 1}\n"\\udfff"\n')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, '{"a":1}\n"\\udfff"\n')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text(r'{"a": "\ud800"}', encoding="utf-8")
            code, _, err = run_cli(str(p), "--in-place")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")),
                             {"a": "\ud800"})

    def test_cli_diff_and_stats_do_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old.json"
            new = Path(d) / "new.json"
            old.write_text(r'{"a": "\ud800"}', encoding="utf-8")
            new.write_text(r'{"a": "x"}', encoding="utf-8")
            code, out, err = run_cli("--diff", str(old), str(new))
            self.assertEqual(code, 1)
            self.assertIn(r'~ $.a: "\ud800" -> "x"', out)
            self.assertNotIn("Traceback", err)
        # --stats sizes the extracted value by encoding it: same crash.
        code, out, err = run_cli("--query", "a", "--stats",
                                 stdin=r'{"a": "\ud800"}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out)["size_bytes"],
                         len(r'"\ud800"'))


class TestPick(unittest.TestCase):
    """--pick PATH (repeatable, v1.12.0): select several key paths at
    once, printed as one document that keeps their structure."""

    DOC = ('{"user": {"name": "ada", "age": 36, "pw": "x"},'
           ' "city": "Paris", "xs": [10, 20, 30]}')

    def test_cli_multiple_paths_keep_structure_and_order(self):
        code, out, err = run_cli("--pick", "user.name", "--pick",
                                 "user.age", "--pick", "city",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        picked = json.loads(out)
        self.assertEqual(picked, {"user": {"name": "ada", "age": 36},
                                  "city": "Paris"})
        self.assertEqual(list(picked), ["user", "city"])
        self.assertEqual(list(picked["user"]), ["name", "age"])

    def test_cli_array_indexes_keep_position_with_null_gaps(self):
        code, out, err = run_cli("--pick", "xs[2]", "--pick", "xs[0]",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"xs": [10, None, 30]})
        code, out, err = run_cli("--pick", "[1].name", "--pick", "[0].name",
                                 stdin='[{"name": "ada"}, {"name": "bob"}]')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         [{"name": "ada"}, {"name": "bob"}])

    def test_cli_single_pick_and_whole_subtree(self):
        code, out, err = run_cli("--pick", "user", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         {"user": {"name": "ada", "age": 36, "pw": "x"}})

    def test_cli_missing_or_wrong_type_is_exit_1(self):
        for path in ("nope", "user.nope", "xs[9]", "city[0]", "xs.name"):
            code, out, err = run_cli("--pick", path, stdin=self.DOC)
            self.assertEqual(code, 1, msg=path)
            self.assertIn(f"--pick {path!r}", err)
            self.assertEqual(out, "")
            self.assertNotIn("Traceback", err)

    def test_cli_malformed_duplicate_overlap_conflict_exit_2(self):
        cases = [
            (["--pick", "a..b"], "invalid --pick path"),
            (["--pick", ""], "empty --pick path"),
            (["--pick", "city", "--pick", "city"], "given twice"),
            (["--pick", "user", "--pick", "user.name"], "overlap"),
            (["--pick", "user.name", "--pick", "user"], "overlap"),
            (["--pick", "xs[0]", "--pick", "xs"], "overlap"),
            (["--pick", "user.name", "--pick", "user[0]"], "conflict"),
            (["--pick", "city", "--pick", "[0]"], "conflict"),
        ]
        for argv, needle in cases:
            code, out, err = run_cli(*argv, stdin=self.DOC)
            self.assertEqual(code, 2, msg=argv)
            self.assertIn(needle, err, msg=argv)
            self.assertEqual(out, "")

    def test_cli_conflicts_with_query_diff_in_place_exit_2(self):
        code, _, err = run_cli("--pick", "city", "--query", "city",
                               stdin=self.DOC)
        self.assertEqual(code, 2)
        self.assertIn("--pick cannot be combined with --query", err)
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "a.json", {"city": "Paris"})
            b = _write_json(d, "b.json", {"city": "Rome"})
            code, _, err = run_cli("--pick", "city", "--diff", a, b)
            self.assertEqual(code, 2)
            self.assertIn("--diff cannot be combined with --pick", err)
            p = Path(d) / "data.json"
            p.write_text(self.DOC, encoding="utf-8")
            code, _, err = run_cli(str(p), "--pick", "city", "--in-place")
            self.assertEqual(code, 2)
            self.assertIn("--in-place cannot be combined with --pick", err)
            self.assertEqual(p.read_text(encoding="utf-8"), self.DOC)

    def test_cli_composes_with_formatting_and_modes(self):
        code, out, err = run_cli("--pick", "city", "--pick", "user.name",
                                 "--minify", "--sort-keys", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(),
                         '{"city":"Paris","user":{"name":"ada"}}')
        code, out, err = run_cli("--pick", "city", "--color",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(strip_ansi(out)), {"city": "Paris"})
        code, out, err = run_cli("--pick", "user.name", "--flatten",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"user.name": "ada"})
        code, out, err = run_cli("--pick", "city", "--check",
                                 stdin=self.DOC)
        self.assertEqual((code, out), (0, ""))
        code, _, err = run_cli("--pick", "nope", "--check", stdin=self.DOC)
        self.assertEqual(code, 1)
        self.assertIn("--pick 'nope'", err)

    def test_cli_composes_with_jsonl_stats_schema_merge(self):
        code, out, err = run_cli(
            "--jsonl", "--pick", "a", "--minify",
            stdin='{"a": 1, "b": 2}\n{"b": 3}\n{"a": 4}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, '{"a":1}\n{"a":4}\n')
        self.assertIn("line 2", err)
        self.assertIn("--pick 'a'", err)
        code, out, err = run_cli("--pick", "city", "--stats",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        stats = json.loads(out)
        self.assertEqual(stats["top_level_type"], "object")
        self.assertEqual(stats["key_count"], 1)
        self.assertEqual(stats["size_bytes"], len('{"city":"Paris"}'))
        with tempfile.TemporaryDirectory() as d:
            schema = _write_json(d, "schema.json",
                                 {"required": ["city"],
                                  "types": {"city": "string"}})
            code, out, err = run_cli("--pick", "city",
                                     "--validate-schema-lite", schema,
                                     stdin=self.DOC)
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(out.strip(), "valid")
            a = _write_json(d, "a.json", {"x": 1, "y": 2})
            b = _write_json(d, "b.json", {"y": 9, "z": 3})
            code, out, err = run_cli("--merge", a, b, "--pick", "y",
                                     "--pick", "z", "--minify")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(out), {"y": 9, "z": 3})

    def test_unit_pick_paths_owns_its_structure(self):
        data = {"a": {"b": [1, 2]}, "c": 3}
        picks = [("a.b", jf.parse_query("a.b", flag="--pick")),
                 ("c", jf.parse_query("c", flag="--pick"))]
        jf.validate_pick_paths(picks)
        picked = jf.pick_paths(data, picks)
        self.assertEqual(picked, {"a": {"b": [1, 2]}, "c": 3})
        picked["a"]["b"].append(99)
        self.assertEqual(data["a"]["b"], [1, 2])


class TestHugeArrayIndex(unittest.TestCase):
    """v1.12.0 fix: an array index with thousands of digits used to
    crash with an uncaught ValueError traceback (Python's
    int_max_str_digits limit), as did a non-ASCII digit like '²'
    (str.isdigit() accepts it, int() does not)."""

    def test_cli_huge_index_is_clean_exit_2(self):
        for flag in ("--query", "--pick"):
            code, out, err = run_cli(flag, "a[" + "9" * 5000 + "]",
                                     stdin='{"a": [10, 20]}')
            self.assertEqual(code, 2, msg=flag)
            self.assertIn("array index too large (5000 digits)", err)
            self.assertNotIn("Traceback", err)
            self.assertLess(len(err), 200)  # path not echoed back

    def test_cli_non_ascii_digit_index_is_clean_exit_2(self):
        code, _, err = run_cli("--query", "a[\u00b2]",
                               stdin='{"a": [10, 20]}')
        self.assertEqual(code, 2)
        self.assertIn("bad array index", err)
        self.assertNotIn("Traceback", err)

    def test_cli_many_leading_zeros_still_mean_the_index(self):
        code, out, err = run_cli("--query", "a[" + "0" * 5000 + "1]",
                                 stdin='{"a": [10, 20]}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), "20")


class TestOmit(unittest.TestCase):
    """--omit PATH (repeatable, v1.13.0): remove several key paths
    from the document, the inverse of --pick."""

    DOC = ('{"user": {"name": "ada", "age": 36, "pw": "x"},'
           ' "city": "Paris", "xs": [10, 20, 30]}')

    def test_cli_multiple_paths_removed_rest_kept(self):
        code, out, err = run_cli("--omit", "user.pw", "--omit", "city",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         {"user": {"name": "ada", "age": 36},
                          "xs": [10, 20, 30]})

    def test_cli_array_element_removed_and_shifts_down(self):
        # Unlike --pick (null gaps), --omit removes the element.
        code, out, err = run_cli("--omit", "xs[0]", "--minify",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out)["xs"], [20, 30])
        code, out, err = run_cli("--omit", "[1]", "--minify",
                                 stdin='[{"name": "ada"}, {"name": "bob"}]')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [{"name": "ada"}])

    def test_cli_array_indexes_refer_to_original_document(self):
        # xs[0] and xs[2] are the original 10 and 30; removing one
        # by one would shift 30 into position 1 and then miss/fail.
        code, out, err = run_cli("--omit", "xs[0]", "--omit", "xs[2]",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out)["xs"], [20])
        # A sub-path under a later index is likewise original-based.
        code, out, err = run_cli(
            "--omit", "[0]", "--omit", "[2].pw", "--minify",
            stdin='[{"n": 1}, {"n": 2}, {"n": 3, "pw": "x"}]')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [{"n": 2}, {"n": 3}])

    def test_cli_parent_left_empty_stays(self):
        code, out, err = run_cli("--omit", "a.b", "--minify",
                                 stdin='{"a": {"b": 1}, "c": 2}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), {"a": {}, "c": 2})

    def test_cli_missing_or_wrong_type_is_exit_1(self):
        for path in ("nope", "user.nope", "xs[9]", "city[0]", "xs.name"):
            code, out, err = run_cli("--omit", path, stdin=self.DOC)
            self.assertEqual(code, 1, msg=path)
            self.assertIn(f"--omit {path!r}", err)
            self.assertEqual(out, "")
            self.assertNotIn("Traceback", err)

    def test_cli_malformed_duplicate_overlap_conflict_exit_2(self):
        cases = [
            (["--omit", "a..b"], "invalid --omit path"),
            (["--omit", ""], "empty --omit path"),
            (["--omit", "city", "--omit", "city"], "given twice"),
            (["--omit", "user", "--omit", "user.name"], "overlap"),
            (["--omit", "user.name", "--omit", "user"], "overlap"),
            (["--omit", "xs[0]", "--omit", "xs"], "overlap"),
            (["--omit", "user.name", "--omit", "user[0]"], "conflict"),
            (["--omit", "city", "--omit", "[0]"], "conflict"),
        ]
        for argv, needle in cases:
            code, out, err = run_cli(*argv, stdin=self.DOC)
            self.assertEqual(code, 2, msg=argv)
            self.assertIn(needle, err, msg=argv)
            self.assertEqual(out, "")

    def test_cli_conflicts_with_query_pick_diff_exit_2(self):
        code, _, err = run_cli("--omit", "city", "--query", "city",
                               stdin=self.DOC)
        self.assertEqual(code, 2)
        self.assertIn("--omit cannot be combined with --query", err)
        code, _, err = run_cli("--omit", "city", "--pick", "city",
                               stdin=self.DOC)
        self.assertEqual(code, 2)
        self.assertIn("--omit cannot be combined with --pick", err)
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "a.json", {"city": "Paris"})
            b = _write_json(d, "b.json", {"city": "Rome"})
            code, _, err = run_cli("--omit", "city", "--diff", a, b)
            self.assertEqual(code, 2)
            self.assertIn("--diff cannot be combined with --omit", err)

    def test_cli_composes_with_formatting_and_modes(self):
        code, out, err = run_cli("--omit", "user.pw", "--omit", "xs",
                                 "--minify", "--sort-keys", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(
            out.strip(),
            '{"city":"Paris","user":{"age":36,"name":"ada"}}')
        code, out, err = run_cli("--omit", "city", "--indent", "4",
                                 stdin='{"city": "Paris", "a": {"b": 1}}')
        self.assertEqual(code, 0, msg=err)
        self.assertIn('    "b": 1', out)
        code, out, err = run_cli("--omit", "city", "--color",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertNotIn("Paris", strip_ansi(out))
        self.assertEqual(json.loads(strip_ansi(out))["user"]["name"],
                         "ada")
        code, out, err = run_cli("--omit", "user.pw", "--flatten",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        flat = json.loads(out)
        self.assertNotIn("user.pw", flat)
        self.assertEqual(flat["user.name"], "ada")
        code, out, err = run_cli("--omit", "city", "--check",
                                 stdin=self.DOC)
        self.assertEqual((code, out), (0, ""))
        code, _, err = run_cli("--omit", "nope", "--check",
                               stdin=self.DOC)
        self.assertEqual(code, 1)
        self.assertIn("--omit 'nope'", err)

    def test_cli_composes_with_jsonl_stats_schema_merge(self):
        code, out, err = run_cli(
            "--jsonl", "--omit", "b", "--minify",
            stdin='{"a": 1, "b": 2}\n{"a": 3}\n{"a": 4, "b": 5}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, '{"a":1}\n{"a":4}\n')
        self.assertIn("line 2", err)
        self.assertIn("--omit 'b'", err)
        code, out, err = run_cli("--omit", "user", "--omit", "xs",
                                 "--stats", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        stats = json.loads(out)
        self.assertEqual(stats["key_count"], 1)
        self.assertEqual(stats["size_bytes"], len('{"city":"Paris"}'))
        with tempfile.TemporaryDirectory() as d:
            schema = _write_json(d, "schema.json",
                                 {"required": ["city"],
                                  "types": {"city": "string"}})
            code, out, err = run_cli("--omit", "user", "--omit", "xs",
                                     "--validate-schema-lite", schema,
                                     stdin=self.DOC)
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(out.strip(), "valid")
            a = _write_json(d, "a.json", {"x": 1, "y": 2})
            b = _write_json(d, "b.json", {"y": 9, "z": 3})
            code, out, err = run_cli("--merge", a, b, "--omit", "y",
                                     "--minify")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(out), {"x": 1, "z": 3})

    def test_cli_in_place_rewrites_without_omitted_paths(self):
        # Unlike --pick/--query, --omit keeps the whole document, so
        # --in-place is allowed (redact a key in place).
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data.json"
            p.write_text(self.DOC, encoding="utf-8")
            code, out, err = run_cli(str(p), "--omit", "user.pw",
                                     "--in-place", "--minify")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(out, "")
            saved = json.loads(p.read_text(encoding="utf-8"))
            self.assertNotIn("pw", saved["user"])
            self.assertEqual(saved["city"], "Paris")
            # A path that does not resolve leaves the file untouched.
            before = p.read_text(encoding="utf-8")
            code, _, err = run_cli(str(p), "--omit", "nope",
                                   "--in-place")
            self.assertEqual(code, 1)
            self.assertEqual(p.read_text(encoding="utf-8"), before)

    def test_unit_omit_paths_does_not_mutate_input(self):
        data = {"a": {"b": [1, 2, 3]}, "c": 4}
        omits = [("a.b[0]", jf.parse_query("a.b[0]", flag="--omit")),
                 ("c", jf.parse_query("c", flag="--omit"))]
        jf.validate_pick_paths(omits, flag="--omit")
        result = jf.omit_paths(data, omits)
        self.assertEqual(result, {"a": {"b": [2, 3]}})
        result["a"]["b"].append(99)
        self.assertEqual(data, {"a": {"b": [1, 2, 3]}, "c": 4})


class TestHugeIntegerLiteral(unittest.TestCase):
    """v1.13.0 fix: an integer literal with more digits than
    Python's int_max_str_digits limit (4300) used to crash every
    parse path with an uncaught ValueError traceback, because
    json.loads raises ValueError (not JSONDecodeError) for it."""

    HUGE = "1" * 5000

    def test_cli_huge_integer_is_clean_exit_1(self):
        for stdin in (self.HUGE, '{"a": ' + self.HUGE + "}"):
            code, out, err = run_cli(stdin=stdin)
            self.assertEqual(code, 1)
            self.assertIn("integer literal has too many digits", err)
            self.assertNotIn("Traceback", err)
            self.assertEqual(out, "")

    def test_cli_huge_integer_jsonl_line_reported_rest_continue(self):
        code, out, err = run_cli(
            "--jsonl", "--minify",
            stdin='{"a": 1}\n' + self.HUGE + '\n{"b": 2}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, '{"a":1}\n{"b":2}\n')
        self.assertIn("line 2", err)
        self.assertNotIn("Traceback", err)

    def test_cli_huge_integer_in_schema_file_is_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            schema = Path(d) / "schema.json"
            schema.write_text('{"types": {"a": ' + self.HUGE + "}}",
                              encoding="utf-8")
            code, out, err = run_cli("--validate-schema-lite",
                                     str(schema), stdin='{"a": 1}')
            self.assertEqual(code, 2)
            self.assertIn("invalid JSON", err)
            self.assertNotIn("Traceback", err)

    def test_cli_integer_at_the_limit_still_parses(self):
        digits = "1" * 4300
        code, out, err = run_cli(stdin=digits)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), digits)




class TestKeysValuesOnly(unittest.TestCase):
    """--keys-only / --values-only (v1.14.0): top-level keys/values
    of an object as an array."""

    DOC = '{"b": 2, "a": {"x": 1}, "c": [3]}'

    def test_unit_order_sort_and_empty(self):
        data = {"b": 2, "a": 1}
        self.assertEqual(jf.keys_or_values(data, "keys"), ["b", "a"])
        self.assertEqual(jf.keys_or_values(data, "values"), [2, 1])
        self.assertEqual(
            jf.keys_or_values(data, "keys", sort_keys=True), ["a", "b"])
        # Values follow sorted-key order, staying consistent with keys.
        self.assertEqual(
            jf.keys_or_values(data, "values", sort_keys=True), [1, 2])
        self.assertEqual(jf.keys_or_values({}, "keys"), [])
        self.assertEqual(jf.keys_or_values({}, "values"), [])

    def test_unit_nested_kept_whole_and_detached(self):
        data = {"a": {"x": [1]}, "b": 2}
        values = jf.keys_or_values(data, "values")
        self.assertEqual(values, [{"x": [1]}, 2])
        values[0]["x"].append(99)
        self.assertEqual(data, {"a": {"x": [1]}, "b": 2})

    def test_unit_non_object_and_bad_mode(self):
        for data in ([1, 2], "x", 5, 1.5, True, None):
            for mode in ("keys", "values"):
                with self.assertRaisesRegex(
                        jf.KeysValuesError,
                        f"--{mode}-only: top-level value must be a "
                        f"JSON object"):
                    jf.keys_or_values(data, mode)
        with self.assertRaisesRegex(ValueError, "unknown mode"):
            jf.keys_or_values({}, "entries")

    def test_cli_keys_and_values_document_order(self):
        code, out, err = run_cli("--keys-only", "--minify",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), '["b","a","c"]')
        code, out, err = run_cli("--values-only", "--minify",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [2, {"x": 1}, [3]])
        code, out, err = run_cli("--keys-only", stdin='{}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [])

    def test_cli_sort_keys_orders_keys_and_values(self):
        code, out, err = run_cli("--keys-only", "--sort-keys",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out.strip(), '["a","b","c"]')
        code, out, err = run_cli("--values-only", "--sort-keys",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [{"x": 1}, 2, [3]])

    def test_cli_array_and_scalars_are_exit_1(self):
        for flag in ("--keys-only", "--values-only"):
            for stdin, kind in (("[1, 2]", "array"), ('"x"', "string"),
                                ("5", "number"), ("true", "boolean"),
                                ("null", "null")):
                code, out, err = run_cli(flag, stdin=stdin)
                self.assertEqual(code, 1, msg=(flag, stdin))
                self.assertIn(
                    f"{flag}: top-level value must be a JSON object "
                    f"(got {kind})", err)
                self.assertEqual(out, "")
                self.assertNotIn("Traceback", err)

    def test_cli_mutually_exclusive_exit_2(self):
        code, out, err = run_cli("--keys-only", "--values-only",
                                 stdin=self.DOC)
        self.assertEqual(code, 2)
        self.assertIn("--keys-only cannot be combined with "
                      "--values-only", err)
        self.assertEqual(out, "")

    def test_cli_composes_with_query_pick_omit_flatten(self):
        doc = '{"user": {"name": "ada", "age": 36}, "city": "Paris"}'
        code, out, err = run_cli("--query", "user", "--keys-only",
                                 "--minify", stdin=doc)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), ["name", "age"])
        # Querying down to a scalar then taking keys is still exit 1.
        code, out, err = run_cli("--query", "city", "--keys-only",
                                 stdin=doc)
        self.assertEqual(code, 1)
        self.assertIn("(got string)", err)
        code, out, err = run_cli("--pick", "user.name", "--pick",
                                 "city", "--values-only", "--minify",
                                 stdin=doc)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), [{"name": "ada"}, "Paris"])
        code, out, err = run_cli("--omit", "city", "--keys-only",
                                 "--minify", stdin=doc)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), ["user"])
        code, out, err = run_cli("--flatten", "--keys-only",
                                 "--sort-keys", "--minify", stdin=doc)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out),
                         ["city", "user.age", "user.name"])

    def test_cli_composes_with_jsonl_per_line(self):
        code, out, err = run_cli(
            "--jsonl", "--keys-only", "--minify",
            stdin='{"b": 1, "a": 2}\n[1]\n{"c": 3}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, '["b","a"]\n["c"]\n')
        self.assertIn("line 2", err)
        self.assertIn("--keys-only", err)
        code, out, err = run_cli(
            "--jsonl", "--values-only", "--sort-keys", "--minify",
            stdin='{"b": 1, "a": 2}\n{"c": 3}\n')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, "[2,1]\n[3]\n")

    def test_cli_composes_with_merge_stats_check_color(self):
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "a.json", {"x": 1, "y": 2})
            b = _write_json(d, "b.json", {"y": 9, "z": 3})
            code, out, err = run_cli("--merge", a, b, "--values-only",
                                     "--sort-keys", "--minify")
            self.assertEqual(code, 0, msg=err)
            self.assertEqual(json.loads(out), [1, 9, 3])
        code, out, err = run_cli("--keys-only", "--stats",
                                 stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        stats = json.loads(out)
        self.assertEqual(stats["top_level_type"], "array")
        self.assertEqual(stats["key_count"], 0)
        self.assertEqual(stats["value_types"]["string"], 3)
        # Size of the resulting array serialized compactly.
        self.assertEqual(stats["size_bytes"], len('["b","a","c"]'))
        code, out, err = run_cli("--keys-only", "--check",
                                 stdin=self.DOC)
        self.assertEqual((code, out), (0, ""))
        code, out, err = run_cli("--values-only", "--check",
                                 stdin="[1]")
        self.assertEqual(code, 1)
        self.assertIn("--values-only", err)
        code, out, err = run_cli("--keys-only", "--color",
                                 "--minify", stdin=self.DOC)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(strip_ansi(out).strip(), '["b","a","c"]')
        code, out, err = run_cli("--keys-only", "--indent", "4",
                                 stdin='{"a": 1}')
        self.assertEqual(code, 0, msg=err)
        self.assertIn('    "a"', out)
        # Tolerant parsing and dup-key warnings still apply first.
        code, out, err = run_cli("--keys-only", "--tolerant",
                                 "--dup-keys", "--minify",
                                 stdin='{"a": 1, "a": 2,}')
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), ["a"])
        self.assertIn("duplicate key 'a'", err)

    def test_cli_conflicts_with_diff_in_place_schema_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            a = _write_json(d, "a.json", {"x": 1})
            b = _write_json(d, "b.json", {"x": 1})
            schema = _write_json(d, "schema.json",
                                 {"required": ["x"]})
            for flag in ("--keys-only", "--values-only"):
                code, _, err = run_cli("--diff", a, b, flag)
                self.assertEqual(code, 2, msg=flag)
                self.assertIn(f"--diff cannot be combined with {flag}",
                              err)
                code, _, err = run_cli(
                    flag, "--validate-schema-lite", schema,
                    stdin='{"x": 1}')
                self.assertEqual(code, 2, msg=flag)
                self.assertIn("--validate-schema-lite cannot be "
                              f"combined with {flag}", err)
                p = Path(d) / "data.json"
                p.write_text('{"x": 1}', encoding="utf-8")
                code, _, err = run_cli(str(p), flag, "--in-place")
                self.assertEqual(code, 2, msg=flag)
                self.assertIn(f"--in-place cannot be combined with "
                              f"{flag}", err)
                self.assertEqual(p.read_text(encoding="utf-8"),
                                 '{"x": 1}')


class TestFloatOverflow(unittest.TestCase):
    """v1.14.0 fix: a number literal that overflows a float (1e999)
    used to parse to infinity and be re-emitted as the invalid JSON
    Infinity, while --check passed it."""

    def test_cli_overflow_is_clean_exit_1(self):
        for stdin in ("1e999", "-1e999", '{"a": 1e999}', "[1e400]"):
            code, out, err = run_cli(stdin=stdin)
            self.assertEqual(code, 1, msg=stdin)
            self.assertIn("number literal out of range", err)
            self.assertEqual(out, "")
            self.assertNotIn("Traceback", err)
            code, out, err = run_cli("--check", stdin=stdin)
            self.assertEqual(code, 1, msg=stdin)
            self.assertEqual(out, "")

    def test_cli_large_finite_and_underflow_still_parse(self):
        code, out, err = run_cli(stdin="1e308")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), 1e308)
        code, out, err = run_cli(stdin="1.7976931348623157e308")
        self.assertEqual(code, 0, msg=err)
        code, out, err = run_cli(stdin="1e-999")
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out), 0.0)

    def test_cli_overflow_jsonl_line_reported_rest_continue(self):
        code, out, err = run_cli(
            "--jsonl", "--minify",
            stdin='{"a": 1}\n1e999\n{"b": 2}\n')
        self.assertEqual(code, 1)
        self.assertEqual(out, '{"a":1}\n{"b":2}\n')
        self.assertIn("line 2", err)
        self.assertIn("out of range", err)
        self.assertNotIn("Infinity", out)

    def test_cli_overflow_in_diff_and_schema_files(self):
        with tempfile.TemporaryDirectory() as d:
            old = Path(d) / "old.json"
            new = Path(d) / "new.json"
            old.write_text('{"a": 1e999}', encoding="utf-8")
            new.write_text('{"a": 1}', encoding="utf-8")
            code, out, err = run_cli("--diff", str(old), str(new))
            self.assertEqual(code, 1)
            self.assertIn("invalid JSON", err)
            schema = Path(d) / "schema.json"
            schema.write_text('{"types": {"a": 1e999}}',
                              encoding="utf-8")
            code, out, err = run_cli("--validate-schema-lite",
                                     str(schema), stdin='{"a": 1}')
            self.assertEqual(code, 2)
            self.assertIn("invalid JSON", err)

    def test_unit_parse_json_rejects_overflow(self):
        with self.assertRaisesRegex(json.JSONDecodeError,
                                    "out of range"):
            jf.parse_json('{"a": 1e999}')
        data, _ = jf.parse_json('{"a": 1e308}')
        self.assertEqual(data, {"a": 1e308})


if __name__ == "__main__":
    unittest.main()
