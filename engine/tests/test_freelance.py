#!/usr/bin/env python3
"""Characterization tests for build/freelance.py (Freelance activity theme and Free-Work missions merge).

python3 -I tests/test_freelance.py
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "freelance": {"titre": "Suivi 2026", "onglet": "2026", "lien": "https://docs.google.com/sheet"},
    "missions": {"tjm_actuel": 650},
}
_context.DAY_DATA = {"date": "2026-11-24"}
_context.WEB_DATA = {}
_context.INCIDENTS = []
_context.TITLES = {"freelance": "Freelance"}
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build import freelance  # noqa: E402
from core.paths import store_path  # noqa: E402

CONTEXT = sys.modules["build.context"]


class FreelanceTests(unittest.TestCase):
    """The Freelance theme, its backup fallback and the Free-Work missions merged into it."""

    def setUp(self) -> None:
        CONTEXT.INCIDENTS.clear()
        CONTEXT.DAY_DATA["date"] = "2026-11-24"
        CONTEXT.DAY_DATA.pop("freelance", None)

    def test_theme_freelance_builds_blocks_and_caches_backup(self) -> None:
        CONTEXT.DAY_DATA["freelance"] = {
            "previsionnel_depuis": 1,
            "mois": [
                {
                    "mois": "octobre",
                    "ht": 10000,
                    "net": 6000,
                    "jours": 16,
                    "epargne": 5000,
                    "charges": 2500,
                    "impots": 1300,
                    "cfe": 200,
                },
                {"mois": "novembre", "ht": 12000, "net": 7200, "jours": 18, "epargne": 6500},
            ],
            "echeances": [
                {"date": "2026-11-01", "libelle": "Passé", "montant": 500},
                {"date": "2026-12-01", "libelle": "URSSAF", "montant": 1500},
            ],
            "kpis": [{"libelle": "TJM", "valeur": "650 €"}],
            "trimestres": [["T3", "30 000 €", "7 000 €", "6 000 €", "Payé", "Payé"]],
            "note": "À jour",
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with mock.patch.object(freelance, "ROOT", root):
                theme = freelance.theme_freelance()
            self.assertEqual(theme["id"], "freelance")
            types_list = [b["type"] for b in theme["blocs"]]
            self.assertEqual(types_list[:3], ["analyse", "deux", "echeances"])
            self.assertEqual(theme["blocs"][2]["items"][0]["libelle"], "URSSAF")
            self.assertTrue(store_path("freelance-dernier.json", root=root).is_file())

    def test_theme_freelance_falls_back_to_backup_and_logs_incident(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store_path("freelance-dernier.json", root=root, ensure=True).write_text(
                json.dumps(
                    {
                        "date": "2026-11-20",
                        "freelance": {
                            "mois": [{"mois": "novembre", "ht": 10000, "net": 6000, "jours": 15, "epargne": 4000}],
                            "echeances": [],
                            "kpis": [],
                            "trimestres": [],
                        },
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(freelance, "ROOT", root):
                theme = freelance.theme_freelance()
            self.assertEqual(theme["id"], "freelance")
            self.assertEqual(len(CONTEXT.INCIDENTS), 1)

    def test_missions_direct_and_merge_into_freelance(self) -> None:
        fresh_iso = datetime.datetime.now().isoformat(timespec="minutes")
        payload = {
            "releve_a": fresh_iso,
            "lues": 12,
            "mots_cles": ["PHP", "Symfony"],
            "offres": [
                {
                    "titre": "Lead Symfony",
                    "entreprise": "Acme",
                    "lieu": "Paris",
                    "teletravail": "100 % télétravail",
                    "tjm": "700 €/j",
                    "tjm_min": 650,
                    "tjm_max": 700,
                    "duree": "6 mois",
                    "publie_le": "2026-11-22",
                    "lien": "https://free-work.com/1",
                }
            ],
        }
        missions_theme = {"id": "missions", "titre": "Missions", "blocs": []}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store_path("missions.json", root=root, ensure=True).write_text(json.dumps(payload), encoding="utf-8")
            with mock.patch.object(freelance, "ROOT", root):
                freelance.missions_direct(missions_theme)
        self.assertEqual([b["type"] for b in missions_theme["blocs"]], ["analyse", "kpis", "liens"])
        self.assertIn("1 mission", missions_theme["resume"])

        brief = {
            "themes": [
                {"id": "freelance", "titre": "Freelance", "blocs": [{"type": "kpis", "items": []}]},
                missions_theme,
            ]
        }
        freelance.merge_missions_into_freelance(brief)
        self.assertEqual([t["id"] for t in brief["themes"]], ["freelance"])
        merged = brief["themes"][0]
        self.assertEqual([p["id"] for p in merged["parties"]], ["activite", "missions"])
        self.assertEqual(merged["blocs"][0]["partie"], "activite")
        self.assertEqual(merged["blocs"][1]["partie"], "missions")


if __name__ == "__main__":
    unittest.main()
