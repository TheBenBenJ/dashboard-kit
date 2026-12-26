#!/usr/bin/env python3
"""Characterization test of collectors/maps.py (map tiles behind the last run's track), offline.

A fake `urlopen` serves tiles (a valid PNG, a bad body, a network error), the data folder is a temp dir and the clock
is frozen: the printed summary line (parsed by refresh.py), the exit code and the written `cartes.json` are frozen
here before the readability refactoring and must not change.

python3 -I tests/test_collector_maps.py
"""

from __future__ import annotations

import atexit
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
_DATA_DIR = tempfile.TemporaryDirectory(prefix="dashboard-maps-")
atexit.register(_DATA_DIR.cleanup)
DATA = Path(_DATA_DIR.name)
os.environ["DASHBOARD_DATA"] = str(DATA)
sys.path.insert(0, str(ROOT))
from collectors import maps  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20
FIXED_NOW = datetime.datetime(2026, 11, 24, 10, 30)


def encode_polyline(points: list[tuple[float, float]]) -> str:
    """Google polyline encoding (precision 5), enough to build a made-up track."""
    out, last_lat, last_lng = [], 0, 0
    for lat, lng in points:
        for value, last in ((round(lat * 1e5), last_lat), (round(lng * 1e5), last_lng)):
            delta = value - last
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                out.append(chr((0x20 | (delta & 0x1F)) + 63))
                delta >>= 5
            out.append(chr(delta + 63))
        last_lat, last_lng = round(lat * 1e5), round(lng * 1e5)
    return "".join(out)


TRACK = encode_polyline([(48.1100, -1.6700), (48.1150, -1.6650), (48.1200, -1.6600)])
PARIS = encode_polyline([(48.8500, 2.3400), (48.8550, 2.3450), (48.8600, 2.3500)])
SESSIONS = {
    "seances": [
        {"id": 1, "type": "Course", "distance_km": 5, "duree_min": 30, "trace": TRACK, "date": "2026-11-20"},
        {"id": 2, "type": "Course", "distance_km": 1, "duree_min": 6, "trace": TRACK, "date": "2026-11-21"},
        {"id": 3, "type": "Velo", "distance_km": 40, "duree_min": 90, "trace": TRACK, "date": "2026-11-22"},
        {"id": 4, "type": "Course", "distance_km": 8, "duree_min": 45, "trace": None, "date": "2026-11-23"},
        {"id": 5, "type": "Course", "distance_km": 6, "duree_min": 35, "trace": PARIS, "date": "2026-11-24"},
    ]
}


class _Response(io.BytesIO):
    """`urlopen` response stand-in usable as a context manager."""

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def run_scenario(module: ModuleType, *, argv: list[str], bodies: list[object], clean: bool = True) -> dict:
    """Run module.main() on the sessions above; `bodies` are served in turn (bytes, or an exception to raise)."""
    for stale in DATA.rglob("*"):
        if clean and stale.is_file() and stale.name != "seances-strava.json":
            stale.unlink()
    (DATA / "stores").mkdir(parents=True, exist_ok=True)
    (DATA / "stores" / "seances-strava.json").write_text(json.dumps(SESSIONS), encoding="utf-8")
    served: list[str] = []

    def fake_urlopen(request: object, timeout: float = 0) -> _Response:
        served.append(request.full_url)
        body = bodies[(len(served) - 1) % len(bodies)]
        if isinstance(body, Exception):
            raise body
        return _Response(body)

    class _FrozenDatetime(datetime.datetime):
        """`datetime` whose `now()` is the frozen moment of the test."""

        @classmethod
        def now(cls, tz: object = None) -> datetime.datetime:
            return FIXED_NOW

    saved = (module.urllib.request.urlopen, module.time.sleep, module.datetime.datetime, sys.argv)
    module.urllib.request.urlopen, module.time.sleep = fake_urlopen, lambda seconds: None
    module.datetime.datetime = _FrozenDatetime
    sys.argv = ["maps.py", *argv]
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = module.main()
    finally:
        module.urllib.request.urlopen, module.time.sleep, module.datetime.datetime, sys.argv = saved
    maps_file = DATA / "stores" / "cartes.json"
    written = json.loads(maps_file.read_text(encoding="utf-8")) if maps_file.exists() else None
    return {"code": code, "stdout": out.getvalue(), "requests": len(served), "cartes": written}


class MapsCollectorTest(unittest.TestCase):
    """Map tiles downloaded behind the last run's track, in budgeted passes."""

    def test_downloads_stop_at_the_ceiling_and_the_first_plan_is_complete(self) -> None:
        result = run_scenario(maps, argv=[], bodies=[PNG])
        self.assertEqual(result["code"], 0)
        self.assertEqual(result["stdout"], "2 plan(s), 1 complet(s), 200 tuile(s) téléchargée(s), 0 échec(s)\n")
        self.assertEqual(result["requests"], 200)
        plans = result["cartes"]["sorties"]
        self.assertEqual(list(plans), ["5", "1"])
        self.assertTrue(plans["5"]["complet"])
        self.assertFalse(plans["1"]["complet"])
        self.assertEqual(plans["5"]["date"], "2026-11-24")
        self.assertEqual(result["cartes"]["releve_le"], "2026-11-24T10:30")

    def test_next_pass_finishes_the_work_and_force_downloads_again(self) -> None:
        run_scenario(maps, argv=[], bodies=[PNG])
        second = run_scenario(maps, argv=[], bodies=[PNG], clean=False)
        self.assertEqual(second["requests"], 20)
        self.assertTrue(second["cartes"]["sorties"]["1"]["complet"])
        third = run_scenario(maps, argv=[], bodies=[PNG], clean=False)
        self.assertEqual(third["requests"], 0)
        forced = run_scenario(maps, argv=["--force"], bodies=[PNG], clean=False)
        self.assertEqual(forced["requests"], 200)

    def test_failed_tiles_leave_the_plan_incomplete(self) -> None:
        bad = [b"<html>", urllib.error.URLError("down"), TimeoutError("slow")]
        result = run_scenario(maps, argv=[], bodies=bad)
        self.assertEqual(result["code"], 0)
        lines = result["stdout"].splitlines()
        self.assertEqual(lines[-1], "2 plan(s), 0 complet(s), 0 tuile(s) téléchargée(s), 200 échec(s)")
        self.assertEqual(lines[0].split(" : ")[1], "ni PNG ni JPEG")
        self.assertEqual(lines[1].split(" : ")[1], "<urlopen error down>")
        self.assertEqual(lines[2].split(" : ")[1], "slow")
        self.assertFalse(result["cartes"]["sorties"]["5"]["complet"])

    def test_no_run_with_a_track(self) -> None:
        saved = list(SESSIONS["seances"])
        SESSIONS["seances"] = [s for s in saved if s["id"] not in (1, 5)]
        try:
            result = run_scenario(maps, argv=[], bodies=[PNG])
        finally:
            SESSIONS["seances"] = saved
        self.assertEqual((result["code"], result["stdout"]), (0, "aucune course de 2 km et plus avec un tracé\n"))

    def test_unreadable_sessions_file_exits_with_one(self) -> None:
        run_scenario(maps, argv=[], bodies=[PNG])
        (DATA / "stores" / "seances-strava.json").write_text("{not json", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = maps.main()
        self.assertEqual(code, 1)
        self.assertTrue(out.getvalue().startswith("seances-strava.json illisible : "))


if __name__ == "__main__":
    unittest.main()
