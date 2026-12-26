#!/usr/bin/env python3
"""Characterization test of collectors/football.py (LFP calendar, sport agenda, team logos).

The collector runs against canned LFP / ESPN / Jolpica answers (`urllib.request.urlopen` is replaced), in a temporary
data directory and with a frozen clock: no network, nothing written outside the temp directory. The output frozen here
(files written, printed summary line, exit behaviour) was captured before the readability refactoring and must not
change: the journal shows the printed line and the page reads the JSON files.

python3 -I tests/test_collector_football.py
"""

from __future__ import annotations

import atexit
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
DATA_DIR = tempfile.mkdtemp(prefix="football-test-")
os.environ["DASHBOARD_DATA"] = DATA_DIR
atexit.register(shutil.rmtree, DATA_DIR, ignore_errors=True)
COLLECTOR_PATH = ROOT / "collectors" / "football.py"

from collectors.sports.football import seams  # noqa: E402
from core import lfp  # noqa: E402

FROZEN_UTC = datetime.datetime(2026, 11, 24, 12, 0, tzinfo=datetime.UTC)
FROZEN_TIMESTAMP = FROZEN_UTC.timestamp()
STORES = Path(DATA_DIR) / "stores"
LOGO_URL = "https://logos.test/{}.png"


class FrozenDatetime(datetime.datetime):
    """`datetime` whose `now()` is the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 12, 0, tzinfo=tz)


class FrozenDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 24)


FROZEN_DATETIME_MODULE = types.SimpleNamespace(
    datetime=FrozenDatetime,
    date=FrozenDate,
    timedelta=datetime.timedelta,
    UTC=datetime.UTC,
    timezone=datetime.timezone,
)
FROZEN_TIME_MODULE = types.SimpleNamespace(time=lambda: FROZEN_TIMESTAMP, sleep=lambda _s: None)


def club(club_id: str, display: str, score: int | None = None) -> dict[str, Any]:
    """One LFP club entry of a match side."""
    return {
        "clubId": club_id,
        "score": score,
        "clubIdentity": {
            "displayName": display,
            "name": display,
            "shortName": display,
            "officialName": display,
            "assets": {"logo": {"small": LOGO_URL.format(club_id)}},
        },
    }


def lfp_match(
    match_id: str,
    week: int,
    date: str,
    period: str,
    sides: tuple[dict[str, Any], dict[str, Any], int | None, int | None],
) -> dict[str, Any]:
    """One LFP calendar match from its id, week, date, period and (home, away, scores) sides."""
    home, away, home_score, away_score = sides
    return {
        "matchId": match_id,
        "gameWeekNumber": week,
        "date": date,
        "period": period,
        "isLive": False,
        "home": {**home, "score": home_score},
        "away": {**away, "score": away_score},
        "broadcasters": {"local": [{"name": {"fr-FR": "Ligue 1+"}, "code": "L1P"}]},
    }


RENNES, PSG, LILLE = club("rn", "Stade Rennais"), club("psg", "Paris Saint-Germain"), club("lil", "Lille")


def game_week(week: int) -> list[dict[str, Any]]:
    """The canned LFP matches of one game week."""
    if week == 12:
        return [lfp_match("a", 12, "2026-11-22T19:45:00Z", "fullTime", (RENNES, PSG, 2, 1))]
    if week == 13:
        return [
            lfp_match("b", 13, "2026-11-28T19:00:00Z", "preMatch", (LILLE, RENNES, None, None)),
            lfp_match("c", 13, "2026-11-29T20:45:00Z", "preMatch", (PSG, LILLE, None, None)),
        ]
    if week == 14:
        return [lfp_match("d", 14, "2026-12-05T17:00:00Z", "preMatch", (RENNES, PSG, None, None))]
    if week < 12:
        return [
            lfp_match(f"w{week}", week, f"2026-10-{week + 10:02d}T18:00:00Z", "fullTime", (LILLE, PSG, week % 3, 1))
        ]
    return []


def espn_team(name: str, short: str, location: str, logo: str) -> dict[str, Any]:
    """One ESPN team entry with its names and logo."""
    return {
        "team": {
            "displayName": name,
            "shortDisplayName": short,
            "name": short,
            "location": location,
            "logos": [{"href": logo}],
        }
    }


def espn_teams(*teams: dict[str, Any]) -> dict[str, Any]:
    """ESPN teams answer wrapping the given team entries."""
    return {"sports": [{"leagues": [{"teams": list(teams)}]}]}


def fighter(order: int, name: str, country: str, winner: bool = False, last: str | None = None) -> dict[str, Any]:
    """One ESPN fighter entry (order, name, country, winner flag, last result)."""
    return {
        "order": order,
        "winner": winner,
        "displayRecord": "10-1-0",
        "athlete": {
            "displayName": name,
            "fullName": name,
            "lastName": last,
            "flag": {"alt": country, "href": f"https://flags.test/{country}.png"},
        },
    }


def bout(
    number: int, note: str, fighters: list[dict[str, Any]], options: dict[str, Any] | None = None
) -> dict[str, Any]:
    """One ESPN bout between two fighters; `options` sets completed, date and weight class."""
    completed = (options or {}).get("completed", False)
    date = (options or {}).get("date", "2026-12-13T03:00Z")
    kind = (options or {}).get("kind", "Heavyweight")
    status = {"type": {"completed": completed}}
    if completed:
        status.update(
            {"result": {"displayName": "KO/TKO", "description": "Punches"}, "period": 2, "displayClock": "3:10"}
        )
    return {
        "matchNumber": number,
        "note": note,
        "competitors": fighters,
        "date": date,
        "type": {"text": kind},
        "status": status,
    }


FIGHT_CARD_UPCOMING = {
    "venue": {"fullName": "T-Mobile Arena", "address": {"city": "Las Vegas", "country": "USA"}},
    "cards": {
        "main": {
            "competitions": [
                bout(2, "", [fighter(1, "Alex Pereira", "Brazil"), fighter(2, "Jiri Prochazka", "Czechia")]),
                bout(
                    1,
                    "Title Fight",
                    [fighter(2, "Ciryl Gane", "France", last="Gane"), fighter(1, "Tom Aspinall", "UK")],
                ),
                bout(5, "", [fighter(1, "Nobody One", "Peru"), fighter(2, "Nobody Two", "Chile")]),
                bout(6, "", [fighter(1, "Alone", "Peru")]),
            ]
        },
        "prelims": {
            "competitions": [
                bout(9, "", [fighter(1, "Benoit Saint-Denis", "France"), fighter(2, "Some One", "Ireland")]),
                bout(10, "", [fighter(1, "Rookie A", "Peru"), fighter(2, "Rookie B", "Chile")]),
            ]
        },
    },
}
FIGHT_CARD_PAST = {
    "venue": {"fullName": "Accor Arena", "address": {"city": "Paris", "country": "France"}},
    "cards": {
        "main": {
            "competitions": [
                bout(
                    1,
                    "Main Event",
                    [fighter(1, "Manon Fiorot", "France", winner=True), fighter(2, "Foe", "Mexico")],
                    {"completed": True, "date": "2026-11-15T22:00:00.000+00:00", "kind": "Flyweight"},
                )
            ]
        }
    },
}
UFC_EVENTS = [
    {"id": "e1", "name": "UFC 320: Big Night", "date": "2026-12-13T02:00Z", "status": {"type": {"state": "pre"}}},
    {"id": "e0", "name": "UFC Fight Night: Paris", "date": "2026-11-15T19:00Z", "status": {"type": {"state": "post"}}},
    {"id": "", "name": "no id", "date": "2026-12-20T02:00Z"},
]


def schedule_event(
    date: str, home: str, away: str, completed: bool, scores: tuple[str, str] = ("1", "0")
) -> dict[str, Any]:
    """One ESPN national-team schedule event."""
    return {
        "date": date,
        "league": {"name": "UEFA Nations League"},
        "competitions": [
            {
                "venue": {"fullName": "Stade", "address": {"city": "Paris"}},
                "status": {"type": {"completed": completed}},
                "competitors": [
                    {
                        "homeAway": "away",
                        "score": {"displayValue": scores[1]},
                        "team": {"displayName": away, "logos": [{"href": "a.png"}]},
                    },
                    {"homeAway": "home", "score": scores[0], "team": {"displayName": home, "logos": []}},
                ],
            }
        ],
    }


F1_RACE = {
    "date": "2026-12-06",
    "time": "13:00:00Z",
    "raceName": "Abu Dhabi Grand Prix",
    "round": "24",
    "Circuit": {"circuitName": "Yas Marina", "Location": {"locality": "Abu Dhabi", "country": "UAE"}},
    "FirstPractice": {"date": "2026-12-04", "time": "09:30:00Z"},
    "Qualifying": {"date": "2026-12-05", "time": "14:00:00Z"},
    "Sprint": {"date": "2026-12-05"},
}
F1_DRIVER = {
    "givenName": "Pierre",
    "familyName": "Gasly",
    "nationality": "French",
}


def _routes_soccer_uefa_nations_teams_478_schedule() -> dict:
    """Fixture entry `soccer/uefa.nations/teams/478/schedule` of `routes`."""
    return {
        "events": [
            schedule_event("2026-11-16T19:45Z", "France", "Italy", True, ("2", "0")),
            schedule_event("2026-11-13T19:45Z", "Belgium", "France", True, ("1", "1")),
            schedule_event("2026-11-16T19:45Z", "France", "Italy", True, ("2", "0")),
            schedule_event("2027-03-20T19:45Z", "France", "Spain", False),
        ]
    }


def _routes_results_json() -> dict:
    """Fixture entry `results.json` of `routes`."""
    return {
        "MRData": {
            "RaceTable": {
                "Races": [
                    {
                        **F1_RACE,
                        "Results": [
                            {"Driver": F1_DRIVER, "Constructor": {"name": "Alpine"}},
                            {
                                "Driver": {"givenName": "Max", "familyName": "Verstappen", "nationality": "Dutch"},
                                "Constructors": [{"name": "Red Bull"}],
                            },
                            {"Driver": {"familyName": "Nobody", "nationality": "Elvish"}},
                            {"Driver": F1_DRIVER},
                        ],
                    }
                ]
            }
        }
    }


def _routes_driver_standings_json() -> dict:
    """Fixture entry `driverStandings.json` of `routes`."""
    return {
        "MRData": {
            "StandingsTable": {
                "StandingsLists": [
                    {
                        "round": "23",
                        "DriverStandings": [
                            {
                                "position": "1",
                                "points": "400.5",
                                "wins": "9",
                                "Driver": F1_DRIVER,
                                "Constructors": [{"name": "Alpine"}],
                            },
                            {"position": "-", "Driver": {"familyName": "Ghost"}},
                        ],
                    }
                ]
            }
        }
    }


def routes(fail: Iterable[str]) -> dict[str, Callable[[], object]]:
    """Canned answers by URL fragment; anything unknown behaves like an unreachable server."""
    table = {
        "/championship-calendar/1": lambda: {
            "gameWeeks": {
                "12": {"endDate": "2026-11-23T23:00"},
                "13": {"endDate": "2026-11-30T23:00"},
                "14": {"displayEndDate": "2026-12-07T23:00"},
            }
        },
        "/championship-standings/1/general": lambda: {
            "standings": {"1": club("rn", "Stade Rennais"), "2": club("psg", "Paris Saint-Germain")}
        },
        "soccer/eng.1/teams": lambda: espn_teams(
            espn_team("Manchester City", "Man City", "Manchester", LOGO_URL.format("mc")),
            espn_team("Manchester United", "Man United", "Manchester", LOGO_URL.format("mu")),
            espn_team("Arsenal", "Arsenal", "London", LOGO_URL.format("ars")),
        ),
        "soccer/esp.1/teams": lambda: {},
        "basketball/nba/teams": lambda: espn_teams(
            espn_team("Boston Celtics", "Celtics", "Boston", LOGO_URL.format("bos"))
        ),
        "rugby/270559/teams": lambda: espn_teams(
            espn_team("Stade Toulousain", "Toulouse", "Toulouse", LOGO_URL.format("tls"))
        ),
        "soccer/fifa.friendly/teams": lambda: espn_teams(
            espn_team("Wales", "Wales", "Wales", LOGO_URL.format("wal")),
            espn_team("United States", "USA", "United States", LOGO_URL.format("usa")),
        ),
        "mma/ufc/scoreboard?dates=": lambda: {"events": UFC_EVENTS},
        "mma/pfl/scoreboard?dates=": lambda: {"events": []},
        "mma/ufc/scoreboard": lambda: {
            "events": [{"competitions": [{"competitors": [fighter(1, "Ciryl Gane", "France"), {"athlete": None}]}]}]
        },
        "ufc/fightcenter/e1": lambda: FIGHT_CARD_UPCOMING,
        "ufc/fightcenter/e0": lambda: FIGHT_CARD_PAST,
        "soccer/all/teams/478/schedule?fixture=true": lambda: {
            "events": [schedule_event("2027-03-20T19:45Z", "France", "Spain", False)]
        },
        "soccer/uefa.nations/teams/478/schedule": _routes_soccer_uefa_nations_teams_478_schedule,
        "ergast/f1/current.json": lambda: {
            "MRData": {
                "RaceTable": {"Races": [F1_RACE, {**F1_RACE, "round": None, "time": None, "date": "2026-11-01"}]}
            }
        },
        "results.json": _routes_results_json,
        "driverStandings.json": _routes_driver_standings_json,
    }
    for week in range(1, 16):
        table[f"/championship-matches/championship/1/game-week/{week}"] = lambda week=week: {"matches": game_week(week)}
    for name in fail:
        table.pop(name, None)
    return table


class FakeResponse:
    """Fake `urlopen` response: a context manager whose `read()` returns the canned body."""

    def __init__(self, payload: object) -> None:
        self.payload = payload

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def fake_urlopen(table: dict[str, Callable[[], object]]) -> Callable[..., FakeResponse]:
    """`urlopen` stand-in answering from the route table; the longest matching URL fragment wins."""

    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
        url = request.full_url
        for fragment in sorted(table, key=len, reverse=True):
            if fragment in url:
                return FakeResponse(table[fragment]())
        raise urllib.error.URLError("offline")

    return urlopen


TEST_CONFIG = {"foot": {"equipes": ["Stade Rennais", "Absent FC"], "mma_suivis": ["Rookie A", " ", 5]}}


def load_module(path: Path = COLLECTOR_PATH) -> types.ModuleType:
    """Load the football collector under a private module name."""
    spec = importlib.util.spec_from_file_location("football_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a dataclass looks its module up
    spec.loader.exec_module(module)
    seams.CONFIG = TEST_CONFIG
    seams.datetime = FROZEN_DATETIME_MODULE
    seams.time = FROZEN_TIME_MODULE
    return module


def reset_data(preseed: dict[str, object] | None) -> None:
    """Empty the sandbox stores and write the pre-seeded files."""
    for path in sorted(STORES.rglob("*"), reverse=True):
        path.unlink() if path.is_file() else path.rmdir()
    STORES.mkdir(parents=True, exist_ok=True)
    for name, content in (preseed or {}).items():
        target = STORES / name
        target.write_text(json.dumps(content), encoding="utf-8")
        if name == "logos-equipes.json":
            os.utime(target, (FROZEN_TIMESTAMP - 86400, FROZEN_TIMESTAMP - 86400))


def run_scenario(
    module: types.ModuleType,
    *,
    argv: tuple[str, ...] = ("football.py",),
    fail: tuple[str, ...] = (),
    preseed: dict[str, object] | None = None,
    call: str = "main",
) -> tuple[str, str, dict[str, Any]]:
    """Run the collector offline; return (printed text, exit/exception label, files written as parsed JSON)."""
    reset_data(preseed)
    out = io.StringIO()
    label = "returned"
    with (
        mock.patch("urllib.request.urlopen", fake_urlopen(routes(fail))),
        mock.patch.object(lfp, "datetime", FROZEN_DATETIME_MODULE),
        mock.patch.object(lfp, "utc_now", lambda: FROZEN_UTC),
        mock.patch.object(sys, "argv", list(argv)),
        contextlib.redirect_stdout(out),
    ):
        try:
            result = getattr(module, call)()
            label = f"returned {result!r}"
        except (OSError, ValueError, KeyError, TypeError) as error:  # what the collector lets through
            label = f"raised {type(error).__name__}"
    files = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(STORES.glob("*.json"))}
    normalize_unstable_order(files)
    return out.getvalue(), label, files


def normalize_unstable_order(files: dict[str, Any]) -> None:
    """Sort the followed fighters in full: two spellings of one name tie on the collector's key, so their order
    follows the randomized hash order of a set from one process to the next (not part of what is frozen)."""
    mma = (files.get("sport-agenda.json") or {}).get("mma") or {}
    if "suivis" in mma:
        mma["suivis"] = sorted(mma["suivis"])


def digest(files: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted."""
    return hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


