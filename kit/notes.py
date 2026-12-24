"""What the services of notes share: Markdown as the page shows it, the newest notes kept, and which ones are hidden."""

from __future__ import annotations

import heapq
import html
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from kit.contract import Context
from kit.shapes import CheckItem, Note, NoteLink, NotesData
from kit.wording import counted

NOTES_KEPT = 300  # the page holds them all, to search without waiting
TEXT_CHARS = 20_000
LINKS_KEPT = 10
PASSWORD_CHARS, PASSWORD_KINDS = 8, 3

FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---(?:\n|\Z)", re.DOTALL)
PINNED = re.compile(r"^pinned:\s*(true|yes)\s*$", re.MULTILINE | re.IGNORECASE)
COMMENTS = re.compile(r"%%.*?%%|<!--.*?-->", re.DOTALL)
FENCE = re.compile(r"^\s*(```|~~~)")
BOX = re.compile(r"^\s*(?:[-*+]|\d+\.) \[(?P<mark>[ xX])\]\s+(?P<text>.+)$")
ROW = re.compile(r"^\s*\|(?P<cells>.+)\|\s*$")
ROW_RULE = re.compile(r"^\s*\|(\s*:?-+:?\s*\|)+\s*$")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
QUOTE = re.compile(r"^\s*(?:>\s?)+(?:\[![\w-]+\][+-]?\s*)?")
HEADING = re.compile(r"^\s*#{1,6}\s+")
BULLET = re.compile(r"^(\s*)[-*+]\s+")
PICTURE = re.compile(r"!\[[^\]]*\]\([^)]*\)|!\[\[[^\]]*\]\]")
LINK = re.compile(r"\[(?P<label>[^\]]+)\]\((?P<url>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
WIKI_LINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]")
PLAIN_ADDRESS = re.compile(r"<(https?://[^>\s]+)>")
TAG = re.compile(r"</?[a-zA-Z][^>]*>")
STYLE = re.compile(r"(\*\*\*|\*\*|__|~~|==|`)(?=\S)(.+?)(?<=\S)\1")
SLANTED = re.compile(r"(?<![\w*])\*(?=[^\s*])([^*]+?)(?<=\S)\*(?![\w*])")
ESCAPED = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~=])")
ASIDE = 0xE000  # a mark written as itself waits among the private characters while the others are read
WAITING = re.compile("[\ue000-\ue07f]")

# A note whose title or text says that it holds a code. Hiding one for nothing costs a touch.
SECRET_TITLE = re.compile(
    r"mots? de passe|\bmdp\b|\bpassword|\bcodes?\b(?! (de la route|postal|promo))|(?-i:\bPIN\b)|\biban\b|\brib\b|"
    r"wi-?fi|\blogin\b|identifiants?|carte (bancaire|bleue)|\bcb\b|s[ée]curit[ée] sociale|num[ée]ro fiscal",
    re.IGNORECASE,
)
SECRET_TEXT = re.compile(
    r"mots? de passe|\bmdp\b|(password|passphrase|pwd|token|secret|login|identifiant|api[_ -]?key|cl[ée] api)\s*[:=]|"
    r"(?-i:\bPIN\b)|\b(pin|cvv|cvc)\b[^\n]{0,10}\d{3}|\biban\b|\bcodes?\b[^\n]{0,20}\d{3}|digicode",
    re.IGNORECASE,
)
CODE_ALONE = re.compile(r"\d(?: ?\d){3,12}")
PHONE_NUMBER = re.compile(r"0[1-9]\d{8}")
KNOWN_KEY = re.compile(r"\b(sk-[\w-]{16,}|gh[pousr]_\w{20,}|AIza[\w-]{30,}|xox[abp]-[\w-]{10,}|ntn_\w{20,})")
# Tax number (13 digits), social security number (15 digits).
LONG_NUMBER = re.compile(r"(?<!\d)[0-3]\d{12}(?!\d)|(?<!\d)[12](?: ?\d){14}(?!\d)")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b")
CARD_NUMBER = re.compile(r"(?<!\d)\d(?:[ -]?\d){14,15}(?!\d)")
LAST_WORD = re.compile(r"(?:^|[:=]\s*)(\S+)\s*$", re.MULTILINE)
KINDS = tuple(re.compile(kind) for kind in (r"[a-zà-ÿ]", r"[A-ZÀ-Ý]", r"\d", r"[^\wà-ÿÀ-Ý]|_"))


@dataclass(slots=True)
class Body:
    """What a note holds, without the marks of its language."""

    text: str = ""
    items: list[CheckItem] = field(default_factory=list)
    links: list[NoteLink] = field(default_factory=list)
    pinned: bool = False


def _bare(text: str) -> str:
    """The marks that were put aside, back in their place."""
    return WAITING.sub(lambda match: chr(ord(match[0]) - ASIDE), text)


