"""Tests for orgassistant.suggesters (confidence, sorting, short-circuit,
deletions, config passing, de-duplication)."""

import tempfile
import types
import unittest
from pathlib import Path

from orgassistant.suggesters import (
    Confidence,
    Suggester,
    gather_suggestions,
    _parse_confidence,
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


if __name__ == "__main__":
    unittest.main()
