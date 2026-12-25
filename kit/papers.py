"""The words of a document a person imports, whatever program made it: a PDF, a sheet, a letter, a mail, a page.

A photo or a scan has none: it is given as it is to an AI that can look at it (`kit/intake.py`).
"""

from __future__ import annotations

import csv
import io
import itertools
import re
import shutil
import subprocess
import zipfile
from collections.abc import Callable
from functools import partial
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from kit.contract import ProviderError
from kit.mail_text import page_text, read_mail
from kit.pdf_text import pdf_text
from kit.shapes import Paper

PDF = "application/pdf"
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
KINDS = {".pdf": PDF, **PICTURES}
MOST_BYTES = 8_500_000  # one document: written as text in a request, it stays below what the server takes
MOST_UNPACKED = 60_000_000  # a small archive made to fill the memory stops there
MOST_ROWS = 2000
PDF_SECONDS = 20
FEW_WORDS = 20  # letters: below, a PDF is a scan with a page number
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
OPEN_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
OPEN_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


def suffix(name: str) -> str:
    """The extension of a file, in small letters."""
    return PurePosixPath(name).suffix.lower()


def kind_of(name: str) -> str:
    """The media type of a file that is looked at; empty for one that is only read."""
    return KINDS.get(suffix(name), "")


def _plain(content: bytes) -> str:
    """A text, in the encoding of today or in that of the old programs of Windows."""
    if b"\0" in content[:4096] and not content.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ProviderError("ce fichier n'est pas un document que je sais lire")
    for encoding in ("utf-16" if content.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", "replace")


def _table(content: bytes) -> str:
    """The rows of a sheet saved as text. In French sheets the comma is in the numbers, and « ; » between the cells."""
    text = _plain(content)
    first = next(iter(text.splitlines()), "")
    separator = next((mark for mark in ("\t", ";") if mark in first), ",")
    rows = csv.reader(io.StringIO(text), delimiter=separator)
    return "\n".join(" | ".join(row) for row in itertools.islice(rows, MOST_ROWS) if any(row))


def _part(archive: zipfile.ZipFile, name: str) -> ElementTree.Element | None:
    """A file of an office document. Its entities are not followed: one that declares some is refused."""
    if name not in archive.namelist():
        return None
    if archive.getinfo(name).file_size > MOST_UNPACKED:
        raise ProviderError("ce document est trop lourd")
    content = archive.read(name)
    if b"<!ENTITY" in content:
        raise ProviderError("ce document n'est pas lisible")
    return ElementTree.fromstring(content)


def _words(node: ElementTree.Element, name: str) -> str:
    return "".join(item.text or "" for item in node.iter(name))


def _letter(archive: zipfile.ZipFile) -> str:
    """A Word document: its paragraphs, and the cells of its tables on their line."""
    root = _part(archive, "word/document.xml")
    lines = []
    for node in root[0] if root is not None and len(root) else []:
        if node.tag == f"{WORD}tbl":
            rows = ([_words(cell, f"{WORD}t") for cell in row.iter(f"{WORD}tc")] for row in node.iter(f"{WORD}tr"))
            lines += [" | ".join(row) for row in rows]
        else:
            lines += [_words(item, f"{WORD}t") for item in node.iter(f"{WORD}p")]
    return "\n".join(lines)


def _workbook(archive: zipfile.ZipFile) -> str:
    """An Excel file: the cells of every sheet, line by line."""
    shared = _part(archive, "xl/sharedStrings.xml")
    texts = [_words(item, f"{SHEET}t") for item in shared] if shared is not None else []
    lines = []
    for name in sorted(item for item in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", item)):
        root = _part(archive, name)
        for row in list(root.iter(f"{SHEET}row") if root is not None else [])[:MOST_ROWS]:
            lines.append(" | ".join(filter(None, (_cell(cell, texts) for cell in row))))
    return "\n".join(filter(None, lines))


def _cell(cell: ElementTree.Element, shared: list[str]) -> str:
    value = cell.findtext(f"{SHEET}v") or ""
    if cell.get("t") == "s" and value.isdigit() and int(value) < len(shared):
        return shared[int(value)]
    return value or _words(cell, f"{SHEET}t")


def _open_document(archive: zipfile.ZipFile) -> str:
    """A LibreOffice document: its paragraphs, or the cells of its sheets."""
    root = _part(archive, "content.xml")
    if root is None:
        return ""
    rows = list(root.iter(f"{OPEN_TABLE}table-row"))[:MOST_ROWS]
    cells = (["".join(cell.itertext()) for cell in row] for row in rows)
    texts = ("".join(item.itertext()) for tag in ("h", "p") for item in root.iter(f"{OPEN_TEXT}{tag}"))
    return "\n".join(" | ".join(filter(None, row)) for row in cells) if rows else "\n".join(texts)


def _unpacked(read: Callable[[zipfile.ZipFile], str], content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            return read(archive)
    except (zipfile.BadZipFile, ElementTree.ParseError, NotImplementedError, RuntimeError) as error:
        raise ProviderError("ce document est abîmé ou protégé par un mot de passe") from error


def _printed(content: bytes) -> str:
    """A PDF. One locked against changes is opened by `pdftotext`, when the machine has it."""
    text = pdf_text(content)
    program = shutil.which("pdftotext")
    if len(text) >= FEW_WORDS or not program:
        return text
    try:
        done = subprocess.run(
            [program, "-layout", "-", "-"], input=content, capture_output=True, timeout=PDF_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return text
    return done.stdout.decode("utf-8", "replace").strip()


READERS: dict[str, Callable[[bytes], str]] = {
    ".pdf": _printed,
    ".csv": _table,
    ".tsv": _table,
    ".docx": partial(_unpacked, _letter),
    ".xlsx": partial(_unpacked, _workbook),
    ".odt": partial(_unpacked, _open_document),
    ".ods": partial(_unpacked, _open_document),
    ".html": lambda content: page_text(_plain(content)),
    ".htm": lambda content: page_text(_plain(content)),
    ".eml": lambda content: read_mail(content, ZoneInfo("UTC")).text,
}
ACCEPTED = tuple(sorted({*READERS, *PICTURES, ".txt", ".md", ".json"}))


def words_of(paper: Paper) -> str:
    """The text of a document; empty for a picture, or for a PDF that is only the picture of a page."""
    if len(paper.content) > MOST_BYTES:
        raise ProviderError(f"« {paper.name} » est trop lourd : {MOST_BYTES // 1_000_000} Mo au plus")
    if suffix(paper.name) in PICTURES:
        return ""
    text = READERS.get(suffix(paper.name), _plain)(paper.content).strip()
    return "" if paper.kind == PDF and len(text) < FEW_WORDS else text
