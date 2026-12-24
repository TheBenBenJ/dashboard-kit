"""The web server: the page's files, its JSON actions, and the address the OAuth providers come back to."""

from __future__ import annotations

import html
import json
import logging
import mimetypes
from collections.abc import Callable
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kit.auth import SESSION_SECONDS, Auth
from kit.connections import Draft
from kit.contract import LOGOS, ProviderError
from kit.dashboard import Dashboard
from kit.inbox import PREFIX
from kit.page.assembly import HTML, Asset, assets, version_of
from kit.page.service import PageService
from kit.store import StoreError

WEB = Path(__file__).resolve().parent.parent / "web"
COOKIE = "dashboard_kit_session"
# A page of another site cannot add this header without the browser asking the server first, which it never allows.
GUARD_HEADER = "X-Dashboard-Kit"
MAX_BODY_BYTES = 12_000_000  # a bank export of several years
CALLBACK = "/oauth/callback"
SECURITY_HEADERS = {
    # The pictures of the news and the logos come from other sites; nothing else does.
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
NOT_KEPT, KEPT = "no-store", "public, max-age=31536000, immutable"
KINDS = {".woff2": "font/woff2"}  # the types the older Pythons do not know
LOG = logging.getLogger(__name__)
Payload = dict[str, Any]


def web_files() -> dict[str, Path]:
    """The files the server may send, by address: nothing outside `web/` can be asked."""
    files = {f"/{path.relative_to(WEB).as_posix()}": path for path in WEB.rglob("*") if path.is_file()}
    return {**files, "/": WEB / "index.html"}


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

    def done(result: object = None, **values: Any) -> Payload:
        return values

    return {
        "/api/test": lambda body: {"message": dashboard.test(Draft.from_payload(body))},
        "/api/detect": lambda body: {"found": dashboard.found(str(body.get("capability")))},
        "/api/connections/save": lambda body: {
            "id": dashboard.save(Draft.from_payload(body), str(body.get("prepared") or ""), body.get("schedule"))
        },
        "/api/prepared/delete": lambda body: done(dashboard.connections.forget_prepared(str(body.get("id")))),
        "/api/connections/mute": lambda body: done(
            dashboard.mute(str(body.get("id")), muted=body.get("muted") is True)
        ),
        "/api/connections/delete": lambda body: done(dashboard.connections.delete(str(body.get("id")))),
        "/api/authorise": lambda body: {"url": dashboard.authorise(str(body.get("id")))},
        "/api/authorise/finish": lambda body: {"id": dashboard.finish_authorisation(str(body.get("address")))},
        "/api/refresh": lambda _: done(dashboard.collector.refresh_all()),
        "/api/preferences": lambda body: done(dashboard.save_preferences(body)),
        "/api/run": lambda body: done(dashboard.run(str(body.get("id")))),
        "/api/schedule": lambda body: done(
            dashboard.plan([str(ident) for ident in body.get("ids") or []], body.get("schedule"))
        ),
        "/api/routines/try": lambda body: {"text": dashboard.try_routine(body)},
        "/api/routines/save": lambda body: {"id": dashboard.save_routine(body)},
        "/api/routines/delete": lambda body: done(dashboard.delete_routine(str(body.get("id")))),
    }


class Handler(BaseHTTPRequestHandler):
    """One request. The class attributes are set by `build_server`."""

    dashboard: Dashboard
    auth: Auth
    files: dict[str, Path]
    assets: dict[str, Asset]
    reads: dict[str, Callable[[], Payload]]
    actions: dict[str, Callable[[Payload], Payload]]
    server_version = "dashboard-kit"
    sys_version = ""
    timeout = 60

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the addresses out of the journal: an OAuth answer carries a code."""

    def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
        """The page's files, its state, or the end of an authorisation."""
        path = urlsplit(self.path).path
        if path == "/api/session":
            self._json({"state": self._session_state()})
        elif path == "/api/state":
            self._guarded(self.dashboard.state)
        elif path in self.reads:
            self._guarded(self.reads[path])
        elif path == CALLBACK:
            self._finish_authorisation()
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

    def _receive(self, path: str) -> None:
        """No session is asked: the key in the address proves that the person gave it to their phone."""
        provider = self.dashboard.inbox.provider_of(path)
        body = self._body(is_allowed=bool(provider))
        if body is not None:
            self._answer(lambda: self.dashboard.receive(provider, body) or {})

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
        page = (
            '<!doctype html><html lang="fr" class="kit-gate"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width"><meta name="theme-color" content="#eef2fb">'
            f'<title>{html.escape(title)}</title><script src="/boot.js"></script>'
            '<link rel="stylesheet" href="/page.css">'
            f'<main class="kit-gate-card"><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p></main></html>'
        )
        self._send(HTTPStatus.OK, page.encode(), f"{HTML}; charset=utf-8")

    def _refuse(self, reason: str, status: HTTPStatus) -> None:
        """Say why nothing was done: the exported page reads `erreur`, the screens of the kit `error`."""
        self._json({"error": reason, "erreur": reason}, status)

    def _asset(self, asset: Asset) -> None:
        headers = {"Cache-Control": KEPT if asset.lasting and urlsplit(self.path).query else NOT_KEPT}
        is_packed = "gzip" in self.headers.get("Accept-Encoding", "")
        if is_packed:
            headers["Content-Encoding"] = "gzip"
        body = asset.packed if is_packed else asset.body
        self._send(HTTPStatus.OK, body, f"{asset.kind}; charset=utf-8", headers)

    def _json(self, content: Payload, status: HTTPStatus = HTTPStatus.OK, cookie: str | None = None) -> None:
        headers = {}
        if cookie is not None:
            life = SESSION_SECONDS if cookie else 0
            headers["Set-Cookie"] = f"{COOKIE}={cookie}; Path=/; Max-Age={life}; HttpOnly; SameSite=Strict"
        body = json.dumps(content, ensure_ascii=False).encode()
        self._send(status, body, "application/json; charset=utf-8", headers)

    def _send(self, status: HTTPStatus, body: bytes, kind: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in {**SECURITY_HEADERS, "Cache-Control": NOT_KEPT, **(headers or {})}.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:  # the person left the page: there is nobody to answer, and nothing to report
            self.close_connection = True


def build_server(
    dashboard: Dashboard, auth: Auth, address: tuple[str, int], pictures: dict[str, Asset] | None = None
) -> ThreadingHTTPServer:
    """A server ready to run for one dashboard; the demonstration brings pictures of its own."""
    made = assets()
    page = PageService(dashboard, version_of(made))
    parts = {
        "dashboard": dashboard,
        "auth": auth,
        "files": {**web_files(), **logo_files(dashboard)},
        "assets": {**made, **(pictures or {})},
        "reads": page.reads(),
        "actions": {**actions(dashboard), **page.writes()},
    }
    return ThreadingHTTPServer(address, type("BoundHandler", (Handler,), parts))
