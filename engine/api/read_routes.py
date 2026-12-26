"""GET read routes: page, static assets, iCloud documents, notes, trips, live status."""

from __future__ import annotations

import gzip
import http.client
import json
import logging
import mimetypes
import os
import re
import subprocess
import threading
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

from api.admin_routes import read_tickets
from api.home import (
    batteries_state,
    car_state,
    home_config,
    home_index,
    home_shortcuts,
    home_state,
    read_tv_wishes,
)
from api.home.given import given_state
from api.portrait import drawn_portrait
from api.route_aliases import adopt_english_path
from api.screens import read_screens
from api.section_chat import get_section_chat
from api.security import send_json
from api.shell_delivery import current_template_hash, try_shell_or_pwa_route
from api.state import CONTEXT_STATE, RUNNING_REFRESH, HttpHandler
from api.write import ERROR_DETAIL_MAX_CHARS, read_context, read_shared_ticks
from build.music_heard import heard_lists
from core import music as musique
from core import refresh_log as journal
from core import trips_store as deplacements
from core.around import ask_around
from core.given_home import ask_home, is_driven
from core.given_notes import ask_note, ask_notes, written_lists
from core.home_order import HomeOrder, StandHome, order_shortcuts
from core.keychain_secrets import read_json_secret
from core.owner import owner
from core.paths import asset_path, cache_path, config_path, documents_root
from panels import cloud_login as cloud_login_panel
from panels import live as live_panel
from panels import notifications as notifications_panel
from panels import problems as problems_panel
from panels import system as system_panel

ONE_DAY_SECONDS = 86400
ONE_WEEK_SECONDS = 7 * ONE_DAY_SECONDS
JOURNAL_RUNS_MAX = 500
ISO_DATE_CHARS = 10
JOURNAL_RUNS_DEFAULT = 30
NOTE_SENSITIVE_KEYS = ("texte", "items", "liens", "images")
TRIPS_CACHE: dict[str, Any] = {"cle": None, "hist": None, "lieux": None}
PAGE_CONTENT_TYPE = "text/html; charset=utf-8"
PAGE_GZIP_LEVEL = 6


@dataclass(slots=True)
class GzipPageCache:
    """The last gzip of the page and the file identity it was made from."""

    key: tuple[str, int, int, int] | None = None
    body: bytes = b""


PAGE_GZIP_CACHE = GzipPageCache()
PAGE_GZIP_LOCK = threading.Lock()

logger = logging.getLogger(__name__)

_READ_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    RuntimeError,
    subprocess.SubprocessError,
    urllib.error.URLError,
    http.client.HTTPException,
)


def get_trips_history() -> tuple[Any, Any]:
    """Keep deplacements-historique.json cached in memory while its file metadata is unchanged."""
    try:
        stat = deplacements.HISTORY_FILE.stat()
        places_mtime = deplacements.PLACES_CACHE_FILE.stat().st_mtime if deplacements.PLACES_CACHE_FILE.exists() else 0
    except OSError:
        return None, {}
    key = (stat.st_mtime, stat.st_size, places_mtime)
    if TRIPS_CACHE["cle"] != key:
        try:
            cache = json.loads(deplacements.PLACES_CACHE_FILE.read_text(encoding="utf-8")) if places_mtime else {}
        except (OSError, ValueError):
            cache = {}
        TRIPS_CACHE.update(cle=key, hist=deplacements.load_history(), lieux=cache)
    return TRIPS_CACHE["hist"], TRIPS_CACHE["lieux"]


def get_trips_day(request_path: str) -> dict[str, Any]:
    """Return one day of Google Maps location history (or the latest day with data)."""
    hist, cache = get_trips_history()
    if not hist:
        return {"date": None}
    day = (urllib.parse.parse_qs(urllib.parse.urlsplit(request_path).query).get("d") or [""])[0]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        days = sorted(
            {x["t0"][:ISO_DATE_CHARS] for x in hist.get("trajets", [])}
            | {v["t0"][:ISO_DATE_CHARS] for v in hist.get("visites", [])}
            | set(hist.get("points", {}))
        )
        if not days:
            return {"date": None}
        day = days[-1]
    return deplacements.build_day(hist, cache, day)


