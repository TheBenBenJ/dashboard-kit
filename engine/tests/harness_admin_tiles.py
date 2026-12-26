"""Shared helpers of the characterization tests of the admin-tile collectors (offline, deterministic).

Importing this module points the Dashboard data directory and the home directory at a throw-away folder BEFORE any
`core` import, pins the time zone to UTC, and offers what every collector test needs: loading a collector file under a
private module name, a frozen clock, a fake HTTP response, running `main()` with a command line while capturing what it
prints, and snapshotting the files it wrote.
"""

from __future__ import annotations

import atexit
import contextlib
import datetime
import email.message
import email.utils
import imaplib
import importlib.util
import io
import json
import os
import re
import runpy
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
_SANDBOX_DIR = tempfile.TemporaryDirectory(prefix="dashboard-collector-test-")
atexit.register(_SANDBOX_DIR.cleanup)
SANDBOX = Path(_SANDBOX_DIR.name)
HOME = SANDBOX / "home"
DATA = SANDBOX / "data"
HOME.mkdir()
DATA.mkdir()
os.environ["DASHBOARD_DATA"] = str(DATA)
os.environ["HOME"] = str(HOME)
os.environ["TZ"] = "UTC"
time.tzset()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def collector_file(name: str) -> Path:
    """collectors/<name>.py, or the same file from another folder (COLLECTOR_DIR) to compare an old version."""
    folder = os.environ.get("COLLECTOR_DIR")
    return Path(folder) / f"{name}.py" if folder else ROOT / "collectors" / f"{name}.py"


def load_module(path: Path, name: str) -> types.ModuleType:
    """Import a collector file under a private name, the way the old tests load scripts."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def frozen_datetime(now: datetime.datetime) -> types.SimpleNamespace:
    """A stand-in for the `datetime` module whose `now()`/`today()` always answer `now`."""

    class FrozenDatetime(datetime.datetime):
        """datetime whose now()/today() answer the frozen instant."""

        @classmethod
        def now(cls, tz: datetime.tzinfo | None = None) -> FrozenDatetime:
            """The frozen instant, in the requested time zone."""
            return cls.fromtimestamp(now.timestamp(), tz)

        @classmethod
        def today(cls) -> FrozenDatetime:
            """The frozen instant as a naive datetime."""
            return cls.fromtimestamp(now.timestamp())

    class FrozenDate(datetime.date):
        """date whose today() answers the frozen day."""

        @classmethod
        def today(cls) -> FrozenDate:
            """The frozen day."""
            return cls(now.year, now.month, now.day)

    namespace = types.SimpleNamespace(**{k: getattr(datetime, k) for k in dir(datetime) if not k.startswith("__")})
    namespace.datetime = FrozenDatetime
    namespace.date = FrozenDate
    return namespace


class FakeResponse(io.BytesIO):
    """What `urllib.request.urlopen` returns: a readable, closable context manager."""

    def __init__(self, body: bytes | str | dict | list, headers: dict[str, str] | None = None) -> None:
        if isinstance(body, str):
            body = body.encode("utf-8")
        elif not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        super().__init__(body)
        self.headers = headers or {}
        self.status = 200

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def run_main(module: types.ModuleType, *argv: str, entry: str = "main") -> dict[str, Any]:
    """Call `module.<entry>()` with `sys.argv`, return its result (or SystemExit code) and everything it printed."""
    out = io.StringIO()
    saved_argv = sys.argv
    sys.argv = [str(getattr(module, "__file__", "collector")), *argv]
    result: Any = None
    try:
        with contextlib.redirect_stdout(out):
            try:
                result = getattr(module, entry)()
            except SystemExit as exit_:
                result = f"exit:{exit_.code}"
    finally:
        sys.argv = saved_argv
    return {"result": result, "stdout": out.getvalue()}


def snapshot(folder: Path) -> dict[str, str]:
    """Relative path -> text of every file under `folder` (what a collector wrote)."""
    return {
        str(path.relative_to(folder)): path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def reset(folder: Path) -> None:
    """Empty a folder between scenarios."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)


