#!/usr/bin/env python3
"""Characterization test of collectors/missions.py (Free-Work freelance offers), offline.

A fake `urlopen` serves made-up offers and company logos, the data folder is a temp dir and the clock is frozen: the
ranking, the displayed texts, the written `missions.json`, the printed summary line (parsed by refresh.py) and the
logo cache are frozen here before the readability refactoring and must not change.

python3 -I tests/test_collector_missions.py
"""

from __future__ import annotations

import atexit
import datetime
import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
_DATA_DIR = tempfile.TemporaryDirectory(prefix="dashboard-missions-")
atexit.register(_DATA_DIR.cleanup)
DATA = Path(_DATA_DIR.name)
os.environ["DASHBOARD_DATA"] = str(DATA)
sys.path.insert(0, str(ROOT))
from collectors import missions  # noqa: E402
from core.owner import Owner  # noqa: E402
from core.paths import config_path  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 300
TODAY = datetime.date(2026, 11, 24)
NOW = datetime.datetime(2026, 11, 24, 10, 30, tzinfo=datetime.UTC)
FUTURE = "2099-01-01T08:00:00+00:00"


def offer(offer_id: int, title: str, **fields: object) -> dict:
    """One freelance offer of the missions API with defaults overridden by `fields`."""
    base = {
        "id": offer_id,
        "title": title,
        "publishedAt": FUTURE,
        "contracts": ["contractor"],
        "slug": f"slug-{offer_id}",
    }
    base.update(fields)
    return base


OFFERS = [
    offer(
        1,
        "Lead &amp; DevOps Symfony",
        remoteMode="full",
        location={"locality": "Lyon", "adminLevel2": "Rhône", "countryCode": "FR"},
        minDailySalary=500,
        maxDailySalary=600,
        durationValue=6,
        durationPeriod="month",
        company={"name": "Acme Corp", "logo": {"medium": "https://logo.test/acme.png"}},
        job={"nameForUserSlug": "developpeur-php"},
    ),
    offer(
        2,
        "Dev PHP",
        remoteMode="partial",
        location={"locality": "Villefranche", "adminLevel1": "Rhône", "countryCode": "FR"},
        minDailySalary=450,
        maxDailySalary=450,
        durationValue=30,
        durationPeriod="day",
        company={"name": "Beta SARL", "logo": {"medium": "https://logo.test/none.png"}},
    ),
    offer(3, "Dev Java", remoteMode="none", location={"locality": "Paris", "countryCode": "FR"}),
    offer(4, "Dev Madrid", remoteMode="none", location={"locality": "Madrid", "countryCode": "ES"}),
    offer(
        5,
        "Architecte API",
        remoteMode="full",
        location={"countryCode": "BE"},
        durationValue=2,
        durationPeriod="year",
        publishedAt="2098-12-01T08:00:00+00:00",
        company={"name": "Gamma"},
    ),
    offer(6, "Dev Lyon ancien", remoteMode="full", location={"locality": "Lyon"}, publishedAt="2020-01-01T00:00:00"),
    offer(7, "Dev CDI Lyon", remoteMode="full", location={"locality": "Lyon"}, contracts=["permanent"]),
    offer(8, "Dev Lyon sans durée", remoteMode="full", location={"locality": "Lyon"}, durationValue=3),
]


class _Response(io.BytesIO):
    """`urlopen` response stand-in usable as a context manager."""

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _fake_datetime() -> types.SimpleNamespace:
    """A `datetime` module stand-in frozen at the test day and moment."""

    class FakeDate(datetime.date):
        """`datetime.date` whose `today()` is the frozen test day."""

        @classmethod
        def today(cls) -> datetime.date:
            return TODAY

    class FakeDateTime(datetime.datetime):
        """`datetime.datetime` whose `now()` is the frozen test moment."""

        @classmethod
        def now(cls, tz: object = None) -> datetime.datetime:
            return NOW if tz else NOW.replace(tzinfo=None)

    return types.SimpleNamespace(
        date=FakeDate, datetime=FakeDateTime, timedelta=datetime.timedelta, UTC=datetime.UTC, timezone=datetime.timezone
    )