def list_notes() -> dict[str, Any]:
    """The notes without the content of the ones marked sensitive: those plugged in around this program, else Keep."""
    if written_lists() is not None:
        return ask_notes()
    data = read_json_secret("keep_notes") or {}
    return {
        "lu_a": data.get("lu_a"),
        "notes": [
            {k: v for k, v in note.items() if not (note.get("sensible") and k in NOTE_SENSITIVE_KEYS)}
            for note in data.get("notes", [])
        ],
    }


def get_full_note(note_id: str) -> dict[str, Any] | None:
    """One full note (sensitive content included) by id, None when unknown."""
    if written_lists() is not None:
        return ask_note(note_id)
    return next((n for n in (read_json_secret("keep_notes") or {}).get("notes", []) if n["id"] == note_id), None)


def serve_document(handler: HttpHandler, rel_path: str) -> None:
    """Serve a read-only document confined to the configured iCloud Drive root."""
    cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8")).get("papiers") or {}
    folder = documents_root(cfg)
    if folder is None:
        return handler.reply(HTTPStatus.NOT_FOUND, b"{}")
    root = folder.resolve()
    try:
        target = (root / urllib.parse.unquote(rel_path)).resolve()
    except (OSError, ValueError, RuntimeError):
        return handler.reply(HTTPStatus.BAD_REQUEST, b"{}")
    allowed_exts = {e.lower() for e in cfg.get("extensions", ["pdf"])}
    if (
        not str(target).startswith(str(root) + "/")
        or not target.is_file()
        or target.suffix.lower().lstrip(".") not in allowed_exts
    ):
        return handler.reply(HTTPStatus.NOT_FOUND, b"{}")
    if any(part in set(cfg.get("dossiers_exclus", [])) for part in target.relative_to(root).parts):
        return handler.reply(HTTPStatus.NOT_FOUND, b"{}")
    ext = target.suffix.lower().lstrip(".")
    ctype = {
        "pdf": "application/pdf",
        "heic": "image/heic",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }.get(ext, mimetypes.guess_type(str(target))[0] or "application/octet-stream")
    body = target.read_bytes()
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Content-Disposition", "inline; filename*=UTF-8''" + urllib.parse.quote(target.name))
    handler.send_header("Cache-Control", "private, max-age=300")
    handler.end_headers()
    handler.wfile.write(body)


def _send_cached_asset(handler: HttpHandler, body: bytes, content_type: str, max_age: int) -> None:
    """Send an asset the browser may cache for `max_age` seconds."""
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", f"public, max-age={max_age}")
    handler.end_headers()
    handler.wfile.write(body)


