"""Courses for who reads their mails elsewhere: the orders given by the program around, whatever the mailbox, and a
screen that says nothing of the shops they do not use. Offline."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.__dict__.update(ROOT=ROOT, CONFIG={}, DAY_DATA={}, WEB_DATA={}, INCIDENTS=[], TITLES={}, date_fr=date_fr)
sys.modules.setdefault("build.context", _context)

from api.settings_week import validate_week  # noqa: E402
from build import groceries as screen  # noqa: E402
from build.groceries import boxes, meals  # noqa: E402
from collectors import groceries  # noqa: E402

TODAY = "2026-12-25"
UBER = {
    "sender": "Uber Eats <noreply@uber.com>",
    "subject": "Votre commande Uber Eats",
    "received": "2026-12-23T20:10:00+01:00",
    "id": "<a1@uber.com>",
    "link": "",
    "text": "23 déc. 2026 20:05 Voici votre facture pour Chez Nino. Total 18,40 €",
}
CARREFOUR = {
    "sender": "Carrefour <no-reply@services.carrefour.fr>",
    "subject": "Confirmation de votre commande",
    "received": "2026-12-20T09:00:00+01:00",
    "id": "<b2@carrefour.fr>",
    "link": "https://mail.example/b2",
    "text": "Confirmation de votre commande n° 123456789 Retrait Drive Mar. 22 déc. 18h00 - 18h30 "
    "Produits commandés Qté PU Payé Lait 6 1,05 € 6,30 € Total 1 6,30 € 6,30 € Montant payé 6,30 €",
}
SETTINGS = {"hellofresh": {"repas": [], "livraison_jour": 5}, "prepmymeal": {"repas": []}, "carrefour": {}}


class GivenCase(unittest.TestCase):
    """The folder of what is given, and the stores of the program."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patch in (
            mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": str(self.folder)}),
            mock.patch.object(groceries, "store_path", self.store),
            mock.patch.object(screen, "store_path", self.store),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def store(self, name: str, **_options: Any) -> Path:
        return self.folder / f"store-{name}"

    def collect(self, *mails: dict[str, str]) -> str:
        (self.folder / "groceries.json").write_text(json.dumps({"mails": mails}), encoding="utf-8")
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(groceries.main(), 0)
        return out.getvalue()

    def stored(self, name: str) -> Any:
        return json.loads(self.store(name).read_text(encoding="utf-8"))


class GivenMailsTests(GivenCase):
    """The same reading as in Gmail."""

    def test_orders_are_read_once_and_open_their_mail(self) -> None:
        self.assertIn(
            "Drive 1 nouvelle(s) commande(s), PrepMyMeal 0, HelloFresh 0, Uber Eats 1", self.collect(UBER, CARREFOUR)
        )
        [order] = self.stored("courses-carrefour.json")["commandes"]
        self.assertEqual((order["retrait"], order["total"]), ("2026-12-22", 6.3))
        self.assertEqual((order["lien"], order["produits"][0]["nom"]), ("https://mail.example/b2", "Lait"))
        [receipt] = self.stored("courses-suivi.json")["ubereats"]
        self.assertEqual((receipt["enseigne"], receipt["heure"], receipt["lien"]), ("Chez Nino", "20:05", ""))
        self.assertIn(
            "Drive 0 nouvelle(s) commande(s), PrepMyMeal 0, HelloFresh 0, Uber Eats 0", self.collect(CARREFOUR, UBER)
        )

    def test_an_empty_mailbox_keeps_no_store(self) -> None:
        self.collect()
        self.assertFalse(self.store("courses-suivi.json").exists())


