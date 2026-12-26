#!/usr/bin/env python3
"""Characterization test of the Strava collector (collectors/strava.py).

Strava is replaced by a fake API that routes on the URL, the secrets store and the data folder by temporary ones, the
date and the clock by fixed values: no network, no real account. Three runs are replayed (a first run that renews the
token, a second run that keeps what was read, a run where the detail requests fail) and what they print and write is
frozen by hashes taken on the code before its readability refactoring: the collector's printed lines are shown by the
refresh journal and its files are read by the builders, so neither may change.

python3 -I tests/test_collector_strava.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import re
import runpy
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from collectors import strava  # noqa: E402

NOW = 1_800_000_000


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> FixedDate:
        return cls(2026, 11, 24)


FAKE_DATETIME = types.SimpleNamespace(
    date=FixedDate, datetime=datetime.datetime, time=datetime.time, timedelta=datetime.timedelta
)


def activity(ident: int, sport: str, day: str, **extra: object) -> dict[str, object]:
    """One Strava activity of a sport on a day, defaults overridden by `extra`."""
    return {
        "id": ident,
        "name": f"Activity {ident}",
        "sport_type": sport,
        "start_date_local": f"{day}T07:30:00Z",
        "distance": extra.pop("distance", 0),
        "moving_time": extra.pop("moving_time", 1800),
        "elapsed_time": extra.pop("elapsed_time", 1900),
        "total_elevation_gain": extra.pop("elevation", 12.4),
        **extra,
    }


LIST = [
    activity(1, "Run", "2026-11-20", distance=5200, average_heartrate=151.4, max_heartrate=171, suffer_score=40),
    activity(2, "WeightTraining", "2026-11-21"),
    activity(3, "Ride", "2026-11-19", distance=20000, kilojoules=500),
    activity(4, "Run", "2026-11-18", distance=1500),
    activity(5, "Kayak", "2026-11-17"),
]
DETAILS = {
    "1": {
        "splits_metric": [
            {
                "split": 1,
                "distance": 1000.4,
                "moving_time": 330,
                "average_heartrate": 148.6,
                "elevation_difference": 2.0,
            },
            {"split": 2, "distance": 999.0, "moving_time": 325},
        ],
        "best_efforts": [{"name": "1K", "elapsed_time": 300, "pr_rank": 1}, {"name": "2K", "elapsed_time": 640}],
        "max_heartrate": 173.2,
        "calories": 410,
    },
    "2": {"calories": 250.4, "description": " - x4 54kg rowing ", "device_name": "Watch"},
}
STREAM = {
    "time": {"data": list(range(0, 600, 5))},
    "distance": {"data": [i * 12.0 for i in range(120)]},
    "velocity_smooth": {"data": [3.0 + (i % 5) * 0.1 for i in range(120)]},
    "heartrate": {"data": [140 + i % 20 for i in range(120)]},
}


class FakeStrava:
    """Fake Strava HTTP layer answering by URL and recording every call."""

    def __init__(self, fail_details: bool = False) -> None:
        self.fail_details, self.calls = fail_details, []

    def __call__(self, url: str, data: bytes | None = None, token: str | None = None) -> Any:
        self.calls.append((url, token))
        if url.endswith("/oauth/token"):
            return {"access_token": "new-access", "refresh_token": "new-refresh", "expires_at": NOW + 21600}
        if "/streams" in url:
            if self.fail_details:
                raise OSError("rate limited")
            return STREAM
        if "athlete/activities" in url:
            page = int(re.search(r"[?&]page=(\d+)", url).group(1))
            return LIST if page == 1 else []
        ident = url.rsplit("/", 1)[1]
        if self.fail_details:
            raise OSError("rate limited")
        return DETAILS.get(ident, {})


def digest(text: str) -> str:
    """Short SHA-256 of a text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class Run:
    """One replay of the collector in a data folder that persists between runs."""

    def __init__(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.folder = Path(self._dir.name)
        self.written_secrets: dict[str, str] = {}

    def cleanup(self) -> None:
        """Delete the temporary data folder."""
        self._dir.cleanup()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.cleanup()

    def go(self, expires_at: int, fail_details: bool = False) -> dict:
        """Run the collector with a token expiring at `expires_at`; return digests of its output, files and secrets."""
        api = FakeStrava(fail_details)
        secrets = {
            "strava_app": {"client_id": "cid", "client_secret": "csecret"},
            "strava_jeton": {"refresh_token": "old-refresh", "access_token": "old-access", "expires_at": expires_at},
        }
        out = io.StringIO()
        with (
            mock.patch.object(strava, "api_request", api),
            mock.patch.object(strava, "read_json_secret", secrets.get),
            mock.patch.object(strava, "write_secret", lambda name, value: self.written_secrets.update({name: value})),
            mock.patch.object(strava, "store_path", lambda name, ensure=False: self.folder / name),
            mock.patch.object(strava, "datetime", FAKE_DATETIME),
            mock.patch.object(strava.time, "time", lambda: NOW),
            mock.patch.dict(strava.os.environ, {"MUSCU_DETAILS": "6"}),
            redirect_stdout(out),
        ):
            code = strava.main()
        files = {p.name: digest(p.read_text(encoding="utf-8")) for p in sorted(self.folder.iterdir())}
        return {
            "code": code,
            "stdout": digest(out.getvalue()),
            "lines": out.getvalue().splitlines(),
            "files": files,
            "calls": len(api.calls),
            "secrets": digest(json.dumps(self.written_secrets, sort_keys=True)),
        }

    def read(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))


