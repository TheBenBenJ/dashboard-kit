"""The files screen: its folders, its starred files, and what the home page says of it."""

import unittest
from typing import Any

from kit.page.files import files_blocks, files_summary, weight
from kit.shapes import File, FilesData, to_wire
from tests.support import NOW

PAPERS = FilesData(
    "Drive",
    [
        File("1", "Devis.pdf", "2026-12-23T23:30:00+00:00", "Travail/2026", 1_500_000, "https://drive.example/1"),
        File("2", "Plan", "2026-12-20T08:00:00+00:00", "Études", None, "", "docs.google.com", True),
        File("3", "Vue.HEIC", "2026-07-01T08:00:00+00:00", "", 900),
    ],
)


def blocks(*sources: FilesData) -> list[dict[str, Any]]:
    """The blocks of the screen."""
    return files_blocks([to_wire(source) for source in sources], NOW)


class Screen(unittest.TestCase):
    """What the page draws."""

    def test_the_folders_of_the_first_level_by_letter(self) -> None:
        (block,) = blocks(PAPERS)
        self.assertEqual([folder["nom"] for folder in block["dossiers"]], ["Études", "Travail", "Sans dossier"])
        quote = block["dossiers"][1]["fichiers"][0]
        self.assertEqual((quote["chemin"], quote["taille"]), ("Travail › 2026", "1,4\u00a0Mo"))
        self.assertEqual(quote["modifie"], "2026-12-24")  # past midnight here
        self.assertEqual(block["dossiers"][2]["fichiers"][0]["type"], "image")

    def test_what_is_starred_is_at_hand(self) -> None:
        (block,) = blocks(PAPERS)
        self.assertEqual(
            [(file["libelle"], file["marque"]) for file in block["epingles"]], [("Plan", "docs.google.com")]
        )

    def test_two_sources_of_the_same_name_are_told_apart(self) -> None:
        found = blocks(PAPERS, PAPERS, FilesData("Vide"), PAPERS)
        self.assertEqual([block["source"] for block in found], ["Drive", "Drive 2", "Drive 3"])

    def test_the_home_page_counts_the_week(self) -> None:
        summary = files_summary([to_wire(PAPERS)], NOW)
        self.assertEqual(summary["titre"], "2\u00a0fichiers modifiés cette semaine")
        self.assertEqual([point["titre"] for point in summary["points"]], ["Devis.pdf", "Plan", "Vue.HEIC"])
        old = to_wire(FilesData("Drive", PAPERS.files[2:]))
        self.assertEqual(files_summary([old], NOW)["titre"], "Tes derniers fichiers")

    def test_weights(self) -> None:
        cases = {None: "", 0: "0 Ko", 10: "1 Ko", 2048: "2 Ko", 5 * 1024**2: "5,0 Mo", 3 * 1024**3: "3,0 Go"}
        for size, expected in cases.items():
            with self.subTest(size=size):
                self.assertEqual(weight(size).replace("\u00a0", " "), expected)


if __name__ == "__main__":
    unittest.main()
