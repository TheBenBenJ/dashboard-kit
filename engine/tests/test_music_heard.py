#!/usr/bin/env python3
"""The music services plugged in around this program: the lists of what was heard, the tab, and Spotify's door. Offline.

python3 -I tests/test_music_heard.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from build.admin import themes  # noqa: E402
from build.music_heard import heard_lists  # noqa: E402
from core import around, music  # noqa: E402

BLOCK_JS = ROOT / "src" / "js" / "blocks" / "07e-music-heard.js"


def track(title: str, played: str = "2026-12-24T21:00:00+01:00", source: str = "Un service") -> dict[str, Any]:
    return {
        "title": title,
        "artist": "Quelqu'un",
        "album": "",
        "played": played,
        "link": "https://example.org/t",
        "source": source,
        "image": "",
    }


def named(name: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "link": "", "source": "Un service", "image": "", **more}


def told(**music_data: Any) -> dict[str, Any]:
    empty: dict[str, Any] = {"playing": None, "recent": [], "top": [], "artists": [], "playlists": []}
    credits = [
        {"provider": "music-one", "name": "Un service", "link": "https://example.org", "logo": True},
        {"provider": "music-two", "name": "Un autre", "link": "https://example.net", "logo": False},
    ]
    return {"music": {**empty, **music_data}, "credits": credits}


class ListsTests(unittest.TestCase):
    """The shape of each card."""

    def test_only_the_lists_that_have_something(self) -> None:
        self.assertEqual(heard_lists(told()), [])
        lists = heard_lists(told(recent=[track("Un")], artists=[named("Elle")]))
        self.assertEqual([heard.title for heard in lists], ["Écouté récemment", "Artistes préférés"])

    def test_what_is_on_comes_first_and_a_favourite_has_no_hour(self) -> None:
        recent, top = heard_lists(told(playing=track("Maintenant"), recent=[track("Avant")], top=[track("Aimé")]))
        self.assertEqual(
            [(line.title, line.is_playing) for line in recent.lines], [("Maintenant", True), ("Avant", False)]
        )
        self.assertEqual(top.lines[0].moment, "")

    def test_only_the_services_of_the_lines_are_named(self) -> None:
        [heard] = heard_lists(told(recent=[track("Un")]))
        self.assertEqual([mention.provider for mention in heard.mentions], ["music-one"])

    def test_a_playlist_counts_its_tracks_when_the_service_says_it(self) -> None:
        [heard] = heard_lists(told(playlists=[named("A", tracks=1), named("B", tracks=12), named("C", tracks=None)]))
        self.assertEqual([line.detail for line in heard.lines], ["1\u00a0titre", "12\u00a0titres", ""])


class TabTests(unittest.TestCase):
    """The Musique tab: the owner's own library, or what is plugged in around the program."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patch in (
            mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": folder.name}),
            mock.patch.object(music, "DATA_DIR", self.folder / "sorter"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def blocks(self, given: dict[str, bool] | None) -> list[str] | None:
        if given is not None:
            (self.folder / "music.json").write_text(json.dumps(given), encoding="utf-8")
        theme = themes.theme_music()
        return None if theme is None else [block["type"] for block in theme["blocs"]]

    def test_without_a_service_there_is_no_tab(self) -> None:
        self.assertIsNone(self.blocks(None))

    def test_a_service_shows_what_it_can_do(self) -> None:
        self.assertEqual(self.blocks({"heard": True, "player": False}), ["musique_ecoutes"])
        self.assertEqual(self.blocks({"heard": True, "player": True}), ["musique_lecteur", "musique_ecoutes"])

    def test_the_library_of_the_owner_keeps_its_whole_screen(self) -> None:
        (self.folder / "sorter").mkdir()
        (self.folder / "sorter" / "snapshot.json").write_text("{}", encoding="utf-8")
        self.assertEqual(len(self.blocks(None) or []), 5)
        with mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": ""}):
            self.assertEqual(len(self.blocks(None) or []), 5)


class DoorTests(unittest.TestCase):
    """Spotify is reached with the account of this program, else with the one plugged in around it."""

    def test_the_account_of_this_program_comes_first(self) -> None:
        with (
            mock.patch.object(around, "URL", "http://127.0.0.1:1/key"),
            mock.patch.object(music, "access_token", return_value={"jeton": "J"}),
            mock.patch.object(music, "_read_secret", return_value="R"),
        ):
            self.assertEqual(music._door(), (music.API_URL, {"Authorization": "Bearer J"}))

    def test_the_account_plugged_in_around_needs_no_token_here(self) -> None:
        with (
            mock.patch.object(around, "URL", "http://127.0.0.1:1/key"),
            mock.patch.object(music, "_read_secret", return_value=None),
        ):
            self.assertEqual(music._door(), ("http://127.0.0.1:1/key/spotify", {}))

    def test_without_any_account_the_refusal_is_the_same_as_before(self) -> None:
        with mock.patch.object(around, "URL", ""), mock.patch.object(music, "_read_secret", return_value=None):
            music._TOKEN_CACHE.update(v=None, exp=0)
            self.assertRaises(PermissionError, music._door)
            self.assertRaises(FileNotFoundError, around.ask_around, "/music")


@unittest.skipUnless(shutil.which("node"), "node is needed")
class PageTests(unittest.TestCase):
    """The end of a line, in node."""

    def moment(self, line: str, now: str) -> Any:
        code = (
            "const rkShortDate = (moment, form) => form === 'heure' ? '21 h' : moment.startsWith('2026-12-24') "
            f"? 'aujourd’hui' : 'hier'; Date.now = () => Date.parse('{now}');"
            f"{BLOCK_JS.read_text(encoding='utf-8')}console.log(JSON.stringify(musicHeardMoment({line})));"
        )
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        return json.loads(done.stdout)

    def test_when_a_track_was_played(self) -> None:
        now, at = "2026-12-24T21:10:00Z", "2026-12-24T21:00:00Z"
        self.assertEqual(self.moment(f"{{moment: '{at}', en_cours: true}}", now), "En ce moment")
        self.assertEqual(self.moment(f"{{moment: '{at}', en_cours: true}}", "2026-12-24T22:00:00Z"), "21 h")
        self.assertEqual(self.moment("{moment: '2026-12-23T21:00:00Z', en_cours: false}", now), "hier")
        self.assertEqual(self.moment("{moment: '', en_cours: false}", now), "")


if __name__ == "__main__":
    unittest.main()
