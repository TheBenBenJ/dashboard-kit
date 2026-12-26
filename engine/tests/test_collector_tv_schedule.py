#!/usr/bin/env python3
"""Characterization test of the sports TV schedule collector (collectors/tv_schedule.py).

External sources (xmltvfr.fr, LFP, ESPN, Jolpica F1, IJF judo) are replaced by deterministic offline fakes,
and the clock is frozen to Europe/Paris. Whole collection passes (LFP mode, ESPN fallback, cache reuse,
replay/non-live filtering, and source-error tolerance) are hash-frozen before refactoring.

python3 -I tests/test_collector_tv_schedule.py
"""

from __future__ import annotations

import datetime
import gzip
import hashlib
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors import tv_schedule  # noqa: E402
from collectors.sports.tv_schedule.model import ParsedProgram  # noqa: E402


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 21)  # Saturday


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 21, 9, 0, 0, tzinfo=tz)


FAKE_DATETIME = types.SimpleNamespace(
    UTC=datetime.UTC,
    date=FixedDate,
    datetime=FixedDateTime,
    timedelta=datetime.timedelta,
)

TV_CFG = {
    "url": "https://xmltv.test/guide.xml.gz",
    "jours": 3,
    "max_par_jour": 14,
    "chaines": ["Canal+", "beIN Sports 1", "Eurosport 1", "RMC Sport 1", "Ligue 1+"],
    "sports": ["Football", "Rugby", "Formule 1", "Tennis", "MMA", "Judo", "Ski alpin", "Basket-ball"],
    "exclure_categories": ["Documentaire"],
    "fenetre": ["11:00", "23:30"],
    "fenetres_sport": {"MMA": ["17:00", "05:00"]},
    "heure_min_semaine": {"Football": "18:00"},
    "vedettes": ["Rennes", "PSG", "Verstappen"],
    "mma_francais": ["Baki", "Ciryl Gane"],
}

APP_CONFIG = {"foot": {"equipes": ["PSG", "Marseille"]}}

