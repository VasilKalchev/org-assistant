"""The suggester plugin system: load scripts and gather their suggestions.

A suggester is a `.py` file in the suggesters directory that defines
`suggest(path)` — or `suggest(path, config)` to read configuration — and,
optionally, a `HANDLES` attribute ("file", "dir", or "both").

A suggestion may propose a move *or* a deletion, and may carry a confidence
level (see `Confidence`). See README.md for the full contract.

Pure data — no curses — so it can be unit-tested without a terminal.
"""

from __future__ import annotations

import importlib.util
import inspect
import os
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path


class Confidence(IntEnum):
    """How sure a suggester is. Higher sorts first; CERTAIN short-circuits."""
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CERTAIN = 4   # "absolutely sure" — stops the remaining suggesters running


_CONF_BY_NAME = {c.name.lower(): c for c in Confidence}


def _parse_confidence(raw) -> Confidence:
    if isinstance(raw, Confidence):
        return raw
    if isinstance(raw, bool):            # avoid True/False being read as ints
        return Confidence.MEDIUM
    if isinstance(raw, int):
        try:
            return Confidence(raw)
        except ValueError:
            return Confidence.MEDIUM
    if isinstance(raw, str):
        return _CONF_BY_NAME.get(raw.strip().lower(), Confidence.MEDIUM)
    return Confidence.MEDIUM


@dataclass
class Suggestion:
    label: str                          # shown to the user
    source: str                         # suggester that produced it
    confidence: Confidence = Confidence.MEDIUM
    action: str = "move"                # "move" | "delete"
    target_dir: Path | None = None      # move destination (None for deletions)
    new_name: str | None = None

    @property
    def target_path(self) -> Path:
        return self.target_dir / self.new_name


@dataclass
class Suggester:
    name: str
    handles: frozenset  # subset of {"file", "dir"}
    func: object
    wants_config: bool = False  # True if suggest() accepts a second (config) arg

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
            suggesters.append(Suggester(file.stem, handles, func,
                                        wants_config=_wants_config(func)))
        except Exception as exc:  # noqa: BLE001 - report and keep going
            errors.append(f"{file.name}: {exc}")
    return suggesters, errors


def _wants_config(func) -> bool:
    """True if the suggest function accepts a config argument as well as the path."""
    try:
        params = inspect.signature(func).parameters.values()
    except (TypeError, ValueError):
        return False
    positional = [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    takes_varargs = any(p.kind is p.VAR_POSITIONAL for p in params)
    return len(positional) >= 2 or takes_varargs


def _parse_handles(raw) -> frozenset:
    if isinstance(raw, str):
        raw = {"file", "dir"} if raw == "both" else {raw}
    handles = frozenset(raw) & {"file", "dir"}
    return handles or frozenset({"file", "dir"})


def gather_suggestions(entry: Path, suggesters: list[Suggester], config=None,
                       run_all: bool = False) -> tuple[list[Suggestion], list[str]]:
    """Run applicable suggesters against *entry* and collect suggestions.

    Suggestions are returned sorted by confidence (highest first, stable). By
    default, once a suggester returns a CERTAIN suggestion the remaining
    suggesters are skipped; pass ``run_all=True`` to run them all anyway.
    """
    suggestions: list[Suggestion] = []
    errors: list[str] = []
    seen: set[tuple] = set()

    for s in suggesters:
        if not s.applies_to(entry):
            continue
        try:
            result = s.func(entry, config) if s.wants_config else s.func(entry)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{s.name}: {exc}")
            continue
        # A `list` means several suggestions; anything else is a single one.
        certain = False
        for raw in result if isinstance(result, list) else [result]:
            suggestion = _normalize(raw, s.name, entry)
            if suggestion is None:
                continue
            key = (suggestion.action, str(suggestion.target_dir), suggestion.new_name)
            if key in seen:
                continue
            seen.add(key)
            suggestions.append(suggestion)
            if suggestion.confidence >= Confidence.CERTAIN:
                certain = True
        if certain and not run_all:
            break

    suggestions.sort(key=lambda s: s.confidence, reverse=True)  # stable within a level
    return suggestions, errors


def _normalize(raw, source: str, entry: Path) -> Suggestion | None:
    """Turn one raw suggester return value into a Suggestion (or None)."""
    if not raw or not isinstance(raw, (dict, tuple, str)):
        return None

    if isinstance(raw, dict):
        confidence = _parse_confidence(raw.get("confidence"))
        if raw.get("delete") or raw.get("action") == "delete":
            label = raw.get("label") or f"Delete {entry.name} (to recycle bin)"
            return Suggestion(label=label, source=source, confidence=confidence,
                              action="delete")
        directory = raw.get("dir") or raw.get("target_dir") or raw.get("location")
        if not directory:
            return None
        new_name = raw.get("name") or raw.get("filename") or entry.name
        label = raw.get("label")
    elif isinstance(raw, tuple):
        confidence = Confidence.MEDIUM
        directory = raw[0] if raw else None
        new_name = str(raw[1]) if len(raw) > 1 and raw[1] else entry.name
        label = None
        if not directory:
            return None
    else:  # plain string -> a directory
        confidence = Confidence.MEDIUM
        directory, new_name, label = raw, entry.name, None

    target_dir = Path(os.path.expanduser(str(directory)))
    if label is None:
        label = str(target_dir / new_name)
    return Suggestion(label=label, source=source, confidence=confidence,
                      action="move", target_dir=target_dir, new_name=new_name)
