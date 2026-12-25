"""The five music services: what each one tells, and how its refusals are explained."""

import json
import unittest
import urllib.parse
import urllib.request
from dataclasses import replace
from typing import Any

from kit.contract import Context, ProviderError
from tests.support import Answer, KitTest, context, provider

NOON, NOON_HERE = 1_798_110_000, "2026-12-24T12:00:00+01:00"


def asked(request: urllib.request.Request) -> tuple[str, dict[str, str]]:
    """The path and the parameters of a request."""
    parts = urllib.parse.urlsplit(request.full_url)
    return parts.path, dict(urllib.parse.parse_qsl(parts.query))


class Spotify(KitTest):
    """`music-spotify`."""

    module = provider("music-spotify")
    track: dict[str, Any] = {
        "name": "Titre",
        "artists": [{"name": "Une"}, {"name": "Autre"}],
        "album": {
            "name": "Disque",
            "images": [{"url": f"https://i.scdn.co/{size}", "width": size} for size in (640, 300, 64)],
        },
        "external_urls": {"spotify": "https://open.spotify.com/track/1"},
    }

    def signed_in(self) -> Context:
        return replace(context(period="long_term"), access_token=lambda: "abc")

    def answer(self, request: urllib.request.Request) -> Answer:
        self.assertEqual(request.get_header("Authorization"), "Bearer abc")
        path, query = asked(request)
        if path.endswith(("top/tracks", "top/artists")):
            self.assertEqual(query["time_range"], "long_term")
        artist = {"name": "Une", "external_urls": {"spotify": "javascript:alert(1)"}}
        pictures = [{"url": "https://mosaic.scdn.co/1", "width": None}]
        playlist = {"name": "Liste", "items": {"total": 42}, "external_urls": {}, "images": pictures}
        answers: dict[str, Any] = {
            "/v1/me/player/currently-playing": {"is_playing": True, "item": self.track},
            "/v1/me/player/recently-played": {
                "items": [{"track": self.track, "played_at": "2026-12-24T11:00:00.123Z"}]
            },
            "/v1/me/top/tracks": {"items": [self.track]},
            "/v1/me/top/artists": {"items": [artist]},
            "/v1/me/playlists": {"items": [None, playlist]},
        }
        return json.dumps(answers[path])

    def test_everything_is_read(self) -> None:
        self.web(self.answer)
        data = self.module.collect(self.signed_in())
        assert data.playing is not None
        self.assertEqual((data.playing.artist, data.playing.played), ("Une, Autre", "2026-12-24T09:30:00+01:00"))
        self.assertEqual((data.recent[0].album, data.recent[0].played), ("Disque", NOON_HERE))
        self.assertEqual((data.top[0].link, data.artists[0].link), ("https://open.spotify.com/track/1", ""))
        self.assertEqual([(item.name, item.tracks) for item in data.playlists], [("Liste", 42)])
        images = (data.top[0].image, data.artists[0].image, data.playlists[0].image)
        self.assertEqual(images, ("https://i.scdn.co/300", "", "https://mosaic.scdn.co/1"))

    def test_silence_a_pause_and_a_podcast_are_not_a_track(self) -> None:
        for body in ("", '{"is_playing": false, "item": {"name": "x"}}', '{"is_playing": true, "item": null}'):
            with self.subTest(body=body):
                self.web(lambda request, body=body: body if "currently" in request.full_url else self.answer(request))
                self.assertIsNone(self.module.collect(self.signed_in()).playing)

    def test_the_trial_counts_and_names_nothing(self) -> None:
        self.web(self.answer)
        self.assertEqual(self.module.test(self.signed_in()), "Spotify répond : 1\u00a0écoute récente, 1\u00a0playlist.")

    def test_a_refused_account_says_what_to_do(self) -> None:
        self.web(lambda _: (403, "{}"))
        with self.assertRaisesRegex(ProviderError, "User Management.*Premium"):
            self.module.collect(self.signed_in())
        with self.assertRaisesRegex(ProviderError, "Autoriser"):
            self.module.collect(context())


