#!/usr/bin/env python3
"""Characterization test of DashboardBuilder orchestration in build_site.py.

Synthetic `build.context` data is injected so the tests run offline with `python3 -I` without
reading personal stores. Covers `_parse_rfc2822_timestamp`, `_attach_sports_feeds`,
`assemble_themes`, `compute_pacing_state`, and optional tile error isolation.

python3 -I tests/test_build_site.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import sys
import time
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402
from core.paths import config_path  # noqa: E402

_CFG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
if "build.context" not in sys.modules:
    _ctx = types.ModuleType("build.context")
    _ctx.ROOT = ROOT
    _ctx.CONFIG = _CFG
    _ctx.DAY_DATA = {"date": "2026-11-24", "themes": [], "tuiles": []}
    _ctx.WEB_DATA = {"cours": [], "flux": {}, "erreurs": [], "genere_a": "2026-11-24T08:00"}
    _ctx.TITLES = _CFG["themes"]["titres"]
    _ctx.INCIDENTS = []
    _ctx.date_fr = _date_fr
    sys.modules["build.context"] = _ctx

import build_site  # noqa: E402
from build_pipeline import sports, themes  # noqa: E402
from core.models import LinkItem  # noqa: E402


def digest(value: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _fake_f1_feed() -> list:
    """Fixture entry `f1` of `_fake_web_feeds_by_source`."""
    return [
        {
            "titre": "GP Las Vegas : pole de Leclerc",
            "resume": "Qualifications serrées.",
            "lien": "https://f1.test/1",
            "date": "Tue, 24 Nov 2026 10:00:00 +0000",
            "image": "https://img.test/f1-1.jpg",
        },
        {
            "titre": "GP Las Vegas : stratégie pneus",
            "resume": "Analyse.",
            "lien": "https://f1.test/2",
            "date": "Tue, 24 Nov 2026 09:30:00 +0000",
            "image": "https://img.test/f1-2.jpg",
        },
    ]


def _fake_football_feed() -> list:
    """Fixture entry `foot` of `_fake_web_feeds_by_source`."""
    return [
        {
            "titre": "Rennes prépare Lyon",
            "resume": "Point effectif.",
            "lien": "https://eq.test/1",
            "date": "Tue, 24 Nov 2026 09:50:00 +0000",
            "image": "https://img.test/eq-1.jpg",
        },
        {
            "titre": "Ligue 1 : le programme",
            "resume": "Les affiches.",
            "lien": "https://eq.test/2",
            "date": "Tue, 24 Nov 2026 09:40:00 +0000",
            "image": "https://img.test/eq-2.jpg",
        },
        {
            "titre": "Doublon générique",
            "resume": "Ignoré.",
            "lien": "https://eq.test/dup",
            "date": "Tue, 24 Nov 2026 09:35:00 +0000",
            "image": "https://img.test/generic.jpg",
        },
        {
            "titre": "Rennes : retour d'un cadre",
            "resume": "Bonne nouvelle.",
            "lien": "https://eq.test/3",
            "date": "Tue, 24 Nov 2026 08:00:00 +0000",
            "image": "https://img.test/eq-3.jpg",
        },
    ]


def _fake_world_football_feed() -> list:
    """Fixture entry `foot_monde` of `_fake_web_feeds_by_source`."""
    return [
        {
            "titre": "Arsenal domine Chelsea",
            "resume": "Premier League.",
            "lien": "https://rmc.test/1",
            "date": "Tue, 24 Nov 2026 09:45:00 +0000",
            "image": "https://img.test/rmc-1.jpg",
        },
        {
            "titre": "Autre image générique",
            "resume": "Ignoré.",
            "lien": "https://rmc.test/dup",
            "date": "Tue, 24 Nov 2026 09:20:00 +0000",
            "image": "https://img.test/generic.jpg",
        },
        {
            "titre": "Real Madrid en tête",
            "resume": "Liga.",
            "lien": "https://rmc.test/2",
            "date": "Tue, 24 Nov 2026 07:00:00 +0000",
            "image": "https://img.test/rmc-2.jpg",
        },
    ]


def _fake_sport_feed() -> list:
    """Fixture entry `sport` of `_fake_web_feeds_by_source`."""
    return [
        {
            "titre": "Top 14 : Toulouse solide",
            "resume": "Rugby.",
            "lien": "https://sport.test/1",
            "flux": "Le Monde",
            "date": "Tue, 24 Nov 2026 09:10:00 +0000",
            "image": "https://img.test/rugby-1.jpg",
        }
    ]


def _fake_web_feeds_by_source() -> dict:
    """Fixture entry `flux` of `_fake_web_feeds`."""
    return {
        "f1": _fake_f1_feed(),
        "foot": _fake_football_feed(),
        "foot_monde": _fake_world_football_feed(),
        "sport": _fake_sport_feed(),
    }


def _fake_web_feeds() -> dict:
    """Build the RSS feeds (F1, Rennes, world football, sport) with duplicated generic images."""
    fake_web = {"flux": _fake_web_feeds_by_source()}
    return fake_web


def _feeds_noon() -> datetime.datetime:
    """Noon of the day of the fixture feeds: the wall only takes articles of the last three days."""
    return datetime.datetime(2026, 11, 24, 12, tzinfo=datetime.UTC)


class BuildSiteCharacterizationTests(unittest.TestCase):
    """DashboardBuilder orchestration: feed timestamps, sports feeds, theme assembly and the pacing state."""

    def setUp(self) -> None:
        self._old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()

    def tearDown(self) -> None:
        if self._old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._old_tz
        time.tzset()

    def test_parse_rfc2822_timestamp(self) -> None:
        self.assertEqual(build_site.parse_rfc2822_timestamp("Tue, 24 Nov 2026 10:00:00 +0000"), 1795514400.0)
        self.assertEqual(build_site.parse_rfc2822_timestamp("not a date"), 0)

    def test_attach_sports_feeds_orders_featured_and_extra_blocks(self) -> None:
        fake_web = _fake_web_feeds()
        football = {
            "id": "foot",
            "blocs": [
                {"type": "analyse", "titre": "Lecture"},
                {
                    "type": "liens",
                    "titre": "À lire",
                    "items": [{"titre": "Déjà là", "lien": "https://eq.test/existing", "date": "2026-11-24"}],
                },
                {"type": "table", "titre": "Classement Formule 1"},
            ],
        }
        builder = build_site.DashboardBuilder()
        with mock.patch.object(sports, "WEB_DATA", fake_web), mock.patch.object(sports, "paris_now", _feeds_noon):
            builder._attach_sports_feeds(football)
        self.assertEqual(
            [block["titre"] for block in football["blocs"]],
            ["À la une", "Lecture", "À lire · Football", "Classement Formule 1", "Actu Formule 1"],
        )
        self.assertEqual(digest(football), "f0aca3769ea02188")

    def test_football_articles_shuffle_is_fixed_for_the_day(self) -> None:
        """The À lire block keeps one order per day, and another day gives another order."""
        titles = [f"Article {n}" for n in range(8)]
        links = [
            LinkItem(title=t, summary=None, source="L'Équipe", date="", url=f"https://eq.test/{n}", image="https://i/x")
            for n, t in enumerate(titles)
        ]
        first = sports.shuffled_for_day(links, datetime.date(2026, 12, 1))
        self.assertEqual(first, sports.shuffled_for_day(links, datetime.date(2026, 12, 1)))
        self.assertEqual(sorted(i.url for i in first), sorted(i.url for i in links))
        self.assertNotEqual(first, sports.shuffled_for_day(links, datetime.date(2026, 12, 2)))

    def test_top_up_football_block_shuffles_the_illustrated_articles(self) -> None:
        links = [
            LinkItem(title=f"Une {n}", summary=None, source="L'Équipe", date="", url=f"https://eq.test/{n}", image="i")
            for n in range(6)
        ]
        block = {"type": "liens", "titre": "À lire", "items": []}
        sports._top_up_football_block([block], links, datetime.date(2026, 12, 1))
        self.assertEqual(block["titre"], "À lire · Football")
        order = [i["lien"] for i in block["items"]]
        self.assertEqual(sorted(order), sorted(i.url for i in links))
        again = {"type": "liens", "titre": "À lire", "items": []}
        sports._top_up_football_block([again], links, datetime.date(2026, 12, 1))
        self.assertEqual([i["lien"] for i in again["items"]], order)
        days = [datetime.date(2026, 12, 1) + datetime.timedelta(days=n) for n in range(5)]
        orders = set()
        for day in days:
            other = {"type": "liens", "titre": "À lire", "items": []}
            sports._top_up_football_block([other], links, day)
            orders.add(tuple(i["lien"] for i in other["items"]))
        self.assertGreater(len(orders), 1)

    def test_football_block_drops_imageless_items_when_a_photo_is_left(self) -> None:
        """A brief written before the feed kept only photos must not show imageless cards next to illustrated ones."""
        links = [
            LinkItem(
                title=f"Photo {n}",
                summary=None,
                source="RMC Sport",
                date="",
                url=f"https://rmc.test/{n}",
                image=f"https://i/{n}.jpg",
            )
            for n in range(sports.MIN_ILLUSTRATED_ITEMS)
        ]
        block = {
            "type": "liens",
            "titre": "À lire",
            "items": [{"titre": "Sans photo", "lien": "https://eq.test/old", "date": "", "image": None}],
        }
        sports._top_up_football_block([block], links, datetime.date(2026, 12, 1))
        self.assertEqual(len(block["items"]), sports.MIN_ILLUSTRATED_ITEMS)
        self.assertTrue(all(item.get("image") for item in block["items"]))

    def test_football_block_keeps_its_imageless_items_when_no_photo_exists(self) -> None:
        block = {
            "type": "liens",
            "titre": "À lire",
            "items": [{"titre": "Sans photo", "lien": "https://eq.test/old", "date": "", "image": None}],
        }
        sports._top_up_football_block([block], [], datetime.date(2026, 12, 1))
        self.assertEqual([item["lien"] for item in block["items"]], ["https://eq.test/old"])

    def test_football_feeds_keep_the_source_of_each_article(self) -> None:
        """RMC Sport and Le Monde articles of the foot feed are not labelled L'Équipe."""
        fake_web = {
            "flux": {
                "f1": [],
                "foot": [
                    {"titre": "RMC", "lien": "https://rmc.test/1", "date": "", "image": "i1", "flux": "RMC Sport"},
                    {"titre": "Monde", "lien": "https://lm.test/1", "date": "", "image": "i2", "flux": "Le Monde"},
                    {"titre": "Équipe", "lien": "https://eq.test/1", "date": "", "image": "i3", "flux": "L'Équipe"},
                ],
            }
        }
        with mock.patch.object(sports, "WEB_DATA", fake_web):
            football = sports._collect_feed_entries()["foot"]
        self.assertEqual(
            {item.url: item.source for _, item in football},
            {"https://rmc.test/1": "RMC Sport", "https://lm.test/1": "Le Monde", "https://eq.test/1": "L'Équipe"},
        )

    def test_the_wall_mixes_the_sports_and_the_lists_keep_the_rest(self) -> None:
        """Football does not cover the wall, and an article on the wall is not repeated in a list."""

        def article(name: str, hour: int, folder: str) -> dict:
            return {
                "titre": f"{name} raconte sa semaine",
                "lien": f"https://sport.test/{folder}/{name.lower()}_AV-1.html",
                "date": f"Tue, 24 Nov 2026 {hour:02d}:00:00 +0000",
                "image": f"https://i/{name}.jpg",
                "flux": "RMC Sport",
            }

        names = ("Alban", "Bruno", "Cyril", "Denis", "Edgar", "Fabien", "Gaston", "Hector", "Ismael", "Jules")
        fake_web = {
            "flux": {
                "foot": [article(name, 10 - rank // 5, "football/ligue-1") for rank, name in enumerate(names)],
                "f1": [article("Karim", 5, "f1")],
                "mma": [article("Lucien", 4, "sports-de-combat/mma")],
                "sport": [article("Martin", 3, "rugby/top-14"), article("Norbert", 2, "tennis")],
            }
        }
        football = {"id": "foot", "blocs": []}
        with mock.patch.object(sports, "WEB_DATA", fake_web), mock.patch.object(sports, "paris_now", _feeds_noon):
            sports.attach_sports_feeds(football)
        wall = next(block for block in football["blocs"] if block["titre"] == "À la une")["items"]
        self.assertEqual({item["sport"] for item in wall[:6]}, {"Ligue 1", "Formule 1", "MMA", "Rugby"})
        self.assertEqual(wall[0]["quand"], "2026-11-24T11:00")
        self.assertEqual({item["partie"] for item in wall}, {"foot", "f1", "omnisports", ""})

    def test_a_photo_two_feeds_share_for_one_article_is_not_a_generic_one(self) -> None:
        """Le Monde publishes some articles in two feeds: they lost their photo."""
        story = {"titre": "Une", "lien": "https://lm.test/1", "date": "", "image": "i1", "flux": "Le Monde"}
        logo = [{**story, "lien": f"https://lm.test/{n}", "image": "logo"} for n in (2, 3)]
        with mock.patch.object(sports, "WEB_DATA", {"flux": {"foot": [story, *logo], "sport": [dict(story)]}}):
            entries = sports._collect_feed_entries()
        self.assertEqual([item.url for _, item in entries["foot"]], ["https://lm.test/1"])
        self.assertEqual(entries["sport"], [])

    def test_the_reading_takes_what_its_feed_says_today(self) -> None:
        """An article the brief kept gets its short title and its sport, and leaves when it is on the wall."""
        fresh = {"titre": "Une", "lien": "https://eq.test/1?at=rss", "date": "", "image": "i1", "flux": "L'Équipe"}
        with mock.patch.object(sports, "WEB_DATA", {"flux": {"foot": [fresh]}}):
            entries = sports._collect_feed_entries()["foot"]
        items = [{"titre": "Une", "lien": "https://eq.test/1"}, {"titre": "Deux", "lien": "https://eq.test/2"}]
        block = {"type": "liens", "titre": "À lire", "items": items}
        sports._refresh_reading([block], entries, {"https://eq.test/2"})
        self.assertEqual([(item["court"], item["sport"]) for item in block["items"]], [("Une", "Football")])

    def test_assemble_themes_and_error_isolation(self) -> None:
        """Themes are assembled in the configured order, and a failing builder leaves the others intact."""
        builder = build_site.DashboardBuilder()
        builder.free_themes = {"a-traiter": {"id": "a-traiter", "titre": "Old", "blocs": []}}
        fake_cfg = {"themes": {"ordre": ["a-traiter", "sante", "forme", "pacing"]}, "pacing": {"palier": "1"}}
        fake_titles = {"a-traiter": "À traiter"}
        out = io.StringIO()
        added = {
            ident: lambda ident=ident: [{"id": ident, "blocs": []}] for ident in ("systeme", "tickets", "notifications")
        }
        with (
            mock.patch.object(themes, "CONFIG", fake_cfg),
            mock.patch.object(themes, "TITLES", fake_titles),
            mock.patch.object(themes, "build_health_theme", return_value={"id": "sante", "blocs": []}),
            mock.patch.object(
                themes,
                "split_fitness",
                return_value=({"id": "sante", "blocs": []}, {"id": "forme", "blocs": []}),
            ),
            mock.patch.object(themes, "enrich_garmin", side_effect=ValueError("garmin down")),
            mock.patch.object(themes, "build_pacing_theme", side_effect=OSError("pacing down")),
            mock.patch.object(themes, "theme_trips", return_value={"id": "deplacements", "blocs": []}),
            mock.patch.object(themes, "theme_music", return_value=None),
            mock.patch.object(themes, "gathered", return_value=added),
            redirect_stdout(out),
        ):
            builder.assemble_themes()
        self.assertEqual(digest([out.getvalue(), builder.themes]), "2916f58192c21b74")

    def test_disabled_travel_has_no_tab(self) -> None:
        with mock.patch("core.trips_store.TRIPS_ENABLED", False):
            self.assertIsNone(themes.theme_trips())

    def test_enabled_travel_restores_tab(self) -> None:
        with mock.patch("core.trips_store.TRIPS_ENABLED", True):
            self.assertEqual(themes.theme_trips()["id"], "deplacements")

    def test_compute_pacing_state_handles_failures(self) -> None:
        builder = build_site.DashboardBuilder()
        out = io.StringIO()
        with (
            mock.patch.object(themes, "refresh_pacing_state", side_effect=ValueError("bad pacing")),
            mock.patch.object(themes, "effort_recovery", side_effect=OSError("bad hr")),
            redirect_stdout(out),
        ):
            builder.compute_pacing_state()
        self.assertEqual(
            out.getvalue(),
            "pacing : état non calculé, bad pacing\nforme : cœur à allure facile non calculé, bad hr\n",
        )


if __name__ == "__main__":
    unittest.main()
