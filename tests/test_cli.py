"""Tests for org_assistant.cli (argument parsing, non-interactive commands).

Only the non-curses branches (-ls, -s, and argument errors) are covered here —
actually organizing a root imports and drives org_assistant.ui, which needs a
real terminal.
"""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from org_assistant.cli import main


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.config_dir = Path(tempfile.mkdtemp())

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()


class ListSuggestersTests(CliTestCase):
    def test_reports_loaded_suggesters(self):
        suggesters_dir = self.config_dir / "suggesters"
        suggesters_dir.mkdir()
        (suggesters_dir / "10_x.py").write_text('HANDLES = "file"\ndef suggest(path): return False\n')

        code, out, _ = self._run(["-ls", "-c", str(self.config_dir)])

        self.assertEqual(code, 0)
        self.assertIn(str(self.config_dir), out)
        self.assertIn("10_x", out)
        self.assertIn("handles: file", out)

    def test_reports_load_errors(self):
        suggesters_dir = self.config_dir / "suggesters"
        suggesters_dir.mkdir()
        (suggesters_dir / "bad.py").write_text("x = 1\n")

        code, out, _ = self._run(["-ls", "-c", str(self.config_dir)])

        self.assertEqual(code, 0)
        self.assertIn("[error]", out)
        self.assertIn("no callable suggest", out)


class SummaryTests(CliTestCase):
    def test_no_logs_yet(self):
        code, out, _ = self._run(["-s", "-c", str(self.config_dir)])
        self.assertEqual(code, 0)
        self.assertIn("No manual actions logged yet.", out)

    def test_summarizes_manual_log(self):
        logs_dir = self.config_dir / "logs"
        logs_dir.mkdir()
        (logs_dir / "manual.jsonl").write_text(
            '{"action": "move", "dest": "/dest/a.pdf", "name": "a.pdf"}\n'
        )

        code, out, _ = self._run(["-s", "-c", str(self.config_dir)])

        self.assertEqual(code, 0)
        self.assertIn("1 move(s)", out)
        self.assertIn("/dest", out)


class ArgumentErrorTests(CliTestCase):
    def test_missing_root_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run(["-c", str(self.config_dir)])
        self.assertNotEqual(ctx.exception.code, 0)

    def test_root_not_a_directory_exits_nonzero(self):
        not_a_dir = self.config_dir / "file.txt"
        not_a_dir.write_text("x")
        with self.assertRaises(SystemExit) as ctx:
            self._run([str(not_a_dir), "-c", str(self.config_dir)])
        self.assertNotEqual(ctx.exception.code, 0)


class ConfigResolutionMessageTests(unittest.TestCase):
    def setUp(self):
        self.cwd = Path(tempfile.mkdtemp())
        original_cwd = Path.cwd()
        os.chdir(self.cwd)
        self.addCleanup(os.chdir, original_cwd)

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_explicit_config_folder_is_silent(self):
        explicit = Path(tempfile.mkdtemp())
        _, _, err = self._run(["-ls", "-c", str(explicit)])
        self.assertEqual(err, "")

    def test_os_default_fallback_prints_notice(self):
        # Config.load() resolves via org_assistant.config's own reference to
        # os_default_config_dir, not cli's imported alias, so that's what needs patching.
        fake_default = Path(tempfile.mkdtemp())
        with patch("org_assistant.config.os_default_config_dir", return_value=fake_default):
            _, _, err = self._run(["-ls"])
        self.assertIn(str(fake_default), err)
        self.assertIn("OS default", err)


if __name__ == "__main__":
    unittest.main()
