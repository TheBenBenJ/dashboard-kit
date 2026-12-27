"""The web server: the page's files, its JSON actions, and the address the OAuth providers come back to."""

from __future__ import annotations

import gzip
import html
import http.client
import json
import logging
import mimetypes
import shutil
from collections.abc import Callable, Mapping
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote, unquote, urlsplit

from kit.auth import SESSION_SECONDS, Auth
from kit.connections import Draft
from kit.contract import LOGOS, ProviderError
from kit.dashboard import Dashboard
from kit.engine import Engine
from kit.files import FILES_PATH, Download, shown_as
from kit.inbox import PREFIX
from kit.page.assembly import HTML, Asset, assets, font_files, version_of
from kit.page.service import PageService
from kit.relay import answered, asked, comes_from_here
from kit.shelf import PAPERS_PATH
from kit.store import StoreError
from kit.wording import sentence

WEB = Path(__file__).resolve().parent.parent / "web"
COOKIE = "dashboard_kit_session"
# A page of another site cannot add this header without the browser asking the server first, which it never allows.
GUARD_HEADER = "X-Dashboard-Kit"
MAX_BODY_BYTES = 12_000_000  # a bank export of several years
CALLBACK = "/oauth/callback"
NOTE_PATH = "/notes/"  # one whole note, asked for by a touch
SETTINGS = "/reglages"  # the kit's own screens, when the program of the page (kit/engine.py) has the first place
# What only the kit answers, wherever its screens are.
OWN_PATHS = ("/api/", CALLBACK, PREFIX, FILES_PATH, PAPERS_PATH, "/logos/")
WAITING = '<meta http-equiv="refresh" content="3">'
SECURITY_HEADERS = {
    # The pictures of the news and the logos come from other sites; nothing else does.
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# The page of the program has its scripts and its styles in itself, and its pictures come from many sites.
ENGINE_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; font-src 'self' data:; "
    "connect-src 'self' data: blob: https://api.coingecko.com; frame-src http: https:; "
    "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
}
PACKED_FROM = 2_000  # bytes: a shorter answer is not worth packing
PACKING = 5  # of 9: a list of files takes ten times less room, in a few milliseconds
NOT_KEPT, KEPT = "no-store", "public, max-age=31536000, immutable"
KINDS = {".woff2": "font/woff2"}  # the types the older Pythons do not know
LOG = logging.getLogger(__name__)
Payload = dict[str, Any]


def web_files() -> dict[str, Path]:
    """The files the server may send, by address: nothing outside `web/` can be asked."""
    files = {f"/{path.relative_to(WEB).as_posix()}": path for path in WEB.rglob("*") if path.is_file()}
    return {**files, **font_files(), "/": WEB / "index.html"}


def logo_files(dashboard: Dashboard) -> dict[str, Path]:
    """The logos some services impose next to their data, by address: `/logos/<provider>/logo.svg`."""
    credited = [item for item in dashboard.connections.providers.values() if item.manifest.credit]
    return {
        f"/logos/{item.manifest.id}/{name}": item.folder / name
        for item in credited
        for name in LOGOS
        if (item.folder / name).is_file()
    }


def actions(dashboard: Dashboard) -> dict[str, Callable[[Payload], Payload]]:
    """The actions of a signed-in person; each returns what the page needs besides the new state."""

    def done(call: Callable[[], object]) -> Payload:
        call()
        return {}

    return {
        "/api/test": lambda body: {"message": dashboard.test(Draft.from_payload(body))},
        "/api/detect": lambda body: {"found": dashboard.found(str(body.get("capability")))},
        "/api/connections/save": lambda body: {
            "id": dashboard.save(Draft.from_payload(body), str(body.get("prepared") or ""), body.get("schedule"))
        },
        "/api/prepared/delete": lambda body: done(lambda: dashboard.connections.forget_prepared(str(body.get("id")))),
        "/api/connections/mute": lambda body: done(
            lambda: dashboard.mute(str(body.get("id")), muted=body.get("muted") is True)
        ),
        "/api/connections/delete": lambda body: done(lambda: dashboard.connections.delete(str(body.get("id")))),
        "/api/authorise": lambda body: {"url": dashboard.authorise(str(body.get("id")), str(body.get("chore") or ""))},
        "/api/authorise/finish": lambda body: {"id": dashboard.finish_authorisation(str(body.get("address")))},
        "/api/refresh": lambda _: done(dashboard.collector.refresh_all),
        "/api/preferences": lambda body: done(lambda: dashboard.save_preferences(body)),
        "/api/run": lambda body: done(lambda: dashboard.run(str(body.get("id")))),
        "/api/schedule": lambda body: done(
            lambda: dashboard.plan([str(ident) for ident in body.get("ids") or []], body.get("schedule"))
        ),
        "/api/routines/try": lambda body: {"text": dashboard.try_routine(body)},
        "/api/routines/save": lambda body: {"id": dashboard.save_routine(body)},
        "/api/routines/delete": lambda body: done(lambda: dashboard.delete_routine(str(body.get("id")))),
        "/api/records/read": lambda body: {"records": dashboard.parts.read(body)},
        "/api/records/accept": lambda body: {"list": dashboard.parts.accept(body)},
        "/api/records/change": lambda body: {"list": dashboard.parts.change(body)},
        "/api/chores/try": lambda body: {"changes": dashboard.try_chore(body)},
        "/api/chores/save": lambda body: {"id": dashboard.save_chore(body)},
        "/api/chores/delete": lambda body: done(lambda: dashboard.delete_chore(str(body.get("id")))),
    }


