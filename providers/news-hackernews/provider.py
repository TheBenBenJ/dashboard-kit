"""The front page of Hacker News, from its public search."""

from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context
from kit.feeds import moment_of, newest_first, plain, told
from kit.http import Request, host_of, send_json, web_link, with_query
from kit.shapes import Article, NewsData

SEARCH = "https://hn.algolia.com/api/v1/search"
DISCUSSION = "https://news.ycombinator.com/item?id="
STORIES_READ = 30
SECTION = "Hacker News"


def _story(story: dict[str, Any], zone: ZoneInfo) -> Article:
    """A question has no article: its discussion is opened instead."""
    address = web_link(story.get("url")) or f"{DISCUSSION}{story['objectID']}"
    return Article(
        title=plain(story.get("title")),
        url=address,
        source=host_of(address).removeprefix("www."),
        published=moment_of(story.get("created_at"), zone),
        summary=f"{story.get('points') or 0} points, {story.get('num_comments') or 0} commentaires",
        section=SECTION,
    )


def collect(context: Context) -> NewsData:
    """The stories of the front page."""
    answer = send_json(Request(with_query(SEARCH, tags="front_page", hitsPerPage=STORIES_READ)))
    return newest_first(_story(story, context.timezone) for story in answer["hits"])


def test(context: Context) -> str:
    """Count the stories."""
    return told(collect(context))
