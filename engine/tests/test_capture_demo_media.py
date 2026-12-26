"""The invented notes and music library of the captures, without WebKitGTK nor network."""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import capture  # noqa: E402
import capture_demo_media as media  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 8, 30, tzinfo=datetime.UTC)


class DemoLibraryTests(unittest.TestCase):
    """The files of spotify-sorter that the Musique screen reads."""

    def test_library_fills_every_block_of_the_screen(self) -> None:
        library = media.demo_library(NOW)
        names = [playlist["name"] for playlist in library["snapshot.json"]["playlists"]]
        self.assertIn("Rap FR", names)
        self.assertIn("Best Rap FR", names)
        self.assertNotIn("Best Phonk", names)
        self.assertEqual(set(library["suggestions.json"]["playlists"]), set(names))
        self.assertEqual(len(library["state.json"]["waiting"]["unsure"]), media.TRACKS_TO_REVIEW)

    def test_most_liked_tracks_are_in_a_genre_playlist(self) -> None:
        snapshot = media.demo_library(NOW)["snapshot.json"]
        sorted_ids = {track["id"] for playlist in snapshot["playlists"] for track in playlist["tracks"]}
        liked = [track["id"] for track in snapshot["liked"]]
        self.assertGreater(sum(track in sorted_ids for track in liked), len(liked) / 2)
        self.assertLess(sum(track in sorted_ids for track in liked), len(liked))

    def test_install_writes_the_files_and_switches_the_player_to_its_demo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ):
            folder = Path(tmp) / "spotify"
            media.install_demo_library(folder, NOW)
            self.assertEqual(os.environ[media.SPOTIFY_FOLDER_VARIABLE], str(folder))
            self.assertEqual(os.environ[media.SPOTIFY_DEMO_VARIABLE], "1")
            self.assertIn("waiting", json.loads((folder / "state.json").read_text(encoding="utf-8")))


class DemoNotesTests(unittest.TestCase):
    """The keychain payload of the Notes screen."""

    def test_notes_cover_a_text_a_checklist_a_link_and_hidden_notes(self) -> None:
        notes = media.demo_notes(NOW)["notes"]
        self.assertTrue(any(note["epingle"] for note in notes))
        self.assertTrue(any(note.get("items") for note in notes))
        self.assertTrue(any(note["liens"] for note in notes))
        self.assertEqual(sum(note["sensible"] for note in notes), 2)


class InventedDataTests(unittest.TestCase):
    """Invented notes and music never appear beside real data."""

    def test_only_a_page_of_invented_data_gets_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            page = data / "brief-data.json"
            with mock.patch("core.paths.DATA_DIR", data), mock.patch("core.paths.output_path", return_value=page):
                self.assertTrue(capture.shows_invented_data(False))
                page.write_text("{}", encoding="utf-8")
                self.assertFalse(capture.shows_invented_data(False))
                self.assertTrue(capture.shows_invented_data(True))
                (data / "dev-data.json").write_text("{}", encoding="utf-8")
                self.assertTrue(capture.shows_invented_data(False))


if __name__ == "__main__":
    unittest.main()
