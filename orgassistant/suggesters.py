"""The suggester plugin system: load scripts and gather their suggestions.

A suggester is a `.py` file in the suggesters directory that defines
`suggest(path)` and, optionally, `HANDLES` ("file", "dir", or "both").
See README.md for the full contract.
"""

from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Suggestion:
    target_dir: Path
    new_name: str
    label: str      # shown to the user
    source: str     # suggester that produced it

    @property
    def target_path(self) -> Path:
        return self.target_dir / self.new_name


@dataclass
class Suggester:
    name: str
    handles: frozenset  # subset of {"file", "dir"}
    func: object

    def applies_to(self, entry: Path) -> bool:
        return ("dir" if entry.is_dir() else "file") in self.handles


def load_suggesters(suggesters_dir: Path) -> tuple[list[Suggester], list[str]]:
    """Load every ``*.py`` in *suggesters_dir*. Returns (suggesters, errors)."""
    suggesters: list[Suggester] = []
    errors: list[str] = []
    if not suggesters_dir.is_dir():
        return suggesters, [f"suggesters dir not found: {suggesters_dir}"]

    for file in sorted(suggesters_dir.glob("*.py")):
        if file.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"suggester_{file.stem}", file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            func = getattr(module, "suggest", None)
            if not callable(func):
                errors.append(f"{file.name}: no callable suggest(path)")
                continue
            handles = _parse_handles(getattr(module, "HANDLES", "both"))
            suggesters.append(Suggester(file.stem, handles, func))
        except Exception as exc:  # noqa: BLE001 - report and keep going
            errors.append(f"{file.name}: {exc}")
    return suggesters, errors


def _parse_handles(raw) -> frozenset:
    if isinstance(raw, str):
        raw = {"file", "dir"} if raw == "both" else {raw}
    handles = frozenset(raw) & {"file", "dir"}
    return handles or frozenset({"file", "dir"})


def gather_suggestions(entry: Path, suggesters: list[Suggester]) -> tuple[list[Suggestion], list[str]]:
    """Run every applicable suggester against *entry* and collect suggestions."""
    suggestions: list[Suggestion] = []
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()

    for s in suggesters:
        if not s.applies_to(entry):
            continue
        try:
            result = s.func(entry)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{s.name}: {exc}")
            continue
        # A `list` means several suggestions; anything else is a single one.
        for raw in result if isinstance(result, list) else [result]:
            suggestion = _normalize(raw, s.name, entry)
            if suggestion is None:
                continue
            key = (str(suggestion.target_dir), suggestion.new_name)
            if key not in seen:
                seen.add(key)
                suggestions.append(suggestion)
    return suggestions, errors


def _normalize(raw, source: str, entry: Path) -> Suggestion | None:
    """Turn one raw suggester return value into a Suggestion (or None)."""
    if not raw:
        return None

    new_name = entry.name
    label = None

    if isinstance(raw, dict):
        directory = raw.get("dir") or raw.get("target_dir") or raw.get("location")
        if not directory:
            return None
        new_name = raw.get("name") or raw.get("filename") or new_name
        label = raw.get("label")
    elif isinstance(raw, tuple):
        directory = raw[0] if raw else None
        if len(raw) > 1 and raw[1]:
            new_name = str(raw[1])
    else:  # plain string -> a directory
        directory = raw

    if not directory:
        return None
    target_dir = Path(os.path.expanduser(str(directory)))
    if label is None:
        label = str(target_dir / new_name)
    return Suggestion(target_dir, new_name, label, source)