class SpotifyPlaylists(KitTest):
    """What a chore asks of Spotify: the addresses and the bodies of its documentation, page after page."""

    module = provider("music-spotify")

    def setUp(self) -> None:
        super().setUp()
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.access = replace(context(), access_token=lambda: "abc")

    def answer(self, request: urllib.request.Request) -> Answer:
        path, query = asked(request)
        if request.get_method() == "POST":
            assert isinstance(request.data, bytes)
            self.sent.append((path, json.loads(request.data)))
            return json.dumps({"id": "new", "snapshot_id": "1"})
        offset = int(query.get("offset", 0))
        album = {"release_date": "1994-03"}
        song = {"uri": f"spotify:track:{offset}", "name": "Titre", "artists": [{"name": "Une"}], "album": album}
        mine = {"name": "Années 1990", "id": "p1", "owner": {"id": "me"}}
        answers: dict[str, Any] = {
            "/v1/me": {"id": "me"},
            "/v1/me/tracks": {"items": [{"added_at": "2026-01-02T10:00:00Z", "track": song}], "total": 51},
            "/v1/me/playlists": {"items": [None, mine, {**mine, "name": "Suivie", "owner": {"id": "x"}}], "total": 3},
            "/v1/playlists/p1/items": {"items": [{"item": song}, {"item": None}], "total": 2},
        }
        return json.dumps(answers[path])

    def test_the_liked_titles_come_page_after_page(self) -> None:
        web = self.web(self.answer)
        songs = self.module.liked(self.access)
        self.assertEqual([song.id for song in songs], ["spotify:track:0", "spotify:track:50"])
        self.assertEqual((songs[0].artist, songs[0].released, songs[0].liked[:4]), ("Une", "1994-03", "2026"))
        self.assertEqual(len(web.requests), 2)

    def test_only_the_playlists_of_the_person_can_be_filled(self) -> None:
        self.web(self.answer)
        self.assertEqual(self.module.own_playlists(self.access), {"Années 1990": "p1"})
        self.assertEqual(self.module.songs_of(self.access, "p1"), ["spotify:track:0"])

    def test_a_playlist_is_private_and_filled_by_hundreds(self) -> None:
        self.web(self.answer)
        self.assertEqual(self.module.make_playlist(self.access, "Années 1990", "Par toi"), "new")
        self.module.fill_playlist(self.access, "new", [f"spotify:track:{rank}" for rank in range(150)])
        (made, first, second) = self.sent
        self.assertEqual(made, ("/v1/me/playlists", {"name": "Années 1990", "description": "Par toi", "public": False}))
        self.assertEqual({first[0], second[0]}, {"/v1/playlists/new/items"})
        self.assertEqual([len(first[1]["uris"]), len(second[1]["uris"])], [100, 50])


class Deezer(KitTest):
    """`music-deezer`."""

    module = provider("music-deezer")

    def answer(self, request: urllib.request.Request) -> str:
        link = "https://www.deezer.com/x/1"
        album = {"title": "Disque", "cover_medium": "https://cdn.example/1"}
        track = {"id": 9, "title": "Titre", "artist": {"name": "Une"}, "album": album}
        answers: dict[str, Any] = {
            "/user/123": {"id": 123},
            "/user/123/charts/tracks": {"data": [track]},
            "/user/123/artists": {"data": [{"name": "Une", "link": link, "picture_medium": "https://cdn.example/2"}]},
            "/user/123/playlists": {"data": [{"title": "Liste", "nb_tracks": 7, "link": link}]},
        }
        return json.dumps(answers[asked(request)[0]])

    def test_the_profile_is_a_number_or_an_address(self) -> None:
        self.web(self.answer)
        for profile in (
            "123",
            " https://www.deezer.com/fr/profile/123?utm=1 ",
            "https://www.deezer.com/profile/123/loved",
        ):
            with self.subTest(profile=profile):
                data = self.module.collect(context(profile=profile))
                self.assertEqual((data.top[0].title, data.top[0].album), ("Titre", "Disque"))
                self.assertEqual((data.artists[0].name, data.playlists[0].tracks), ("Une", 7))
                self.assertEqual(data.top[0].link, "https://www.deezer.com/track/9")
                images = (data.top[0].image, data.artists[0].image, data.playlists[0].image)
                self.assertEqual(images, ("https://cdn.example/1", "https://cdn.example/2", ""))
        self.assertIn("1\u00a0playlist visible", self.module.test(context(profile="123")))
        for wrong in ("", "alice", "https://www.deezer.com/playlist/12"):
            with self.subTest(profile=wrong), self.assertRaisesRegex(ProviderError, "deezer.com/profile/123"):
                self.module.collect(context(profile=wrong))

    def test_an_error_inside_a_success_is_read(self) -> None:
        for code, text in ((800, "ne connaît pas"), (200, "privé"), (4, "trop de demandes"), (999, "boom")):
            self.web(lambda _, code=code: json.dumps({"error": {"type": "X", "message": "boom", "code": code}}))
            with self.subTest(code=code), self.assertRaisesRegex(ProviderError, text):
                self.module.collect(context(profile="123"))


