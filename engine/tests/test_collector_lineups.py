#!/usr/bin/env python3
"""Characterization test of the Stade Rennais lineups collector (collectors/lineups.py).

External HTTP sources (ESPN, LFP, Rue des joueurs, staderennais.com, Stade Rennais Online,
Ouest-France, and the local model endpoint) are replaced by offline URL routers, and the clock
is frozen to Europe/Paris. Outputs (compos.json and stdout) are hash-frozen before refactoring.

python3 -I tests/test_collector_lineups.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors import lineups  # noqa: E402
from collectors.sports.lineups import seams  # noqa: E402

TZ_PARIS = datetime.timezone(datetime.timedelta(hours=1))

SCHEDULE_ESPN = {
    "events": [
        {
            "id": "700101",
            "date": "2026-11-24T20:00:00Z",
            "league": {"slug": "fra.1", "name": "Ligue 1"},
            "competitions": [
                {
                    "competitors": [
                        {"homeAway": "home", "team": {"id": "169", "displayName": "Stade Rennais"}},
                        {"homeAway": "away", "team": {"id": "167", "displayName": "Olympique Lyonnais"}},
                    ]
                }
            ],
        }
    ]
}

ROSTER_RENNES = {
    "athletes": [
        {"displayName": "Brice Samba", "lastName": "Samba", "jersey": "30", "position": {"abbreviation": "G"}},
        {
            "displayName": "Przemyslaw Frankowski",
            "lastName": "Frankowski",
            "jersey": "2",
            "position": {"abbreviation": "D"},
        },
        {
            "displayName": "Abdelhamid Aït Boudlal",
            "lastName": "Aït Boudlal",
            "jersey": "48",
            "position": {"abbreviation": "D"},
        },
        {"displayName": "Anthony Rouault", "lastName": "Rouault", "jersey": "4", "position": {"abbreviation": "D"}},
        {"displayName": "Lilian Brassier", "lastName": "Brassier", "jersey": "5", "position": {"abbreviation": "D"}},
        {"displayName": "Adrien Truffert", "lastName": "Truffert", "jersey": "3", "position": {"abbreviation": "D"}},
        {"displayName": "Valentin Rongier", "lastName": "Rongier", "jersey": "21", "position": {"abbreviation": "M"}},
        {"displayName": "Seko Fofana", "lastName": "Fofana", "jersey": "8", "position": {"abbreviation": "M"}},
        {"displayName": "Ludovic Blas", "lastName": "Blas", "jersey": "10", "position": {"abbreviation": "M"}},
        {
            "displayName": "Arnaud Kalimuendo",
            "lastName": "Kalimuendo",
            "jersey": "9",
            "position": {"abbreviation": "F"},
        },
        {"displayName": "Esteban Lepaul", "lastName": "Lepaul", "jersey": "11", "position": {"abbreviation": "F"}},
        {"displayName": "Quentin Merlin", "lastName": "Merlin", "jersey": "15", "position": {"abbreviation": "D"}},
    ]
}

ROSTER_LYON = {
    "athletes": [
        {"displayName": "Lucas Perri", "lastName": "Perri", "jersey": "23", "position": {"abbreviation": "G"}},
        {
            "displayName": "Ainsley Maitland-Niles",
            "lastName": "Maitland-Niles",
            "jersey": "98",
            "position": {"abbreviation": "D"},
        },
        {"displayName": "Clinton Mata", "lastName": "Mata", "jersey": "22", "position": {"abbreviation": "D"}},
        {"displayName": "Moussa Niakhaté", "lastName": "Niakhaté", "jersey": "19", "position": {"abbreviation": "D"}},
        {
            "displayName": "Nicolás Tagliafico",
            "lastName": "Tagliafico",
            "jersey": "3",
            "position": {"abbreviation": "D"},
        },
        {"displayName": "Nemanja Matic", "lastName": "Matic", "jersey": "31", "position": {"abbreviation": "M"}},
        {"displayName": "Corentin Tolisso", "lastName": "Tolisso", "jersey": "8", "position": {"abbreviation": "M"}},
        {"displayName": "Jordan Veretout", "lastName": "Veretout", "jersey": "7", "position": {"abbreviation": "M"}},
        {"displayName": "Rayan Cherki", "lastName": "Cherki", "jersey": "18", "position": {"abbreviation": "F"}},
        {
            "displayName": "Alexandre Lacazette",
            "lastName": "Lacazette",
            "jersey": "10",
            "position": {"abbreviation": "F"},
        },
        {"displayName": "Malick Fofana", "lastName": "Fofana", "jersey": "11", "position": {"abbreviation": "F"}},
    ]
}

RDJ_INDEX = '<a href="https://www.ruedesjoueurs.com/pronostic/rennes-lyon-12345.html">Rennes - Lyon</a>'
RDJ_MATCH_PAGE = (
    "<html><head><title>Pronostic Rennes Lyon 24/11/2026</title></head><body>\n"
    "<p>La composition probable de Rennes : Samba - Frankowski (ou Merlin), Aït Boudlal, Rouault, "
    "Brassier, Truffert - Rongier, Fofana, Blas - Kalimuendo, Lepaul.</p>\n"
    "<p>Absents : Seidu (blessé), Hateboer (suspendu).</p>\n"
    "<p>Incertains : Truffert (reprise).</p>\n"
    "<p>La composition probable de Lyon : Perri - Maitland-Niles, Mata, Niakhaté, Tagliafico - "
    "Matic, Tolisso, Veretout - Cherki, Lacazette, Fofana.</p>\n"
    "<p>Absents : Aucun.</p>\n"
    "</body></html>"
)

CLUB_NEWS = '<a href="/actualites/le-groupe-pour-lyon">Le groupe</a>'
CLUB_SQUAD_PAGE = """<html><head><title>Le groupe pour Lyon | Stade Rennais</title></head><body>
Publié à 11h00
<div class="text text--wysiwyg">
Brice Samba
Gauthier Gallon
Przemyslaw Frankowski
Abdelhamid Aït Boudlal
Anthony Rouault
Lilian Brassier
Adrien Truffert
Quentin Merlin
Valentin Rongier
Seko Fofana
Ludovic Blas
Arnaud Kalimuendo
Esteban Lepaul
Alidu Seidu
Mahamadou Nagida
</div>
<div class="text text--wysiwyg">Match du 24 novembre 2026 au Roazhon Park.</div>
</body></html>"""

SRO_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>
<item>
  <title>Rennes - Lyon : les compositions probables selon L'Équipe</title>
  <link>https://www.stade-rennais-online.com/article-lyon.html</link>
  <dc:date>2026-11-24T10:30:00Z</dc:date>
</item>
</channel></rss>"""