GOLDEN = {
    "first": {
        "stdout": "f5e7bdf846eb0c17",
        "files": {
            "courses-historique.json": "ef7b535979449cd7",
            "muscu-historique.json": "1793c0684d258887",
            "seances-strava.json": "39ab9f017c609d6f",
        },
        "calls": 9,
        "secrets": "ef4405f8ffc2607c",
    },
    "second": {
        "stdout": "1df0dd0f34cf37b4",
        "files": {
            "courses-historique.json": "ef7b535979449cd7",
            "muscu-historique.json": "1793c0684d258887",
            "seances-strava.json": "6aba50ccc095c5f4",
        },
        "calls": 2,
        "secrets": "44136fa355b3678a",
    },
    "failing": {
        "stdout": "5369328c874429f0",
        "files": {
            "courses-historique.json": "ef7b535979449cd7",
            "muscu-historique.json": "f5be14fc2c09ed84",
            "seances-strava.json": "73386610101d011c",
        },
        "calls": 8,
        "secrets": "44136fa355b3678a",
    },
}


class CollectorTests(unittest.TestCase):
    """Whole runs of the Strava collector: token renewal, known details, failing requests, no secrets."""

    def test_a_first_run_renews_the_token_and_writes_the_three_files(self) -> None:
        with Run() as run:
            result = run.go(expires_at=NOW + 10)
            self.assertEqual(result["code"], 0)
            self.assertEqual(
                sorted(result["files"]), ["courses-historique.json", "muscu-historique.json", "seances-strava.json"]
            )
            self.assertEqual(json.loads(run.written_secrets["strava_jeton"])["access_token"], "new-access")
            sessions = run.read("seances-strava.json")["seances"]
            self.assertEqual([s["id"] for s in sessions], ["5", "4", "3", "1", "2"])
            by_id = {s["id"]: s for s in sessions}
            self.assertEqual(
                (by_id["1"]["type"], by_id["1"]["distance_km"], by_id["1"]["fc_max"]),
                ("Course", 5.2, 173),
            )
            self.assertEqual((by_id["5"]["type"], by_id["3"]["energie_kcal"]), ("Kayak", 120))
            self.assertEqual(by_id["2"]["energie_kcal"], 250)
            self.assertEqual([x["km"] for x in by_id["1"]["splits"]], [1, 2])
            self.assertEqual([x["nom"] for x in by_id["1"]["efforts"]], ["1K"])
            self.assertEqual(len(by_id["1"]["serie"]), 120)
            self.assertNotIn("splits", by_id["4"])
            self.assertEqual(result["lines"][0], "strava : 5 séance(s) depuis 2026-05-01, dernière 2026-11-21")
            self.assertEqual(GOLDEN["first"], {k: result[k] for k in ("stdout", "files", "calls", "secrets")})

    def test_a_valid_token_is_not_renewed_and_known_details_are_kept(self) -> None:
        with Run() as run:
            run.go(expires_at=NOW + 10)
            run.written_secrets.clear()
            result = run.go(expires_at=NOW + 99999)
            self.assertEqual(run.written_secrets, {})
            sessions = {s["id"]: s for s in run.read("seances-strava.json")["seances"]}
            self.assertIn("splits", sessions["1"])
            self.assertEqual(GOLDEN["second"], {k: result[k] for k in ("stdout", "files", "calls", "secrets")})

    def test_failing_detail_requests_are_reported_and_do_not_stop_the_run(self) -> None:
        with Run() as run:
            result = run.go(expires_at=NOW + 99999, fail_details=True)
            self.assertEqual(result["code"], 0)
            self.assertTrue(
                any(line.startswith("strava : détail 1 non relevé (rate limited)") for line in result["lines"])
            )
            self.assertTrue(any(line.startswith("strava : courbe 1 non relevée") for line in result["lines"]))
            self.assertEqual(GOLDEN["failing"], {k: result[k] for k in ("stdout", "files", "calls", "secrets")})

    def test_a_listed_session_keeps_the_wire_key_order(self) -> None:
        session = strava._session_of({"id": 9, "start_date_local": "2026-11-21T07:05:00Z", "kilojoules": 100})
        self.assertEqual(
            list(session),
            ["id", "nom", "type", "date", "heure", "lieu", "distance_km", "duree_min", "duree_totale_min"]
            + ["denivele_m", "effort", "energie_kcal", "succes", "records", "lien", "trace", "fc_moy", "fc_max"],
        )
        self.assertEqual((session["heure"], session["type"], session["distance_km"]), ("07:05", "Autre", None))
        self.assertEqual(session["energie_kcal"], round(100 * strava.KILOJOULES_TO_KCAL))

    def test_without_secrets_it_says_so(self) -> None:
        out = io.StringIO()
        with mock.patch.object(strava, "read_json_secret", lambda name: None), redirect_stdout(out):
            self.assertEqual(strava.main(), 0)
        self.assertIn("strava non configuré", out.getvalue())


class LastLineOfDefenceTests(unittest.TestCase):
    def test_an_unexpected_failure_prints_one_journal_line_and_exits_1(self) -> None:
        out = io.StringIO()
        with (
            mock.patch("core.keychain_secrets.read_json_secret", side_effect=RuntimeError("keychain locked")),
            redirect_stdout(out),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_path(str(ROOT / "collectors" / "strava.py"), run_name="__main__")
        self.assertEqual((raised.exception.code, out.getvalue()), (1, "strava : échec RuntimeError keychain locked\n"))


if __name__ == "__main__":
    unittest.main()
