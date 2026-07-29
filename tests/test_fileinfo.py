"""Tests for orgassistant.fileinfo (per-entry details, preview, image dims)."""

import struct
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta
from pathlib import Path

from orgassistant.fileinfo import (
    describe,
    human_size,
    image_size,
    kind_of,
    _ago,
)


def _png(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"
    block = b"IHDR" + ihdr
    return sig + struct.pack(">I", len(ihdr)) + block + struct.pack(">I", zlib.crc32(block) & 0xFFFFFFFF)


class HumanSizeTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(human_size(0), "0B")
        self.assertEqual(human_size(512), "512B")
        self.assertEqual(human_size(1536), "1.5KB")
        self.assertEqual(human_size(5 * 1024 * 1024), "5.0MB")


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
        f = self.tmp / "a.xyz"
        f.write_text("x")
        self.assertEqual(kind_of(f), "XYZ file")


class AgoTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 7, 24, 12, 0, 0)

    def test_relative(self):
        self.assertEqual(_ago(self.now, self.now), "just now")
        self.assertEqual(_ago(self.now - timedelta(seconds=2), self.now), "2 seconds ago")
        self.assertEqual(_ago(self.now - timedelta(seconds=90), self.now), "1 minute ago")
        self.assertEqual(_ago(self.now - timedelta(days=3), self.now), "3 days ago")
        self.assertEqual(_ago(self.now - timedelta(days=400), self.now), "1 year ago")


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

    def test_not_an_image(self):
        f = self.tmp / "note.txt"
        f.write_text("hello")
        self.assertIsNone(image_size(f))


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