def run_scenario(module: types.ModuleType, *, api_failure: bool = False) -> dict:
    """Run module.main() against the fake network; returns what it printed, wrote and cached."""
    for stale in DATA.rglob("*"):
        if stale.is_file():
            stale.unlink()
    requested: list[str] = []

    def fake_urlopen(request: object, timeout: float = 0) -> _Response:
        url = request.full_url
        requested.append(url)
        if "free-work.com/api" in url:
            if api_failure:
                raise urllib.error.URLError("offline")
            return _Response(json.dumps(OFFERS).encode("utf-8"))
        if url == "https://logo.test/acme.png":
            return _Response(PNG)
        raise urllib.error.URLError("404 not found")

    saved = (module.urllib.request.urlopen, module.datetime)
    module.urllib.request.urlopen, module.datetime = fake_urlopen, _fake_datetime()
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = module.main()
    finally:
        module.urllib.request.urlopen, module.datetime = saved
    missions_file = DATA / "stores" / "missions.json"
    refused = DATA / "cache" / "logos-entreprises-refus.json"
    return {
        "code": code,
        "stdout": out.getvalue(),
        "missions": json.loads(missions_file.read_text(encoding="utf-8")) if missions_file.exists() else None,
        "refused": json.loads(refused.read_text(encoding="utf-8")) if refused.exists() else None,
        "logos": sorted(p.name for p in (DATA / "cache" / "logos-entreprises").glob("*")),
        "requests": requested,
    }


class MissionsCollectorTest(unittest.TestCase):
    """Free-Work offers ranked and summarized, logos cached, API failures reported."""

    def test_ranking_texts_and_summary(self) -> None:
        """Offers are read, ranked and summarized with their keywords and texts."""
        result = run_scenario(missions)
        self.assertEqual(result["code"], 0)
        written = result["missions"]
        keywords = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))["missions"]
        self.assertEqual(written["mots_cles"], keywords["mots_cles"])
        self.assertEqual(written["releve_a"], "2026-11-24T10:30")
        self.assertEqual(written["lues"], 6)
        self.assertEqual([row["id"] for row in written["offres"]], [1, 8, 5, 2])
        by_id = {row["id"]: row for row in written["offres"]}
        self.assertEqual(by_id[1]["tjm"], "500 à 600 €/j")
        self.assertEqual(by_id[1]["duree"], "6 mois")
        self.assertEqual(by_id[1]["teletravail"], "100 % télétravail")
        self.assertEqual(by_id[1]["lien"], "https://www.free-work.com/fr/tech-it/developpeur-php/job-mission/slug-1")
        self.assertEqual(by_id[1]["logo"], "/company-logos/acme-corp.png")
        self.assertEqual(by_id[2]["tjm"], "450 €/j")
        self.assertEqual(by_id[2]["duree"], "30 jours")
        self.assertEqual(by_id[2]["teletravail"], "télétravail partiel")
        self.assertEqual(by_id[5]["tjm"], "TJM non précisé")
        self.assertEqual(by_id[5]["duree"], "2 ans")
        self.assertEqual(by_id[5]["lieu"], "lieu non précisé")
        self.assertEqual(by_id[8]["duree"], "3")
        self.assertEqual(by_id[8]["entreprise"], "entreprise non précisée")
        self.assertEqual(by_id[8]["lien"], "https://www.free-work.com/fr/tech-it/developpeur/job-mission/slug-8")
        self.assertEqual(
            result["stdout"], "missions : 6 offres freelance lues sur 30 jours, 4 retenues (3 en 100 % télétravail)\n"
        )

    def test_logo_cache_and_refusals(self) -> None:
        result = run_scenario(missions)
        self.assertEqual(result["logos"], ["acme-corp.png"])
        self.assertEqual(result["refused"], {"beta-sarl": "2026-11-24", "gamma": "2026-11-24"})

    def test_api_failure_is_reported_and_degrades_to_no_offer(self) -> None:
        result = run_scenario(missions, api_failure=True)
        self.assertEqual(result["code"], 0)
        first = result["stdout"].splitlines()[0]
        self.assertEqual(first, f"missions : échec {missions_first_keyword()} p1 : <urlopen error offline>")
        self.assertEqual(
            result["stdout"].splitlines()[-1],
            "missions : 0 offres freelance lues sur 30 jours, 0 retenues (0 en 100 % télétravail)",
        )
        self.assertEqual(result["missions"]["offres"], [])

    def test_only_the_told_words_of_the_profile_count(self) -> None:
        self.assertTrue(missions.fits_profile("Webdesign et identité"))
        self.assertFalse(missions.fits_profile("Leadership"))
        with mock.patch.object(missions, "owner", Owner):
            self.assertFalse(missions.fits_profile("Lead"))

    def test_a_list_emptied_by_hand_looks_for_nothing(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(missions, "KEYWORDS", []),
            mock.patch.object(missions.urllib.request, "urlopen", side_effect=AssertionError("no request")),
            redirect_stdout(out),
        ):
            self.assertEqual(missions.main(), 0)
        self.assertIn("aucun mot clé", out.getvalue())


def missions_first_keyword() -> str:
    """First keyword of the settings the collector runs with."""
    config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    return config["missions"]["mots_cles"][0]


if __name__ == "__main__":
    unittest.main()
