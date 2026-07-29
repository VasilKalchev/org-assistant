"""Configuration loading.

Everything for one setup lives in a single *config folder*: a `config.toml`
(settings), a `suggesters/` directory, a `decision_tree.toml`, and the runtime
`ignored.json`. The app loads `cfgs/default` unless a folder is passed explicitly;
duplicate `cfgs/example` to create your own.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent

# Loaded when no --config-folder is given. It is the user's own setup (git-ignored);
# copy cfgs/example here to get started.
DEFAULT_CONFIG_DIR = _REPO_ROOT / "cfgs" / "default"


@dataclass
class Config:
    suggesters_dir: Path
    base_dir: Path  # root of your organized files: manual-browse start + offered to suggesters
    ignore_file: Path
    decision_tree: Path | None  # "Help me decide" tree file, else None
    logs_dir: Path  # action logs live here (manual.jsonl / suggester.jsonl)
    colors: dict  # optional [colors] overrides: role -> "fg[ on bg]" (parsed by the UI)
    source: Path  # the config folder in use

    @classmethod
    def load(cls, config_folder: Path | None = None) -> "Config":
        folder = (config_folder or DEFAULT_CONFIG_DIR).expanduser()

        data: dict = {}
        cfg_file = folder / "config.toml"
        if cfg_file.is_file():
            with cfg_file.open("rb") as fh:
                data = tomllib.load(fh)

        raw_base = data.get("base_dir")
        if raw_base:
            base_dir = Path(os.path.expanduser(str(raw_base)))
            if not base_dir.is_absolute():
                base_dir = folder / base_dir
        else:
            base_dir = Path.home()

        decision_tree = folder / "decision_tree.toml"
        return cls(
            suggesters_dir=folder / "suggesters",
            base_dir=base_dir,
            ignore_file=folder / "ignored.json",
            decision_tree=decision_tree if decision_tree.is_file() else None,
            logs_dir=folder / "logs",
            colors=data.get("colors") or {},
            source=folder,
        )
