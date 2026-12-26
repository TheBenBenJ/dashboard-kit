#!/usr/bin/env python3
"""Every point of the run's reading has a figure and a mini chart, none of its cells is empty."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.health.post_run import decorate_run_reading

RUN = {
    "fc_moy": 160.4,
    "zones_fc_s": [12, 79, 580, 833, 0],
    "splits": [
        {"km": 1, "m": 1000, "s": 281, "fc": 161},
        {"km": 2, "m": 1000, "s": 323, "fc": 163},
        {"km": 3, "m": 90},
    ],
}


def _reading() -> dict:
    """A reading whose heart and tolerance points have no figure."""
    return {"points": [{"titre": f"{name}.", "sous": "texte"} for name in ("Effort", "Allure", "Cœur", "Tolérance")]}


def _recovery(*values: int | None) -> dict:
    """Recovery block: seven days before the run, the run, then the days after."""
    return {"indice": [None if value is None else {"v": value} for value in values]}


class RunReadingVisualsTest(unittest.TestCase):
    """`decorate_run_reading`."""

    def test_every_point_gets_a_chart(self) -> None:
        """Zones in minutes, pace with the fastest on top, heart rate, recovery index."""
        reading = _reading()
        decorate_run_reading(reading, RUN, _recovery(72, 100, 49, 49, 49, 50, 2, 100, 27, None))
        effort, pace, heart, tolerance = reading["points"]
        self.assertEqual(effort["viz"]["valeurs"], [0, 1, 10, 14, 0])
        self.assertEqual(effort["viz"]["forts"], [False, False, False, True, True])
        self.assertEqual(pace["viz"]["points"], [[1, -281], [2, -323]])
        self.assertEqual((heart["valeur"], heart["viz"]["points"]), ("160 bpm", [[1, 161], [2, 163]]))
        self.assertEqual((tolerance["valeur"], tolerance["sous"][:22]), ("27 / 100", "récupération à J+1 · j"))
        self.assertEqual(tolerance["viz"]["libelles"][-2:], ["sortie", "J+1"])

    def test_existing_figures_are_kept(self) -> None:
        """A drift or a journal reference stays the figure of its cell."""
        reading = _reading()
        reading["points"][2]["valeur"], reading["points"][3]["valeur"] = "4 %", "1 sur 3"
        decorate_run_reading(reading, RUN, _recovery(*[50] * 9))
        self.assertEqual([point.get("valeur") for point in reading["points"][2:]], ["4 %", "1 sur 3"])

    def test_nothing_to_draw(self) -> None:
        """No reading, or no data: nothing is invented."""
        decorate_run_reading(None, RUN, None)
        reading = _reading()
        decorate_run_reading(reading, {}, None)
        self.assertNotIn("viz", reading["points"][0])
        self.assertNotIn("valeur", reading["points"][3])


if __name__ == "__main__":
    unittest.main()
