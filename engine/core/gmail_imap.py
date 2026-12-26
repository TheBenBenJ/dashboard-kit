"""IMAP connection to Gmail for the Dashboard's collectors, which only read.

On the Mac: the app password of the keychain (gmail key: `adresse`, `mot_de_passe`). On the Linux server: the OAuth
grant of the account's applications, without a password (XOAUTH2; gmail key: `adresse`, `app`, `token`), the same as the
mail sorting's. The keys of that secret are the format stored in the keychain and in the secret files: they keep their
French names.
"""

from __future__ import annotations

import imaplib
import json
import urllib.parse
import urllib.request
from typing import Any

GMAIL_HOST = "imap.gmail.com"
GMAIL_PORT = 993
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
TOKEN_TIMEOUT_SECONDS = 30
DEFAULT_TIMEOUT_SECONDS = 30


def _access_token(credentials: dict[str, Any]) -> str:
    """Exchange the stored refresh token for a short-lived access token."""
    body = urllib.parse.urlencode(
        {**credentials["app"], **credentials["token"], "grant_type": "refresh_token"}
    ).encode()
    request = urllib.request.Request(OAUTH_TOKEN_URL, data=body)
    with urllib.request.urlopen(request, timeout=TOKEN_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())["access_token"]


def connect(credentials: dict[str, Any], timeout: float = DEFAULT_TIMEOUT_SECONDS) -> imaplib.IMAP4_SSL:
    """An authenticated IMAP session, whichever of the two forms of the gmail key is given."""
    mailbox = imaplib.IMAP4_SSL(GMAIL_HOST, GMAIL_PORT, timeout=timeout)
    if "token" in credentials:
        token = _access_token(credentials)
        sasl = f"user={credentials['adresse']}\x01auth=Bearer {token}\x01\x01".encode()
        mailbox.authenticate("XOAUTH2", lambda _: sasl)
    else:
        mailbox.login(credentials["adresse"], credentials["mot_de_passe"])
    return mailbox
