"""What Mastodon talks about: the articles shared the most on a server, and the posts of some hashtags."""

import urllib.parse
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context, ProviderError
from kit.feeds import moment_of, newest_first, plain, shorten, told, words
from kit.http import Request, host_of, send_json, web_link, with_query
from kit.shapes import Article, NewsData

SHARED = "Le plus partagé"
LINKS_READ, POSTS_READ = 20, 20
TITLE_CHARS = 90


def _shared(link: dict[str, Any], now: datetime, zone: ZoneInfo) -> Article:
    address = web_link(link.get("url"))
    return Article(
        title=plain(link.get("title")),
        url=address,
        source=plain(link.get("provider_name")) or host_of(address),
        published=moment_of(link.get("published_at"), zone) or now.isoformat(),
        summary=shorten(plain(link.get("description"))),
        image=web_link(link.get("image")),
        section=SHARED,
    )


def _post(post: dict[str, Any], tag: str, zone: ZoneInfo) -> Article:
    """A post has no title: its first words are one."""
    text = plain(post.get("content"))
    title = text if len(text) <= TITLE_CHARS else text[:TITLE_CHARS].rsplit(" ", 1)[0] + "…"
    pictures = [file.get("preview_url") for file in post.get("media_attachments") or [] if file.get("type") == "image"]
    account = post.get("account") or {}
    return Article(
        title=title,
        url=web_link(post.get("url")),
        source=plain(account.get("display_name") or account.get("username")),
        published=moment_of(post.get("created_at"), zone),
        summary=shorten(text) if title != text else "",
        image=web_link(pictures[0]) if pictures and not post.get("sensitive") else "",
        section=f"#{tag}",
    )


def collect(context: Context) -> NewsData:
    """The shared articles, then the posts of each hashtag."""
    server = context.text("server").removeprefix("https://").strip("/")
    zone, articles = context.timezone, []
    tags = [tag.lstrip("#") for tag in words(context.text("tags"))]
    if context.text("links") != "no":
        links = send_json(Request(with_query(f"https://{server}/api/v1/trends/links", limit=LINKS_READ)))
        articles += [_shared(link, context.now, zone) for link in links]
    elif not tags:
        raise ProviderError("choisis les articles partagés, ou écris au moins un hashtag")
    for tag in tags:
        address = f"https://{server}/api/v1/timelines/tag/{urllib.parse.quote(tag)}"
        articles += [_post(post, tag, zone) for post in send_json(Request(with_query(address, limit=POSTS_READ)))]
    return newest_first(article for article in articles if article.title and article.url)


def test(context: Context) -> str:
    """Count the articles and the posts."""
    return told(collect(context))
