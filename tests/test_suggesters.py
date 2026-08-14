"""Tests for org_assistant.suggesters (confidence, sorting, short-circuit,
deletions, config passing, de-duplication)."""

import tempfile
import types
import unittest
from pathlib import Path

from org_assistant.suggesters import (
    Confidence,
    Suggester,
    gather_suggestions,
    load_suggesters,
    _normalize,
    _parse_confidence,
    _parse_handles,
    _wants_config,
)


def _mk(name, func):
    """Build a Suggester (handles both file and dir) around a suggest function."""
    return Suggester(name, frozenset({"file", "dir"}), func, wants_config=_wants_config(func))


class ConfidenceTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(_parse_confidence("certain"), Confidence.CERTAIN)
        self.assertEqual(_parse_confidence("HIGH"), Confidence.HIGH)
        self.assertEqual(_parse_confidence(3), Confidence.HIGH)
        self.assertEqual(_parse_confidence(None), Confidence.MEDIUM)
        self.assertEqual(_parse_confidence(True), Confidence.MEDIUM)
        self.assertEqual(_parse_confidence("bogus"), Confidence.MEDIUM)

    def test_passthrough_of_enum_value(self):
        self.assertEqual(_parse_confidence(Confidence.HIGH), Confidence.HIGH)

    def test_out_of_range_int_falls_back_to_medium(self):
        self.assertEqual(_parse_confidence(99), Confidence.MEDIUM)


class SuggestionTests(unittest.TestCase):
    def test_target_path_joins_dir_and_name(self):
        from org_assistant.suggesters import Suggestion

        sug = Suggestion(label="x", source="s", target_dir=Path("/a/b"), new_name="c.txt")
        self.assertEqual(sug.target_path, Path("/a/b/c.txt"))


class ParseHandlesTests(unittest.TestCase):
    def test_both_string(self):
        self.assertEqual(_parse_handles("both"), frozenset({"file", "dir"}))

    def test_single_string(self):
        self.assertEqual(_parse_handles("file"), frozenset({"file"}))

    def test_iterable(self):
        self.assertEqual(_parse_handles(["dir"]), frozenset({"dir"}))

    def test_unrecognized_falls_back_to_both(self):
        self.assertEqual(_parse_handles("bogus"), frozenset({"file", "dir"}))
        self.assertEqual(_parse_handles([]), frozenset({"file", "dir"}))


class WantsConfigTests(unittest.TestCase):
    def test_varargs_counts_as_wanting_config(self):
        def f(*args):
            return None

        self.assertTrue(_wants_config(f))

    def test_uninspectable_callable_defaults_to_false(self):
        self.assertFalse(_wants_config(object()))


class NormalizeTests(unittest.TestCase):
    def setUp(self):
        self.entry = Path(tempfile.mkdtemp()) / "a.pdf"
        self.entry.write_text("x")

    def test_unsupported_type_returns_none(self):
        self.assertIsNone(_normalize(123, "s", self.entry))
        self.assertIsNone(_normalize(None, "s", self.entry))

    def test_dict_without_dir_or_delete_returns_none(self):
        self.assertIsNone(_normalize({"label": "nothing useful"}, "s", self.entry))

    def test_dict_alternate_keys(self):
        sug = _normalize({"target_dir": "/x", "filename": "b.pdf"}, "s", self.entry)
        self.assertEqual(sug.target_dir, Path("/x"))
        self.assertEqual(sug.new_name, "b.pdf")

        sug = _normalize({"location": "/y"}, "s", self.entry)
        self.assertEqual(sug.target_dir, Path("/y"))

    def test_tuple_with_name(self):
        sug = _normalize(("/x", "renamed.pdf"), "s", self.entry)
        self.assertEqual(sug.target_dir, Path("/x"))
        self.assertEqual(sug.new_name, "renamed.pdf")

    def test_tuple_without_name_keeps_original(self):
        sug = _normalize(("/x",), "s", self.entry)
        self.assertEqual(sug.new_name, "a.pdf")

    def test_tuple_without_dir_returns_none(self):
        # A non-empty tuple with a falsy first element reaches the tuple
        # branch's own "no directory" check (an empty tuple would instead
        # short-circuit on the earlier `not raw` check).
        self.assertIsNone(_normalize((None, "name.pdf"), "s", self.entry))

    def test_string_is_a_directory(self):
        sug = _normalize("~/Docs", "s", self.entry)
        self.assertEqual(sug.new_name, "a.pdf")
        self.assertTrue(str(sug.target_dir).endswith("Docs"))


class GatherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.entry = self.tmp / "a.pdf"
        self.entry.write_text("x")

    def test_sorted_by_confidence_stable(self):
        sugs = [
            _mk("a", lambda p: {"dir": "/x/low", "confidence": "low"}),
            _mk("b", lambda p: {"dir": "/x/high", "confidence": "high"}),
            _mk("c", lambda p: {"dir": "/x/med"}),  # default MEDIUM
        ]
        result, errors = gather_suggestions(self.entry, sugs)
        self.assertEqual(errors, [])
        self.assertEqual(
            [(s.source, s.confidence.name) for s in result],
            [("b", "HIGH"), ("c", "MEDIUM"), ("a", "LOW")],
        )

    def test_short_circuit_on_certain(self):
        calls = []
        s1 = _mk("s1", lambda p: (calls.append("s1"), {"dir": "/x/1", "confidence": "certain"})[1])
        s2 = _mk("s2", lambda p: (calls.append("s2"), {"dir": "/x/2"})[1])

        result, _ = gather_suggestions(self.entry, [s1, s2])
        self.assertEqual(calls, ["s1"])
        self.assertEqual([s.source for s in result], ["s1"])

        calls.clear()
        result, _ = gather_suggestions(self.entry, [s1, s2], run_all=True)
        self.assertEqual(calls, ["s1", "s2"])
        self.assertEqual(len(result), 2)

    def test_deletion(self):
        sug = _mk("d", lambda p: {"delete": True, "confidence": "certain"})
        result, _ = gather_suggestions(self.entry, [sug])
        self.assertEqual(len(result), 1)
        d = result[0]
        self.assertEqual(d.action, "delete")
        self.assertIsNone(d.target_dir)
        self.assertIn("a.pdf", d.label)

    def test_config_passing(self):
        def with_config(path, config):
            return {"dir": str(config.base_dir / "sub")}

        sug = _mk("cfg", with_config)
        self.assertTrue(sug.wants_config)
        cfg = types.SimpleNamespace(base_dir=Path("/home/u"))
        result, _ = gather_suggestions(self.entry, [sug], config=cfg)
        self.assertEqual(result[0].target_dir, Path("/home/u/sub"))
        # a one-argument suggester keeps working and is not passed config
        self.assertFalse(_mk("plain", lambda p: {"dir": "/x"}).wants_config)

    def test_dedup(self):
        a = _mk("a", lambda p: {"dir": "/same", "name": "a.pdf"})
        b = _mk("b", lambda p: {"dir": "/same", "name": "a.pdf"})
        result, _ = gather_suggestions(self.entry, [a, b])
        self.assertEqual(len(result), 1)

    def test_suggester_not_applicable_is_skipped(self):
        dir_only = Suggester("d", frozenset({"dir"}), lambda p: {"dir": "/x"}, wants_config=False)
        result, errors = gather_suggestions(self.entry, [dir_only])  # self.entry is a file
        self.assertEqual(result, [])
        self.assertEqual(errors, [])

    def test_exception_in_suggester_is_reported(self):
        def boom(path):
            raise ValueError("kaboom")

        result, errors = gather_suggestions(self.entry, [_mk("bad", boom)])
        self.assertEqual(result, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("kaboom", errors[0])

    def test_unrecognized_suggestion_is_dropped_silently(self):
        result, errors = gather_suggestions(self.entry, [_mk("noop", lambda p: {"foo": "bar"})])
        self.assertEqual(result, [])
        self.assertEqual(errors, [])


class LoadSuggestersTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def _write(self, name: str, content: str) -> None:
        (self.dir / name).write_text(content)

    def test_missing_dir_reports_error(self):
        suggesters, errors = load_suggesters(self.dir / "nope")
        self.assertEqual(suggesters, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("not found", errors[0])

    def test_underscore_prefixed_files_are_skipped(self):
        self._write("_helper.py", "def suggest(path): return False\n")
        suggesters, errors = load_suggesters(self.dir)
        self.assertEqual(suggesters, [])
        self.assertEqual(errors, [])

    def test_valid_suggester_with_handles(self):
        self._write("10_x.py", 'HANDLES = "file"\ndef suggest(path): return False\n')
        suggesters, errors = load_suggesters(self.dir)
        self.assertEqual(errors, [])
        self.assertEqual(len(suggesters), 1)
        self.assertEqual(suggesters[0].name, "10_x")
        self.assertEqual(suggesters[0].handles, frozenset({"file"}))

    def test_missing_suggest_function_reports_error(self):
        self._write("bad.py", "x = 1\n")
        suggesters, errors = load_suggesters(self.dir)
        self.assertEqual(suggesters, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("no callable suggest", errors[0])

    def test_module_raising_on_import_reports_error(self):
        self._write("bad.py", "raise RuntimeError('boom at import')\n")
        suggesters, errors = load_suggesters(self.dir)
        self.assertEqual(suggesters, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("boom at import", errors[0])


if __name__ == "__main__":
    unittest.main()
