"""The one door to the web for the providers: time limits, bounded answers, and errors a person can read."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, BinaryIO

from kit.contract import ProviderError

TIMEOUT_SECONDS = 20
MAX_BYTES = 20_000_000
USER_AGENT = "dashboard-kit/0.1"
MESSAGES = {
    401: "accès refusé : la clé ou le mot de passe n'est pas bon",
    403: "accès interdit : ce compte ou cette clé n'a pas le droit",
    404: "adresse introuvable",
    429: "trop de demandes, réessaie plus tard",
}


@dataclass(frozen=True, slots=True)
class Request:
    """One HTTP request; `body` is sent as is, `headers` may hold a credential."""

    url: str
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    timeout: float = TIMEOUT_SECONDS


class HttpFailure(ProviderError):
    """An answer other than a success; `status` is 0 when the server did not answer."""

    def __init__(self, message: str, status: int = 0, body: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect, but never carries a credential to another host."""

    def redirect_request(self, req: urllib.request.Request, *details: Any) -> urllib.request.Request | None:
        """Called with (file, code, message, headers, new address)."""
        following = super().redirect_request(req, *details)
        if following and urllib.parse.urlsplit(following.full_url).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for name in [name for name in following.headers if name.lower() in ("authorization", "x-api-key")]:
                following.remove_header(name)
        return following


_OPENER = urllib.request.build_opener(_SameHostRedirects)


def host_of(url: str) -> str:
    """The host of an address, for the messages: the path may hold a secret."""
    return urllib.parse.urlsplit(url).hostname or "adresse vide"


def basic_auth(user: str, password: str) -> str:
    """The value of an `Authorization` header for a user name and a password."""
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


@contextmanager
def _explained(host: str) -> Iterator[None]:
    """Say in a readable way why a server did not answer."""
    try:
        yield
    except urllib.error.HTTPError as error:
        detail = MESSAGES.get(error.code, f"erreur {error.code}")
        with error:
            body = error.read(MAX_BYTES).decode("utf-8", "replace")
        raise HttpFailure(f"{host} : {detail}", error.code, body) from error
    except TimeoutError as error:
        raise HttpFailure(f"{host} ne répond pas à temps") from error
    except (OSError, ValueError) as error:
        raise HttpFailure(f"{host} est injoignable") from error


def opened(request: Request) -> BinaryIO:
    """Send a request and return its answer, still to be read and closed; HttpFailure when it is refused."""
    if urllib.parse.urlsplit(request.url).scheme not in ("http", "https"):
        raise HttpFailure("l'adresse doit commencer par https:// ou http://")
    built = urllib.request.Request(
        request.url,
        data=request.body,
        method=request.method,
        headers={"User-Agent": USER_AGENT, **request.headers},
    )
    with _explained(host_of(request.url)):
        answer: BinaryIO = _OPENER.open(built, timeout=request.timeout)
    return answer


def send(request: Request) -> bytes:
    """Send a request and return the body; HttpFailure in every other case."""
    host = host_of(request.url)
    with opened(request) as answer, _explained(host):
        content = answer.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HttpFailure(f"{host} : réponse trop volumineuse")
    return content


def send_json(request: Request, *, may_be_empty: bool = False) -> Any:
    """Send a request and read its answer as JSON. `may_be_empty`: the service answers nothing when it has nothing."""
    content = send(request)
    if may_be_empty and not content:
        return {}
    try:
        return json.loads(content)
    except ValueError as error:
        raise HttpFailure(f"{host_of(request.url)} : réponse illisible") from error


def web_link(value: object) -> str:
    """The address given by a service when it is one the page may open, else nothing."""
    return value if isinstance(value, str) and value.startswith(("https://", "http://")) else ""


def with_query(url: str, **values: object) -> str:
    """The address with these query parameters; a list repeats its own."""
    query = urllib.parse.urlencode(values, doseq=True)
    return f"{url}?{query}" if query else url
