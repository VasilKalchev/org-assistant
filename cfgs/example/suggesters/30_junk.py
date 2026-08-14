"""Suggest deleting well-known junk files (to the OS recycle bin).

Demonstrates:
  * a deletion suggestion (`{"delete": True}`);
  * CERTAIN confidence - for these exact names there's nothing to think about, so
    other suggesters are skipped (unless you pass --all-suggesters).

Deletions require the optional Send2Trash package and are always confirmed before
anything is moved to the recycle bin.
"""

from pathlib import Path

HANDLES = "file"

JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}
JUNK_SUFFIXES = {".tmp", ".part", ".crdownload"}


def suggest(path: Path):
    if path.name.lower() in JUNK_NAMES or path.suffix.lower() in JUNK_SUFFIXES:
        return {
            "delete": True,
            "label": f"Delete {path.name} (junk → recycle bin)",
            "confidence": "certain",
        }
    return False
