"""Suggest a folder based on the file extension.

Contract (see README): define `suggest(path)` and optionally `HANDLES`.
This one works on files only.
"""

from pathlib import Path

HANDLES = "file"  # "file", "dir", or "both"

# Where organized files should live. Adjust to taste (or read from env).
BASE = Path.home() / "Sorted"

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp", ".heic"},
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md"},
    "Spreadsheets": {".xls", ".xlsx", ".ods", ".csv"},
    "Archives": {".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".xz"},
    "Audio": {".mp3", ".flac", ".wav", ".ogg", ".m4a"},
    "Video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "Code": {".py", ".c", ".cpp", ".h", ".rs", ".go", ".js", ".ts", ".sh"},
}


def suggest(path: Path):
    ext = path.suffix.lower()
    for category, exts in CATEGORIES.items():
        if ext in exts:
            # Return a dict with an explicit label. Filename kept unchanged.
            return {"dir": BASE / category, "label": f"{BASE / category}  (by extension)"}
    return False
