#!/usr/bin/env python3
"""Test of the PNG pixel reader (tools/pixels.py), used by the design audit and the capture checks.

Small PNGs are encoded here with every scanline filter (None, Sub, Up, Average, Paeth) and every colour type the
reader accepts, then decoded again; the tracked icons of assets/ are read against frozen pixel hashes taken before the
reader's readability refactoring.

python3 -I tests/test_pixels.py
"""

from __future__ import annotations

import hashlib
import random
import struct
import sys
import tempfile
import unittest
import zlib
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import pixels  # noqa: E402

CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def paeth(a: int, b: int, c: int) -> int:
    """The PNG Paeth predictor of three neighbouring bytes."""
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def filtered(row: bytes, previous: bytes, bpp: int, kind: int) -> bytes:
    """A scanline filtered with the PNG filter `kind`."""
    out = bytearray()
    for x, value in enumerate(row):
        a = row[x - bpp] if x >= bpp else 0
        b = previous[x]
        c = previous[x - bpp] if x >= bpp else 0
        predictor = {0: 0, 1: a, 2: b, 3: (a + b) // 2, 4: paeth(a, b, c)}[kind]
        out.append((value - predictor) & 255)
    return bytes(out)


def chunk(kind: bytes, body: bytes) -> bytes:
    """One PNG chunk with its length and CRC."""
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def encode(rows: list[bytes], width: int, color_type: int, palette: bytes = b"") -> bytes:
    """A minimal PNG of the given rows, filtered per scanline."""
    bpp = CHANNELS[color_type]
    raw, previous = b"", bytes(width * bpp)
    for index, row in enumerate(rows):
        kind = index % 5
        raw += bytes([kind]) + filtered(row, previous, bpp, kind)
        previous = row
    parts = [chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(rows), 8, color_type, 0, 0, 0))]
    if palette:
        parts.append(chunk(b"PLTE", palette))
    parts += [chunk(b"IDAT", zlib.compress(raw)), chunk(b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(parts)


class DecodeTests(unittest.TestCase):
    """PNG decoding of every colour type and filter, and the tracked icons."""

    def name(self, color_type: int) -> str:
        """A fresh temporary PNG path for this colour type."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return str(Path(folder.name) / f"px_{color_type}.png")

    def decode(self, tmp_name: str, data: bytes) -> tuple[int, int, Callable[[int, int], tuple[int, int, int]]]:
        """Write `data` to `tmp_name` and decode it with the pixel reader."""
        path = Path(tmp_name)
        path.write_bytes(data)
        self.addCleanup(path.unlink)
        return pixels.read_png(str(path))

    def random_rows(self, color_type: int, width: int = 9, height: int = 11, maximum: int = 255) -> list[bytes]:
        """Seeded random rows of raw samples for this colour type."""
        rnd = random.Random(color_type)
        return [bytes(rnd.randint(0, maximum) for _ in range(width * CHANNELS[color_type])) for _ in range(height)]

    def test_rgb_and_rgba_with_every_filter(self) -> None:
        """RGB and RGBA images are decoded exactly, whatever the row filter."""
        for color_type, expected in ((2, lambda p: tuple(p[:3])), (6, lambda p: tuple(p[:3]))):
            rows = self.random_rows(color_type)
            width, height, get = self.decode(self.name(color_type), encode(rows, 9, color_type))
            self.assertEqual((width, height), (9, 11))
            channels = CHANNELS[color_type]
            for y in range(height):
                for x in range(width):
                    self.assertEqual(get(x, y), expected(rows[y][x * channels : (x + 1) * channels]))

    def test_grey_and_grey_alpha_give_equal_channels(self) -> None:
        for color_type in (0, 4):
            rows = self.random_rows(color_type)
            width, height, get = self.decode(self.name(color_type), encode(rows, 9, color_type))
            channels = CHANNELS[color_type]
            for y in range(height):
                for x in range(width):
                    value = rows[y][x * channels]
                    self.assertEqual(get(x, y), (value, value, value))

    def test_a_palette_png_gives_the_palette_colours(self) -> None:
        palette = bytes(range(0, 48))  # 16 colours
        rows = self.random_rows(3, maximum=15)
        _, height, get = self.decode(self.name(3), encode(rows, 9, 3, palette))
        for y in range(height):
            for x in range(9):
                index = rows[y][x]
                self.assertEqual(get(x, y), tuple(palette[index * 3 : index * 3 + 3]))

    def test_the_tracked_icons(self) -> None:
        """The tracked icons decode to their frozen pixels."""
        frozen = {
            "favicon-32.png": "3d0de20afa61a1b5",
            "favicon-64.png": "c38138cda293d7e5",
            "icone-180.png": "a20ecd8bff8f7a7c",
        }
        for name, expected in frozen.items():
            width, height, get = pixels.read_png(str(ROOT / "assets" / name))
            digest = hashlib.sha256(b"".join(bytes(get(x, y)) for y in range(height) for x in range(width)))
            self.assertEqual(digest.hexdigest()[:16], expected, name)


if __name__ == "__main__":
    unittest.main()
