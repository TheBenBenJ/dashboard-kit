#!/usr/bin/env python3
"""Characterization test of the Music section (core/music.py), the Spotify remote control.

Spotify is replaced by a recorder of calls and the sorter's data folder by a temporary one: no network, no real
account. The behaviour below was frozen before the module's readability refactoring and must not change (only the
Python names may).

python3 -I tests/test_music.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from core import music  # noqa: E402

NOW = 1_800_000_000


def track(ident: str, name: str, artist: str = "Artist", isrc: str | None = None) -> dict[str, Any]:
    """One track as the music store keeps it."""
    return {
        "id": ident,
        "uri": f"spotify:track:{ident}",
        "name": name,
        "artists": [{"name": artist}],
        **({"isrc": isrc} if isrc else {}),
    }


def playlist(ident: str, name: str, tracks: Iterable[dict[str, Any]] = (), owned: bool = True) -> dict[str, Any]:
    """One playlist as the music store keeps it."""
    return {"id": ident, "name": name, "owned": owned, "tracks": list(tracks), "image": f"img-{ident}"}


class MusicCase(unittest.TestCase):
    """Sandbox of the Music tests: data folder and a fake Spotify call recording each request."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.calls: list[tuple] = []
        self.replies: dict[tuple, object] = {}
        patches = [
            mock.patch.object(music, "DATA_DIR", self.folder),
            mock.patch.object(music, "DEMO_MODE", False),
            mock.patch.object(music, "_call_spotify", self.fake_call),
            mock.patch.object(music.time, "time", lambda: NOW),
            mock.patch.dict(music._LIKES_CACHE, {"titres": [], "exp": 0}),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def fake_call(self, method: str, path: str, body: Any = None) -> Any:
        """Record the Spotify call and answer it from `self.replies` (an empty dict by default)."""
        self.calls.append((method, path, body))
        return self.replies.get((method, path), {})

    def put(self, name: str, value: object) -> None:
        """Write `value` as the JSON file `name` of the music data folder."""
        (self.folder / name).write_text(json.dumps(value), encoding="utf-8")

    def read(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))


class NowPlayingTests(MusicCase):
    """What plays now, devices and the demo track."""

    PLAYER = {
        "is_playing": True,
        "progress_ms": 1234,
        "item": {
            "name": "Song",
            "uri": "spotify:track:s1",
            "duration_ms": 200000,
            "artists": [{"name": "A"}, {"name": "B"}],
            "album": {"images": [{"url": "big"}, {"url": "medium"}, {"url": "small"}]},
        },
        "device": {"name": "Mac", "volume_percent": 30},
        "context": {"uri": "spotify:playlist:p1"},
    }

    def test_what_plays_now(self) -> None:
        """What plays now: track, artists, image, progress, device and volume."""
        self.replies[("GET", "/me/player")] = self.PLAYER
        self.assertEqual(
            music.now_playing(),
            {
                "actif": True,
                "joue": True,
                "titre": "Song",
                "artistes": "A, B",
                "image": "medium",
                "uri": "spotify:track:s1",
                "progres": 1234,
                "duree": 200000,
                "appareil": "Mac",
                "appareil_id": None,
                "appareil_apple_tv": False,
                "volume": 30,
                "contexte": "spotify:playlist:p1",
            },
        )

    def test_no_active_device_gives_an_inactive_state(self) -> None:
        state = music.now_playing()
        self.assertEqual((state["actif"], state["joue"], state["titre"], state["image"]), (False, False, None, None))
        self.assertEqual((state["progres"], state["duree"], state["artistes"]), (0, 0, ""))
        self.assertNotIn("appareils", state)

    def test_the_devices_come_on_request(self) -> None:
        self.replies[("GET", "/me/player/devices")] = {
            "devices": [{"id": "d1", "name": "TV", "type": "TV", "is_active": True}, {"id": "d2", "name": "Phone"}]
        }
        self.assertEqual(
            music.now_playing(with_devices=True)["appareils"],
            [
                {"id": "d1", "nom": "TV", "type": "TV", "actif": True, "apple_tv": False},
                {"id": "d2", "nom": "Phone", "type": None, "actif": False, "apple_tv": False},
            ],
        )

    def test_the_demo_gives_a_made_up_track_and_calls_nothing(self) -> None:
        with mock.patch.object(music, "DEMO_MODE", True):
            state = music.now_playing(with_devices=True)
        self.assertEqual(
            (state["titre"], state["uri"], state["progres"]), ("Titre de démonstration", "spotify:track:demo", 71000)
        )
        self.assertEqual([d["id"] for d in state["appareils"]], ["a1", "a2"])
        self.assertEqual(self.calls, [])


