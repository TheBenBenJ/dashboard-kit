#!/usr/bin/env python3
"""The Music section, a Spotify remote control: reads what spotify-sorter writes and acts on Spotify when asked.

Nothing here sorts by itself: sorting is the spotify-sorter routine (server, every hour). This module only offers
  library_state()        what the page shows: playlists by tier (genre, Best, Fresh), suggestions, routine state
  now_playing(devices)   what plays now and on which device (Spotify Connect); the device list when asked
  remote_command(action, body)  play a playlist or a track, pause, resume, next, previous, seek, switch device, open
                         Spotify on the Apple TV then play there (core/music_apple_tv.py)
  add_track(playlist, uri)      a suggested track enters a playlist (one click), then leaves the suggestions
  like_track(id)         like a track
  dismiss_suggestion(playlist, uri)  a dismissed suggestion never comes back
  choose_genre(id, uri, genre)  "To check": the owner decides a track's genre; it changes genre playlist at once and
                         the choice (genre-corrections.json) overrules the model's opinions for good, the model gets
                         it as an example

No player in the browser: the Web Playback SDK needs an HTTPS page and the Dashboard is served over HTTP (Tailscale).
The page drives the owner's devices (Mac, Chromecast, iPhone) through the Spotify API; the token stays here, the browser
never sees it.

Where: DASHBOARD_SPOTIFY (spotify-sorter's data folder, server: data/spotify-sorting), DASHBOARD_SPOTIFY_SECRETS
(client id and refresh token, mode-600 files; Mac: the "dashboard" Keychain service). Tokens are renewed the way
spotify-sorter does it (PKCE, no client secret).

The keys of the dicts returned to the page and the command words of the routes (`lire`, `pause`, `suivant`...) are the
page's French wire contract: they are never renamed here.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any

from core import around, music_apple_tv
from core.logging_setup import cli_emit
from core.owner import owner

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.environ.get("DASHBOARD_SPOTIFY") or Path.home() / ".local/share/spotify-sorter/data")
SECRETS_DIR = Path(os.environ.get("DASHBOARD_SPOTIFY_SECRETS") or Path.home() / ".config/spotify-sorter")
API_URL = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_AROUND = "/spotify"  # the program around this one relays there what is asked of Spotify, with its own token
DEMO_PROGRESS_MS = 71_000  # the demo track: 1 min 11 s into 3 min 34 s
DEMO_DURATION_MS = 214_000
DEMO_VOLUME_PERCENT = 40
PRIVATE_FILE_MODE = 0o600  # owner read/write only: the file holds tokens
KEYCHAIN_SERVICE = "dashboard"
TIER_PREFIXES = ("Best ", "Fresh ")
REQUEST_TIMEOUT_SECONDS = 20
APPLE_TV_TIMEOUT_SECONDS = 60
TOKEN_EXPIRY_MARGIN_SECONDS = 60
MAX_SEEK_MS = 36_000_000  # ten hours
TO_CHECK_LIMIT = 150  # tracks the page lists under "To check"
RATE_LIMITED_STATUS = 429
NOT_FOUND_STATUS = 404  # a player command: no device has Spotify open
RESPONSE_PREVIEW_BYTES = 120
WRITE_METHODS = ("PUT", "POST", "DELETE")
PLAYER_PATH = "/me/player"
RECENT_LIKES = 50  # one page of the API: the covers under the player, and what plays after the chosen one
RECENT_LIKES_TTL_SECONDS = 120  # the page asks again often, Spotify is read once in this time
TRACK_URI_PREFIX = "spotify:track:"
PLAYLIST_URI_PREFIX = "spotify:playlist:"
# Captures: a made-up playback, no command sent to Spotify.
DEMO_MODE = bool(os.environ.get("DASHBOARD_SPOTIFY_DEMO"))
# The genre playlists the sorter fills.
TRACKED_GENRES = {
    "Rap FR",
    "Rap",
    "Electro/Dance",
    "Metal/Rock",
    "Pop/Variété",
    "Afro/Dancehall",
    "Autre",
    "R&B/Soul",
    "Phonk",
}
_TOKEN_CACHE: dict[str, Any] = {"v": None, "exp": 0}
_LIKES_CACHE: dict[str, Any] = {"titres": [], "exp": 0}


def _read_secret(name: str) -> str | None:
    if sys.platform == "darwin":
        result = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name, "-w"],
            capture_output=True,
            text=True,
        )
        return result.stdout.strip() if result.returncode == 0 else None
    secret_path = SECRETS_DIR / name
    if not secret_path.exists():
        return None
    try:
        return secret_path.read_text(encoding="utf-8").strip() or None
    except OSError as error:
        logger.warning("spotify secret read failed (%s): %s", name, error)
        return None


def _write_secret(name: str, value: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(
            ["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", name, "-w", value],
            check=True,
            capture_output=True,
        )
        return
    temporary = SECRETS_DIR / ("." + name)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    with os.fdopen(os.open(temporary, flags, PRIVATE_FILE_MODE), "w", encoding="utf-8") as file:
        file.write(value)
    os.replace(temporary, SECRETS_DIR / name)


def _read_data(name: str, default: Any) -> Any:
    try:
        return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_data(name: str, value: Any) -> None:
    temporary = DATA_DIR / ("." + name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, DATA_DIR / name)


def _decode_json_response(response: Any, raw: bytes, label: str, *, allow_non_json: bool = False) -> Any:
    """Parse a Spotify HTTP reply; empty or whitespace-only bodies mean {}, never a raw JSONDecodeError."""
    status = response.status
    if status == HTTPStatus.NO_CONTENT or not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        content_type = (response.headers.get("Content-Type") or "") if response.headers else ""
        logger.warning(
            "spotify %s returned non-JSON (status=%s, content-type=%s, len=%d, preview=%r)",
            label,
            status,
            content_type,
            len(raw),
            raw[:RESPONSE_PREVIEW_BYTES],
        )
        if allow_non_json and "html" not in content_type.lower() and not raw.lstrip().startswith(b"<"):
            return {}
        raise RuntimeError(f"Réponse Spotify illisible ({status})") from error


def access_token() -> dict[str, Any]:
    """{'jeton', 'expire_dans'}: the access token (one hour), renewed here from the refresh token."""
    if _TOKEN_CACHE["v"] and time.time() < _TOKEN_CACHE["exp"] - TOKEN_EXPIRY_MARGIN_SECONDS:
        return {"jeton": _TOKEN_CACHE["v"], "expire_dans": int(_TOKEN_CACHE["exp"] - time.time())}
    client_id, refresh = _read_secret("spotify_client_id"), _read_secret("spotify_refresh")
    if not (client_id and refresh):
        raise PermissionError("Spotify n'est pas autorisé")
    request = urllib.request.Request(
        TOKEN_URL,
        urllib.parse.urlencode(
            {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client_id}
        ).encode(),
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        token = _decode_json_response(response, response.read(), "POST /api/token")
        if not isinstance(token, dict) or "access_token" not in token or "expires_in" not in token:
            logger.warning("spotify token reply missing fields (status=%s)", response.status)
            raise RuntimeError(f"Réponse Spotify illisible ({response.status})")
    if token.get("refresh_token"):  # renewed by Spotify: spotify-sorter reads the same file
        _write_secret("spotify_refresh", token["refresh_token"])
    _TOKEN_CACHE.update(v=token["access_token"], exp=time.time() + token["expires_in"])
    return {"jeton": _TOKEN_CACHE["v"], "expire_dans": int(token["expires_in"])}


def _door() -> tuple[str, dict[str, str]]:
    """Where Spotify is reached, and with what: this program's own account, or the one plugged in around it."""
    if around.is_around() and not _read_secret("spotify_refresh"):
        return around.URL + SPOTIFY_AROUND, {}
    return API_URL, {"Authorization": "Bearer " + access_token()["jeton"]}


