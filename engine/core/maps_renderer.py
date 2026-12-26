#!/usr/bin/env python3
"""Background map behind the track of a run.

Then « juste un plan »: Esri's gray canvas (World Dark Gray and World Light Gray, public raster services of ArcGIS
Online, no key), two layers per theme: the base (JPEG) and the labels (PNG « Reference »). Attribution: Esri, HERE,
Garmin, © OpenStreetMap contributors. Rejected: CARTO (an « API KEY » watermark without a key) and standard
OpenStreetMap filtered in CSS (a « satellite » grain in the dark theme).

Shared by collectors/maps.py (the download into cartes/<layer>/<z>/<x>/<y>.<ext>) and build_site.py (the plan sent
to the page, which projects the track to Web Mercator at the same zoom). The use stays light: a few dozen tiles per
new run, kept on disk.

The keys of the plan (`z`, `tuiles`, `centre`, `boite`, `couches`, `attribution`), the theme names (`sombre`, `clair`)
and the folder names on disk are read by the page and by the files already downloaded: they keep their French names.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.paths import ROOT, cache_path

TILE_SIZE = 256  # side of a tile, in pixels
MAX_ZOOM = 16  # Esri's canvas stops at zoom 16
MIN_ZOOM = 9
TARGET_BOX = (560, 420)  # the track must fit in this box (world pixels): it sets the zoom
# tiles kept around the centre: they cover the box whatever its shape (tall on a desktop, wide on a phone)
HALF_WINDOW = 600
POLYLINE_PRECISION = 1e5
POLYLINE_ASCII_OFFSET = 63  # Google polyline encoding: each chunk is stored as a printable character
POLYLINE_CHUNK_BITS = 5
POLYLINE_CHUNK_MASK = 0x1F
POLYLINE_CONTINUATION_BIT = 0x20
FULL_LONGITUDE_DEGREES = 360
HALF_LONGITUDE_DEGREES = 180
ESRI_TILE_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_{name}/MapServer/tile/{z}/{y}/{x}"
# theme -> [(folder, extension, address)], from the base to the top
LAYERS = {
    "sombre": [
        ("sombre", "jpg", ESRI_TILE_URL.replace("{name}", "Dark_Gray_Base")),
        ("sombre-libelles", "png", ESRI_TILE_URL.replace("{name}", "Dark_Gray_Reference")),
    ],
    "clair": [
        ("clair", "jpg", ESRI_TILE_URL.replace("{name}", "Light_Gray_Base")),
        ("clair-libelles", "png", ESRI_TILE_URL.replace("{name}", "Light_Gray_Reference")),
    ],
}
ATTRIBUTION = "© Esri, HERE, Garmin, OpenStreetMap"


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Strava's encoded polyline (Google's format) to a list of (latitude, longitude)."""
    points: list[tuple[float, float]] = []
    index, lat, lng = 0, 0, 0
    while index < len(encoded):
        for axis in range(2):
            shift = result = 0
            while True:
                chunk = ord(encoded[index]) - POLYLINE_ASCII_OFFSET
                index += 1
                result |= (chunk & POLYLINE_CHUNK_MASK) << shift
                shift += POLYLINE_CHUNK_BITS
                if chunk < POLYLINE_CONTINUATION_BIT:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lng += delta
        points.append((lat / POLYLINE_PRECISION, lng / POLYLINE_PRECISION))
    return points


def project(lat: float, lng: float, zoom: int) -> tuple[float, float]:
    """Web Mercator: world pixels at the given zoom (tiles of 256)."""
    world = TILE_SIZE * 2**zoom
    radians = math.radians(lat)
    x = (lng + HALF_LONGITUDE_DEGREES) / FULL_LONGITUDE_DEGREES * world
    y = (1 - math.log(math.tan(radians) + 1 / math.cos(radians)) / math.pi) / 2 * world
    return x, y


@dataclass(slots=True)
class TilePlan:
    """The map behind a run: zoom, tiles [x, y], centre and bounding box in world pixels, layers per theme."""

    zoom: int
    tiles: list[list[int]]
    center: list[float]
    box: list[float]
    layers: dict[str, list[list[str]]]
    attribution: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the card plans (`build/health/workouts.py` reads them back)."""
        return {
            "z": self.zoom,
            "tuiles": self.tiles,
            "centre": self.center,
            "boite": self.box,
            "couches": self.layers,
            "attribution": self.attribution,
        }


def tile_plan(track: str | None, max_zoom: int = MAX_ZOOM, min_zoom: int = MIN_ZOOM) -> dict[str, Any] | None:
    """Zoom and tiles for a track: the highest zoom where it fits in TARGET_BOX, then the tiles around its centre.

    Returns None for a track of fewer than two points.
    """
    points = decode_polyline(track or "")
    if len(points) < 2:
        return None
    for zoom in range(max_zoom, min_zoom - 1, -1):
        xs, ys = zip(*(project(lat, lng, zoom) for lat, lng in points), strict=True)
        if max(xs) - min(xs) <= TARGET_BOX[0] and max(ys) - min(ys) <= TARGET_BOX[1]:
            break
    center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    last_tile = 2**zoom - 1
    x_first = max(0, int((center_x - HALF_WINDOW) // TILE_SIZE))
    x_last = min(last_tile, int((center_x + HALF_WINDOW) // TILE_SIZE))
    y_first = max(0, int((center_y - HALF_WINDOW) // TILE_SIZE))
    y_last = min(last_tile, int((center_y + HALF_WINDOW) // TILE_SIZE))
    return TilePlan(
        zoom=zoom,
        tiles=[[x, y] for x in range(x_first, x_last + 1) for y in range(y_first, y_last + 1)],
        center=[round(center_x, 1), round(center_y, 1)],
        box=[round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)],
        layers={theme: [[folder, ext] for folder, ext, _ in layers] for theme, layers in LAYERS.items()},
        attribution=ATTRIBUTION,
    ).to_dict()


def tile_path(  # noqa: PLR0913  # signature shared with collectors/maps.py, which this module cannot migrate
    project_folder: str | Path, layer: str, extension: str, *, z: int, x: int, y: int
) -> Path:
    """Where a tile lives on disk: `data/cache/cartes/<layer>/<z>/<x>/<y>.<ext>` for ROOT, or under custom folder."""
    base = Path(project_folder)
    if base.resolve() == ROOT:
        return cache_path("cartes", layer, str(z), str(x), f"{y}.{extension}")
    if base.name == "cartes":
        return base / layer / str(z) / str(x) / f"{y}.{extension}"
    return base / "cartes" / layer / str(z) / str(x) / f"{y}.{extension}"


def tile_url(template: str, *, z: int, x: int, y: int) -> str:
    """The address of one tile: fills the `{z}`, `{x}` and `{y}` slots of a layer's template."""
    return template.format(z=z, x=x, y=y)


def is_plan_complete(project_folder: str | Path, plan: dict[str, Any]) -> bool:
    """True when every tile of the plan is on disk, for every layer of every theme."""
    return all(
        tile_path(project_folder, folder, ext, z=plan["z"], x=x, y=y).is_file()
        for layers in LAYERS.values()
        for folder, ext, _ in layers
        for x, y in plan["tuiles"]
    )
