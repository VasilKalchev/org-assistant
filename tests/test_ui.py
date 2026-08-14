"""Tests for the pure helpers in org_assistant.ui.

The ui module imports `curses`, which is unavailable on some platforms (e.g.
Windows without windows-curses); the whole module is skipped there.
"""

import tempfile
import unittest
from pathlib import Path

try:
    import curses  # noqa: F401
    from org_assistant import ui
    HAVE_CURSES = True
except ImportError:
    HAVE_CURSES = False


@unittest.skipUnless(HAVE_CURSES, "curses is not available")
class ProgressFillTests(unittest.TestCase):
    def test_bounds_and_monotonic(self):
        self.assertEqual(ui.progress_fill(0, 1, 50), 0)
        self.assertEqual(ui.progress_fill(1, 1, 50), 50)
        self.assertEqual(ui.progress_fill(15, 15, 80), 80)
        prev = -1
        for done in range(0, 16):
            f = ui.progress_fill(done, 15, 50)
            self.assertGreaterEqual(f, prev)
            self.assertGreaterEqual(f, 0)
            self.assertLessEqual(f, 50)
            prev = f

    def test_guards(self):
        self.assertEqual(ui.progress_fill(1, 0, 50), 0)
        self.assertEqual(ui.progress_fill(1, 3, 0), 0)


@unittest.skipUnless(HAVE_CURSES, "curses is not available")
class ParseColorTests(unittest.TestCase):
    def test_specs(self):
        self.assertEqual(ui._parse_color("magenta"), (curses.COLOR_MAGENTA, -1))
        self.assertEqual(ui._parse_color("black on cyan"), (curses.COLOR_BLACK, curses.COLOR_CYAN))
        self.assertEqual(ui._parse_color("white on blue"), (curses.COLOR_WHITE, curses.COLOR_BLUE))
        self.assertEqual(ui._parse_color("default"), (-1, -1))

    def test_unknown_falls_back(self):
        self.assertEqual(ui._parse_color("bogus"), (curses.COLOR_WHITE, -1))
        self.assertEqual(ui._parse_color("cyan on bogus"), (curses.COLOR_CYAN, -1))


@unittest.skipUnless(HAVE_CURSES, "curses is not available")
class NearestExistingTests(unittest.TestCase):
    def test_existing_path_returned_as_is(self):
        tmp = Path(tempfile.mkdtemp())
        self.assertEqual(ui._nearest_existing(tmp), tmp)

    def test_missing_path_climbs_to_closest_existing_ancestor(self):
        tmp = Path(tempfile.mkdtemp())
        missing = tmp / "a" / "b" / "c"
        self.assertEqual(ui._nearest_existing(missing), tmp)


if __name__ == "__main__":
    unittest.main()
