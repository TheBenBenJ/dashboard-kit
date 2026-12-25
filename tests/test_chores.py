"""The chores: what they depend on, what a trial may do, what a pass changes and what is kept of it."""

import json
import unittest
import urllib.parse
from pathlib import Path
from typing import Any
from unittest import mock

from kit.chores import BUILT_IN, FIELD_TYPES, discover_chores, load_chore
from kit.connections import TOKEN_KEY, Draft
from kit.contract import Context, ManifestError, ProviderError
from kit.dashboard import Dashboard, Install
from kit.schedule import Schedule
from kit.shapes import Message, Song
from tests.support import KitTest

SONGS = [
    *(Song(f"n{index}", f"Neuf {index}", "Une", "2026-05-01T10:00:00Z", "1994-03-01") for index in range(3)),
    Song("z", "Zéro", "Autre", "2025-05-01T10:00:00Z", "2003", ("Jazz",)),
]
FORM = {"chore": "music-playlists", "settings": {"by": "decade", "minimum": 2}}
WRITE_AT_ONCE = """
from kit.chores import Change
def plan(job):
    job.services["music"].ask("make_playlist", "Trop tôt", "")
    return []
def apply(job, change): pass
"""


class Shelf:
    """A music service that lives in memory, in the place of the functions of a provider."""

    def __init__(self) -> None:
        self.songs = list(SONGS)
        self.playlists: dict[str, list[str]] = {}
        self.calls: list[str] = []
        self.is_down = False

    def liked(self, _: Context) -> list[Song]:
        self.calls.append("liked")
        return self.songs

    def own_playlists(self, _: Context) -> dict[str, str]:
        return {name: name for name in self.playlists}

    def songs_of(self, _: Context, playlist: str) -> list[str]:
        self.calls.append("songs_of")
        return self.playlists[playlist]

    def make_playlist(self, _: Context, name: str, _about: str) -> str:
        self.playlists[name] = []
        return name

    def fill_playlist(self, _: Context, playlist: str, songs: list[str]) -> None:
        if self.is_down:
            raise ProviderError("le serveur dort")
        self.playlists[playlist] += songs


class ChoreTest(KitTest):
    """A dashboard with a music server at home."""

    def setUp(self) -> None:
        super().setUp()
        self.shelf = Shelf()
        self.dashboard = self.opened()

    def opened(self) -> Dashboard:
        """The dashboard, whose music services answer from the shelf."""
        dashboard = Dashboard(self.store, Install("native", 8787))
        for name in ("music-subsonic", "music-spotify"):
            module = dashboard.connections.provider(name).module
            for ability in ("liked", "own_playlists", "songs_of", "make_playlist", "fill_playlist"):
                patch = mock.patch.object(module, ability, getattr(self.shelf, ability))
                patch.start()
                self.addCleanup(patch.stop)
        return dashboard

    def plug(self) -> str:
        """Connect the server at home, without reading it."""
        settings = {"url": "http://music.example", "user": "alice", "password": "sesame"}
        return self.dashboard.connections.save(Draft("music-subsonic", settings=settings)).id

    def plug_spotify(self, scope: str) -> str:
        """Connect Spotify with an access already granted."""
        ident = self.dashboard.connections.save(Draft("music-spotify", settings={"client_id": "app"})).id
        token = {"access_token": "abc", "refresh_token": "def", "expires_at": 9e12, "scope": scope}
        self.store.write(f"secrets/{ident}.json", {TOKEN_KEY: token})
        return ident

    def need(self) -> dict[str, Any]:
        """What the page is told of the only need of the chore."""
        chore = next(item for item in self.dashboard.state()["chores"] if item["id"] == "music-playlists")
        (need,) = chore["needs"]
        return dict(need)

    def installed(self, ident: str) -> dict[str, Any]:
        return next(item for item in self.dashboard.state()["installed"] if item["id"] == ident)


