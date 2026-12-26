#!/usr/bin/env python3
"""Learn: a dozen short illustrated cards a day, to replace scrolling social networks.

Without AI: everything comes from public, dated sources.

- Wikipedia: picture of the day (Wikimedia Commons, French caption), "on this day", "Did you know?" anecdotes with the
  linked article's thumbnail, the day's "Lumière sur" article;
- Wiktionary: word of the day, its nature, its pronunciation and its first definition;
- CNRS Le Journal: the last three articles (science), with their image;
- NASA: the astronomy picture of the day (text in English).
Writes savoir.json; started by refresh.py once a day.

The card keys (`domaine`, `titre`, `texte`, `contenu`, `suite`...) and the printed line (shown by the refresh journal)
are a French contract and are not renamed.
"""

from __future__ import annotations

import datetime
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.incident_log import report_incident  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import store_path  # noqa: E402

USER_AGENT = f"DashboardPerso/1.0 ({owner().contact_url}; personal dashboard) Python-urllib"
HEADERS = {"User-Agent": USER_AGENT, "Api-User-Agent": USER_AGENT, "Accept": "application/json"}
WP = "https://fr.wikipedia.org"
POLITE_PAUSE_SECONDS = 0.6
RATE_LIMIT_TRIES = 3
MAX_RATE_LIMIT_PAUSE_SECONDS = 65
CARD_TEXT_LENGTH = 280
FIRST_SENTENCE_MAX_LENGTH = 360
ARTICLE_EXTRACT_LENGTH = 3000
SPOTLIGHT_EXTRACT_LENGTH = 3600
MAX_ARTICLE_PARAGRAPHS = 12
MAX_CNRS_PARAGRAPHS = 9
MAX_CNRS_LENGTH = 3200
MIN_CNRS_PARAGRAPH = 60
WORDS_PER_MINUTE = 180
MAX_CARDS = 14
ON_THIS_DAY_CARDS = 3
DID_YOU_KNOW_CARDS = 6
CNRS_ARTICLES = 3
DEFAULT_FETCH_TIMEOUT_SECONDS = 25
RATE_LIMIT_MIN_PAUSE_SECONDS = 5  # a 429 answer waits at least this many seconds per attempt
HTTP_RATE_LIMITED = 429
SENTENCES_PER_PARAGRAPH = 3
SEGMENT_MAX_CHARS = 80000  # the part of a CNRS page searched for the article's paragraphs
SHORT_LINE_MAX_CHARS = 40  # a line this short is a list item or a table leftover, not a paragraph
SENTENCE_FILL_RATIO = 0.6  # a cut remainder is kept only while less than this share of the limit is used
MIN_REST_PARAGRAPH_CHARS = 80  # a cut remainder shorter than this is dropped
SHUFFLE_SEED_STRIDE = 7  # seeds the shuffle from the day, so every run of a day shows the same order
SPOTLIGHT_JOIN_MAX_CHARS = 160  # the summary is appended only to a first sentence shorter than this
ERROR_TEXT_MAX_CHARS = 160  # error text kept in a log line
CUT_SENTENCE_CHARS = 340  # an oversized first sentence is cut to this length at a word boundary
MAX_TITLE_CHARS = 120
TITLE_CUT_CHARS = 110  # room left for the ellipsis when a title is cut
# What reading a source can raise: the network (HTTP errors included), a bad answer, a malformed feed.
FETCH_ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, ET.ParseError)
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
# Seconds of waiting granted in all to the sites that rate-limit (429), to end well before refresh.py's 120 s.
RATE_LIMIT_WAIT = {"remaining": 75.0}
# A sentence end: full stop (or ! ? …), optional closing quote, then a capital; not after an initial or an abbreviation
# ("Charles E. Britton", "av. J.-C.").
SENTENCE_END = re.compile(r"[.!?…]+[»”\")]*\s+(?=[«“\"(]?\s?[A-ZÀ-ÖØ-Þ])")
ABBREVIATION = re.compile(
    r"(?:^|[\s(])(?:[A-ZÀ-Ö]|M|MM|Mgr|St|Ste|av|apr|env|cf|p|pp|t|vol|no|éd|coll|chap|fig|art)\.$"
)
ARTICLE_END = re.compile(
    r"(?:notes?|r[ée]f[ée]rences?|sources?|bibliographie|voir aussi|liens? externes?|articles? connexes?|annexes?"
    r"|webographie)\b",
    re.I,
)


