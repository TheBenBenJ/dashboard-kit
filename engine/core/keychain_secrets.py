#!/usr/bin/env python3
"""The Dashboard's secrets: the macOS Keychain, never a project file, never iCloud.

On a Linux server (no Keychain) each secret is one mode-600 file in `~/.config/dashboard/secrets` of the account.
Callers read a secret by its name (`gmail`, `strava_jeton`, ...) and never care where it lives.

The command words below are French on purpose: `setup.sh` and the README call them.

  python3 core/keychain_secrets.py set gmail      # asks the address then the application password (hidden input)
  python3 core/keychain_secrets.py set strava     # asks client_id and client_secret, then opens the authorization
  python3 core/keychain_secrets.py set google <key.json>  # read-only Google service account (Freelance Sheet); the
                                                          # file can be deleted afterwards
  python3 core/keychain_secrets.py set google_taches  # OAuth "desktop application" client (client_id, client_secret),
                                                      # then the Google Tasks authorization in the browser
  python3 core/keychain_secrets.py etat           # says what is configured, never shows a value
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import http.server
import json
import logging
import os
import secrets
import subprocess
import sys
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from core.logging_setup import cli_emit

logger = logging.getLogger(__name__)

SERVICE = "dashboard"
IS_MAC = sys.platform == "darwin"
SECRETS_DIR = Path("~/.config/dashboard/secrets").expanduser()
TOKEN_REQUEST_TIMEOUT_SECONDS = 20
OAUTH_LISTENER_TIMEOUT_SECONDS = 5  # an idle connection opened ahead by the browser must not block the listener
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TASKS_SCOPE = "https://www.googleapis.com/auth/tasks"
STRAVA_AUTHORIZE_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
PRIVATE_DIRECTORY_MODE = 0o700  # owner only: the folder holds OAuth tokens
PRIVATE_FILE_MODE = 0o600  # owner read/write only
HTTP_OK = 200
PKCE_VERIFIER_BYTES = 48
OAUTH_STATE_BYTES = 16
STRAVA_SCOPE = "read,activity:read_all"
STRAVA_REDIRECT_URI = "http://localhost/echange"
SERVICE_ACCOUNT_FIELDS = ("client_email", "private_key", "token_uri")
SET_GOOGLE_ARGC = 3  # set google <service-account key file>
# What `etat` reports, in this order.
STATUS_SECRETS = (
    "gmail",
    "strava_app",
    "strava_jeton",
    "google",
    "keep_notes",
    "google_oauth_app",
    "google_taches_jeton",
)


def read_secret(name: str) -> str | None:
    """The secret called `name`, or None when it is missing, empty or unreadable."""
    if not IS_MAC:
        secret_path = Path(SECRETS_DIR) / name
        if not secret_path.exists():
            return None
        try:
            return secret_path.read_text(encoding="utf-8").strip() or None
        except OSError as error:
            logger.warning("secrets store read failed (%s): %s", name, error)
            return None
    result = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"], capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else None


def write_secret(name: str, value: str) -> None:
    """Store (or replace) the secret `name`; used for renewed tokens and for the Keep copy as well."""
    if not IS_MAC:  # the file is replaced in one step, so a reader never sees half a secret
        secrets_dir = Path(SECRETS_DIR)
        secrets_dir.mkdir(mode=PRIVATE_DIRECTORY_MODE, parents=True, exist_ok=True)
        temporary = secrets_dir / f".{name}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        with os.fdopen(os.open(temporary, flags, PRIVATE_FILE_MODE), "w", encoding="utf-8") as file:
            file.write(value)
        temporary.replace(secrets_dir / name)
        return
    subprocess.run(
        ["security", "add-generic-password", "-U", "-s", SERVICE, "-a", name, "-w", value],
        check=True,
        capture_output=True,
    )


def read_json_secret(name: str) -> Any:
    """The secret `name` decoded as JSON, or None when it is missing or not valid JSON."""
    value = read_secret(name)
    if not value:
        return None
    try:
        return json.loads(value)
    except (json.JSONDecodeError, ValueError) as error:
        logger.warning("invalid JSON in secret %s: %s", name, type(error).__name__)
        return None


def _post_form(url: str, fields: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode())
    with urllib.request.urlopen(request, timeout=TOKEN_REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode())


def _redirect_catcher(received: dict[str, str]) -> type[http.server.BaseHTTPRequestHandler]:
    """A request handler that copies the query of Google's redirect into `received` and thanks the user."""

    class Catcher(http.server.BaseHTTPRequestHandler):
        """One-shot listener for the OAuth redirect of the browser sign-in."""

        timeout = OAUTH_LISTENER_TIMEOUT_SECONDS

        def do_GET(self) -> None:
            """Keep the query Google redirects to and tell the user the tab can be closed."""
            received.update(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            self.send_response(HTTP_OK)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"C'est bon, tu peux fermer cet onglet.")

        def log_message(self, *args: Any) -> None:
            """Silence the HTTP server's per-request log line on stderr."""
            pass

    return Catcher


