"""Who may open the dashboard: a setup code shown in the terminal, then a password and long sessions.

The page shows mails and bank accounts and can choose a program to run: it is never open, even on a home network.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

from kit.contract import ProviderError
from kit.store import Store

AUTH_FILE, SESSIONS_FILE, SETUP_FILE = "auth.json", "sessions.json", "setup.json"
PASSWORD_MIN_CHARS = 8
SETUP_CODE_BYTES = 6  # typed by hand from another device: hexadecimal, 5 tries a minute
SESSION_SECONDS = 90 * 24 * 3600
FAILURES_ALLOWED = 5
LOCK_SECONDS = 60
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT).hex()


class Auth:
    """The password and the open sessions."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}
        self.setup_code = "" if self.claimed() else self._setup_code()

    def _setup_code(self) -> str:
        """The code of the first opening, the same after a restart: the installer shows it from another process."""
        code = str(self._store.read(SETUP_FILE, {}).get("code") or "")
        if not code:
            code = secrets.token_hex(SETUP_CODE_BYTES)
            self._store.write(SETUP_FILE, {"code": code})
        return code

    def claimed(self) -> bool:
        """Whether the dashboard already has a password."""
        return bool(self._store.read(AUTH_FILE, {}))

    def claim(self, code: str, password: str, client: str) -> str:
        """Set the first password with the code shown in the terminal; returns a session."""
        with self._lock:
            self._check_rate(client)
            if self.claimed() or not self.setup_code:
                raise ProviderError("ce Dashboard a déjà un mot de passe")
            if not hmac.compare_digest(code.strip().encode(), self.setup_code.encode()):
                self._fail(client)
                raise ProviderError("ce code n'est pas le bon : reprends celui du terminal")
            self._set_password(password)
            self.setup_code = ""
            self._store.delete(SETUP_FILE)
            return self._open_session()

    def login(self, password: str, client: str) -> str:
        """Open a session with the password."""
        with self._lock:
            self._check_password(password, client)
            return self._open_session()

    def change_password(self, current: str, new: str, client: str) -> str:
        """Replace the password and close every other session."""
        with self._lock:
            self._check_password(current, client)
            self._set_password(new)
            self._store.write(SESSIONS_FILE, {})
            return self._open_session()

    def valid(self, token: str) -> bool:
        """Whether a session is open."""
        return bool(token) and self._store.read(SESSIONS_FILE, {}).get(_digest(token), 0) > time.time()

    def logout(self, token: str) -> None:
        """Close one session."""
        with self._lock:
            sessions = self._store.read(SESSIONS_FILE, {})
            sessions.pop(_digest(token), None)
            self._store.write(SESSIONS_FILE, sessions)

    def _set_password(self, password: str) -> None:
        if len(password) < PASSWORD_MIN_CHARS:
            raise ProviderError(f"il faut au moins {PASSWORD_MIN_CHARS} caractères")
        salt = secrets.token_hex(16)
        self._store.write(AUTH_FILE, {"salt": salt, "hash": _hash(password, salt)})

    def _check_password(self, password: str, client: str) -> None:
        self._check_rate(client)
        saved = self._store.read(AUTH_FILE, {})
        if not saved or not hmac.compare_digest(_hash(password, saved["salt"]), saved["hash"]):
            self._fail(client)
            raise ProviderError("mot de passe incorrect")
        self._failures.pop(client, None)

    def _open_session(self) -> str:
        now, token = time.time(), secrets.token_urlsafe(32)
        sessions = {key: end for key, end in self._store.read(SESSIONS_FILE, {}).items() if end > now}
        self._store.write(SESSIONS_FILE, {**sessions, _digest(token): now + SESSION_SECONDS})
        return token

    def _fail(self, client: str) -> None:
        self._failures.setdefault(client, []).append(time.time())

    def _check_rate(self, client: str) -> None:
        recent = [moment for moment in self._failures.get(client, []) if time.time() - moment < LOCK_SECONDS]
        self._failures[client] = recent
        if len(recent) >= FAILURES_ALLOWED:
            raise ProviderError("trop d'essais : attends une minute")
