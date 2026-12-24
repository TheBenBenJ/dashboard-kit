"""What ListenBrainz recorded: the open counterpart of Last.fm. The name of a user is enough, the plays are public."""

import urllib.parse
from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.shapes import Artist, MusicData, Playlist, Track

API = "https://api.listenbrainz.org/1"
SITE = "https://listenbrainz.org"
SOURCE = "ListenBrainz"
RECENT, FAVOURITES, PLAYLISTS = 30, 10, 25


def _get(context: Context, path: str, **query: object) -> dict[str, Any]:
    """One answer; an empty one means that the statistics are not computed yet."""
    user = context.text("user")
    if not user:
        raise ProviderError("il manque ton nom d'utilisateur ListenBrainz")
    url = f"{API}/{path.format(user=urllib.parse.quote(user, safe=''))}"
    try:
        request = Request(with_query(url, **query) if query else url)
        answer: dict[str, Any] = send_json(request, may_be_empty=True)
    except HttpFailure as error:
        if error.status == 404:
            raise ProviderError(f"ListenBrainz ne connaît pas « {user} »") from error
        raise
    return answer


def _track(listen: dict[str, Any], played: str) -> Track:
    facts = listen["track_metadata"]
    return Track(facts["track_name"], facts["artist_name"], facts.get("release_name") or "", played, source=SOURCE)


def _recent(context: Context) -> list[Track]:
    listens = _get(context, "user/{user}/listens", count=RECENT)["payload"]["listens"]
    return [_track(item, datetime.fromtimestamp(item["listened_at"], context.timezone).isoformat()) for item in listens]


def _playing(context: Context) -> Track | None:
    listens = _get(context, "user/{user}/playing-now")["payload"]["listens"]
    return _track(listens[0], context.now.isoformat()) if listens else None


def _playlists(context: Context) -> list[Playlist]:
    found = [item["playlist"] for item in _get(context, "user/{user}/playlists", count=PLAYLISTS)["playlists"]]
    # The identifier is the address of the playlist; the list comes without its tracks, so without their number.
    return [
        Playlist(item["title"], link=item["identifier"] if item["identifier"].startswith(SITE) else "", source=SOURCE)
        for item in found
    ]


def _favourites(context: Context, kind: str) -> list[dict[str, Any]]:
    period = context.text("period") or "month"
    answer = _get(context, f"stats/user/{{user}}/{kind}", count=FAVOURITES, range=period)
    found: list[dict[str, Any]] = answer.get("payload", {}).get(kind, [])
    return found


def collect(context: Context) -> MusicData:
    """What is on, what was played, the favourites of the period and the public playlists."""
    return MusicData(
        playing=_playing(context),
        recent=_recent(context),
        top=[
            Track(item["track_name"], item["artist_name"], item.get("release_name") or "", source=SOURCE)
            for item in _favourites(context, "recordings")
        ],
        artists=[Artist(item["artist_name"], source=SOURCE) for item in _favourites(context, "artists")],
        playlists=_playlists(context),
    )


def test(context: Context) -> str:
    """Count the last plays."""
    count = len(_recent(context))
    return (
        f"ListenBrainz répond : {count} écoutes récentes."
        if count
        else "ListenBrainz répond, sans aucune écoute enregistrée."
    )