def _send_guarded_json(
    handler: HttpHandler, loader: Callable[[], Any], error_status: int = HTTPStatus.INTERNAL_SERVER_ERROR
) -> None:
    """Send `loader()` as JSON; a recoverable failure becomes {"erreur": ...} with `error_status`."""
    try:
        return send_json(handler, HTTPStatus.OK, loader())
    except _READ_ERRORS as exc:
        logger.warning("GET %s: %s: %s", handler.path.split("?")[0], type(exc).__name__, exc)
        return send_json(handler, error_status, {"erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]})


def _serve_exercise_asset(handler: HttpHandler, raw_path: str) -> None:
    rel = raw_path[len("/exercises/") :].split("?")[0]
    match = re.fullmatch(r"(muscles/)?([A-Za-z0-9_-]+)\.(jpg|svg)", rel)
    target = cache_path("exercices", rel) if match else None
    if match and target and target.is_file():
        muscle_folder, _name, extension = match.groups()
        if (extension == "jpg") != bool(muscle_folder):
            ctype = "image/jpeg" if extension == "jpg" else "image/svg+xml"
            return _send_cached_asset(handler, target.read_bytes(), ctype, ONE_DAY_SECONDS)
    return handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def _serve_company_logo(handler: HttpHandler, raw_path: str) -> None:
    match = re.fullmatch(r"([a-z0-9-]{1,60})\.(png|jpg)", raw_path[len("/company-logos/") :].split("?")[0])
    target = cache_path("logos-entreprises", match.group(1) + "." + match.group(2)) if match else None
    if match and target and target.is_file():
        ctype = "image/png" if match.group(2) == "png" else "image/jpeg"
        return _send_cached_asset(handler, target.read_bytes(), ctype, ONE_DAY_SECONDS)
    return handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def _serve_map_tile(handler: HttpHandler, raw_path: str) -> None:
    match = re.fullmatch(
        r"(sombre|clair|sombre-libelles|clair-libelles)/(\d{1,2})/(\d{1,7})/(\d{1,7})\.(png|jpg)",
        raw_path[len("/map-tiles/") :].split("?")[0],
    )
    if not match:
        return handler.reply(HTTPStatus.NOT_FOUND, b"{}")
    layer, zoom, column, row, extension = match.groups()
    target = cache_path("cartes", layer, zoom, column, row + "." + extension)
    if target.is_file():
        ctype = "image/png" if extension == "png" else "image/jpeg"
        return _send_cached_asset(handler, target.read_bytes(), ctype, ONE_WEEK_SECONDS)
    return handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def _stand_home() -> dict[str, Any]:
    """The accessories of the stand, in a file of their own that every deployment replaces."""
    return json.loads(config_path("stand.json").read_text(encoding="utf-8"))


def _get_home(handler: HttpHandler, raw_path: str) -> None:

    if is_driven():
        return _send_guarded_json(handler, ask_home)
    config, index = home_config(), home_index()
    order = HomeOrder.from_config(config.get("ordre"))
    shortcuts = order_shortcuts(home_shortcuts("frais" in raw_path), index.get("raccourcis") or {}, order)
    return send_json(
        handler,
        HTTPStatus.OK,
        {
            "raccourcis": [{"nom": n} for n in shortcuts],
            "dossier": config.get("dossier", "Maison"),
            "etat": home_state(read_live=False),
            "index": index,
            "ordre": order.to_dict(),
            "socle": StandHome.from_config(_stand_home()).to_dict(),
        },
    )


def _get_home_state(handler: HttpHandler, _raw_path: str) -> None:
    return send_json(handler, HTTPStatus.OK, {"etat": given_state() if is_driven() else home_state()})


def _get_trips_summary(handler: HttpHandler, _raw_path: str) -> None:
    body = deplacements.SUMMARY_FILE.read_bytes() if deplacements.SUMMARY_FILE.exists() else b'{"jours": []}'
    return handler.reply(HTTPStatus.OK, body)


def _query_route(read: Callable[[dict[str, str]], dict[str, Any]]) -> Callable[[HttpHandler, str], None]:
    """A route read with the query string, given to `read` as a dict."""

    def route(handler: HttpHandler, raw_path: str) -> None:
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(raw_path).query).items()}
        return _send_guarded_json(handler, lambda: read(query))

    return route


def _music_heard() -> dict[str, Any]:
    """What the music services plugged in around this program tell, read again at each opening."""
    return {"listes": [heard.to_dict() for heard in heard_lists(ask_around("/music"))]}


