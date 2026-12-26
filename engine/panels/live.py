"""What the « En direct » views read: the newsrooms' feeds and the day's prices, only while somebody watches.

Served by GET /live/news, GET /live/markets and GET /live/alerts (the banner of the stand). The requests carry nothing
personal: public feeds, public symbols. The value of the portfolio is worked out here from the last statement, and only
leaves through the private server.
"""

from __future__ import annotations

import datetime
import json
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache, partial
from typing import Any, TypeVar

from core.addons import addon_action
from core.clock import paris_now
from core.live_alerts import recent_alerts
from core.live_markets import Intraday, LiveLine, LiveMarkets, day_events, portfolio_curve, read_quotes
from core.live_news import LiveNews, LiveStory, merge_stories, read_stories
from core.paths import config_path, store_path
from core.rss import FeedArticle, parse_feed
from core.shared_reading import SharedReading, SourceUnavailableError

T = TypeVar("T")

NEWS_MAX_AGE_SECONDS = 60
MARKETS_MAX_AGE_SECONDS = 15
HTTP_TIMEOUT_SECONDS = 8
MAX_ARTICLES_PER_FEED = 30
DEFAULT_THREAD = "actu"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
QUOTES_URL = "https://query1.finance.yahoo.com/v8/finance/spark?range=1d&interval=5m&symbols="


@dataclass(slots=True)
class NewsFeed:
    """One newsroom of a thread."""

    source: str
    reading: SharedReading[list[FeedArticle]]


def _config() -> dict[str, Any]:
    """The configuration as it is now: the server outlives its changes."""
    return json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))


def _download(url: str) -> bytes:
    """The bytes of a public address."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return response.read()


def _read_feed(url: str) -> list[FeedArticle]:
    """The latest articles of a newsroom."""
    return parse_feed(_download(url), MAX_ARTICLES_PER_FEED)


@cache
def _news_feeds(thread: str) -> list[NewsFeed]:
    """The newsrooms of a thread (`config/live-feeds.json`), each with its shared reading."""
    threads = json.loads(config_path("live-feeds.json").read_text(encoding="utf-8"))
    return [
        NewsFeed(feed["nom"], SharedReading(feed["nom"], partial(_read_feed, feed["url"]), NEWS_MAX_AGE_SECONDS))
        for feed in threads[thread]
    ]


def _articles_or_none(feed: NewsFeed) -> list[FeedArticle] | None:
    """The articles of a newsroom, None when it does not answer: the others still fill the thread."""
    try:
        return feed.reading.get()
    except SourceUnavailableError:
        return None


def _read_thread(thread: str, now: datetime.datetime) -> list[LiveStory]:
    """The merged dispatches of a thread, the newest first; an error when no newsroom answers."""
    feeds = _news_feeds(thread)
    with ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        readings = list(pool.map(_articles_or_none, feeds))
    if all(articles is None for articles in readings):
        raise SourceUnavailableError("aucune rédaction ne répond")
    return merge_stories(
        story
        for feed, articles in zip(feeds, readings, strict=True)
        for story in read_stories(articles or [], feed.source, now)
    )


def live_news(query: dict[str, str]) -> dict[str, Any]:
    """The dispatches of a thread (`fil=actu` or `fil=economie`), the newest first."""
    now = paris_now()
    return LiveNews(int(now.timestamp()), _read_thread(query.get("fil", DEFAULT_THREAD), now)).to_dict()


def _symbols() -> list[str]:
    """Every symbol the page follows."""
    finances = _config()["finances"]
    return [line["symbole"] for line in (*finances["lignes"], *finances["indices"])]


def _read_markets() -> dict[str, Intraday]:
    """The last session of every symbol, in one request."""
    symbols = ",".join(urllib.parse.quote(symbol) for symbol in _symbols())
    return read_quotes(json.loads(_download(QUOTES_URL + symbols)))


_MARKETS = SharedReading("Yahoo Finance", _read_markets, MARKETS_MAX_AGE_SECONDS)


def _saved_quotes() -> list[dict[str, Any]]:
    """The quotes of the ten-minute round: their history says what the lines were worth on the statement day."""
    return json.loads(store_path("web-data.json").read_text(encoding="utf-8")).get("cours", [])


def _live_line(quote: dict[str, Any], live: dict[str, Intraday]) -> LiveLine:
    """A quote of the round, with its session of the day."""
    from build.budget.portfolio import quote_unit

    return LiveLine(
        name=quote["nom"],
        symbol=quote["symbole"],
        kind=quote["classe"],
        currency=quote_unit(quote),
        logo=quote.get("logo"),
        quote=live[quote["symbole"]],
        value=quote.get("valeur"),
    )


def build_lines(
    saved: list[dict[str, Any]], live: dict[str, Intraday], finances: dict[str, Any]
) -> tuple[list[LiveLine], list[LiveLine]]:
    """The lines held or paid into, the most valuable first, then the landmarks of the market, at their live price.

    `build` reads the data files when it is imported: only here, so that the server starts without them.
    """
    from build.budget.portfolio import enrich_market_quotes, revalue_portfolio

    priced = [{**quote, "dernier": live[quote["symbole"]].last[1]} for quote in saved if quote["symbole"] in live]
    quotes = revalue_portfolio(enrich_market_quotes(priced, finances["lignes"]), finances)
    marks = {line["symbole"] for line in finances["indices"]}
    lines = [_live_line(quote, live) for quote in quotes if quote["symbole"] not in marks]
    return (
        sorted(lines, key=lambda line: -(line.value or 0)),
        [_live_line(quote, live) for quote in quotes if quote["symbole"] in marks],
    )


def read_holdings(saved: list[dict[str, Any]], live: dict[str, Intraday], finances: dict[str, Any]) -> float | None:
    """What Patrimoine counts: unlike the curve, a line without a live price stays in the sum, at its saved price."""
    from build.budget.portfolio import portfolio_worth

    priced = [
        {**quote, "dernier": live[quote["symbole"]].last[1]} if quote["symbole"] in live else quote for quote in saved
    ]
    return portfolio_worth(priced, finances)


def _read_day(now: datetime.datetime) -> LiveMarkets:
    """The portfolio, its lines and the events of the day at the latest prices."""
    sources = _saved_quotes(), _MARKETS.get(), _config()["finances"]
    lines, marks = build_lines(*sources)
    midnight = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    seconds = int(now.timestamp())
    curve = portfolio_curve(lines, midnight, seconds)
    events = day_events([*lines, *marks], curve, midnight, seconds)
    return LiveMarkets(seconds, lines, marks, curve, events, read_holdings(*sources))


def live_markets(_query: dict[str, str]) -> dict[str, Any]:
    """The live market view."""
    return _read_day(paris_now()).to_dict()


def _or_nothing(read: Callable[[], list[T]]) -> list[T]:
    """The entries of a source, none when it does not answer: its failure is already in the journal."""
    try:
        return read()
    except (SourceUnavailableError, OSError):
        return []


def _latest_notifications() -> list[dict[str, Any]]:
    """The latest entries of the notifications' journal; none where they are not installed."""
    read = addon_action("recent_notifications")
    return read() if read else []


def live_alerts(_query: dict[str, str]) -> dict[str, Any]:
    """What happened in the last quarter of an hour: notifications sent, market events, dispatches."""
    now = paris_now()
    alerts = recent_alerts(
        _latest_notifications(),
        _or_nothing(lambda: _read_day(now).events),
        _or_nothing(lambda: _read_thread(DEFAULT_THREAD, now)),
        int(now.timestamp()),
    )
    return {"alertes": [alert.to_dict() for alert in alerts]}
