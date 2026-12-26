"""The year of a freelance typed from the page (`build/activity.py`) and the screen drawn from it. Offline."""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.__dict__.update(ROOT=ROOT, CONFIG={}, DAY_DATA={}, WEB_DATA={}, INCIDENTS=[], TITLES={}, date_fr=date_fr)
sys.modules.setdefault("build.context", _context)

import api.write as write  # noqa: E402
from api.settings_schemas import ACTIVITY_SCHEMA  # noqa: E402
from build import freelance  # noqa: E402
from build.activity import typed_activity  # noqa: E402
from build_pipeline import sports  # noqa: E402

TODAY = datetime.date(2026, 5, 10)
RATES = {"tarif_jour": 400, "charges_pct": 25, "impots_pct": 5, "cfe": 240}
LINES = [{"mois": "2026-01", "ht": 4000}, {"mois": "2026-04", "jours": 10}, {"mois": "2026-06", "ht": 2000}]
SETTINGS = {**RATES, "mois": LINES, "declaration": "trimestre", "tva": "oui"}


def typed(today: datetime.date = TODAY, **changes: Any) -> dict[str, Any] | None:
    return typed_activity({**SETTINGS, **changes}, today)


class TypedActivityTests(unittest.TestCase):
    """The block of the Sheet, worked out from an amount or days per month."""

    def test_an_amount_or_the_days_make_a_month(self) -> None:
        found = typed()
        assert found
        self.assertEqual((found["annee"], found["previsionnel_depuis"], len(found["mois"])), (2026, 5, 12))
        january = {"mois": "janvier", "jours": 10, "ht": 4000, "net": 2780}
        self.assertEqual(found["mois"][0], {**january, "charges": 1000, "impots": 200, "cfe": 20})
        self.assertEqual(found["mois"][3], {**found["mois"][0], "mois": "avril"})
        self.assertEqual(set(found["mois"][1].values()), {"février", 0}, "a month without mission costs nothing")

    def test_each_quarter_is_declared_the_month_after_it(self) -> None:
        found = typed()
        assert found
        self.assertEqual([item["date"] for item in found["echeances"]], ["2026-04-30", "2026-07-31"])
        self.assertEqual(found["echeances"][1]["montant"], 1500)
        self.assertEqual(found["kpis"][0]["note"], "le 31 juillet")
        self.assertEqual(len(found["trimestres"]), 4)
        self.assertEqual(found["trimestres"][3][4], "31 janvier")

    def test_what_nobody_told_is_not_shown(self) -> None:
        for changes in ({"declaration": ""}, {"charges_pct": None}):
            found = typed(**changes)
            assert found
            self.assertEqual([found[key] for key in ("kpis", "echeances", "trimestres")], [[], [], []])
        found = typed(tva="", tarif_jour=0)
        assert found
        self.assertEqual([row[3] for row in found["trimestres"]], ["\u2013"] * 4)
        self.assertEqual([month["jours"] for month in found["mois"][:4]], [0, 0, 0, 10])

    def test_the_year_that_just_ended_stays_until_the_next_has_an_amount(self) -> None:
        january = datetime.date(2027, 1, 4)
        found = typed(january)
        assert found
        self.assertEqual((found["annee"], found["previsionnel_depuis"]), (2026, 12))
        both = typed(january, mois=[*LINES, {"mois": "2027-01", "ht": 100}])
        assert both
        self.assertEqual((both["annee"], both["previsionnel_depuis"]), (2027, 1))

    def test_nothing_billed_yet_makes_no_screen(self) -> None:
        self.assertIsNone(typed(mois=[]))
        self.assertIsNone(typed(mois=[{"mois": "2026-02"}]))
        self.assertIsNone(typed(mois=[{"mois": "2026-11", "ht": 5000}]), "only forecasts")
        self.assertIsNone(typed_activity({}, TODAY))


