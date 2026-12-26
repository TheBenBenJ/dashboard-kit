#!/usr/bin/env python3
"""The « En direct » screens: merged dispatches, prices and events of the day, shared readings, parts of the tabs.

python3 -I tests/test_live.py
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.live_part import LIVE_BLOCK_TYPE, add_live_parts, without_live_part  # noqa: E402
from core import shared_reading  # noqa: E402
from core.live_markets import (  # noqa: E402
    CLOSING,
    CROSSING,
    OPENING,
    Intraday,
    LiveLine,
    LiveMarkets,
    crossings,
    day_events,
    portfolio_curve,
    read_quotes,
)
from core.live_news import LiveStory, merge_stories, read_stories  # noqa: E402
from core.paths import config_path  # noqa: E402
from core.rss import FeedArticle, parse_feed  # noqa: E402
from core.shared_reading import SharedReading, SourceUnavailableError  # noqa: E402
from panels import live  # noqa: E402

PARIS = datetime.timezone(datetime.timedelta(hours=1))
NOW = datetime.datetime(2026, 12, 24, 12, 0, tzinfo=PARIS)
MIDNIGHT = int(NOW.replace(hour=0).timestamp())
HOUR = 3600


def article(title: str, date: str, link: str = "https://news.test/a") -> FeedArticle:
    """An article of a feed."""
    return FeedArticle(title=title, summary="", link=link, date=date, image=None)


def story(title: str, published: int, url: str) -> LiveStory:
    """A dispatch."""
    return LiveStory(title=title, summary="", source="Journal", url=url, image=None, published=published)


def session(prices: list[tuple[int, float]], reference: float = 100.0, start: int = 9, end: int = 17) -> Intraday:
    """A session of today, its prices given by hour."""
    points = [(MIDNIGHT + hour * HOUR, price) for hour, price in prices]
    return Intraday(points, reference, MIDNIGHT + start * HOUR, MIDNIGHT + end * HOUR)


def line(quote: Intraday, kind: str = "Actions", value: float | None = None, name: str = "Ligne") -> LiveLine:
    """A line of the list."""
    return LiveLine(name, name.upper(), kind, "EUR", None, quote, value)


class FeedTest(unittest.TestCase):
    """The parser shared by the collector and the live view."""

    def test_a_broken_feed_is_read_and_a_shared_picture_is_dropped(self) -> None:
        item = "<item><title>A &amp;amp; B</title><link>https://n.test/{0}?x=1&y=2</link><enclosure url='{1}'/></item>"
        raw = f"<rss>\x03{item.format(1, 'g')}{item.format(2, 'g')}{item.format(3, 'own')}</rss>".encode()
        articles = parse_feed(raw, 5)
        self.assertEqual([entry.image for entry in articles], [None, None, "own"])
        self.assertEqual((articles[0].title, articles[0].link), ("A & B", "https://n.test/1?x=1&y=2"))
        self.assertEqual(len(parse_feed(raw, 2)), 2)

    def test_a_logo_is_no_picture(self) -> None:
        logo = "<description>&lt;img alt=&quot; Logo X&quot;&gt;</description>"
        raw = f"<rss><item>{logo}<enclosure url='p'/></item></rss>".encode()
        self.assertIsNone(parse_feed(raw, 1)[0].image)


class NewsThreadTest(unittest.TestCase):
    """One thread out of several newsrooms."""

    def test_undated_old_and_future_entries(self) -> None:
        stories = read_stories(
            [
                article("Sans date", ""),
                article("Trop vieille", "Tue, 22 Dec 2026 10:00:00 +0100"),
                article("En avance", "Thu, 24 Dec 2026 12:30:00 +0100"),
                article("Du matin", "Thu, 24 Dec 2026 08:00:00 GMT"),
            ],
            "Journal",
            NOW,
        )
        self.assertEqual([entry.title for entry in stories], ["En avance", "Du matin"])
        self.assertEqual(stories[0].published, int(NOW.timestamp()))
        self.assertEqual(stories[1].published, MIDNIGHT + 9 * HOUR)

    def test_the_first_to_tell_a_story_keeps_it(self) -> None:
        merged = merge_stories(
            [
                story("Guerre en Ukraine : la trêve de Noël commence à Kiev", 30, "https://b.test/1"),
                story("Ukraine : début de la trêve de Noël à Kiev", 10, "https://a.test/1"),
                story("Météo : le soleil revient dans l’Ouest", 20, "https://a.test/2"),
            ]
        )
        self.assertEqual([entry.url for entry in merged], ["https://a.test/2", "https://a.test/1"])

    def test_one_address_is_one_story_whatever_its_tracking(self) -> None:
        merged = merge_stories([story("Titre", 1, "https://a.test/1#rss"), story("Autre", 2, "https://a.test/1?x=2")])
        self.assertEqual([entry.title for entry in merged], ["Titre"])

    def test_a_shared_name_is_not_the_same_story(self) -> None:
        titles = ("Paris Saint-Germain gagne", "Paris Saint-Germain recrute")
        self.assertEqual(len(merge_stories([story(t, i, f"https://a.test/{i}") for i, t in enumerate(titles)])), 2)

    def test_the_thread_is_cut_on_its_oldest_side(self) -> None:
        stories = [story(f"Sujet{i} mot{i} idée{i}", i, f"https://a.test/{i}") for i in range(5)]
        self.assertEqual([entry.published for entry in merge_stories(stories, 2)], [4, 3])


class MarketsTest(unittest.TestCase):
    """The day of the markets."""

    def test_a_quote_without_price_is_left_out(self) -> None:
        good = {"timestamp": [1, 2, 3], "close": [10, None, 11], "previousClose": 10, "start": 1, "end": 9}
        quotes = read_quotes({"A": good, "B": {"timestamp": [1], "close": [None], "previousClose": 1}, "C": None})
        self.assertEqual(list(quotes), ["A"])
        self.assertEqual(quotes["A"].points, [(1, 10.0), (3, 11.0)])
        self.assertAlmostEqual(quotes["A"].change_pct, 10.0)

    def test_a_level_is_told_once(self) -> None:
        points = [(1, 100.9), (2, 101.1), (3, 100.8), (4, 101.2), (5, 103.4), (6, 98.9)]
        self.assertEqual(crossings(points, 100, 1.0), [(2, 1.0, 101.1), (5, 3.0, 103.4), (6, -1.0, 98.9)])

    def test_the_curve_starts_from_the_previous_close(self) -> None:
        held = line(session([(9, 102.0), (12, 104.0)]), value=1040.0)
        curve = portfolio_curve([held, line(session([(9, 1.0)]))], MIDNIGHT, MIDNIGHT + 12 * HOUR)
        self.assertEqual((curve[0], curve[-1]), ((MIDNIGHT, 1000.0), (MIDNIGHT + 12 * HOUR, 1040.0)))
        self.assertEqual(dict(curve)[MIDNIGHT + 10 * HOUR], 1020.0)

    def test_yesterday_s_session_does_not_move_today(self) -> None:
        yesterday = Intraday([(MIDNIGHT - 7 * HOUR, 90.0)], 100.0, MIDNIGHT - 15 * HOUR, MIDNIGHT - 7 * HOUR)
        held = line(yesterday, value=900.0)
        curve = portfolio_curve([held], MIDNIGHT, MIDNIGHT + HOUR)
        self.assertEqual({value for _, value in curve}, {900.0})
        self.assertEqual(day_events([held], curve, MIDNIGHT, MIDNIGHT + HOUR), [])
        answer = LiveMarkets(MIDNIGHT + HOUR, [held], [], curve).to_dict()
        self.assertEqual((answer["jour"], answer["bourse_jusqu_a"]), (0.0, None))
        self.assertEqual((answer["lignes"][0]["var_jour_pct"], answer["lignes"][0]["ouvert"]), (-10.0, False))

    def test_an_index_opens_and_closes(self) -> None:
        index = line(session([(9, 100.2), (16, 100.4)]), kind="Indice", name="CAC 40")
        during = day_events([index], [], MIDNIGHT, MIDNIGHT + 12 * HOUR)
        after = day_events([index], [], MIDNIGHT, MIDNIGHT + 18 * HOUR)
        self.assertEqual([event.kind for event in during], [OPENING])
        self.assertEqual([event.kind for event in after], [CLOSING, OPENING])
        self.assertEqual([event.change_pct for event in after], [0.4, 0.2])

    def test_the_portfolio_has_its_own_levels(self) -> None:
        curve = [(MIDNIGHT, 1000.0), (MIDNIGHT + HOUR, 1006.0)]
        (event,) = day_events([], curve, MIDNIGHT, MIDNIGHT + HOUR)
        self.assertEqual((event.kind, event.change_pct, event.price), (CROSSING, 0.5, 1006.0))

    def test_without_a_held_line_there_is_no_worth(self) -> None:
        answer = LiveMarkets(MIDNIGHT, [line(session([(9, 100.0)]))], []).to_dict()
        self.assertEqual((answer["valeur"], answer["jour"], answer["jour_pct"], answer["courbe"]), (None,) * 3 + ([],))

    def test_the_lines_are_worth_their_live_price(self) -> None:
        finances = {
            "portefeuille_date": "2026-12-13",
            "lignes": [{"nom": "ETF", "symbole": "E", "classe": "ETF", "valeur": 1000.0, "plus_value": 0.0}],
            "indices": [{"nom": "CAC 40", "symbole": "I", "classe": "Indice"}],
        }
        saved: list[dict[str, Any]] = [
            {
                "nom": "ETF",
                "symbole": "E",
                "classe": "ETF",
                "devise": "EUR",
                "dernier": 1,
                "serie": [["2026-12-13", 100]],
            },
            {"nom": "CAC 40", "symbole": "I", "classe": "Indice", "devise": "EUR", "dernier": 1},
            {"nom": "Muette", "symbole": "M", "classe": "ETF", "devise": "EUR", "dernier": 1},
        ]
        quote = session([(9, 110.0)])
        lines, marks = live.build_lines(saved, {"E": quote, "I": quote}, finances)
        self.assertEqual([(entry.name, entry.value) for entry in lines], [("ETF", 1100.0)])
        self.assertEqual([(entry.name, entry.currency) for entry in marks], [("CAC 40", "pts")])

    def test_a_held_line_without_live_price_stays_in_the_holdings(self) -> None:
        """Else the net worth would fall by the whole line each time Yahoo leaves a symbol out."""
        lines = [{"symbole": symbol, "valeur": 1000.0} for symbol in ("E", "M")]
        finances = {"portefeuille_date": "2026-12-13", "lignes": lines}
        saved = [
            {"symbole": symbol, "devise": "EUR", "dernier": 105, "serie": [["2026-12-13", 100]]}
            for symbol in ("E", "M")
        ]
        self.assertEqual(live.read_holdings(saved, {"E": session([(9, 110.0)])}, finances), 2150.0)
        self.assertIsNone(live.read_holdings(saved, {}, {"lignes": []}))


class SharedReadingTest(unittest.TestCase):
    """One request for everybody, and a source that fails."""

    def setUp(self) -> None:
        self.now = 0.0
        self.calls = 0
        self.error: Exception | None = None
        patcher = mock.patch.object(shared_reading, "record_incident")
        self.incidents = patcher.start()
        self.addCleanup(patcher.stop)
        self.reading = SharedReading("Journal", self.read, 10, clock=lambda: self.now)

    def read(self) -> int:
        """The source: counts its calls."""
        self.calls += 1
        if self.error:
            raise self.error
        return self.calls

    def test_the_source_is_read_once_per_age(self) -> None:
        self.assertEqual([self.reading.get(), self.reading.get()], [1, 1])
        self.now = 10
        self.assertEqual(self.reading.get(), 2)

    def test_a_failure_keeps_the_last_contents_and_is_logged_once(self) -> None:
        self.reading.get()
        self.error = TimeoutError()
        for self.now in (10, 15, 20):
            self.assertEqual(self.reading.get(), 1)
        self.assertEqual((self.calls, self.incidents.call_count), (3, 1))
        self.now = shared_reading.KEPT_SECONDS + 1
        with self.assertRaises(SourceUnavailableError):
            self.reading.get()

    def test_a_source_that_never_answered_is_unavailable(self) -> None:
        self.error = ValueError()
        with self.assertRaises(SourceUnavailableError):
            self.reading.get()


class NewsRouteTest(unittest.TestCase):
    """GET /live/news with one silent newsroom."""

    def setUp(self) -> None:
        live._news_feeds.cache_clear()
        self.addCleanup(live._news_feeds.cache_clear)
        for target, name in ((shared_reading, "record_incident"), (live, "paris_now")):
            patcher = mock.patch.object(target, name, return_value=NOW)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_others_fill_the_thread(self) -> None:
        feed = (
            b"<rss><item><title>Titre</title><link>https://n.test/1</link>"
            b"<pubDate>Thu, 24 Dec 2026 11:00:00 +0100</pubDate></item></rss>"
        )

        def download(url: str) -> bytes:
            if "lemonde" not in url:
                raise TimeoutError
            return feed

        with mock.patch.object(live, "_download", side_effect=download):
            answer = live.live_news({})
        self.assertEqual([(entry["source"], entry["titre"]) for entry in answer["depeches"]], [("Le Monde", "Titre")])

    def test_the_thread_needs_nothing_from_the_settings_kept_in_production(self) -> None:
        """The dispatches never came: their feeds were in a file a deployment does not replace."""
        with (
            mock.patch.object(live, "_config", return_value={}),
            mock.patch.object(live, "_download", return_value=b"<rss></rss>"),
        ):
            self.assertEqual(live.live_news({})["depeches"], [])

    def test_nobody_answers(self) -> None:
        with mock.patch.object(live, "_download", side_effect=TimeoutError), self.assertRaises(SourceUnavailableError):
            live.live_news({"fil": "economie"})

    def test_the_configured_threads_are_public_feeds(self) -> None:
        threads = json.loads(config_path("live-feeds.json").read_text(encoding="utf-8"))
        for thread in ("actu", "economie"):
            self.assertTrue(all(feed["url"].startswith("https://") and feed["nom"] for feed in threads[thread]))


class LivePartTest(unittest.TestCase):
    """The two parts of a tab."""

    def test_a_tab_opens_on_its_usual_contents(self) -> None:
        themes: list[dict[str, Any]] = [
            {"id": "actu", "titre": "Actu", "blocs": [{"type": "liens"}]},
            {"id": "notes", "titre": "Notes", "blocs": [{"type": "notes"}]},
        ]
        add_live_parts(themes)
        self.assertEqual([part["id"] for part in themes[0]["parties"]], ["une", "direct"])
        self.assertEqual(
            [(block["type"], block["partie"]) for block in themes[0]["blocs"]],
            [("liens", "une"), (LIVE_BLOCK_TYPE, "direct")],
        )
        self.assertNotIn("parties", themes[1])
        self.assertEqual(without_live_part(themes[0]), {"id": "actu", "titre": "Actu", "blocs": [{"type": "liens"}]})
        self.assertIs(without_live_part(themes[1]), themes[1])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class WordsTest(unittest.TestCase):
    """What the page writes."""

    def _run(self, expression: str) -> Any:
        """The value of a JavaScript expression that sees the functions of both screens."""
        stubs = (
            "const formatNumber = (value, digits) => value.toFixed(digits).replace('.', ',');\n"
            "const investSigned = (value, digits, unit) =>"
            " (value >= 0 ? '+' : '') + formatNumber(value, digits) + ' ' + unit;\n"
        )
        blocks = ROOT / "src/js/blocks"
        code = stubs + "".join(
            (blocks / name).read_text(encoding="utf-8") for name in ("02h-live-news.js", "02h1-live-markets.js")
        )
        code += f"\nconsole.log(JSON.stringify({expression}));"
        done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
        return json.loads(done.stdout)

    def test_an_event_says_its_direction(self) -> None:
        events = [
            {"genre": "seuil", "nom": "Bitcoin", "var_pct": 2},
            {"genre": "seuil", "nom": "NVIDIA", "var_pct": -1},
            {"genre": "ouverture", "nom": "CAC 40", "var_pct": 0.2},
            {"genre": "cloture", "nom": "CAC 40", "var_pct": -1.1},
        ]
        self.assertEqual(
            self._run(f"{json.dumps(events)}.map(liveEventTitle)"),
            [
                "Bitcoin dépasse +2 %",
                "NVIDIA passe sous -1 %",
                "CAC 40, ouverture à +0,2 %",
                "CAC 40, clôture à -1,1 %",
            ],
        )

    def test_the_arrivals_are_counted(self) -> None:
        self.assertEqual(
            self._run("[0, 1, 3].map(liveNewsCountText)"),
            [
                "Les nouvelles dépêches s’ajoutent ici",
                "Une nouvelle depuis ton arrivée",
                "3 nouvelles depuis ton arrivée",
            ],
        )


WATCH_STUBS = """
let clock = 1e12, tick = null, calls = 0;
Date.now = () => clock;
const setInterval = (run) => { tick = run; };
const document = { hidden: false };
const host = { isConnected: true, getClientRects: () => [1], querySelectorAll: () => [] };
console.error = () => {};
const fetch = (url, { signal }) => {
  calls++;
  if (calls > 1) return Promise.resolve({ ok: true, json: () => ({}) });
  return new Promise((resolve, reject) => {
    signal?.addEventListener('abort', () => reject(new Error('aborted')));
  });
};
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class WatchTest(unittest.TestCase):
    """What keeps the phone lit, and the view following."""

    def test_a_redrawn_page_starts_no_second_watch(self) -> None:
        code = (
            "let watches = 0; const setInterval = () => { watches++; };\n"
            "const matchMedia = () => ({ matches: false }); const STAGE_SCREEN = '';\n"
            + (ROOT / "src/js/core/04h-live.js").read_text(encoding="utf-8")
            + "\nrkBindLiveScreen(); rkBindLiveScreen(); console.log(watches);"
        )
        done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
        self.assertEqual(done.stdout.strip(), "1")

    def test_a_lost_request_is_dropped_and_sent_again(self) -> None:
        """The first request never ends: the view waited for it for ever."""
        code = (
            WATCH_STUBS
            + (ROOT / "src/js/core/04h-live.js").read_text(encoding="utf-8")
            + """
const badge = { textContent: '' };
let drawn = 0;
rkWatchLive({ host, url: '/live/news', everyMs: 20000, badge, draw: () => { drawn++; } });
const at = {};
(async () => {
  for (let second = 1; second <= 31; second++) {
    clock += 1000;
    tick();
    await new Promise((resolve) => setImmediate(resolve));
    at[second] = [calls, drawn, badge.textContent];
  }
  console.log(JSON.stringify([at[1], at[10], at[11], at[12], at[31]]));
})();
"""
        )
        done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
        self.assertEqual(
            json.loads(done.stdout),
            [
                [1, 0, ""],
                [1, 0, ""],
                [1, 0, "Lecture interrompue"],
                [2, 1, "En direct"],
                [2, 1, "En direct"],
            ],
        )


if __name__ == "__main__":
    unittest.main()
