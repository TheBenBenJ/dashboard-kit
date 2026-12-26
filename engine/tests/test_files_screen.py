"""The Fichiers screen (mock-up A): one search, the shortcuts, the last arrivals and the folders of both sources."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _file(title: str, modified: str, **extra: Any) -> dict[str, Any]:
    return {"nom": title, "titre": title, "modifie": modified, "lien": "/documents/x.pdf", "type": "pdf", **extra}


def _block(folders: dict[str, list[dict[str, Any]]], pins: tuple[dict[str, Any], ...] = (), **extra: Any) -> dict:
    listed = [{"nom": name, "nb": len(files), "fichiers": files} for name, files in folders.items()]
    return {"type": "papiers", "epingles": list(pins), "dossiers": listed, **extra}


TAX = _file("Avis d'impôt", "2026-12-03", emetteur="DGFiP", date_nom="2026-09")
ICLOUD = _block(
    {"Finances": [TAX], "Santé": [_file("Prise de sang", "2026-12-17", chemin="Santé")]},
    pins=({**TAX, "libelle": "Dernier avis"},),
)
SHEET = _file("Comptabilité", "2026-12-21", marque="https://example.org/sheets.png")
DRIVE = _block({"Freelance": [SHEET]}, source="drive")


def _run(**scenario: Any) -> dict[str, Any]:
    payload = json.dumps({"blocks": [ICLOUD, DRIVE], **scenario})
    done = subprocess.run(
        ["node", "tests/files_screen.cjs", payload], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    result: dict[str, Any] = json.loads(done.stdout.replace("\xa0", " "))
    return result


class FilesScreenTests(unittest.TestCase):
    """What the screen gathers from the two blocks."""

    def test_one_screen_replaces_both_blocks(self) -> None:
        screen = _run()
        self.assertEqual(screen["left"], 1)
        self.assertEqual(screen["label"], "Chercher parmi 3 fichiers")
        self.assertEqual(list(screen["cards"]), ["raccourcis", "recents", "dossiers"])
        self.assertEqual(screen["menus"], 1)

    def test_shortcut_shows_its_label_and_the_month_of_its_name(self) -> None:
        self.assertEqual(_run()["cards"]["raccourcis"], ["À portée de main", "Dernier avis", "2026-09-01"])

    def test_last_arrivals_mix_the_sources_newest_first(self) -> None:
        rows = [text for text in _run()["cards"]["recents"] if " | " in text]
        self.assertEqual(
            rows,
            [
                "Comptabilité | Freelance · Google Drive",
                "Prise de sang | Santé · iCloud",
                TAX["titre"] + " | Finances · iCloud",
            ],
        )

    def test_a_drive_is_named_as_its_owner_named_it(self) -> None:
        """Plugged in around the program, a source has no key known here: its block says its name."""
        first = _file("Du matin", "2026-12-24", moment="2026-12-24T08:00:00+01:00")
        last = _file("Du soir", "2026-12-24", moment="2026-12-24T20:00:00+01:00")
        blocks = [_block({"Projets": [first]}, source="Mon nuage"), _block({"Photos": [last]}, source="Ma clé")]
        screen = _run(blocks=blocks)
        rows = [text for text in screen["cards"]["recents"] if " | " in text]
        self.assertEqual(rows, ["Du soir | Photos · Ma clé", "Du matin | Projets · Mon nuage"])
        self.assertIn("1 · Mon nuage", screen["cards"]["dossiers"])

    def test_folders_say_which_ones_are_on_drive(self) -> None:
        words = _run()["cards"]["dossiers"]
        self.assertEqual(
            words,
            [
                "Tes dossiers",
                "3 fichiers",
                "Finances",
                "1 fichier",
                "Santé",
                "1 fichier",
                "Freelance",
                "1 · Google Drive",
            ],
        )

    def test_the_source_switch_keeps_one_source(self) -> None:
        cards = _run(source="drive")["cards"]
        self.assertNotIn("raccourcis", cards)
        self.assertEqual(cards["dossiers"], ["Tes dossiers", "1 fichier", "Freelance", "1 fichier"])

    def test_search_ignores_accents_and_replaces_the_cards(self) -> None:
        cards = _run(query="IMPOT")["cards"]
        self.assertEqual(cards["resultats"], ["1 résultat", TAX["titre"] + " | Finances · iCloud", "2026-09-01"])
        self.assertEqual(len(cards), 1)

    def test_search_reads_the_name_of_the_folder(self) -> None:
        self.assertIn("1 résultat", _run(query="sante")["cards"]["resultats"])

    def test_search_without_answer_says_so(self) -> None:
        self.assertEqual(_run(query="zzz")["cards"]["resultats"], ["Aucun fichier ne correspond"])

    def test_a_folder_opens_in_a_sheet_without_repeating_its_name(self) -> None:
        self.assertEqual(
            _run(folder="Santé")["sheet"], ["Santé | iCloud Drive · 1 fichier", "Prise de sang", "2026-12-17"]
        )

    def test_only_documents_look_for_the_logo_of_their_issuer(self) -> None:
        badges = _run()["badges"]
        self.assertIn("DGFiP Avis d'impôt Dernier avis", badges)
        self.assertNotIn("Comptabilité", badges)

    def test_without_files_the_page_is_left_alone(self) -> None:
        self.assertEqual(_run(blocks=[]), {})


if __name__ == "__main__":
    unittest.main()