STALE_FOOTBALL = {"classement": [{"rang": 1}], "journees": 34, "autre": "ignored"}
STALE_AGENDA = {"mma": {"releve_a": "2026-11-24T11:59", "evenements": [{"debut": "garbage"}]}}
KEPT_LOGOS = {"selections": {"wales": "kept.png"}, "football": {"x": "y"}}

# Frozen from the module as it was before its readability refactoring.
EXPECTED = {
    "full": {
        "digest": "96717cf5d7eb8f52",
        "stdout": (
            "foot : journée 13, 4 matchs LFP ; "
            "Lille - Stade Rennais le 28/11 à 20:00 (Ligue 1+) ; "
            "Bleus 1 à venir, F1 1 GP à venir, MMA 1 soirées à venir ; "
            "logos refait : football 10, basket 3, rugby 2, mma 2, selections 5 ; "
            "erreurs : 23\n"
        ),
    },
    "degraded": {
        "digest": "84b0c20577da0be7",
        "stdout": (
            "foot : classement indisponible (URLError <urlopen error offline>)\n"
            "foot : journée 13, 4 matchs LFP ; "
            "Lille - Stade Rennais le 28/11 à 20:00 (Ligue 1+) ; "
            "Bleus 1 à venir, F1 1 GP à venir, MMA 1 soirées à venir ; "
            "logos gardé : football 1, basket 0, rugby 0, mma 0, selections 1\n"
        ),
    },
    "bare": {
        "digest": "1af910d51597f17a",
        "stdout": (
            "foot : classement indisponible (URLError <urlopen error offline>)\n"
            "foot : journée 13, 4 matchs LFP ; "
            "aucun match à venir des équipes suivies ; "
            "Bleus 1 à venir, F1 1 GP à venir, MMA 1 soirées à venir ; "
            "logos refait : football 10, basket 3, rugby 2, mma 0, selections 5 ; "
            "erreurs : 24\n"
        ),
    },
}


