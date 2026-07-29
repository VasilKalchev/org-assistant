"""Tests for orgassistant.config (path resolution, colors, source)."""

import tempfile
import unittest
from pathlib import Path

from orgassistant.config import Config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = self.tmp / "config.toml"

    def test_source_present_and_absent(self):
        self.cfg.write_text('base_dir = "~/x"\n')
        self.assertEqual(Config.load(self.cfg).source, self.cfg)
        self.assertIsNone(Config.load(self.tmp / "missing.toml").source)

    def test_base_dir_default_and_override(self):
        self.cfg.write_text("")
        self.assertEqual(Config.load(self.cfg).base_dir, Path.home())
        self.cfg.write_text('base_dir = "library"\n')  # relative -> resolved vs config dir
        self.assertEqual(Config.load(self.cfg).base_dir, self.tmp / "library")

    def test_decision_tree_resolution(self):
        self.cfg.write_text("")
        self.assertEqual(Config.load(self.cfg).decision_tree, self.tmp / "decision_tree.toml")
        self.assertIsNone(Config.load(self.tmp / "missing.toml").decision_tree)
        self.cfg.write_text('decision_tree = "trees/mine.toml"\n')
        self.assertEqual(Config.load(self.cfg).decision_tree, self.tmp / "trees" / "mine.toml")

    def test_colors(self):
        self.cfg.write_text("")
        self.assertEqual(Config.load(self.cfg).colors, {})
        self.cfg.write_text('[colors]\naccent = "cyan"\nbar = "white on blue"\n')
        self.assertEqual(
            Config.load(self.cfg).colors,
            {"accent": "cyan", "bar": "white on blue"},
        )


if __name__ == "__main__":
    unittest.main()