def _get_music_now_playing(handler: HttpHandler, raw_path: str) -> None:
    try:
        return send_json(handler, HTTPStatus.OK, musique.now_playing("appareils=1" in raw_path))
    except PermissionError:
        return handler.reply(HTTPStatus.FORBIDDEN, b"{}")
    except _READ_ERRORS as exc:
        return send_json(handler, HTTPStatus.BAD_GATEWAY, {"erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]})


def _get_note_detail(handler: HttpHandler, raw_path: str) -> None:
    note_id = urllib.parse.unquote(raw_path[len("/notes/") :].split("?")[0])
    try:
        note = get_full_note(note_id) if handler.headers.get("X-Dashboard") == "1" else None
    except _READ_ERRORS as exc:
        logger.warning("GET /notes/: %s", type(exc).__name__)
        return handler.reply(HTTPStatus.BAD_GATEWAY, b"{}")
    return send_json(handler, HTTPStatus.OK, note) if note else handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def _get_status(handler: HttpHandler, page_path: Path) -> None:
    proc = RUNNING_REFRESH["p"]
    running = bool(proc and proc.poll() is None) or CONTEXT_STATE["en_cours"]
    data_path = page_path.with_name("brief-data.json")
    version = int(page_path.stat().st_mtime) if page_path.exists() else 0
    if data_path.exists():
        version = max(version, int(data_path.stat().st_mtime))
    return handler.reply(
        HTTPStatus.OK,
        json.dumps({"version": version, "en_cours": running, "gabarit": current_template_hash()}).encode(),
    )


def _get_refresh_runs(handler: HttpHandler, raw_path: str) -> None:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(raw_path).query)
    count = query.get("n", [""])[0]
    limit = min(int(count), JOURNAL_RUNS_MAX) if count.isdigit() and int(count) else JOURNAL_RUNS_DEFAULT
    return send_json(handler, HTTPStatus.OK, journal.read_runs(query.get("v", [None])[0], limit))


def _coding_weight(params: str) -> float:
    """The q-value of one Accept-Encoding member: 1 when absent, 0 when malformed."""
    for param in params.split(";"):
        name, _, value = param.partition("=")
        if name.strip() != "q":
            continue
        try:
            weight = float(value.strip())
        except ValueError:
            return 0.0
        return weight if 0.0 <= weight <= 1.0 else 0.0
    return 1.0


def accepts_gzip(accept_encoding: str | None) -> bool:
    """Whether a request's Accept-Encoding takes a gzip body (RFC 9110, section 12.5.3)."""
    weights: dict[str, float] = {}
    for member in (accept_encoding or "").lower().split(","):
        coding, _, params = member.partition(";")
        weights.setdefault(coding.strip(), _coding_weight(params))
    return weights.get("gzip", weights.get("*", 0.0)) > 0.0


def gzipped_page(page_path: Path) -> bytes:
    """The page compressed once per build rather than on every request."""
    with page_path.open("rb") as page_file:
        stat = os.fstat(page_file.fileno())
        key = (str(page_path), stat.st_ino, stat.st_mtime_ns, stat.st_size)
        with PAGE_GZIP_LOCK:
            if PAGE_GZIP_CACHE.key != key:
                PAGE_GZIP_CACHE.body = gzip.compress(page_file.read(), PAGE_GZIP_LEVEL, mtime=0)
                PAGE_GZIP_CACHE.key = key
            return PAGE_GZIP_CACHE.body


def _serve_page(handler: HttpHandler, page_path: Path) -> None:
    """Send the page gzipped when the browser accepts it (11.8 MB -> 1.9 MB), plain otherwise."""
    if not accepts_gzip(handler.headers.get("Accept-Encoding")):
        handler.reply(HTTPStatus.OK, page_path.read_bytes(), PAGE_CONTENT_TYPE)
        return
    body = gzipped_page(page_path)
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", PAGE_CONTENT_TYPE)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Content-Encoding", "gzip")
    handler.send_header("Vary", "Accept-Encoding")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _try_static_route(handler: HttpHandler, raw_path: str, clean_path: str, page_path: Path) -> bool:
    """Serve the page, documents, template and icons; False when the path is not one of them."""
    if try_shell_or_pwa_route(handler, raw_path, clean_path, page_path, accepts_gzip):
        return True
    if raw_path in ("/", "/brief.html") or raw_path.startswith("/?"):
        _serve_page(handler, page_path)
        return True
    if raw_path.startswith("/documents/"):
        serve_document(handler, raw_path[len("/documents/") :].split("?")[0])
        return True
    if clean_path in ("/emprunt", "/emprunt.html"):
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", "/#patrimoine/maison")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return True
    if clean_path in ("/favicon.ico", "/favicon-64.png", "/favicon-32.png"):
        icon = asset_path("favicon-32.png" if raw_path.startswith("/favicon-32") else "favicon-64.png")
        handler.reply(HTTPStatus.OK, icon.read_bytes(), "image/png")
        return True
    if clean_path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
        handler.reply(HTTPStatus.OK, asset_path("icone-180.png").read_bytes(), "image/png")
        return True
    if clean_path == "/profil.jpg":
        profil = asset_path("profil.jpg")
        if profil.exists():
            handler.reply(HTTPStatus.OK, profil.read_bytes(), "image/jpeg")
        else:
            handler.reply(HTTPStatus.OK, drawn_portrait(owner().told_first_name), "image/svg+xml")
        return True
    if clean_path in ("/office/pc.png", "/office/mac.png"):
        picture = asset_path("bureau", clean_path.rsplit("/", 1)[-1])
        if picture.exists():
            handler.reply(HTTPStatus.OK, picture.read_bytes(), "image/png")
            return True
    return False


