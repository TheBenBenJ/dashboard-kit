"""Google News without an account: its topics, and one list per subject the person follows."""

import urllib.parse

from kit.contract import Context, ProviderError
from kit.feeds import Feed, gather, told, words
from kit.http import with_query
from kit.shapes import NewsData

ADDRESS = "https://news.google.com/rss"
FRONT = "FRONT"
TOPICS = {
    FRONT: "À la une",
    "WORLD": "Monde",
    "NATION": "Pays",
    "BUSINESS": "Économie",
    "TECHNOLOGY": "Tech",
    "SCIENCE": "Sciences",
    "HEALTH": "Santé",
    "SPORTS": "Sport",
    "ENTERTAINMENT": "Culture",
}
DEFAULT_EDITION = "fr-FR"


def _edition(context: Context) -> dict[str, str]:
    """The language and the country, as Google asks for them."""
    language, _, country = (context.text("edition") or DEFAULT_EDITION).partition("-")
    return {"hl": language, "gl": country, "ceid": f"{country}:{language}"}


def _feeds(context: Context) -> list[Feed]:
    edition = _edition(context)
    chosen = context.settings.get("topics")
    feeds = []
    for topic in chosen if isinstance(chosen, list) else []:
        path = "" if topic == FRONT else f"/headlines/section/topic/{urllib.parse.quote(str(topic))}"
        feeds.append(Feed(with_query(ADDRESS + path, **edition), TOPICS.get(topic, "")))
    for subject in words(context.text("subjects")):
        feeds.append(Feed(with_query(f"{ADDRESS}/search", q=subject, **edition), subject[:1].upper() + subject[1:]))
    if not feeds:
        raise ProviderError("choisis au moins une rubrique ou un sujet")
    return feeds


def collect(context: Context) -> NewsData:
    """The articles of each topic and of each subject."""
    return gather(_feeds(context), context.timezone)


def test(context: Context) -> str:
    """Count the articles."""
    return told(collect(context))
