#!/usr/bin/env python3
"""Google access of the Dashboard away from the Mac (the Linux server): calendar, TV wishes and Drive files.

It goes through the Dashboard's grant (secrets google_oauth_app and google_dashboard, given by
mac/dashboard-authorize-google.py of the home-server repository). On the Mac the calendar goes through EventKit and the
Drive through Google Drive for desktop: this module is not used there.

The google_dashboard key is not google_taches_jeton: the Tasks synchronisation stays inert on the server until
the switch.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from typing import Any

from core.keychain_secrets import read_json_secret

OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
TOKEN_REFRESH_MARGIN_SECONDS = 60
DEFAULT_TOKEN_LIFETIME_SECONDS = 3600
TOKEN_TIMEOUT_SECONDS = 20
CALL_TIMEOUT_SECONDS = 30

_token_cache: dict[str, Any] = {"value": None, "expires_at": 0}


def access_token() -> str:
    """The access token, renewed a minute before it expires."""
    if _token_cache["value"] and time.time() < _token_cache["expires_at"] - TOKEN_REFRESH_MARGIN_SECONDS:
        return _token_cache["value"]
    app, grant = read_json_secret("google_oauth_app"), read_json_secret("google_dashboard")
    if not app or not grant:
        raise RuntimeError("accord Google du Dashboard absent")
    body = urllib.parse.urlencode(
        {
            "client_id": app["client_id"],
            "client_secret": app["client_secret"],
            "refresh_token": grant["refresh_token"],
            "grant_type": "refresh_token",
        }
    ).encode()
    request = urllib.request.Request(OAUTH_TOKEN_URL, data=body)
    with urllib.request.urlopen(request, timeout=TOKEN_TIMEOUT_SECONDS) as response:
        answer = json.loads(response.read())
    expires_in = answer.get("expires_in", DEFAULT_TOKEN_LIFETIME_SECONDS)
    _token_cache.update(value=answer["access_token"], expires_at=time.time() + expires_in)
    return _token_cache["value"]


def call(url: str, method: str = "GET", body: Any = None, **params: Any) -> Any:
    """One JSON call to the Google APIs; keyword arguments go into the address; an empty answer gives {}."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": "Bearer " + access_token(), **({"Content-Type": "application/json"} if data else {})}
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=CALL_TIMEOUT_SECONDS) as response:
        raw = response.read()
    return json.loads(raw) if raw else {}