def _get_cloud_login(handler: HttpHandler, raw_path: str) -> None:
    """GET /system/sign-in/<agent>: where its sign-in stands (a GET: the polling shows no loading bar)."""
    agent = urllib.parse.urlsplit(raw_path).path[len("/system/sign-in/") :]
    try:
        return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": cloud_login_panel.state(agent)})
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})


_PREFIX_GET_ROUTES = (
    ("/system/sign-in/", _get_cloud_login),
    ("/section-chat/", get_section_chat),
    ("/exercises/", _serve_exercise_asset),
    ("/company-logos/", _serve_company_logo),
    ("/map-tiles/", _serve_map_tile),
    ("/notes/", _get_note_detail),
)

_CLEAN_GET_ROUTES = {
    "/tv-wishes": lambda handler, _raw: send_json(handler, HTTPStatus.OK, {"items": read_tv_wishes()}),
    "/home": _get_home,
    "/batteries": lambda handler, _raw: send_json(handler, HTTPStatus.OK, {"appareils": batteries_state()}),
    "/home/state": _get_home_state,
    "/car": lambda handler, _raw: send_json(handler, HTTPStatus.OK, car_state(), default=str),
    "/trips": _get_trips_summary,
    "/trips/day": lambda handler, raw: send_json(handler, HTTPStatus.OK, get_trips_day(raw)),
    "/notes": lambda handler, _raw: _send_guarded_json(handler, list_notes),
    "/system/activity": _query_route(system_panel.activity),
    "/system/activity/day": _query_route(system_panel.activity_day),
    "/system/activity/group": _query_route(system_panel.activity_group),
    "/live/news": _query_route(live_panel.live_news),
    "/live/alerts": _query_route(live_panel.live_alerts),
    "/live/markets": _query_route(live_panel.live_markets),
    "/music/now-playing": _get_music_now_playing,
    "/music/likes": lambda handler, _raw: _send_guarded_json(handler, musique.recent_likes),
    "/music/heard": lambda handler, _raw: _send_guarded_json(handler, _music_heard),
    "/music": lambda handler, _raw: _send_guarded_json(handler, musique.library_state),
    "/system": lambda handler, _raw: _send_guarded_json(handler, system_panel.state),
    "/refresh-runs": _get_refresh_runs,
    "/screens": lambda handler, _raw: _send_guarded_json(handler, read_screens),
    "/problems": lambda handler, _raw: _send_guarded_json(handler, problems_panel.state),
    "/notifications": lambda handler, _raw: _send_guarded_json(handler, notifications_panel.state),
}


def _try_exact_raw_route(handler: HttpHandler, raw_path: str, page_path: Path) -> bool:
    """Serve the routes matched on the raw path (ticks, context, status); False otherwise."""
    if raw_path == "/ticks":
        handler.reply(HTTPStatus.OK, json.dumps(read_shared_ticks()).encode())
        return True
    if raw_path == "/context":
        send_json(handler, HTTPStatus.OK, {"rubriques": read_context()})
        return True
    if raw_path == "/status":
        _get_status(handler, page_path)
        return True
    return False


def handle_get(handler: HttpHandler, page_path: Path) -> None:
    """Enforce private access control and dispatch every GET route."""
    if not handler.is_private():
        return handler.reply(HTTPStatus.FORBIDDEN, b"{}")

    adopt_english_path(handler)
    raw_path = handler.path
    clean_path = raw_path.split("?")[0]

    if _try_static_route(handler, raw_path, clean_path, page_path) or _try_exact_raw_route(
        handler, raw_path, page_path
    ):
        return None
    for prefix, route in _PREFIX_GET_ROUTES:
        if raw_path.startswith(prefix):
            return route(handler, raw_path)
    if clean_path == "/tickets" or raw_path.startswith("/tickets/"):
        return read_tickets(handler, urllib.parse.urlsplit(raw_path).path)
    clean_route = _CLEAN_GET_ROUTES.get(clean_path)
    if clean_route:
        return clean_route(handler, raw_path)
    return handler.reply(HTTPStatus.NOT_FOUND, b"{}")