XMLTV_DOC = """<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="c1"><display-name>Canal+</display-name></channel>
  <channel id="c2"><display-name>beIN Sports 1</display-name></channel>
  <channel id="c3"><display-name>Eurosport 1</display-name></channel>
  <channel id="c4"><display-name>RMC Sport 1</display-name></channel>
  <channel id="c5"><display-name>Ligue 1+</display-name></channel>
  <programme start="20261121210000 +0100" stop="20261121230000 +0100" channel="c5">
    <title>Football : Ligue 1 | Rennes / Lyon</title>
    <sub-title>12e journée</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <desc>En direct du Roazhon Park le 21 novembre.</desc>
  </programme>
  <programme start="20261121160000 +0100" stop="20261121180000 +0100" channel="c1">
    <title>Football : Premier League | Arsenal / Chelsea</title>
    <sub-title>Premier League - 12e journée</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <desc>Choc anglais.</desc>
  </programme>
  <programme start="20261121140000 +0100" stop="20261121160000 +0100" channel="c1">
    <title>Football : Premier League | Liverpool / Everton</title>
    <sub-title>Premier League</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <previously-shown/>
    <desc>Rediffusion.</desc>
  </programme>
  <programme start="20261121150000 +0100" stop="20261121163000 +0100" channel="c1">
    <title>Formule 1 : Grand Prix de Las Vegas</title>
    <sub-title>Qualifications</sub-title>
    <category>Sport</category>
    <category>Formule 1</category>
    <desc>Séance de qualifications.</desc>
  </programme>
  <programme start="20261121190000 +0100" stop="20261121203000 +0100" channel="c1">
    <title>Formule 1 : Grand Prix de Las Vegas</title>
    <sub-title>Qualifications</sub-title>
    <category>Sport</category>
    <category>Formule 1</category>
    <desc>Rediffusion tardive.</desc>
  </programme>
  <programme start="20261121200000 +0100" stop="20261121230000 +0100" channel="c4">
    <title>MMA : UFC 320</title>
    <sub-title>Main Card avec Ciryl Gane</sub-title>
    <category>Sport</category>
    <category>MMA</category>
    <desc>Soirée UFC en direct.</desc>
  </programme>
  <programme start="20261121130000 +0100" stop="20261121140000 +0100" channel="c4">
    <title>MMA : UFC 320</title>
    <sub-title>La pesée officielle</sub-title>
    <category>Sport</category>
    <category>MMA</category>
    <desc>Pesée des combattants.</desc>
  </programme>
  <programme start="20261121143000 +0100" stop="20261121163000 +0100" channel="c3">
    <title>Tennis : Tournoi ATP de Bâle</title>
    <sub-title>Demi-finale</sub-title>
    <category>Sport</category>
    <category>Tennis</category>
    <desc>Match ATP.</desc>
  </programme>
  <programme start="20261121120000 +0100" stop="20261121133000 +0100" channel="c3">
    <title>Judo : Grand Slam de Tokyo</title>
    <sub-title>Finales</sub-title>
    <category>Sport</category>
    <category>Judo</category>
    <desc>Compétition internationale.</desc>
  </programme>
  <programme start="20261121170000 +0100" stop="20261121180000 +0100" channel="c2">
    <title>Football : Résumé de la semaine</title>
    <sub-title>Best of</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <desc>Temps forts.</desc>
  </programme>
  <programme start="20261121160500 +0100" stop="20261121180500 +0100" channel="c2">
    <title>Football : Premier League | Arsenal / Chelsea</title>
    <sub-title>Premier League - 12e journée</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <desc>Co-diffusion.</desc>
  </programme>
  <programme start="20261121113000 +0100" stop="20261121123000 +0100" channel="c3">
    <title>Ski alpin : Descente de Val d'Isère</title>
    <sub-title>1re manche</sub-title>
    <category>Sport</category>
    <category>Ski alpin</category>
    <desc>Épreuve de coupe du monde.</desc>
  </programme>
  <programme start="20261121093000 +0100" stop="20261121103000 +0100" channel="c2">
    <title>Rugby : Top 14 | Toulouse / Bordeaux</title>
    <sub-title>Top 14 - 10e journée</sub-title>
    <category>Sport</category>
    <category>Rugby</category>
    <desc>Trop tôt pour un direct.</desc>
  </programme>
  <programme start="20261122150000 +0100" stop="20261122170000 +0100" channel="c1">
    <title>Football : Ligue 1 | PSG / Marseille</title>
    <sub-title>12e journée</sub-title>
    <category>Sport</category>
    <category>Football</category>
    <desc>Classique le 20 novembre.</desc>
  </programme>
</tv>
"""

LFP_MATCHES = [
    {
        "date": "2026-11-21",
        "heure": "21:00",
        "debut": "2026-11-21T20:00:00Z",
        "journee": 12,
        "etat": "scheduled",
        "chaines": ["Ligue 1+"],
        "domicile": {"court": "Rennes", "noms": ["Rennes", "Stade Rennais"], "logo": "srfc.png"},
        "exterieur": {"court": "Lyon", "noms": ["Lyon", "OL"], "logo": "ol.png"},
    },
    {
        "date": "2026-11-22",
        "heure": "20:45",
        "debut": "2026-11-22T19:45:00Z",
        "journee": 12,
        "etat": "scheduled",
        "chaines": ["DAZN"],
        "domicile": {"court": "PSG", "noms": ["PSG", "Paris Saint-Germain"], "logo": "psg.png"},
        "exterieur": {"court": "Marseille", "noms": ["Marseille", "OM"], "logo": "om.png"},
    },
]

ESPN_PREMIER_LEAGUE = {
    "leagues": [{"calendarStartDate": "2026-08-10T00:00Z", "calendarEndDate": "2027-05-30T23:59Z"}],
    "events": [
        {
            "date": "2026-11-21T15:00Z",
            "competitions": [
                {
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "Arsenal"}},
                        {"homeAway": "away", "team": {"displayName": "Chelsea"}},
                    ]
                }
            ],
        }
    ],
}