def has_library() -> bool:
    """Whether spotify-sorter fills the playlists by genre, the figures and the suggestions."""
    return (DATA_DIR / "snapshot.json").is_file()


def _call_spotify(method: str, path: str, body: Any = None) -> Any:
    base, authorization = _door()
    request = urllib.request.Request(
        base + path,
        json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={**authorization, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return _decode_json_response(
                response, response.read(), f"{method} {path}", allow_non_json=method in WRITE_METHODS
            )
    except urllib.error.HTTPError as error:
        if error.code == RATE_LIMITED_STATUS:
            raise music_apple_tv.SpotifyPaused("Spotify demande une pause, réessaie plus tard") from error
        if error.code == NOT_FOUND_STATUS and path.startswith(PLAYER_PATH):
            raise RuntimeError("Aucun appareil prêt : ouvre Spotify sur l’un d’eux, puis réessaie") from error
        raise RuntimeError(f"Spotify a refusé ({error.code})") from error


def _demo_playback(with_devices: bool) -> dict[str, Any]:
    state: dict[str, Any] = {
        "actif": True,
        "joue": True,
        "titre": "Titre de démonstration",
        "artistes": "Artiste",
        "image": None,
        "uri": "spotify:track:demo",
        "progres": DEMO_PROGRESS_MS,
        "duree": DEMO_DURATION_MS,
        "appareil": "Chromecast Chambre",
        "appareil_id": "a2",
        "appareil_apple_tv": False,
        "volume": DEMO_VOLUME_PERCENT,
        "contexte": None,
    }
    if with_devices:
        state["appareils"] = [
            {"id": "a1", "nom": "MacBook Pro", "type": "Computer", "actif": False, "apple_tv": False},
            {"id": "a2", "nom": "Chromecast Chambre", "type": "CastVideo", "actif": True, "apple_tv": False},
        ]
    return state


def now_playing(with_devices: bool = False) -> dict[str, Any]:
    """What plays (GET /me/player; 204 with no active device) and, on request, the devices Spotify Connect knows."""
    if DEMO_MODE:
        return _demo_playback(with_devices)
    player = _call_spotify("GET", "/me/player") or {}
    track = player.get("item") or {}
    device = player.get("device") or {}
    state = {
        "actif": bool(track),
        "joue": bool(player.get("is_playing")),
        "titre": track.get("name"),
        "artistes": ", ".join(artist["name"] for artist in track.get("artists", [])),
        "image": _cover_url(track) if track else None,
        "uri": track.get("uri"),
        "progres": player.get("progress_ms") or 0,
        "duree": track.get("duration_ms") or 0,
        "appareil": device.get("name"),
        "appareil_id": device.get("id"),
        "appareil_apple_tv": music_apple_tv.is_apple_tv(device),
        "volume": device.get("volume_percent"),
        "contexte": (player.get("context") or {}).get("uri"),
    }
    if with_devices:
        state["appareils"] = [
            {
                "id": d["id"],
                "nom": d["name"],
                "type": d.get("type"),
                "actif": bool(d.get("is_active")),
                "apple_tv": music_apple_tv.is_apple_tv(d),
            }
            for d in music_apple_tv.list_devices(_call_spotify)
        ]
    return state


@dataclass(slots=True)
class LikedTrack:
    """A recently liked track, ready to play: same wire keys as what plays, so the player paints both alike."""

    uri: str
    title: str
    artists: str
    image: str | None
    duration_ms: int

    @classmethod
    def of(cls, track: dict[str, Any], image: str | None) -> LikedTrack:
        """Read a track of Spotify's API or of the sorter's snapshot: they share these fields."""
        return cls(
            uri=track["uri"],
            title=track["name"],
            artists=", ".join(artist["name"] for artist in track["artists"]),
            image=image,
            duration_ms=track.get("duration_ms") or 0,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the player."""
        return {
            "uri": self.uri,
            "titre": self.title,
            "artistes": self.artists,
            "image": self.image,
            "duree": self.duration_ms,
        }


def _cover_url(track: dict[str, Any]) -> str | None:
    """The medium cover (300 px) of a track of the API, or the only one its album has."""
    images = (track.get("album") or {}).get("images") or [{}]
    return images[-2:][0].get("url")


def _live_likes() -> list[LikedTrack]:
    page = _call_spotify("GET", f"/me/tracks?limit={RECENT_LIKES}")
    tracks = [item["track"] for item in page["items"] if (item.get("track") or {}).get("id")]
    return [LikedTrack.of(track, _cover_url(track)) for track in tracks]


def _snapshot_likes() -> list[LikedTrack]:
    liked = _read_data("snapshot.json", {}).get("liked", [])[:RECENT_LIKES]
    return [LikedTrack.of(track, track.get("pochette")) for track in liked]


def recent_likes() -> dict[str, Any]:
    """The latest liked tracks, newest first: live from Spotify, else as the sorter last read them (every hour)."""
    now = time.time()
    if now < _LIKES_CACHE["exp"]:
        return {"titres": _LIKES_CACHE["titres"]}
    paused = (_read_data("state.json", {}).get("blocked_until") or 0) > now
    try:
        likes = _snapshot_likes() if paused or DEMO_MODE else _live_likes()
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        logger.warning("spotify recent likes unreadable, using the snapshot: %s", error)
        likes = _snapshot_likes()
    _LIKES_CACHE.update(titres=[like.to_dict() for like in likes], exp=now + RECENT_LIKES_TTL_SECONDS)
    return {"titres": _LIKES_CACHE["titres"]}


def _is_clean_id(value: Any) -> bool:
    """A device id: letters and digits, with the dashes and underscores some TVs put in theirs."""
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", str(value or "")))


def _is_track_uri(uri: Any) -> bool:
    return isinstance(uri, str) and uri.startswith(TRACK_URI_PREFIX) and uri.replace(":", "").isalnum()


def _play(body: dict[str, Any], query: str, device: Any) -> None:
    context, uris = body.get("contexte") or "", body.get("uris") or [body.get("uri")]
    if context.startswith(PLAYLIST_URI_PREFIX) and context.replace(":", "").isalnum():
        _call_spotify("PUT", "/me/player/play" + query, {"context_uri": context})
    elif isinstance(uris, list) and len(uris) <= RECENT_LIKES and all(_is_track_uri(uri) for uri in uris):
        _call_spotify("PUT", "/me/player/play" + query, {"uris": uris})
    else:
        raise ValueError("rien à lire")


def _resume(body: dict[str, Any], query: str, device: Any) -> None:
    _call_spotify("PUT", "/me/player/play" + query)


def _seek(body: dict[str, Any], query: str, device: Any) -> None:
    raw_ms = body.get("ms")
    if raw_ms is None:
        raise ValueError("position invalide")
    position_ms = int(raw_ms)
    if not 0 <= position_ms <= MAX_SEEK_MS:
        raise ValueError("position invalide")
    device_part = f"&device_id={urllib.parse.quote(device)}" if query else ""
    _call_spotify("PUT", f"/me/player/seek?position_ms={position_ms}" + device_part)


def _pause(body: dict[str, Any], query: str, device: Any) -> None:
    _call_spotify("PUT", "/me/player/pause")


def _next(body: dict[str, Any], query: str, device: Any) -> None:
    _call_spotify("POST", "/me/player/next")


def _previous(body: dict[str, Any], query: str, device: Any) -> None:
    _call_spotify("POST", "/me/player/previous")


def _open_on_apple_tv(body: dict[str, Any], query: str, device: Any) -> dict[str, Any]:
    """Open Spotify there and return the devices known before, to recognise the one that appears."""
    try:
        devices = music_apple_tv.list_devices(_call_spotify)
    except RuntimeError as error:  # the opening does not depend on this list
        logger.warning("spotify devices unreadable before opening the Apple TV: %s", error)
        devices = []
    reply = {"avant": [d["id"] for d in devices]}
    if any(d.get("is_active") and music_apple_tv.is_apple_tv(d) for d in devices):
        return reply
    # Spotify only lists devices whose app is open: it is opened on the Apple TV (pyatv, the single sudo right of
    # server/homebridge.sh).
    result = subprocess.run(
        ["sudo", "-n", "-u", "homebridge", "/usr/local/bin/atv-spotify"],
        capture_output=True,
        text=True,
        timeout=APPLE_TV_TIMEOUT_SECONDS,
    )
    if result.returncode:
        raise RuntimeError("L’Apple TV ne répond pas, ou Spotify n’y est pas installé")
    return reply


def _play_on_apple_tv(body: dict[str, Any], query: str, device: Any) -> dict[str, Any]:
    """After the opening: play the given titles or playlist there, else move there what plays or is paused."""
    known = body.get("avant")
    has_content = any(body.get(key) for key in ("contexte", "uri", "uris"))

    def start(device_id: str) -> None:
        if has_content:
            _play(body, f"?device_id={urllib.parse.quote(device_id)}", device_id)
        else:
            _call_spotify("PUT", "/me/player", {"device_ids": [device_id], "play": True})

    return {"appareil": music_apple_tv.play(_call_spotify, known if isinstance(known, list) else [], start)}


def _transfer(body: dict[str, Any], query: str, device: Any) -> None:
    if not _is_clean_id(device):
        raise ValueError("appareil inconnu")
    _call_spotify("PUT", "/me/player", {"device_ids": [device], "play": True})


# Command words of the page -> handler(body, device query string, device id).
_COMMANDS: dict[str, Callable[[dict[str, Any], str, Any], dict[str, Any] | None]] = {
    "lire": _play,
    "reprendre": _resume,
    "position": _seek,
    "pause": _pause,
    "suivant": _next,
    "precedent": _previous,
    "apple_tv": _open_on_apple_tv,
    "apple_tv_lire": _play_on_apple_tv,
    "transferer": _transfer,
}


def remote_command(action: str, body: dict[str, Any]) -> dict[str, Any]:
    """Remote control. `lire`: {contexte: 'spotify:playlist:...'} {uri: 'spotify:track:...'} or {uris: [...]}."""
    if DEMO_MODE:
        return {}
    device = body.get("appareil")
    query = f"?device_id={urllib.parse.quote(str(device))}" if _is_clean_id(device) else ""
    handler = _COMMANDS.get(action)
    if handler is None:
        raise ValueError("commande inconnue")
    return handler(body, query, device) or {}


_TRACK_VARIANT_SUFFIX = re.compile(
    r"\s+-\s+(remaster.*|\d{4}\s+remaster.*|radio edit|.*version|.*edit|feat.*|from .*|live.*|single.*|bonus.*|.*mix)$"
)


def _normalize(text: str | None) -> str:
    """Same rule as libkeys.py of spotify-sorter: a track under another id (single, album, remaster) is a known one."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\(.*?\)|\[.*?\]", "", text)
    text = _TRACK_VARIANT_SUFFIX.sub("", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _known_keys(snapshot: dict[str, Any]) -> set[str]:
    """The keys of what the owner already has: liked tracks and own playlists."""
    keys = set()
    owned_tracks = [
        track for playlist in snapshot.get("playlists", []) if playlist.get("owned") for track in playlist["tracks"]
    ]
    for track in snapshot.get("liked", []) + owned_tracks:
        for artist in track["artists"]:
            keys.add(f"{_normalize(artist['name'])}|{_normalize(track['name'])}")
        if track.get("isrc"):
            keys.add("isrc:" + track["isrc"])
    return keys


def _tier_names(genre: str) -> dict[str, str]:
    return {"best": "Best " + genre, "fresh": "Fresh " + genre}


@dataclass(slots=True)
class PlaylistEntry:
    """A playlist of the Music section: name, Spotify id, number of tracks, cover and the tracks suggested for it."""

    name: str
    playlist_id: str
    total: int
    image: Any
    suggestions: list[Any] = field(default_factory=list)

    @classmethod
    def of(cls, playlist: dict[str, Any], suggestions: dict[str, list[Any]]) -> PlaylistEntry:
        """Read one playlist of the snapshot with its suggestions."""
        return cls(
            name=playlist["name"],
            playlist_id=playlist["id"],
            total=len(playlist["tracks"]),
            image=playlist.get("image"),
            suggestions=suggestions.get(playlist["name"], []),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the section."""
        return {
            "nom": self.name,
            "id": self.playlist_id,
            "total": self.total,
            "image": self.image,
            "suggestions": self.suggestions,
        }


@dataclass(slots=True)
class GenreRow:
    """A genre of the section with its Best and Fresh playlists when they exist."""

    genre: PlaylistEntry
    best: PlaylistEntry | None
    fresh: PlaylistEntry | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize as the genre's wire keys, then `best` and `fresh` when present, then its suggestions."""
        genre = self.genre
        row: dict[str, Any] = {"nom": genre.name, "id": genre.playlist_id, "total": genre.total, "image": genre.image}
        if self.best:
            row["best"] = self.best.to_dict()
        if self.fresh:
            row["fresh"] = self.fresh.to_dict()
        row["suggestions"] = genre.suggestions
        return row


@dataclass(slots=True)
class LibraryState:
    """What the Music section shows (read by the page from /musique), without calling Spotify."""

    playlists: list[dict[str, Any]]
    likes: int
    likes_sorted: int
    last_pass: Any
    paused_until: Any
    pending: int
    to_check: list[dict[str, Any]]
    suggestions_at: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the section."""
        return {
            "playlists": self.playlists,
            "likes": self.likes,
            "likes_rangés": self.likes_sorted,
            "passage": self.last_pass,
            "pause_jusqu_a": self.paused_until,
            "en_attente": self.pending,
            "a_verifier": self.to_check,
            "suggestions_le": self.suggestions_at,
        }


def _genre_row(
    genre: dict[str, Any], by_name: dict[str, dict[str, Any]], suggestions: dict[str, list[Any]]
) -> dict[str, Any]:
    tiers = {
        tier: PlaylistEntry.of(by_name[tier_name], suggestions)
        for tier, tier_name in _tier_names(genre["name"]).items()
        if tier_name in by_name
    }
    return GenreRow(
        genre=PlaylistEntry.of(genre, suggestions), best=tiers.get("best"), fresh=tiers.get("fresh")
    ).to_dict()


def _pending_review(state: dict[str, Any], corrections: dict[str, Any]) -> list[dict[str, Any]]:
    """The tracks waiting for the owner's call, minus those already decided."""
    waiting = state.get("waiting") or {}
    return [dict(x, kind="confirmer") for x in waiting.get("to_confirm", []) if x.get("id") not in corrections] + [
        dict(x, kind="douteux") for x in waiting.get("unsure", []) if x.get("id") not in corrections
    ]


def library_state() -> dict[str, Any]:
    """What the section shows, without calling Spotify."""
    snapshot = _read_data("snapshot.json", {})
    suggestions = _read_data("suggestions.json", {"playlists": {}})
    known = _known_keys(snapshot)  # a track liked since the last search, or in another version, is not suggested
    suggestions["playlists"] = {
        name: [
            s
            for s in tracks
            if f"{_normalize(s['artist'])}|{_normalize(s['title'])}" not in known
            and ("isrc:" + (s.get("isrc") or "-")) not in known
        ]
        for name, tracks in suggestions.get("playlists", {}).items()
    }
    state = _read_data("state.json", {})
    mine = [p for p in snapshot.get("playlists", []) if p.get("owned")]
    genres = [p for p in mine if not p["name"].startswith(TIER_PREFIXES) and p["name"] in TRACKED_GENRES]
    by_name = {p["name"]: p for p in mine}
    rows = [_genre_row(genre, by_name, suggestions.get("playlists", {})) for genre in genres]
    rows.sort(key=lambda row: -row["total"])
    likes = snapshot.get("liked", [])
    sorted_ids = {t["id"] for genre in genres for t in genre["tracks"]}
    paused_until = state.get("blocked_until") or 0
    to_check = _pending_review(state, _read_data("genre-corrections.json", {}))
    return LibraryState(
        playlists=rows,
        likes=len(likes),
        likes_sorted=sum(1 for t in likes if t["id"] in sorted_ids),
        last_pass=state.get("at"),
        paused_until=paused_until if paused_until > time.time() else None,
        pending=len(to_check),
        to_check=to_check[:TO_CHECK_LIMIT],
        suggestions_at=suggestions.get("at"),
    ).to_dict()


def _own_playlist(name_or_id: str) -> dict[str, Any]:
    for playlist in _read_data("snapshot.json", {}).get("playlists", []):
        if playlist.get("owned") and name_or_id in (playlist["id"], playlist["name"]):
            return playlist
    raise ValueError("playlist inconnue")


def _remove_suggestion(playlist_name: str, uri: str) -> None:
    suggestions = _read_data("suggestions.json", {"playlists": {}})
    kept = [s for s in suggestions["playlists"].get(playlist_name, []) if s["uri"] != uri]
    suggestions["playlists"][playlist_name] = kept
    _write_data("suggestions.json", suggestions)


def add_track(playlist: str, uri: str) -> dict[str, Any]:
    """A suggested track enters one of the owner's playlists, then leaves the suggestions."""
    target = _own_playlist(playlist)
    if not uri.startswith(TRACK_URI_PREFIX):
        raise ValueError("titre invalide")
    if not DEMO_MODE:
        _call_spotify("POST", f"/playlists/{target['id']}/items", {"uris": [uri]})
    _remove_suggestion(target["name"], uri)
    return {"playlist": target["name"]}


def like_track(track_id: str | None) -> dict[str, Any]:
    """Like a track (nothing is sent in demo mode)."""
    if not track_id or not track_id.isalnum():
        raise ValueError("titre invalide")
    if not DEMO_MODE:
        _call_spotify("PUT", "/me/tracks", {"ids": [track_id]})
    return {}


def dismiss_suggestion(playlist: str, uri: str) -> dict[str, Any]:
    """A dismissed suggestion leaves the list and is remembered so it never comes back."""
    target = _own_playlist(playlist)
    _remove_suggestion(target["name"], uri)
    dismissed = _read_data("suggestions-ecartees.json", [])
    if uri not in dismissed:
        _write_data("suggestions-ecartees.json", dismissed + [uri])
    return {}


def _contains(playlist: dict[str, Any], uri: str) -> bool:
    return uri in {t["uri"] for t in playlist["tracks"]}


def _add_to(playlist: dict[str, Any], uri: str) -> None:
    _call_spotify("POST", f"/playlists/{playlist['id']}/items", {"uris": [uri]})


def _remove_from(playlist: dict[str, Any], uri: str) -> None:
    _call_spotify("DELETE", f"/playlists/{playlist['id']}/items", {"items": [{"uri": uri}]})


def _move_between_genres(mine: dict[str, dict[str, Any]], uri: str, genre: str, old_genres: list[str]) -> None:
    """Put the track in the new genre playlist and take it out of the old ones, Best and Fresh tiers following."""
    if not _contains(mine[genre], uri):
        _add_to(mine[genre], uri)
    for old in old_genres:
        _remove_from(mine[old], uri)
        for tier in TIER_PREFIXES:
            if tier + old in mine and _contains(mine[tier + old], uri):
                if tier + genre in mine and not _contains(mine[tier + genre], uri):
                    _add_to(mine[tier + genre], uri)
                _remove_from(mine[tier + old], uri)


def _log_genre_choice(artist: str, title: str, old_genres: list[str], genre: str) -> None:
    """Trace in the sorter's activity journal (the "Activity logs" screen)."""
    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "action": f"genre choisi par {owner().first_name}",
        "object": f"{artist} - {title}",
        "from": ", ".join(old_genres),
        "to": genre,
    }
    try:
        with open(DATA_DIR / "activity.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as error:
        logger.warning("spotify activity log write failed: %s", error)


def choose_genre(track_id: str | None, uri: str | None, genre: str) -> dict[str, Any]:
    """The owner decides a track's genre: the track changes playlist now and that choice overrules the model for
    good."""
    if (
        genre not in TRACKED_GENRES
        or uri is None
        or not uri.startswith(TRACK_URI_PREFIX)
        or track_id is None
        or not track_id.isalnum()
    ):
        raise ValueError("choix invalide")
    snapshot = _read_data("snapshot.json", {})
    mine = {p["name"]: p for p in snapshot.get("playlists", []) if p.get("owned")}
    found_in_mine: dict[str, Any] | None = next(
        (t for p in mine.values() for t in p["tracks"] if t["uri"] == uri), None
    )
    track = found_in_mine or next((t for t in snapshot.get("liked", []) if t["uri"] == uri), {})
    if genre not in mine:
        raise ValueError("playlist de genre introuvable")
    old_genres = [n for n in TRACKED_GENRES if n in mine and n != genre and _contains(mine[n], uri)]
    if not DEMO_MODE:
        _move_between_genres(mine, uri, genre, old_genres)
    artist = (track.get("artists") or [{}])[0].get("name", "")
    corrections = _read_data("genre-corrections.json", {})
    corrections[track_id] = {"genre": genre, "title": track.get("name", ""), "artist": artist, "at": int(time.time())}
    _write_data("genre-corrections.json", corrections)
    _log_genre_choice(artist, track.get("name", ""), old_genres, genre)
    return {"genre": genre, "depuis": old_genres}


def main() -> None:
    """Write a one-line JSON summary of the section's state (the output is the interface)."""
    state = library_state()
    summary = {
        key: (value if key != "playlists" else [(row["nom"], row["total"], len(row["suggestions"])) for row in value])
        for key, value in state.items()
    }
    cli_emit(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
