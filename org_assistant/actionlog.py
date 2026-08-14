"""Append-only logs of file actions, kept inside the active config folder.

Two JSON-lines files under ``<config folder>/logs/``:
  * ``manual.jsonl``    — moves made by hand ("choose a folder manually") and via
                          "Help me decide".
  * ``suggester.jsonl`` — moves and deletions accepted from suggester scripts.

Reviewing ``manual.jsonl`` (see :func:`summarize_manual`) shows what you keep
sorting by hand, so recurring patterns can become new suggester scripts.

Pure data — no curses — so it can be unit-tested without a terminal.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class ActionLog:
    logs_dir: Path

    @property
    def manual_path(self) -> Path:
        return self.logs_dir / "manual.jsonl"

    @property
    def suggester_path(self) -> Path:
        return self.logs_dir / "suggester.jsonl"

    def record_move(self, via: str, src: Path, dest: Path, *, confidence: str | None = None) -> None:
        record = {"time": _now(), "action": "move", "via": via,
                  "src": str(src), "name": src.name, "dest": str(dest)}
        if confidence:
            record["confidence"] = confidence
        self._append(via, record)

    def record_delete(self, via: str, src: Path) -> None:
        self._append(via, {"time": _now(), "action": "delete", "via": via,
                           "src": str(src), "name": src.name})

    def _append(self, via: str, record: dict) -> None:
        path = self.suggester_path if via.startswith("suggester") else self.manual_path
        try:  # logging must never break organizing
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
        except OSError:
            pass


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def read_records(path: Path) -> list[dict]:
    """Read a JSONL log into a list of records (empty if missing/unreadable)."""
    if not path.is_file():
        return []
    records = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except ValueError:
                    continue  # skip a corrupt line, keep the rest
    except OSError:
        return []
    return records


def summarize_manual(records: list[dict], examples: int = 5) -> str:
    """A human-readable summary of manual actions, grouped by destination folder."""
    moves = [r for r in records if r.get("action") == "move"]
    deletes = [r for r in records if r.get("action") == "delete"]
    if not records:
        return "No manual actions logged yet."

    lines = [f"Manual actions: {len(moves)} move(s), {len(deletes)} deletion(s)", ""]

    by_folder_count: Counter = Counter()
    by_folder_names: dict[str, list[str]] = defaultdict(list)
    for r in moves:
        folder = str(Path(r.get("dest", "")).parent)
        by_folder_count[folder] += 1
        name = r.get("name", "")
        if name and len(by_folder_names[folder]) < examples:
            by_folder_names[folder].append(name)

    if moves:
        lines.append("Moves by destination folder:")
        width = max(len(f) for f in by_folder_count)
        for folder, count in by_folder_count.most_common():
            eg = ", ".join(by_folder_names[folder])
            lines.append(f"  {count:>4}  {folder:<{width}}  e.g. {eg}")

    if deletes:
        eg = ", ".join(d.get("name", "") for d in deletes[:examples])
        lines.append("")
        lines.append(f"Deletions: {len(deletes)}  e.g. {eg}")

    return "\n".join(lines)
