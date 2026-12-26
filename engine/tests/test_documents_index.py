#!/usr/bin/env python3
"""The Fichiers screen when the folder of the documents cannot be read: the last list stays.

Without access to the documents, the whole screen left the menu an hour after the last reading.

python3 -I tests/test_documents_index.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_context = types.ModuleType("build.context")
_context.__dict__.update(CONFIG={}, TITLES={"papiers": "Fichiers"}, INCIDENTS=[])
sys.modules["build.context"] = _context

from build import files  # noqa: E402
from core.documents_index import read_documents_index  # noqa: E402

HOUR = 3600


class DocumentsIndexTests(unittest.TestCase):
    """One folder with one paper, read once, then out of reach."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.index = Path(folder.name) / "documents", Path(folder.name) / "index.json"
        (self.root / "10 Impôts").mkdir(parents=True)
        (self.root / "10 Impôts" / "2026-05-01 Trésor - Avis n° 1.pdf").write_bytes(b"x")
        self.settings: dict[str, Any] = {"racine": str(self.root), "extensions": ["pdf"], "index_minutes": 60}
        self.incidents: list[Any] = []
        for name, value in (("CONFIG", {"papiers": self.settings}), ("INCIDENTS", self.incidents)):
            patched = mock.patch.object(files, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def move_away(self, *, hours: float) -> None:
        """The folder is out of reach, `hours` after the last reading."""
        self.root.rename(self.root.with_name("elsewhere"))
        saved = json.loads(self.index.read_text(encoding="utf-8"))
        self.index.write_text(json.dumps({**saved, "t": time.time() - hours * HOUR}), encoding="utf-8")

    def test_the_last_list_stays_and_the_reason_is_logged(self) -> None:
        first = files.theme_files(self.index)
        assert first is not None
        self.move_away(hours=5)
        self.assertEqual(files.theme_files(self.index), first)
        self.assertEqual([source for source, _ in self.incidents], ["papiers"])

    def test_a_fresh_list_is_served_without_a_word(self) -> None:
        first = files.theme_files(self.index)
        self.move_away(hours=0.5)
        self.assertEqual(files.theme_files(self.index), first)
        self.assertEqual(self.incidents, [])

    def test_the_folder_is_read_again_when_it_is_there(self) -> None:
        files.theme_files(self.index)
        self.move_away(hours=5)
        self.root.with_name("elsewhere").rename(self.root)
        (self.root / "10 Impôts" / "2026-06-01 Trésor - Avis n° 2.pdf").write_bytes(b"x")
        theme = files.theme_files(self.index)
        assert theme is not None
        self.assertEqual(theme["blocs"][0]["dossiers"][0]["nb"], 2)

    def test_another_folder_does_not_show_the_list_of_the_former_one(self) -> None:
        files.theme_files(self.index)
        self.settings["racine"] = str(self.root / "nowhere")
        self.assertIsNone(files.theme_files(self.index))

    def test_a_damaged_index_is_no_index(self) -> None:
        for text in ("", "[]", "{}", '{"reglages": {}, "t": "soon", "theme": {}}', '{"reglages": {}, "t": 1}'):
            with self.subTest(text=text):
                self.index.write_text(text, encoding="utf-8")
                self.assertIsNone(read_documents_index({}, self.index))

    def test_the_documents_are_found_by_their_place(self) -> None:
        files.theme_files(self.index)
        index = read_documents_index(self.settings, self.index)
        assert index is not None
        self.assertEqual([str(path) for path in index.documents()], ["10 Impôts/2026-05-01 Trésor - Avis n° 1.pdf"])


if __name__ == "__main__":
    unittest.main()
