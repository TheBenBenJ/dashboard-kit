"""The words of a PDF, read with the standard library alone: statements, contracts and prescriptions made by a program.

It follows the objects of the file, undoes the usual compression, and turns the codes of each font into letters. A
scan holds no word, and an encrypted file cannot be opened without the `cryptography` package: both give nothing.
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Iterator
from dataclasses import dataclass, field

MOST_BYTES = 40_000_000  # once undone: a file made to fill the memory stops there
MAX_PAGES = 60
LINE_GAP = 2.0  # points between two baselines from which the text goes to the next line
SPACE_GAP = 0.15  # part of the size of the letters: a wider hole between two pieces of text is a space
USUAL_WIDTH = 500  # thousandths of the size of the letters, for a font that does not say
OBJECT = re.compile(rb"(\d+)\s+\d+\s+obj\b(.*?)\bendobj", re.DOTALL)
STREAM = re.compile(rb"stream\r?\n(.*?)\r?\n?endstream", re.DOTALL)
NUMBER = re.compile(rb"[-+]?\d*\.?\d+")
REFERENCE = re.compile(rb"(\d+)\s+\d+\s+R")
TOKEN = re.compile(
    rb"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/<>\[\]()]+|[-+]?\d*\.?\d+|[A-Za-z'\"*]+",
    re.DOTALL,
)
ESCAPED = re.compile(rb"\\([nrtbf()\\]|[0-7]{1,3}|\r?\n)")
LETTERS = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
JOINED = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl"}  # two letters drawn as one
Token = bytes


@dataclass(slots=True)
class Font:
    """How the codes of a font become letters: two bytes each when its map says so."""

    letters: dict[int, str] = field(default_factory=dict)
    size: int = 1
    widths: dict[int, float] = field(default_factory=dict)
    usual: float = USUAL_WIDTH

    def codes(self, raw: bytes) -> list[int]:
        """The codes a string is made of."""
        return [int.from_bytes(raw[at : at + self.size]) for at in range(0, len(raw) - self.size + 1, self.size)]

    def read(self, raw: bytes) -> str:
        """The letters of a string."""
        if not self.letters:
            return raw.decode("cp1252", "replace")
        return "".join(self.letters.get(code, "") for code in self.codes(raw))

    def width(self, raw: bytes) -> float:
        """How far a string goes, for letters of size 1."""
        return sum(self.widths.get(code, self.usual) for code in self.codes(raw)) / 1000


def _undone(body: bytes) -> bytes:
    """The content of a stream, without its compression; empty for one this reader does not know."""
    found = STREAM.search(body)
    if not found:
        return b""
    head = body[: found.start()]
    if b"/Filter" not in head:
        return found[1]
    if b"FlateDecode" not in head or b"DCTDecode" in head:
        return b""
    try:
        return zlib.decompressobj().decompress(found[1], MOST_BYTES)
    except zlib.error:
        return b""


def _objects(raw: bytes) -> dict[int, bytes]:
    """Every object by its number, those packed together included."""
    found = {int(item[1]): item[2] for item in OBJECT.finditer(raw)}
    for body in list(found.values()):
        if b"/ObjStm" not in body:
            continue
        first = re.search(rb"/First\s+(\d+)", body)
        content = _undone(body)
        if not first or not content:
            continue
        start = int(first[1])
        numbers = [int(item) for item in content[:start].split() if item.isdigit()]
        places = list(zip(numbers[::2], numbers[1::2], strict=False))
        ends = [place for _, place in places[1:]] + [len(content) - start]
        for (number, place), end in zip(places, ends, strict=True):
            found.setdefault(number, content[start + place : start + end])
    return found


def _hexadecimal(token: bytes) -> bytes:
    digits = re.sub(rb"[^0-9A-Fa-f]", b"", token)
    return bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())


def _escaped(found: re.Match[bytes]) -> bytes:
    """What a backslash and what follows it stand for."""
    code = found[1]
    if code[:1].isdigit():
        return bytes([int(code, 8) & 0xFF])
    return b"" if code.endswith(b"\n") else LETTERS.get(code, code)


def _written(token: bytes) -> bytes:
    """The bytes of a string, whichever way it is written."""
    return _hexadecimal(token) if token.startswith(b"<") else ESCAPED.sub(_escaped, token[1:-1])


def _letters(code: bytes) -> str:
    return code.decode("utf-16-be", "ignore")


def _font(table: bytes) -> Font:
    """The font whose `ToUnicode` table this is."""
    font = Font()
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", table, re.DOTALL):
        for code, letters in re.findall(rb"<([0-9A-Fa-f\s]+)>\s*<([0-9A-Fa-f\s]*)>", block):
            raw = _hexadecimal(code)
            font.size = max(font.size, len(raw))
            font.letters[int.from_bytes(raw)] = _letters(_hexadecimal(letters))
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", table, re.DOTALL):
        for first, last, start, several in re.findall(
            rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f\s]+)>|\[(.*?)\])", block, re.DOTALL
        ):
            font.size = max(font.size, len(first) // 2)
            low, high = int(first, 16), int(last, 16)
            if several:
                listed = [_letters(_hexadecimal(item)) for item in re.findall(rb"<([0-9A-Fa-f\s]+)>", several)]
                font.letters.update(zip(range(low, high + 1), listed, strict=False))
            else:
                base = _hexadecimal(start)
                value = int.from_bytes(base)
                for step in range(min(high - low, 0xFFFF) + 1):
                    font.letters[low + step] = _letters((value + step).to_bytes(max(len(base), 2)))
    return font


def _numbers(text: bytes) -> list[float]:
    return [float(item) for item in re.findall(rb"-?\d+\.?\d*|-?\.\d+", text)]


def _widths(body: bytes, objects: dict[int, bytes]) -> tuple[dict[int, float], float]:
    """How wide the letters of a font are, by code, and the usual width of the others."""
    first = re.search(rb"/FirstChar\s+(\d+)", body)
    if first:
        return dict(enumerate(_numbers(_entry(body, b"Widths", objects)), int(first[1]))), USUAL_WIDTH
    below = _entry(body, b"DescendantFonts", objects)
    inner = objects.get(int(found[1]), b"") if (found := REFERENCE.search(below)) else below
    usual = re.search(rb"/DW\s+(\d+)", inner)
    listed = re.search(rb"/W\s*\[(.*)\]", inner, re.DOTALL)
    widths: dict[int, float] = {}
    for start, several, last, one in re.findall(
        rb"(\d+)\s*(?:\[([^\]]*)\]|\s(\d+)\s+([\d.]+))", listed[1] if listed else b""
    ):
        low = int(start)
        widths.update(
            dict.fromkeys(range(low, int(last) + 1), float(one)) if last else enumerate(_numbers(several), low)
        )
    return widths, float(usual[1]) if usual else 1000


def _entry(body: bytes, key: bytes, objects: dict[int, bytes]) -> bytes:
    """What an object says under a key: written there, or in the object it names."""
    found = re.search(rb"/" + key + rb"\b\s*(?:(\d+)\s+\d+\s+R|(<<.*|\[[^\]]*\]))", body, re.DOTALL)
    if not found:
        return b""
    return objects.get(int(found[1]), b"") if found[1] else found[2]


def _fonts(page: bytes, objects: dict[int, bytes]) -> dict[bytes, Font]:
    """The fonts of a page by the name its text gives them."""
    listed = _entry(_entry(page, b"Resources", objects) or page, b"Font", objects)
    fonts = {}
    for name, number in re.findall(rb"/([^\s/<>\[\]()]+)\s+(\d+)\s+\d+\s+R", listed):
        body = objects.get(int(number), b"")
        table = re.search(rb"/ToUnicode\s+(\d+)\s+\d+\s+R", body)
        fonts[name] = _font(_undone(objects.get(int(table[1]), b""))) if table else Font()
        fonts[name].widths, fonts[name].usual = _widths(body, objects)
    return fonts


@dataclass(slots=True)
class _Pen:
    """Where the text is being written on a page: `written` is how far the last pieces went from their start."""

    fonts: dict[bytes, Font]
    font: Font = field(default_factory=Font)
    size: float = 1
    place: tuple[float, float] = (0, 0)
    written: float = 0
    pieces: list[str] = field(default_factory=list)

    def move(self, across: float, down: float) -> None:
        """Go elsewhere: to another line, or further on the same one, after a space when there is a hole."""
        if abs(down) > LINE_GAP:
            self.pieces.append("\n")
        elif not -self.size < across - self.written < SPACE_GAP * self.size:  # two letters often come closer
            self.pieces.append(" ")
        self.written = 0

    def write(self, values: list[Token]) -> None:
        """Strings, and between them the moves, some of which stand for a space."""
        for value in values:
            if value[:1] in b"(<":
                raw = _written(value)
                self.pieces.append(self.font.read(raw))
                self.written += self.font.width(raw) * self.size
            elif value[:1] in b"-+.0123456789":
                step = -float(value) / 1000
                self.written += step * self.size
                if step > SPACE_GAP:
                    self.pieces.append(" ")

    def follow(self, order: Token, values: list[Token]) -> None:
        """One order of the page."""
        numbers = [float(item) for item in values if NUMBER.fullmatch(item)]
        if order == b"Tf" and numbers:
            name = next((item[1:] for item in values if item.startswith(b"/")), b"")
            self.font, self.size = self.fonts.get(name, Font()), numbers[-1]
        elif order in (b"Td", b"TD") and len(numbers) > 1:
            self.move(numbers[-2], numbers[-1])
        elif order == b"Tm" and len(numbers) > 5:
            across, up = numbers[-2] - self.place[0], numbers[-1] - self.place[1]
            scale = abs(numbers[-6]) or 1  # the size of the letters is often said here
            self.move(across / scale, up)
            self.place = (numbers[-2], numbers[-1])
        elif order in (b"T*", b"'", b'"'):
            self.move(0, LINE_GAP + 1)
        if order in (b"Tj", b"TJ", b"'", b'"'):
            self.write(values)


def _page_text(content: bytes, fonts: dict[bytes, Font]) -> str:
    pen = _Pen(fonts)
    values: list[bytes] = []
    for found in TOKEN.finditer(content):
        token = found.group()
        if token[:1].isalpha() or token in (b"'", b'"'):
            pen.follow(token, values)
            values = []
        elif token not in (b"[", b"]"):
            values.append(token)
    lines = (" ".join(line.split()) for line in "".join(pen.pieces).translate(JOINED).splitlines())
    return "\n".join(line for line in lines if line)


def _pages(objects: dict[int, bytes]) -> Iterator[bytes]:
    """The pages in the order of the document, else in that of the file."""
    root = next((body for body in objects.values() if re.search(rb"/Type\s*/Catalog\b", body)), b"")
    waiting = [_entry(root, b"Pages", objects)]
    seen: set[bytes] = set()
    while waiting:
        node = waiting.pop(0)
        if node in seen:
            continue
        seen.add(node)
        kids = _entry(node, b"Kids", objects)
        if kids:
            waiting = [objects.get(int(number), b"") for number in REFERENCE.findall(kids)] + waiting
        elif node:
            yield node


def pdf_text(raw: bytes) -> str:
    """The text of a PDF, page after page; empty when it holds none that can be read."""
    if b"/Encrypt" in raw:
        return ""
    objects = _objects(raw)
    texts = []
    for page, _ in zip(_pages(objects), range(MAX_PAGES), strict=False):
        listed = re.search(rb"/Contents\s*(?:\[(.*?)\]|(\d+\s+\d+\s+R))", page, re.DOTALL)
        parts = REFERENCE.findall(listed[1] or listed[2]) if listed else []
        content = b"\n".join(_undone(objects.get(int(number), b"")) for number in parts)
        texts.append(_page_text(content, _fonts(page, objects)))
    return "\n\n".join(text for text in texts if text)
