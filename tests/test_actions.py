"""Tests for org_assistant.actions (ignore list, moving, unique names, trash)."""

import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from org_assistant.actions import IgnoreList, move_entry, send_to_trash, unique_destination


class IgnoreListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ignore_path = self.tmp / "ignored.json"

    def test_empty_when_missing(self):
        ignore = IgnoreList(self.ignore_path)
        self.assertNotIn(self.tmp / "a", ignore)

    def test_add_persists_across_instances(self):
        target = self.tmp / "a.txt"
        target.write_text("x")
        IgnoreList(self.ignore_path).add(target)

        reloaded = IgnoreList(self.ignore_path)
        self.assertIn(target, reloaded)
        self.assertNotIn(self.tmp / "other.txt", reloaded)

    def test_add_creates_parent_dirs(self):
        nested_path = self.tmp / "nested" / "ignored.json"
        target = self.tmp / "a.txt"
        target.write_text("x")
        IgnoreList(nested_path).add(target)
        self.assertTrue(nested_path.is_file())

    def test_corrupt_file_starts_fresh(self):
        self.ignore_path.write_text("not valid json {{{")
        ignore = IgnoreList(self.ignore_path)
        self.assertNotIn(self.tmp / "a", ignore)


class UniqueDestinationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_no_conflict_returns_same_path(self):
        dest = self.tmp / "file.txt"
        self.assertEqual(unique_destination(dest), dest)

    def test_single_conflict_appends_suffix(self):
        dest = self.tmp / "file.txt"
        dest.write_text("x")
        self.assertEqual(unique_destination(dest), self.tmp / "file (1).txt")

    def test_multiple_conflicts_increment(self):
        dest = self.tmp / "file.txt"
        dest.write_text("x")
        (self.tmp / "file (1).txt").write_text("x")
        (self.tmp / "file (2).txt").write_text("x")
        self.assertEqual(unique_destination(dest), self.tmp / "file (3).txt")


class MoveEntryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_moves_file(self):
        src = self.tmp / "src.txt"
        src.write_text("hello")
        dest = self.tmp / "dest.txt"

        result = move_entry(src, dest)

        self.assertEqual(result, dest)
        self.assertFalse(src.exists())
        self.assertEqual(dest.read_text(), "hello")

    def test_creates_missing_parent_dirs(self):
        src = self.tmp / "src.txt"
        src.write_text("hello")
        dest = self.tmp / "a" / "b" / "dest.txt"

        move_entry(src, dest)

        self.assertTrue(dest.is_file())


class SendToTrashTests(unittest.TestCase):
    def test_raises_helpful_error_without_send2trash(self):
        try:
            importlib.import_module("send2trash")
        except ImportError:
            pass
        else:
            self.skipTest("Send2Trash is installed in this environment")

        with self.assertRaises(RuntimeError) as ctx:
            send_to_trash(Path("/nonexistent/whatever"))
        self.assertIn("Send2Trash", str(ctx.exception))

    def test_delegates_to_send2trash_when_available(self):
        calls = []
        fake_module = types.SimpleNamespace(send2trash=lambda p: calls.append(p))
        with patch.dict(sys.modules, {"send2trash": fake_module}):
            send_to_trash(Path("/some/entry.txt"))
        self.assertEqual(calls, ["/some/entry.txt"])


if __name__ == "__main__":
    unittest.main()
