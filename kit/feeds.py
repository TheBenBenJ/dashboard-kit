"""The door to RSS and Atom feeds: what the news providers share to read them."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from kit.contract import ProviderError
from kit.http import Request, host_of, send
from kit.shapes import Article, NewsData
from kit.wording import counted

ARTICLES_PER_FEED = 15
SUMMARY_CHARS = 220
FEEDS_AT_ONCE = 8
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
DUBLIN_CORE_DATE = "{http://purl.org/dc/elements/1.1/}date"
PICTURE_FILE = re.compile(r"\.(?:jpe?g|png|webp|avif|gif)(?:$|\?)", re.I)
PICTURE_TAG = re.compile(r"<img\b[^>]*?\bsrc=[\"'](https://[^\"']+)", re.I)


@dataclass(frozen=True, slots=True)
class Feed:
    """One feed to read, and the list its articles go to: « À la une », « Sport »…

    `name` is the newspaper's, for the feeds whose own title says something else (« Fil d'actualité »).
    """

    address: str
    section: str = ""
    name: str = ""


def plain(text: str | None) -> str:
    """Text without markup, on one line. Feeds often escape their HTML twice."""
    without_tags = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def shorten(text: str) -> str:
    """The beginning of a text, cut between two words."""
    return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS].rsplit(" ", 1)[0] + "…"


def moment_of(text: str | None, zone: ZoneInfo) -> str:
    """An RSS or Atom date as an ISO moment, empty when unreadable."""
    if not text:
        return ""
    for read in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            moment = read(text.strip())
        except (TypeError, ValueError):
            continue
        return (moment if moment.tzinfo else moment.replace(tzinfo=ZoneInfo("UTC"))).astimezone(zone).isoformat()
    return ""


def picture_in(markup: str | None) -> str:
    """The first picture of an article's HTML, whether it is escaped or not."""
    found = PICTURE_TAG.search(html.unescape(markup or ""))
    return html.unescape(found[1]) if found else ""


def _link(item: ET.Element) -> str:
    """The article's address; anything but a web address is dropped, since the page makes it a link."""
    links = [item.findtext("link") or ""]
    links += [link.get("href", "") for link in item.iter(f"{ATOM}link") if link.get("rel", "alternate") == "alternate"]
    return next((link.strip() for link in links if re.match(r"https?://", link.strip())), "")


def _width(media: ET.Element) -> int:
    width = media.get("width", "")
    return int(width) if width.isdigit() else 0


def _is_picture(media: ET.Element) -> bool:
    kind = media.get("type") or media.get("medium") or ""
    return kind.startswith("image") if kind else bool(PICTURE_FILE.search(media.get("url", "")))


def _picture(item: ET.Element) -> str:
    """The widest picture a feed declares, else the first one of the text. Only a secure address can be shown."""
    declared = [media for tag in (f"{MEDIA}content", "enclosure") for media in item.iter(tag) if _is_picture(media)]
    declared += item.iter(f"{MEDIA}thumbnail")
    secure = [media for media in declared if media.get("url", "").startswith("https://")]
    if secure:
        return max(secure, key=_width).get("url", "")
    texts = (CONTENT, "description", f"{ATOM}content", f"{ATOM}summary")
    return next((found for name in texts if (found := picture_in(item.findtext(name)))), "")


def _date(item: ET.Element) -> str | None:
    names = ("pubDate", DUBLIN_CORE_DATE, f"{ATOM}published", f"{ATOM}updated")
    return next((text for name in names if (text := item.findtext(name))), None)


def _article(item: ET.Element, source: str, section: str, zone: ZoneInfo) -> Article | None:
    title, link = plain(item.findtext("title") or item.findtext(f"{ATOM}title")), _link(item)
    if not title or not link:
        return None
    origin = plain(item.findtext("source"))  # an aggregator names the newspaper, and repeats it after the title
    title = title.removesuffix(f" - {origin}") if origin else title
    summary = plain(item.findtext("description") or item.findtext(f"{ATOM}summary"))
    return Article(
        title=title,
        url=link,
        source=origin or source,
        published=moment_of(_date(item), zone),
        summary="" if summary.startswith(title) else shorten(summary),
        image=_picture(item),
        section=section,
    )


def read_feed(content: bytes, feed: Feed, zone: ZoneInfo) -> list[Article]:
    """The articles of one feed, as it orders them."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as error:
        raise ProviderError(f"{host_of(feed.address)} : ce n'est pas un flux RSS") from error
    title = plain(root.findtext("channel/title") or root.findtext(f"{ATOM}title"))
    # « Le Journal - Toute l'actualité… »
    source = feed.name or re.split(r"\s[-\u2013|:]\s", title)[0] or host_of(feed.address)
    items = [*root.iter("item"), *root.iter(f"{ATOM}entry")][:ARTICLES_PER_FEED]
    return [article for item in items if (article := _article(item, source, feed.section, zone))]


def newest_first(articles: Iterable[Article], failed: Iterable[str] = ()) -> NewsData:
    """The articles once each, the first list that gives one keeps it."""
    known: dict[str, Article] = {}
    for article in articles:
        known.setdefault(article.url, article)
    return NewsData(sorted(known.values(), key=lambda article: article.published, reverse=True), list(failed))


def gather(feeds: list[Feed], zone: ZoneInfo) -> NewsData:
    """The articles of several feeds, read at the same time. A silent feed is named; it does not hide the others."""

    def read(feed: Feed) -> list[Article] | None:
        try:
            return read_feed(send(Request(feed.address)), feed, zone)
        except ProviderError:
            return None

    with ThreadPoolExecutor(FEEDS_AT_ONCE) as pool:
        answers = list(pool.map(read, feeds))
    failed = [host_of(feed.address) for feed, articles in zip(feeds, answers, strict=True) if articles is None]
    if feeds and len(failed) == len(feeds):
        raise ProviderError(f"aucun flux ne répond : {', '.join(dict.fromkeys(failed))}")
    return newest_first((article for articles in answers for article in articles or []), dict.fromkeys(failed))


def told(data: NewsData) -> str:
    """What a test answers: the number of articles, and the feeds that do not answer."""
    silent = f" Sans réponse : {', '.join(data.failed)}." if data.failed else ""
    return f"{counted(len(data.articles), 'article', 'articles')}.{silent}"


def words(lines: str) -> Iterator[str]:
    """The lines of a text field, without the empty ones."""
    return (line.strip() for line in lines.splitlines() if line.strip())
