"""What a mail says: its text, and the bookings some senders write in it for programs (schema.org)."""

from __future__ import annotations

import email
import email.policy
import json
import re
from collections.abc import Iterator
from email.message import EmailMessage
from html import unescape
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo

from kit.bookings import kind_of, read_bookings
from kit.shapes import OpenedLetter

BLOCKS = frozenset("p div br tr li h1 h2 h3 h4 table section article ul ol dt dd blockquote hr center".split())
HIDDEN = frozenset(("script", "style", "head", "title", "noscript"))
ALONE = frozenset("meta link img br hr input source area base col embed param track wbr".split())
INVISIBLE = re.compile("[\u00ad\u034f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
JSON_LD = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)
WRAPPED = re.compile(r"^\s*(?:<!--|<!\[CDATA\[)|(?:-->|\]\]>)\s*$")
VALUES = ("content", "datetime", "href", "src")  # where a tag holds a value, before its text
Item = dict[str, Any]


class _Text(HTMLParser):
    """The words of a page, one line for each block."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.words: list[str] = []
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """A block starts a line; what is hidden is skipped."""
        self._hidden = 0 if tag == "body" else self._hidden + (tag in HIDDEN)  # some never close their head
        self.words.append("\n" if tag in BLOCKS else " | " if tag == "td" else "")

    def handle_endtag(self, tag: str) -> None:
        """A block ends its line."""
        self._hidden = max(self._hidden - (tag in HIDDEN), 0)
        self.words.append("\n" if tag in BLOCKS else "")

    def handle_data(self, data: str) -> None:
        """A piece of text."""
        if not self._hidden:
            self.words.append(data)


class _Scopes(HTMLParser):
    """The things written in the tags themselves (`itemscope`, `itemprop`), each as JSON-LD would say it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[Item] = []
        self._open: list[tuple[str, Item | None, Item | None, str, list[str]]] = []  # tag, its thing, owner, name, text

    def _owner(self) -> Item | None:
        return next((thing for _, thing, *_ in reversed(self._open) if thing is not None), None)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """A thing, a value of the one around it, or nothing of interest."""
        given, owner, thing, waits = dict(attrs), self._owner(), None, ""
        name = given.get("itemprop") or ""
        if "itemscope" in given:
            thing = {"@type": given.get("itemtype") or ""}
            if name and owner is not None:
                owner.setdefault(name, thing)
            else:
                self.items.append(thing)
        elif name and owner is not None:
            value = next((given[key] for key in VALUES if given.get(key) is not None), None)
            if value is None:
                waits = name
            else:
                owner.setdefault(name, value)
        if tag not in ALONE:
            self._open.append((tag, thing, owner, waits, []))

    def handle_data(self, data: str) -> None:
        """The text of the values still open."""
        for *_, waits, text in self._open:
            if waits:
                text.append(data)

    def handle_endtag(self, tag: str) -> None:
        """Close the tag, and those inside it that nobody closed."""
        if not any(item[0] == tag for item in self._open):
            return
        while self._open:
            name, _, owner, waits, text = self._open.pop()
            if waits and owner is not None:
                owner.setdefault(waits, " ".join("".join(text).split()))
            if name == tag:
                return


def _bookings(data: Any) -> Iterator[Item]:
    """The bookings of a tree, wherever they are in it."""
    if isinstance(data, list):
        for item in data:
            yield from _bookings(item)
    elif isinstance(data, dict):
        if kind_of(data).endswith("Reservation"):
            yield data
        else:
            yield from _bookings([data.get("@graph"), data.get("subReservation")])


def _written_apart(page: str) -> Iterator[Any]:
    """What the scripts of a page say; one that is not JSON says nothing."""
    for block in JSON_LD.findall(page):
        bare = WRAPPED.sub("", block.strip())
        for text in (bare, unescape(bare)):
            try:
                yield json.loads(text)
                break
            except ValueError:
                continue


def _lines(text: str) -> str:
    clean = INVISIBLE.sub("", text).replace("\u00a0", " ").replace("\u202f", " ")
    lines = (" ".join(line.split()).strip("| ") for line in clean.splitlines())
    return "\n".join(line for line in lines if line)


def page_text(page: str) -> str:
    """The words of a web page, without what it hides."""
    words = _Text()
    words.feed(page)
    words.close()
    return _lines("".join(words.words))


def _content(message: EmailMessage, kind: str) -> str:
    part = message.get_body((kind,))
    try:
        return str(part.get_content()) if part else ""
    except (LookupError, ValueError):  # a charset Python does not know
        return ""


def read_mail(raw: bytes, zone: ZoneInfo) -> OpenedLetter:
    """Read a whole mail, in the person's zone. Many senders leave its plain text almost empty: the longer wins."""
    message = email.message_from_bytes(raw, policy=email.policy.default)
    page, plain = _content(message, "html"), _content(message, "plain")
    scopes = _Scopes()
    scopes.feed(page)
    scopes.close()
    found = read_bookings(_bookings([*_written_apart(page), *scopes.items]), zone)
    return OpenedLetter(max(page_text(page), _lines(plain), key=len), tuple(found))
