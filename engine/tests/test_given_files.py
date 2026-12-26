#!/usr/bin/env python3 -I
"""The drives plugged in around this program, as the blocks of the Fichiers tab."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.given_files import theme_given_files  # noqa: E402
from build_pipeline import themes  # noqa: E402


def file(name: str, folder: str = "", day: str = "2026-12-01", **more: Any) -> dict[str, Any]:
    """One line of `files.json`."""
    line = {"id": name, "name": name, "modified": f"{day}T10:00:00+00:00", "folder": folder, "size": None}
    return {**line, "link": "https://example.org/f", "product": "", "starred": False, **more}


def drive(name: str, *files: dict[str, Any]) -> dict[str, Any]:
    """What one service told."""
    return {"name": name, "files": list(files), "is_complete": True}


class GivenFilesTests(unittest.TestCase):
    """One block per drive, its folders of the first level, the newest file first."""

    def blocks(self, *sources: dict[str, Any]) -> list[dict[str, Any]]:
        """The blocks of the tab."""
        theme = theme_given_files({"sources": list(sources)})
        assert theme is not None
        blocks: list[dict[str, Any]] = theme["blocs"]
        return blocks

    def test_folders_by_name_and_what_has_none_at_the_end(self) -> None:
        files = (
            file("a.pdf"),
            file("b.pdf", "Santé/2026"),
            file("c.pdf", "Banque"),
            file("d.pdf", "Banque", "2026-12-09"),
        )
        [block] = self.blocks(drive("Mon nuage", *files))
        self.assertEqual([folder["nom"] for folder in block["dossiers"]], ["Banque", "Santé", "Sans dossier"])
        self.assertEqual([item["nom"] for item in block["dossiers"][0]["fichiers"]], ["d.pdf", "c.pdf"])
        self.assertEqual(block["dossiers"][1]["fichiers"][0]["chemin"], "Santé › 2026")

    def test_a_name_with_its_date_and_who_sent_it(self) -> None:
        [block] = self.blocks(drive("Mon nuage", file("2026-09 Mairie - Avis.pdf", size=2_500_000)))
        [item] = block["dossiers"][0]["fichiers"]
        self.assertEqual((item["titre"], item["emetteur"], item["date_nom"]), ("Avis", "Mairie", "2026-09"))
        self.assertEqual(item["taille"], "2,4 Mo")

    def test_a_document_of_a_site_shows_its_product_and_an_unknown_one_a_sheet(self) -> None:
        documents = (file("Budget", product="sheets.google.com"), file("Plan", product="example.org"))
        [block] = self.blocks(drive("Mon nuage", *documents))
        marks = {item["nom"]: item.get("marque") for item in block["dossiers"][0]["fichiers"]}
        self.assertIn("sheets_2020q4", str(marks["Budget"]))
        self.assertIsNone(marks["Plan"])

    def test_a_star_is_a_shortcut(self) -> None:
        [block] = self.blocks(drive("Mon nuage", file("a.pdf", starred=True), file("b.pdf")))
        self.assertEqual([item["libelle"] for item in block["epingles"]], ["a.pdf"])

    def test_two_drives_of_the_same_name_stay_apart(self) -> None:
        blocks = self.blocks(drive("Nuage", file("a.pdf")), drive("Nuage", file("b.pdf")), drive("Vide"))
        self.assertEqual([block["source"] for block in blocks], ["Nuage", "Nuage 2"])

    def test_without_a_file_there_is_no_tab(self) -> None:
        self.assertIsNone(theme_given_files({"sources": [drive("Vide")]}))
        self.assertIsNone(theme_given_files({}))

    def test_the_folder_of_the_settings_serves_when_nothing_is_given(self) -> None:
        with mock.patch.object(themes, "given", return_value=None), mock.patch.object(themes, "theme_files") as own:
            self.assertIs(themes.build_files_theme(), own.return_value)


if __name__ == "__main__":
    unittest.main()