class Lastfm(KitTest):
    """`music-lastfm`."""

    module = provider("music-lastfm")
    settings = {"user": "alice", "api_key": "k", "period": "7day"}
    covers = [{"size": "small", "#text": "https://cdn.example/s"}, {"size": "large", "#text": "https://cdn.example/l"}]
    play = {
        "name": "Titre",
        "artist": {"#text": "Une"},
        "album": {"#text": ""},
        "url": "https://www.last.fm/1",
        "image": covers,
    }

    def answer(self, request: urllib.request.Request) -> str:
        query = asked(request)[1]
        self.assertEqual((query["user"], query["api_key"], query["format"]), ("alice", "k", "json"))
        method = query["method"].lower()
        if method == "user.getrecenttracks":
            star = [{"size": "large", "#text": "https://cdn.example/2a96cbd8b46e442fc41c2b86b821562f.png"}]
            now = {**self.play, "@attr": {"nowplaying": "true"}, "image": star}
            plays = [now, {**self.play, "date": {"uts": str(NOON)}}]
            return json.dumps({"recenttracks": {"track": plays}})
        self.assertEqual(query["period"], "7day")
        favourite = {"name": "Préféré", "url": "https://www.last.fm/2", "artist": {"name": "Une"}}
        if method == "user.gettoptracks":
            return json.dumps({"toptracks": {"track": favourite}})  # one alone comes without its list
        return json.dumps({"topartists": {"artist": [favourite]}})

    def test_everything_is_read(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(**self.settings))
        assert data.playing is not None
        self.assertEqual((data.playing.title, len(data.recent), data.recent[0].played), ("Titre", 1, NOON_HERE))
        self.assertEqual((data.top[0].artist, data.artists[0].name), ("Une", "Préféré"))
        self.assertEqual((data.playing.image, data.recent[0].image), ("", "https://cdn.example/l"))
        self.assertEqual(self.module.test(context(**self.settings)), "Last.fm répond : 1\u00a0écoute récente.")

    def test_a_refusal_is_explained(self) -> None:
        cases = ((403, 10, "refuse cette clé"), (404, 6, "ne connaît pas"), (403, 17, "confidentialité"))
        for status, code, text in cases:
            self.web(lambda _, status=status, code=code: (status, json.dumps({"error": code, "message": "x"})))
            with self.subTest(code=code), self.assertRaisesRegex(ProviderError, text) as caught:
                self.module.collect(context(**self.settings))
            self.assertNotIn("api_key", str(caught.exception))
        self.web(lambda _: (500, "<html>"))
        with self.assertRaisesRegex(ProviderError, "erreur 500"):
            self.module.collect(context(**self.settings))


class ListenBrainz(KitTest):
    """`music-listenbrainz`."""

    module = provider("music-listenbrainz")
    facts = {
        "track_name": "Titre",
        "artist_name": "Une",
        "release_name": None,
        "mbid_mapping": {"caa_id": 7, "caa_release_mbid": "ab-cd"},
    }

    def answer(self, request: urllib.request.Request) -> str:
        path, query = asked(request)
        listen = {"listened_at": NOON, "track_metadata": self.facts}
        playlist = {"title": "Liste", "identifier": "https://listenbrainz.org/playlist/1", "track": []}
        answers: dict[str, Any] = {
            "/1/user/alice%20b/listens": {"payload": {"listens": [listen]}},
            "/1/user/alice%20b/playing-now": {"payload": {"listens": []}},
            "/1/user/alice%20b/playlists": {"playlists": [{"playlist": playlist}]},
            "/1/stats/user/alice%20b/artists": {"payload": {"artists": [{"artist_name": "Une"}]}},
        }
        if path.startswith("/1/stats"):
            self.assertEqual(query["range"], "month")
        return json.dumps(answers[path]) if path in answers else ""  # no statistics of the tracks yet

    def test_everything_is_read(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(user="alice b"))
        self.assertEqual((data.playing, data.top, data.recent[0].played), (None, [], NOON_HERE))
        self.assertEqual((data.artists[0].name, data.playlists[0].tracks), ("Une", None))
        self.assertEqual(data.playlists[0].link, "https://listenbrainz.org/playlist/1")
        self.assertEqual(data.recent[0].image, "https://coverartarchive.org/release/ab-cd/7-250.jpg")

    def test_an_unknown_user_is_named(self) -> None:
        self.web(lambda _: (404, "{}"))
        with self.assertRaisesRegex(ProviderError, "ne connaît pas « nobody »"):
            self.module.test(context(user="nobody"))
        with self.assertRaisesRegex(ProviderError, "il manque"):
            self.module.test(context())


