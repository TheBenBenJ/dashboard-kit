"""What is attached to a mail, read in its structure (RFC 3501, BODYSTRUCTURE) without downloading the mail."""

from __future__ import annotations

import base64
import binascii
import quopri
import re
import urllib.parse
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from kit.contract import ProviderError
from kit.filing import Fetched, FilingMailbox, batches, read_fetch
from kit.mailbox import imap_day, plain

TYPE, SUBTYPE, PARAMETERS, IDENT, _, ENCODING, SIZE = range(7)  # the first fields of a part
INNER = 8  # where a forwarded mail holds its own structure
MAILS = ("message/rfc822", "message/global")
SPACES = b" \r\n"
LITERAL = re.compile(rb"\{\d+\}\s*$")
HEADERS = re.compile(rb"BODY\[HEADER[^\]]*\] \{\d+\}$")
FOLDER = re.compile(rb'\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)$')
ASIDE = re.compile(rb"\\(?:Trash|Junk|Sent|Drafts|Noselect|NonExistent)\b", re.I)
# For the servers that do not say what their folders are for.
ASIDE_NAME = re.compile(
    r"(?:^|[./])(?:trash|corbeille|deleted|junk|spam|ind&AOk-sir|sent|envoy|drafts|brouillons)", re.I
)
Node = Any  # a text, None, or a list of them: what a structure is made of


@dataclass(frozen=True, slots=True)
class Part:
    """One file of a mail. `is_shown`: a picture of its text, that nobody attached; `size` is an estimate."""

    number: str
    name: str
    size: int
    encoding: str
    is_shown: bool


def _tokens(text: bytes) -> Iterator[str | None | tuple[str]]:
    """The pieces of an answer: brackets, None for NIL, and the others in a tuple of one."""
    place, end = 0, len(text)
    while place < end:
        start, letter = place, text[place : place + 1]
        if letter in (b"(", b")"):
            place += 1
            yield letter.decode()
        elif letter == b'"':
            place += 1
            while place < end and text[place : place + 1] != b'"':
                place += 2 if text[place : place + 1] == b"\\" else 1
            yield (re.sub(rb"\\(.)", rb"\1", text[start + 1 : place]).decode("utf-8", "replace"),)
            place += 1
        elif letter in SPACES:
            place += 1
        else:
            while place < end and text[place : place + 1] not in b'() "\r\n':
                place += 1
            word = text[start:place].decode("utf-8", "replace")
            yield None if word.upper() == "NIL" else (word,)


def read_answer(pieces: list[Any]) -> Node:
    """The nested lists of one answer of `imaplib`: bytes, and a pair for each text sent with its length."""
    stack: list[list[Node]] = [[]]
    for piece in pieces:
        head, literal = piece if isinstance(piece, tuple) else (piece, None)
        for token in _tokens(LITERAL.sub(b"", head) if literal is not None else head):
            if token == "(":
                stack.append([])
            elif token == ")":
                if len(stack) > 1:
                    done = stack.pop()
                    stack[-1].append(done)
            else:
                stack[-1].append(token[0] if isinstance(token, tuple) else token)
        if literal is not None:
            stack[-1].append(literal.decode("utf-8", "replace"))
    return stack[0]


def _low(value: Node) -> str:
    return value.lower() if isinstance(value, str) else ""


def _at(body: list[Node], rank: int) -> Node:
    return body[rank] if len(body) > rank else None


def _pairs(values: Node) -> dict[str, str]:
    """A list of names and values, as a dictionary."""
    flat = values if isinstance(values, list) else []
    return {_low(key): value for key, value in zip(flat[::2], flat[1::2], strict=False) if isinstance(value, str)}


def _joined(parameters: dict[str, str], key: str) -> str:
    """A value cut in pieces or coded as RFC 2231 allows (`name*`, `name*0*`, `name*1`…), empty without one."""
    found = ((re.fullmatch(re.escape(key) + r"\*(?:(\d+)(\*?))?", name), value) for name, value in parameters.items())
    pieces = sorted((int(match[1] or 0), match[1] is None or match[2] == "*", value) for match, value in found if match)
    charset, content = "utf-8", b""
    for rank, (_, is_coded, value) in enumerate(pieces):
        text = value
        if is_coded and rank == 0 and value.count("'") >= 2:
            charset, _, text = value.split("'", 2)
        content += urllib.parse.unquote_to_bytes(text) if is_coded else text.encode()
    try:
        return content.decode(charset or "utf-8", "replace")
    except LookupError:  # a charset Python does not know
        return content.decode("utf-8", "replace")


def _name(disposition: dict[str, str], parameters: dict[str, str]) -> str:
    """The name of a file, without any folder; empty for a part that is not one."""
    for held, key in ((disposition, "filename"), (parameters, "name")):
        name = _joined(held, key) or held.get(key, "")
        if "=?" in name:
            name = plain(name)
        if name.strip():
            return name.replace("\\", "/").rpartition("/")[2].strip()
    return ""


def _leaf(body: list[Node], number: str, within: str) -> Part:
    # A part of text says its number of lines before what follows.
    found = _at(body, SIZE + (3 if _low(body[TYPE]) == "text" else 2))
    disposition = found if isinstance(found, list) else []
    encoding, size = _low(_at(body, ENCODING)), str(_at(body, SIZE) or "")
    sent = int(size) if size.isdecimal() else 0
    return Part(
        number=number,
        name=_name(_pairs(_at(disposition, 1)), _pairs(_at(body, PARAMETERS))),
        size=sent * 3 // 4 if encoding == "base64" else sent,
        encoding=encoding,
        is_shown=_low(_at(disposition, 0)) != "attachment" and bool(_at(body, IDENT)) and within == "related",
    )