class FootballCollectorTests(unittest.TestCase):
    """Whole runs of the football collector, frozen, and its degraded paths."""

    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_module()

    def test_full_run_writes_the_three_files_and_prints_the_summary(self) -> None:
        out, label, files = run_scenario(self.module, argv=("football.py", "--logos"))
        self.assertEqual(label, "returned 0")
        self.assertEqual(sorted(files), ["foot-l1.json", "logos-equipes.json", "sport-agenda.json"])
        football = files["foot-l1.json"]
        self.assertEqual(football["journee"], 13)
        self.assertEqual(football["journees"], 3)
        self.assertEqual(len(football["matchs"]), 4)
        self.assertEqual(football["suivies"]["Stade Rennais"]["prochain"]["id"], "b")
        self.assertEqual(football["suivies"]["Stade Rennais"]["dernier"]["id"], "a")
        self.assertEqual(football["suivies"]["Absent FC"], {"prochain": None, "dernier": None})
        self.assertTrue(
            out.startswith("foot : journée 13, 4 matchs LFP ; Lille - Stade Rennais le 28/11 à 20:00 (Ligue 1+)")
        )
        self.assertTrue(out.endswith("\n"))
        self.assertEqual(out.count("\n"), 1)
        logos = files["logos-equipes.json"]
        self.assertNotIn("manchester", logos["football"])
        self.assertIn("arsenal", logos["football"])
        self.assertIn("wales", logos["selections"])
        self.assertEqual(logos["erreurs"][0], "LFP 4 : <urlopen error offline>")
        agenda = files["sport-agenda.json"]
        self.assertEqual([m["debut"] for m in agenda["bleus"]["derniers"]], ["2026-11-16T19:45Z", "2026-11-13T19:45Z"])
        self.assertEqual(agenda["f1"]["dernier"]["podium"], ["Pierre Gasly", "Max Verstappen", "Nobody"])
        self.assertIn("Ciryl Gane", agenda["mma"]["suivis"])
        self.assertEqual(len(agenda["mma"]["evenements"]), 1)
        self.assertEqual(len(agenda["mma"]["resultats"]), 1)

    def test_full_run_is_frozen(self) -> None:
        out, label, files = run_scenario(self.module, argv=("football.py", "--logos"))
        self.assertEqual((digest(files), out), (EXPECTED["full"]["digest"], EXPECTED["full"]["stdout"]))

    def test_written_files_keep_their_key_order(self) -> None:
        """The files written by the collector keep the key order of the pre-refactor output."""
        _, _, files = run_scenario(self.module, argv=("football.py", "--logos"))
        text = json.dumps(files, ensure_ascii=False)  # key order matters here: no sort_keys
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], "a6cfaed6b4eb55a4")

    def test_failures_degrade_to_the_previous_files(self) -> None:
        fail = ("/championship-matches/championship/1/game-week/3", "mma/ufc/scoreboard?dates=")
        out, label, files = run_scenario(
            self.module,
            fail=fail,
            preseed={
                "foot-l1.json": STALE_FOOTBALL,
                "sport-agenda.json": STALE_AGENDA,
                "logos-equipes.json": KEPT_LOGOS,
            },
        )
        self.assertEqual(label, "returned 0")
        self.assertEqual(files["foot-l1.json"]["classement"], [{"rang": 1}])
        self.assertEqual(files["foot-l1.json"]["journees"], 34)
        self.assertNotIn("autre", files["foot-l1.json"])
        self.assertEqual(files["logos-equipes.json"], KEPT_LOGOS)
        self.assertEqual(files["sport-agenda.json"]["mma"], STALE_AGENDA["mma"])
        self.assertTrue(files["sport-agenda.json"]["erreurs"][0].startswith("MMA : "))
        self.assertIn("foot : classement indisponible (URLError <urlopen error offline>)\n", out)
        self.assertIn("logos gardé : football 1, basket 0, rugby 0, mma 0, selections 1", out)
        self.assertEqual(digest(files), EXPECTED["degraded"]["digest"])
        self.assertEqual(out, EXPECTED["degraded"]["stdout"])

    def test_summary_without_followed_match_and_without_previous_files(self) -> None:
        fail = ("/championship-matches/championship/1/game-week/3", "mma/ufc/scoreboard", "soccer/all/teams")
        seams.CONFIG = {}
        try:
            out, label, files = run_scenario(self.module, fail=fail)
        finally:
            seams.CONFIG = TEST_CONFIG
        self.assertIn("aucun match à venir des équipes suivies", out)
        self.assertEqual((digest(files), out), (EXPECTED["bare"]["digest"], EXPECTED["bare"]["stdout"]))

    def test_main_lets_an_lfp_failure_reach_the_entry_point(self) -> None:
        out, label, _files = run_scenario(self.module, fail=("/championship-calendar/1",))
        self.assertEqual((out, label), ("", "raised URLError"))

    def test_entry_point_prints_the_failure_and_exits_with_1(self) -> None:
        reset_data({})
        out = io.StringIO()
        with (
            mock.patch("urllib.request.urlopen", fake_urlopen({})),
            mock.patch.object(sys, "argv", ["football.py"]),
            contextlib.redirect_stdout(out),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_path(str(COLLECTOR_PATH), run_name="__main__")
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(out.getvalue(), "foot : échec URLError <urlopen error offline>\n")

    def test_unreadable_previous_standings_are_reported_and_left_out(self) -> None:
        reset_data({})
        (STORES / "foot-l1.json").write_text("{broken", encoding="utf-8")
        output = {}
        out = io.StringIO()
        with (
            mock.patch.object(self.module.lfp, "standings", side_effect=OSError("offline")),
            mock.patch.object(self.module, "report_incident") as report,
            contextlib.redirect_stdout(out),
        ):
            self.module.add_standings(output, 13)
        self.assertEqual(output, {})
        self.assertEqual(out.getvalue(), "foot : classement indisponible (OSError offline)\n")
        self.assertEqual(report.call_count, 1)
        category, step, error = report.call_args.args
        self.assertEqual(
            (category, step, type(error)), ("foot", "previous standings (foot-l1.json)", json.JSONDecodeError)
        )

    def test_missing_previous_standings_stay_silent(self) -> None:
        reset_data({})
        output = {}
        with (
            mock.patch.object(self.module.lfp, "standings", side_effect=OSError("offline")),
            mock.patch.object(self.module, "report_incident") as report,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.module.add_standings(output, 13)
        self.assertEqual((output, report.call_count), ({}, 0))


if __name__ == "__main__":
    unittest.main()
