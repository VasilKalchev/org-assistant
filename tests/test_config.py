"""Tests for org_assistant.config (config-folder resolution, colors, source)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from org_assistant.config import CWD_CONFIG_DIRNAME, Config, resolve_config_folder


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

    def test_used_os_default_flag(self):
        self.assertFalse(Config.load(self.folder).used_os_default)

    def test_path_overrides_relative_and_absolute(self):
        elsewhere = Path(tempfile.mkdtemp())
        self._write_config(
            'suggesters_dir = "my-scripts"\n'  # relative -> resolved vs folder
            f'ignore_file = "{elsewhere.as_posix()}/ignored.json"\n'  # absolute
            'logs_dir = "~/org-assistant-logs"\n'  # ~ expanded, then absolute
        )
        cfg = Config.load(self.folder)
        self.assertEqual(cfg.suggesters_dir, self.folder / "my-scripts")
        self.assertEqual(cfg.ignore_file, elsewhere / "ignored.json")
        self.assertEqual(cfg.logs_dir, Path.home() / "org-assistant-logs")

    def test_decision_tree_override(self):
        elsewhere = Path(tempfile.mkdtemp())
        (elsewhere / "tree.toml").write_text('root="a"\n')
        self._write_config(f'decision_tree = "{elsewhere.as_posix()}/tree.toml"\n')
        self.assertEqual(Config.load(self.folder).decision_tree, elsewhere / "tree.toml")


class ResolveConfigFolderTests(unittest.TestCase):
    """Priority: explicit arg > ./.org-assistant (cwd) > the OS default."""

    def setUp(self):
        self.cwd = Path(tempfile.mkdtemp())
        original_cwd = Path.cwd()
        os.chdir(self.cwd)
        self.addCleanup(os.chdir, original_cwd)

    def test_explicit_wins(self):
        explicit = Path("/some/explicit/folder")
        (self.cwd / CWD_CONFIG_DIRNAME).mkdir()  # present, but shouldn't matter
        folder, used_os_default = resolve_config_folder(explicit)
        self.assertEqual(folder, explicit)
        self.assertFalse(used_os_default)

    def test_cwd_folder_used_when_present(self):
        (self.cwd / CWD_CONFIG_DIRNAME).mkdir()
        folder, used_os_default = resolve_config_folder(None)
        self.assertEqual(folder, self.cwd / CWD_CONFIG_DIRNAME)
        self.assertFalse(used_os_default)

    def test_os_default_when_nothing_else(self):
        fake_default = Path("/fake/os/default")
        with patch("org_assistant.config.os_default_config_dir", return_value=fake_default):
            folder, used_os_default = resolve_config_folder(None)
        self.assertEqual(folder, fake_default)
        self.assertTrue(used_os_default)


if __name__ == "__main__":
    unittest.main()
