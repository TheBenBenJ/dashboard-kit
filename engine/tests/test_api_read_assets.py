#!/usr/bin/env python3
"""Characterization test of the cached assets served by api/read_routes.py: exercise pictures and map tiles.

Every answer (status, headers, body) is recorded through the fake handler of `api_fakes`, files live in the throw-away
data folder: no network.

python3 -I tests/test_api_read_assets.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402,F401  (redirects the data folder before api/ is imported)

from api import read_routes  # noqa: E402
from core.paths import cache_path  # noqa: E402


def answer(serve, raw_path: str) -> tuple:
    """What a route sent for `raw_path`: (status, headers, body) or the plain reply."""
    handler = api_fakes.FakeHandler(path=raw_path)
    serve(handler, raw_path)
    return handler.sent or (handler.response_code, handler.response_headers, handler.wfile.getvalue())


class CachedAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        for parts in (
            ("exercices", "squat.jpg"),
            ("exercices", "squat.svg"),
            ("exercices", "muscles", "dos.svg"),
            ("exercices", "muscles", "dos.jpg"),
            ("cartes", "sombre", "15", "16000", "11000.png"),
            ("cartes", "clair-libelles", "3", "4", "5.jpg"),
        ):
            path = cache_path(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("/".join(parts)).encode())

    def test_exercise_pictures_and_muscle_maps(self) -> None:
        serve = read_routes._serve_exercise_asset
        photo = answer(serve, "/exercises/squat.jpg?v=2")
        self.assertEqual(photo[0], 200)
        self.assertIn(("Content-Type", "image/jpeg"), photo[1])
        self.assertIn(("Cache-Control", f"public, max-age={read_routes.ONE_DAY_SECONDS}"), photo[1])
        self.assertEqual(photo[2], b"exercices/squat.jpg")
        muscles = answer(serve, "/exercises/muscles/dos.svg")
        self.assertEqual((muscles[0], muscles[2]), (200, b"exercices/muscles/dos.svg"))
        self.assertIn(("Content-Type", "image/svg+xml"), muscles[1])
        for refused in (
            "/exercises/squat.svg",
            "/exercises/muscles/dos.jpg",
            "/exercises/absent.jpg",
            "/exercises/x.gif",
        ):
            self.assertEqual(answer(serve, refused), (404, b"{}", "application/json; charset=utf-8"), refused)

    def test_map_tiles(self) -> None:
        serve = read_routes._serve_map_tile
        tile = answer(serve, "/map-tiles/sombre/15/16000/11000.png")
        self.assertEqual((tile[0], tile[2]), (200, b"cartes/sombre/15/16000/11000.png"))
        self.assertIn(("Content-Type", "image/png"), tile[1])
        self.assertIn(("Cache-Control", f"public, max-age={read_routes.ONE_WEEK_SECONDS}"), tile[1])
        labels = answer(serve, "/map-tiles/clair-libelles/3/4/5.jpg?x")
        self.assertIn(("Content-Type", "image/jpeg"), labels[1])
        for refused in ("/map-tiles/sombre/15/1/2.png", "/map-tiles/autre/1/2/3.png", "/map-tiles/sombre/123/1/2.png"):
            self.assertEqual(answer(serve, refused), (404, b"{}", "application/json; charset=utf-8"), refused)


if __name__ == "__main__":
    unittest.main()
