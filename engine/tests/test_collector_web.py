#!/usr/bin/env python3
"""Characterization test of collectors/web.py (quotes, RSS feeds, weather, TV guide), offline.

A fake `urlopen` serves a Yahoo Finance chart, RSS feeds (one with malformed XML), an Open-Meteo forecast and some
failures; the TV guide collector is replaced. The written `web-data.json`, the printed summary line (parsed by
refresh.py) and every degradation (one source failing is recorded in `erreurs`, the others go on) are frozen here
before the readability refactoring and must not change.

python3 -I tests/test_collector_web.py
"""

from __future__ import annotations

import atexit
import copy
import datetime
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
_DATA_DIR = tempfile.TemporaryDirectory(prefix="dashboard-web-")
atexit.register(_DATA_DIR.cleanup)
DATA = Path(_DATA_DIR.name)
os.environ["DASHBOARD_DATA"] = str(DATA)
os.environ["TZ"] = "Europe/Paris"
time.tzset()
sys.path.insert(0, str(ROOT))
from collectors import web  # noqa: E402

DAY = 86400
FIRST_DAY = int(datetime.datetime(2026, 8, 25, 12, tzinfo=datetime.UTC).timestamp())
CLOSES = [100.0 + index for index in range(90)]
CLOSES[10] = None
CHART = {
    "chart": {
        "result": [
            {
                "meta": {
                    "currency": "EUR",
                    "fullExchangeName": "Paris",
                    "regularMarketPrice": 200.0,
                    "regularMarketTime": FIRST_DAY + 89 * DAY,
                },
                "timestamp": [FIRST_DAY + index * DAY for index in range(90)],
                "indicators": {"quote": [{"close": CLOSES}]},
            }
        ]
    }
}
SHORT_CHART = {
    "chart": {
        "result": [
            {
                "meta": {},
                "timestamp": [FIRST_DAY],
                "indicators": {"quote": [{"close": [1.0]}]},
            }
        ]
    }
}


def rss(items: list[str]) -> bytes:
    """An RSS document wrapping the given item snippets."""
    return ("<?xml version='1.0'?><rss><channel>" + "".join(items) + "</channel></rss>").encode("utf-8")


def item(title: str, link: str, date: str, image: str | None = None, description: str = "Résumé &amp; suite") -> str:
    """One RSS item snippet, with an optional media image."""
    media = f'<media:content xmlns:media="http://search.yahoo.com/mrss/" url="{image}"/>' if image else ""
    return (
        f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate>"
        f"<description>&lt;b&gt;{description}&lt;/b&gt;</description>{media}</item>"
    )


FEED_ACTU = rss(
    [
        item("Premier & dernier", "https://a/1", "Mon, 23 Nov 2026 10:00:00 +0100", "https://img/same.jpg"),
        item("Deuxième", "https://a/2", "Mon, 23 Nov 2026 11:00:00 +0100", "https://img/same.jpg"),
        item("Troisième", "https://a/3", "Mon, 23 Nov 2026 12:00:00 +0100", "https://img/own.jpg", 'alt="logo" x'),
    ]
)
FEED_SPORT_A = rss(
    [
        item("A1", "https://s/1", "Mon, 23 Nov 2026 09:00:00 +0100"),
        item("A2", "https://s/2", "Tue, 24 Nov 2026 09:00:00 +0100"),
        item("Cassé", "https://s/3", "pas une date"),
    ]
)
FEED_SPORT_B = rss([item("B1 doublon", "https://s/1", "Mon, 23 Nov 2026 09:00:00 +0100")])
FORECAST = {
    "hourly": {
        "time": ["2026-11-24T08:00", "2026-11-24T09:00", "2026-11-25T08:00"],
        "temperature_2m": [4.4, 5.5, 6.6],
        "precipitation_probability": [10, 20, 30],
        "precipitation": [0.0, 0.1, 0.2],
        "weather_code": [0, 61, 999],
        "wind_speed_10m": [11.2, 12.7, 3.0],
    },
    "daily": {
        "time": ["2026-11-24", "2026-11-25"],
        "temperature_2m_min": [2.2, 3.3],
        "temperature_2m_max": [8.8, 9.9],
        "precipitation_probability_max": [40, 50],
        "precipitation_sum": [1.5, 2.5],
        "weather_code": [61, 999],
        "sunrise": ["2026-11-24T08:11", "2026-11-25T08:12"],
        "sunset": ["2026-11-24T17:20", "2026-11-25T17:19"],
    },
}
CONFIG = {
    "finances": {
        "lignes": [{"symbole": "AAA", "nom": "Alpha", "classe": "action", "logo": "a.png", "autre": 1}],
        "indices": [{"symbole": "TOOSHORT"}, {"symbole": "DOWN"}],
    },
    "flux": {
        "actu": {"url": "https://news.test/actu.xml", "max": 2},
        "sport": {"urls": ["https://www.lequipe.fr/a.xml", "https://rmcsport.bfmtv.com/b.xml", "https://down.test/c"]},
        "seul": {"url": "https://down.test/solo"},
    },
    "meteo": {"latitude": 45.7, "longitude": 4.8, "ville": "Lyon"},
    "tv": {"chaines": ["x"]},
}


