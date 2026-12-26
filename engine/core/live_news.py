"""The live news thread: the feeds of several newsrooms merged into one list, the newest first. Pure, no network."""

from __future__ import annotations

import datetime
import email.utils
import hashlib
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from core.rss import FeedArticle

MAX_AGE = datetime.timedelta(hours=24)
MAX_STORIES = 30
MIN_WORD_CHARS = 4  # shorter words (articles, prepositions) say nothing about the subject
SAME_STORY_WORDS = 4  # below that, two titles only share a place or a name
SAME_STORY_SHARE = 0.6  # two newsrooms tell the same story when their titles share this part of their words
ID_CHARS = 12


@dataclass(slots=True)
class LiveStory:
    """One dispatch, dated to the second."""

    title: str
    summary: str
    source: str
    url: str
    image: str | None
    published: int

    @property
    def key(self) -> str:
        """What the page recognises a dispatch by from one reading to the next."""
        return hashlib.sha256(_bare_address(self.url).encode()).hexdigest()[:ID_CHARS]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/news."""
        return {
            "id": self.key,
            "titre": self.title,
            "resume": self.summary,
            "source": self.source,
            "lien": self.url,
            "image": self.image,
            "publie": self.published,
        }


@dataclass(slots=True)
class LiveNews:
    """The answer of GET /live/news."""

    read_at: int
    stories: list[LiveStory]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/news."""
        return {"lu_a": self.read_at, "depeches": [story.to_dict() for story in self.stories]}


def _bare_address(url: str) -> str:
    """The address without its query nor its fragment, where publishers put their tracking."""
    return re.split(r"[?#]", url, maxsplit=1)[0]


def _title_words(title: str) -> frozenset[str]:
    """The telling words of a title, without case nor accents."""
    plain = unicodedata.normalize("NFKD", title.casefold()).encode("ascii", "ignore").decode()
    return frozenset(word for word in re.findall(r"\w+", plain) if len(word) >= MIN_WORD_CHARS)


def _is_same_story(words: frozenset[str], others: frozenset[str]) -> bool:
    """Whether two titles tell the same story."""
    shared = len(words & others)
    return shared >= SAME_STORY_WORDS and shared / min(len(words), len(others)) >= SAME_STORY_SHARE


def _published_at(date: str) -> datetime.datetime | None:
    """The date of a feed entry, None when it has none that can be read."""
    try:
        published = email.utils.parsedate_to_datetime(date)
    except (TypeError, ValueError):
        return None
    return published if published.tzinfo else published.replace(tzinfo=datetime.UTC)


def read_stories(articles: Iterable[FeedArticle], source: str, now: datetime.datetime) -> list[LiveStory]:
    """The dispatches of one newsroom over the last day. An entry without a date cannot take its place in a thread."""
    stories = []
    for article in articles:
        published = _published_at(article.date)
        if not article.title or not article.link or published is None or now - published > MAX_AGE:
            continue
        stories.append(
            LiveStory(
                title=article.title,
                summary=article.summary,
                source=source,
                url=article.link,
                image=article.image,
                published=int(min(published, now).timestamp()),  # a few newsrooms date their dispatches ahead
            )
        )
    return stories


def merge_stories(stories: Iterable[LiveStory], limit: int = MAX_STORIES) -> list[LiveStory]:
    """One thread, the newest first. The first newsroom to tell a story keeps it: a later copy is no news."""
    kept: list[tuple[LiveStory, frozenset[str]]] = []
    addresses: set[str] = set()
    for story in sorted(stories, key=lambda entry: (entry.published, entry.url)):
        words = _title_words(story.title)
        if story.key in addresses or any(_is_same_story(words, others) for _, others in kept):
            continue
        addresses.add(story.key)
        kept.append((story, words))
    return [story for story, _ in reversed(kept)][:limit]
