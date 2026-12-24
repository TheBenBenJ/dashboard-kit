"""The favourites and the playlists of a public Deezer profile.

Deezer's terms forbid keeping its data and giving them to an AI: the manifest says so, and the core applies it.
"""

import re
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import Request, send_json, web_link, with_query
from kit.shapes import Artist, MusicData, Playlist, Track
from kit.wording import counted

API = "https://api.deezer.com/user"
SITE = "https://www.deezer.com"
SOURCE = "Deezer"
PROFILE = re.compile(r"(?:^|/profile/)(\d+)(?:$|[/?#])")
PRIVATE_PROFILE, TOO_MANY, UNKNOWN_PROFILE = 200, 4, 800
ERRORS = {
    PRIVATE_PROFILE: "ce profil est privé : rends-le public dans les préférences de partage de Deezer",
    TOO_MANY: "Deezer reçoit trop de demandes, réessaie plus tard",
    UNKNOWN_PROFILE: "Deezer ne connaît pas ce profil",
}
FAVOURITES, PLAYLISTS = 10, 50


def _get(context: Context, path: str = "", **query: object) -> dict[str, Any]:
    """One answer of the API, which announces its errors inside a success."""
    found = PROFILE.search(context.text("profile"))
    if not found:
        raise ProviderError("le profil est une adresse comme https://www.deezer.com/profile/123, ou son numéro")
    url = f"{API}/{found[1]}{path}"
    answer: dict[str, Any] = send_json(Request(with_query(url, **query) if query else url))
    if error := answer.get("error"):
        raise ProviderError(ERRORS.get(error.get("code"), f"Deezer répond : {error.get('message', 'erreur')}"))
    return answer


def _track(item: dict[str, Any]) -> Track:
    album = item.get("album") or {}
    return Track(
        title=item["title"],
        artist=item["artist"]["name"],
        album=album.get("title", ""),
        link=f"{SITE}/track/{item['id']}",  # the charts give no address
        source=SOURCE,
        image=web_link(album.get("cover_medium")),
    )


def _portrait(item: dict[str, Any]) -> str:
    """The picture of an artist or of a playlist."""
    return web_link(item.get("picture_medium"))


def _playlists(context: Context) -> list[Playlist]:
    items = _get(context, "/playlists", limit=PLAYLISTS).get("data", [])
    return [
        Playlist(item["title"], item.get("nb_tracks"), web_link(item.get("link")), SOURCE, _portrait(item))
        for item in items
    ]


def collect(context: Context) -> MusicData:
    """The most played tracks, the favourite artists and the playlists; Deezer gives no history without an account."""
    artists = _get(context, "/artists", limit=FAVOURITES).get("data", [])
    return MusicData(
        top=[_track(item) for item in _get(context, "/charts/tracks", limit=FAVOURITES).get("data", [])],
        artists=[Artist(item["name"], web_link(item.get("link")), SOURCE, _portrait(item)) for item in artists],
        playlists=_playlists(context),
    )


def test(context: Context) -> str:
    """Check that the profile exists, and count what it shows."""
    _get(context)
    data = collect(context)
    playlists = counted(len(data.playlists), "playlist visible", "playlists visibles")
    return f"Profil trouvé : {playlists}, {counted(len(data.artists), 'artiste favori', 'artistes favoris')}."
