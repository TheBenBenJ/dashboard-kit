#!/usr/bin/env python3
"""Minimal stdlib PNG pixel inspector for visual verification scripts.

Usage:
  python3 tools/pixels.py image.png label=x,y [label2=x2,y2 ...]
"""

from __future__ import annotations

import struct
import sys
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS_BY_COLOR_TYPE = {2: 3, 6: 4, 3: 1, 0: 1, 4: 2}  # colour type -> bytes per pixel at 8 bits
COLOR_TYPE_PALETTE = 3
GREY_COLOR_TYPES = (0, 4)
CHUNK_LENGTH_BYTES = 4
CHUNK_HEADER_BYTES = 8  # length (4) + type (4)
PALETTE_ENTRY_BYTES = 3  # one RGB triple
BYTE_MASK = 255  # PNG filters work modulo 256
FILTER_SUB = 1
FILTER_UP = 2
FILTER_AVERAGE = 3
FILTER_PAETH = 4
SUPPORTED_BIT_DEPTH = 8
CHUNK_OVERHEAD_BYTES = 12  # length (4) + type (4) + checksum (4)


@dataclass(slots=True)
class _Header:
    width: int = 0
    height: int = 0
    bit_depth: int = 0
    color_type: int = 0
    interlace: int = 0


def _read_chunks(data: bytes) -> tuple[_Header, bytes, list[tuple[int, ...]] | None]:
    """The header, the concatenated image data and the palette (None without PLTE) of a PNG file."""
    position, image_data, palette = len(PNG_SIGNATURE), b"", None
    header = _Header()
    while position < len(data):
        length = struct.unpack(">I", data[position : position + CHUNK_LENGTH_BYTES])[0]
        chunk_type = data[position + CHUNK_LENGTH_BYTES : position + CHUNK_HEADER_BYTES]
        body = data[position + CHUNK_HEADER_BYTES : position + CHUNK_HEADER_BYTES + length]
        position += CHUNK_OVERHEAD_BYTES + length
        if chunk_type == b"IHDR":
            header.width, header.height, header.bit_depth, header.color_type, _, _, header.interlace = struct.unpack(
                ">IIBBBBB", body
            )
        elif chunk_type == b"PLTE":
            palette = [tuple(body[i : i + PALETTE_ENTRY_BYTES]) for i in range(0, len(body), PALETTE_ENTRY_BYTES)]
        elif chunk_type == b"IDAT":
            image_data += body
    return header, image_data, palette


def _unfilter(kind: int, current: bytearray, previous: bytearray, bpp: int) -> None:
    """Undo one scanline's filter (None, Sub, Up, Average, Paeth) in place."""
    for x in range(len(current)):
        a = current[x - bpp] if x >= bpp else 0
        b = previous[x]
        c = previous[x - bpp] if x >= bpp else 0
        if kind == FILTER_SUB:
            current[x] = (current[x] + a) & BYTE_MASK
        elif kind == FILTER_UP:
            current[x] = (current[x] + b) & BYTE_MASK
        elif kind == FILTER_AVERAGE:
            current[x] = (current[x] + (a + b) // 2) & BYTE_MASK
        elif kind == FILTER_PAETH:
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            current[x] = (current[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & BYTE_MASK


def _scanlines(raw: bytes, height: int, stride: int, bpp: int) -> list[bytes]:
    rows: list[bytes] = []
    previous = bytearray(stride)
    offset = 0
    for _ in range(height):
        kind = raw[offset]
        offset += 1
        current = bytearray(raw[offset : offset + stride])
        offset += stride
        _unfilter(kind, current, previous, bpp)
        rows.append(bytes(current))
        previous = current
    return rows


def read_png(path: str) -> tuple[int, int, Callable[[int, int], tuple[int, int, int]]]:
    """Decode an 8-bit non-interlaced PNG and return `(width, height, get_rgb)`."""
    with open(path, "rb") as fh:
        data = fh.read()
    assert data[: len(PNG_SIGNATURE)] == PNG_SIGNATURE
    header, image_data, palette = _read_chunks(data)
    assert header.bit_depth == SUPPORTED_BIT_DEPTH and header.interlace == 0, (header.bit_depth, header.interlace)
    bpp = CHANNELS_BY_COLOR_TYPE[header.color_type]
    rows = _scanlines(zlib.decompress(image_data), header.height, header.width * bpp, bpp)

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        """RGB of the pixel at (x, y), palette and grey images expanded."""
        sample = rows[y][x * bpp : (x + 1) * bpp]
        if header.color_type == COLOR_TYPE_PALETTE and palette is not None:
            return cast("tuple[int, int, int]", palette[sample[0]])  # PLTE entries are always 3 bytes
        if header.color_type in GREY_COLOR_TYPES:
            return (sample[0], sample[0], sample[0])
        return (sample[0], sample[1], sample[2])

    return header.width, header.height, pixel


if __name__ == "__main__":
    _, _, get_pixel = read_png(sys.argv[1])
    for arg in sys.argv[2:]:
        label, coords = arg.split("=")
        px, py = map(int, coords.split(","))
        r, g, b = get_pixel(px, py)
        sys.stdout.write(f"{label:24s} ({px},{py}) #{r:02X}{g:02X}{b:02X}\n")
