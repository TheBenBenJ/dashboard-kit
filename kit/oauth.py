"""Access granted on the provider's own site (OAuth 2.0 with PKCE), with the application the person created there.

The address the provider comes back to is always the machine itself. When the browser runs elsewhere (a phone, another
computer), that page cannot open: the person pastes its address in the assistant instead, which gives the same result.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any

from kit.contract import OAuth, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query

STATE_LIFE_SECONDS = 1800  # creating an application at the provider's takes a while
EXPIRY_MARGIN_SECONDS = 60
DEFAULT_LIFE_SECONDS = 3600
REFUSED = (400, 401)


@dataclass(frozen=True, slots=True)
class Pending:
    """An authorisation waiting for the provider's answer."""

    connection: str
    verifier: str
    redirect: str
    created: float
    scope: str = ""


@dataclass(frozen=True, slots=True)
class Client:
    """The application created by the person at the provider's."""

    id: str
    secret: str


class AccessLost(ProviderError):
    """The service no longer recognises the access granted: only the person can grant it again."""


class Authorisations:
    """The authorisations under way, each known by a single-use random state."""

    def __init__(self) -> None:
        self._pending: dict[str, Pending] = {}
        self._lock = threading.Lock()

    def start(self, connection: str, oauth: OAuth, client: Client, redirect: str, scope: str = "") -> str:
        """The address to open to grant the access; `scope` when more is asked than the screens need."""
        scope = scope or oauth.scope
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        with self._lock:
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if now - v.created < STATE_LIFE_SECONDS}
            self._pending[state] = Pending(connection, verifier, redirect, now, scope)
        return with_query(
            oauth.authorize_url,
            client_id=client.id,
            redirect_uri=redirect,
            response_type="code",
            scope=scope,
            state=state,
            code_challenge=challenge,
            code_challenge_method="S256",
            **oauth.params,
        )

    def answer(self, address: str) -> tuple[Pending, str]:
        """The waiting authorisation and the code carried by the address the provider came back to."""
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(address.strip()).query)
        state, code = query.get("state", [""])[0], query.get("code", [""])[0]
        with self._lock:
            pending = self._pending.pop(state, None)
        if pending is None or time.time() - pending.created > STATE_LIFE_SECONDS:
            raise ProviderError("cette autorisation n'est plus valable : relance-la depuis la connexion")
        if not code:
            raise ProviderError("l'accès n'a pas été accordé")
        return pending, code


def _exchange(oauth: OAuth, client: Client, values: dict[str, str]) -> dict[str, Any]:
    # An application without a secret (PKCE alone, as at Spotify's) must not send an empty one.
    form = {"client_id": client.id, **({"client_secret": client.secret} if client.secret else {}), **values}
    answer = send_json(
        Request(
            oauth.token_url,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=urllib.parse.urlencode(form).encode(),
        )
    )
    life = int(answer.get("expires_in") or DEFAULT_LIFE_SECONDS)
    return {**answer, "expires_at": time.time() + life - EXPIRY_MARGIN_SECONDS}


def redeem(oauth: OAuth, client: Client, pending: Pending, code: str) -> dict[str, Any]:
    """Exchange the code for the tokens to keep."""
    values = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": pending.verifier,
        "redirect_uri": pending.redirect,
    }
    try:
        token = _exchange(oauth, client, values)
    except HttpFailure as error:
        if error.status in REFUSED:
            raise ProviderError("accès refusé : vérifie les identifiants de l'application") from error
        raise
    if not token.get("refresh_token"):
        raise ProviderError("l'autorisation est incomplète : relance-la et accepte tous les accès demandés")
    return {"scope": pending.scope, **token}  # a site that grants all that was asked may leave it unsaid


def refreshed(oauth: OAuth, client: Client, token: dict[str, Any]) -> dict[str, Any]:
    """A token still valid: the same one, or a new one when it is about to expire."""
    if token.get("access_token") and time.time() < float(token.get("expires_at") or 0):
        return token
    values = {"grant_type": "refresh_token", "refresh_token": str(token.get("refresh_token") or "")}
    try:
        return {**token, **_exchange(oauth, client, values)}
    except HttpFailure as error:
        if error.status in REFUSED:
            raise AccessLost("l'accès a expiré ou a été retiré : autorise-le à nouveau") from error
        raise