class ScreenTests(unittest.TestCase):
    """The Freelance screen of who has no Sheet."""

    def theme(self, settings: dict[str, Any]) -> dict[str, Any] | None:
        day = {"date": TODAY.isoformat()}
        changed = {"CONFIG": {"freelance": settings}, "DAY_DATA": day, "TITLES": {"freelance": "Freelance"}}
        with tempfile.TemporaryDirectory() as folder, mock.patch.multiple(freelance, ROOT=Path(folder), **changed):
            return freelance.theme_freelance()

    def test_the_cards_follow_what_was_typed(self) -> None:
        theme = self.theme(SETTINGS)
        assert theme
        self.assertEqual(
            [block["type"] for block in theme["blocs"]],
            ["analyse", "deux", "echeances", "deux", "barres", "kpis", "table"],
        )
        charts = theme["blocs"][3]["blocs"]
        self.assertEqual([block["type"] for block in charts], ["barres"], "nobody typed the savings")
        self.assertEqual(charts[0]["sous_titre"], "Par mois de 2026, en euros")

    def test_amounts_alone_show_neither_days_nor_declarations(self) -> None:
        theme = self.theme({"mois": LINES[:1]})
        assert theme
        self.assertEqual([block["type"] for block in theme["blocs"]], ["analyse", "deux", "deux"])
        self.assertNotIn("jours par mois", json.dumps(theme, ensure_ascii=False))

    def test_without_an_amount_there_is_no_screen(self) -> None:
        self.assertIsNone(self.theme({"titre": "", "mois": []}))


class MissionsTests(unittest.TestCase):
    """The missions looked for on Free-Work: nobody but a freelance wants that screen."""

    def screens(self, keywords: dict[str, Any]) -> list[str]:
        settings = {"missions": keywords, "themes": {"ordre": ["missions"]}, "foot": {}}
        themes: dict[str, Any] = {}
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder) / "missions.json"
            store.write_text("{}", encoding="utf-8")
            with (
                mock.patch.multiple(sports, CONFIG=settings, TITLES={}, store_path=lambda name: store),
                mock.patch.object(sports, "missions_direct"),
            ):
                sports.enrich_missions_and_stadiums(themes)
        return list(themes)

    def test_a_list_emptied_by_hand_makes_no_screen(self) -> None:
        self.assertEqual(self.screens({"mots_cles": []}), [])
        self.assertEqual(self.screens({"mots_cles": ["php"]}), ["missions"])
        self.assertEqual(self.screens({}), ["missions"], "a list never written keeps the starting words")


class SettingsTests(unittest.TestCase):
    """The form of the page, offered only when no Sheet says the months."""

    def sections(self, settings: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "routine-config.json"
        path.write_text(json.dumps({"freelance": settings}), encoding="utf-8")
        patch = mock.patch.object(write, "config_path", lambda name: path)
        patch.start()
        self.addCleanup(patch.stop)
        return path, write.read_context()

    def test_months_typed_are_kept_in_the_settings(self) -> None:
        path, sections = self.sections({})
        self.assertEqual(sections["freelance"]["titre"], ACTIVITY_SCHEMA["titre"])
        months = [{"_ligne": None, "mois": "2026-01", "ht": "4 000", "jours": ""}]
        write.write_context("freelance", {"freelance.mois": months, "freelance.charges_pct": "25,6"})
        saved = json.loads(path.read_text(encoding="utf-8"))["freelance"]
        self.assertEqual((saved["charges_pct"], saved["mois"][0]["ht"]), (25.6, 4000))
        self.assertTrue(typed_activity(saved, TODAY))

    def test_a_sheet_leaves_nothing_to_type(self) -> None:
        _, sections = self.sections({"spreadsheet_id": "abc"})
        self.assertNotIn("freelance", sections)
        self.assertRaises(ValueError, write.write_context, "freelance", {"freelance.cfe": 1})


if __name__ == "__main__":
    unittest.main()