class RecentLikesTests(MusicCase):
    """The latest likes under the player: live, kept a moment, and the sorter's snapshot when Spotify is away."""

    LIKES_CALL = ("GET", "/me/tracks?limit=50")

    def setUp(self) -> None:
        super().setUp()
        self.put(
            "snapshot.json", {"liked": [{**track("s1", "Stored"), "pochette": "stored-cover"}, track("s2", "Old")]}
        )

    def test_the_live_likes_with_cover_and_length(self) -> None:
        live = {**track("l1", "Live"), "duration_ms": 1000, "album": {"images": [{"url": "only"}]}}
        self.replies[self.LIKES_CALL] = {"items": [{"track": live}, {"track": None}]}
        expected = {"uri": "spotify:track:l1", "titre": "Live", "artistes": "Artist", "image": "only", "duree": 1000}
        self.assertEqual(music.recent_likes(), {"titres": [expected]})

    def test_spotify_is_read_once_in_a_while(self) -> None:
        self.replies[self.LIKES_CALL] = {"items": []}
        music.recent_likes()
        music.recent_likes()
        self.assertEqual(len(self.calls), 1)
        with mock.patch.object(music.time, "time", lambda: NOW + music.RECENT_LIKES_TTL_SECONDS):
            music.recent_likes()
        self.assertEqual(len(self.calls), 2)

    def test_the_snapshot_answers_when_spotify_does_not(self) -> None:
        for error in (RuntimeError("503"), PermissionError("Spotify n'est pas autorisé"), OSError("timeout")):
            with (
                self.subTest(error=error),
                mock.patch.dict(music._LIKES_CACHE, {"exp": 0}),
                mock.patch.object(music, "_call_spotify", side_effect=error),
                self.assertLogs(music.logger, "WARNING"),
            ):
                tracks = music.recent_likes()["titres"]
                self.assertEqual(
                    [(t["titre"], t["image"]) for t in tracks], [("Stored", "stored-cover"), ("Old", None)]
                )

    def test_a_pause_asked_by_spotify_is_respected(self) -> None:
        self.put("state.json", {"blocked_until": NOW + 100})
        self.assertEqual(music.recent_likes()["titres"][0]["titre"], "Stored")
        self.assertEqual(self.calls, [])


