"""Configuration loading."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def _xdg(env_var: str, default_sub: str) -> Path:
    base = os.environ.get(env_var)
    return Path(base) if base else Path.home() / default_sub


DEFAULT_CONFIG_PATH = _xdg("XDG_CONFIG_HOME", ".config") / "org-assistant" / "config.toml"


@dataclass
class Config:
    suggesters_dir: Path
    base_dir: Path  # root of your organized files: manual-browse start + offered to suggesters
    ignore_file: Path
    decision_tree: Path | None  # "Help me decide" tree file, else None
    colors: dict  # optional [colors] overrides: role -> "fg[ on bg]" (parsed by the UI)
    source: Path | None  # the config file actually loaded, else None (defaults)

    @classmethod
    def load(cls, config_path: Path | None = None) -> "Config":
        path = config_path or DEFAULT_CONFIG_PATH
        data: dict = {}
        if path.is_file():
            with path.open("rb") as fh:
                data = tomllib.load(fh)

        base = path.parent if path.is_file() else Path.cwd()
        repo_root = Path(__file__).resolve().parent.parent

        def resolve(value, default: Path) -> Path:
            if not value:
                return default
            p = Path(os.path.expanduser(str(value)))
            return p if p.is_absolute() else base / p

        return cls(
            suggesters_dir=resolve(data.get("suggesters_dir"), repo_root / "suggesters"),
            base_dir=resolve(data.get("base_dir"), Path.home()),
            ignore_file=resolve(
                data.get("ignore_file"),
                _xdg("XDG_STATE_HOME", ".local/state") / "org-assistant" / "ignored.json",
            ),
            decision_tree=resolve(
                data.get("decision_tree"),
                (path.parent / "decision_tree.toml") if path.is_file() else None,
            ),
            colors=data.get("colors") or {},
            source=path if path.is_file() else None,
        )
