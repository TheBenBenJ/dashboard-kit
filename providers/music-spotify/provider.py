"""What a Spotify account plays, through the application the person created there.

Spotify's terms forbid keeping its content and giving it to an AI: the manifest says so, and the core applies it.
"""

from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, web_link, with_query
from kit.shapes import Artist, MusicData, Playlist, Track

API = "https://api.spotify.com/v1"
SOURCE = "Spotify"
RECENT, FAVOURITES, PLAYLISTS = 30, 10, 50


def _get(context: Context, path: str, **query: object) -> dict[str, Any]:
    """One answer of the API; an empty one means that there is nothing, as when no music plays."""
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    url = with_query(f"{API}/{path}", **query) if query else f"{API}/{path}"
    try:
        request = Request(url, headers={"Authorization": f"Bearer {context.access_token()}"})
        answer: dict[str, Any] = send_json(request, may_be_empty=True)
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


def _track(item: dict[str, Any], played: str = "") -> Track:
    return Track(
        title=item["name"],
        artist=", ".join(artist["name"] for artist in item.get("artists", [])),
        album=(item.get("album") or {}).get("name", ""),
        played=played,
        link=_link(item),
        source=SOURCE,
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
    return [Playlist(item["name"], (item.get("items") or {}).get("total"), _link(item), SOURCE) for item in items]


def collect(context: Context) -> MusicData:
    """What is on, what was played, the favourites of the period and the playlists."""
    period = {"time_range": context.text("period") or "short_term", "limit": FAVOURITES}
    artists = _get(context, "me/top/artists", **period).get("items", [])
    return MusicData(
        playing=_playing(context),
        recent=_recent(context),
        top=[_track(item) for item in _get(context, "me/top/tracks", **period).get("items", [])],
        artists=[Artist(item["name"], _link(item), SOURCE) for item in artists],
        playlists=_playlists(context),
    )


def test(context: Context) -> str:
    """Count what is readable, without naming it."""
    return f"Spotify répond : {len(_recent(context))} écoutes récentes et {len(_playlists(context))} playlists."