class _Response(io.BytesIO):
    """`urlopen` response stand-in usable as a context manager."""

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _fake_urlopen(request: object, timeout: float = 0) -> _Response:
    """`urlopen` stand-in answering quote charts, forecast and RSS feeds by URL; anything else is unreachable."""
    url = request.full_url
    if "TOOSHORT" in url:
        return _Response(json.dumps(SHORT_CHART).encode())
    if "finance/chart/AAA" in url:
        return _Response(json.dumps(CHART).encode())
    if "open-meteo" in url:
        return _Response(json.dumps(FORECAST).encode())
    routes = {
        "news.test/actu.xml": FEED_ACTU,
        "lequipe.fr/a.xml": FEED_SPORT_A,
        "rmcsport.bfmtv.com/b.xml": FEED_SPORT_B,
    }
    for key, body in routes.items():
        if key in url:
            return _Response(body)
    raise urllib.error.URLError(f"unreachable {url.split('/')[2]}")


def _fake_datetime() -> types.SimpleNamespace:
    """A `datetime` module stand-in frozen at the test moment."""

    class FakeDateTime(datetime.datetime):
        """`datetime.datetime` whose `now()` is the frozen test moment."""

        @classmethod
        def now(cls, tz: object = None) -> datetime.datetime:
            return datetime.datetime(2026, 11, 24, 10, 30)

    return types.SimpleNamespace(date=datetime.date, datetime=FakeDateTime, timedelta=datetime.timedelta)


def run_main(config: dict, *, tv: object = None, default_feeds: dict | None = None) -> dict:
    """Run web.main() on `config` against the fake network; returns the written file and the printed line."""
    stale = DATA / "stores" / "web-data.json"
    if stale.exists():
        stale.unlink()
    out = io.StringIO()
    tv_collector = tv if callable(tv) else (lambda cfg, **kwargs: {"emissions": ["x"]})
    with (
        mock.patch.object(web, "CONFIG", config),
        mock.patch.object(web, "DEFAULT_FEEDS", default_feeds or {}),
        mock.patch.object(web.urllib.request, "urlopen", _fake_urlopen),
        mock.patch.object(web, "collect_tv_schedule", tv_collector),
        mock.patch.object(web, "datetime", _fake_datetime()),
        redirect_stdout(out),
    ):
        result = web.main()
    data = json.loads(stale.read_text(encoding="utf-8"))
    return {"result": result, "stdout": out.getvalue(), "data": data}


def _chart(prices: list[float | None], splits: dict | None = None) -> bytes:
    """A Yahoo answer with one price per day, and its splits."""
    result = {
        "meta": {"currency": "EUR"},
        "timestamp": [FIRST_DAY + index * DAY for index in range(len(prices))],
        "indicators": {"quote": [{"close": prices}]},
        "events": {"splits": splits or {}},
    }
    return json.dumps({"chart": {"result": [result]}}).encode()


