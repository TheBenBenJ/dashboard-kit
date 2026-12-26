#!/usr/bin/env python3
"""Test for FitnessKpi dataclass serialization (DTO 08/29).

This test is written BEFORE the dataclass exists, against the current dict-based
code, to freeze the expected JSON output. It must pass (green) before the
conversion, and continue to pass after.

Zero behavioural change: same keys, same order, same values.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.health import garmin_enrich  # noqa: E402
from build.health.wire_models import FitnessKpi  # noqa: E402

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fitness(**fields: object) -> dict:
    """Build a minimal garmin_data dict for the fitness KPIs.

    The real Garmin data has 'forme' and 'activites' at the same level;
    _inject_fitness_tab_kpis reads both from garmin_data.
    """
    fitness: dict = {}
    for key, val in fields.items():
        if key in ("vo2max", "age_physique", "age_atteignable", "age"):
            if val is not None:
                fitness[key] = val
        elif key in ("pred_10k_s", "pred_5k_s", "pred_semi_s", "pred_marathon_s"):
            if val is not None:
                fitness[key] = val
        elif key == "activites":
            if val is not None:
                fitness["_activites"] = val
    result: dict = {"forme": fitness}
    if "_activites" in fitness:
        result["activites"] = fitness.pop("_activites")
    return result


def _make_fitness_tab() -> dict:
    """Build a minimal fitness tab with an 'analyse' block."""
    return {"blocs": [{"type": "analyse", "items": []}]}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestFitnessKpiSerialization(unittest.TestCase):
    """Verify the exact JSON output of _inject_fitness_tab_kpis."""

    def test_all_kpis(self):
        """All four KPIs are present."""
        fitness_tab = _make_fitness_tab()
        garmin_data = _make_fitness(
            vo2max=45.7,
            age_physique=42.0,
            age_atteignable=38.0,
            age=42.0,
            pred_10k_s=3600,
            pred_5k_s=1800,
            pred_semi_s=7200,
            pred_marathon_s=14400,
            activites=[
                {"vo2max": 44.0, "debut": "2026-11-01"},
                {"vo2max": 46.0, "debut": "2026-11-15"},
                {"debut": "2026-11-20"},  # no vo2max here
            ],
        )
        garmin_enrich._inject_fitness_tab_kpis(fitness_tab, garmin_data)

        kpi_block = fitness_tab["blocs"][1]
        self.assertEqual(kpi_block["type"], "kpis")
        self.assertEqual(kpi_block["titre"], "Forme physique")
        items = kpi_block["items"]
        self.assertEqual(len(items), 4)

        # VO2max KPI
        vo2 = items[0]
        self.assertEqual(vo2["libelle"], "VO2max")
        self.assertEqual(vo2["valeur"], "45,7")
        self.assertEqual(vo2["note"], "ml/kg/min, estimée par la montre")
        self.assertIn("teinte", vo2)
        self.assertIn("serie", vo2)
        self.assertEqual(vo2["serie"], [44.0, 46.0])

        # Age physique KPI
        age = items[1]
        self.assertEqual(age["libelle"], "Âge physique")
        self.assertEqual(age["valeur"], "42 ans")
        self.assertEqual(age["note"], "pour 42.0 ans ; atteignable 38 ans")

        # 10 km KPI
        k10 = items[2]
        self.assertEqual(k10["libelle"], "10 km selon Garmin")
        self.assertEqual(k10["valeur"], "1\u00a0h")
        self.assertEqual(k10["note"], "prédiction de la montre")

        # 5 km and semi KPI (with marathon detail)
        k5 = items[3]
        self.assertEqual(k5["libelle"], "5 km et semi")
        self.assertEqual(k5["valeur"], "30\u00a0min")
        self.assertEqual(k5["note"], "prédictions de la montre")
        self.assertEqual(
            k5["detail"],
            [
                ["Semi", "2\u00a0h"],
                ["Marathon", "4\u00a0h"],
            ],
        )

        # Freeze the exact JSON output (no key reordering).
        expected_items = [
            {
                "libelle": "VO2max",
                "valeur": "45,7",
                "note": "ml/kg/min, estimée par la montre",
                "teinte": "d-vo2max",
                "serie": [44.0, 46.0],
            },
            {
                "libelle": "Âge physique",
                "valeur": "42 ans",
                "note": "pour 42.0 ans ; atteignable 38 ans",
            },
            {
                "libelle": "10 km selon Garmin",
                "valeur": "1\u00a0h",
                "note": "prédiction de la montre",
            },
            {
                "libelle": "5 km et semi",
                "valeur": "30\u00a0min",
                "note": "prédictions de la montre",
                "detail": [
                    ["Semi", "2\u00a0h"],
                    ["Marathon", "4\u00a0h"],
                ],
            },
        ]
        self.assertEqual(
            json.dumps(items, ensure_ascii=False),
            json.dumps(expected_items, ensure_ascii=False),
        )

    def test_no_fitness_data(self):
        """When there is no fitness data, nothing is inserted."""
        fitness_tab = _make_fitness_tab()
        garmin_data = {"forme": {}}
        garmin_enrich._inject_fitness_tab_kpis(fitness_tab, garmin_data)

        # No KPI block inserted; the original 'analyse' block stays alone.
        self.assertEqual(len(fitness_tab["blocs"]), 1)
        self.assertEqual(fitness_tab["blocs"][0]["type"], "analyse")

    def test_partial_kpis(self):
        """Only present KPIs are inserted."""
        fitness_tab = _make_fitness_tab()
        garmin_data = _make_fitness(
            vo2max=40.0,
            pred_5k_s=1200,
            pred_semi_s=5400,
        )
        garmin_enrich._inject_fitness_tab_kpis(fitness_tab, garmin_data)

        kpi_block = fitness_tab["blocs"][1]
        items = kpi_block["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["libelle"], "VO2max")
        self.assertEqual(items[1]["libelle"], "5 km et semi")

    def test_5km_without_semi(self):
        """5 km alone without semi is NOT inserted."""
        fitness_tab = _make_fitness_tab()
        garmin_data = _make_fitness(pred_5k_s=1800)
        garmin_enrich._inject_fitness_tab_kpis(fitness_tab, garmin_data)

        # No KPI block inserted when 5 km has no semi; only 'analyse' remains.
        self.assertEqual(len(fitness_tab["blocs"]), 1)
        self.assertEqual(fitness_tab["blocs"][0]["type"], "analyse")

    def test_age_without_achievable(self):
        """Age physique without achievable target: note format changes."""
        fitness_tab = _make_fitness_tab()
        garmin_data = _make_fitness(
            age_physique=45.0,
            age=50.0,
        )
        garmin_enrich._inject_fitness_tab_kpis(fitness_tab, garmin_data)

        kpi_block = fitness_tab["blocs"][1]
        age = kpi_block["items"][0]
        self.assertEqual(age["libelle"], "Âge physique")
        self.assertEqual(age["note"], "pour 50.0 ans")


class TestFitnessKpiDataclass(unittest.TestCase):
    """Verify FitnessKpi.to_dict() directly: key order, OMITTED fields not written."""

    def test_all_fields_ordered(self):
        """All fields set: key order is libelle, valeur, note, teinte, serie, detail."""
        kpi = FitnessKpi(
            label="VO2max",
            value="45,7",
            note="ml/kg/min, estimée par la montre",
            tint="d-vo2max",
            series=[44.0, 46.0],
            details=[["Semi", "2\u00a0h"]],
        )
        d = kpi.to_dict()
        self.assertEqual(list(d.keys()), ["libelle", "valeur", "note", "teinte", "serie", "detail"])
        self.assertEqual(d["libelle"], "VO2max")
        self.assertEqual(d["valeur"], "45,7")
        self.assertEqual(d["teinte"], "d-vo2max")
        self.assertEqual(d["serie"], [44.0, 46.0])
        self.assertEqual(d["detail"], [["Semi", "2\u00a0h"]])

    def test_omitted_fields_not_written(self):
        """Fields left at OMITTED (tint, series, details) do not appear in the dict."""
        kpi = FitnessKpi(label="Age", value="42 ans", note="normale")
        d = kpi.to_dict()
        self.assertEqual(list(d.keys()), ["libelle", "valeur", "note"])
        self.assertNotIn("teinte", d)
        self.assertNotIn("serie", d)
        self.assertNotIn("detail", d)

    def test_partial_fields(self):
        """Some optional fields set, others left at OMITTED."""
        kpi = FitnessKpi(
            label="VO2max",
            value="45,7",
            note="ml/kg/min, estimée par la montre",
            tint="d-vo2max",
        )
        d = kpi.to_dict()
        self.assertEqual(list(d.keys()), ["libelle", "valeur", "note", "teinte"])
        self.assertEqual(d["teinte"], "d-vo2max")
        self.assertNotIn("serie", d)
        self.assertNotIn("detail", d)


if __name__ == "__main__":
    unittest.main()