class SpotifyReply:
    """`urlopen` response stand-in with HTTP status, headers and raw bytes body."""

    def __init__(self, body: bytes, status: int = 200, content_type: str = "application/json") -> None:
        self.body = body
        self.status = status
        self.headers = {"Content-Type": content_type}

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> SpotifyReply:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class SpotifyRefusalTests(unittest.TestCase):
    """What a refusal or unreadable reply of Spotify tells the owner."""

    def refusal(self, path: str) -> str:
        """The message shown when Spotify answers 404 to `path`."""
        error = urllib.error.HTTPError("https://x", 404, "", {}, None)  # type: ignore[arg-type]
        self.addCleanup(error.close)
        with (
            mock.patch.object(music, "access_token", return_value={"jeton": "t"}),
            mock.patch.object(music.urllib.request, "urlopen", side_effect=error),
            self.assertRaises(RuntimeError) as raised,
        ):
            music._call_spotify("PUT", path)
        return str(raised.exception)

    def call_with(
        self, method: str, path: str, body: bytes, *, status: int = 200, content_type: str = "application/json"
    ) -> Any:
        reply = SpotifyReply(body, status=status, content_type=content_type)
        with (
            mock.patch.object(music, "access_token", return_value={"jeton": "t"}),
            mock.patch.object(music.urllib.request, "urlopen", return_value=reply),
        ):
            return music._call_spotify(method, path)

    def test_no_open_device_says_what_to_do(self) -> None:
        self.assertIn("ouvre Spotify", self.refusal("/me/player/play"))
        self.assertEqual(self.refusal("/playlists/p1/items"), "Spotify a refusé (404)")

    def test_empty_or_whitespace_replies_return_an_empty_dict(self) -> None:
        for body, status in ((b"", 204), (b" \n", 204), (b" \r\n", 200)):
            with self.subTest(body=body, status=status):
                self.assertEqual(self.call_with("PUT", "/me/player/play", body, status=status), {})

    def test_non_json_plain_text_write_reply_succeeds_with_warning(self) -> None:
        with self.assertLogs("core.music", level="WARNING") as logged:
            result = self.call_with("PUT", "/me/player/play", b"OK", content_type="text/plain")
        self.assertEqual(result, {})
        self.assertIn("non-JSON", logged.output[0])

    def test_html_write_or_invalid_get_reply_raises_readable_error(self) -> None:
        cases = (
            ("PUT", "/me/player/play", b"<html>502</html>", "text/html"),
            ("PUT", "/me/player/play", b"<html>502</html>", "text/plain"),
            ("GET", "/me/player", b"not json", "text/plain"),
        )
        for method, path, body, content_type in cases:
            with (
                self.subTest(method=method, content_type=content_type),
                self.assertLogs("core.music", level="WARNING"),
                self.assertRaisesRegex(RuntimeError, r"Réponse Spotify illisible \(200\)"),
            ):
                self.call_with(method, path, body, content_type=content_type)


