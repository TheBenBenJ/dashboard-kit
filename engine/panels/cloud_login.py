#!/usr/bin/env python3
"""Sign the routines' cloud agents in again from the Dashboard, without a terminal."""

from __future__ import annotations

import fcntl
import json
import os
import pty
import re
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HOME = Path(os.environ.get("HOME") or Path.home())
CLAUDE = os.environ.get("DASHBOARD_CLAUDE") or str(HOME / ".local/bin/claude")
CODEX = os.environ.get("DASHBOARD_CODEX") or str(HOME / ".local/bin/codex")
LOGIN_LIMIT_S = 15 * 60
CHECK_TIMEOUT_S = 30
OUTPUT_MAX_CHARS = 20_000
TERMINAL_COLUMNS = 2000
TERMINAL_ROWS = 50
READ_CHUNK_BYTES = 4096
CODE_MAX_CHARS = 512
ACTIONS = ("demarrer", "code", "annuler", "etat")

STARTING, WAITING, CONNECTED, FAILED, EXPIRED, CANCELLED = (
    "demarrage",
    "en_attente",
    "connecte",
    "echec",
    "expire",
    "annule",
)
FINISHED = (CONNECTED, FAILED, EXPIRED, CANCELLED)
_HYPERLINK_RE = re.compile(r"\x1b\]8;[^;\x07\x1b]*;([^\x07\x1b]*)(?:\x07|\x1b\\)")
_ANSI_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
_LINK_RE = re.compile(r"https://[^\s\x07\x1b\"'<>]+")
_DEVICE_CODE_RE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4,5}\b")
_PASTED_CODE_RE = re.compile(r"^[A-Za-z0-9#_.~-]+$")


@dataclass(slots=True, frozen=True)
class AgentLogin:
    """How one agent signs in: its command, the link to pick in its output, and how a finished login is checked."""

    label: str
    command: tuple[str, ...]
    link_marker: str
    pastes_code: bool
    check: tuple[str, ...]


AGENTS = {
    "claude": AgentLogin(
        label="Claude",
        command=(CLAUDE, "auth", "login"),
        link_marker="/oauth/authorize",
        pastes_code=True,
        check=(CLAUDE, "auth", "status"),
    ),
    "codex": AgentLogin(
        label="Codex",
        command=(CODEX, "login", "--device-auth"),
        link_marker="/device",
        pastes_code=False,
        check=(CODEX, "login", "status"),
    ),
}


@dataclass(slots=True)
class LoginSession:
    """One running login: the process on its pseudo-terminal, what was read of its output, and where it stands."""

    agent: str
    process: subprocess.Popen | None = None
    terminal: int | None = None
    output: str = ""
    status: str = STARTING
    link: str = ""
    device_code: str = ""
    message: str = ""
    started: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def to_dict(self) -> dict[str, Any]:
        """The state served to the page (French wire keys read by src/js)."""
        return {
            "agent": self.agent,
            "libelle": AGENTS[self.agent].label,
            "etat": self.status,
            "lien": self.link,
            "code": self.device_code,
            "code_a_coller": AGENTS[self.agent].pastes_code,
            "message": self.message,
            "debut": int(self.started),
        }


_SESSIONS: dict[str, LoginSession] = {}
_SESSIONS_LOCK = threading.Lock()


def _agent(name: Any) -> str:
    if not isinstance(name, str) or name not in AGENTS:
        raise ValueError("agent inconnu : " + str(name)[:40])
    return name


def _clean(text: str) -> str:
    """Terminal output without its escape sequences, keeping the link of an OSC 8 hyperlink."""
    return _ANSI_RE.sub(" ", _HYPERLINK_RE.sub(lambda match: " " + match.group(1) + " ", text))


def _read_output(session: LoginSession) -> None:
    """Pick the link (and Codex's code) out of what the login prints, until the process closes its terminal."""
    login = AGENTS[session.agent]
    while True:
        try:
            chunk = os.read(session.terminal, READ_CHUNK_BYTES)
        except OSError:
            break
        if not chunk:
            break
        with session.lock:
            session.output = (session.output + _clean(chunk.decode("utf-8", "replace")))[-OUTPUT_MAX_CHARS:]
            links = [link for link in _LINK_RE.findall(session.output) if login.link_marker in link]
            session.link = session.link or (links[0] if links else "")
            codes = [] if login.pastes_code else _DEVICE_CODE_RE.findall(session.output)
            session.device_code = session.device_code or (codes[0] if codes else "")
            if session.status == STARTING and session.link and (login.pastes_code or session.device_code):
                session.status = WAITING
    _finish(session)


