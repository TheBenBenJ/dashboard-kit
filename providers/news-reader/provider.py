"""The feeds already sorted in a reader: FreshRSS and what speaks its API (Google Reader's), or Miniflux."""

import urllib.parse
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context, ProviderError
from kit.feeds import moment_of, newest_first, picture_in, plain, shorten, told
from kit.http import Request, send, send_json, web_link, with_query
from kit.shapes import Article, NewsData

ARTICLES_READ = 100
LABEL = "/label/"
UNSORTED = ("All", "Uncategorized", "Sans catégorie", "Non catégorisé")  # the drawer of both readers is no list


def _section(name: str) -> str:
    return "" if name in UNSORTED else name


def _first_link(item: dict[str, Any]) -> str:
    links = [link.get("href") for key in ("canonical", "alternate") for link in item.get(key) or []]
    return next((address for link in links if (address := web_link(link))), "")


def _picture(files: list[tuple[str, str]], markup: str) -> str:
    """The first attached picture, else the first of the text."""
    attached = (address for address, kind in files if kind.startswith("image") and address.startswith("https://"))
    return next(attached, "") or picture_in(markup)


def _from_reader(item: dict[str, Any], zone: ZoneInfo) -> Article:
    """An article of the Google Reader API."""
    markup = (item.get("content") or item.get("summary") or {}).get("content") or ""
    labels = [name.partition(LABEL)[2] for name in item.get("categories") or [] if LABEL in name]
    files = [(str(file.get("href") or ""), str(file.get("type") or "")) for file in item.get("enclosure") or []]
    return Article(
        title=plain(item.get("title")),
        url=_first_link(item),
        source=plain((item.get("origin") or {}).get("title")),
        published=datetime.fromtimestamp(int(item.get("published") or 0), UTC).astimezone(zone).isoformat(),
        summary=shorten(plain(markup)),
        image=_picture(files, markup),
        section=_section(labels[0]) if labels else "",
    )


def _from_miniflux(entry: dict[str, Any], zone: ZoneInfo) -> Article:
    feed = entry.get("feed") or {}
    files = [(str(file.get("url") or ""), str(file.get("mime_type") or "")) for file in entry.get("enclosures") or []]
    return Article(
        title=plain(entry.get("title")),
        url=web_link(entry.get("url")),
        source=plain(feed.get("title")),
        published=moment_of(entry.get("published_at"), zone),
        summary=shorten(plain(entry.get("content"))),
        image=_picture(files, entry.get("content") or ""),
        section=_section(str((feed.get("category") or {}).get("title") or "")),
    )


def _read_reader(context: Context, base: str) -> list[Article]:
    form = urllib.parse.urlencode({"Email": context.text("user"), "Passwd": context.text("password")}).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    lines = send(Request(f"{base}/accounts/ClientLogin", method="POST", headers=headers, body=form)).decode()
    token = next((line.removeprefix("Auth=") for line in lines.splitlines() if line.startswith("Auth=")), "")
    if not token:
        raise ProviderError("cette adresse ne répond pas comme un lecteur de flux")
    address = with_query(f"{base}/reader/api/0/stream/contents/reading-list", output="json", n=ARTICLES_READ)
    answer = send_json(Request(address, headers={"Authorization": f"GoogleLogin auth={token}"}))
    return [_from_reader(item, context.timezone) for item in answer.get("items") or []]


def _read_miniflux(context: Context, base: str) -> list[Article]:
    address = with_query(f"{base}/v1/entries", limit=ARTICLES_READ, order="published_at", direction="desc")
    answer = send_json(Request(address, headers={"X-Auth-Token": context.text("token")}))
    return [_from_miniflux(entry, context.timezone) for entry in answer.get("entries") or []]


def collect(context: Context) -> NewsData:
    """The latest articles, each in the category the person gave its feed."""
    base = context.text("url").rstrip("/")
    read = _read_miniflux if context.text("service") == "miniflux" else _read_reader
    return newest_first(article for article in read(context, base) if article.title and article.url)


def test(context: Context) -> str:
    """Count the articles."""
    return told(collect(context))