def _plain(line: str, links: list[NoteLink]) -> str:
    """One line without its marks; the links that have a name are kept apart, under it."""

    def named(match: re.Match[str]) -> str:
        label, url = match["label"], _bare(match["url"])
        if url.startswith(("https://", "http://")) and url != label:
            links.append(NoteLink(_bare(STYLE.sub(r"\2", label)), url))
        return label

    line = ESCAPED.sub(lambda match: chr(ASIDE + ord(match[1])), line)
    line = WIKI_LINK.sub(r"\1", LINK.sub(named, PICTURE.sub("", line)))
    line = TAG.sub("", PLAIN_ADDRESS.sub(r"\1", line))
    line = SLANTED.sub(r"\1", STYLE.sub(r"\2", STYLE.sub(r"\2", line)))
    if row := ROW.match(line):
        line = " · ".join(cell.strip() for cell in row["cells"].split("|"))
    return _bare(html.unescape(line)).rstrip()


def from_markdown(source: str) -> Body:
    """The text, the boxes to tick and the links of a note written in Markdown."""
    source = source.replace("\r\n", "\n").removeprefix("\ufeff")
    header = FRONT_MATTER.match(source)
    body = Body(pinned=bool(header and PINNED.search(header[1])))
    lines, in_code = [], False
    for line in COMMENTS.sub("", source[header.end() :] if header else source).split("\n"):
        if FENCE.match(line):
            in_code = not in_code
        elif in_code:
            lines.append(line.rstrip())
        elif box := BOX.match(line):
            body.items.append(CheckItem(_plain(box["text"], body.links), box["mark"] != " "))
        elif not (RULE.match(line) or ROW_RULE.match(line)):
            bare = HEADING.sub("", QUOTE.sub("", line))
            lines.append(_plain(BULLET.sub(r"\1• ", bare), body.links))
    body.text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:TEXT_CHARS]
    body.links = body.links[:LINKS_KEPT]
    return body


def without_title(text: str, title: str) -> str:
    """The text under its first line, when that line is the title said again."""
    first, _, rest = text.partition("\n")
    return rest.lstrip("\n") if first.strip() == title.strip() else text


def _is_card(digits: str) -> bool:
    """The check digit of the numbers of payment cards (Luhn)."""
    doubled = (int(digit) * (1 + rank % 2) for rank, digit in enumerate(reversed(digits)))
    return sum(sum(divmod(value, 10)) for value in doubled) % 10 == 0


def _looks_like_password(word: str) -> bool:
    """A word alone at the end of its line that mixes three kinds of characters, and is no address."""
    is_address = "/" in word or "@" in word or word.lower().startswith("www.")
    if len(word) < PASSWORD_CHARS or is_address:
        return False
    return sum(bool(kind.search(word)) for kind in KINDS) >= PASSWORD_KINDS


def is_secret(title: str, text: str) -> bool:
    """Whether a note seems to hold a code: the page then waits for a touch, and no AI ever reads it."""
    words = (SECRET_TITLE.search(title), *(rule.search(text) for rule in (SECRET_TEXT, KNOWN_KEY, LONG_NUMBER, IBAN)))
    if any(words):
        return True
    alone = text.strip()
    if CODE_ALONE.fullmatch(alone) and not PHONE_NUMBER.fullmatch(alone.replace(" ", "")):
        return True
    cards = (re.sub(r"\D", "", found) for found in CARD_NUMBER.findall(text))
    return any(map(_is_card, cards)) or any(map(_looks_like_password, LAST_WORD.findall(text)))


def moment(seconds: float) -> str:
    """A number of seconds since 1970, in the one form all the services share."""
    return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="seconds")


def notes_data(context: Context, found: Iterable[Note], *, writable: bool = False) -> NotesData:
    """The pinned notes and those changed last, each known by its service and hidden when it holds a code."""
    ignored = {line.strip().strip("/").lower() for line in context.text("excluded").splitlines()} - {""}
    wanted = (note for note in found if note.folder.partition("/")[0].lower() not in ignored)
    kept = heapq.nlargest(NOTES_KEPT + 1, wanted, key=lambda note: (note.pinned, note.modified))
    notes = [
        replace(
            note,
            id=f"{context.connection}.{note.id}",
            source=context.name,
            secret=is_secret(note.title, "\n".join([note.text, *(item.text for item in note.items)])),
        )
        for note in kept[:NOTES_KEPT]
    ]
    return NotesData(notes, writable, len(kept) <= NOTES_KEPT)


def described(data: NotesData) -> str:
    """What a trial answers."""
    if not data.notes:
        return "L'accès fonctionne, mais aucune note n'a été trouvée."
    found = counted(len(data.notes), "note", "notes")
    return f"{found}." if data.is_complete else f"Les {found} les plus récentes."
