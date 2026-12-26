"""Test server of the captures: serves a copy of brief.html prepared in a scratch folder.

  python3 tools/test_server.py <scratch folder> <port> [<project folder>]

The project folder (exercise photos, maison-index.json) is the third argument, else the parent of this file.
The first two calls to /status answer version 1, then the page switches to index2.html: the page must reload itself.
"""

from __future__ import annotations

import functools
import http.client
import http.server
import json
import sys
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

SCRATCH_DIR = Path(sys.argv[1])
PORT = int(sys.argv[2])
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.paths import cache_path, store_path  # noqa: E402

PROJECT_DIR = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT
HOME_SHORTCUT_NAMES = [
    "Scène Bonne nuit",
    "Scène Sortie de la maison",
    "Scène Feu de cheminée",
    "Scène Cinéma séjour",
    "Scène Couché",
    "Scène Journée",
    "Scène Relaxation",
    "Scène Bonjour",
    "Allumer Séjour",
    "Éteindre Séjour",
    "Allumer Chambre",
    "Éteindre Chambre",
    "Allumer Lampe TV",
    "Éteindre Lampe TV",
    "Allumer Ambilight",
    "Éteindre Ambilight",
    "Allumer TV Séjour",
    "Éteindre TV Séjour",
    "Allumer Barre de son",
    "Éteindre Barre de son",
    "Allumer TV Chambre",
    "Éteindre TV Chambre",
    "Allumer Chromecast Chambre",
    "Éteindre Chromecast Chambre",
]
state_calls = {"n": 0}  # /status requests served so far


def home_index() -> Any:
    """The Home shortcuts index of the project folder, None when missing or unreadable."""
    f = store_path("maison-index.json", root=PROJECT_DIR)
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


JSON = "application/json"
HTML = "text/html; charset=utf-8"
DASHBOARD_CONTEXT_URL = "http://127.0.0.1:8765/context"
DASHBOARD_TIMEOUT_SECONDS = 5
RELOAD_AFTER_STATE_CALLS = 2  # /status answers version 1 this many times, then version 2
# Real state as server.py renders it ("État X" shortcuts): on, off and unreachable, to see the three renderings.
HOME_STATE = {
    "etat": {
        "lu_a": "19:40",
        "accessoires": {
            "Séjour": {"etat": "on"},
            "Chambre": {"etat": "off"},
            "Lampe TV": {"etat": None, "erreur": "Échec de l’opération de lecture/écriture."},
            "Ambilight": {"etat": "on"},
            "TV Séjour": {"etat": "on"},
            "Barre de son": {"etat": "on"},
        },
    }
}
# Cached folders served as files: route prefix -> (folder under data/cache, content type of a .svg or .png file, other).
ASSET_ROUTES = {
    "/exercises/": ("exercices", "image/svg+xml", ".svg"),
    "/company-logos/": ("logos-entreprises", "image/png", ".png"),
    "/map-tiles/": ("cartes", "image/png", ".png"),
}


def reload_pending() -> bool:
    """Whether the page must still show version 1 (the first calls to /status have not all happened)."""
    return state_calls["n"] <= RELOAD_AFTER_STATE_CALLS


class H(http.server.BaseHTTPRequestHandler):
    """Serve the prepared page and answer every POST with an empty object."""

    def log_message(self, *a: Any) -> None:
        """Log the request path on stderr instead of the default access log."""
        sys.stderr.write(f"{self.path}\n")

    def reply(self, body: bytes, content_type: str) -> None:
        """Answer 200 with `body`, never cached."""
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def not_found(self) -> None:
        """Answer 404."""
        self.send_response(HTTPStatus.NOT_FOUND)
        self.end_headers()

    def send_json(self, value: Any) -> None:
        """Answer 200 with `value` as JSON."""
        self.reply(json.dumps(value).encode(), JSON)

    def send_asset(self, prefix: str) -> None:
        """Serve a cached file of ASSET_ROUTES, 404 when it is missing."""
        folder, main_type, main_suffix = ASSET_ROUTES[prefix]
        file = cache_path(folder, root=PROJECT_DIR) / self.path[len(prefix) :].split("?")[0]
        if not file.is_file():
            self.not_found()
            return
        other_type = "image/jpeg"
        self.reply(file.read_bytes(), main_type if file.suffix == main_suffix else other_type)

    def send_version(self) -> None:
        """Answer /status: version 1 for the first calls, then 2 (the page reloads itself)."""
        state_calls["n"] += 1
        self.send_json({"version": 1 if reload_pending() else 2})

    def send_page(self) -> None:
        """Serve the page: index.html until the reload, then index2.html."""
        self.reply((SCRATCH_DIR / ("index.html" if reload_pending() else "index2.html")).read_bytes(), HTML)

    def send_context(self) -> None:
        """Proxy /context from the local Dashboard server, an empty answer when it is down."""
        try:
            body = urllib.request.urlopen(DASHBOARD_CONTEXT_URL, timeout=DASHBOARD_TIMEOUT_SECONDS).read()
        except (OSError, http.client.HTTPException):
            body = b'{"rubriques":{}}'
        self.reply(body, JSON)

    def send_home_list(self) -> None:
        """Answer /home: the shortcut names and the index of the project folder."""
        names = [{"nom": n} for n in HOME_SHORTCUT_NAMES]
        self.send_json({"raccourcis": names, "dossier": "Maison", "index": home_index(), "etat": None})

    def route(self) -> Callable[[], None]:
        """The handler of the request's path: the first matching prefix wins (order matters: /home/state first)."""
        path = self.path
        if path.startswith("/status"):
            return self.send_version
        if path == "/" or path.startswith("/?"):
            return self.send_page
        for prefix in ASSET_ROUTES:
            if path.startswith(prefix):
                return functools.partial(self.send_asset, prefix)
        if path.startswith("/cadre"):
            return lambda: self.reply((SCRATCH_DIR / "cadre.html").read_bytes(), HTML)
        if path.startswith("/home/state"):
            return lambda: self.send_json(HOME_STATE)
        if path.startswith("/home"):
            return self.send_home_list
        if path.startswith("/context"):
            return self.send_context
        if path.startswith("/ticks"):
            return lambda: self.reply(b"{}", JSON)
        return self.not_found

    def do_GET(self) -> None:
        """Dispatch a GET."""
        self.route()()

    def do_POST(self) -> None:
        """Answer every POST with an empty object: a capture never writes."""
        self.reply(b"{}", JSON)


http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
