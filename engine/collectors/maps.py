#!/usr/bin/env python3
"""Download the map tiles drawn behind the track of the last runs, without AI.

Reads seances-strava.json, takes the same runs as "Ta dernière sortie" of the build (runs of 2 km or more with a
track, the last two), and downloads once the tiles of Esri's grey canvas (base and labels, dark and light sets)
around each track into cartes/<layer>/<z>/<x>/<y>.<ext> (see core/maps_renderer.py). Writes cartes.json: one plan per
run (zoom, tiles, centre), flagged `complet` when every file is there; the build only passes on complete plans. At
most 200 downloads per pass: the next pass finishes the work.
Started by refresh.py when seances-strava.json changed, or by hand: python3 collectors/maps.py [--force]
"""

from __future__ import annotations

import datetime
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import maps_renderer as renderer  # noqa: E402
from core.paths import cache_path, store_path  # noqa: E402

USER_AGENT = {
    "User-Agent": (
        "dashboard/1.0 (tableau de bord personnel sur un Mac, usage prive, "
        "quelques dizaines de tuiles par nouvelle sortie, gardees sur disque)"
    )
}
MAX_DOWNLOADS_PER_PASS = 200
TILE_TIMEOUT_SECONDS = 20
POLITE_DELAY_SECONDS = 0.05
MIN_RUN_KM = 2
RUNS_KEPT = 2
ERROR_TEXT_MAX_CHARS = 80
PNG_MAGIC = b"\x89PNG"
JPEG_MAGIC = b"\xff\xd8"
SOURCE_LABEL = (
    "canevas gris Esri (World Dark Gray / Light Gray, fond + libellés), "
    "attribution Esri, HERE, Garmin, © OpenStreetMap contributors"
)
_TILE_ERRORS = (OSError, urllib.error.URLError, http.client.HTTPException, ValueError)


@dataclass(slots=True)
class DownloadCounts:
    """Tiles fetched and failed during one pass; their sum is capped by MAX_DOWNLOADS_PER_PASS."""

    downloaded: int = 0
    failed: int = 0

    @property
    def attempts(self) -> int:
        """Downloads tried so far (successful and failed)."""
        return self.downloaded + self.failed


def _emit(*parts: object) -> None:
    """Write a line on stdout: refresh.py parses it and the journal shows it."""
    sys.stdout.write(" ".join(str(part) for part in parts) + "\n")


def _fetch_tile(url: str) -> bytes:
    """Download one tile; a body that is neither PNG nor JPEG raises ValueError (an error page, not a tile)."""
    request = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(request, timeout=TILE_TIMEOUT_SECONDS) as response:
        body = response.read()
    if not (body.startswith(PNG_MAGIC) or body.startswith(JPEG_MAGIC)):
        raise ValueError("ni PNG ni JPEG")
    return body


def _download_plan_tiles(plan: dict[str, Any], tiles_base: Path, *, force: bool, counts: DownloadCounts) -> None:
    """Download the missing tiles of one plan, layer by layer, until the per-pass ceiling.

    A missing tile leaves the plan incomplete: the page keeps its plain background until the next pass.
    """
    zoom = plan["z"]
    all_layers = [layer for layers in renderer.LAYERS.values() for layer in layers]
    for folder, extension, template in all_layers:
        for x, y in plan["tuiles"]:
            target = renderer.tile_path(tiles_base, folder, extension, z=zoom, x=x, y=y)
            if target.is_file() and not force:
                continue
            if counts.attempts >= MAX_DOWNLOADS_PER_PASS:
                break
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                target.write_bytes(_fetch_tile(renderer.tile_url(template, z=zoom, x=x, y=y)))
            except _TILE_ERRORS as error:
                counts.failed += 1
                _emit(f"  {folder} {zoom}/{x}/{y} : {str(error)[:ERROR_TEXT_MAX_CHARS]}")
                continue
            counts.downloaded += 1
            time.sleep(POLITE_DELAY_SECONDS)


def _runs_with_track(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The runs the "last run" card can draw: at least MIN_RUN_KM, with a duration and a track."""
    return [
        session
        for session in sessions
        if session.get("type") == "Course"
        and float(session.get("distance_km") or 0) >= MIN_RUN_KM
        and session.get("duree_min")
        and session.get("trace")
    ]


def _read_previous_plans(plans_file: Path) -> dict[str, Any]:
    """Plans of the previous pass (empty when the file is missing or unreadable)."""
    try:
        return json.loads(plans_file.read_text(encoding="utf-8")).get("sorties", {})
    except (OSError, ValueError):
        return {}


def _plan_runs(runs: list[dict[str, Any]], tiles_base: Path, *, force: bool, counts: DownloadCounts) -> dict[str, Any]:
    """Plan and download the tiles of the last runs, the most recent first so its plan is complete after one pass."""
    plans: dict[str, Any] = {}
    for run in reversed(runs[-RUNS_KEPT:]):
        plan = renderer.tile_plan(run["trace"])
        if not plan:
            continue
        _download_plan_tiles(plan, tiles_base, force=force, counts=counts)
        plan["complet"] = renderer.is_plan_complete(tiles_base, plan)
        plan["date"] = run.get("date")
        plans[str(run.get("id"))] = plan
    return plans


def _keep_older_plans(plans: dict[str, Any], previous: dict[str, Any], tiles_base: Path) -> None:
    """Older runs keep their plan while their files exist (the build only shows one)."""
    for key, plan in previous.items():
        if key not in plans and plan.get("tuiles") and renderer.is_plan_complete(tiles_base, plan):
            plans[key] = plan


def main() -> int:
    """Entry point: returns 1 when seances-strava.json is unreadable, else 0 (also when there is nothing to draw)."""
    try:
        sessions = json.loads(store_path("seances-strava.json").read_text(encoding="utf-8")).get("seances", [])
    except (OSError, ValueError) as error:
        _emit(f"seances-strava.json illisible : {error}")
        return 1
    runs = _runs_with_track(sessions)
    if not runs:
        _emit("aucune course de 2 km et plus avec un tracé")
        return 0
    plans_file = store_path("cartes.json", ensure=True)
    previous = _read_previous_plans(plans_file)
    tiles_base = cache_path("cartes").parent
    counts = DownloadCounts()
    plans = _plan_runs(runs, tiles_base, force="--force" in sys.argv, counts=counts)
    _keep_older_plans(plans, previous, tiles_base)
    payload = {
        "releve_le": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "source": SOURCE_LABEL,
        "sorties": plans,
    }
    plans_file.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    complete = sum(1 for plan in plans.values() if plan.get("complet"))
    _emit(
        f"{len(plans)} plan(s), {complete} complet(s), "
        f"{counts.downloaded} tuile(s) téléchargée(s), {counts.failed} échec(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