class Handler(BaseHTTPRequestHandler):
    """One request. The class attributes are set by `build_server`."""

    dashboard: Dashboard
    auth: Auth
    files: dict[str, Path]
    assets: dict[str, Asset]
    reads: dict[str, Callable[[], Payload]]
    note: Callable[[str], Payload]
    actions: dict[str, Callable[[Payload], Payload]]
    engine: Engine | None
    server_version = "dashboard-kit"
    sys_version = ""
    timeout = 60

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the addresses out of the journal: an OAuth answer carries a code."""

    def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
        """The page's files, its state, or the end of an authorisation."""
        path = urlsplit(self.path).path
        if self._is_for_engine(path):
            self._relay_page(path)
            return
        path = _within(path)
        if path == "/api/session":
            self._json({"state": self._session_state()})
        elif path == "/api/state":
            self._guarded(self.dashboard.state)
        elif path in self.reads:
            self._guarded(self.reads[path])
        elif path.startswith(NOTE_PATH):
            self._guarded(lambda: self.note(unquote(path.removeprefix(NOTE_PATH))))
        elif path == CALLBACK:
            self._finish_authorisation()
        elif path.startswith(FILES_PATH):
            self._open_file(path.removeprefix(FILES_PATH), self._listed)
        elif path.startswith(PAPERS_PATH):
            self._open_file(path.removeprefix(PAPERS_PATH), self.dashboard.parts.open)
        elif path in self.assets:
            self._asset(self.assets[path])
        elif path in self.files:
            file = self.files[path]
            kind = KINDS.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self._send(HTTPStatus.OK, file.read_bytes(), f"{kind}; charset=utf-8")
        else:
            self._refuse("page introuvable", HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802 - the name http.server calls
        """One action of the page, or what a phone sends."""
        path = urlsplit(self.path).path
        if self._is_for_engine(path):
            self._relay_change()
            return
        path = _within(path)
        if path.startswith(PREFIX):
            self._receive(path)
            return
        body = self._body(is_allowed=self.headers.get(GUARD_HEADER) == "1")
        if body is None:
            return
        client = self.client_address[0]
        openings = {
            "/api/claim": lambda: self.auth.claim(str(body.get("code")), str(body.get("password")), client),
            "/api/login": lambda: self.auth.login(str(body.get("password")), client),
        }
        if path in openings:
            self._open(openings[path])
        elif path == "/api/logout":
            self.auth.logout(self._token())
            self._json({}, cookie="")
        elif path == "/api/password" and self.auth.valid(self._token()):
            current, new = str(body.get("current")), str(body.get("password"))
            self._open(lambda: self.auth.change_password(current, new, client))
        elif path in self.actions:
            self._guarded(lambda: self.actions[path](body))
        else:
            self._refuse("action inconnue", HTTPStatus.NOT_FOUND)

    def _is_for_engine(self, path: str) -> bool:
        """Whether the program of the page answers: everything but the screens, the files and the doors of the kit."""
        if self.engine is None or path == SETTINGS or path.startswith((f"{SETTINGS}/", *OWN_PATHS)):
            return False
        return path in ("/", "/index.html") or (path not in self.assets and path not in self.files)

    def _relay_page(self, path: str) -> None:
        """A page or a file of the program: a stranger is led to the password, then back."""
        is_page = path in ("/", "/index.html")
        if not self.auth.valid(self._token()):
            if is_page:
                self._send(HTTPStatus.FOUND, b"", HTML, {"Location": f"{SETTINGS}/"})
            else:
                self._refuse("session fermée", HTTPStatus.UNAUTHORIZED)
        elif is_page and self.engine and not self.engine.has_page:
            self._say("Ton Dashboard se prépare", "La première page arrive dans quelques secondes.", head=WAITING)
        else:
            self._relay()

    def _relay_change(self) -> None:
        """Something the person does in the page: only that page may ask it, with their session."""
        size = int(length) if (length := self.headers.get("Content-Length") or "0").isdecimal() else MAX_BODY_BYTES + 1
        if (
            not self.auth.valid(self._token())
            or not comes_from_here(cast(Mapping[str, str], self.headers))
            or size > MAX_BODY_BYTES
        ):
            self.close_connection = True
            is_out = not self.auth.valid(self._token())
            self._refuse("demande refusée", HTTPStatus.UNAUTHORIZED if is_out else HTTPStatus.FORBIDDEN)
            return
        self._relay(self.rfile.read(size))

    def _relay(self, body: bytes | None = None) -> None:
        """Ask the program, and send its answer as it comes."""
        assert self.engine is not None  # what `_is_for_engine` looked at
        try:
            with asked(self.engine, self.command, self.path, cast(Mapping[str, str], self.headers), body) as response:
                facts = answered(response)
                self._head(HTTPStatus(response.status), facts.pop("Content-Type", HTML), {**ENGINE_HEADERS, **facts})
                self.end_headers()
                shutil.copyfileobj(response, self.wfile)
        except (OSError, http.client.HTTPException):  # it starts again, or the person left the page
            self.close_connection = True
            LOG.debug("the program of the page did not answer", exc_info=True)

    def _receive(self, path: str) -> None:
        """No session is asked: the key in the address proves that the person gave it to their phone."""
        provider = self.dashboard.inbox.provider_of(path)
        body = self._body(is_allowed=bool(provider))
        if body is not None:

            def _accept() -> Payload:
                self.dashboard.receive(provider, body)
                return {}

            self._answer(_accept)

    def _body(self, *, is_allowed: bool) -> Payload | None:
        """The JSON that was sent; None once a refusal has been answered."""
        length = self.headers.get("Content-Length") or "0"
        size = int(length) if length.isdecimal() else MAX_BODY_BYTES + 1
        if not is_allowed or size > MAX_BODY_BYTES:
            self.close_connection = True
            too_large = is_allowed and length.isdecimal()  # a phone then sends its measures in smaller parts
            status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE if too_large else HTTPStatus.FORBIDDEN
            self._refuse("envoi trop lourd" if too_large else "demande refusée", status)
            return None
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            self._refuse("demande illisible", HTTPStatus.BAD_REQUEST)
            return None
        return body

    def _session_state(self) -> str:
        if not self.auth.claimed():
            return "new"
        return "open" if self.auth.valid(self._token()) else "locked"

    def _token(self) -> str:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            return ""
        return cookie.value if cookie else ""

    def _open(self, opening: Callable[[], str]) -> None:
        """Answer with a session cookie, or with the reason of the refusal."""
        try:
            self._json({}, cookie=opening())
        except ProviderError as error:
            self._refuse(str(error), HTTPStatus.FORBIDDEN)

    def _guarded(self, action: Callable[[], Payload]) -> None:
        """Run an action for a signed-in person only."""
        if not self.auth.valid(self._token()):
            self._refuse("session fermée", HTTPStatus.UNAUTHORIZED)
            return
        self._answer(action)

    def _answer(self, action: Callable[[], Payload]) -> None:
        """Run an action and send what it returns, or why it failed."""
        try:
            answer = action()
        except ProviderError as error:
            self._refuse(str(error), HTTPStatus.BAD_REQUEST)
        except (StoreError, OSError):
            LOG.exception("action failed")
            self._refuse("le Dashboard n'arrive pas à lire ou écrire ses données", HTTPStatus.INTERNAL_SERVER_ERROR)
        else:
            self._json(answer)

    def _finish_authorisation(self) -> None:
        """No session is asked: the browser may come back under another name of the machine. The state proves it."""
        try:
            self.dashboard.finish_authorisation(self.path)
            title, text = "Accès accordé", "Tu peux fermer cette page et revenir au Dashboard."
        except ProviderError as error:
            title, text = "Accès non accordé", str(error)
        self._say(title, text)

    def _listed(self, connection: str, ident: str) -> tuple[str, Download]:
        """A file of a connected service, with its name."""
        return ident.rpartition("/")[2], self.dashboard.download(connection, ident)

    def _open_file(self, path: str, find: Callable[[str, str], tuple[str, Download]]) -> None:
        """A file of the person, in a page of its own: what goes wrong is said there too."""
        connection, _, ident = path.partition("/")
        if not self.auth.valid(self._token()):
            self._say("Session fermée", "Ouvre d'abord ton Dashboard.", HTTPStatus.UNAUTHORIZED)
            return
        try:
            name, found = find(connection, unquote(ident))
        except ProviderError as error:
            self._say("Fichier non ouvert", str(error), HTTPStatus.NOT_FOUND)
            return
        with found.content:
            self._send_file(name, found)

    def _send_file(self, name: str, found: Download) -> None:
        """Send a file as it is read, whatever its weight."""
        kind = shown_as(name)
        place = "inline" if kind else "attachment"
        size = {} if found.size is None else {"Content-Length": str(found.size)}
        facts = {"Content-Disposition": f"{place}; filename*=UTF-8''{quote(name, safe='')}", **size}
        self._head(HTTPStatus.OK, kind or "application/octet-stream", facts)
        try:
            self.end_headers()
            shutil.copyfileobj(found.content, self.wfile)
        except ConnectionError:  # the person closed the page
            self.close_connection = True

    def _say(self, title: str, text: str, status: HTTPStatus = HTTPStatus.OK, head: str = "") -> None:
        """A page that only says something."""
        page = (
            '<!doctype html><html lang="fr" class="kit-gate"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width"><meta name="theme-color" content="#eef2fb">'
            f'{head}<title>{html.escape(title)}</title><script src="/boot.js"></script>'
            '<link rel="stylesheet" href="/page.css">'
            f'<main class="kit-gate-card"><h1>{html.escape(title)}</h1>'
            f"<p>{html.escape(sentence(text))}</p></main></html>"
        )
        self._send(status, page.encode(), f"{HTML}; charset=utf-8")

    def _refuse(self, reason: str, status: HTTPStatus) -> None:
        """Say why nothing was done: the exported page reads `erreur`, the screens of the kit `error`."""
        self._json({"error": reason, "erreur": reason}, status)

    def _asset(self, asset: Asset) -> None:
        headers = {"Cache-Control": KEPT if asset.lasting and urlsplit(self.path).query else NOT_KEPT}
        body = asset.body
        if self._takes_packed():
            headers["Content-Encoding"] = "gzip"
            body = asset.packed
        self._send(HTTPStatus.OK, body, f"{asset.kind}; charset=utf-8", headers)

    def _takes_packed(self) -> bool:
        return "gzip" in self.headers.get("Accept-Encoding", "")

    def _json(self, content: Payload, status: HTTPStatus = HTTPStatus.OK, cookie: str | None = None) -> None:
        headers = {}
        if cookie is not None:
            life = SESSION_SECONDS if cookie else 0
            headers["Set-Cookie"] = f"{COOKIE}={cookie}; Path=/; Max-Age={life}; HttpOnly; SameSite=Strict"
        body = json.dumps(content, ensure_ascii=False).encode()
        if len(body) >= PACKED_FROM and self._takes_packed():
            headers["Content-Encoding"] = "gzip"
            body = gzip.compress(body, PACKING, mtime=0)
        self._send(status, body, "application/json; charset=utf-8", headers)

    def _head(self, status: HTTPStatus, kind: str, headers: dict[str, str]) -> None:
        """What every answer says first."""
        self.send_response(status)
        for name, value in {**SECURITY_HEADERS, "Cache-Control": NOT_KEPT, **headers, "Content-Type": kind}.items():
            self.send_header(name, value)

    def _send(self, status: HTTPStatus, body: bytes, kind: str, headers: dict[str, str] | None = None) -> None:
        self._head(status, kind, {**(headers or {}), "Content-Length": str(len(body))})
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:  # the person left the page: there is nobody to answer, and nothing to report
            self.close_connection = True


def _within(path: str) -> str:
    """The address of a screen or a file of the kit, wherever its screens are."""
    return path.removeprefix(SETTINGS) or "/" if path == SETTINGS or path.startswith(f"{SETTINGS}/") else path


def build_server(
    dashboard: Dashboard,
    auth: Auth,
    address: tuple[str, int],
    pictures: dict[str, Asset] | None = None,
    engine: Engine | None = None,
) -> ThreadingHTTPServer:
    """A server ready to run for one dashboard; the demonstration brings pictures of its own."""
    made = assets()
    page = PageService(dashboard, version_of(made), only_settings=engine is not None)
    parts = {
        "dashboard": dashboard,
        "auth": auth,
        "files": {**web_files(), **logo_files(dashboard)},
        "assets": {**made, **(pictures or {})},
        "reads": page.reads(),
        "note": page.note,
        "actions": {**actions(dashboard), **page.writes()},
        "engine": engine,
    }
    return ThreadingHTTPServer(address, type("BoundHandler", (Handler,), parts))
