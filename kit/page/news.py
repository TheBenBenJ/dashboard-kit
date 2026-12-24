"""« Actu »: one list per section, the most read first."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from kit.page.blocks import Wire
from kit.page.french import clock, short_day

FRONT = "À la une"
# The lists every source may give, in this order; those the person named come after, by name.
ORDER = (FRONT, "Ta région", "Pays", "Monde", "Économie", "Sport", "Tech", "Sciences", "Santé", "Culture")
ARTICLES_SHOWN = 12


def _when(article: dict[str, Any], now: datetime) -> str:
    if not article["published"]:
        return ""
    moment = datetime.fromisoformat(article["published"]).astimezone(now.tzinfo)
    return f"{short_day(moment.date())} {clock(moment)}"


def _rank(section: str) -> tuple[int, str]:
    return ORDER.index(section) if section in ORDER else len(ORDER), section.lower()


def news_blocks(articles: Iterable[dict[str, Any]], now: datetime) -> list[Wire]:
    """The lists, the front page first; the page takes the first article with a picture as its cover."""
    sections: dict[str, list[Wire]] = {}
    for article in articles:
        line = {
            "titre": article["title"],
            "resume": article["summary"],
            "source": article["source"],
            "date": _when(article, now),
            "lien": article["url"],
        }
        picture = {"image": article["image"]} if article.get("image") else {}  # an older reading has none
        sections.setdefault(article.get("section") or FRONT, []).append({**line, **picture})
    return [
        {"type": "liens", "titre": title, "items": sections[title][:ARTICLES_SHOWN]}
        for title in sorted(sections, key=_rank)
    ]
