"""Suggest a folder based on the file extension.

Demonstrates:
  * reading config - `suggest(path, config)` builds destinations under
    `config.base_dir`;
  * returning a confidence level.

Contract (see README): define `suggest(path)` or `suggest(path, config)`, and
optionally `HANDLES`. This one works on files only.
"""

from pathlib import Path

HANDLES = "file"  # "file", "dir", or "both"

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp", ".heic"},
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md"},
    "Spreadsheets": {".xls", ".xlsx", ".ods", ".csv"},
    "Archives": {".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".xz"},
    "Audio": {".mp3", ".flac", ".wav", ".ogg", ".m4a"},
    "Video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "Code": {".py", ".c", ".cpp", ".h", ".rs", ".go", ".js", ".ts", ".sh"},
}


def suggest(path: Path, config):
    ext = path.suffix.lower()
    base = config.base_dir / "Sorted"
    for category, exts in CATEGORIES.items():
        if ext in exts:
            target = base / category
            return {
                "dir": target,
                "label": f"{target}  (by extension)",
                "confidence": "high",
            }
    return False
