"""A music server at home that speaks the Subsonic language: Navidrome, Gonic, Airsonic…

The server keeps the plays by album, so an album stands where the other services give a track.
"""

import hashlib
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from kit.contract import Context, Lead, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.shapes import MusicData, Playlist, Track
from kit.wording import counted

PROTOCOL, CLIENT = "1.16.1", "dashboard-kit"
WRONG_PASSWORD, FORBIDDEN = 40, 50
ERRORS = {
    WRONG_PASSWORD: "le nom d'utilisateur ou le mot de passe n'est pas bon",
    FORBIDDEN: "ce compte n'a pas le droit de lire ces données",
}
RECENT, FAVOURITES = 20, 10
USUAL_ADDRESS, SEARCH_SECONDS = "http://localhost:4533", 1  # Navidrome's


def _get(context: Context, method: str, **query: object) -> dict[str, Any]:
    """One answer of the server. The password never travels: only its print with a salt used once."""
    salt = secrets.token_hex(8)
    signed = {
        "u": context.text("user"),
        "t": hashlib.md5(f"{context.settings.get('password') or ''}{salt}".encode(), usedforsecurity=False).hexdigest(),
        "s": salt,
        "v": PROTOCOL,
        "c": CLIENT,
        "f": "json",
    }
    url = f"{context.text('url').rstrip('/')}/rest/{method}"
    answer: dict[str, Any] = send_json(Request(with_query(url, **signed, **query))).get("subsonic-response", {})
    if answer.get("status") != "ok":
        error = answer.get("error", {})
        raise ProviderError(ERRORS.get(error.get("code"), error.get("message") or "ce serveur ne parle pas Subsonic"))
    return answer


def _albums(context: Context, order: str, size: int) -> list[Track]:
    def moment(text: str) -> str:
        return datetime.fromisoformat(text).astimezone(context.timezone).isoformat(timespec="seconds")

    source = context.text("url").split("://")[-1].split("/")[0]
    return [
        Track(
            item["name"],
            item.get("artist", ""),
            played=moment(item["played"]) if item.get("played") else "",
            source=source,
        )
        for item in _get(context, "getAlbumList2", type=order, size=size).get("albumList2", {}).get("album", [])
        if item.get("playCount")
    ]


def _playing(context: Context) -> Track | None:
    """What this person listens to: the server also tells what the others of the house do."""
    entries = _get(context, "getNowPlaying").get("nowPlaying", {}).get("entry", [])
    user = context.text("user").lower()
    mine = next((item for item in entries if item.get("username", "").lower() == user), None)
    if mine is None:
        return None
    return Track(mine["title"], mine.get("artist", ""), mine.get("album", ""), context.now.isoformat())


def _playlists(context: Context) -> list[Playlist]:
    items = _get(context, "getPlaylists").get("playlists", {}).get("playlist", [])
    return [Playlist(item["name"], item.get("songCount")) for item in items]


def collect(context: Context) -> MusicData:
    """What is on, the last albums played, the most played ones and the playlists."""
    return MusicData(
        playing=_playing(context),
        recent=[track for track in _albums(context, "recent", RECENT) if track.played],
        top=_albums(context, "frequent", FAVOURITES),
        playlists=_playlists(context),
    )


def search(_home: Path) -> list[Lead]:
    """A server that answers on this machine, at the usual address."""
    asked = with_query(f"{USUAL_ADDRESS}/rest/ping", v=PROTOCOL, c=CLIENT, f="json")
    try:
        answer = send_json(Request(asked, timeout=SEARCH_SECONDS))
    except HttpFailure:
        return []
    is_there = isinstance(answer, dict) and "subsonic-response" in answer
    return [Lead({"url": USUAL_ADDRESS}, "serveur de cette machine")] if is_there else []


def test(context: Context) -> str:
    """Count what the server knows."""
    return f"Le serveur répond : {counted(len(_playlists(context)), 'playlist', 'playlists')}."
