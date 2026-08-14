"""Tests for org_assistant.actionlog (routing, records, summary, robustness)."""

import os
import tempfile
import unittest
from pathlib import Path

from org_assistant.actionlog import ActionLog, read_records, summarize_manual


class ActionLogTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.log = ActionLog(self.folder / "logs")

    def test_routing_and_fields(self):
        self.log.record_move("manual", Path("/in/a.pdf"), Path("/out/Docs/a.pdf"))
        self.log.record_move("help", Path("/in/b.jpg"), Path("/out/Pics/b.jpg"))
        self.log.record_move("suggester:10_by_extension", Path("/in/c.png"),
                             Path("/out/Images/c.png"), confidence="high")
        self.log.record_delete("suggester:30_junk", Path("/in/Thumbs.db"))

        manual = read_records(self.log.manual_path)
        suggester = read_records(self.log.suggester_path)
        self.assertEqual([r["via"] for r in manual], ["manual", "help"])
        self.assertEqual([r["via"] for r in suggester],
                         ["suggester:10_by_extension", "suggester:30_junk"])

        move = manual[0]
        self.assertEqual(move["action"], "move")
        self.assertEqual(move["name"], "a.pdf")
        self.assertEqual(Path(move["dest"]), Path("/out/Docs/a.pdf"))  # OS-agnostic
        self.assertIn("time", move)

        self.assertEqual(suggester[0]["confidence"], "high")
        self.assertEqual(suggester[1]["action"], "delete")
        self.assertNotIn("dest", suggester[1])

    def test_read_missing(self):
        self.assertEqual(read_records(self.folder / "nope.jsonl"), [])

    def test_read_skips_corrupt_lines(self):
        path = self.folder / "mixed.jsonl"
        path.write_text('{"action": "move"}\nnot json\n{"action": "delete"}\n')
        records = read_records(path)
        self.assertEqual([r["action"] for r in records], ["move", "delete"])

    def test_read_unreadable_file_returns_empty(self):
        if os.geteuid() == 0:
            self.skipTest("permission bits have no effect when running as root")
        path = self.folder / "secret.jsonl"
        path.write_text('{"action": "move"}\n')
        path.chmod(0o000)
        self.addCleanup(path.chmod, 0o644)
        self.assertEqual(read_records(path), [])

    def test_summary_groups_by_destination(self):
        for name in ("inv1.pdf", "inv2.pdf", "inv3.pdf"):
            self.log.record_move("manual", Path("/in") / name, Path("/out/Docs/Invoices") / name)
        self.log.record_move("manual", Path("/in/p.jpg"), Path("/out/Media/Photos/p.jpg"))
        self.log.record_delete("manual", Path("/in/tmp.bak"))

        text = summarize_manual(read_records(self.log.manual_path))
        self.assertIn("4 move(s), 1 deletion(s)", text)
        self.assertIn("Invoices", text)  # folder name (separator is OS-native)
        self.assertIn("inv1.pdf", text)
        # busiest destination (3) is listed before the single-move one
        self.assertLess(text.index("Invoices"), text.index("Photos"))

    def test_summary_empty(self):
        self.assertIn("No manual actions", summarize_manual([]))

    def test_write_failure_is_swallowed(self):
        # logs_dir path is actually a file -> mkdir/open fail, but must not raise.
        clash = self.folder / "clash"
        clash.write_text("x")
        ActionLog(clash).record_move("manual", Path("/in/a"), Path("/out/a"))


if __name__ == "__main__":
    unittest.main()
