"""The Spotify remote keeps its two layouts, chosen by the width of its card (offline, `python3 -I`)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYER_CSS = (ROOT / "src/css/blocks/06f-music-player.css").read_text(encoding="utf-8")
LIKES_CSS = (ROOT / "src/css/blocks/06d-music-likes.css").read_text(encoding="utf-8")
MUSIC_JS = (ROOT / "src/js/blocks/07-music.js").read_text(encoding="utf-8")


class MusicPlayerLookTest(unittest.TestCase):
    def test_the_card_decides_the_layout_not_the_page(self) -> None:
        """With the sidebar open, a wide page holds a narrow card: a page width would pick the wrong layout."""
        for css in (PLAYER_CSS, LIKES_CSS):
            self.assertNotIn("@media (max-width", css)
            self.assertIn("@container mq (min-width: 620px)", css)

    def test_a_long_title_takes_two_lines_and_the_artists_one(self) -> None:
        title = re.search(r"\.mq-titre b \{\s*-webkit-line-clamp: (\d)", PLAYER_CSS)
        artists = re.search(r"\.mq-titre small \{\s*-webkit-line-clamp: (\d)", PLAYER_CSS)
        self.assertEqual("2", title and title.group(1))
        self.assertEqual("1", artists and artists.group(1))

    def test_the_buttons_the_device_and_the_status_share_one_row(self) -> None:
        build = MUSIC_JS.split("function musicBuildPlayer(", 1)[1].split("\n}\n", 1)[0]
        for part in ("controls", "player.deviceButton", "player.statusEl"):
            self.assertIn(f"controlRow.appendChild({part});", build)


if __name__ == "__main__":
    unittest.main()
