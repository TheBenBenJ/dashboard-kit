#!/usr/bin/env python3
"""The home banner shows recovery, resting heart rate, savings and net worth.

`build.calendar.today.today_figures` reads the KPIs the themes already built and keeps, in this order, Récupération
(Pacing), FC au repos (Santé), Épargne du mois dernier (Budget) and Patrimoine net (Patrimoine), each from
its own theme, with its pictogram, colour and mini-chart: the colour is the theme KPI's, so that a figure looks the
same in its theme and on the home. Offline: synthetic themes only.

python3 -I tests/test_calendar_home_figures.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.calendar.models import TodayFigure  # noqa: E402
from build.calendar.today import HOME_FIGURES, today_figures  # noqa: E402


def _theme(theme_id: str, *items: dict[str, Any]) -> dict[str, Any]:
    """A theme with one KPI block holding `items`."""
    return {"id": theme_id, "blocs": [{"type": "kpis", "items": list(items)}]}


def _all_themes() -> list[dict[str, Any]]:
    """The four source themes, listed out of order, with a same-label decoy in Fitness."""
    return [
        _theme(
            "patrimoine",
            {"libelle": "Patrimoine net", "valeur": "134 080 €", "note": "hors biens", "teinte": "rk-c-violet"},
        ),
        _theme("forme", {"libelle": "FC au repos", "valeur": "99 bpm"}),
        _theme(
            "budget",
            {"libelle": "Marge par jour", "valeur": "-216 €"},
            {"libelle": "Épargne Revolut", "valeur": "1 000 €", "note": "plans"},
            {
                "libelle": "Épargne du mois dernier",
                "valeur": "4 087 €",
                "note": "recettes moins dépenses",
                "teinte": "rk-vert",
            },
        ),
        _theme("sante", {"libelle": "FC au repos", "valeur": "53 bpm", "note": "moyenne 7 jours", "teinte": "d-coeur"}),
        _theme(
            "pacing",
            {
                "libelle": "Récupération",
                "valeur": "86 / 100",
                "note": "5 repères",
                "ico": "rk-lever",
                "teinte": "d-energie",
                "visuel": {"type": "barres", "vals": [70, 86]},
            },
        ),
    ]


class TodayFiguresTest(unittest.TestCase):
    """Which KPIs the home banner takes, in which order and with which colour."""

    def test_four_figures_in_the_example_order(self) -> None:
        figures = today_figures(_all_themes())
        self.assertEqual(
            [(f["theme"], f["libelle"]) for f in figures],
            [
                ("pacing", "Récupération"),
                ("sante", "FC au repos"),
                ("budget", "Épargne du mois dernier"),
                ("patrimoine", "Patrimoine net"),
            ],
        )

    def test_colour_is_the_theme_kpi_colour(self) -> None:
        tints = [f["teinte"] for f in today_figures(_all_themes())]
        self.assertEqual(tints, ["d-energie", "d-coeur", "rk-vert", "rk-c-violet"])

    def test_a_kpi_without_colour_gives_a_cell_without_colour(self) -> None:
        themes = [_theme("budget", {"libelle": "Épargne du mois dernier", "valeur": "4 087 €", "note": "n"})]
        self.assertNotIn("teinte", today_figures(themes)[0])

    def test_each_figure_comes_from_its_own_theme(self) -> None:
        heart = today_figures(_all_themes())[1]
        self.assertEqual(heart["valeur"], "53 bpm")

    def test_pictogram_and_visual_are_carried_over(self) -> None:
        recovery = today_figures(_all_themes())[0]
        self.assertEqual(recovery["ico"], "rk-lever")
        self.assertEqual(recovery["visuel"], {"type": "barres", "vals": [70, 86]})

    def test_the_former_savings_cells_are_not_picked(self) -> None:
        themes = [
            _theme(
                "budget",
                {"libelle": "Épargne Revolut", "valeur": "1 000 €", "note": "plans"},
                {"libelle": "Taux d'épargne", "valeur": "12 %", "note": "n"},
            )
        ]
        self.assertEqual(today_figures(themes), [])

    def test_a_missing_theme_or_figure_leaves_its_cell_out(self) -> None:
        themes = [_theme("sante", {"libelle": "Body Battery", "valeur": "37"})]
        self.assertEqual(today_figures(themes), [])

    def test_the_former_figures_are_no_longer_picked(self) -> None:
        labels = {f["libelle"] for f in today_figures(_all_themes())}
        self.assertNotIn("Marge par jour", labels)

    def test_one_choice_per_theme(self) -> None:
        self.assertEqual(len({choice.theme for choice in HOME_FIGURES}), len(HOME_FIGURES))


class TodayFigureWireTest(unittest.TestCase):
    """The wire form of a banner cell: the four former keys first, the optional ones only when set."""

    def test_former_keys_only_when_nothing_else_is_set(self) -> None:
        payload = TodayFigure(theme="budget", label="Marge", value="1 €", note="n").to_dict()
        self.assertEqual(list(payload), ["theme", "libelle", "valeur", "note"])

    def test_optional_keys_in_order(self) -> None:
        payload = TodayFigure(
            theme="t", label="l", value="v", note="", icon="i", tint="d-coeur", visual={"type": "x"}, no_visual=True
        ).to_dict()
        self.assertEqual(
            list(payload), ["theme", "libelle", "valeur", "note", "ico", "teinte", "visuel", "sans_visuel"]
        )


if __name__ == "__main__":
    unittest.main()