class RemoteCommandTests(MusicCase):
    """Remote commands: play, controls, seek, transfer, and the refusals."""

    def test_play_a_playlist_on_a_device(self) -> None:
        """Playing a playlist sends its context to the chosen device."""
        music.remote_command("lire", {"contexte": "spotify:playlist:abc123", "appareil": "dev1"})
        self.assertEqual(
            self.calls, [("PUT", "/me/player/play?device_id=dev1", {"context_uri": "spotify:playlist:abc123"})]
        )

    def test_play_a_track(self) -> None:
        """Playing a track sends its URI."""
        music.remote_command("lire", {"uri": "spotify:track:xyz"})
        self.assertEqual(self.calls, [("PUT", "/me/player/play", {"uris": ["spotify:track:xyz"]})])

    def test_play_several_tracks_in_a_row(self) -> None:
        uris = ["spotify:track:a1", "spotify:track:b2"]
        music.remote_command("lire", {"uris": uris, "appareil": "dev1"})
        self.assertEqual(self.calls, [("PUT", "/me/player/play?device_id=dev1", {"uris": uris})])

    def test_nothing_valid_to_play_is_refused(self) -> None:
        for body in (
            {"uris": ["spotify:track:a1", "spotify:album:1"]},
            {"uris": "spotify:track:a1"},
            {"uris": [None]},
            {"uris": ["spotify:track:a1"] * 51},
            {},
            {"contexte": "spotify:album:1"},
            {"uri": "spotify:track:a b"},
            {"contexte": "spotify:playlist:a/b"},
        ):
            with self.assertRaisesRegex(ValueError, "rien à lire"):
                music.remote_command("lire", body)
        self.assertEqual(self.calls, [])

    def test_simple_controls(self) -> None:
        """Resume, pause, next and previous send their Spotify calls."""
        for action in ("reprendre", "pause", "suivant", "precedent"):
            music.remote_command(action, {})
        self.assertEqual(
            self.calls,
            [
                ("PUT", "/me/player/play", None),
                ("PUT", "/me/player/pause", None),
                ("POST", "/me/player/next", None),
                ("POST", "/me/player/previous", None),
            ],
        )

    def test_seek_with_and_without_a_device(self) -> None:
        """Seeking sends the position, with the device when one is given."""
        music.remote_command("position", {"ms": "5000"})
        music.remote_command("position", {"ms": 7, "appareil": "d9"})
        self.assertEqual(
            self.calls,
            [
                ("PUT", "/me/player/seek?position_ms=5000", None),
                ("PUT", "/me/player/seek?position_ms=7&device_id=d9", None),
            ],
        )

    def test_a_position_out_of_range_is_refused(self) -> None:
        for ms in (-1, 36_000_001):
            with self.assertRaisesRegex(ValueError, "position invalide"):
                music.remote_command("position", {"ms": ms})

    def test_transfer_needs_a_clean_device_id(self) -> None:
        music.remote_command("transferer", {"appareil": "dev1"})
        self.assertEqual(self.calls, [("PUT", "/me/player", {"device_ids": ["dev1"], "play": True})])
        for body in ({}, {"appareil": "a b"}):
            with self.assertRaisesRegex(ValueError, "appareil inconnu"):
                music.remote_command("transferer", body)

    def test_an_unknown_command_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "commande inconnue"):
            music.remote_command("danser", {})

    def test_the_apple_tv_is_opened_through_sudo(self) -> None:
        done = mock.Mock(returncode=0)
        with mock.patch.object(music.subprocess, "run", return_value=done) as run:
            music.remote_command("apple_tv", {})
        run.assert_called_once_with(
            ["sudo", "-n", "-u", "homebridge", "/usr/local/bin/atv-spotify"], capture_output=True, text=True, timeout=60
        )
        with (
            mock.patch.object(music.subprocess, "run", return_value=mock.Mock(returncode=1)),
            self.assertRaisesRegex(RuntimeError, "Apple TV"),
        ):
            music.remote_command("apple_tv", {})

    def test_the_demo_sends_nothing(self) -> None:
        with mock.patch.object(music, "DEMO_MODE", True):
            self.assertEqual(music.remote_command("pause", {}), {})
        self.assertEqual(self.calls, [])


