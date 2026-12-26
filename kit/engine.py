"""The program the page comes from, run by the kit with the data and the settings of one person.

`engine/` is a whole dashboard, edited here and checked by `engine/tools/verify.sh`. It runs in processes of its own:
a server that answers the kit alone, and a pass that reads the public sources and builds the page again. Everything it
writes, its home folder included, stays in the data folder of the kit; what makes it somebody's is there, never in the
program. `KIT_PROGRAM` names another folder, for a machine that has the program elsewhere: it is only read. `KIT_ADDONS`
names a folder of modules (`engine/core/addons.py`): screens and tasks one installation adds to the program without
changing it.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from kit.giving import OWNER, Giving

PROGRAM = Path(os.environ.get("KIT_PROGRAM") or Path(__file__).resolve().parent.parent / "engine")
ADDONS = os.environ.get("KIT_ADDONS", "")
GATE_HEADER = "X-Dashboard-Gate"
PASS_SECONDS = 600  # between two passes, as on the dashboard the program comes from
BUILD_SECONDS, STOP_SECONDS = 180, 5
LOOK_SECONDS = 2.0  # between two looks at the server and at what is due
PRIVATE_DIR = 0o700
PAGE = ("write_brief.py", "build_site.py")  # enough to show a page: a whole pass takes minutes the first time
# The collectors of the program that take what the kit gives, by capability.
READERS = {
    "calendar": ("collectors/agenda.py",),
    "mail": ("collectors/gmail.py",),
    "bank": ("collectors/gmail.py",),
    "health": ("collectors/strava.py", "collectors/health.py"),
    "weather": ("collectors/web.py",),
    "news": ("collectors/web.py",),
    "groceries": ("collectors/groceries.py",),
}
LOCK = "logs/.actualiser.verrou"  # held by whoever reads the sources of the program, its own passes included
ENVIRONMENT = "environment.json"
OWN_VARIABLES = ("DASHBOARD_", "TICKET", "HOME_SERVER_", "NOTIFICATIONS_", "AI_PROVIDER_")
LOG = logging.getLogger(__name__)


def is_installed(program: Path = PROGRAM) -> bool:
    """Whether the kit has the program: without it, the kit shows its own page."""
    return (program / "server.py").is_file()


def _free_port() -> int:
    """A port nobody listens to on this machine."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Engine:
    """The program of one data folder. `settings` is the address of the kit's own screens, which its menu leads to."""

    def __init__(self, folder: Path, settings: str, program: Path = PROGRAM, addons: str = ADDONS) -> None:
        self.data, self.config, self.given = folder / "data", folder / "config", folder / "given"
        self._home, self._machine = folder / "home", folder / "machine"
        self._settings, self._program, self._addons = settings, program, addons
        self._server: subprocess.Popen[bytes] | None = None
        self._pass: subprocess.Popen[bytes] | None = None
        self.key = secrets.token_urlsafe(32)
        self.port = 0
        self.giving: Giving | None = None  # what tells it the data and the settings of the kit
        self.gateway_url = ""  # where it asks the kit what is not a file: the AIs, what was heard
        self._told = ""  # the time zone the server was started with
        self._unread: set[str] = set()  # what was given and is not on the page yet

    @property
    def has_page(self) -> bool:
        """Whether a first page was built."""
        return (self.data / "output" / "brief.html").is_file()

    @property
    def _has_day(self) -> bool:
        return (self.data / "stores" / "jour.json").is_file()

    @property
    def is_answering(self) -> bool:
        """Whether the server of the program runs."""
        return self._server is not None and self._server.poll() is None

    def environment(self) -> dict[str, str]:
        """What the program is told: its folders, its address, and nothing of the machine it runs on."""
        kept = {name: value for name, value in os.environ.items() if not name.startswith(OWN_VARIABLES)}
        machine = self._machine
        return {
            **kept,
            **({"TZ": self.giving.zone, "DASHBOARD_TIMEZONE": self.giving.zone} if self.giving else {}),
            "DASHBOARD_CAR_BRIDGE": str(machine / "car"),
            "DASHBOARD_MAC_RELAY": str(machine / "relay"),
            "DASHBOARD_UPDATES_STATUS": str(machine / "updates.json"),
            "TICKETS_ROOT": str(machine / "tickets"),
            "TICKET_CLI": str(machine / "ticket"),
            "HOME_SERVER_SERVICES": str(machine / "services.json"),
            "HOME_SERVER_NOTIFICATIONS": str(machine / "notifications.json"),
            "NOTIFICATIONS_DIR": str(machine / "notifications"),
            "AI_PROVIDER_ENV": str(machine / "ai-provider.env"),
            **self._chosen(),
            "HOME": str(self._home),
            "PYTHONDONTWRITEBYTECODE": "1",
            "DASHBOARD_DATA": str(self.data),
            "DASHBOARD_CONFIG": str(self.config),
            "DASHBOARD_GIVEN": str(self.given),
            "DASHBOARD_ADDONS": self._addons,  # code: whoever installs the kit names it, never settings moved in
            "DASHBOARD_AROUND_URL": self.gateway_url,
            "DASHBOARD_AI_URL": self.gateway_url or "http://127.0.0.1:0",  # nobody answers there
            "DASHBOARD_HOST": "127.0.0.1",
            "DASHBOARD_PORT": str(self.port),
            "DASHBOARD_GATE_KEY": self.key,
            "DASHBOARD_SETTINGS_URL": self._settings,
        }

    def _chosen(self) -> dict[str, str]:
        """The other folders this installation gives the program (`environment.json` of its settings).

        What the kit decides comes after, and stays: the address and the key of the program are not to be chosen.
        """
        try:
            wanted = json.loads((self.config / ENVIRONMENT).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            LOG.warning("%s is unreadable: %s", self.config / ENVIRONMENT, error)
            return {}
        return {name: str(value) for name, value in wanted.items() if name.startswith(OWN_VARIABLES)}

    def prepare(self) -> None:
        """Make the folders, and give the settings that are not there yet: those of the person are never replaced."""
        for folder in (self.data, self.config, self.given, self._home, self._machine):
            folder.mkdir(mode=PRIVATE_DIR, parents=True, exist_ok=True)
        for example in (self._program / "config" / "example").glob("*.json"):
            if not (self.config / example.name).exists():
                shutil.copyfile(example, self.config / example.name)

    def _open(self, script: str, *options: str) -> subprocess.Popen[bytes]:
        """Start one of the scripts of the program; what it says goes to its own journal."""
        with (self._machine / "journal.log").open("ab") as journal:
            return subprocess.Popen(
                [sys.executable, script, *options],
                cwd=self._program,
                env=self.environment(),
                stdin=subprocess.DEVNULL,
                stdout=journal,
                stderr=journal,
                start_new_session=True,  # so that what a pass started stops with it
            )

    def _run(self, script: str, stop: threading.Event, limit: float = BUILD_SECONDS) -> None:
        """Run a script to its end, unless it lasts too long or the kit stops."""
        self._pass = self._open(script)
        end = time.monotonic() + limit
        while self._pass.poll() is None and time.monotonic() < end and not stop.wait(0.1):
            pass
        if self._pass.poll() is None:
            _end(self._pass)
        elif self._pass.returncode:
            LOG.warning("%s ended with %s: see %s", script, self._pass.returncode, self._machine / "journal.log")

    def _serve(self) -> None:
        """Keep the server up; it is started again when the person changed what it reads once, name or time zone."""
        told = self.giving.zone if self.giving else ""
        is_renamed = self.giving is not None and self.giving.introduce()
        if is_renamed:
            self._unread.add(OWNER)  # the page says it too
        if self._server and self.is_answering and (is_renamed or told != self._told):
            _end(self._server)
        if not self.is_answering:
            self._told = told
            self.port = _free_port()
            self._server = self._open("server.py")

    def _follow(self, stop: threading.Event) -> None:
        """Bring what the services of the kit just answered to the page, without waiting for the next pass."""
        self._unread |= self.giving.refresh() if self.giving else set()
        if not self._unread:
            return
        with self._turn() as is_free:
            if not is_free:
                return
            changed, self._unread = self._unread, set()
            scripts = (script for name, scripts in READERS.items() if name in changed for script in scripts)
            for script in dict.fromkeys(scripts):
                self._run(script, stop)
            if self.has_page:
                self._build(stop)

    @contextlib.contextmanager
    def _turn(self) -> Iterator[bool]:
        """Hold the lock of the passes; False when a pass the person started from the page holds it."""
        import fcntl  # noqa: PLC0415 - missing on Windows, where the program runs in Docker

        path = self.data / LOCK
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True

    def _build(self, stop: threading.Event, scripts: Iterable[str] = PAGE) -> None:
        for script in scripts:
            self._run(script, stop)

    def run(self, stop: threading.Event, is_paused: Callable[[], bool]) -> None:
        """Keep the server up and make the passes until `stop` is set."""
        self.prepare()
        due = 0.0
        while not stop.is_set():
            self._serve()
            if not self.has_page:  # the day of a dashboard that was moved in is written already
                self._build(stop, PAGE[-1:] if self._has_day else PAGE)
            self._follow(stop)
            if time.monotonic() >= due and not is_paused():
                due = time.monotonic() + PASS_SECONDS
                self._run("refresh.py", stop, PASS_SECONDS)
            stop.wait(LOOK_SECONDS)
        for process in (self._pass, self._server):
            if process and process.poll() is None:
                _end(process)


def _end(process: subprocess.Popen[bytes]) -> None:
    """Ask a process and those it started to stop, then stop them."""
    for order in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, order)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(STOP_SECONDS)
            return
