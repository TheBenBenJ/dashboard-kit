#!/usr/bin/env python3
"""Starting the music on the Apple TV (core/music_apple_tv.py), with a made-up Spotify and no real wait.

python3 -I tests/test_music_apple_tv.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import music, music_apple_tv  # noqa: E402

MAC = {"id": "mac1", "name": "MacBook", "type": "Computer"}
TELEVISION = {"id": "lg1", "name": "LG", "type": "TV"}
APPLE_TV = {"id": "tv-1", "name": "Séjour", "type": "TV"}


class FakeSpotify:
    """Lists devices poll after poll, and plays on the Apple TV after `deaf` ignored starts."""

    def __init__(self, polls: list[list[dict[str, Any]]], deaf: int = 0) -> None:
        self.polls, self.deaf = polls, deaf
        self.starts: list[tuple[str, Any]] = []

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        if path == "/me/player/devices":
            return {"devices": self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]}
        if method == "PUT":
            self.starts.append((path, body))
            return {}
        playing = len(self.starts) > self.deaf
        return {"is_playing": playing, "device": {"id": "tv-1" if playing else "mac1"}}


class AppleTvCase(unittest.TestCase):
    """No test waits for real."""

    def setUp(self) -> None:
        for patch in (mock.patch.object(music_apple_tv.time, "sleep"), mock.patch.object(music, "DEMO_MODE", False)):
            patch.start()
            self.addCleanup(patch.stop)

    def command(self, spotify: FakeSpotify, body: dict[str, Any]) -> dict[str, Any]:
        with mock.patch.object(music, "_call_spotify", spotify):
            return music.remote_command("apple_tv_lire", body)


class PlayTests(AppleTvCase):
    """Wait for the device, start, check, start again."""

    def test_the_music_starts_once_the_apple_tv_shows_up(self) -> None:
        spotify = FakeSpotify([[MAC], [MAC], [MAC, APPLE_TV]])
        uris = ["spotify:track:a1"]
        self.assertEqual(self.command(spotify, {"avant": ["mac1"], "uris": uris}), {"appareil": "tv-1"})
        self.assertEqual(spotify.starts, [("/me/player/play?device_id=tv-1", {"uris": uris})])

    def test_a_device_already_known_is_never_taken_for_the_apple_tv(self) -> None:
        """The page used to forget the list it had: the Mac then passed for the new device."""
        spotify = FakeSpotify([[MAC], [MAC], [MAC, APPLE_TV]])
        self.assertEqual(self.command(spotify, {}), {"appareil": "tv-1"})

    def test_what_plays_elsewhere_moves_there(self) -> None:
        spotify = FakeSpotify([[APPLE_TV]])
        self.command(spotify, {"avant": []})
        self.assertEqual(spotify.starts, [("/me/player", {"device_ids": ["tv-1"], "play": True})])

    def test_an_ignored_start_is_sent_again(self) -> None:
        spotify = FakeSpotify([[APPLE_TV]], deaf=1)
        self.command(spotify, {"contexte": "spotify:playlist:p1"})
        self.assertEqual(len(spotify.starts), 2)

    def test_music_that_never_starts_is_said(self) -> None:
        spotify = FakeSpotify([[APPLE_TV]], deaf=99)
        with self.assertRaisesRegex(RuntimeError, "n’a pas démarré"):
            self.command(spotify, {})
        self.assertEqual(len(spotify.starts), music_apple_tv.START_TRIES)

    def test_an_apple_tv_that_never_shows_up_is_said(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "ne répond pas encore"):
            self.command(FakeSpotify([[MAC]]), {"avant": ["mac1"]})

    def test_a_refused_first_start_is_tried_again_but_a_pause_is_respected(self) -> None:
        spotify = FakeSpotify([[APPLE_TV]], deaf=0)
        start = mock.Mock(side_effect=[RuntimeError("404"), None])
        with mock.patch.object(music_apple_tv, "_plays_on", side_effect=[False, False, True]):
            self.assertEqual(music_apple_tv.play(spotify, [], start), "tv-1")
        paused = mock.Mock(side_effect=music_apple_tv.SpotifyPaused("pause"))
        with self.assertRaises(music_apple_tv.SpotifyPaused):
            music_apple_tv.play(spotify, [], paused)
        self.assertEqual(paused.call_count, 1)


class FindTests(unittest.TestCase):
    """Which device is the Apple TV."""

    def test_by_name(self) -> None:
        for name in ("Séjour", "sejour", "Apple TV", "Salon AppleTV"):
            self.assertTrue(music_apple_tv.is_apple_tv({"name": name, "type": "TV"}), name)
        for device in (MAC, TELEVISION, {"name": "Séjour", "type": "CastVideo"}, {"name": None}, {}):
            self.assertFalse(music_apple_tv.is_apple_tv(device), device)

    def test_a_renamed_one_is_the_device_that_appeared(self) -> None:
        renamed = {"id": "x1", "name": "Salon", "type": "TV"}
        self.assertEqual(music_apple_tv.find([MAC, renamed], ["mac1"]), renamed)
        self.assertIsNone(music_apple_tv.find([MAC, renamed], ["mac1"], accept_unnamed=False))
        self.assertIsNone(music_apple_tv.find([MAC], []))

    def test_the_television_that_wakes_up_first_is_not_taken(self) -> None:
        with mock.patch.object(music_apple_tv.time, "sleep"):
            spotify = FakeSpotify([[TELEVISION], [TELEVISION], [TELEVISION, APPLE_TV]])
            self.assertEqual(music_apple_tv.play(spotify, [], lambda ident: spotify("PUT", ident)), "tv-1")

    def test_a_device_without_an_id_is_left_out(self) -> None:
        spotify = FakeSpotify([[{"id": None, "name": "Séjour"}, MAC]])
        self.assertEqual(music_apple_tv.list_devices(spotify), [MAC])


class OpenTests(AppleTvCase):
    """Opening Spotify there before playing."""

    def open(self, devices: list[dict[str, Any]]) -> tuple[dict[str, Any], int]:
        done = mock.Mock(returncode=0)
        with (
            mock.patch.object(music, "_call_spotify", FakeSpotify([devices])),
            mock.patch.object(music.subprocess, "run", return_value=done) as run,
        ):
            return music.remote_command("apple_tv", {}), run.call_count

    def test_the_known_devices_are_given_back(self) -> None:
        self.assertEqual(self.open([MAC, APPLE_TV]), ({"avant": ["mac1", "tv-1"]}, 1))

    def test_nothing_is_opened_when_it_already_plays_there(self) -> None:
        self.assertEqual(self.open([{**APPLE_TV, "is_active": True}])[1], 0)

    def test_an_unreadable_list_does_not_prevent_the_opening(self) -> None:
        with (
            mock.patch.object(music, "_call_spotify", side_effect=RuntimeError("502")),
            mock.patch.object(music.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
            self.assertLogs(music.logger, "WARNING"),
        ):
            self.assertEqual(music.remote_command("apple_tv", {}), {"avant": []})
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