ESPN_LIGUE1 = {
    "events": [
        {
            "date": "2026-11-21T20:00Z",
            "competitions": [
                {
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "Rennes"}},
                        {"homeAway": "away", "team": {"displayName": "Lyon"}},
                    ]
                }
            ],
        }
    ]
}

ESPN_UFC = {
    "leagues": [
        {
            "calendar": [
                {
                    "startDate": "2026-11-21T18:00Z",
                    "endDate": "2026-11-22T02:00Z",
                    "label": "UFC 320: Paris",
                }
            ]
        }
    ]
}

JOLPICA_F1 = {
    "MRData": {
        "RaceTable": {
            "Races": [
                {
                    "date": "2026-11-22",
                    "time": "20:00:00Z",
                    "Qualifying": {"date": "2026-11-21", "time": "14:00:00Z"},
                }
            ]
        }
    }
}

ESPN_ATP = {"events": [{"name": "ATP Finals", "venue": {"displayName": "Turin"}}]}
IJF_COMPETITIONS = [{"city": "Tokyo", "date_from": "2026/12/05", "date_to": "2026/12/06"}]


def make_router(failing: tuple[str, ...] = ()) -> Callable[..., bytes]:
    """URL router answering the XMLTV and ESPN sources; `failing` fragments behave like unreachable servers."""
    xml_bytes = gzip.compress(XMLTV_DOC.encode("utf-8"))

    def fetch(url: str, timeout_s: int = 20) -> bytes:
        if any(marker in url for marker in failing):
            raise urllib.error.URLError("down")
        if url.endswith("guide.xml.gz"):
            return xml_bytes
        if "mma/ufc" in url:
            return json.dumps(ESPN_UFC).encode("utf-8")
        if "mma/pfl" in url:
            return json.dumps({"leagues": [{"calendar": []}]}).encode("utf-8")
        if "soccer/fra.1" in url:
            return json.dumps(ESPN_LIGUE1 if "20261121" in url else {"events": []}).encode("utf-8")
        if "soccer/eng.1" in url:
            return json.dumps(ESPN_PREMIER_LEAGUE if "20261121" in url else {"events": []}).encode("utf-8")
        if "jolpi.ca" in url:
            return json.dumps(JOLPICA_F1).encode("utf-8")
        if "tennis/atp" in url:
            return json.dumps(ESPN_ATP).encode("utf-8")
        if "tennis/wta" in url:
            return json.dumps({"events": []}).encode("utf-8")
        if "data.ijf.org" in url:
            return json.dumps(IJF_COMPETITIONS).encode("utf-8")
        return json.dumps({"events": []}).encode("utf-8")

    return fetch