def _signed_in(agent: str) -> bool:
    """The agent's own status command says the routines' account is signed in."""
    try:
        done = subprocess.run(
            AGENTS[agent].check,
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode:
        return False
    if agent != "claude":
        return True
    try:
        return bool(json.loads(done.stdout).get("loggedIn"))
    except (ValueError, AttributeError):
        return False


def _finish(session: LoginSession) -> None:
    """Once the login process ended: connected only when it succeeded and the agent's status confirms it."""
    code = session.process.wait() if session.process else 1
    if session.terminal is not None:
        try:
            os.close(session.terminal)
        except OSError:
            pass
    with session.lock:
        if session.status in FINISHED:
            return
    connected = code == 0 and _signed_in(session.agent)
    with session.lock:
        if session.status in FINISHED:
            return
        session.status = CONNECTED if connected else FAILED
        session.message = (
            AGENTS[session.agent].label + " est reconnecté."
            if connected
            else "La connexion n’a pas abouti (code " + str(code) + "). Recommencer depuis le début."
        )


def _spawn(session: LoginSession) -> None:
    """Start the login command on a wide pseudo-terminal, in a folder of its own."""
    terminal, child = pty.openpty()
    fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", TERMINAL_ROWS, TERMINAL_COLUMNS, 0, 0))
    env = dict(os.environ, BROWSER="true", NO_COLOR="1", TERM="dumb")
    try:
        session.process = subprocess.Popen(
            AGENTS[session.agent].command,
            stdin=child,
            stdout=child,
            stderr=child,
            cwd=tempfile.gettempdir(),
            env=env,
            start_new_session=True,
            close_fds=True,
        )
    except OSError:
        os.close(terminal)
        raise
    finally:
        os.close(child)
    session.terminal = terminal
    threading.Thread(target=_read_output, args=(session,), daemon=True).start()


def _stop(session: LoginSession, status: str, message: str) -> None:
    with session.lock:
        if session.status in FINISHED:
            return
        session.status, session.message = status, message
    if session.process and session.process.poll() is None:
        session.process.kill()


def _expire_if_late(session: LoginSession, now: float) -> None:
    if session.status not in FINISHED and now - session.started > LOGIN_LIMIT_S:
        _stop(session, EXPIRED, "Délai de 15 minutes dépassé : recommencer.")


def start(agent: Any) -> dict[str, Any]:
    """Start a login for this agent, or return the one already waiting (a second click never starts two)."""
    name = _agent(agent)
    with _SESSIONS_LOCK:
        current = _SESSIONS.get(name)
        if current:
            _expire_if_late(current, time.time())
        if current and current.status not in FINISHED:
            return current.to_dict()
        session = LoginSession(agent=name)
        try:
            _spawn(session)
        except OSError as error:
            raise OSError(AGENTS[name].label + " introuvable sur le serveur") from error
        _SESSIONS[name] = session
    return session.to_dict()


def submit_code(agent: Any, code: Any) -> dict[str, Any]:
    """Give the code the sign-in page showed to the waiting Claude login."""
    name = _agent(agent)
    session = _SESSIONS.get(name)
    if not (session and session.status == WAITING and AGENTS[name].pastes_code and session.terminal is not None):
        raise ValueError("aucune connexion n’attend de code : recommencer")
    text = code.strip() if isinstance(code, str) else ""
    if not (0 < len(text) <= CODE_MAX_CHARS and _PASTED_CODE_RE.match(text)):
        raise ValueError("code illisible : copier tout le code affiché après la connexion")
    with session.lock:
        session.message = "Code envoyé, vérification…"
    os.write(session.terminal, text.encode() + b"\r")
    return session.to_dict()


def cancel(agent: Any) -> dict[str, Any]:
    """Stop a waiting login: the current sign-in stays as it was."""
    name = _agent(agent)
    session = _SESSIONS.get(name)
    if not session:
        return LoginSession(agent=name, status=CANCELLED).to_dict()
    _stop(session, CANCELLED, "Connexion abandonnée : rien n’a changé.")
    return session.to_dict()


def state(agent: Any) -> dict[str, Any]:
    """Where this agent's last login stands (polled by the sheet every few seconds)."""
    name = _agent(agent)
    session = _SESSIONS.get(name)
    if not session:
        return LoginSession(agent=name, status="").to_dict()
    _expire_if_late(session, time.time())
    with session.lock:
        return session.to_dict()


def answer(body: dict[str, Any]) -> dict[str, Any]:
    """POST /systeme/reconnexion {"agent", "action": demarrer | code | annuler | etat, "code"}."""
    action = body.get("action")
    if action not in ACTIONS:
        raise ValueError("action inconnue : " + str(action)[:40])
    if action == "demarrer":
        return start(body.get("agent"))
    if action == "code":
        return submit_code(body.get("agent"), body.get("code"))
    if action == "annuler":
        return cancel(body.get("agent"))
    return state(body.get("agent"))


if __name__ == "__main__":
    sys.stdout.write(
        json.dumps(state(sys.argv[1] if len(sys.argv) > 1 else "claude"), ensure_ascii=False, indent=2) + "\n"
    )
