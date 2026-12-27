"""What a Spotify account plays, through the application the person created there.

Spotify's terms forbid keeping its content and giving it to an AI: the manifest says so, and the core applies it.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send, send_json, web_link, with_query
from kit.shapes import Artist, MusicData, Playlist, Song, Track
from kit.wording import counted

API = "https://api.spotify.com/v1"
SOURCE = "Spotify"
RECENT, FAVOURITES, PLAYLISTS = 30, 10, 50
LIKED_PAGE, SONGS_PAGE, SONGS_ADDED = 50, 100, 100  # the most one request may carry
REMOTE = re.compile(r"/me/(player|tracks)([/?].*)?")  # what plays and where, and the titles that are liked
COVER_PIXELS = 160  # enough for a line of the page, on a phone too


def _get(context: Context, path: str, **query: object) -> dict[str, Any]:
    """One answer of the API; an empty one means that there is nothing, as when no music plays."""
    return _asked(context, Request(with_query(f"{API}/{path}", **query) if query else f"{API}/{path}"))


def _post(context: Context, path: str, content: dict[str, Any]) -> dict[str, Any]:
    return _asked(context, Request(f"{API}/{path}", method="POST", body=json.dumps(content).encode()))


def _asked(context: Context, request: Request) -> dict[str, Any]:
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {"Authorization": f"Bearer {context.access_token()}", "Content-Type": "application/json"}
    try:
        answer: dict[str, Any] = send_json(replace(request, headers=headers), may_be_empty=True)
    except HttpFailure as error:
        if error.status == 403:
            raise ProviderError(
                "Spotify refuse ce compte : ajoute-le dans « User Management », "
                "et vérifie que le compte de l'application est Premium"
            ) from error
        raise
    return answer


def _link(item: dict[str, Any]) -> str:
    return web_link((item.get("external_urls") or {}).get("spotify"))


def _image(item: dict[str, Any]) -> str:
    """The smallest picture that stays sharp. Spotify gives several sizes, or one without its size."""
    pictures = item.get("images") or []
    enough = [picture for picture in pictures if (picture.get("width") or 0) >= COVER_PIXELS]
    chosen: dict[str, Any] = min(enough, key=lambda picture: picture["width"]) if enough else next(iter(pictures), {})
    return web_link(chosen.get("url"))


def _track(item: dict[str, Any], played: str = "") -> Track:
    album = item.get("album") or {}
    return Track(
        title=item["name"],
        artist=", ".join(artist["name"] for artist in item.get("artists", [])),
        album=album.get("name", ""),
        played=played,
        link=_link(item),
        source=SOURCE,
        image=_image(album),
    )


def _playing(context: Context) -> Track | None:
    answer = _get(context, "me/player/currently-playing")
    item = answer.get("item")
    return _track(item, context.now.isoformat()) if item and answer.get("is_playing") else None


def _recent(context: Context) -> list[Track]:
    def moment(text: str) -> str:
        return datetime.fromisoformat(text).astimezone(context.timezone).isoformat(timespec="seconds")

    plays = _get(context, "me/player/recently-played", limit=RECENT).get("items", [])
    return [_track(play["track"], moment(play["played_at"])) for play in plays]


def _playlists(context: Context) -> list[Playlist]:
    # Spotify leaves a hole (null) in the list for a playlist that is no longer available.
    items = [item for item in _get(context, "me/playlists", limit=PLAYLISTS).get("items", []) if item]
    return [
        Playlist(item["name"], (item.get("items") or {}).get("total"), _link(item), SOURCE, _image(item))
        for item in items
    ]


def collect(context: Context) -> MusicData:
    """What is on, what was played, the favourites of the period and the playlists."""
    period = {"time_range": context.text("period") or "short_term", "limit": FAVOURITES}
    artists = _get(context, "me/top/artists", **period).get("items", [])
    return MusicData(
        playing=_playing(context),
        recent=_recent(context),
        top=[_track(item) for item in _get(context, "me/top/tracks", **period).get("items", [])],
        artists=[Artist(item["name"], _link(item), SOURCE, _image(item)) for item in artists],
        playlists=_playlists(context),
    )


def remote(context: Context, method: str, path: str, body: bytes) -> bytes:
    """Pass on what the remote control of the page asks of the player: what plays, on which device, pause, next…"""
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    if not REMOTE.fullmatch(path):
        raise ProviderError("la télécommande ne demande pas cela")
    headers = {"Authorization": f"Bearer {context.access_token()}", "Content-Type": "application/json"}
    return send(Request(API + path, method=method, headers=headers, body=body or None))


def _pages(context: Context, path: str, size: int) -> Iterator[dict[str, Any]]:
    """Every item of a list, page after page."""
    offset, total = 0, 1
    while offset < total:
        page = _get(context, path, limit=size, offset=offset)
        yield from (item for item in page.get("items", []) if item)
        offset, total = offset + size, page.get("total", 0)


def liked(context: Context) -> list[Song]:
    """All the titles the person likes, the last one first."""
    found = ((item["added_at"], item["track"]) for item in _pages(context, "me/tracks", LIKED_PAGE) if item["track"])
    return [
        Song(
            id=track["uri"],
            title=track["name"],
            artist=next((artist["name"] for artist in track.get("artists", [])), ""),
            liked=moment,
            released=(track.get("album") or {}).get("release_date") or "",
        )
        for moment, track in found
    ]


def own_playlists(context: Context) -> dict[str, str]:
    """The playlists the person made, by name; those they only follow cannot be changed."""
    me = _get(context, "me")["id"]
    items = _pages(context, "me/playlists", PLAYLISTS)
    return {item["name"]: item["id"] for item in items if (item.get("owner") or {}).get("id") == me}


def songs_of(context: Context, playlist: str) -> list[str]:
    """What a playlist holds."""
    items = _pages(context, f"playlists/{playlist}/items", SONGS_PAGE)
    return [item["item"]["uri"] for item in items if item.get("item")]


def make_playlist(context: Context, name: str, about: str) -> str:
    """Create a private playlist; returns its id."""
    return str(_post(context, "me/playlists", {"name": name, "description": about, "public": False})["id"])


def fill_playlist(context: Context, playlist: str, songs: list[str]) -> None:
    """Add titles at the end of a playlist."""
    for start in range(0, len(songs), SONGS_ADDED):
        _post(context, f"playlists/{playlist}/items", {"uris": songs[start : start + SONGS_ADDED]})


def test(context: Context) -> str:
    """Count what is readable, without naming it."""
    plays = counted(len(_recent(context)), "écoute récente", "écoutes récentes")
    return f"Spotify répond : {plays}, {counted(len(_playlists(context)), 'playlist', 'playlists')}."