class QuoteHistoryTest(unittest.TestCase):
    """The histories of a quote: splits applied, gaps filled, saved data kept when a read fails."""

    def _fetch(self, answers: dict[str, bytes], saved: dict, errors: list[str]) -> dict:
        """fetch_quote on answers given by Yahoo range; a range without answer is unreachable."""

        def http_get(url: str) -> bytes:
            span = url.split("range=")[1].split("&")[0]
            if span not in answers:
                raise urllib.error.URLError("down")
            return answers[span]

        with mock.patch.object(web, "http_get_bytes", http_get):
            return web.fetch_quote("AAA", "2026-11-24", saved, errors)

    def test_unapplied_split_does_not_read_as_a_fall(self) -> None:
        splits = {"1": {"date": FIRST_DAY + 4 * DAY, "numerator": 60.0, "denominator": 1.0}}
        quote = self._fetch({"1y": _chart([300.0, 306.0, 5.0, 5.1], splits)}, {}, [])
        self.assertEqual(quote["var_3m_pct"], 2.0)
        self.assertEqual(quote["plus_haut_3m"], 5.1)
        self.assertEqual(quote["historique"]["annee"][0], ["2026-08-25", 5.0])

    def test_a_split_without_a_ratio_is_ignored(self) -> None:
        splits = {
            "1": {"date": FIRST_DAY + DAY, "numerator": 60.0, "denominator": 0},
            "2": {"date": FIRST_DAY + DAY, "denominator": 1.0},
        }
        quote = self._fetch({"1y": _chart([100.0, 110.0], splits)}, {}, [])
        self.assertEqual(quote["var_jour_pct"], 10.0)

    def test_day_change_compares_with_the_day_before_even_without_close(self) -> None:
        answers = {"1y": _chart([100.0, None, 110.0]), "7d": _chart([100.0, 105.0, 110.0])}
        self.assertEqual(self._fetch(answers, {}, [])["var_jour_pct"], 4.76)

    def test_an_old_gap_is_filled_by_the_60_day_read_only_then(self) -> None:
        gap = {"1y": _chart([100.0, *[None] * 10, 120.0])}
        short = _chart([100.0] * 12)
        long = _chart([100.0, *[110.0] * 10, 120.0])
        quote = self._fetch({**gap, "7d": short, "60d": long}, {}, [])
        self.assertEqual(quote["var_jour_pct"], 9.09)
        self.assertEqual(len(quote["historique"]["annee"]), 12)
        recent = {"1y": _chart([100.0, None, 120.0]), "60d": long}
        errors: list[str] = []
        self._fetch(recent, {}, errors)
        self.assertIn("(7d)", errors[0])

    def test_filled_days_stay_when_the_next_intraday_read_fails(self) -> None:
        daily = _chart([100.0, *[None] * 10, 120.0])
        intraday = _chart([100.0, *[110.0] * 10, 120.0])
        first = self._fetch({"1y": daily, "60d": intraday}, {}, [])
        second = self._fetch({"1y": daily}, first["historique"], [])
        self.assertEqual(second["historique"]["annee"], first["historique"]["annee"])
        self.assertEqual(second["var_jour_pct"], first["var_jour_pct"])

    def test_stored_intraday_stays_a_week_after_a_long_read(self) -> None:
        answers = {"1y": _chart([100.0, *[None] * 10, 120.0]), "60d": _chart([100.0] * 12)}
        stored = self._fetch(answers, {}, [])["historique"]["intraday"]
        first, last = (datetime.datetime.fromisoformat(stored[i][0]) for i in (0, -1))
        self.assertEqual((last - first).days, 7)

    def test_failed_histories_keep_the_saved_ones(self) -> None:
        saved = {
            "intraday": [["2026-08-24T10:00", 1.0]],
            "cinq_ans": [["2022-01-01", 2.0]],
            "cinq_ans_du": "2026-11-23",
        }
        errors: list[str] = []
        history = self._fetch({"1y": _chart([1.0, 2.0])}, saved, errors)["historique"]
        self.assertEqual(history["intraday"], saved["intraday"])
        self.assertEqual((history["cinq_ans"], history["cinq_ans_du"]), (saved["cinq_ans"], "2026-11-23"))
        self.assertEqual(len(errors), 2)
        self.assertTrue(all(error.startswith("historique AAA") for error in errors))

    def test_five_years_read_once_a_day(self) -> None:
        saved = {"cinq_ans": [["2022-01-01", 2.0]], "cinq_ans_du": "2026-11-24"}
        answers = {"1y": _chart([1.0, 2.0]), "7d": _chart([1.0, 2.0]), "5y": _chart([9.0, 9.0])}
        self.assertEqual(self._fetch(answers, saved, [])["historique"]["cinq_ans"], saved["cinq_ans"])