class Dependencies(ChoreTest):
    """The services a chore needs."""

    def test_what_is_missing_is_said_first(self) -> None:
        self.assertEqual((self.need()["providers"], self.need()["choices"]), (["music-spotify", "music-subsonic"], []))
        with self.assertRaisesRegex(ProviderError, "branche d'abord un service de musique"):
            self.dashboard.try_chore(FORM)
        with self.assertRaisesRegex(ProviderError, "branche d'abord"):
            self.dashboard.save_chore(FORM)
        self.assertEqual(self.dashboard.state()["installed"], [])

    def test_a_service_that_cannot_says_why(self) -> None:
        self.dashboard.connections.save(Draft("music-lastfm", settings={"user": "alice", "api_key": "k"}))
        (refused,) = self.need()["refused"]
        self.assertEqual((refused["name"], refused["reason"]), ("Last.fm", "il ne sait pas lire tes titres aimés ici"))
        self.assertEqual(self.need()["choices"], [])

    def test_more_is_asked_of_a_site_only_for_a_chore(self) -> None:
        ident = self.plug_spotify("user-library-read")
        self.assertEqual(self.need()["choices"], [{"id": ident, "state": "consent"}])
        with self.assertRaisesRegex(ProviderError, "Spotify attend ton autorisation"):
            self.dashboard.save_chore(FORM)
        self.assertNotIn("playlist-modify", self.asked_scope(ident))
        self.assertIn("playlist-modify-private", self.asked_scope(ident, "music-playlists"))

    def test_an_installed_chore_keeps_its_access_when_it_is_renewed(self) -> None:
        ident = self.plug_spotify("user-library-read playlist-modify-private")
        self.assertEqual(self.need()["choices"][0]["state"], "ready")
        self.dashboard.save_chore(FORM)
        self.store.write(f"secrets/{ident}.json", {})  # the site took it back, as Spotify does twice a year
        self.assertIn("playlist-modify-private", self.asked_scope(ident))

    def asked_scope(self, ident: str, chore: str = "") -> str:
        address = urllib.parse.urlsplit(self.dashboard.authorise(ident, chore))
        return urllib.parse.parse_qs(address.query)["scope"][0]

    def test_a_service_taken_away_is_never_replaced_by_another(self) -> None:
        first = self.plug()
        ident = self.dashboard.save_chore(FORM)
        self.plug()
        self.dashboard.connections.delete(first)
        with self.assertRaisesRegex(ProviderError, "n'est plus branché"):
            self.dashboard.run(ident)
        self.assertEqual(self.installed(ident)["runs"][0]["state"], "failed")
        self.assertEqual(self.shelf.playlists, {})

    def test_the_service_that_can_work_at_once_comes_first(self) -> None:
        self.plug_spotify("user-library-read")
        ready = self.plug()
        self.assertEqual([item["state"] for item in self.need()["choices"]], ["ready", "consent"])
        saved = self.dashboard.installed.find(self.dashboard.save_chore(FORM))
        assert saved is not None
        self.assertEqual(saved.links, {"music": ready})

    def test_a_service_turned_off_is_left_alone(self) -> None:
        connection = self.plug()
        self.dashboard.mute(connection, muted=True)
        self.assertEqual(self.need()["choices"][0]["state"], "muted")
        with self.assertRaisesRegex(ProviderError, "coupé"):
            self.dashboard.try_chore(FORM)


