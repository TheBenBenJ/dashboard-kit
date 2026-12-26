"""HomeKit shortcuts (macOS Shortcuts) and the Linux-to-Mac relay mailbox."""

from __future__ import annotations

import json
import logging
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api.home.batteries import MAC_RELAY_DIR
from api.state import RECOVERABLE_ERRORS
from core.json_store import write_json_atomic
from core.paths import config_path, store_path

logger = logging.getLogger(__name__)

HOME_STATE: dict[str, Any] = {"list": None, "t_list": 0, "all": [], "state": None, "t_state": 0}
LOCK_HOME_STATE = threading.Lock()
UNEXPECTED_OUTPUT_ECHO_CHARS = 60  # how much of an unreadable relay answer the error repeats
HOME_RELAY_DIR = MAC_RELAY_DIR / "home"
HOME_LIST_FILE = store_path("maison-raccourcis.json", ensure=True)
HOME_READ_FILE = store_path("maison-lus.json", ensure=True)

HOME_LIST_CACHE_SECONDS = 60
HOME_STATE_CACHE_SECONDS = 30
RELAY_LIST_TIMEOUT_SECONDS = 25
RELAY_STATE_TIMEOUT_SECONDS = 45
RELAY_RUN_BASE_TIMEOUT_SECONDS = 75  # plus the delay between the two shortcuts
RELAY_ALIVE_MAX_AGE_SECONDS = 180  # the Mac touches "seen" regularly; older means it is asleep
RELAY_REPLY_MAX_AGE_SECONDS = 600
RELAY_POLL_SECONDS = 0.2
SHORTCUTS_LIST_TIMEOUT_SECONDS = 20
ACCESSORY_READ_TIMEOUT_SECONDS = 30
SHORTCUT_RUN_TIMEOUT_SECONDS = 60
BONJOUR_PROBE_TIMEOUT_SECONDS = 1.5
TCP_PROBE_TIMEOUT_SECONDS = 0.5
STDERR_TAIL_CHARS = 160
# What a state-reader shortcut writes for « on » and « off »; a lock reads « on » when locked.
ON_WORDS = frozenset({"1", "true", "vrai", "oui", "yes", "on", "verrouillé", "verrouillée", "secured", "locked"})
OFF_WORDS = frozenset(
    {"0", "false", "faux", "non", "no", "off", "déverrouillé", "déverrouillée", "unsecured", "unlocked"}
)


