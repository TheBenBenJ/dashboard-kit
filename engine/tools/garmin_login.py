#!/usr/bin/env python3
"""One-time Garmin Connect login for the Dashboard.

  .venv-garmin/bin/python tools/garmin_login.py

Asks for the e-mail, the password (hidden input), then the validation code when Garmin sends one. The password is stored
nowhere: only the session tokens are kept, in ~/.config/dashboard/garmin (outside iCloud and the project, readable by
the owner only). They last about a year; run this script again when they expire.
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

from garminconnect import Garmin

TOKENS_DIR = Path("~/.config/dashboard/garmin").expanduser()
PRIVATE_DIR_MODE = 0o700  # owner only: the folder holds Garmin session tokens
PRIVATE_FILE_MODE = 0o600


def main() -> None:
    """Log in to Garmin Connect interactively (MFA included) and store the tokens, owner-only."""
    TOKENS_DIR.mkdir(parents=True, exist_ok=True)
    TOKENS_DIR.parent.chmod(PRIVATE_DIR_MODE)
    TOKENS_DIR.chmod(PRIVATE_DIR_MODE)
    email = input("E-mail Garmin Connect : ").strip()
    password = getpass.getpass("Mot de passe Garmin Connect : ")
    client = Garmin(
        email=email, password=password, prompt_mfa=lambda: input("Code de validation reçu par Garmin : ").strip()
    )
    client.login(tokenstore=str(TOKENS_DIR))
    try:
        client.client.dump(str(TOKENS_DIR))
    except Exception:  # noqa: BLE001  # best effort: the tokens were already stored by the login itself
        pass
    for f in TOKENS_DIR.iterdir():
        f.chmod(PRIVATE_FILE_MODE)
    name = client.get_full_name() if hasattr(client, "get_full_name") else email
    sys.stdout.write(f"Connecté : {name}. Jetons enregistrés dans {TOKENS_DIR}.\n")


if __name__ == "__main__":
    main()
