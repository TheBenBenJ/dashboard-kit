#!/usr/bin/env python3
"""Characterization tests for build/publishing.py (light redaction, standalone page output, image embedding).

python3 -I tests/test_publishing.py
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
sys.modules.setdefault("build.context", _context)

from build import publishing  # noqa: E402
from core.paths import output_path  # noqa: E402


def _private_day() -> dict:
    """Build a day with private and public themes, blocks and fields."""
    day = {
        "date": "2026-11-24",
        "genere_a": "2026-11-24T08:00",
        "jour_libelle": "Mardi 24 novembre",
        "meteo": "12°",
        "tuiles": [{"titre": "Perso"}],
        "sources": ["Gmail", "Google Sheets", "Calendrier (Mac)", "Strava", "ESPN", "Boursorama"],
        "themes": [
            {"id": "a-traiter", "titre": "À traiter", "resume": "Secret", "blocs": []},
            {
                "id": "finances",
                "titre": "Finances",
                "resume": "Solde perso",
                "blocs": [
                    {"type": "analyse", "titre": "Lecture"},
                    {"type": "mouvements_banque", "items": []},
                    {"type": "kpis", "items": [{"libelle": "Plan", "note": "versements mensuels"}]},
                    {"type": "kpis", "items": [{"libelle": "CAC 40", "note": "clôture"}]},
                    {
                        "type": "cours",
                        "titre": "Mes plans d'épargne",
                        "items": [{"nom": "CW8", "cours": 500, "mensualite": 200}],
                    },
                ],
            },
            {
                "id": "foot",
                "titre": "Sport",
                "resume": "Résumé",
                "blocs": [
                    {"type": "table", "titre": "Stade Rennais : prochains matchs", "lignes": []},
                    {"type": "deux", "blocs": [{"type": "note", "texte": "Privé"}]},
                ],
            },
            {
                "id": "freelance",
                "titre": "Freelance",
                "resume": "Perso",
                "blocs": [
                    {"type": "note", "partie": "suivi", "texte": "Client"},
                    {
                        "type": "fourchettes",
                        "partie": "missions",
                        "titre": "TJM",
                        "repere": 650,
                        "repere_libelle": "Mon TJM",
                    },
                ],
            },
        ],
    }
    return day


class LightVersionTests(unittest.TestCase):
    """Private themes, blocks and fields redacted from the light version."""

    def test_light_version_redacts_private_themes_blocks_and_fields(self) -> None:
        day = _private_day()
        light = publishing.light_version(day)
        self.assertEqual(light["sources"], ["ESPN", "Boursorama"])
        self.assertEqual(light["tuiles"], [])
        self.assertTrue(light["sans_agenda"])
        self.assertEqual([t["id"] for t in light["themes"]], ["finances", "foot", "freelance"])

        finances = light["themes"][0]
        self.assertIsNone(finances["resume"])
        self.assertEqual([b["type"] for b in finances["blocs"]], ["kpis", "cours"])
        self.assertEqual(finances["blocs"][1]["titre"], "Cours suivis")
        self.assertNotIn("mensualite", finances["blocs"][1]["items"][0])

        football = light["themes"][1]
        self.assertEqual([b["titre"] for b in football["blocs"]], ["Stade Rennais : prochains matchs"])

        freelance = light["themes"][2]
        self.assertEqual(len(freelance["blocs"]), 1)
        self.assertEqual(freelance["blocs"][0]["titre"], "TJM affichés par les annonces")
        self.assertNotIn("repere", freelance["blocs"][0])
        self.assertNotIn("repere_libelle", freelance["blocs"][0])


class WritePageAndEmbedTests(unittest.TestCase):
    """The standalone page written with its data, and embedded images."""

    def test_write_page_inlines_json_and_sets_the_published_flag(self) -> None:
        """The published page inlines the day's JSON, sets `PUBLIE` to true and gets its title."""
        template = (
            "<html><head><style>body{color:#000}</style></head>"
            "<body><script>var PUBLIE = false; var DATA = <!--DONNEES-->;</script></body></html>"
        )
        day = {"date": "2026-11-24", "themes": []}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with mock.patch.object(publishing, "ROOT", root):
                size = publishing.write_page(day, template, "out.html")
            written = output_path("out.html", root=root).read_text(encoding="utf-8")
            self.assertEqual(size, len(written))
            self.assertIn("<title>Dashboard perso</title>", written)
            self.assertIn("var PUBLIE = true;", written)
            self.assertIn(
                json.dumps({"proprietaire": publishing.owner().to_page(), "briefs": [day]}, ensure_ascii=False), written
            )

    def test_embedded_image_returns_svg_data_uri_without_resizing(self) -> None:
        svg = b"<svg></svg>"
        fake_response = types.SimpleNamespace(
            read=lambda: svg,
            headers={"Content-Type": "image/svg+xml"},
        )
        with mock.patch.object(publishing.urllib.request, "urlopen", return_value=fake_response):
            uri = publishing.embedded_image("https://example.com/logo.svg")
        self.assertEqual(uri, "data:image/svg+xml;base64," + base64.b64encode(svg).decode())

    def test_embedded_image_returns_none_on_network_error(self) -> None:
        with mock.patch.object(publishing.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIsNone(publishing.embedded_image("https://example.com/x.png"))


if __name__ == "__main__":
    unittest.main()
