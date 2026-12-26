#!/usr/bin/env python3
"""The lists of Musique keep one colour per genre and fit a phone. Offline.

python3 -I tests/test_music_lists_look.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

MUSIC_JS = (ROOT / "src/js/blocks/07-music.js").read_text(encoding="utf-8")
LISTS_CSS = (ROOT / "src/css/blocks/06e-music-lists.css").read_text(encoding="utf-8")


class MusicListsLookTest(unittest.TestCase):
    """Colours of the genres, and the rows on a narrow card."""

    def test_every_genre_has_its_own_existing_colour(self) -> None:
        looks = MUSIC_JS.split("const MUSIC_GENRE_LOOKS = {", 1)[1].split("};", 1)[0]
        tints = re.findall(r"tint: '([a-z-]+)'", looks)
        genres = MUSIC_JS.split("const MUSIC_GENRES = [", 1)[1].split("];", 1)[0]
        self.assertEqual(len(tints), len(re.findall(r"'[^']+'", genres)))
        self.assertEqual(len(set(tints)), len(tints))
        css = "".join(path.read_text(encoding="utf-8") for path in page_files("css"))
        for tint in tints:
            self.assertIn(f"--{tint}:", css)

    def test_the_playlist_bars_share_one_colour(self) -> None:
        css = (ROOT / "src/css/blocks/06-files-notes-budget.css").read_text(encoding="utf-8")
        fill = css.split("body.rk .mq-part i {", 1)[1].split("}", 1)[0]
        self.assertIn("background: var(--rk-bleu);", fill)
        self.assertNotIn("--rk-sujet", fill)

    def test_on_a_phone_every_action_stays_on_the_row(self) -> None:
        narrow = LISTS_CSS.split("@container mq-liste (max-width: 520px)", 1)[1]
        self.assertNotIn("flex-wrap: wrap", narrow)
        self.assertNotIn("flex: 1 1 100%", narrow)
        self.assertIn("font-size: 0;", narrow)

    def test_a_button_without_its_text_keeps_a_name(self) -> None:
        self.assertIn("ariaLabel: 'Ajouter à ' + playlistName,", MUSIC_JS)
        self.assertIn("ariaLabel: genre === item.in ? name : 'Ranger en ' + genre,", MUSIC_JS)

    def test_a_genre_hidden_on_a_phone_is_in_the_list(self) -> None:
        self.assertIn("MUSIC_GENRES.filter((genre) => genre !== main)", MUSIC_JS)

    def test_the_round_list_of_genres_keeps_a_name(self) -> None:
        self.assertIn("otherSelect.setAttribute('aria-label', 'Autre genre');", MUSIC_JS)


if __name__ == "__main__":
    unittest.main()