def parts(body: Node, number: str = "", within: str = "") -> Iterator[Part]:
    """The files of a structure, those of a forwarded mail included. `within`: the kind of the group that holds them."""
    if not isinstance(body, list) or not body:
        return
    if isinstance(body[0], list):
        count = next((rank for rank, item in enumerate(body) if not isinstance(item, list)), len(body))
        for rank, item in enumerate(body[:count], 1):
            yield from parts(item, f"{number}.{rank}" if number else str(rank), _low(_at(body, count)))
        return
    inner = _at(body, INNER)
    if f"{_low(body[TYPE])}/{_low(_at(body, SUBTYPE))}" in MAILS and isinstance(inner, list) and inner:
        yield from parts(inner, (number or "1") + ("" if isinstance(inner[0], list) else ".1"))
        return
    leaf = _leaf(body, number or "1", within)
    if leaf.name:
        yield leaf


def decoded(content: bytes, encoding: str) -> bytes:
    """The content of a file as it was before it was sent; empty when it cannot be read."""
    if encoding == "base64":
        letters = re.sub(rb"[^A-Za-z0-9+/]", b"", content)
        try:
            return base64.b64decode(letters + b"=" * (-len(letters) % 4))
        except binascii.Error:
            return b""
    return quopri.decodestring(content) if encoding == "quoted-printable" else content


@dataclass(frozen=True, slots=True)
class Attached:
    """One mail that holds files: where it is, its headers and these files."""

    folder: str
    stamp: str
    uid: str
    headers: bytes
    files: tuple[Part, ...]


def _messages(answer: list[Any]) -> Iterator[list[Any]]:
    """The pieces of an answer, mail by mail: each starts with its rank."""
    pieces: list[Any] = []
    for piece in answer:
        if pieces and re.match(rb"\d+ \(", piece[0] if isinstance(piece, tuple) else piece or b""):
            yield pieces
            pieces = []
        pieces.append(piece)
    if pieces:
        yield pieces


class WholeMailbox(FilingMailbox):
    """Finds the files attached to the mails received: in every folder but the bin, the junk and the sent mails."""

    def folders(self) -> list[str]:
        """The folders to look into. One that holds them all, as Gmail has, is enough."""
        _, lines = self._connection.list()
        found = [match for line in lines or [] if isinstance(line, bytes) and (match := FOLDER.match(line))]
        everything = [match["name"].decode() for match in found if b"\\All" in match["flags"]]
        if everything:
            return everything[:1]
        names = [(match["name"].decode("ascii", "replace"), match["flags"]) for match in found]
        return [name for name, flags in names if not ASIDE.search(flags) and not ASIDE_NAME.search(name.strip('"'))]

    def _received(self, since: date, wanted: str) -> Iterator[tuple[str, str, list[Any]]]:
        """What a command asks of the mails received since a day: their folder, its stamp and the answer."""
        for folder in self.folders():
            if not self._opens(folder):
                continue
            stamp, numbers = self._stamp(), self._answer("SEARCH", f"(UNDELETED SINCE {imap_day(since)})")
            for some in batches((numbers[0] or b"").decode().split() if numbers else []):
                yield folder, stamp, self._answer("FETCH", some, f"(UID {wanted})")

    def received(self, since: date, part: str) -> Iterator[tuple[str, str, Fetched]]:
        """The mails received since a day, each with its folder and the stamp of it."""
        for folder, stamp, answer in self._received(since, f"FLAGS {part}"):
            for item in read_fetch(answer):
                yield folder, stamp, item

    def attached(self, since: date, part: str) -> Iterator[Attached]:
        """The mails received since a day that hold files."""
        for folder, stamp, answer in self._received(since, f"BODYSTRUCTURE {part}"):
            for pieces in _messages(answer):
                found = _read(folder, stamp, pieces)
                if found and found.files:
                    yield found

    def content(self, place: tuple[str, str, str], number: str = "", encoding: str = "") -> bytes:
        """A mail, or one of its files, as it was before it was sent; `place`: its folder, its stamp, its number."""
        folder, stamp, uid = place
        if not self._opens(folder) or self._stamp() != stamp:
            raise ProviderError("la boîte a changé entre-temps : le prochain passage reprendra")
        answer = self._answer("FETCH", uid, f"(BODY.PEEK[{number}])")
        sent = next((piece[1] for piece in answer if isinstance(piece, tuple)), b"")
        return decoded(sent, encoding)


def _read(folder: str, stamp: str, pieces: list[Any]) -> Attached | None:
    read = read_answer(pieces)
    items = read[1] if len(read) > 1 and isinstance(read[1], list) else []
    if "UID" not in items or "BODYSTRUCTURE" not in items:
        return None
    headers = next((item[1] for item in pieces if isinstance(item, tuple) and HEADERS.search(item[0])), b"")
    structure = items[items.index("BODYSTRUCTURE") + 1]
    return Attached(folder, stamp, str(items[items.index("UID") + 1]), headers, tuple(parts(structure)))