SRO_ARTICLE = (
    '<div class="blog_content">'
    + "Selon L'Équipe et Ouest-France, Rennes devrait aligner un 5-3-2 face à Lyon : "
    + "Samba dans le but, Frankowski, Aït Boudlal, Rouault, Brassier et Truffert en défense, "
    + "Rongier, Fofana et Blas au milieu, Kalimuendo et Lepaul devant. " * 4
    + '</div><div id="comments"></div>'
)

OF_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss><channel>
<item>
  <title>Stade Rennais - Lyon : les compositions probables</title>
  <link>https://www.ouest-france.fr/sport/football/stade-rennais/rennes-lyon-compos-123.html?utm=1</link>
  <description>Une défense à quatre envisagée face à Lyon.</description>
  <pubDate>Tue, 24 Nov 2026 11:15:00 +0100</pubDate>
</item>
</channel></rss>"""

MODEL_REPLY = {
    "choices": [
        {
            "message": {
                "content": json.dumps(
                    {
                        "onze_annonce": True,
                        "lignes": [
                            ["Abdelhamid Aït Boudlal", "Anthony Rouault", "Lilian Brassier"],
                            [
                                "Przemyslaw Frankowski",
                                "Valentin Rongier",
                                "Seko Fofana",
                                "Ludovic Blas",
                                "Adrien Truffert",
                            ],
                            ["Arnaud Kalimuendo", "Esteban Lepaul"],
                        ],
                        "sources": ["L'Équipe", "Ouest-France"],
                    }
                )
            }
        }
    ]
}


def _espn_player(jersey: str, place: int, pos: str, last: str, starter: bool = True) -> dict:
    """One ESPN roster entry; a starter gets its formation place."""
    entry = {"starter": starter, "jersey": jersey, "position": {"abbreviation": pos}, "athlete": {"lastName": last}}
    if starter:
        entry["formationPlace"] = place
    return entry


ESPN_SUMMARY = {
    "rosters": [
        {
            "homeAway": "home",
            "formation": "4-3-3",
            "roster": [
                _espn_player("30", 1, "GK", "Samba"),
                _espn_player("2", 2, "RB", "Frankowski"),
                _espn_player("4", 4, "CD-R", "Rouault"),
                _espn_player("5", 5, "CD-L", "Brassier"),
                _espn_player("3", 3, "LB", "Truffert"),
                _espn_player("21", 6, "CM", "Rongier"),
                _espn_player("8", 8, "CM", "Fofana"),
                _espn_player("10", 10, "AM", "Blas"),
                _espn_player("11", 7, "RW", "Lepaul"),
                _espn_player("9", 9, "CF", "Kalimuendo"),
                _espn_player("15", 11, "LW", "Merlin"),
                _espn_player("1", 0, "GK", "Gallon", starter=False),
            ],
        },
        {
            "homeAway": "away",
            "formation": "4-3-3",
            "roster": [
                _espn_player("23", 1, "GK", "Perri"),
                _espn_player("98", 2, "RB", "Maitland-Niles"),
                _espn_player("22", 4, "CD-R", "Mata"),
                _espn_player("19", 5, "CD-L", "Niakhaté"),
                _espn_player("3", 3, "LB", "Tagliafico"),
                _espn_player("31", 6, "DM", "Matic"),
                _espn_player("8", 8, "CM", "Tolisso"),
                _espn_player("7", 10, "CM", "Veretout"),
                _espn_player("18", 7, "RW", "Cherki"),
                _espn_player("10", 9, "CF", "Lacazette"),
                _espn_player("11", 11, "LW", "Fofana"),
            ],
        },
    ]
}


ROUTES = (
    ("/schedule?fixture=true", lambda: json.dumps(SCHEDULE_ESPN)),
    ("/teams/169/roster", lambda: json.dumps(ROSTER_RENNES)),
    ("/teams/167/roster", lambda: json.dumps(ROSTER_LYON)),
    ("/summary?event=", lambda: json.dumps(ESPN_SUMMARY)),
    ("pronostic/rennes-lyon-12345.html", lambda: RDJ_MATCH_PAGE),
    ("ruedesjoueurs.com", lambda: RDJ_INDEX),
    ("/actualites/le-groupe-pour-lyon", lambda: CLUB_SQUAD_PAGE),
    ("/actualites", lambda: CLUB_NEWS),
    ("spip.php?page=backend", lambda: SRO_RSS),
    ("article-lyon.html", lambda: SRO_ARTICLE),
    ("ouest-france.fr/rss/sport", lambda: OF_RSS),
)


def make_router(failing: tuple[str, ...] = ()) -> Callable[..., str]:
    """URL router answering the lineup sources; `failing` fragments behave like unreachable servers."""

    def fetch(url: str, timeout_s: int = 15) -> str:
        if any(marker in url for marker in failing):
            raise urllib.error.URLError("down")
        for marker, body in ROUTES:
            if marker in url:
                return body()
        raise AssertionError(f"unexpected url: {url}")

    return fetch


class FakeResponse:
    """Fake `urlopen` response: a context manager whose `read()` returns the canned body."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def digest(value: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class LineupsCharacterizationTests(unittest.TestCase):
    """Whole runs of the lineups collector: probable, manual, official and failing sources."""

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

    def _run_main(
        self,
        now: datetime.datetime,
        router: Callable[..., str],
        manual: dict | None = None,
        model_name: str | None = "qwen",
    ) -> tuple[str, dict]:
        """Run the collector at `now` with this router and manual file; return what it printed and compos.json."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            out_path = folder / "compos.json"
            manual_path = folder / "compos-manuel.json"
            if manual is not None:
                manual_path.write_text(json.dumps(manual, ensure_ascii=False), encoding="utf-8")
            stdout = io.StringIO()
            with (
                mock.patch.object(seams, "OUTPUT_PATH", out_path),
                mock.patch.object(seams, "MANUAL_PATH", manual_path),
                mock.patch.object(seams, "current_time", return_value=now),
                mock.patch.object(seams, "http_get", side_effect=router),
                mock.patch.object(seams, "local_model_name", return_value=model_name),
                mock.patch.object(
                    urllib.request,
                    "urlopen",
                    return_value=FakeResponse(json.dumps(MODEL_REPLY).encode("utf-8")),
                ),
                redirect_stdout(stdout),
            ):
                code = lineups.main()
            self.assertEqual(code, 0)
            return stdout.getvalue(), json.loads(out_path.read_text(encoding="utf-8"))

    def test_probable_pass_with_press_squad_and_of(self) -> None:
        now = datetime.datetime(2026, 11, 24, 13, 0, tzinfo=TZ_PARIS)
        printed, state = self._run_main(now, make_router())
        self.assertEqual(digest([printed, state]), "4c8dc356519448b9")

    def test_manual_override_takes_priority(self) -> None:
        now = datetime.datetime(2026, 11, 24, 13, 0, tzinfo=TZ_PARIS)
        manual = {
            "match_id": "700101",
            "source": "saisie à la main",
            "releve_a": "2026-11-24T12:30+01:00",
            "domicile": {
                "systeme": "4-3-3",
                "joueurs": ["30 Samba", "2 Frankowski"],
                "note": "Confirmé.",
            },
        }
        printed, state = self._run_main(now, make_router(), manual=manual, model_name=None)
        self.assertEqual(digest([printed, state]), "47a11c9d261f7a2c")

    def test_espn_official_lineup_and_error_tolerance(self) -> None:
        """A cup match gets its official ESPN lineup while the Ouest-France source fails."""
        now = datetime.datetime(2026, 11, 24, 20, 15, tzinfo=TZ_PARIS)
        cup_schedule = json.loads(json.dumps(SCHEDULE_ESPN))
        cup_schedule["events"][0]["league"] = {"slug": "uefa.europa", "name": "Europa League"}

        def cup_router(url: str, timeout_s: int = 15) -> str:
            if "/schedule?fixture=true" in url:
                return json.dumps(cup_schedule)
            return make_router(failing=("ouest-france.fr",))(url, timeout_s)

        printed, state = self._run_main(now, cup_router, model_name=None)
        self.assertEqual(digest([printed, state]), "c5c1c1c9bfe755b0")

    def test_no_upcoming_match_and_source_failure(self) -> None:
        now = datetime.datetime(2026, 11, 24, 13, 0, tzinfo=TZ_PARIS)
        printed, state = self._run_main(now, make_router(failing=("/schedule",)), model_name=None)
        self.assertEqual(digest([printed, state]), "c7b205a94832785f")

    def test_assemble_probable_survives_a_source_without_rdj_or_press(self) -> None:
        """A single source with neither Rue des joueurs nor a press eleven used to fail on `press["date"]`."""
        match = {"domicile": {"id": "169", "nom": "Rennes"}, "exterieur": {"id": "9", "nom": "Brest"}}
        injected = {"domicile": {"systeme": "4-3-3", "joueurs": ["1 Samba"], "source": "Manuel", "note": ""}}

        def fake_press(state: dict, side: str, rdj: dict | None, result: dict) -> tuple[None, bool]:
            result.update(injected)
            return None, False

        with (
            mock.patch.object(lineups, "_apply_press_club", side_effect=fake_press),
            mock.patch.object(lineups, "_apply_manual_override", return_value=None),
            mock.patch.object(lineups, "_append_ouest_france_note", return_value=None),
        ):
            probable = lineups.assemble_probable({}, match)
        self.assertEqual(probable["resume"], "Onze probables de Manuel, relevés à .")
        self.assertEqual(probable["source"], "Manuel")


if __name__ == "__main__":
    unittest.main()
