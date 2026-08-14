"""Tests for org_assistant.fileinfo (per-entry details, preview, image dims)."""

import struct
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from org_assistant.fileinfo import (
    describe,
    entry_size,
    human_size,
    image_size,
    kind_of,
    modified_str,
    preview_lines,
    _ago,
)


def _png(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"
    block = b"IHDR" + ihdr
    return sig + struct.pack(">I", len(ihdr)) + block + struct.pack(">I", zlib.crc32(block) & 0xFFFFFFFF)


def _bmp(width: int, height: int) -> bytes:
    return b"BM" + b"\x00" * 16 + struct.pack("<ii", width, height)


def _jpeg(width: int, height: int) -> bytes:
    soi = b"\xff\xd8"
    app0 = b"\xff\xe0" + b"\x00\x07" + b"JFIF\x00"  # length=7 -> 5 payload bytes
    sof0 = b"\xff\xc0" + b"\x00\x11\x08" + struct.pack(">HH", height, width)
    return soi + app0 + sof0


class HumanSizeTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(human_size(0), "0B")
        self.assertEqual(human_size(512), "512B")
        self.assertEqual(human_size(1536), "1.5KB")
        self.assertEqual(human_size(5 * 1024 * 1024), "5.0MB")

    def test_petabyte_fallback(self):
        self.assertEqual(human_size(2 * 1024**5), "2.0PB")


class KindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_directory(self):
        self.assertEqual(kind_of(self.tmp), "Directory")

    def test_known_extension(self):
        f = self.tmp / "a.jpg"
        f.write_bytes(b"x")
        self.assertEqual(kind_of(f), "JPEG image")

    def test_unknown_extension(self):
        # Force the mimetypes fallback to miss too, so this tests the final
        # "<EXT> file" fallback regardless of what the system's mimetypes
        # database happens to know about ".xyz".
        f = self.tmp / "a.xyz"
        f.write_text("x")
        with patch("org_assistant.fileinfo.mimetypes.guess_type", return_value=(None, None)):
            self.assertEqual(kind_of(f), "XYZ file")

    def test_falls_back_to_mimetype_when_not_in_kinds_table(self):
        f = self.tmp / "a.xml"
        f.write_text("<x/>")
        with patch("org_assistant.fileinfo.mimetypes.guess_type", return_value=("text/xml", None)):
            self.assertEqual(kind_of(f), "text/xml")


class EntrySizeTests(unittest.TestCase):
    def test_missing_path_returns_zero(self):
        self.assertEqual(entry_size(Path("/nonexistent/whatever.txt")), 0)


class ModifiedStrTests(unittest.TestCase):
    def test_missing_path_returns_unknown(self):
        self.assertEqual(modified_str(Path("/nonexistent/whatever.txt")), "unknown")


class AgoTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 7, 24, 12, 0, 0)

    def test_relative(self):
        self.assertEqual(_ago(self.now, self.now), "just now")
        self.assertEqual(_ago(self.now - timedelta(seconds=2), self.now), "2 seconds ago")
        self.assertEqual(_ago(self.now - timedelta(seconds=90), self.now), "1 minute ago")
        self.assertEqual(_ago(self.now - timedelta(days=3), self.now), "3 days ago")
        self.assertEqual(_ago(self.now - timedelta(days=400), self.now), "1 year ago")

    def test_future_timestamp(self):
        self.assertEqual(_ago(self.now + timedelta(hours=1), self.now), "in the future")


class ImageSizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_png(self):
        f = self.tmp / "img.png"
        f.write_bytes(_png(3, 7))
        self.assertEqual(image_size(f), (3, 7))

    def test_gif(self):
        f = self.tmp / "img.gif"
        f.write_bytes(b"GIF89a" + struct.pack("<HH", 5, 9) + b"\x00" * 10)
        self.assertEqual(image_size(f), (5, 9))

    def test_bmp(self):
        f = self.tmp / "img.bmp"
        f.write_bytes(_bmp(4, 9))
        self.assertEqual(image_size(f), (4, 9))

    def test_jpeg(self):
        f = self.tmp / "img.jpg"
        f.write_bytes(_jpeg(200, 100))
        self.assertEqual(image_size(f), (200, 100))

    def test_jpeg_truncated_after_soi(self):
        f = self.tmp / "img.jpg"
        f.write_bytes(b"\xff\xd8\xff")  # incomplete marker after SOI
        self.assertIsNone(image_size(f))

    def test_jpeg_corrupt_marker(self):
        f = self.tmp / "img.jpg"
        f.write_bytes(b"\xff\xd8\x00\x00")  # marker not starting with 0xFF
        self.assertIsNone(image_size(f))

    def test_not_an_image(self):
        f = self.tmp / "note.txt"
        f.write_text("hello")
        self.assertIsNone(image_size(f))

    def test_truncated_png_header(self):
        f = self.tmp / "img.png"
        f.write_bytes(b"\x89PNG\r\n\x1a\n")  # signature only, no IHDR -> struct.error
        self.assertIsNone(image_size(f))

    def test_missing_file_returns_none(self):
        self.assertIsNone(image_size(self.tmp / "nope.png"))


class PreviewLinesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_image_shows_dimensions(self):
        f = self.tmp / "img.png"
        f.write_bytes(_png(3, 7))
        self.assertEqual(preview_lines(f), ["3×7 px"])

    def test_empty_file(self):
        f = self.tmp / "empty.txt"
        f.write_bytes(b"")
        self.assertEqual(preview_lines(f), [])

    def test_non_utf8_without_null_byte_is_binary(self):
        f = self.tmp / "latin1.txt"
        f.write_bytes(b"\x80\x81\x82")  # invalid UTF-8, no null byte
        self.assertEqual(preview_lines(f), ["(binary)"])

    def test_missing_file_returns_empty(self):
        self.assertEqual(preview_lines(self.tmp / "nope.txt"), [])


class DescribeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_text_preview(self):
        f = self.tmp / "notes.md"
        f.write_text("# Title\n\nline one\nline two\nline three\nline four\n")
        d = describe(f)
        self.assertEqual(d.kind, "Markdown")
        self.assertEqual(d.preview, ["# Title", "line one", "line two"])

    def test_binary_preview(self):
        f = self.tmp / "blob.bin"
        f.write_bytes(bytes(range(256)) * 4)
        self.assertEqual(describe(f).preview, ["(binary)"])

    def test_directory_preview(self):
        d = self.tmp / "stuff"
        d.mkdir()
        for name in ("b.txt", "a.txt", "c.txt"):
            (d / name).write_text("x")
        details = describe(d)
        self.assertEqual(details.kind, "Directory")
        self.assertEqual(details.preview, ["3 items: a.txt, b.txt, c.txt"])

    def test_empty_directory(self):
        d = self.tmp / "empty"
        d.mkdir()
        self.assertEqual(describe(d).preview, ["empty"])


if __name__ == "__main__":
    unittest.main()
