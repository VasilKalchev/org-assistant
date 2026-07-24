"""Suggest a year/month folder for media files, based on modification time.

Demonstrates:
  * returning MULTIPLE suggestions (a list),
  * renaming the file as part of the suggestion,
  * a suggester that also handles folders.
"""

from datetime import datetime
from pathlib import Path

HANDLES = "both"

BASE = Path.home() / "Media"
MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".mp4", ".mov", ".heic"}


def suggest(path: Path):
    if path.is_file() and path.suffix.lower() not in MEDIA_EXTS:
        return False
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return False

    year = f"{mtime:%Y}"
    month = f"{mtime:%Y-%m}"

    # Offer two granularities; user picks. `(dir, name)` tuples keep it terse.
    return [
        (BASE / year, path.name),
        {
            "dir": BASE / year / month,
            "name": path.name,
            "label": f"{BASE / year / month}  (year/month by date)",
        },
    ]