class StateTests(MusicCase):
    """The Music section state built from the stores."""

    def seed(self) -> None:
        """Write the library snapshot, suggestions, sorting state and genre corrections the state is built from."""
        rap = playlist("r1", "Rap FR", [track("t1", "One"), track("t2", "Two")])
        self.put(
            "snapshot.json",
            {
                "liked": [track("t1", "One"), track("t3", "Three", isrc="ISRC3")],
                "playlists": [
                    rap,
                    playlist("r2", "Best Rap FR", [track("t2", "Two")]),
                    playlist("p9", "Mine but not a genre", [track("t9", "Nine")]),
                    playlist("x1", "Rap", [track("t7", "Seven")], owned=False),
                ],
            },
        )
        self.put(
            "suggestions.json",
            {
                "at": 55,
                "playlists": {
                    "Rap FR": [
                        {"artist": "Artist", "title": "One (Remastered)", "uri": "spotify:track:t1"},
                        {"artist": "Artist", "title": "Fresh idea", "uri": "spotify:track:n1"},
                        {"artist": "Someone", "title": "Other", "uri": "spotify:track:n2", "isrc": "ISRC3"},
                    ],
                    "Best Rap FR": [{"artist": "Artist", "title": "Best idea", "uri": "spotify:track:n3"}],
                },
            },
        )
        self.put(
            "state.json",
            {
                "at": 77,
                "blocked_until": NOW + 100,
                "waiting": {
                    "to_confirm": [{"id": "c1", "name": "A"}, {"id": "c2", "name": "B"}],
                    "unsure": [{"id": "u1", "name": "C"}],
                },
            },
        )
        self.put("genre-corrections.json", {"c2": {"genre": "Rap FR"}})

    def test_the_section_state(self) -> None:
        """The section state: counts, pause, tracks to check, and genre playlists with their suggestions and best-of."""
        self.seed()
        state = music.library_state()
        self.assertEqual(
            {k: v for k, v in state.items() if k not in ("playlists", "a_verifier")},
            {
                "likes": 2,
                "likes_rangés": 1,
                "passage": 77,
                "pause_jusqu_a": NOW + 100,
                "en_attente": 2,
                "suggestions_le": 55,
            },
        )
        self.assertEqual(
            state["a_verifier"],
            [{"id": "c1", "name": "A", "kind": "confirmer"}, {"id": "u1", "name": "C", "kind": "douteux"}],
        )
        self.assertEqual([row["nom"] for row in state["playlists"]], ["Rap FR"])
        row = state["playlists"][0]
        self.assertEqual((row["id"], row["total"], row["image"]), ("r1", 2, "img-r1"))
        self.assertEqual([s["title"] for s in row["suggestions"]], ["Fresh idea"])
        self.assertEqual(row["best"]["id"], "r2")
        self.assertEqual((row["best"]["nom"], row["best"]["total"]), ("Best Rap FR", 1))
        self.assertEqual([s["title"] for s in row["best"]["suggestions"]], ["Best idea"])
        self.assertNotIn("fresh", row)

    def test_the_section_state_keeps_its_key_order(self) -> None:
        self.seed()
        state = music.library_state()
        self.assertEqual(
            list(state),
            [
                "playlists",
                "likes",
                "likes_rangés",
                "passage",
                "pause_jusqu_a",
                "en_attente",
                "a_verifier",
            ]
            + ["suggestions_le"],
        )
        row = state["playlists"][0]
        self.assertEqual(list(row), ["nom", "id", "total", "image", "best", "suggestions"])
        self.assertEqual(list(row["best"]), ["nom", "id", "total", "image", "suggestions"])
        playlists = {
            name: {"name": name, "id": name[0], "tracks": [1]} for name in ("Pop", "Best Pop", "Fresh Pop", "Other")
        }
        both = music._genre_row(playlists["Pop"], playlists, {"Fresh Pop": ["x"]})
        self.assertEqual(list(both), ["nom", "id", "total", "image", "best", "fresh", "suggestions"])
        self.assertEqual(
            (both["fresh"]["suggestions"], both["best"]["suggestions"], both["suggestions"]), (["x"], [], [])
        )

    def test_an_empty_folder_gives_an_empty_state(self) -> None:
        state = music.library_state()
        self.assertEqual(state["playlists"], [])
        self.assertEqual((state["likes"], state["en_attente"], state["pause_jusqu_a"]), (0, 0, None))

    def test_a_past_pause_is_not_reported(self) -> None:
        self.put("state.json", {"blocked_until": NOW - 1})
        self.assertIsNone(music.library_state()["pause_jusqu_a"])

    def test_the_same_track_under_another_version_has_the_same_key(self) -> None:
        self.assertEqual(music._normalize("Héros (Remastered 2011)"), music._normalize("heros"))
        self.assertEqual(music._normalize("Song - Radio Edit"), "song")
        self.assertEqual(music._normalize(None), "")


