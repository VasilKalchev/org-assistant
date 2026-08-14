"""Side-effecting operations: the ignore store and moving entries."""

from __future__ import annotations

import json
import shutil
from pathlib import Path


class IgnoreList:
    """Set of absolute paths the user chose to ignore, persisted as JSON."""

    def __init__(self, path: Path):
        self.path = path
        self._items: set[str] = set()
        if path.is_file():
            try:
                self._items = set(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError, OSError):  # corrupt/unreadable -> start fresh
                self._items = set()

    def __contains__(self, entry: Path) -> bool:
        return str(entry.resolve()) in self._items

    def add(self, entry: Path) -> None:
        self._items.add(str(entry.resolve()))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sorted(self._items), indent=2), encoding="utf-8")


def unique_destination(dest: Path) -> Path:
    """A non-existing path derived from *dest* by appending ' (n)'."""
    if not dest.exists():
        return dest
    n = 1
    while True:
        candidate = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def move_entry(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    return dest


def send_to_trash(entry: Path) -> None:
    """Move *entry* to the OS recycle bin (reversible).

    Uses the optional Send2Trash package so this works across Linux/Windows/macOS
    without reimplementing per-platform trash logic. Never falls back to a
    permanent delete: if the package is missing it raises with instructions.
    """
    try:
        from send2trash import send2trash
    except ImportError as exc:  # optional dependency
        raise RuntimeError(
            "deletion needs the 'Send2Trash' package - install it with: "
            "pip install Send2Trash"
        ) from exc
    send2trash(str(entry))