def home_relay_call(request: dict[str, Any], timeout: float) -> dict[str, Any] | None:
    """Forward a Home request from the Linux server to the Mac relay mailbox."""
    try:
        if time.time() - (HOME_RELAY_DIR / "seen").stat().st_mtime > RELAY_ALIVE_MAX_AGE_SECONDS:
            return None
        for reply_file in HOME_RELAY_DIR.glob("reply-*.json"):
            if time.time() - reply_file.stat().st_mtime > RELAY_REPLY_MAX_AGE_SECONDS:
                reply_file.unlink(missing_ok=True)
    except OSError:
        return None
    req_id = str(time.time_ns())
    tmp = HOME_RELAY_DIR / f".request-{req_id}"
    tmp.write_text(json.dumps({**request, "id": req_id}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(HOME_RELAY_DIR / f"request-{req_id}.json")
    reply_path, deadline = HOME_RELAY_DIR / f"reply-{req_id}.json", time.time() + timeout
    while time.time() < deadline:
        if reply_path.exists():
            data = json.loads(reply_path.read_text(encoding="utf-8"))
            reply_path.unlink(missing_ok=True)
            return data
        time.sleep(RELAY_POLL_SECONDS)
    (HOME_RELAY_DIR / f"request-{req_id}.json").unlink(missing_ok=True)
    return None


def home_config() -> dict[str, Any]:
    """Return the "maison" section of routine-config.json."""
    return json.loads(config_path("routine-config.json").read_text(encoding="utf-8")).get("maison") or {}


def home_index() -> dict[str, Any]:
    """Read maison-index.json with NFC-normalized shortcut keys."""
    try:
        data = json.loads(store_path("maison-index.json").read_text(encoding="utf-8"))
        data["raccourcis"] = {unicodedata.normalize("NFC", k): v for k, v in (data.get("raccourcis") or {}).items()}
        return data
    except RECOVERABLE_ERRORS:
        return {}


def _kept_read_accessories() -> list[str]:
    """The accessories of the last reading the Mac answered, none before the first one."""
    try:
        names = json.loads(HOME_READ_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [name for name in names if isinstance(name, str)] if isinstance(names, list) else []


def _keep_read_accessories(state: dict[str, Any] | None) -> None:
    """Remember which accessories the Mac just read, for the day it does not answer."""
    names = list((state or {}).get("accessoires") or {})
    if not names or names == _kept_read_accessories():
        return
    try:
        write_json_atomic(HOME_READ_FILE, names)
    except OSError as error:
        logger.warning("accessories the house reads not kept: %s", error)


def home_read_accessories() -> list[str]:
    """The accessories whose state the house gives: only their silence means something.

    The last reading says it: the Mac reads from its own index, which can be older than this one. Before any reading,
    those that have a state reader here.
    """
    if kept := _kept_read_accessories():
        return kept
    skipped = home_config().get("sans_lecture_etat") or []
    entries = (home_index().get("raccourcis") or {}).values()
    return [
        entry["accessoire"] for entry in entries if entry.get("genre") == "etat" and entry["accessoire"] not in skipped
    ]


def _visible_home_shortcuts(names: list[str]) -> list[str]:
    """Filter out excluded shortcuts and read-only state readers (`genre == 'etat'` or `État …`)."""
    try:
        cfg = home_config()
    except RECOVERABLE_ERRORS:
        cfg = {}
    readers = {k for k, v in (home_index().get("raccourcis") or {}).items() if v.get("genre") == "etat"}
    hidden = {unicodedata.normalize("NFC", n) for n in cfg.get("exclus", [])} | readers
    return [
        n
        for n in names
        if (norm := unicodedata.normalize("NFC", n)) not in hidden and not norm.casefold().startswith("état ")
    ]


def home_shortcuts(refresh: bool = False) -> list[str]:
    """List visible Home shortcuts (cached 60 s), excluding hidden and state-reader shortcuts."""
    if not refresh and HOME_STATE["list"] is not None and time.time() - HOME_STATE["t_list"] < HOME_LIST_CACHE_SECONDS:
        return HOME_STATE["list"]
    if sys.platform != "darwin":
        data = home_relay_call({"type": "liste"}, RELAY_LIST_TIMEOUT_SECONDS)
        if data is not None and isinstance(data.get("noms"), list):
            names = data["noms"]
            HOME_LIST_FILE.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
        else:
            try:
                names = json.loads(HOME_LIST_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                names = []
        HOME_STATE["list"], HOME_STATE["t_list"] = _visible_home_shortcuts(names), time.time()
        return HOME_STATE["list"]
    cfg = home_config()
    names = []
    try:
        res = subprocess.run(
            ["shortcuts", "list", "--folder-name", cfg.get("dossier", "Maison")],
            capture_output=True,
            text=True,
            timeout=SHORTCUTS_LIST_TIMEOUT_SECONDS,
        )
        names = [line.strip() for line in res.stdout.splitlines() if line.strip()] if res.returncode == 0 else []
        if not names:
            res = subprocess.run(
                ["shortcuts", "list"], capture_output=True, text=True, timeout=SHORTCUTS_LIST_TIMEOUT_SECONDS
            )
            names = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except RECOVERABLE_ERRORS:
        names = []
    HOME_STATE["all"] = names
    HOME_STATE["list"], HOME_STATE["t_list"] = _visible_home_shortcuts(names), time.time()
    return HOME_STATE["list"]


def is_accessory_online(probe: dict[str, Any]) -> bool:
    """Check whether a Bonjour AirPlay accessory responds on its TCP port."""
    try:
        subprocess.run(
            ["/usr/bin/dns-sd", "-L", probe["airplay"], "_airplay._tcp", "local."],
            capture_output=True,
            timeout=BONJOUR_PROBE_TIMEOUT_SECONDS,
        )
        return False
    except subprocess.TimeoutExpired as exc:
        found = re.search(rb"can be reached at (\S+?)\.?:\d+", exc.stdout or b"")
    if not found:
        return False
    try:
        addresses = {
            socket_address[0]
            for _family, _kind, _protocol, _name, socket_address in socket.getaddrinfo(
                found.group(1).decode(), probe["port"], socket.AF_INET, socket.SOCK_STREAM
            )
        }
    except OSError:
        return False
    for ip in addresses:
        try:
            socket.create_connection((ip, probe["port"]), timeout=TCP_PROBE_TIMEOUT_SECONDS).close()  # type: ignore[arg-type]  # port from the config file
            return True
        except OSError:
            continue
    return False


@dataclass(slots=True)
class AccessoryReading:
    """The state of one Home accessory: `on`, `off`, or None with the reason it could not be read."""

    state: str | None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys the Home screen reads, `erreur` only when the state is unknown."""
        return {"etat": self.state, **({"erreur": self.error} if self.error is not None else {})}


def read_accessory_state(name: str, tmp_dir: str | Path, probe: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run one Home state-reader shortcut and map its text output to on/off/None."""
    if probe and not is_accessory_online(probe):
        return AccessoryReading("off").to_dict()
    out_file = Path(tmp_dir) / (unicodedata.normalize("NFC", name).replace("/", "-") + ".txt")
    try:
        res = subprocess.run(
            ["shortcuts", "run", name, "--output-path", str(out_file), "--output-type", "public.plain-text"],
            capture_output=True,
            text=True,
            timeout=ACCESSORY_READ_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return AccessoryReading(None, f"pas de réponse en {ACCESSORY_READ_TIMEOUT_SECONDS} s").to_dict()
    except RECOVERABLE_ERRORS as error:
        return AccessoryReading(None, type(error).__name__).to_dict()
    raw = out_file.read_text(encoding="utf-8", errors="replace").strip() if out_file.exists() else ""
    if res.returncode != 0 or not raw:
        err = ((res.stderr or "").strip().splitlines() or ["sortie vide"])[-1].removeprefix("Error: ")[
            :STDERR_TAIL_CHARS
        ]
        return AccessoryReading(None, err).to_dict()
    val = unicodedata.normalize("NFC", raw).lower()
    if val in ON_WORDS:
        return AccessoryReading("on").to_dict()
    if val in OFF_WORDS:
        return AccessoryReading("off").to_dict()
    try:
        return AccessoryReading("on" if float(val.replace(",", ".")) else "off").to_dict()
    except ValueError:
        return AccessoryReading(None, "sortie inattendue : " + raw[:UNEXPECTED_OUTPUT_ECHO_CHARS]).to_dict()


def home_state(read_live: bool = True) -> dict[str, Any] | None:
    """Read live HomeKit accessory states in parallel (cached 30 s)."""
    fresh = HOME_STATE["state"] is not None and time.time() - HOME_STATE["t_state"] < HOME_STATE_CACHE_SECONDS
    if fresh or not read_live:
        return HOME_STATE["state"] if fresh else None
    with LOCK_HOME_STATE:
        if HOME_STATE["state"] is not None and time.time() - HOME_STATE["t_state"] < HOME_STATE_CACHE_SECONDS:
            return HOME_STATE["state"]
        if sys.platform != "darwin":
            data = home_relay_call({"type": "etats"}, RELAY_STATE_TIMEOUT_SECONDS)
            if data is None:
                return None
            HOME_STATE["state"], HOME_STATE["t_state"] = data.get("etat"), time.time()
            _keep_read_accessories(HOME_STATE["state"])
            return HOME_STATE["state"]
        home_shortcuts()
        present = {unicodedata.normalize("NFC", n): n for n in HOME_STATE["all"]}
        skipped = set(home_config().get("sans_lecture_etat") or [])
        readers = [
            (present[k], v["accessoire"])
            for k, v in (home_index().get("raccourcis") or {}).items()
            if v.get("genre") == "etat" and k in present and v["accessoire"] not in skipped
        ]
        if not readers:
            return None
        with tempfile.TemporaryDirectory() as tmp_dir, ThreadPoolExecutor(max_workers=len(readers)) as pool:
            probes = home_config().get("sondes_reseau") or {}
            values = list(pool.map(lambda r: read_accessory_state(r[0], tmp_dir, probes.get(r[1])), readers))
        HOME_STATE["state"] = {
            "accessoires": {acc: val for (_, acc), val in zip(readers, values)},
            "lu_a": time.strftime("%H:%M"),
        }
        HOME_STATE["t_state"] = time.time()
        return HOME_STATE["state"]


@dataclass(slots=True)
class ShortcutStep:
    """The result of one Shortcuts run."""

    name: str
    ok: bool
    error: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "nom": self.name,
            "ok": self.ok,
            "erreur": self.error,
        }


def run_home_shortcut(name: str, follow_up: str, delay: float) -> dict[str, Any] | None:
    """Run a whitelisted Home shortcut (and optional delayed second shortcut)."""
    if sys.platform != "darwin":
        data = home_relay_call(
            {"type": "lancer", "nom": name, "puis": follow_up, "delai": delay}, RELAY_RUN_BASE_TIMEOUT_SECONDS + delay
        )
        return (
            {"ok": False, "etapes": [], "erreur": "Mac en veille : passe par l'app Maison"}
            if data is None
            else data.get("resultat")
        )
    names = {unicodedata.normalize("NFD", n): n for n in home_shortcuts()}
    first = names.get(unicodedata.normalize("NFD", name))
    second = names.get(unicodedata.normalize("NFD", follow_up)) if follow_up else None
    if not first or (follow_up and not second):
        return None
    steps: list[ShortcutStep] = []
    for idx, shortcut in enumerate([first] + ([second] if second else [])):
        if idx:
            time.sleep(delay)
        try:
            res = subprocess.run(
                ["shortcuts", "run", shortcut], capture_output=True, text=True, timeout=SHORTCUT_RUN_TIMEOUT_SECONDS
            )
            steps.append(
                ShortcutStep(
                    name=shortcut,
                    ok=res.returncode == 0,
                    error=(res.stderr or "").strip()[-STDERR_TAIL_CHARS:] if res.returncode else "",
                )
            )
        except RECOVERABLE_ERRORS as error:
            steps.append(ShortcutStep(name=shortcut, ok=False, error=type(error).__name__))
        if not steps[-1].ok:
            break
    HOME_STATE["t_state"] = 0
    return {
        "ok": all(step.ok for step in steps) and len(steps) == (2 if second else 1),
        "etapes": [step.to_dict() for step in steps],
        "delai": delay if second else None,
    }


# ---- TV calendar wishes ----
