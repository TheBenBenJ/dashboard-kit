#!/usr/bin/env python3
"""Characterization test of the activity map module (core/maps_renderer.py).

It decodes Strava's polylines, projects them to Web Mercator and plans the tiles to download for the page. The plan
is sent to the page and the tiles live on disk by name (cartes/<layer>/<z>/<x>/<y>.<ext>): the expected values below
were produced by the module before its readability refactoring and must not change (only the Python names may).

python3 -I tests/test_maps_renderer.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import maps_renderer as maps  # noqa: E402


def encode_polyline(points: list[tuple[float, float]]) -> str:
    """The Google polyline format that Strava uses (only to build test inputs)."""
    out, previous_lat, previous_lng = [], 0, 0
    for lat, lng in points:
        for value, previous in ((round(lat * 1e5), previous_lat), (round(lng * 1e5), previous_lng)):
            delta = value - previous
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                out.append(chr((0x20 | (delta & 0x1F)) + 63))
                delta >>= 5
            out.append(chr(delta + 63))
        previous_lat, previous_lng = round(lat * 1e5), round(lng * 1e5)
    return "".join(out)


SHORT_RUN = [(47.1173, 7.5922), (47.1210, 7.6000), (47.1250, 7.6050), (47.1290, 7.6100)]
LONG_RIDE = [(48.0, 7.27), (48.4, 8.07)]
GOLDEN = json.loads(
    r"""
{
 "trace": "crq~Ggzim@cVwo@_Xg^_Xg^",
 "decoded": [
  [
   47.1173,
   7.5922
  ],
  [
   47.121,
   7.6
  ],
  [
   47.125,
   7.605
  ],
  [
   47.129,
   7.61
  ]
 ],
 "google_sample": [
  [
   38.5,
   -120.2
  ],
  [
   40.7,
   -120.95
  ],
  [
   43.252,
   -126.453
  ]
 ],
 "project": [
  136600.47132444443,
  92077.5387213882
 ],
 "plan": {
  "z": 15,
  "tuiles": [
   [
    17073,
    11506
   ],
   [
    17073,
    11507
   ],
   [
    17073,
    11508
   ],
   [
    17073,
    11509
   ],
   [
    17073,
    11510
   ],
   [
    17073,
    11511
   ],
   [
    17074,
    11506
   ],
   [
    17074,
    11507
   ],
   [
    17074,
    11508
   ],
   [
    17074,
    11509
   ],
   [
    17074,
    11510
   ],
   [
    17074,
    11511
   ],
   [
    17075,
    11506
   ],
   [
    17075,
    11507
   ],
   [
    17075,
    11508
   ],
   [
    17075,
    11509
   ],
   [
    17075,
    11510
   ],
   [
    17075,
    11511
   ],
   [
    17076,
    11506
   ],
   [
    17076,
    11507
   ],
   [
    17076,
    11508
   ],
   [
    17076,
    11509
   ],
   [
    17076,
    11510
   ],
   [
    17076,
    11511
   ],
   [
    17077,
    11506
   ],
   [
    17077,
    11507
   ],
   [
    17077,
    11508
   ],
   [
    17077,
    11509
   ],
   [
    17077,
    11510
   ],
   [
    17077,
    11511
   ],
   [
    17078,
    11506
   ],
   [
    17078,
    11507
   ],
   [
    17078,
    11508
   ],
   [
    17078,
    11509
   ],
   [
    17078,
    11510
   ],
   [
    17078,
    11511
   ]
  ],
  "centre": [
   4371422.5,
   2946280.9
  ],
  "boite": [
   4371215.1,
   2946080.6,
   4371629.9,
   2946481.2
  ],
  "couches": {
   "sombre": [
    [
     "sombre",
     "jpg"
    ],
    [
     "sombre-libelles",
     "png"
    ]
   ],
   "clair": [
    [
     "clair",
     "jpg"
    ],
    [
     "clair-libelles",
     "png"
    ]
   ]
  },
  "attribution": "© Esri, HERE, Garmin, OpenStreetMap"
 },
 "plan_big": {
  "z": 9,
  "tuiles": [
   [
    264,
    175
   ],
   [
    264,
    176
   ],
   [
    264,
    177
   ],
   [
    264,
    178
   ],
   [
    264,
    179
   ],
   [
    265,
    175
   ],
   [
    265,
    176
   ],
   [
    265,
    177
   ],
   [
    265,
    178
   ],
   [
    265,
    179
   ],
   [
    266,
    175
   ],
   [
    266,
    176
   ],
   [
    266,
    177
   ],
   [
    266,
    178
   ],
   [
    266,
    179
   ],
   [
    267,
    175
   ],
   [
    267,
    176
   ],
   [
    267,
    177
   ],
   [
    267,
    178
   ],
   [
    267,
    179
   ],
   [
    268,
    175
   ],
   [
    268,
    176
   ],
   [
    268,
    177
   ],
   [
    268,
    178
   ],
   [
    268,
    179
   ],
   [
    269,
    175
   ],
   [
    269,
    176
   ],
   [
    269,
    177
   ],
   [
    269,
    178
   ],
   [
    269,
    179
   ]
  ],
  "centre": [
   68328.6,
   45453.3
  ],
  "boite": [
   68182.9,
   45344.0,
   68474.2,
   45562.5
  ],
  "couches": {
   "sombre": [
    [
     "sombre",
     "jpg"
    ],
    [
     "sombre-libelles",
     "png"
    ]
   ],
   "clair": [
    [
     "clair",
     "jpg"
    ],
    [
     "clair-libelles",
     "png"
    ]
   ]
  },
  "attribution": "© Esri, HERE, Garmin, OpenStreetMap"
 },
 "plan_none": [
  null,
  null,
  null
 ],
 "url": "https://t/3/5/4"
}
"""
)


class PolylineTests(unittest.TestCase):
    """Polyline decoding and world-pixel projection."""

    def test_decodes_the_documented_google_example(self) -> None:
        self.assertEqual(
            [list(p) for p in maps.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")], GOLDEN["google_sample"]
        )

    def test_decodes_what_the_test_encoder_encodes(self) -> None:
        decoded = maps.decode_polyline(encode_polyline(SHORT_RUN))
        self.assertEqual([list(p) for p in decoded], GOLDEN["decoded"])
        for (lat, lng), (expected_lat, expected_lng) in zip(decoded, SHORT_RUN, strict=True):
            self.assertAlmostEqual(lat, expected_lat, places=5)
            self.assertAlmostEqual(lng, expected_lng, places=5)

    def test_projects_to_world_pixels(self) -> None:
        self.assertEqual(list(maps.project(47.1173, 7.5922, 10)), GOLDEN["project"])


class PlanTests(unittest.TestCase):
    """Tile plans: frozen short run, zoom of a long ride, no track, file names, completeness."""

    def test_the_plan_for_a_short_run_is_frozen(self) -> None:
        self.assertEqual(maps.tile_plan(encode_polyline(SHORT_RUN)), GOLDEN["plan"])

    def test_the_plan_keeps_its_key_order(self) -> None:
        plan = maps.tile_plan(encode_polyline(SHORT_RUN))
        self.assertEqual(list(plan), ["z", "tuiles", "centre", "boite", "couches", "attribution"])

    def test_a_long_ride_gets_a_lower_zoom(self) -> None:
        plan = maps.tile_plan(encode_polyline(LONG_RIDE))
        self.assertEqual(plan, GOLDEN["plan_big"])
        self.assertLess(plan["z"], GOLDEN["plan"]["z"])

    def test_no_track_or_a_single_point_gives_no_plan(self) -> None:
        self.assertEqual(
            [maps.tile_plan(None), maps.tile_plan(""), maps.tile_plan(encode_polyline([(48.1, 7.67)]))],
            GOLDEN["plan_none"],
        )

    def test_the_layers_and_files_are_named_as_on_disk(self) -> None:
        self.assertEqual(maps.tile_url("https://t/{z}/{y}/{x}", z=3, x=4, y=5), "https://t/3/5/4")
        self.assertEqual(
            maps.tile_path("/data", "sombre", "jpg", z=15, x=1, y=2), Path("/data/cartes/sombre/15/1/2.jpg")
        )
        self.assertEqual(sorted(maps.LAYERS), ["clair", "sombre"])

    def test_a_plan_is_complete_only_when_every_tile_of_every_layer_is_on_disk(self) -> None:
        plan = maps.tile_plan(encode_polyline(SHORT_RUN))
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(maps.is_plan_complete(folder, plan))
            written = []
            for layers in maps.LAYERS.values():
                for layer, extension, _ in layers:
                    for x, y in plan["tuiles"]:
                        path = maps.tile_path(folder, layer, extension, z=plan["z"], x=x, y=y)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(b"tile")
                        written.append(path)
            self.assertTrue(maps.is_plan_complete(folder, plan))
            written[0].unlink()
            self.assertFalse(maps.is_plan_complete(folder, plan))


if __name__ == "__main__":
    unittest.main()
