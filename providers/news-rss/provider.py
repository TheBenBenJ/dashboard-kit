"""The latest articles of RSS and Atom feeds."""

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kit.contract import Context, Lead, ProviderError
from kit.desktop import feeds
from kit.http import Request, host_of, send
from kit.shapes import Article, NewsData

ARTICLES_PER_FEED = 15
SUMMARY_CHARS = 220
ATOM = "{http://www.w3.org/2005/Atom}"
DUBLIN_CORE_DATE = "{http://purl.org/dc/elements/1.1/}date"


def _plain(text: str | None) -> str:
    """Text without markup, on one line. Feeds often escape their HTML twice."""
    without_tags = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def _shorten(text: str) -> str:
    return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS].rsplit(" ", 1)[0] + "…"


def _moment(text: str | None, zone: ZoneInfo) -> str:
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


def _link(item: ET.Element) -> str:
    """The article's address; anything but a web address is dropped, since the page makes it a link."""
    links = [item.findtext("link") or ""]
    links += [link.get("href", "") for link in item.iter(f"{ATOM}link") if link.get("rel", "alternate") == "alternate"]
    return next((link.strip() for link in links if re.match(r"https?://", link.strip())), "")


def read_feed(content: bytes, address: str, zone: ZoneInfo) -> list[Article]:
    """The articles of one feed, as it orders them."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as error:
        raise ProviderError(f"{host_of(address)} : ce n'est pas un flux RSS") from error
    title = _plain(root.findtext("channel/title") or root.findtext(f"{ATOM}title"))
    source = re.split(r"\s[-\u2013|:]\s", title)[0] or host_of(address)  # « Le Journal - Toute l'actualité… »
    articles = []
    for item in [*root.iter("item"), *root.iter(f"{ATOM}entry")][:ARTICLES_PER_FEED]:
        title, link = _plain(item.findtext("title") or item.findtext(f"{ATOM}title")), _link(item)
        if not title or not link:
            continue
        date = item.findtext("pubDate") or item.findtext(DUBLIN_CORE_DATE)
        date = date or item.findtext(f"{ATOM}published") or item.findtext(f"{ATOM}updated")
        summary = _plain(item.findtext("description") or item.findtext(f"{ATOM}summary"))
        articles.append(Article(title, link, source, _moment(date, zone), _shorten(summary)))
    return articles


def _addresses(context: Context) -> list[str]:
    papers = context.settings.get("papers")
    chosen = [str(paper) for paper in papers] if isinstance(papers, list) else []
    chosen += [line.strip() for line in context.text("feeds").splitlines() if line.strip()]
    if not chosen:
        raise ProviderError("choisis au moins un journal")
    return list(dict.fromkeys(chosen))


def collect(context: Context) -> NewsData:
    """Every feed's articles, newest first. A silent feed is named; it does not hide the others."""
    articles: dict[str, Article] = {}
    failed: list[str] = []
    addresses = _addresses(context)
    for address in addresses:
        try:
            for article in read_feed(send(Request(address)), address, context.timezone):
                articles.setdefault(article.url, article)
        except ProviderError:
            failed.append(host_of(address))
    if len(failed) == len(addresses):
        raise ProviderError(f"aucun flux ne répond : {', '.join(failed)}")
    return NewsData(sorted(articles.values(), key=lambda article: article.published, reverse=True), failed)


def search(home: Path) -> list[Lead]:
    """The feeds followed in other programs."""
    return [Lead({"papers": [], "feeds": "\n".join(urls)}, name, name) for name, urls in feeds(home).items()]


def test(context: Context) -> str:
    """Count the articles, and name the feeds that do not answer."""
    data = collect(context)
    silent = f" Sans réponse : {', '.join(data.failed)}." if data.failed else ""
    return f"{len(data.articles)} articles.{silent}"