def digest(value: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class TvScheduleCharacterizationTests(unittest.TestCase):
    """Whole passes of the TV schedule collector: XMLTV, ESPN and calendars, healthy or failing."""

    def setUp(self) -> None:
        self._old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        patcher = mock.patch("collectors.shared.incident_log.record_incident")
        self.record_incident = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        if self._old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self._old_tz
        time.tzset()

    def _run_pass(
        self,
        failing: tuple[str, ...] = (),
        lfp_fails: bool = False,
        seed_agenda: bool = True,
        corrupt_cache: bool = False,
    ) -> dict:
        """Collect twice in a scratch root (the second time from the cache) and return the first result."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stores = root / "data" / "stores"
            stores.mkdir(parents=True, exist_ok=True)
            if seed_agenda:
                (stores / "sport-agenda.json").write_text(
                    json.dumps({"mma": {"suivis": [{"nom": "Ciryl Gane"}]}}), encoding="utf-8"
                )
            if corrupt_cache:
                (stores / "programme-tv.json").write_text("{broken json", encoding="utf-8")

            def matches_around(before: int = 1, after: int = 1) -> tuple[list[dict[str, Any]], int]:
                if lfp_fails:
                    raise OSError("lfp unavailable")
                return (LFP_MATCHES, 12)

            with (
                mock.patch.object(tv_schedule, "datetime", FAKE_DATETIME),
                mock.patch("core.lfp.matches_around", side_effect=matches_around),
            ):
                result = tv_schedule.collect_tv_schedule(
                    TV_CFG, fetch_url=make_router(failing), root=root, config=APP_CONFIG
                )
                cached = tv_schedule.collect_tv_schedule(
                    TV_CFG,
                    fetch_url=make_router(failing=("guide.xml.gz",)),
                    root=root,
                    config=APP_CONFIG,
                )
            self.assertEqual(cached, result)
            return result

    def test_full_pass_with_lfp_and_calendars(self) -> None:
        result = self._run_pass()
        self.assertEqual(result["regles"], tv_schedule.TV_RULES_VERSION)
        self.assertEqual(digest(result), "e92f0eefc4854af7")

    def test_grid_items_keep_the_wire_key_order(self) -> None:
        result = self._run_pass()
        items = [item for day in result["jours"] for item in day["items"]]
        self.assertTrue(items)
        expected = ["heure", "fin", "chaine", "titre", "sous_titre", "sport", "desc", "vedette", "rang"]
        for item in items:
            self.assertIn(list(item), (expected, [*expected, "logos", "score"]))
        self.assertTrue(any("logos" in item for item in items), "an LFP match is in the grid")

    def test_espn_fallback_and_source_failures(self) -> None:
        """With LFP, several calendars and the cache broken, the pass completes and logs one incident per failure."""
        result = self._run_pass(
            failing=("jolpi.ca", "tennis/atp", "data.ijf.org", "mma/pfl"),
            lfp_fails=True,
            seed_agenda=False,
            corrupt_cache=True,
        )
        self.assertEqual(digest(result), "debac952841c3591")
        recorded = {call.args for call in self.record_incident.call_args_list}
        self.assertEqual(
            recorded,
            {
                ("tv", "F1 sessions : URLError <urlopen error down>"),
                ("tv", "tennis tournaments : URLError <urlopen error down>"),
                ("tv", "judo competitions : URLError <urlopen error down>"),
                (
                    "tv",
                    "schedule cache (programme-tv.json) : JSONDecodeError "
                    "Expecting property name enclosed in double quotes: line 1 column 2 (char 1)",
                ),
            },
        )

    def test_ligue1_kickoff_without_match_is_none_and_the_filter_accepts_an_empty_time(self) -> None:
        """`_match_ligue1_kickoff` may return None: callers turn it into "" and the filter must not raise."""
        with tempfile.TemporaryDirectory() as tmp:
            collector = tv_schedule.TvScheduleCollector(
                TV_CFG, fetch_url=make_router(), root=Path(tmp), config=APP_CONFIG
            )
            collector.l1_schedule = [
                (
                    datetime.datetime(2026, 11, 22, 20, 45, tzinfo=datetime.UTC),
                    {"paris"},
                    {"lyon"},
                )
            ]
            self.assertIsNone(collector._match_ligue1_kickoff("Nantes - Brest", "202611222045 +0100"))
            self.assertIsNone(collector._match_ligue1_kickoff("Nantes - Brest", "not-a-date"))
            program = ParsedProgram("Football", "Nantes - Brest", "Ligue 1")
            element = ET.Element("programme")
            reason, confirmed = collector._not_live_reason(element, program, "", "202611222045 +0100", "", "2026-11-22")
            self.assertFalse(confirmed)
            self.assertTrue(reason is None or isinstance(reason, str))

    def test_a_healthy_pass_records_no_incident(self) -> None:
        self._run_pass()
        self.record_incident.assert_not_called()


class TvScheduleHelperTests(unittest.TestCase):
    """The parsing helpers whose regex groups are unpacked by name."""

    def test_xmltv_instants_with_their_utc_offset(self) -> None:
        from collectors.sports.tv_schedule.model import _parse_xmltv_instant

        utc = datetime.UTC
        self.assertEqual(
            _parse_xmltv_instant("20261024203000 +0200"), datetime.datetime(2026, 10, 24, 18, 30, tzinfo=utc)
        )
        self.assertEqual(
            _parse_xmltv_instant("20261024203000 -0130"), datetime.datetime(2026, 10, 24, 22, 0, tzinfo=utc)
        )
        self.assertIsNone(_parse_xmltv_instant("2026"))

    def test_event_dates_of_a_description(self) -> None:
        from collectors.sports.tv_schedule.model import _extract_event_dates

        ref = datetime.date(2026, 11, 24)
        found = _extract_event_dates("Du 1er au 6 décembre 2026, puis se déroulera le 12 décembre.", ref)
        self.assertEqual(found, [(datetime.date(2026, 12, 6), "periode"), (datetime.date(2026, 12, 12), "jour")])

    def test_a_sport_title_with_a_middle_part(self) -> None:
        collector = tv_schedule.TvScheduleCollector.__new__(tv_schedule.TvScheduleCollector)
        collector.exclude_cats = ("Magazine",)
        collector.sports = {"mma", "rugby"}
        program = ET.fromstring(
            "<programme><title>MMA : UFC 300 | Pereira / Hill et la carte</title><category>MMA</category></programme>"
        )
        self.assertEqual(collector._parse_raw_program(program), ParsedProgram("MMA", "Pereira / Hill", "UFC 300"))
        program = ET.fromstring(
            "<programme><title>Rugby : A / B</title><sub-title>Top 14</sub-title><category>Rugby</category></programme>"
        )
        self.assertEqual(collector._parse_raw_program(program), ParsedProgram("Rugby", "A / B", "Top 14"))

    def test_a_tennis_tournament_of_another_city_is_out_of_week(self) -> None:
        collector = tv_schedule.TvScheduleCollector.__new__(tv_schedule.TvScheduleCollector)
        collector.tennis_tournaments = {"atp": ["paris masters"], "wta": []}
        self.assertFalse(collector._is_tennis_out_of_week("Tournoi ATP de Paris", ""))
        self.assertTrue(collector._is_tennis_out_of_week("ATP 500 de Vienne", ""))
        self.assertFalse(collector._is_tennis_out_of_week("Tournoi WTA de Linz", ""))
        self.assertFalse(collector._is_tennis_out_of_week("Tennis", ""))

    def test_generic_sport_match_infers_sport_from_description(self) -> None:
        collector = tv_schedule.TvScheduleCollector.__new__(tv_schedule.TvScheduleCollector)
        collector.exclude_cats = ("Mag", "Doc")
        collector.cfg = {"sports": ["Football", "Handball", "Basket-ball", "Multisports"]}
        collector.sports = {s.lower() for s in collector.cfg["sports"]}
        program = ET.fromstring(
            "<programme><title>France / Suède</title><category>Sport</category>"
            "<desc>Retransmission d'un match de l'Euro féminin de handball.</desc></programme>"
        )
        self.assertEqual(collector._parse_raw_program(program), ParsedProgram("Handball", "France / Suède", ""))

    def test_runtime_expands_secondary_channels_and_simulcast_keeps_subtitle(self) -> None:
        base_cfg = {
            **TV_CFG,
            "chaines": ["France 4", "beIN SPORTS 1", "Canal+ Sport", "RMC Sport 1"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            col = tv_schedule.TvScheduleCollector(base_cfg, fetch_url=make_router(), root=Path(tmp), config=APP_CONFIG)
            self.assertIn("bein sports max 4", col.wanted_channels)
            self.assertIn("canal+ live 18", col.wanted_channels)
            self.assertIn("sport en france", col.wanted_channels)
            prev = {"jour": "2026-12-15", "min": 1070, "item": {"chaine": "France 4", "sous_titre": "", "fin": "19:30"}}
            pr = ET.fromstring("<programme start='20261215180000 +0100'/>")
            merged = col._merge_or_discard_duplicate(
                prev,
                pr,
                ParsedProgram("Handball", "France / Suède", "Euro féminin"),
                "2026-12-15",
                "18:00",
                "beIN SPORTS 1",
            )
            self.assertTrue(merged)
            self.assertEqual(prev["item"]["chaine"], "France 4, beIN SPORTS 1")
            self.assertEqual(prev["item"]["sous_titre"], "Euro féminin")


if __name__ == "__main__":
    unittest.main()