class ActionTests(MusicCase):
    """Actions on suggestions, likes and genres."""

    def seed(self) -> None:
        """Write a library with genre playlists, a liked track and suggestions to act on."""
        self.put(
            "snapshot.json",
            {
                "liked": [track("l1", "Liked", "Lia")],
                "playlists": [
                    playlist("r1", "Rap FR", [track("t1", "One", "Ann")]),
                    playlist("m1", "Metal/Rock", []),
                    playlist("b1", "Best Rap FR", [track("t1", "One", "Ann")]),
                    playlist("b2", "Best Metal/Rock", []),
                ],
            },
        )
        self.put(
            "suggestions.json", {"playlists": {"Rap FR": [{"uri": "spotify:track:n1"}, {"uri": "spotify:track:n2"}]}}
        )

    def test_adding_a_suggestion_adds_the_track_and_drops_the_suggestion(self) -> None:
        self.seed()
        self.assertEqual(music.add_track("r1", "spotify:track:n1"), {"playlist": "Rap FR"})
        self.assertEqual(self.calls, [("POST", "/playlists/r1/items", {"uris": ["spotify:track:n1"]})])
        self.assertEqual(self.read("suggestions.json"), {"playlists": {"Rap FR": [{"uri": "spotify:track:n2"}]}})

    def test_a_bad_playlist_or_track_is_refused(self) -> None:
        self.seed()
        with self.assertRaisesRegex(ValueError, "playlist inconnue"):
            music.add_track("nope", "spotify:track:n1")
        with self.assertRaisesRegex(ValueError, "titre invalide"):
            music.add_track("Rap FR", "spotify:album:n1")
        self.assertEqual(self.calls, [])

    def test_the_demo_adds_nothing_to_spotify(self) -> None:
        self.seed()
        with mock.patch.object(music, "DEMO_MODE", True):
            music.add_track("Rap FR", "spotify:track:n1")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.read("suggestions.json")["playlists"]["Rap FR"], [{"uri": "spotify:track:n2"}])

    def test_liking(self) -> None:
        """Liking a track sends its id; an invalid id is refused."""
        self.assertEqual(music.like_track("abc123"), {})
        self.assertEqual(self.calls, [("PUT", "/me/tracks", {"ids": ["abc123"]})])
        for bad in (None, "", "a b"):
            with self.assertRaisesRegex(ValueError, "titre invalide"):
                music.like_track(bad)

    def test_dismissing_a_suggestion_keeps_it_from_coming_back(self) -> None:
        self.seed()
        music.dismiss_suggestion("Rap FR", "spotify:track:n1")
        music.dismiss_suggestion("Rap FR", "spotify:track:n1")
        self.assertEqual(self.read("suggestions-ecartees.json"), ["spotify:track:n1"])
        self.assertEqual(self.read("suggestions.json")["playlists"]["Rap FR"], [{"uri": "spotify:track:n2"}])
        self.assertEqual(self.calls, [])

    def test_choosing_a_genre_moves_the_track_and_records_the_choice(self) -> None:
        self.seed()
        result = music.choose_genre("t1", "spotify:track:t1", "Metal/Rock")
        self.assertEqual(result, {"genre": "Metal/Rock", "depuis": ["Rap FR"]})
        self.assertEqual(
            self.calls,
            [
                ("POST", "/playlists/m1/items", {"uris": ["spotify:track:t1"]}),
                ("DELETE", "/playlists/r1/items", {"items": [{"uri": "spotify:track:t1"}]}),
                ("POST", "/playlists/b2/items", {"uris": ["spotify:track:t1"]}),
                ("DELETE", "/playlists/b1/items", {"items": [{"uri": "spotify:track:t1"}]}),
            ],
        )
        self.assertEqual(
            self.read("genre-corrections.json"),
            {"t1": {"genre": "Metal/Rock", "title": "One", "artist": "Ann", "at": NOW}},
        )
        line = json.loads((self.folder / "activity.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(
            {k: line[k] for k in ("action", "object", "from", "to")},
            {"action": "genre choisi par Camille", "object": "Ann - One", "from": "Rap FR", "to": "Metal/Rock"},
        )

    def test_a_track_already_in_the_genre_is_not_added_twice(self) -> None:
        self.seed()
        music.choose_genre("t1", "spotify:track:t1", "Rap FR")
        self.assertEqual(self.calls, [])

    def test_the_demo_records_the_choice_without_touching_spotify(self) -> None:
        self.seed()
        with mock.patch.object(music, "DEMO_MODE", True):
            music.choose_genre("t1", "spotify:track:t1", "Metal/Rock")
        self.assertEqual(self.calls, [])
        self.assertIn("t1", self.read("genre-corrections.json"))

    def test_an_invalid_choice_is_refused(self) -> None:
        self.seed()
        for args in (("t1", "spotify:track:t1", "Jazz"), ("t 1", "spotify:track:t1", "Rap FR"), ("t1", "x", "Rap FR")):
            with self.assertRaisesRegex(ValueError, "choix invalide"):
                music.choose_genre(*args)
        with self.assertRaisesRegex(ValueError, "playlist de genre introuvable"):
            music.choose_genre("t1", "spotify:track:t1", "Phonk")

    def test_unwritable_activity_log_warns_without_raising(self) -> None:
        (self.folder / "activity.jsonl").mkdir()
        with self.assertLogs("core.music", level="WARNING"):
            music._log_genre_choice("Artist", "Song", ["Rap FR"], "Metal/Rock")

    def test_unreadable_secret_file_warns_and_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as secrets_dir:
            (Path(secrets_dir) / "spotify_refresh").mkdir()
            with (
                mock.patch.object(music.sys, "platform", "linux"),
                mock.patch.object(music, "SECRETS_DIR", Path(secrets_dir)),
                self.assertLogs("core.music", level="WARNING"),
            ):
                self.assertIsNone(music._read_secret("spotify_refresh"))


class TokenTests(unittest.TestCase):
    """The Spotify token: refused without authorization, renewed, cached and stored."""

    def setUp(self) -> None:
        music._TOKEN_CACHE.update(v=None, exp=0)
        self.addCleanup(music._TOKEN_CACHE.update, v=None, exp=0)

    def test_without_authorization_the_token_is_refused(self) -> None:
        with mock.patch.object(music, "_read_secret", lambda key: None), self.assertRaises(PermissionError):
            music.access_token()

    def test_the_token_is_renewed_then_cached_and_a_new_refresh_token_is_stored(self) -> None:
        secrets = {"spotify_client_id": "cid", "spotify_refresh": "old"}
        stored = {}
        sent = []

        def urlopen(request: urllib.request.Request, timeout: float | None = None) -> SpotifyReply:
            sent.append((request.full_url, request.data, timeout))
            payload = {"access_token": "tok", "expires_in": 3600, "refresh_token": "new"}
            return SpotifyReply(json.dumps(payload).encode())

        with (
            mock.patch.object(music, "_read_secret", secrets.get),
            mock.patch.object(music, "_write_secret", lambda key, value: stored.update({key: value})),
            mock.patch.object(urllib.request, "urlopen", urlopen),
            mock.patch.object(music.time, "time", lambda: NOW),
        ):
            first = music.access_token()
            second = music.access_token()
        self.assertEqual(first, {"jeton": "tok", "expire_dans": 3600})
        self.assertEqual(second, {"jeton": "tok", "expire_dans": 3600})
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "https://accounts.spotify.com/api/token")
        self.assertEqual(sent[0][1], b"grant_type=refresh_token&refresh_token=old&client_id=cid")
        self.assertEqual(stored, {"spotify_refresh": "new"})

    def test_empty_or_non_json_token_reply_raises_readable_error(self) -> None:
        secrets = {"spotify_client_id": "cid", "spotify_refresh": "old"}
        for body in (b"", b" \n", b"bad"):
            with (
                self.subTest(body=body),
                mock.patch.object(music, "_read_secret", secrets.get),
                mock.patch.object(urllib.request, "urlopen", return_value=SpotifyReply(body)),
                self.assertLogs("core.music", level="WARNING"),
                self.assertRaisesRegex(RuntimeError, r"Réponse Spotify illisible \(200\)"),
            ):
                music.access_token()


if __name__ == "__main__":
    unittest.main()
