"""What ListenBrainz recorded: the open counterpart of Last.fm. The name of a user is enough, the plays are public."""

import urllib.parse
from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.shapes import Artist, MusicData, Playlist, Track
from kit.wording import counted

API = "https://api.listenbrainz.org/1"
SITE = "https://listenbrainz.org"
SOURCE = "ListenBrainz"
COVERS = "https://coverartarchive.org/release"
COVER_PIXELS = 250  # the smallest the archive makes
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


def _cover(found: dict[str, Any]) -> str:
    """The cover in the open archive ListenBrainz relies on, when it knows the record."""
    release, ident = found.get("caa_release_mbid"), found.get("caa_id")
    return f"{COVERS}/{release}/{ident}-{COVER_PIXELS}.jpg" if release and ident else ""


def _track(facts: dict[str, Any], played: str = "") -> Track:
    return Track(
        title=facts["track_name"],
        artist=facts["artist_name"],
        album=facts.get("release_name") or "",
        played=played,
        source=SOURCE,
        image=_cover(facts.get("mbid_mapping") or facts),
    )


def _recent(context: Context) -> list[Track]:
    listens = _get(context, "user/{user}/listens", count=RECENT)["payload"]["listens"]
    return [
        _track(item["track_metadata"], datetime.fromtimestamp(item["listened_at"], context.timezone).isoformat())
        for item in listens
    ]


def _playing(context: Context) -> Track | None:
    listens = _get(context, "user/{user}/playing-now")["payload"]["listens"]
    return _track(listens[0]["track_metadata"], context.now.isoformat()) if listens else None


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
        top=[_track(item) for item in _favourites(context, "recordings")],
        artists=[Artist(item["artist_name"], source=SOURCE) for item in _favourites(context, "artists")],
        playlists=_playlists(context),
    )


def test(context: Context) -> str:
    """Count the last plays."""
    count = len(_recent(context))
    plays = counted(count, "écoute récente", "écoutes récentes")
    return f"ListenBrainz répond : {plays}." if count else "ListenBrainz répond, sans aucune écoute enregistrée."