class ScreenTests(GivenCase):
    """Only what the person uses."""

    def theme(self, *mails: dict[str, str], **settings: Any) -> dict[str, Any] | None:
        self.collect(*mails)
        config = {"courses": {**SETTINGS, **settings}, "finances": {}}
        told = {"CONFIG": config, "DAY_DATA": {"date": TODAY}}
        with (
            mock.patch.multiple(screen, TITLES={"courses": "Courses"}, **told),
            mock.patch.multiple(boxes, **told),
            mock.patch.object(meals, "CONFIG", config),
        ):
            return screen.build_groceries_theme()

    def test_meals_delivered_alone_say_nothing_of_a_drive_nor_of_a_box(self) -> None:
        theme = self.theme(UBER)
        assert theme
        self.assertEqual([block["type"] for block in theme["blocs"]], ["analyse", "repas", "barres", "kpis", "note"])
        self.assertEqual(theme["blocs"][0]["titre"], "1 repas livrés en 30 jours")
        shown = json.dumps(theme["blocs"][:-1], ensure_ascii=False)
        for name in ("HelloFresh", "PrepMyMeal", "Commander le Drive", "Repas libres"):
            self.assertNotIn(name, shown)

    def test_a_drive_alone_covers_the_meals_of_the_week(self) -> None:
        theme = self.theme(CARREFOUR)
        assert theme
        week = next(block for block in theme["blocs"] if block["type"] == "repas")
        self.assertIn("drive", [slot["source"] for day in week["jours"] for slot in day["cases"]])
        self.assertNotIn("pause", week["note"])

    def test_the_meals_of_a_box_are_those_set(self) -> None:
        theme = self.theme(
            UBER, prepmymeal={"repas": [[0, "midi"]]}, hellofresh={"repas": [[5, "soir"]], "actif": True}
        )
        assert theme
        week = next(block for block in theme["blocs"] if block["type"] == "repas")
        found = {
            (index, slot["moment"]): slot["source"] for index, day in enumerate(week["jours"]) for slot in day["cases"]
        }
        self.assertEqual(
            (found[0, "midi"], found[5, "soir"], found[2, "soir"]), ("prepmymeal", "hellofresh", "ubereats")
        )
        steps = next(block for block in theme["blocs"] if block["type"] == "jalons")["items"]
        self.assertIn("1 repas de la semaine suivante.", steps[0]["detail"])

    def test_without_an_order_there_is_no_screen(self) -> None:
        self.assertIsNone(self.theme())


class WeekSettingTests(unittest.TestCase):
    """The meals ticked in the sheet of the settings."""

    def test_pairs_are_kept_once_in_the_order_of_the_week(self) -> None:
        field = {"libelle": "Repas"}
        self.assertEqual(
            validate_week(field, [[6, "soir"], [0, "soir"], [0, "midi"], [6, "soir"]]),
            [[0, "midi"], [0, "soir"], [6, "soir"]],
        )
        for wrong in ("midi", [[7, "midi"]], [[0, "matin"]], [[True, "midi"]], [[0]], ["midi"]):
            self.assertRaises(ValueError, validate_week, field, wrong)

    def test_the_sheet_ticks_what_is_stored_and_sends_what_is_ticked(self) -> None:
        page = """
const el = (tag, name, text) => ({
  tag, text, children: [], marks: {},
  appendChild(child) { this.children.push(child); },
  setAttribute(key, value) { this.marks[key] = value; },
});
"""
        run = """
const { node, read } = rkBuildWeekField({ libelle: 'Repas' }, [[0, 'midi'], [6, 'soir']]);
const boxes = node.children.filter(child => child.tag === 'input');
const before = read();
boxes[1].checked = true;
console.log(JSON.stringify({ before, after: read(), count: boxes.length, first: boxes[0].marks['aria-label'],
  days: node.children.slice(1, 8).map(child => child.text) }));
"""
        sources = "".join(
            (ROOT / "src/js/core" / name).read_text(encoding="utf-8") for name in ("01a-dates.js", "05c-week-field.js")
        )
        done = subprocess.run(
            ["node", "-e", page + sources + run], capture_output=True, text=True, check=True, timeout=30
        )
        out = json.loads(done.stdout)
        self.assertEqual(out["before"], [[0, "midi"], [6, "soir"]])
        self.assertEqual(out["after"], [[0, "midi"], [1, "midi"], [6, "soir"]])
        self.assertEqual((out["count"], out["first"]), (14, "Repas, lundi midi"))
        self.assertEqual((out["days"][0], out["days"][6]), ("lun.", "dim."))


if __name__ == "__main__":
    unittest.main()
