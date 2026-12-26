"""What stands for the outside world: every service a provider knows, a mail server and an AI program.

The data is invented and moves with the day, so that the page always has something of today to show.
"""

from __future__ import annotations

import base64
import io
import json
import stat
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage, Message
from pathlib import Path
from typing import Any

PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkaPhfDwAEhQGAkO0y2wAAAABJRU5ErkJggg=="
)
PASSWORD = "sesame"  # what every service of these tests accepts
SUMMARY = "Deux rendez-vous aujourd'hui, et du soleil l'après-midi."
Answer = tuple[int, str]
Call = tuple[str, dict[str, str], urllib.request.Request]


def _now() -> datetime:
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


def _json(content: Any) -> Answer:
    return 200, json.dumps(content)


def _refused() -> Answer:
    return 401, "{}"


def _town(_call: Call) -> Answer:
    return _json({"results": [{"name": "Lyon", "admin1": "Rhône", "latitude": 45.76, "longitude": 4.84}]})


def _open_meteo(_call: Call) -> Answer:
    days = [f"{(_now() + timedelta(days=index)).date()}" for index in range(5)]
    hours = [f"{_now() + timedelta(hours=index):%Y-%m-%dT%H:%M}" for index in range(24)]
    daily = {
        "time": days,
        "weather_code": [1, 3, 61, 2, 0],
        "temperature_2m_min": [2, 3, 5, 4, 1],
        "temperature_2m_max": [9, 8, 10, 11, 7],
        "sunrise": [f"{day}T08:20" for day in days],
        "sunset": [f"{day}T17:00" for day in days],
        "precipitation_sum": [0, 0, 4.2, 0, 0],
        "precipitation_probability_max": [0, 10, 80, 5, 0],
    }
    hourly = {"time": hours, "weather_code": [1] * 24, "temperature_2m": [6] * 24}
    return _json({"current": {"temperature_2m": 7.4, "weather_code": 1}, "daily": daily, "hourly": hourly})


def _met_norway(call: Call) -> Answer:
    if "/sunrise/" in call[0]:
        return _json({"properties": {"sunrise": {"time": f"{_now().date()}T08:20+01:00"}, "sunset": None}})
    period = {"summary": {"symbol_code": "fair_day"}, "details": {"precipitation_amount": 0}}
    steps = [
        {
            "time": f"{_now() + timedelta(hours=index):%Y-%m-%dT%H:%M:%SZ}",
            "data": {"instant": {"details": {"air_temperature": 6}}, "next_1_hours": period},
        }
        for index in range(48)
    ]
    return _json({"properties": {"timeseries": steps}})


def _openweather(call: Call) -> Answer:
    if call[1].get("appid") != PASSWORD:
        return _refused()
    now = {"dt": int(_now().timestamp()), "main": {"temp": 5.4}, "weather": [{"id": 800}]}
    if call[0].endswith("/weather"):
        return _json(now)
    later = {**now, "dt": now["dt"] + 10_800, "pop": 0.1}
    return _json({"list": [later], "city": {"sunrise": now["dt"]}})


def _ics() -> str:
    start = _now() + timedelta(hours=2)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "BEGIN:VEVENT",
        "UID:1",
        f"DTSTART:{start:%Y%m%dT%H%M%SZ}",
        f"DTEND:{start + timedelta(hours=1):%Y%m%dT%H%M%SZ}",
        "SUMMARY:Déjeuner avec Bob",
        "LOCATION:Au marché",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines)


