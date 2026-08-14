"""Configuration loading.

Everything for one setup lives in a single *config folder*: a `config.toml`
(settings), a `suggesters/` directory, a `decision_tree.toml`, and the runtime
`ignored.json`. Each of those paths defaults to living inside the folder, but
`config.toml` may override any of them (`suggesters_dir`, `decision_tree`,
`ignore_file`, `logs_dir`) to point elsewhere - e.g. suggester scripts kept in
a separate dotfiles/scripts repo rather than copied into every config folder.

Which folder is used is resolved in this order:

1. ``--config-folder`` / ``-c``, if given.
2. ``./.org-assistant``, if it exists in the current directory - lets a
   project directory carry its own setup.
3. Otherwise, the OS's default config location for this app (see
   :func:`os_default_config_dir`) - printed by the CLI when it's the one used,
   since unlike the first two it isn't visible from where you're standing.

Duplicate `cfgs/example` to any of those locations to create a setup.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

import platformdirs

# Checked in the current directory before falling back to the OS default.
CWD_CONFIG_DIRNAME = ".org-assistant"


def os_default_config_dir() -> Path:
    """This OS's default config location for org-assistant (no side effects)."""
    return Path(platformdirs.user_config_dir("org-assistant", appauthor=False))


def resolve_config_folder(explicit: Path | None) -> tuple[Path, bool]:
    """Resolve the config folder per the priority order above.

    Returns ``(folder, used_os_default)``; the caller can use the flag to
    decide whether to tell the user which folder was picked.
    """
    if explicit is not None:
        return explicit.expanduser(), False
    cwd_folder = Path.cwd() / CWD_CONFIG_DIRNAME
    if cwd_folder.is_dir():
        return cwd_folder, False
    return os_default_config_dir(), True


@dataclass
class Config:
    suggesters_dir: Path
    base_dir: Path  # root of your organized files: manual-browse start + offered to suggesters
    ignore_file: Path
    decision_tree: Path | None  # "Help me decide" tree file, else None
    logs_dir: Path  # action logs live here (manual.jsonl / suggester.jsonl)
    colors: dict  # optional [colors] overrides: role -> "fg[ on bg]" (parsed by the UI)
    source: Path  # the config folder in use
    used_os_default: bool = False  # True if `source` came from the OS default, not -c/cwd

    @classmethod
    def load(cls, config_folder: Path | None = None) -> "Config":
        folder, used_os_default = resolve_config_folder(config_folder)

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

        suggesters_dir = _resolved_path(folder, data.get("suggesters_dir"), folder / "suggesters")
        ignore_file = _resolved_path(folder, data.get("ignore_file"), folder / "ignored.json")
        logs_dir = _resolved_path(folder, data.get("logs_dir"), folder / "logs")
        decision_tree = _resolved_path(folder, data.get("decision_tree"), folder / "decision_tree.toml")
        return cls(
            suggesters_dir=suggesters_dir,
            base_dir=base_dir,
            ignore_file=ignore_file,
            decision_tree=decision_tree if decision_tree.is_file() else None,
            logs_dir=logs_dir,
            colors=data.get("colors") or {},
            source=folder,
            used_os_default=used_os_default,
        )


def _resolved_path(folder: Path, raw, default: Path) -> Path:
    """A config value that names a path: `~`-expanded, folder-relative if relative."""
    if not raw:
        return default
    path = Path(os.path.expanduser(str(raw)))
    return path if path.is_absolute() else folder / path
