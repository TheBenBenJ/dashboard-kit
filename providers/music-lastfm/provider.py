"""What Last.fm recorded, whatever the service that plays: Spotify, Deezer, a phone, a player at home."""

import json
from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, web_link, with_query
from kit.shapes import Artist, MusicData, Track
from kit.wording import counted

API = "https://ws.audioscrobbler.com/2.0/"
SOURCE = "Last.fm"
UNKNOWN_USER, WRONG_KEY, PRIVATE_USER = 6, 10, 17
ERRORS = {
    UNKNOWN_USER: "Last.fm ne connaît pas ce nom d'utilisateur",
    WRONG_KEY: "Last.fm refuse cette clé",
    PRIVATE_USER: "tes écoutes sont masquées dans les réglages de confidentialité de Last.fm",
}
RECENT, FAVOURITES = 30, 10
COVER_SIZE = "large"
NO_COVER = "2a96cbd8b46e442fc41c2b86b821562f"  # the star Last.fm sends for every artist and unknown album


def _failure(body: str) -> str:
    """What Last.fm says of a refusal, empty when it says nothing known."""
    try:
        return ERRORS.get(json.loads(body)["error"], "")
    except (ValueError, KeyError, TypeError):
        return ""


def _get(context: Context, method: str, **query: object) -> dict[str, Any]:
    asked = {"user": context.text("user"), "api_key": context.text("api_key"), "format": "json"}
    try:
        answer: dict[str, Any] = send_json(Request(with_query(API, method=method, **asked, **query)))
    except HttpFailure as error:
        if reason := _failure(error.body):
            raise ProviderError(reason) from error
        raise
    if "error" in answer:
        raise ProviderError(ERRORS.get(answer["error"], "Last.fm refuse la demande"))
    return answer


def _listed(value: Any) -> list[dict[str, Any]]:
    """Last.fm sends one item alone instead of a list of one."""
    return value if isinstance(value, list) else [value] if value else []


def _image(item: dict[str, Any]) -> str:
    address = next((image.get("#text") for image in item.get("image") or [] if image.get("size") == COVER_SIZE), "")
    return "" if NO_COVER in (address or "") else web_link(address)


def _plays(context: Context) -> tuple[Track | None, list[Track]]:
    """What is on, and what was played."""
    playing, recent = None, []
    for item in _listed(_get(context, "user.getRecentTracks", limit=RECENT)["recenttracks"].get("track")):
        is_on = item.get("@attr", {}).get("nowplaying") == "true"
        if not is_on and "date" not in item:
            continue
        moment = context.now if is_on else datetime.fromtimestamp(int(item["date"]["uts"]), context.timezone)
        track = Track(
            title=item["name"],
            artist=item["artist"]["#text"],
            album=item["album"]["#text"],
            played=moment.isoformat(),
            link=web_link(item["url"]),
            source=SOURCE,
            image=_image(item),
        )
        if is_on:
            playing = track
        else:
            recent.append(track)
    return playing, recent


def collect(context: Context) -> MusicData:
    """What is on, what was played, and the favourites of the period."""
    period = {"period": context.text("period") or "1month", "limit": FAVOURITES}
    playing, recent = _plays(context)
    tracks = _listed(_get(context, "user.getTopTracks", **period)["toptracks"].get("track"))
    artists = _listed(_get(context, "user.getTopArtists", **period)["topartists"].get("artist"))
    return MusicData(
        playing=playing,
        recent=recent,
        top=[Track(item["name"], item["artist"]["name"], link=web_link(item["url"]), source=SOURCE) for item in tracks],
        artists=[Artist(item["name"], web_link(item["url"]), SOURCE) for item in artists],
    )


def test(context: Context) -> str:
    """Count the last plays."""
    count = len(_plays(context)[1])
    plays = counted(count, "écoute récente", "écoutes récentes")
    return f"Last.fm répond : {plays}." if count else "Last.fm répond, sans aucune écoute enregistrée."
