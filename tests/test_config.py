"""Tests for orgassistant.config (config-folder resolution, colors, source)."""

import tempfile
import unittest
from pathlib import Path

from orgassistant.config import DEFAULT_CONFIG_DIR, Config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def _write_config(self, text: str) -> None:
        (self.folder / "config.toml").write_text(text)

    def test_derived_paths(self):
        cfg = Config.load(self.folder)
        self.assertEqual(cfg.source, self.folder)
        self.assertEqual(cfg.suggesters_dir, self.folder / "suggesters")
        self.assertEqual(cfg.ignore_file, self.folder / "ignored.json")
        self.assertEqual(cfg.logs_dir, self.folder / "logs")

    def test_decision_tree_present_iff_file(self):
        self.assertIsNone(Config.load(self.folder).decision_tree)
        (self.folder / "decision_tree.toml").write_text('root="a"\n')
        self.assertEqual(Config.load(self.folder).decision_tree, self.folder / "decision_tree.toml")

    def test_base_dir_default_and_override(self):
        self.assertEqual(Config.load(self.folder).base_dir, Path.home())
        self._write_config('base_dir = "library"\n')  # relative -> resolved vs folder
        self.assertEqual(Config.load(self.folder).base_dir, self.folder / "library")

    def test_colors(self):
        self.assertEqual(Config.load(self.folder).colors, {})
        self._write_config('[colors]\naccent = "cyan"\nbar = "white on blue"\n')
        self.assertEqual(
            Config.load(self.folder).colors,
            {"accent": "cyan", "bar": "white on blue"},
        )

    def test_default_folder(self):
        self.assertEqual(Config.load().source, DEFAULT_CONFIG_DIR)
        self.assertEqual(Config.load().suggesters_dir, DEFAULT_CONFIG_DIR / "suggesters")


if __name__ == "__main__":
    unittest.main()
