"""The invented files, car reading and home states of the captures, without WebKitGTK nor network."""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import capture_demo_tools as demo  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 8, 30, tzinfo=datetime.UTC)


class DemoFilesTests(unittest.TestCase):
    """The Fichiers tab a worktree cannot list."""

    def test_files_go_before_the_admin_screens_and_only_once(self) -> None:
        brief = {"date": "2026-11-24", "themes": [{"id": "accueil"}, {"id": "systeme", "admin": True}]}
        day = {"briefs": [brief]}
        demo.add_demo_files(day)
        demo.add_demo_files(day)
        self.assertEqual([theme["id"] for theme in brief["themes"]], ["accueil", demo.FILES_THEME_ID, "systeme"])
        json.dumps(day)


class DemoCarTests(unittest.TestCase):
    """GET /voiture of a connected car."""

    def test_the_local_logbook_is_kept_beside_the_invented_reading(self) -> None:
        local = {"carnet": {"entretiens": [{"titre": "Freins"}]}, "couts": [{"libelle": "Assurance"}]}
        car = demo.demo_car(local, NOW)
        self.assertEqual(car["carnet"]["entretiens"], local["carnet"]["entretiens"])
        self.assertEqual(car["couts"], local["couts"])
        self.assertEqual(car["connexion"], "ok")
        self.assertEqual(len(car["trajets"]), len(demo.TRIPS))
        self.assertEqual(len(car["charges"]), len(demo.CHARGES))
        self.assertTrue(car["fiche"]["pictures"][0].startswith("data:image/svg+xml;base64,"))


class DemoHomeTests(unittest.TestCase):
    """The states of the accessories of Télécommande."""

    def test_each_accessory_has_one_state_and_scenes_have_none(self) -> None:
        shortcuts = {
            "a": {"accessoire": "Lampe"},
            "b": {"accessoire": "Lampe"},
            "c": {"accessoire": "Télé"},
            "d": {"nom": "Lune"},
        }
        states = demo.demo_home_states({"raccourcis": shortcuts}, NOW)
        self.assertEqual(states["accessoires"], {"Lampe": {"etat": "on"}, "Télé": {"etat": "off"}})


if __name__ == "__main__":
    unittest.main()