class Passes(ChoreTest):
    """A trial, a pass, and what comes after."""

    def setUp(self) -> None:
        super().setUp()
        self.plug()

    def test_a_trial_says_everything_and_changes_nothing(self) -> None:
        (change,) = self.dashboard.try_chore(FORM)
        self.assertEqual((change["target"], change["label"]), ("Années 1990", "3\u00a0titres ajoutés"))
        self.assertEqual(change["items"][0], "Neuf 0, Une")
        self.assertEqual((self.shelf.playlists, self.dashboard.state()["installed"]), ({}, []))

    def test_a_trial_cannot_write(self) -> None:
        self.drop("early", WRITE_AT_ONCE)
        self.dashboard = self.opened()
        with self.assertRaisesRegex(ProviderError, "pas le droit de créer une playlist"):
            self.dashboard.try_chore({"chore": "early"})
        self.assertEqual(self.shelf.playlists, {})

    def drop(self, name: str, code: str) -> Path:
        """Put a chore where a person drops a plugin."""
        folder = self.folder / "plugins" / name
        folder.mkdir()
        manifest = json.loads((BUILT_IN / "music-playlists" / "chore.json").read_text(encoding="utf-8"))
        (folder / "chore.json").write_text(json.dumps({**manifest, "id": name, "fields": []}), encoding="utf-8")
        (folder / "chore.py").write_text(code, encoding="utf-8")
        return folder

    def test_a_pass_files_the_titles_and_the_next_one_only_what_came_since(self) -> None:
        ident = self.dashboard.save_chore(FORM)
        self.dashboard.run(ident)
        self.assertEqual(self.shelf.playlists, {"Années 1990": ["n0", "n1", "n2"]})
        shown = self.installed(ident)
        self.assertEqual(
            (shown["runs"][0]["state"], shown["runs"][0]["detail"]), ("done", "Années 1990 : 3\u00a0titres ajoutés")
        )
        self.shelf.playlists["Années 1990"].remove("n1")  # taken out by the person: it does not come back
        self.dashboard.run(ident)
        self.assertEqual(self.installed(ident)["runs"][0]["state"], "nothing")
        self.shelf.songs.insert(0, Song("n9", "Encore", "Une", "2099-01-01T10:00:00Z", "1999"))
        self.dashboard.run(ident)
        self.assertEqual(self.shelf.playlists["Années 1990"], ["n0", "n2", "n9"])

    def test_another_way_of_sorting_starts_again(self) -> None:
        ident = self.dashboard.save_chore(FORM)
        self.dashboard.run(ident)
        same = {**self.installed(ident), "schedule": {"mode": "at", "hours": ["07:00"]}}
        self.dashboard.save_chore(same)
        self.assertTrue(self.dashboard.worker.entry(ident)["succeeded"])
        self.dashboard.save_chore({**same, "settings": {"by": "artist", "minimum": 1}})
        self.dashboard.run(ident)
        self.assertEqual(set(self.shelf.playlists), {"Années 1990", "Une", "Autre"})

    def test_a_failure_half_way_is_told_and_repaired(self) -> None:
        ident = self.dashboard.save_chore(FORM)
        self.shelf.is_down = True
        with self.assertRaisesRegex(ProviderError, "Années 1990 : le serveur dort"):
            self.dashboard.run(ident)
        self.assertEqual(self.shelf.playlists, {"Années 1990": []})
        self.shelf.is_down = False
        self.dashboard.run(ident)
        self.assertEqual(self.shelf.playlists, {"Années 1990": ["n0", "n1", "n2"]})

    def test_a_genre_nobody_gives_is_not_a_silent_success(self) -> None:
        self.shelf.songs = SONGS[:3]
        with self.assertRaisesRegex(ProviderError, "choisis autre chose"):
            self.dashboard.try_chore({**FORM, "settings": {"by": "genre"}})

    def test_what_was_done_is_sent_and_nothing_is_not(self) -> None:
        notify = self.dashboard.connections.save(Draft("notify-ntfy", settings={"topic": "x"})).id
        sent: list[Message] = []
        module = self.dashboard.connections.provider("notify-ntfy").module
        with mock.patch.object(module, "send", lambda _, message: sent.append(message)):
            ident = self.dashboard.save_chore({**FORM, "notify": [notify, "gone"]})
            self.dashboard.run(ident)
            self.dashboard.run(ident)
        self.assertEqual(
            [(item.title, item.text) for item in sent],
            [("Ranger mes titres aimés", "Années 1990 : 3\u00a0titres ajoutés")],
        )

    def test_nothing_of_a_service_that_forbids_it_is_written(self) -> None:
        spotify = self.plug_spotify("user-library-read playlist-modify-private")
        for link, expected in ((spotify, []), ("", ["Neuf 0, Une", "Neuf 1, Une", "Neuf 2, Une"])):
            self.shelf.playlists.clear()
            ident = self.dashboard.save_chore({**FORM, "links": {"music": link}})
            self.dashboard.run(ident)
            with self.subTest(link=link):
                self.assertEqual(self.installed(ident)["changes"][0]["items"], expected)

    def test_it_passes_by_itself_at_its_hour(self) -> None:
        with mock.patch("kit.installed.time.time", return_value=0):
            ident = self.dashboard.save_chore({**FORM, "schedule": {"mode": "every", "minutes": 60}})
        with mock.patch.object(self.dashboard.worker, "_queues") as queues:
            self.dashboard.worker.run_due()
        waiting = queues.__getitem__.return_value.submit.call_args.args[1]
        self.assertEqual(waiting.id, ident)

    def test_uninstalled_it_leaves_what_it_did(self) -> None:
        ident = self.dashboard.save_chore(FORM)
        self.dashboard.run(ident)
        self.dashboard.delete_chore(ident)
        self.assertEqual((self.dashboard.state()["installed"], self.dashboard.worker.entry(ident)), ([], {}))
        self.assertIn("Années 1990", self.shelf.playlists)

    def test_a_plugin_away_for_a_while_keeps_its_settings(self) -> None:
        folder = self.drop("early", WRITE_AT_ONCE)
        self.dashboard = self.opened()
        self.dashboard.save_chore({"chore": "early"})
        (folder / "chore.json").rename(folder / "chore.away")
        self.dashboard = self.opened()
        self.dashboard.save_chore(FORM)
        self.assertEqual([item["chore"] for item in self.dashboard.state()["installed"]], ["music-playlists"])
        (folder / "chore.away").rename(folder / "chore.json")
        self.assertEqual(len(self.opened().state()["installed"]), 2)

    def test_a_broken_plugin_is_left_out(self) -> None:
        self.drop("broken", "def plan(job): return []")
        with self.assertRaisesRegex(ManifestError, "lacks plan or apply"):
            load_chore(self.folder / "plugins" / "broken")
        with self.assertLogs("kit.chores", "ERROR"):
            self.assertNotIn("broken", discover_chores(self.folder / "plugins"))


class BuiltInChores(unittest.TestCase):
    """Those shipped with the dashboard."""

    def test_every_folder_is_a_valid_chore(self) -> None:
        found = discover_chores()
        self.assertEqual(set(found), {path.parent.name for path in BUILT_IN.glob("*/chore.json")})
        for ident, chore in found.items():
            with self.subTest(chore=ident):
                self.assertIsInstance(chore.manifest.schedule, Schedule)
                self.assertTrue({item.type for item in chore.manifest.fields} <= set(FIELD_TYPES))


if __name__ == "__main__":
    unittest.main()