def _google_tasks_authorization_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    return (
        GOOGLE_AUTHORIZE_URL
        + "?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": GOOGLE_TASKS_SCOPE,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
    )


def _say(text: str) -> None:
    """Write one line of the interactive command's interface (stdout, flushed so a prompt never lags behind)."""
    cli_emit(text, flush=True)


def authorize_google_tasks(app: dict[str, str]) -> None:
    """Authorize Google Tasks for an OAuth "desktop application" client.

    Google comes back to a local port, so nothing has to be copied and pasted.
    """
    received: dict[str, str] = {}
    listener = http.server.HTTPServer(("127.0.0.1", 0), _redirect_catcher(received))
    redirect_uri = f"http://127.0.0.1:{listener.server_port}/"
    verifier, state = secrets.token_urlsafe(PKCE_VERIFIER_BYTES), secrets.token_urlsafe(OAUTH_STATE_BYTES)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = _google_tasks_authorization_url(app["client_id"], redirect_uri, state, challenge)
    _say(
        "\nJ'ouvre Google. Choisis ton compte et autorise l'accès à tes tâches (si Google dit qu'il n'a pas validé "
        f"cette application : Paramètres avancés, puis Accéder). Si rien ne s'ouvre :\n{url}"
    )
    webbrowser.open(url)
    while not (received.get("code") or received.get("error")):
        listener.handle_request()
    if received.get("state") != state or not received.get("code"):
        sys.exit("Autorisation refusée : " + received.get("error", "réponse invalide"))
    token = _post_form(
        GOOGLE_TOKEN_URL,
        {
            **app,
            "code": received["code"],
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    write_secret("google_oauth_app", json.dumps(app))
    write_secret("google_taches_jeton", json.dumps({"refresh_token": token["refresh_token"]}))
    _say("google_taches enregistré dans le trousseau : serveur.py synchronise dans la minute.")


def _set_gmail() -> None:
    address = input("Adresse Gmail : ").strip()
    password = getpass.getpass("Mot de passe d'application (16 caractères, espaces ignorés) : ").replace(" ", "")
    write_secret("gmail", json.dumps({"adresse": address, "mot_de_passe": password}))
    _say("gmail enregistré dans le trousseau.")


def _set_strava() -> None:
    client_id = input("Strava client_id : ").strip()
    client_secret = getpass.getpass("Strava client_secret : ").strip()
    write_secret("strava_app", json.dumps({"client_id": client_id, "client_secret": client_secret}))
    url = (
        STRAVA_AUTHORIZE_URL
        + "?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": STRAVA_REDIRECT_URI,
                "approval_prompt": "auto",
                "scope": STRAVA_SCOPE,
            }
        )
    )
    _say(
        "\nJe vais ouvrir Strava. Autorise l'accès, puis la page affichera une erreur : copie l'adresse complète "
        "de la barre (elle contient code=…)."
    )
    webbrowser.open(url)
    returned = input("Adresse complète : ").strip()
    code = urllib.parse.parse_qs(urllib.parse.urlparse(returned).query).get("code", [""])[0]
    token = _post_form(
        STRAVA_TOKEN_URL,
        {"client_id": client_id, "client_secret": client_secret, "code": code, "grant_type": "authorization_code"},
    )
    stored = {key: token[key] for key in ("refresh_token", "access_token", "expires_at")}
    write_secret("strava_jeton", json.dumps(stored))
    _say("strava enregistré dans le trousseau.")


def _set_google_service_account(key_path: str) -> None:
    account = json.loads(Path(key_path).read_text(encoding="utf-8"))
    if account.get("type") != "service_account" or not account.get("private_key") or not account.get("client_email"):
        sys.exit("Ce fichier n'est pas une clé de compte de service Google (type service_account).")
    write_secret("google", json.dumps({key: account[key] for key in SERVICE_ACCOUNT_FIELDS if key in account}))
    _say(f"google enregistré dans le trousseau. Partage le Sheet en lecture seule avec : {account['client_email']}")
    _say("Le fichier .json peut maintenant être effacé.")


def _set_google_tasks() -> None:
    app = read_json_secret("google_oauth_app") or {
        "client_id": input("Google client_id : ").strip(),
        "client_secret": getpass.getpass("Google client_secret : ").strip(),
    }
    authorize_google_tasks(app)


def _print_status() -> None:
    for name in STATUS_SECRETS:
        _say(f"{name}: {'configuré' if read_secret(name) else 'absent'}")


def main() -> None:
    """The command line (the output is the interface); anything else prints the help."""
    args = sys.argv[1:]
    if args[:2] == ["set", "gmail"]:
        _set_gmail()
    elif args[:2] == ["set", "strava"]:
        _set_strava()
    elif args[:2] == ["set", "google"] and len(args) == SET_GOOGLE_ARGC:
        _set_google_service_account(args[2])
    elif args[:2] == ["set", "google_taches"]:
        _set_google_tasks()
    elif args[:1] == ["etat"]:
        _print_status()
    else:
        _say(str(__doc__))


if __name__ == "__main__":
    main()
