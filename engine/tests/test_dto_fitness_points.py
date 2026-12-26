#!/usr/bin/env python3
"""Freeze the race projection and weather slot added to the Forme KPIs and points.

python3 -I tests/test_dto_fitness_points.py
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")
from build.health import themes  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class FitnessPointsTest(unittest.TestCase):
    """Both injections keep their position, keys and texts."""

    def _projection(self, gap_s: int) -> tuple[list[Any], list[Any]]:
        """KPIs and points after the projection, for this gap with the target pace."""
        projection = {"distance_km": 10, "temps": "52 min", "allure": "5:12", "ecart_s": gap_s, "texte": "Texte."}
        kpis: list[Any] = ["first", "second"]
        points: list[Any] = ["point"]
        with mock.patch.object(themes, "run_projection", return_value=projection):
            themes._inject_run_projection(kpis, points)
        return kpis, points

    def test_projection(self) -> None:
        """The KPI goes second, the point last; the tone follows the gap."""
        for gap_s, tone in ((0, "bon"), (12, "info")):
            with self.subTest(gap_s=gap_s):
                kpis, points = self._projection(gap_s)
                kpi = {"libelle": "Projection 10 km", "valeur": "52 min", "note": "5:12/km arrêts compris"}
                point = {
                    "ton": tone,
                    "titre": "10 km.",
                    "valeur": "52 min",
                    "sous": "estimés à 5:12/km, arrêts compris",
                    "texte": "Texte.",
                }
                self.assertEqual(_wire(kpis), _wire(["first", kpi, "second"]))
                self.assertEqual(_wire(points), _wire(["point", point]))

    def test_weather_slot(self) -> None:
        """The slot is the second point."""
        slot = {"ton": "bon", "de": "9", "a": "11", "t": 12, "pluie": 5, "texte": "9 h – 11 h"}
        points: list[Any] = ["point", "last"]
        with mock.patch.object(themes, "run_slot", return_value=slot):
            themes._inject_weather_slot(points)
        point = {
            "ton": "bon",
            "titre": "Météo.",
            "valeur": "9 h – 11 h",
            "sous": "meilleur créneau pour courir, 12°, pluie 5 %",
            "texte": "Meilleur créneau pour courir aujourd'hui : 9 h – 11 h.",
        }
        self.assertEqual(_wire(points), _wire(["point", point, "last"]))

    def test_nothing_without_data(self) -> None:
        """No projection and no slot: the lists are left alone."""
        points: list[Any] = ["point"]
        with (
            mock.patch.object(themes, "run_projection", return_value=None),
            mock.patch.object(themes, "run_slot", return_value=None),
        ):
            themes._inject_run_projection(points, points)
            themes._inject_weather_slot(points)
        self.assertEqual(points, ["point"])


if __name__ == "__main__":
    unittest.main()