def _google_calendar(call: Call) -> Answer:
    if call[2].get_header("Authorization") != "Bearer granted":
        return _refused()
    if "calendarList" in call[0]:
        return _json({"items": [{"id": "me", "summary": "Perso", "selected": True}]})
    start = _now() + timedelta(hours=3)
    moments = {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": (start + timedelta(hours=1)).isoformat()}}
    return _json({"items": [{"summary": "Appel de Carole", **moments}]})


def _google_drive(call: Call) -> Answer:
    if call[2].get_header("Authorization") != "Bearer granted":
        return _refused()
    if call[0].endswith("/root"):
        return _json({"id": "top"})
    if "folder' and" not in call[1]["q"] and call[1]["q"].endswith("folder'"):
        return _json({"files": [{"id": "trip", "name": "Voyage", "parents": ["top"]}]})
    document = {"id": "1", "name": "Itinéraire", "mimeType": "application/vnd.google-apps.document", "starred": True}
    place = {"parents": ["trip"], "webViewLink": "https://docs.google.com/document/d/1/edit"}
    return _json({"files": [{**document, **place, "modifiedTime": f"{_now():%Y-%m-%dT%H:%M:%S.000Z}"}]})


def _google(call: Call) -> Answer:
    return _google_drive(call) if call[0].startswith("/drive/") else _google_calendar(call)


def _dropbox(call: Call) -> Answer:
    if call[0] == "/oauth2/token":
        return _token(call)
    entry = {".tag": "file", "id": "id:1", "name": "Recette.pdf", "path_display": "/Cuisine/Recette.pdf", "size": 9}
    return _json({"entries": [{**entry, "client_modified": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}], "has_more": False})


def _nextcloud_notes(call: Call) -> Answer:
    note = {"id": 7, "title": "Menu", "content": "Soupe", "category": "Cuisine", "favorite": False}
    return _json([{**note, "modified": int(_now().timestamp())}])


def _joplin(call: Call) -> Answer:
    if call[1].get("token") != PASSWORD:
        return 403, "{}"
    if call[0] == "/folders":
        return _json({"items": [{"id": "f", "title": "Maison"}], "has_more": False})
    moment = {"updated_time": int(_now().timestamp() * 1000), "created_time": 0}
    note = {"id": "1", "parent_id": "f", "title": "Menu", "body": "Soupe", "is_todo": 0, "encryption_applied": 0}
    return _json({"items": [{**note, **moment, "todo_completed": 0}], "has_more": False})


def _notion(call: Call) -> Answer:
    if call[2].get_header("Authorization") != f"Bearer {PASSWORD}":
        return _refused()
    if call[0].endswith("/markdown"):
        return _json({"markdown": "Soupe"})
    moment = f"{_now():%Y-%m-%dT%H:%M:%S.000Z}"
    name = {"Nom": {"type": "title", "title": [{"plain_text": "Menu"}]}}
    page = {"id": "1", "url": "https://app.notion.com/p/1", "last_edited_time": moment, "created_time": moment}
    return _json({"results": [{**page, "properties": name}]})


def _nextcloud(call: Call) -> Answer:
    """Its notes, or the same folder and the same file, whether they are listed or looked for."""
    if "/apps/notes/" in call[0]:
        return _nextcloud_notes(call)
    top = "/remote.php/dav/files/alice"
    moment = f"<d:getlastmodified>{_now():%a, %d %b %Y %H:%M:%S GMT}</d:getlastmodified><oc:fileid>7</oc:fileid>"
    folder = "<d:resourcetype><d:collection/></d:resourcetype>"

    def line(path: str, more: str = "") -> str:
        found = f"<d:propstat><d:prop>{moment}{more}</d:prop></d:propstat>"
        return f"<d:response><d:href>{top}{path}</d:href>{found}</d:response>"

    is_search = call[2].get_method() == "SEARCH"
    lines = line("/Papiers/Contrat.pdf") if is_search else line("/", folder) + line("/a/", folder)
    return 207, f'<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">{lines}</d:multistatus>'


def _caldav(call: Call) -> Answer:
    path, _, request = call
    expected = "Basic " + base64.b64encode(f"alice:{PASSWORD}".encode()).decode()
    if request.get_header("Authorization") != expected:
        return _refused()
    space = 'xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"'
    body = (request.data or b"").decode() if isinstance(request.data, bytes) else ""

    def answered(href: str, content: str) -> Answer:
        found = f"<propstat><prop>{content}</prop><status>HTTP/1.1 200 OK</status></propstat>"
        return 207, f"<multistatus {space}><response><href>{href}</href>{found}</response></multistatus>"

    if request.get_method() == "REPORT":
        return answered(path, f"<c:calendar-data>{_ics()}</c:calendar-data>")
    if "current-user-principal" in body:
        return answered(path, "<current-user-principal><href>/me/</href></current-user-principal>")
    if "calendar-home-set" in body:
        return answered(path, "<c:calendar-home-set><href>/me/calendars/</href></c:calendar-home-set>")
    kind = "<resourcetype><collection/><c:calendar/></resourcetype>"
    parts = '<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>'
    return answered("/me/calendars/home/", f"<displayname>Maison</displayname>{kind}{parts}")


def _holidays(call: Call) -> Answer:
    year = call[0].split("/")[-2]
    day = (_now() + timedelta(days=10)).date()
    items = [{"date": f"{day}", "name": "Public holiday", "localName": "Jour férié", "global": True}]
    return _json(items if str(day.year) == year else [])


def _school(_call: Call) -> Answer:
    start, end = _now() + timedelta(days=5), _now() + timedelta(days=20)
    break_ = {"description": "Vacances d'hiver", "population": "-"}
    return _json({"results": [{**break_, "start_date": start.isoformat(), "end_date": end.isoformat()}]})


def _rss(call: Call) -> Answer:
    moment = (_now() - timedelta(hours=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    items = "".join(
        f"<item><title>Une nouvelle numéro {index}</title><link>https://journal.example/{call[0].strip('/')}/{index}"
        f"</link><pubDate>{moment}</pubDate><description>Quelques mots.</description>"
        f'<enclosure url="https://journal.example/{index}.png" type="image/png"/></item>'
        for index in range(4)
    )
    return 200, f'<rss version="2.0"><channel><title>Le Journal</title>{items}</channel></rss>'


def _hacker_news(_call: Call) -> Answer:
    story = {"objectID": "1", "title": "A small tool", "url": "https://tool.example/", "points": 120, "num_comments": 8}
    return _json({"hits": [{**story, "created_at": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}]})


def _mastodon(call: Call) -> Answer:
    if "/trends/links" in call[0]:
        return _json([{"title": "Un article partagé", "url": "https://journal.example/partage", "provider_name": "J"}])
    post = {"content": "<p>Un message court.</p>", "created_at": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}
    return _json([{**post, "url": "https://social.example/@a/1", "account": {"display_name": "Alice"}}])


def _freshrss(call: Call) -> Answer:
    if call[0].endswith("ClientLogin"):
        sent = urllib.parse.parse_qs((call[2].data or b"").decode() if isinstance(call[2].data, bytes) else "")
        return (200, "SID=x\nAuth=alice/1\n") if sent.get("Passwd") == [PASSWORD] else _refused()
    link = [{"href": "https://journal.example/lecteur"}]
    article = {"title": "Lu dans le lecteur", "published": int(_now().timestamp()), "canonical": link}
    return _json({"items": [{**article, "origin": {"title": "Un blog"}, "summary": {"content": "Texte"}}]})


def _liked(rank: int) -> dict[str, Any]:
    """One liked title of the nineties."""
    song = {"uri": f"spotify:track:{rank}", "name": f"Tube {rank}", "artists": [{"name": "Un groupe"}]}
    return {"added_at": "2026-02-01T10:00:00Z", "track": {**song, "album": {"release_date": f"{1990 + rank}"}}}


class SpotifyLibrary:
    """The playlists a chore creates: they last as long as the web that holds them."""

    def __init__(self) -> None:
        self.playlists: dict[str, list[str]] = {}

    def __call__(self, call: Call) -> Answer:
        """Answer about the library; the rest is what the screens read."""
        request, (_, _, place) = call[2], call[0].partition("/v1/")
        if request.get_method() == "POST":
            sent = json.loads(request.data if isinstance(request.data, bytes) else b"{}")
            if place == "me/playlists":
                self.playlists[sent["name"]] = []
                return _json({"id": sent["name"]})
            self.playlists[urllib.parse.unquote(place.split("/")[1])] += sent["uris"]
            return _json({"snapshot_id": "1"})
        if place == "me/tracks":
            return _json({"items": [_liked(rank) for rank in range(3)], "total": 3})
        return _json({"id": "alice"}) if place == "me" else _spotify(call)


def _spotify(call: Call) -> Answer:
    if call[2].get_header("Authorization") != "Bearer granted":
        return _refused()
    track = {
        "name": "Une chanson",
        "artists": [{"name": "Un groupe"}],
        "album": {"name": "Un disque", "images": []},
        "external_urls": {"spotify": "https://open.spotify.com/track/1"},
    }
    play = {"track": track, "played_at": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}
    answers: dict[str, Any] = {
        "currently-playing": {"is_playing": True, "item": track},
        "recently-played": {"items": [play]},
        "top/tracks": {"items": [track]},
        "top/artists": {"items": [{"name": "Un groupe", "external_urls": {}}]},
        "me/playlists": {"items": [{"name": "Du matin", "items": {"total": 12}, "external_urls": {}, "images": []}]},
    }
    return _json(next(answer for end, answer in answers.items() if call[0].endswith(end)))


def _deezer(call: Call) -> Answer:
    track = {"id": 9, "title": "Une chanson", "artist": {"name": "Un groupe"}, "album": {"title": "Un disque"}}
    answers: dict[str, Any] = {
        "tracks": {"data": [track]},
        "artists": {"data": [{"name": "Un groupe", "link": "https://www.deezer.com/artist/1"}]},
        "playlists": {"data": [{"title": "Du soir", "nb_tracks": 7, "link": "https://www.deezer.com/playlist/1"}]},
    }
    return _json(answers.get(call[0].rsplit("/", 1)[-1], {"id": 123}))


def _lastfm(call: Call) -> Answer:
    if call[1].get("api_key") != PASSWORD:
        return 403, json.dumps({"error": 10, "message": "Invalid API key"})
    link = {"name": "Une chanson", "url": "https://www.last.fm/1"}
    play = {**link, "artist": {"#text": "Un groupe"}, "album": {"#text": "Un disque"}}
    answers: dict[str, Any] = {
        "user.getrecenttracks": {"recenttracks": {"track": [{**play, "date": {"uts": str(int(_now().timestamp()))}}]}},
        "user.gettoptracks": {"toptracks": {"track": [{**link, "artist": {"name": "Un groupe"}}]}},
        "user.gettopartists": {"topartists": {"artist": [{**link, "name": "Un groupe"}]}},
    }
    return _json(answers[call[1]["method"].lower()])


def _listenbrainz(call: Call) -> Answer:
    facts = {"track_name": "Une chanson", "artist_name": "Un groupe", "release_name": "Un disque"}
    listen = {"listened_at": int(_now().timestamp()), "track_metadata": facts}
    answers: dict[str, Any] = {
        "listens": {"payload": {"listens": [listen]}},
        "playing-now": {"payload": {"listens": []}},
        "playlists": {"playlists": []},
        "artists": {"payload": {"artists": [{"artist_name": "Un groupe"}]}},
    }
    end = call[0].rsplit("/", 1)[-1]
    return _json(answers[end]) if end in answers else (200, "")


def _subsonic(call: Call) -> Answer:
    album = {"name": "Un disque", "artist": "Un groupe", "playCount": 3, "played": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}
    answers: dict[str, Any] = {
        "getAlbumList2": {"albumList2": {"album": [album]}},
        "getNowPlaying": {"nowPlaying": {"entry": []}},
        "getPlaylists": {"playlists": {"playlist": [{"name": "Du dimanche", "songCount": 5}]}},
    }
    return _json({"subsonic-response": {"status": "ok", **answers.get(call[0].rsplit("/", 1)[-1], {})}})


def _strava(call: Call) -> Answer:
    if call[0] == "/oauth/token":
        return _token(call)
    session = {"id": 1, "name": "Balade", "sport_type": "Walk", "start_date": f"{_now():%Y-%m-%dT%H:%M:%SZ}"}
    return _json([{**session, "moving_time": 1800, "distance": 2400.0}])


def _intervals(call: Call) -> Answer:
    if call[0].endswith("/wellness"):
        return _json([{"id": f"{_now():%Y-%m-%d}", "sleepSecs": 26400, "restingHR": 57}])
    return _json([])


def _open_model(call: Call) -> Answer:
    if call[0].endswith("/models"):
        return _json({"data": [{"id": "un-modele"}]})
    return _json({"choices": [{"message": {"content": SUMMARY}}]})


def _anthropic(call: Call) -> Answer:
    if call[2].get_header("X-api-key") != PASSWORD:
        return 401, json.dumps({"error": {"type": "authentication_error", "message": "invalid x-api-key"}})
    if "/models" in call[0]:
        return _json({"data": [{"id": "claude-opus-5-6"}], "id": "claude-opus-5-6"})
    return _json({"content": [{"type": "text", "text": SUMMARY}], "stop_reason": "end_turn"})


def _telegram(call: Call) -> Answer:
    if f"/bot{PASSWORD}/" not in call[0]:
        return _refused()
    message = {"message": {"chat": {"id": 42, "type": "private", "first_name": "Alice"}}}
    return _json({"ok": True, "result": [message] if call[0].endswith("getUpdates") else {"message_id": 1}})


def _token(_call: Call) -> Answer:
    return _json({"access_token": "granted", "refresh_token": "again", "expires_in": 3600, "token_type": "Bearer"})


SERVICES: dict[str, Callable[[Call], Answer]] = {
    "geocoding-api.open-meteo.com": _town,
    "api.open-meteo.com": _open_meteo,
    "api.met.no": _met_norway,
    "api.openweathermap.org": _openweather,
    "calendar.example": lambda _: (200, _ics()),
    "caldav.icloud.com": _caldav,
    "www.googleapis.com": _google,
    "api.dropboxapi.com": _dropbox,
    "cloud.example": _nextcloud,
    "joplin.example": _joplin,
    "api.notion.com": _notion,
    "oauth2.googleapis.com": _token,
    "accounts.spotify.com": _token,
    "date.nager.at": _holidays,
    "data.education.gouv.fr": _school,
    "news.google.com": _rss,
    "hn.algolia.com": _hacker_news,
    "mastodon.social": _mastodon,
    "reader.example": _freshrss,
    "api.deezer.com": _deezer,
    "ws.audioscrobbler.com": _lastfm,
    "api.listenbrainz.org": _listenbrainz,
    "music.example": _subsonic,
    "www.strava.com": _strava,
    "intervals.icu": _intervals,
    "models.example": _open_model,
    "api.anthropic.com": _anthropic,
    "ntfy.sh": lambda _: (200, "{}"),
    "api.telegram.org": _telegram,
    "hook.example": lambda _: (200, ""),
}


class Internet:
    """Takes the place of `kit.http._OPENER`; `down` holds the hosts that no longer answer."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.down: set[str] = set()
        self.spotify = SpotifyLibrary()
        self._services = {**SERVICES, "api.spotify.com": self.spotify}

    def open(self, request: urllib.request.Request, timeout: float) -> io.BytesIO:
        """What `kit.http` calls. An unknown host is a newspaper; the machine itself has no service."""
        address = urllib.parse.urlsplit(request.full_url)
        host = address.hostname or ""
        self.asked.append(host)
        if host in self.down or host in ("localhost", "127.0.0.1"):
            raise urllib.error.URLError("refused")
        query = dict(urllib.parse.parse_qsl(address.query))
        status, body = self._services.get(host, _rss)((address.path, query, request))
        content = io.BytesIO(body.encode())
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "refused", Message(), content)
        return content


def _mail(subject: str, sender: str, cells: tuple[str, ...] = ()) -> bytes:
    message = EmailMessage()
    message["Subject"], message["From"], message["Message-ID"] = subject, sender, f"<{len(subject)}@example>"
    message["Date"] = datetime.now(UTC)
    message.set_content("Bonjour Alice")
    rows = "".join(f"<tr><td>{cell}</td></tr>" for cell in cells)
    message.add_alternative(f"<html><table>{rows}</table></html>", subtype="html")
    return message.as_bytes()


BALANCES = ("Balance quotidienne", "Banque Populaire", "Compte Cheques 1&nbsp;243,57&nbsp;&euro;")
MAILS = (_mail("Rendez-vous confirmé", "Bob <bob@example.org>"),)
BANKIN_MAILS = (_mail("Balance quotidienne", "Bankin' <support@bankin.example>", BALANCES),)


class MailServer:
    """Takes the place of `imaplib.IMAP4_SSL`: one mailbox, whose bank writes every day."""

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self._mails: list[bytes] = []

    def login(self, user: str, password: str) -> None:
        """Accept the password of these tests only."""
        if password != PASSWORD:
            import imaplib

            raise imaplib.IMAP4.error("no")

    def list(self) -> tuple[str, list[bytes]]:
        """One folder."""
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"']

    def select(self, _folder: str, readonly: bool) -> tuple[str, list[bytes]]:
        """Open it."""
        return "OK" if readonly else "NO", [b"1"]

    def search(self, _charset: None, criterion: str) -> tuple[str, list[bytes]]:
        """The mails of the bank when they are asked for, else the others."""
        start = len(self._mails)
        self._mails += BANKIN_MAILS if "bankin" in criterion.lower() else MAILS
        return "OK", [b" ".join(str(index + 1).encode() for index in range(start, len(self._mails)))]

    def fetch(self, number: str, _part: str) -> tuple[str, list[Any]]:
        """One mail."""
        return "OK", [(b"1 (BODY", self._mails[int(number) - 1]), b")"]

    def logout(self) -> None:
        """Close."""

    def shutdown(self) -> None:
        """Close at once."""


def install_program(folder: Path, name: str, answer: str = SUMMARY) -> None:
    """A program that answers as an AI would, in a folder to put in the PATH."""
    program = folder / name
    program.write_text(f'#!/bin/sh\n/bin/cat > /dev/null\necho "{answer}"\n', encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
