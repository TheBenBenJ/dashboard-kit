"""Reading of an RSS feed: the collector's ten-minute round and the live view share one parser, without network."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from typing import Any

MAX_FEED_SUMMARY_CHARS = 400  # feed descriptions are cut to this length
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
BARE_AMPERSAND = re.compile(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")
PICTURE_TAGS = ("content", "thumbnail", "enclosure")


@dataclass(slots=True)
class FeedArticle:
    """One article of an RSS feed (`flux` of web-data.json); fetch_feeds adds the feed's name under `flux`."""

    title: str
    summary: str
    link: str
    date: str
    image: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of web-data.json."""
        return {"titre": self.title, "resume": self.summary, "lien": self.link, "date": self.date, "image": self.image}


def _parse_document(raw: bytes) -> ET.Element:
    """The feed's tree; some publishers send control characters or bare ampersands, removed on a second try."""
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        text = CONTROL_CHARACTERS.sub("", raw.decode("utf-8", "replace"))
        return ET.fromstring(BARE_AMPERSAND.sub("&amp;", text).encode("utf-8"))


def _field(item: ET.Element, name: str) -> str:
    """Plain text of a child element of the item, empty when absent."""
    child = item.find(name)
    return html.unescape(re.sub(r"<[^>]+>", "", child.text or "")).strip() if child is not None else ""


def _picture(item: ET.Element) -> str | None:
    """The item's own picture, None when its description only shows the publisher's logo."""
    if re.search(r'alt="\s*logo', item.findtext("description") or "", re.I):
        return None
    urls = (node.attrib.get("url") for node in item.iter() if node.tag.split("}")[-1] in PICTURE_TAGS)
    return next((url for url in urls if url), None)


def parse_feed(raw: bytes, maximum: int) -> list[FeedArticle]:
    """The first articles of a feed. A picture shared by several articles is a generic one: it is dropped."""
    articles = [
        FeedArticle(
            title=_field(item, "title"),
            summary=_field(item, "description")[:MAX_FEED_SUMMARY_CHARS],
            link=_field(item, "link"),
            date=_field(item, "pubDate"),
            image=_picture(item),
        )
        for _, item in zip(range(maximum), _parse_document(raw).iter("item"), strict=False)
    ]
    uses = Counter(article.image for article in articles if article.image)
    for article in articles:
        if article.image and uses[article.image] > 1:
            article.image = None
    return articles