def run_script(path: Path, *argv: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """Run a collector file as `python3 <path> <argv>` would (run_name `__main__`): exit code and printed text.

    With `now`, the script's own `import datetime` sees a clock frozen at that moment.
    """
    out = io.StringIO()
    saved_argv = sys.argv
    sys.argv = [str(path), *argv]
    code: Any = 0
    real_datetime = sys.modules["datetime"]
    if now is not None:
        sys.modules["datetime"] = frozen_datetime(now)  # type: ignore[assignment]
    try:
        with contextlib.redirect_stdout(out):
            try:
                runpy.run_path(str(path), run_name="__main__")
            except SystemExit as exit_:
                code = exit_.code
    finally:
        sys.argv = saved_argv
        sys.modules["datetime"] = real_datetime
    return {"code": code, "stdout": out.getvalue()}


def build_mail(
    *,
    sender: str,
    subject: str,
    date: str,
    html: str | None = None,
    text: str | None = None,
    message_ids: tuple[int, int] = (1, 1),
) -> dict[str, Any]:
    """A mail as the fake IMAP server stores it: raw bytes, header bytes and Gmail's thread and message ids."""
    message = email.message.EmailMessage()
    message["From"] = sender
    message["Subject"] = subject
    message["Date"] = date
    if html is not None:
        message.set_content(text or "", subtype="plain")
        message.add_alternative(html, subtype="html")
    else:
        message.set_content(text or "")
    raw = message.as_bytes()
    headers = raw.split(b"\n\n", 1)[0] + b"\n\n"  # non-ASCII headers are RFC 2047 encoded, as Gmail sends them
    return {
        "raw": raw,
        "headers": headers,
        "thread": message_ids[0],
        "id": message_ids[1],
        "sender": sender,
        "subject": subject,
    }


class FakeImap:
    """A read-only Gmail IMAP session over a list of mails; it filters FROM/SUBJECT like a real search.

    `search_failures`: substrings of a search criterion that make `search` raise imaplib.IMAP4.error.
    """

    def __init__(self, mails: list[dict[str, Any]], search_failures: tuple[str, ...] = ()) -> None:
        self.mails = mails
        self.search_failures = search_failures
        self.criteria: list[str] = []
        self.selected: list[str] = []
        self.fetches: list[tuple[bytes, str]] = []
        self.logged_out = False

    def select(self, mailbox: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        """Record the selected mailbox."""
        self.selected.append(mailbox)
        return "OK", [b"1"]

    def search(self, _charset: object, criterion: str) -> tuple[str, list[bytes]]:
        """Answer with the numbers of the mails matching the FROM and SUBJECT criteria."""
        self.criteria.append(criterion)
        if any(part in criterion for part in self.search_failures):
            raise imaplib.IMAP4.error("recherche refusée")
        sender = re.search(r'FROM "([^"]*)"', criterion)
        subject = re.search(r'SUBJECT "([^"]*)"', criterion)
        found = [
            str(number).encode()
            for number, mail in enumerate(self.mails, start=1)
            if (not sender or sender.group(1).lower() in mail["sender"].lower())
            and (not subject or subject.group(1).lower() in mail["subject"].lower())
        ]
        return "OK", [b" ".join(found)]

    def fetch(self, number: bytes, spec: str) -> tuple[str, list[Any]]:
        """Answer with the headers or the raw body of one fake mail."""
        self.fetches.append((number, spec))
        mail = self.mails[int(number) - 1]
        meta = f"{int(number)} (X-GM-THRID {mail['thread']} X-GM-MSGID {mail['id']} BODY[] {{1}}"
        meta = meta if "X-GM-THRID" in spec else f"{int(number)} (BODY[] {{1}}"
        body = mail["headers"] if "HEADER.FIELDS" in spec else mail["raw"]
        return "OK", [(meta.encode(), body), b")"]

    def logout(self) -> tuple[str, list[bytes]]:
        """Record the logout."""
        self.logged_out = True
        return "BYE", [b""]
