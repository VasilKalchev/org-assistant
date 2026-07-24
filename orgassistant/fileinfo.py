"""Inspecting an entry for display: size, kind, modification time, preview.

Pure data — no curses — so it can be unit-tested without a terminal.
"""

from __future__ import annotations

import mimetypes
import struct
from dataclasses import dataclass, field
from datetime import datetime
from itertools import islice
from pathlib import Path

# Extension -> friendly label for the most common cases. Anything not here
# falls back to the MIME type, then to "<EXT> file".
_KINDS = {
    ".jpg": "JPEG image", ".jpeg": "JPEG image", ".png": "PNG image",
    ".gif": "GIF image", ".bmp": "BMP image", ".webp": "WebP image",
    ".heic": "HEIC image", ".svg": "SVG image",
    ".pdf": "PDF document", ".doc": "Word document", ".docx": "Word document",
    ".odt": "OpenDocument text", ".rtf": "Rich text", ".txt": "Plain text",
    ".md": "Markdown", ".xls": "Excel spreadsheet", ".xlsx": "Excel spreadsheet",
    ".ods": "OpenDocument sheet", ".csv": "CSV data",
    ".zip": "ZIP archive", ".tar": "TAR archive", ".gz": "Gzip archive",
    ".bz2": "Bzip2 archive", ".xz": "XZ archive", ".7z": "7-Zip archive",
    ".rar": "RAR archive",
    ".mp3": "MP3 audio", ".flac": "FLAC audio", ".wav": "WAV audio",
    ".ogg": "Ogg audio", ".m4a": "M4A audio",
    ".mp4": "MP4 video", ".mkv": "Matroska video", ".mov": "QuickTime video",
    ".avi": "AVI video", ".webm": "WebM video",
    ".py": "Python source", ".c": "C source", ".cpp": "C++ source",
    ".h": "C header", ".rs": "Rust source", ".go": "Go source",
    ".js": "JavaScript", ".ts": "TypeScript", ".sh": "Shell script",
    ".json": "JSON data", ".toml": "TOML config", ".yaml": "YAML", ".yml": "YAML",
}

_PREVIEW_HEAD_BYTES = 2048


@dataclass
class Details:
    path: Path                          # absolute path (printed for terminal preview/open)
    kind: str                           # "Directory", "JPEG image", ...
    size: str                           # human-readable
    modified: str                       # "2026-07-24 14:03 (3 days ago)"
    preview: list[str] = field(default_factory=list)


def describe(entry: Path, max_preview_lines: int = 3) -> Details:
    return Details(
        path=entry,
        kind=kind_of(entry),
        size=human_size(entry_size(entry)),
        modified=modified_str(entry),
        preview=preview_lines(entry, max_preview_lines),
    )


# --------------------------------------------------------------------------- #
# Size
# --------------------------------------------------------------------------- #

def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def entry_size(entry: Path) -> int:
    try:
        if entry.is_dir():
            return sum(f.stat().st_size for f in entry.rglob("*") if f.is_file())
        return entry.stat().st_size
    except OSError:
        return 0


# --------------------------------------------------------------------------- #
# Kind
# --------------------------------------------------------------------------- #

def kind_of(path: Path) -> str:
    if path.is_dir():
        return "Directory"
    ext = path.suffix.lower()
    if ext in _KINDS:
        return _KINDS[ext]
    mime, _ = mimetypes.guess_type(path.name)
    if mime:
        return mime
    return f"{ext[1:].upper()} file" if ext else "file"


# --------------------------------------------------------------------------- #
# Modification time
# --------------------------------------------------------------------------- #

def modified_str(path: Path, now: datetime | None = None) -> str:
    try:
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return "unknown"
    return f"{mtime:%Y-%m-%d %H:%M} ({_ago(mtime, now or datetime.now())})"


def _ago(then: datetime, now: datetime) -> str:
    seconds = (now - then).total_seconds()
    if seconds < 0:
        return "in the future"
    for limit, div, unit in (
        (60, 1, "second"),
        (3600, 60, "minute"),
        (86400, 3600, "hour"),
        (2592000, 86400, "day"),
        (31536000, 2592000, "month"),
    ):
        if seconds < limit:
            n = int(seconds // div)
            return "just now" if n == 0 and unit == "second" else f"{n} {unit}{'s' * (n != 1)} ago"
    n = int(seconds // 31536000)
    return f"{n} year{'s' * (n != 1)} ago"


# --------------------------------------------------------------------------- #
# Preview
# --------------------------------------------------------------------------- #

def preview_lines(path: Path, max_lines: int = 3) -> list[str]:
    if path.is_dir():
        return _dir_preview(path)

    dims = image_size(path)
    if dims:
        return [f"{dims[0]}×{dims[1]} px"]  # W×H

    try:
        head = path.read_bytes()[:_PREVIEW_HEAD_BYTES]
    except OSError:
        return []
    if not head:
        return []
    if b"\x00" in head:
        return ["(binary)"]
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        return ["(binary)"]

    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    return lines[:max_lines]


def _dir_preview(path: Path, sample: int = 6) -> list[str]:
    try:
        names = sorted((p.name for p in path.iterdir()), key=str.lower)
    except OSError:
        return []
    if not names:
        return ["empty"]
    shown = list(islice(names, sample))
    suffix = ", …" if len(names) > sample else ""
    return [f"{len(names)} item{'s' * (len(names) != 1)}: " + ", ".join(shown) + suffix]


# --------------------------------------------------------------------------- #
# Image dimensions (stdlib-only header parsing)
# --------------------------------------------------------------------------- #

def image_size(path: Path) -> tuple[int, int] | None:
    """Return (width, height) for common image formats, or None."""
    try:
        with path.open("rb") as fh:
            head = fh.read(32)
            # Each branch validates its own length via struct (errors -> None).

            # PNG: 8-byte signature, then IHDR with width/height as big-endian uint32.
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                return w, h

            # GIF: "GIF87a"/"GIF89a", then width/height as little-endian uint16.
            if head[:6] in (b"GIF87a", b"GIF89a"):
                w, h = struct.unpack("<HH", head[6:10])
                return w, h

            # BMP: "BM", width/height little-endian int32 at offset 18.
            if head[:2] == b"BM":
                w, h = struct.unpack("<ii", head[18:26])
                return abs(w), abs(h)

            # JPEG: scan segments for a Start-Of-Frame marker.
            if head[:2] == b"\xff\xd8":
                return _jpeg_size(fh)
    except (OSError, struct.error):
        return None
    return None


def _jpeg_size(fh) -> tuple[int, int] | None:
    fh.seek(2)
    while True:
        marker = fh.read(2)
        if len(marker) < 2 or marker[0] != 0xFF:
            return None
        code = marker[1]
        # SOF0..SOF15 (except non-frame markers) carry the dimensions.
        if 0xC0 <= code <= 0xCF and code not in (0xC4, 0xC8, 0xCC):
            fh.read(3)  # segment length (2) + precision (1)
            h, w = struct.unpack(">HH", fh.read(4))
            return w, h
        length = struct.unpack(">H", fh.read(2))[0]
        fh.seek(length - 2, 1)