def say(text: str) -> None:
    """Print the collector's summary line (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def fetch(url: str, timeout: int = DEFAULT_FETCH_TIMEOUT_SECONDS) -> str:
    """One polite request: a short pause between calls; if the site rate-limits (429), wait what it asks for
    (Retry-After, else 5 then 10 s) and retry, twice at most, while the shared waiting budget allows it.

    A single try at 4 s was not enough: "Lumière sur", the word of the day and an article fell to 429, and a
    card's reader was shorter than the card.
    """
    time.sleep(POLITE_PAUSE_SECONDS)
    for attempt in range(RATE_LIMIT_TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            if error.code != HTTP_RATE_LIMITED or attempt == RATE_LIMIT_TRIES - 1:
                raise
            try:
                raw_retry = error.headers.get("Retry-After") if error.headers else None
                pause = float(raw_retry or 0)
            except ValueError:
                pause = 0
            pause = min(max(pause, RATE_LIMIT_MIN_PAUSE_SECONDS * (attempt + 1)), MAX_RATE_LIMIT_PAUSE_SECONDS)
            if pause > RATE_LIMIT_WAIT["remaining"]:
                raise
            RATE_LIMIT_WAIT["remaining"] -= pause
            time.sleep(pause)
    raise RuntimeError(f"no answer from {url}")  # unreachable: the last try returns or raises


def plain_text(fragment: str | None) -> str:
    """Text of an HTML fragment: inline tags vanish without leaving a space, blocks leave one."""
    f = re.sub(r"<(?:br|/p|/li|/div|/h\d|/figure|/figcaption|/td|/th|/dd|/blockquote)[^>]*>", " ", fragment or "")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", f))).strip()
    text = re.sub(r"\s+([,.;:!?)])", r"\1", text).replace("( ", "(")
    return text[:1].upper() + text[1:] if text else text


def parse_page(site: str, page: str, prop: str = "text") -> Any:
    """One page of a MediaWiki site through its parse API (RuntimeError with the API's error code)."""
    params = {"action": "parse", "page": page, "prop": prop, "redirects": "1", "format": "json", "formatversion": "2"}
    answer = json.loads(fetch(f"https://{site}/w/api.php?" + urllib.parse.urlencode(params)))
    if "error" in answer:
        raise RuntimeError(answer["error"].get("code", "erreur"))
    return answer["parse"].get(prop) or ""


@dataclass(slots=True)
class WikipediaSummary:
    """Title, text (empty when unknown), thumbnail and link of a Wikipedia article."""

    title: str
    text: str
    image: str | None
    link: str


def wikipedia_summary(title: str) -> WikipediaSummary:
    """Title, text, image and link of an article, from the REST summary."""
    summary = json.loads(fetch(f"{WP}/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}"))
    return WikipediaSummary(
        title=(summary.get("titles") or {}).get("normalized") or summary.get("title"),
        text=summary.get("extract") or "",
        image=(summary.get("thumbnail") or {}).get("source"),
        link=((summary.get("content_urls") or {}).get("desktop") or {}).get("page")
        or f"{WP}/wiki/{urllib.parse.quote(title)}",
    )


def reading_time(text: str | None) -> str:
    """Estimate the reading time of a text as `N min` (at least one)."""
    return f"{max(1, round(len((text or '').split()) / WORDS_PER_MINUTE))} min"


def split_sentences(text: str | None) -> list[str]:
    """The sentences of a text, in order."""
    text, found, start = (text or "").strip(), [], 0
    for match in SENTENCE_END.finditer(text):
        piece = text[start : match.end()].strip()
        if not ABBREVIATION.search(piece):
            found.append(piece)
            start = match.end()
    if text[start:].strip():
        found.append(text[start:].strip())
    return found


def whole_sentences(text: str | None, limit: int) -> str:
    """The first whole sentences of `text` that fit in `limit` characters (nothing if the first is already too long)."""
    out = ""
    for sentence in split_sentences(text):
        if len(out) + len(sentence) + (1 if out else 0) > limit:
            break
        out = f"{out} {sentence}" if out else sentence
    return out


def teaser(text: str | None, limit: int = CARD_TEXT_LENGTH) -> str:
    """A card's text: the first whole sentence, then the next ones while they fit in `limit` characters.

    The card cut at 5 lines in the middle of a word ; the long text is in the reader.
    """
    sentences = split_sentences(text)
    if not sentences:
        return ""
    out = whole_sentences(text, limit) or sentences[0]
    if len(out) > FIRST_SENTENCE_MAX_LENGTH:  # an oversized first sentence: cut at the last word
        out = out[:CUT_SENTENCE_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:(«") + "…"
    return out


def _article_text(title: str) -> str | None:
    """The plain text of a Wikipedia article (TextExtracts), None when the request fails."""
    params = {
        "action": "query",
        "prop": "extracts",
        "explaintext": "1",
        "exsectionformat": "wiki",
        "titles": title,
        "redirects": "1",
        "format": "json",
        "formatversion": "2",
    }
    try:
        answer = json.loads(fetch(f"{WP}/w/api.php?" + urllib.parse.urlencode(params)))
        return answer["query"]["pages"][0].get("extract") or ""
    except FETCH_ERRORS as error:
        report_incident("savoir", "Wikipedia extract", error)
        return None


class _ExtractReader:
    """Builds an article's paragraphs line by line: short items of a list announced by ":" join their sentence."""

    def __init__(self, limit: int) -> None:
        self.limit, self.total, self.in_list = limit, 0, False
        self.paragraphs: list[str] = []

    def finish(self, more: bool) -> tuple[list[str], bool]:
        """Close a list in progress; a cut reading does not end on ":" (Nostra ætate): the sentence that
        announced the rest goes with it."""
        if self.in_list:
            self.paragraphs[-1] += "."
        while more and self.paragraphs and self.paragraphs[-1].endswith(":"):
            kept = split_sentences(self.paragraphs[-1])[:-1]
            self.paragraphs[-1:] = [" ".join(kept)] if kept else []
        return self.paragraphs, more

    def feed(self, line: str) -> tuple[list[str], bool] | None:
        """Take one line; the result of finish() when the reading stops there, else None."""
        line = re.sub(r"\s*\(lire en ligne[^)]*\)", "", re.sub(r"\s+", " ", line)).strip()
        if not line or line.startswith("Portail "):
            return None
        section = re.fullmatch(r"=+\s*(.*?)\s*=+", line)
        short = (
            not section
            and not line.endswith(":")
            and (len(line) <= SHORT_LINE_MAX_CHARS or re.fullmatch(r"[^.!?]{0,60}", line))
        )
        if short and self.paragraphs and (self.in_list or self.paragraphs[-1].endswith(":")):
            if self.total + len(line) > self.limit:  # the short items of a list announced by ":" join their sentence
                return self.finish(True)
            self.paragraphs[-1] = (
                self.paragraphs[-1].rstrip(" ;,.") + (" ; " if self.in_list else " ") + line.rstrip(" ;,.")
            )
            self.total, self.in_list = self.total + len(line) + len(" ; "), True
            return None
        if self.in_list:
            self.paragraphs[-1] += "."
            self.in_list = False
        if section:
            return self.finish(False) if ARTICLE_END.match(section.group(1)) else None  # a heading is no paragraph
        if short:
            return None  # leftover of a table or infobox
        if self.total + len(line) > self.limit or len(self.paragraphs) >= MAX_ARTICLE_PARAGRAPHS:
            rest = (
                whole_sentences(line, self.limit - self.total) if self.total < self.limit * SENTENCE_FILL_RATIO else ""
            )
            if len(rest) > MIN_REST_PARAGRAPH_CHARS:
                self.paragraphs.append(rest)
            return self.finish(True)
        self.paragraphs.append(line)
        self.total += len(line)
        return None


def wikipedia_extract(title: str, limit: int = ARTICLE_EXTRACT_LENGTH) -> tuple[list[str], bool]:
    """The start of the Wikipedia article (TextExtracts, no markup), in whole paragraphs, to read in the page without
    going to the site; returns (paragraphs, more), more = the article goes on beyond.

    The article is asked for whole: the API caps exchars at 1,200 characters and then cuts mid-sentence with "..." (the
    reader ended on "En 1939,..."). We stop ourselves at the end of a paragraph, or else of a sentence, and before the
    notes, the bibliography, the links and the portals.
    """
    text = _article_text(title)
    if text is None:
        return [], False
    reader = _ExtractReader(limit)
    for line in text.split("\n"):
        result = reader.feed(line)
        if result is not None:
            return result
    return reader.finish(False)


def paragraphs_of(text: str | None, per: int = SENTENCES_PER_PARAGRAPH) -> list[str]:
    """A long text in paragraphs of a few sentences."""
    sentences = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [" ".join(sentences[i : i + per]) for i in range(0, len(sentences), per) if sentences[i : i + per]]


def cnrs_body(url: str) -> tuple[list[str], bool]:
    """The text of a CNRS Le Journal article: the paragraphs of the "texte-colle" container; returns (paragraphs, more)
    like wikipedia_extract."""
    try:
        page = fetch(url)
    except FETCH_ERRORS:
        return [], False
    start = page.find("texte-colle")
    if start < 0:
        return [], False
    segment = page[start : start + SEGMENT_MAX_CHARS]
    out: list[str] = []
    for match in re.finditer(r"<p[^>]*>(.*?)</p>", segment, re.S):
        text = plain_text(match.group(1))
        if re.search(r"enqu[êe]te|Se connecter|S'inscrire|Mots-cl|Partager|lire aussi|Sélectionnez vos mots", text):
            continue
        if len(text) > MIN_CNRS_PARAGRAPH:
            if len(out) >= MAX_CNRS_PARAGRAPHS or sum(len(x) for x in out) > MAX_CNRS_LENGTH:
                return out, True
            out.append(text)
    return out, False


@dataclass(slots=True)
class KnowledgeCard:
    """One card of savoir.json; `extra` holds the optional keys written after the common ones (`suite`...)."""

    domain: str
    title: str
    teaser: str
    image: str | None
    link: str | None
    source: str
    content: list[str]
    reading_time: str
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of savoir.json."""
        return {
            "domaine": self.domain,
            "titre": self.title,
            "texte": self.teaser,
            "image": self.image,
            "lien": self.link,
            "source": self.source,
            "contenu": self.content,
            "duree": self.reading_time,
            **self.extra,
        }


def card(
    domain: str, title: str, text: str, image: str | None, link: str | None, source: str, **extra: Any
) -> dict[str, Any]:
    """One card of savoir.json. `contenu` (extra) is the reader's paragraphs; `suite` makes the reader offer "Lire la
    suite" rather than "Voir la source"."""
    content = [x for x in (extra.pop("contenu", None) or []) if x and x.strip()] or paragraphs_of(text)
    if not extra.get("suite"):
        extra.pop("suite", None)
    return KnowledgeCard(
        domain=domain,
        title=title.strip(),
        teaser=teaser(text),
        image=image,
        link=link,
        source=source,
        content=content,
        reading_time=reading_time(" ".join(content)),
        extra=extra,
    ).to_dict()


def _picture_card(feed: dict[str, Any]) -> list[dict[str, Any]]:
    picture = feed.get("image") or {}
    if not picture:
        return []
    description = plain_text(((picture.get("description") or {}).get("text")) or "")
    artist = plain_text(((picture.get("artist") or {}).get("text")) or "")
    sentences = split_sentences(description)
    title = (sentences[0].rstrip(".") if sentences else "") or "Image du jour"
    if len(title) > MAX_TITLE_CHARS:
        title = title[:TITLE_CUT_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:(«") + "…"
    credit = f"Photo : {artist}." if artist and artist not in description else ""
    return [
        card(
            "Image du jour",
            title,
            " ".join(sentences[1:] + [credit]).strip() or description,  # the card does not repeat its title
            (picture.get("image") or picture.get("thumbnail") or {}).get("source"),
            picture.get("file_page") or f"{WP}/wiki/{urllib.parse.quote(picture.get('title', ''))}",
            "Wikimedia Commons",
            contenu=paragraphs_of(description) + ([f"Photo : {artist}."] if artist else []),
            credit=artist or None,
        )
    ]


def _on_this_day_cards(feed: dict[str, Any], day: datetime.date) -> list[dict[str, Any]]:
    events = [e for e in feed.get("onthisday") or [] if e.get("text") and e.get("pages")]
    random.Random(day.toordinal()).shuffle(events)
    cards = []
    for event in events[:ON_THIS_DAY_CARDS]:
        page = event["pages"][0]
        title = (page.get("titles") or {}).get("normalized") or page.get("title", "")
        paragraphs, more = wikipedia_extract(title)
        if not paragraphs and page.get("extract"):  # article unreachable (429): the summary the feed already gives
            paragraphs, more = [page["extract"]], True
        cards.append(
            card(
                "Ce jour-là",
                f"{event.get('year')} · {title}",
                plain_text(event["text"]).rstrip(".") + ".",
                (page.get("thumbnail") or {}).get("source"),
                ((page.get("content_urls") or {}).get("desktop") or {}).get("page"),
                "Wikipédia",
                contenu=[f"{event.get('year')} : " + plain_text(event["text"]).rstrip(".") + "."] + paragraphs,
                annee=event.get("year"),
                suite=more,
            )
        )
    return cards


def _anecdote_target(item: str) -> tuple[str, str | None]:
    """The article an anecdote is about: its bold link, else its first link, else None."""
    item = re.sub(r"<figure\b.*?</figure>", "", item, flags=re.S)  # the anecdote's photo and its caption
    bold = re.search(r"<b>\s*(?:<a[^>]*href=\"/wiki/([^\"#]+)\"[^>]*>)?", item)
    target = urllib.parse.unquote(bold.group(1)) if bold and bold.group(1) else None
    if not target:
        link = re.search(r"href=\"/wiki/([^\"#:]+)\"", item)
        target = urllib.parse.unquote(link.group(1)) if link else None
    return item, target


def _did_you_know_cards() -> list[dict[str, Any]]:
    page = parse_page("fr.wikipedia.org", "Wikipédia:Le saviez-vous ?/Anecdotes sur l'accueil")
    cards = []
    for item in re.findall(r"<li[^>]*>(.*?)</li>", page, re.S)[:DID_YOU_KNOW_CARDS]:
        item, target = _anecdote_target(item)
        if not target:
            continue
        try:
            summary = wikipedia_summary(target)
        except FETCH_ERRORS:
            summary = WikipediaSummary(
                title=target.replace("_", " "), text="", image=None, link=f"{WP}/wiki/{urllib.parse.quote(target)}"
            )
        sentence = plain_text(item)
        paragraphs, more = wikipedia_extract(target)
        if not paragraphs and summary.text:  # unreachable article (429): at least the summary
            paragraphs, more = [summary.text], True
        cards.append(
            card(
                "Le saviez-vous ?",
                summary.title,
                sentence + ((" " + summary.text) if summary.text and len(sentence) < SPOTLIGHT_JOIN_MAX_CHARS else ""),
                summary.image,
                summary.link,
                "Wikipédia",
                contenu=[sentence] + paragraphs,
                suite=more,
            )
        )
    return cards


def _spotlight_card() -> list[dict[str, Any]]:
    page = parse_page("fr.wikipedia.org", "Wikipédia:Lumière sur")
    links = [
        urllib.parse.unquote(x)
        for x in re.findall(r"href=\"/wiki/([^\"#:]+)\"", page)
        if not re.fullmatch(r"\d{4}|[A-Za-zéû]+_\d{4}|\d{1,2}_[a-zéû]+", urllib.parse.unquote(x))
    ]
    if not links:
        return []
    summary = wikipedia_summary(links[0])
    paragraphs, more = wikipedia_extract(links[0], SPOTLIGHT_EXTRACT_LENGTH)
    return [
        card(
            "Article du jour",
            summary.title,
            summary.text,
            summary.image,
            summary.link,
            "Wikipédia",
            contenu=paragraphs,
            suite=more or not paragraphs,
        )
    ]


def wikipedia_cards(day: datetime.date, errors: list[str]) -> list[dict[str, Any]]:
    """The Wikipedia cards: picture of the day, "on this day", "Did you know?", "Lumière sur"."""
    try:
        feed = json.loads(fetch(f"{WP}/api/rest_v1/feed/featured/{day:%Y/%m/%d}"))
    except FETCH_ERRORS as error:
        errors.append(f"Wikipédia (feed) : {error}")
        feed = {}
    out = _picture_card(feed) + _on_this_day_cards(feed, day)
    try:
        out += _did_you_know_cards()
    except FETCH_ERRORS as error:
        errors.append(f"Le saviez-vous : {error}")
    try:
        out += _spotlight_card()
    except FETCH_ERRORS as error:
        errors.append(f"Lumière sur : {error}")
    return out


def word_of_the_day(day: datetime.date, errors: list[str]) -> list[dict[str, Any]]:
    """The Wiktionary word of the day (today's, else yesterday's), with nature, pronunciation, definition, example."""
    for when in (day, day - datetime.timedelta(days=1)):
        try:
            wikitext = parse_page(
                "fr.wiktionary.org", f"Modèle:Mot du jour/{when.year}/{when.month:02d}/{when.day:02d}", "wikitext"
            )
            word = re.sub(r"<noinclude>.*", "", wikitext, flags=re.S).strip()
            if not word:
                continue
            try:
                page = parse_page("fr.wiktionary.org", word)
            except RuntimeError:
                page = parse_page("fr.wiktionary.org", word.replace("’", "'"))
            ordered = re.search(r"<ol[^>]*>(.*?)</ol>", page, re.S)
            items = re.findall(r"<li[^>]*>(.*?)</li>", ordered.group(1), re.S) if ordered else []
            definition = plain_text(re.sub(r"<ul>.*?</ul>", "", items[0], flags=re.S)) if items else ""
            if not definition:
                continue
            nature = re.search(r"<h3[^>]*>(.*?)</h3>", page, re.S)
            pronunciation = re.search(r'class="API"[^>]*>([^<]+)<', page)
            example = re.search(r'<span class="example">(.*?)</span>', page, re.S)
            subtitle = " · ".join(
                x
                for x in (
                    plain_text(nature.group(1)) if nature else "",
                    pronunciation.group(1).strip() if pronunciation else "",
                )
                if x
            )
            return [
                card(
                    "Mot du jour",
                    word,
                    (subtitle + " — " if subtitle else "")
                    + definition
                    + ((" Exemple : " + plain_text(example.group(1))) if example else ""),
                    None,
                    f"https://fr.wiktionary.org/wiki/{urllib.parse.quote(word.replace(' ', '_'))}",
                    "Wiktionnaire",
                    contenu=[definition] + ([f"Exemple : {plain_text(example.group(1))}"] if example else []),
                    mot=word,
                    nature=plain_text(nature.group(1)) if nature else "",
                    prononciation=pronunciation.group(1).strip() if pronunciation else "",
                )
            ]
        except FETCH_ERRORS as error:
            errors.append(f"Wiktionnaire {when} : {error}")
    return []


def cnrs_cards(errors: list[str]) -> list[dict[str, Any]]:
    """The last CNRS Le Journal articles, from its RSS feed, with their text."""
    out = []
    try:
        root = ET.fromstring(fetch("https://lejournal.cnrs.fr/rss").encode("utf-8"))
        for item in list(root.iter("item"))[:CNRS_ARTICLES]:
            enclosure = item.find("enclosure")
            description = plain_text(item.findtext("description") or "")
            link = (item.findtext("link") or "").strip()
            paragraphs, more = cnrs_body(link)
            out.append(
                card(
                    "Science",
                    plain_text(item.findtext("title") or ""),
                    description,
                    enclosure.get("url") if enclosure is not None else None,
                    link,
                    "CNRS Le Journal",
                    contenu=[description] + paragraphs,
                    suite=more,
                )
            )
    except FETCH_ERRORS as error:
        errors.append(f"CNRS : {error}")
    return out


def nasa_cards(errors: list[str]) -> list[dict[str, Any]]:
    """The NASA astronomy picture of the day (nothing on a video day or when the API returns its fallback page)."""
    try:
        answer = json.loads(fetch("https://api.nasa.gov/planetary/apod?api_key=DEMO_KEY"))
        explanation = answer.get("explanation") or ""
        if (
            answer.get("media_type") != "image"
            or re.search(r"enable JavaScript|HTML5 vid", explanation)
            or "nasa-logo" in (answer.get("url") or "")
        ):
            return []  # a video day, the API sometimes returns the fallback page ("NASA Science", the logo)
        return [
            card(
                "Espace",
                answer.get("title") or "Image astronomique du jour",
                explanation,
                answer.get("hdurl") or answer.get("url"),
                "https://apod.nasa.gov/apod/astropix.html",
                "NASA · APOD",
                contenu=paragraphs_of(explanation),
                langue="en",
                credit=answer.get("copyright"),
            )
        ]
    except FETCH_ERRORS as error:
        errors.append(f"NASA : {error}")
        return []


def main() -> int:
    """Collect the cards of the day, drop duplicates and empty ones, shuffle them for the day and write savoir.json."""
    day = datetime.date.today()
    errors: list[str] = []
    items = wikipedia_cards(day, errors) + word_of_the_day(day, errors) + cnrs_cards(errors) + nasa_cards(errors)
    seen, clean = set(), []
    for item in items:
        if item["titre"] and item["lien"] not in seen and (item.get("texte") or item.get("image")):
            seen.add(item["lien"])
            clean.append(item)
    random.Random(day.toordinal() * SHUFFLE_SEED_STRIDE).shuffle(clean)
    output = {
        "date": day.isoformat(),
        "genere_a": datetime.datetime.now().isoformat(timespec="minutes"),
        "items": clean[:MAX_CARDS],
        "erreurs": errors,
        "source": "Wikipédia, Wiktionnaire, CNRS Le Journal, NASA",
    }
    store_path("savoir.json", ensure=True).write_text(
        json.dumps(output, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    with_image = sum(1 for x in clean[:MAX_CARDS] if x.get("image"))
    say(
        f"savoir : {len(output['items'])} cartes ({with_image} avec image)"
        + (f" ; erreurs : {' ; '.join(errors)}" if errors else "")
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # noqa: BLE001  # the script's last line of defence: one line for the journal, exit 1
        say(f"savoir : échec {type(error).__name__} {str(error)[:ERROR_TEXT_MAX_CHARS]}")
        sys.exit(1)