class Subsonic(KitTest):
    """`music-subsonic`."""

    module = provider("music-subsonic")
    settings = {"url": "https://music.example.org/", "user": "Alice", "password": "sésame"}

    def answer(self, request: urllib.request.Request) -> str:
        path, query = asked(request)
        album = {"name": "Disque", "artist": "Une", "playCount": 3, "played": "2026-12-24T11:00:00.12Z"}
        entries = [{"title": "Autre", "username": "bob"}, {"title": "Titre", "artist": "Une", "username": "alice"}]
        answers: dict[str, Any] = {
            "/rest/getAlbumList2": {"albumList2": {"album": [album, {"name": "Jamais joué"}]}},
            "/rest/getNowPlaying": {"nowPlaying": {"entry": entries}},
            "/rest/getPlaylists": {"playlists": {"playlist": [{"name": "Liste", "songCount": 5}]}},
        }
        self.assertNotIn("sésame", urllib.parse.unquote(request.full_url))
        self.assertEqual(len(query["t"]), 32)
        return json.dumps({"subsonic-response": {"status": "ok", **answers[path]}})

    def test_everything_is_read_and_only_what_this_person_plays(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(**self.settings))
        assert data.playing is not None
        self.assertEqual((data.playing.title, len(data.recent), len(data.top)), ("Titre", 1, 1))
        self.assertEqual((data.recent[0].played, data.recent[0].source), (NOON_HERE, "music.example.org"))
        self.assertEqual(data.playlists[0].tracks, 5)

    def test_what_a_chore_asks(self) -> None:
        song = {"id": "s1", "title": "Titre", "artist": "Une", "year": 1994, "starred": "2026-01-02T10:00:00Z"}
        lists = [{"name": "Rock", "id": "p1", "owner": "alice"}, {"name": "À Bob", "id": "p2", "owner": "bob"}]
        answers: dict[str, Any] = {
            "/rest/getStarred2": {
                "starred2": {"song": [{**song, "genres": [{"name": "Rock"}]}, {**song, "genre": "Jazz"}]}
            },
            "/rest/getPlaylists": {"playlists": {"playlist": lists}},
            "/rest/getPlaylist": {"playlist": {"entry": [{"id": "s1"}]}},
            "/rest/createPlaylist": {"playlist": {"id": "p9"}},
            "/rest/updatePlaylist": {},
        }
        web = self.web(lambda r: json.dumps({"subsonic-response": {"status": "ok", **answers[asked(r)[0]]}}))
        access = context(**self.settings)
        self.assertEqual([item.genres for item in self.module.liked(access)], [("Rock",), ("Jazz",)])
        self.assertEqual(self.module.own_playlists(access), {"Rock": "p1"})
        self.assertEqual(self.module.songs_of(access, "p1"), ["s1"])
        self.assertEqual(self.module.make_playlist(access, "Rock", "Par toi"), "p9")
        self.assertEqual(asked(web.requests[-1])[1]["public"], "false")
        self.module.fill_playlist(access, "p9", ["s1", "s2"])
        sent = urllib.parse.parse_qs(urllib.parse.urlsplit(web.requests[-1].full_url).query)
        self.assertEqual((sent["playlistId"], sent["songIdToAdd"]), (["p9"], ["s1", "s2"]))

    def test_a_refusal_is_explained(self) -> None:
        for error, text in (
            ({"code": 40, "message": "Wrong"}, "mot de passe"),
            ({"code": 0, "message": "Oups"}, "Oups"),
        ):
            self.web(lambda _, e=error: json.dumps({"subsonic-response": {"status": "failed", "error": e}}))
            with self.subTest(text=text), self.assertRaisesRegex(ProviderError, text):
                self.module.test(context(**self.settings))
        self.web(lambda _: "{}")
        with self.assertRaisesRegex(ProviderError, "ne parle pas Subsonic"):
            self.module.test(context(**self.settings))


if __name__ == "__main__":
    unittest.main()