class UserAgentTest(unittest.TestCase):
    def test_hosts_that_refuse_a_browser_get_a_plain_user_agent(self) -> None:
        """api.jolpi.ca answers 403 to a browser's User-Agent (F1 sessions); the others keep it."""
        sent: dict[str, str | None] = {}

        def record(request: urllib.request.Request, timeout: float = 0) -> _Response:
            sent[request.full_url] = request.get_header("User-agent")
            return _Response(b"{}")

        with mock.patch.object(web.urllib.request, "urlopen", record):
            web.http_get_bytes("https://api.jolpi.ca/ergast/f1/current.json")
            web.http_get_bytes("https://xmltvfr.fr/xmltv/xmltv.xml.gz")
        self.assertEqual(sent["https://api.jolpi.ca/ergast/f1/current.json"], web.PLAIN_UA["User-Agent"])
        self.assertEqual(sent["https://xmltvfr.fr/xmltv/xmltv.xml.gz"], web.UA["User-Agent"])


class WebCollectorTest(unittest.TestCase):
    """Quotes, RSS feeds, weather and TV guide collected, with their failures recorded."""

    def test_every_source_is_collected_and_failures_are_recorded(self) -> None:
        run = run_main(copy.deepcopy(CONFIG))
        data = run["data"]
        self.assertIsNone(run["result"])
        self.assertEqual(data["genere_a"], "2026-11-24T10:30")
        self.assertEqual([quote["symbole"] for quote in data["cours"]], ["AAA"])
        self.assertEqual(
            data["erreurs"],
            [
                "cours TOOSHORT : série trop courte",
                "cours DOWN : <urlopen error unreachable query1.finance.yahoo.com>",
                "flux sport (down.test) : <urlopen error unreachable down.test>",
                "flux seul : <urlopen error unreachable down.test>",
            ],
        )
        self.assertEqual(data["tv"], {"emissions": ["x"]})
        self.assertEqual(run["stdout"], f"1 cours, 5 titres (actu 2, sport 3), erreurs : {data['erreurs']}\n")

    def test_written_store_keeps_its_key_order(self) -> None:
        data = run_main(copy.deepcopy(CONFIG))["data"]
        for quote in data["cours"]:
            del quote["historique"]  # covered by QuoteHistoryTest
        text = json.dumps(data, ensure_ascii=False)  # key order matters: no sort_keys
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], "521938b1f522835c")

    def test_quote_figures(self) -> None:
        """A quote keeps its symbol, currency, place, last price, time, daily change, name, class and logo."""
        quote = run_main(copy.deepcopy(CONFIG))["data"]["cours"][0]
        self.assertEqual(
            {key: quote[key] for key in quote if key not in ("serie", "historique")},
            {
                "symbole": "AAA",
                "devise": "EUR",
                "place": "Paris",
                "dernier": 200.0,
                "horodatage": "2026-11-22T13:00",
                "var_jour_pct": 6.38,
                "var_1m_pct": 25.79,
                "var_3m_pct": 100.0,
                "plus_haut_3m": 189.0,
                "plus_bas_3m": 100.0,
                "nom": "Alpha",
                "classe": "action",
                "logo": "a.png",
            },
        )
        self.assertEqual(len(quote["serie"]), 89)
        self.assertEqual(quote["serie"][0], ["2026-08-25", 100.0])

    def test_a_feed_of_the_code_is_read_unless_the_configuration_has_its_own(self) -> None:
        """The live server keeps its configuration across deployments: a new feed cannot wait for it."""
        self.assertEqual(set(web.DEFAULT_FEEDS), {"mma"})
        source = next(iter(CONFIG["flux"].values()))
        default = {"mma": copy.deepcopy(source), "seul": copy.deepcopy(source)}
        feeds = run_main(copy.deepcopy(CONFIG), default_feeds=default)["data"]["flux"]
        self.assertEqual(len(feeds["mma"]), 2)
        self.assertNotIn("seul", feeds)  # the configured address, which is down, not the one of the code

    def test_feeds_clean_text_drop_shared_images_and_merge_sources(self) -> None:
        feeds = run_main(copy.deepcopy(CONFIG))["data"]["flux"]
        first = feeds["actu"][0]
        self.assertEqual(first["titre"], "Premier & dernier")
        self.assertEqual(first["resume"], "Résumé & suite")
        self.assertEqual([entry["image"] for entry in feeds["actu"]], [None, None])
        self.assertEqual([entry["lien"] for entry in feeds["sport"]], ["https://s/2", "https://s/1", "https://s/3"])
        self.assertEqual([entry["flux"] for entry in feeds["sport"]], ["L'Équipe", "L'Équipe", "L'Équipe"])
        self.assertNotIn("seul", feeds)

    def test_weather(self) -> None:
        """The forecast gives the city, each day's figures and labels, and its hours."""
        weather = run_main(copy.deepcopy(CONFIG))["data"]["meteo"]
        self.assertEqual(weather["ville"], "Lyon")
        self.assertEqual(weather["releve_a"], "2026-11-24T10:30")
        first, second = weather["jours"]
        self.assertEqual(first["libelle"], "pluie faible")
        self.assertEqual(second["libelle"], "variable")
        self.assertEqual((first["tmin"], first["tmax"], first["lever"], first["coucher"]), (2, 9, "08:11", "17:20"))
        self.assertEqual(
            first["heures"][1],
            {
                "h": "09:00",
                "jour": "2026-11-24",
                "t": 6,
                "t_exact": 5.5,
                "p": 20,
                "mm": 0.1,
                "code": 61,
                "vent": 13,
            },
        )
        self.assertEqual(len(second["heures"]), 1)

    def test_weather_covers_the_week_and_only_the_first_days_keep_their_hours(self) -> None:
        """Seven days are requested for the home strip; the far days carry no hour."""
        days = [f"2026-11-{24 + i}" for i in range(web.FORECAST_DAYS)]
        forecast = {
            "hourly": {
                "time": [f"{day}T08:00" for day in days],
                "temperature_2m": [4.4] * len(days),
                "precipitation_probability": [10] * len(days),
                "precipitation": [0.0] * len(days),
                "weather_code": [0] * len(days),
                "wind_speed_10m": [11.2] * len(days),
            },
            "daily": {
                "time": days,
                "temperature_2m_min": [2.2] * len(days),
                "temperature_2m_max": [8.8] * len(days),
                "precipitation_probability_max": [40] * len(days),
                "precipitation_sum": [1.5] * len(days),
                "weather_code": [3] * len(days),
                "sunrise": [f"{day}T08:11" for day in days],
                "sunset": [f"{day}T17:20" for day in days],
            },
        }
        urls: list[str] = []

        def fake_get(url: str) -> bytes:
            urls.append(url)
            return json.dumps(forecast).encode()

        with mock.patch.object(web, "http_get_bytes", fake_get):
            weather = web.fetch_weather(CONFIG["meteo"])
        self.assertIn("forecast_days=7", urls[0])
        self.assertEqual([day["date"] for day in weather["jours"]], days)
        self.assertEqual([len(day["heures"]) for day in weather["jours"]], [1, 1, 1, 0, 0, 0, 0])

    def test_weather_failure_keeps_the_last_successful_forecast(self) -> None:
        """A temporary provider error does not erase the previously saved weather section."""
        saved = DATA / "stores" / "web-data.json"
        saved.parent.mkdir(parents=True, exist_ok=True)
        previous = {"ville": "Lyon", "jours": [{"date": "2026-11-24", "tmax": 9}]}
        saved.write_text(json.dumps({"meteo": previous}), encoding="utf-8")

        def fail_weather(request: object, timeout: float = 0) -> _Response:
            if "open-meteo" in request.full_url:
                raise urllib.error.HTTPError(request.full_url, 503, "unavailable", None, None)
            return _fake_urlopen(request, timeout)

        out = io.StringIO()
        with (
            mock.patch.object(web, "CONFIG", copy.deepcopy(CONFIG)),
            mock.patch.object(web.urllib.request, "urlopen", fail_weather),
            mock.patch.object(web, "collect_tv_schedule", lambda cfg, **kwargs: {"emissions": []}),
            mock.patch.object(web, "datetime", _fake_datetime()),
            redirect_stdout(out),
        ):
            web.main()

        data = json.loads(saved.read_text(encoding="utf-8"))
        self.assertEqual(data["meteo"], previous)
        self.assertTrue(any(error.startswith("météo : HTTP Error 503") for error in data["erreurs"]))

    def test_tv_failure_falls_back_to_the_saved_guide(self) -> None:
        def failing(cfg: object, **kwargs: object) -> None:
            raise urllib.error.URLError("xmltv down")

        (DATA / "stores").mkdir(parents=True, exist_ok=True)
        saved = DATA / "stores" / "programme-tv.json"
        saved.write_text(json.dumps({"emissions": ["saved"]}), encoding="utf-8")
        data = run_main(copy.deepcopy(CONFIG), tv=failing)["data"]
        self.assertEqual(data["tv"], {"emissions": ["saved"]})
        self.assertEqual(data["erreurs"][-1], "programme tv : <urlopen error xmltv down>")
        saved.unlink()
        self.assertNotIn("tv", run_main(copy.deepcopy(CONFIG), tv=failing)["data"])

    def test_optional_sections_are_skipped(self) -> None:
        config = {"finances": {"lignes": [], "indices": []}, "flux": {}}
        run = run_main(config)
        self.assertEqual(run["data"]["cours"], [])
        self.assertEqual(run["stdout"], "0 cours, 0 titres (), erreurs : aucune\n")
        self.assertNotIn("meteo", run["data"])
        self.assertNotIn("tv", run["data"])

    def test_http_get_bytes_accepts_the_timeout_keyword_the_tv_collector_passes(self) -> None:
        seen: list[float] = []

        def capture(request: object, timeout: float = 0) -> _Response:
            seen.append(timeout)
            return _Response(b"ok")

        with mock.patch.object(web.urllib.request, "urlopen", capture):
            self.assertEqual(web.http_get_bytes("https://example.org/x", timeout_s=90), b"ok")
            self.assertEqual(web.http_get_bytes("https://example.org/x"), b"ok")
        self.assertEqual(seen, [90, web.HTTP_TIMEOUT_S])

    def test_pubdate_and_feed_names(self) -> None:
        """Feed publication dates become timestamps (0 when unreadable) and feed URLs become names."""
        expected = datetime.datetime(2026, 11, 23, 9, 0, tzinfo=datetime.UTC).timestamp()
        self.assertEqual(web.pubdate_timestamp("Mon, 23 Nov 2026 10:00:00 +0100"), expected)
        self.assertEqual(web.pubdate_timestamp("nope"), 0.0)
        self.assertEqual(web.pubdate_timestamp(None), 0.0)
        self.assertEqual(web.feed_name("https://www.lemonde.fr/rss"), "Le Monde")
        self.assertEqual(web.feed_name("https://www.exemple.org/x"), "exemple.org")

    def test_images_only_source_drops_imageless_articles_from_every_url(self) -> None:
        """`images_uniquement` keeps only the articles with a picture, whichever feed of the source they come from."""
        feeds = {
            "https://a.test/rss": [{"titre": "Sans photo", "lien": "https://a.test/1", "image": None, "date": ""}],
            "https://b.test/rss": [
                {"titre": "Avec photo", "lien": "https://b.test/2", "image": "https://i/2.jpg", "date": ""}
            ],
        }
        source = {"urls": list(feeds), "max": 40, "images_uniquement": True}
        errors: list[str] = []
        with mock.patch.object(web, "fetch_feed", side_effect=lambda url, maximum: feeds[url]):
            batch = web.fetch_feeds(source, errors, "foot")
        self.assertEqual([entry["lien"] for entry in batch], ["https://b.test/2"])
        self.assertEqual(batch[0]["flux"], web.feed_name("https://b.test/rss"))
        self.assertEqual(errors, [])

    def test_sources_without_the_flag_keep_imageless_articles(self) -> None:
        feeds = {"https://a.test/rss": [{"titre": "Sans photo", "lien": "https://a.test/1", "image": None, "date": ""}]}
        with mock.patch.object(web, "fetch_feed", side_effect=lambda url, maximum: feeds[url]):
            batch = web.fetch_feeds({"url": "https://a.test/rss"}, [], "actu")
        self.assertEqual([entry["lien"] for entry in batch], ["https://a.test/1"])


if __name__ == "__main__":
    unittest.main()
