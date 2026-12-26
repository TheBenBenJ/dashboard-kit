#!/usr/bin/env python3


from __future__ import annotations

import base64
import binascii
import dataclasses
import datetime
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NotRequired, TypedDict

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from core.owner import owner

logger = logging.getLogger(__name__)

OWNER_ACCOUNT = owner().account
ROOT = Path(os.environ.get("TICKETS_ROOT") or "/var/lib/tickets")
CLI = os.environ.get("TICKET_CLI") or "/usr/local/bin/ticket"
STATUSES = (
    "draft",
    "ready",
    "in_progress",
    "testing",
    "auto_review",
    "review",
    "approved",
    "deploying",
    "in_production",
    "done",
    "blocked",
    "cancelled",
)
STAGES = (
    "draft",
    "ready",
    "in_progress",
    "testing",
    "auto_review",
    "review",
    "approved",
    "deploying",
    "in_production",
    "done",
)
REPOS = (
    "home-server",
    "dashboard",
    "mail-sorter",
    "file-sorter",
    "outlook-spam-sorter",
    "siri-assistants",
    "homebridge-chromecast",
    "homebridge-hubaura",
    "homebridge-car",
)
DEV_MODELS = ("qwen-9b", "qwen-35b", "cloud-fast", "cloud-pro")
DEFAULT_DEV_MODEL = "qwen-35b"
CLOUD_AGENTS = ("claude", "antigravity", "codex", "grok")
DEFAULT_CLOUD_AGENT = "antigravity"
DEV_MODEL_SOURCES = ("default", "antigravity", OWNER_ACCOUNT)
HISTORY_AUTHORS = (OWNER_ACCOUNT, "agent", "framing", "system")
HISTORY_KINDS = ("status", "comment", "attachment", "edit")
TRANSITIONS = {
    "ready": ("draft", "blocked", "auto_review", "review"),
    "draft": ("ready", "blocked", "auto_review", "review", "approved", "cancelled", "done", "in_production"),
    "cancelled": (
        "draft",
        "ready",
        "blocked",
        "in_progress",
        "testing",
        "auto_review",
        "review",
        "approved",
        "deploying",
    ),
    "approved": ("review", "auto_review"),
    "review": ("approved",),
}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_TITLE_CHARS = 200
MAX_TEXT_CHARS = 100_000
MAX_FIELD_CHARS = 300
MAX_NAME_CHARS = 120
MAX_STEM_CHARS = 110
MAX_EXTENSION_CHARS = 10
MAX_ORDER_IDS = 500
MAX_ACTIVITY_TITLE_CHARS = 120
MAX_ACTIVITY_DETAIL_CHARS = 300
MAX_WATCH_REASON_CHARS = 200
MAX_REFUSAL_CHARS = 300
FIRST_LINE_CHARS = 180
MAX_ACTIVE_RANGE = range(1, 4)
DEFAULT_MAX_ACTIVE = 2
MILLISECONDS_THRESHOLD = 1e12
MILLISECONDS_PER_SECOND = 1000
DATA_URL_HEADER_CHARS = 200
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
REPO_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,80}")
IMAGE_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "avif": "image/avif",
    "heic": "image/heic",
    "heif": "image/heif",
    "bmp": "image/bmp",
}
DOWNLOAD_TYPES = {
    "pdf": "application/pdf",
    "zip": "application/zip",
    "gz": "application/gzip",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
    "csv": "text/csv; charset=utf-8",
}
TEXT_EXTENSIONS = {
    "txt",
    "md",
    "log",
    "json",
    "jsonl",
    "yaml",
    "yml",
    "toml",
    "ini",
    "py",
    "js",
    "ts",
    "sh",
    "css",
    "diff",
    "patch",
    "xml",
    "sql",
    "conf",
}
WATCH_STALE_SECONDS = 900
REPOS_CACHE_SECONDS = 600
REPOS_TIMEOUT_SECONDS = 10
CLI_TIMEOUT_SECONDS = 60
ATTACH_TIMEOUT_SECONDS = 120
CONFIG_NAMES = ("max_active", "max-active", "maxActive", "max")
WATCH_NEXT_NAMES = ("next", "next_ticket", "next_id")
WATCH_MAX_NAMES = ("max", "max_active")
WATCH_REASON_NAMES = ("reason", "waiting", "why")
ACTIONS = {
    "draft": "brouillon",
    "ready": "en attente",
    "in_progress": "commencé",
    "testing": "en test",
    "auto_review": "en revue auto",
    "review": "à valider",
    "approved": "validé",
    "deploying": "en déploiement",
    "in_production": "en production",
    "done": "fait",
    "blocked": "question",
    "cancelled": "annulé",
}
KIND_ACTIONS = {"comment": "commenté", "attachment": "pièce jointe", "edit": "modifié"}
WHO = {
    OWNER_ACCOUNT: owner().first_name,
    "agent": "Agent de dev",
    "framing": "Agent de cadrage",
    "system": "Système",
}

TicketJson = dict[str, Any]
CacheKey = tuple[int, int, int]

_ABSENT: Any = object()
_cache: dict[str, tuple[CacheKey, dict[str, Any]]] = {}
_lock = threading.Lock()


@dataclass(slots=True)
class _ReposCache:
    fetched_at: float = 0.0
    names: list[str] | None = None


_repos = _ReposCache()


class Unavailable(Exception):
    ...


class Refused(Exception):
    """The CLI refused the write; the message is its own."""


ActivityEvent = TypedDict(
    "ActivityEvent",
    {"t": int, "action": str, "object": str, "from": str, "detail": NotRequired[str]},
)


@dataclass(slots=True)
class HistoryEntry:


    t: int | None
    by: str
    kind: str
    status: str | None = None
    text: str | None = None
    file: str | None = None

    def to_wire(self) -> dict[str, Any]:
        """The keys the page reads; `status`, `text` and `file` only when the entry has them."""
        entry = {"t": self.t, "by": self.by, "kind": self.kind}
        for name in ("status", "text", "file"):
            if getattr(self, name) is not None:
                entry[name] = getattr(self, name)
        return entry


@dataclass(slots=True)
class AttachmentFile:


    name: str
    size: int
    image: bool
    t: int


@dataclass(slots=True)
class OrcaLocation:
    """Where the agent works in Orca (link only when Orca has a deep link)."""

    project: str | None = None
    worktree: str | None = None
    display_name: str | None = None
    session: str | None = None
    link: str | None = None


@dataclass(slots=True)
class SpecFraming:


    status: str | None = None
    by: str | None = None
    model: str | None = None
    at: str | None = None
    summary: str | None = None


@dataclass(slots=True)
class DevModel:


    id: str
    by: str


@dataclass(slots=True)
class TicketSummary:


    id: str
    title: str
    status: str
    repo: str | None
    created_t: int | None
    updated_t: int | None
    comments: int
    attachments: int
    orca: OrcaLocation | None
    spec: SpecFraming | None
    dev_model: DevModel
    stage: str
    question: Any = _ABSENT
    review: Any = _ABSENT
    closed_t: Any = _ABSENT

    def to_wire(self) -> dict[str, Any]:
        """The keys served to the page, in their order; the three optional keys only when they were set."""
        wire = {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "repo": self.repo,
            "created_t": self.created_t,
            "updated_t": self.updated_t,
            "comments": self.comments,
            "attachments": self.attachments,
            "orca": _present_fields(self.orca),
            "spec": _present_fields(self.spec),
            "dev_model": dataclasses.asdict(self.dev_model),
            "stage": self.stage,
        }
        for name in ("question", "review", "closed_t"):
            if getattr(self, name) is not _ABSENT:
                wire[name] = getattr(self, name)
        return wire


@dataclass(slots=True)
class WatchPass:
    """The watcher's last pass (watch.json), normalized."""

    t: int | None
    active: int | None
    active_ids: list[str] | None
    max_active: int | None
    next: str | None
    reason: str | None
    stale: bool

    def to_wire(self) -> dict[str, Any]:
        """The JSON the page reads: `max_active` is exposed under the shorter key `max`."""
        wire = dataclasses.asdict(self)
        wire["max"] = wire.pop("max_active")
        return {key: wire[key] for key in ("t", "active", "active_ids", "max", "next", "reason", "stale")}


def _present_fields(value: Any) -> dict[str, Any] | None:
    """A dataclass of optional strings as a dict of the ones that are set; None when there is no such object."""
    if value is None:
        return None
    return {key: field for key, field in dataclasses.asdict(value).items() if field is not None}


def _is_int(value: Any) -> bool:
    """True for an integer that is not a boolean."""
    return isinstance(value, int) and not isinstance(value, bool)


def available() -> bool:

    return ROOT.is_dir() and os.access(ROOT, os.R_OK | os.X_OK)


def writable() -> bool:

    return available() and Path(CLI).is_file() and os.access(CLI, os.X_OK)


def _json(path: Path | str, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _epoch(value: Any) -> int | None:
    """Seconds since the epoch from an ISO time (with or without offset; naive is local) or a number; None otherwise."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value / MILLISECONDS_PER_SECOND) if value > MILLISECONDS_THRESHOLD else int(value)
    try:
        moment = datetime.datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return int(moment.timestamp())


def _ids() -> list[str]:
    try:
        return [path.name for path in ROOT.iterdir() if ID_RE.fullmatch(path.name) and (path / "ticket.json").is_file()]
    except OSError:
        return []


def _key(ticket_id: str) -> tuple[int, int, str]:
    """Sort key: numeric ids by number first, then the others by name."""
    return (0, int(ticket_id), ticket_id) if ticket_id.isdigit() else (1, 0, ticket_id)


def order(known: list[str] | None = None) -> list[str]:

    known = known if known is not None else _ids()
    listed: list[str] = []
    seen: set[str] = set()
    for item in (_json(ROOT / "order.json", {}) or {}).get("order") or []:
        ticket_id = str(item)
        if ticket_id in known and ticket_id not in seen:
            listed.append(ticket_id)
            seen.add(ticket_id)
    return listed + sorted((item for item in known if item not in seen), key=_key)


def ticket_dir(tid: Any) -> Path:

    ticket_id = str(tid if tid is not None else "").strip()
    if not ID_RE.fullmatch(ticket_id):
        raise ValueError("ticket inconnu")
    folder = ROOT / ticket_id
    if not (folder / "ticket.json").is_file() or folder.resolve().parent != ROOT.resolve():
        raise ValueError("ticket inconnu")
    return folder


def _attachments(folder: Path) -> list[AttachmentFile]:

    files: list[AttachmentFile] = []
    try:
        for path in sorted((folder / "attachments").iterdir(), key=lambda entry: entry.stat().st_mtime):
            if path.is_file() and not path.name.startswith("."):
                stat = path.stat()
                image = path.suffix.lower().lstrip(".") in IMAGE_TYPES
                files.append(AttachmentFile(path.name, stat.st_size, image, int(stat.st_mtime)))
    except OSError:
        pass
    return files


def _text_field(entry: dict[str, Any], name: str) -> str | None:
    """A non-empty string field of a history entry, cut to the text limit."""
    value = entry.get(name)
    return value[:MAX_TEXT_CHARS] if isinstance(value, str) and value else None


def _history(ticket: TicketJson) -> list[HistoryEntry]:

    history: list[HistoryEntry] = []
    for raw in ticket.get("history") or []:
        if not isinstance(raw, dict):
            continue
        history.append(
            HistoryEntry(
                t=_epoch(raw.get("time")),
                by=raw.get("by") if raw.get("by") in HISTORY_AUTHORS else "system",
                kind=raw.get("kind") if raw.get("kind") in HISTORY_KINDS else "edit",
                status=raw["status"] if raw.get("status") in STATUSES else None,
                text=_text_field(raw, "text"),
                file=_text_field(raw, "file"),
            )
        )
    return history


def _clean_fields(raw: dict[str, Any], names: Iterable[str], accepted: tuple[type, ...]) -> dict[str, str]:
    """The listed fields of `raw` that have an accepted type and are not blank, as strings cut to the field limit."""
    return {
        name: str(raw[name])[:MAX_FIELD_CHARS]
        for name in names
        if isinstance(raw.get(name), accepted) and str(raw[name]).strip()
    }


def _orca(ticket: TicketJson) -> OrcaLocation | None:
    """Where the agent works in Orca, when known (the link only if it is an http(s) or orca address)."""
    raw = ticket.get("orca") if isinstance(ticket.get("orca"), dict) else {}
    found = _clean_fields(raw, ("project", "worktree", "display_name", "session", "link"), (str, int))
    worktree = ticket.get("worktree")
    if not found.get("worktree") and isinstance(worktree, str) and worktree.strip():
        found["worktree"] = worktree[:MAX_FIELD_CHARS]
    if found.get("link") and not re.match(r"(https?|orca)://", found["link"], re.IGNORECASE):
        found.pop("link")
    return OrcaLocation(**found) if found else None


def _spec(ticket: TicketJson) -> SpecFraming | None:

    raw = ticket.get("spec") if isinstance(ticket.get("spec"), dict) else {}
    if not raw or not raw.get("status"):
        return None
    return SpecFraming(**_clean_fields(raw, ("status", "by", "model", "at", "summary"), (str,)))


def _dev_model(ticket: TicketJson) -> DevModel:

    raw = ticket.get("dev_model") if isinstance(ticket.get("dev_model"), dict) else {}
    model, by = raw.get("id"), raw.get("by")
    if model not in DEV_MODELS:
        return DevModel(DEFAULT_DEV_MODEL, "default")
    return DevModel(model, by if by in DEV_MODEL_SOURCES else "default")


def _first_line(text: Any, limit: int = FIRST_LINE_CHARS) -> str:
    """The first line of Markdown that says something: neither an image alone (an agent's capture) nor a separator."""
    for line in str(text or "").splitlines():
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"^[#>*\-+|\s]+|[*_`]+", "", line).strip()
        if line:
            return line[:limit] + ("…" if len(line) > limit else "")
    return ""


def _last_stage(history: list[HistoryEntry]) -> str:
    """The column a « Question » card stays in: its last stage before the agent asked."""
    return next(
        (entry.status for entry in reversed(history) if entry.kind == "status" and entry.status in STAGES),
        "in_progress",
    )


def _question(history: list[HistoryEntry]) -> str:
    """The agent's or the cloud agent's last words: what the question is."""
    last = next(
        (entry for entry in reversed(history) if entry.by in ("agent", "framing", "system") and entry.text),
        None,
    )
    return _first_line(last.text) if last else ""


def _status_entry(history: list[HistoryEntry], status: str) -> HistoryEntry | None:

    return next((entry for entry in reversed(history) if entry.kind == "status" and entry.status == status), None)


def _summary(tid: str, ticket: TicketJson, files: list[AttachmentFile]) -> TicketSummary:

    history = _history(ticket)
    status = ticket.get("status") if ticket.get("status") in STATUSES else "draft"
    updated_times = [moment for moment in [_epoch(ticket.get("updated"))] + [entry.t for entry in history] if moment]
    updated_t = max(updated_times or [0]) or None
    card = TicketSummary(
        id=tid,
        title=str(ticket.get("title") or "Sans titre")[:MAX_TITLE_CHARS],
        status=status,
        repo=ticket.get("repo") if isinstance(ticket.get("repo"), str) and ticket.get("repo") else None,
        created_t=_epoch(ticket.get("created")) or (history[0].t if history else None),
        updated_t=updated_t,
        comments=sum(1 for entry in history if entry.kind == "comment"),
        attachments=len(files),
        orca=_orca(ticket),
        spec=_spec(ticket),
        dev_model=_dev_model(ticket),
        stage=status,
    )
    if status == "blocked":
        card.stage, card.question = _last_stage(history), _question(history)
    if status == "review":
        reviewed = _status_entry(history, "review")
        card.review = _first_line(reviewed.text) if reviewed else ""
    if status in ("in_production", "done", "cancelled"):
        closed = _status_entry(history, status)
        card.closed_t = (closed.t if closed else None) or updated_t
    return card


def summary(tid: str) -> dict[str, Any] | None:

    folder = ROOT / tid
    try:
        stat = (folder / "ticket.json").stat()
        attachments_mtime = (folder / "attachments").stat().st_mtime_ns if (folder / "attachments").is_dir() else 0
    except OSError:
        return None
    key = (stat.st_mtime_ns, stat.st_size, attachments_mtime)
    with _lock:
        cached = _cache.get(tid)
        if cached and cached[0] == key:
            return cached[1]
    ticket = _json(folder / "ticket.json")
    if not isinstance(ticket, dict):
        return None
    card = _summary(tid, ticket, _attachments(folder)).to_wire()
    with _lock:
        _cache[tid] = (key, card)
    return card


def _fetch_repos() -> list[str] | None:

    if not writable():
        return None
    try:
        answer = json.loads(_cli(["repos", "--json"], timeout=REPOS_TIMEOUT_SECONDS))
    except (Unavailable, Refused, ValueError, OSError, subprocess.SubprocessError) as error:
        logger.info("ticket repos: %s", error)
        return None
    names = answer.get("repos") if isinstance(answer, dict) else answer
    if isinstance(names, list) and names and all(isinstance(n, str) and REPO_NAME_RE.fullmatch(n) for n in names):
        return names
    return None


def repos() -> list[str]:

    with _lock:
        if _repos.names and time.time() - _repos.fetched_at < REPOS_CACHE_SECONDS:
            return _repos.names
    found = _fetch_repos()
    with _lock:
        _repos.fetched_at, _repos.names = time.time(), found or list(REPOS)
        return _repos.names


def config() -> dict[str, int]:

    settings = _json(ROOT / "config.json", {}) or {}
    value = next((settings[name] for name in CONFIG_NAMES if name in settings), None)
    return {"max_active": value if _is_int(value) and value in MAX_ACTIVE_RANGE else DEFAULT_MAX_ACTIVE}


def _first_value(document: dict[str, Any], names: Iterable[str], accepts: Callable[[Any], bool]) -> Any:
    """The value of the first of `names` that `document` has and `accepts`; None when there is none."""
    return next((document[name] for name in names if accepts(document.get(name))), None)


def watch(now: float | None = None) -> dict[str, Any] | None:

    document = _json(ROOT / "watch.json")
    if not isinstance(document, dict):
        return None
    now = now or time.time()
    moment = _epoch(document.get("time"))
    active = document.get("active")
    ids = [str(x.get("id") if isinstance(x, dict) else x) for x in active] if isinstance(active, list) else None
    next_ticket = _first_value(document, WATCH_NEXT_NAMES, lambda value: value not in (None, ""))
    if isinstance(next_ticket, dict):
        next_ticket = next_ticket.get("id")
    reason = _first_value(document, WATCH_REASON_NAMES, lambda value: isinstance(value, str) and value.strip())
    return WatchPass(
        t=moment,
        active=len(ids) if ids is not None else active if _is_int(active) else None,
        active_ids=ids,
        max_active=_first_value(document, WATCH_MAX_NAMES, _is_int),
        next=str(next_ticket) if next_ticket not in (None, "") else None,
        reason=reason[:MAX_WATCH_REASON_CHARS] if reason else None,
        stale=moment is None or now - moment > WATCH_STALE_SECONDS,
    ).to_wire()


def framing_agent() -> str:
    """The cloud agent the watcher asks first, as its last pass reported it."""
    document = _json(ROOT / "watch.json")
    name = document.get("spec_engine") if isinstance(document, dict) else None
    return name if name in CLOUD_AGENTS else DEFAULT_CLOUD_AGENT


def state() -> dict[str, Any]:

    if not available():
        return {"available": False}
    known = _ids()
    tickets = []
    for rank, tid in enumerate(order(known), 1):
        card = summary(tid)
        if card:
            tickets.append({**card, "rank": rank})
    with _lock:
        for gone in set(_cache) - set(known):
            _cache.pop(gone, None)
    counts = dict.fromkeys(STATUSES, 0)
    for card in tickets:
        counts[card["status"]] += 1
    now = time.time()
    return {
        "available": True,
        "writable": writable(),
        "now": int(now),
        "tickets": tickets,
        "counts": counts,
        "questions": counts["blocked"],
        "validations": counts["review"],
        "repos": repos(),
        "config": config(),
        "watch": watch(now),
        "mode": "locale",
        "spec_engine": framing_agent(),
    }


def questions() -> int:

    if not available():
        return 0
    return sum(1 for tid in _ids() if (summary(tid) or {}).get("status") in ("blocked", "review"))


def detail(tid: Any) -> dict[str, Any]:

    folder = ticket_dir(tid)
    ticket = _json(folder / "ticket.json")
    if not isinstance(ticket, dict):
        raise ValueError("ticket illisible")
    files = _attachments(folder)
    try:
        description = (folder / "description.md").read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_CHARS]
    except OSError:
        description = ""
    known = _ids()
    return {
        **_summary(folder.name, ticket, files).to_wire(),
        "rank": order(known).index(folder.name) + 1 if folder.name in known else None,
        "description": description,
        "files": [dataclasses.asdict(file) for file in files],
        "history": [entry.to_wire() for entry in _history(ticket)],
        "created": ticket.get("created"),
        "updated": ticket.get("updated"),
    }


def attachment(tid: Any, name: Any) -> tuple[Path, str, bool]:
    """(path, Content-Type, inline) of one attachment, or ValueError: a plain name in the attachments folder only."""
    folder = ticket_dir(tid)
    name = str(name or "")
    if not name or name in (".", "..") or name.startswith(".") or re.search(r"[/\\\x00-\x1f]", name):
        raise ValueError("pièce jointe inconnue")
    attachments = (folder / "attachments").resolve()
    path = (attachments / name).resolve()
    if path.parent != attachments or not path.is_file():
        raise ValueError("pièce jointe inconnue")
    extension = path.suffix.lower().lstrip(".")
    if extension in IMAGE_TYPES:
        return path, IMAGE_TYPES[extension], True
    fallback = "text/plain; charset=utf-8" if extension in TEXT_EXTENSIONS else "application/octet-stream"
    return path, DOWNLOAD_TYPES.get(extension) or fallback, False


def _cli(args: list[str], text: str = "", timeout: int = CLI_TIMEOUT_SECONDS) -> str:

    if not writable():
        raise Unavailable("la commande ticket n’est pas installée sur cette machine")
    env = dict(os.environ, TICKETS_ROOT=str(ROOT))
    result = subprocess.run(
        [CLI, *args], input=(text or "").encode("utf-8"), capture_output=True, timeout=timeout, env=env, check=False
    )
    if result.returncode != 0:
        lines = [row.strip() for row in result.stderr.decode("utf-8", "replace").splitlines() if row.strip()]
        message = lines[-1] if lines else f"refusé (code {result.returncode})"
        raise Refused(re.sub(r"^ticket:\s*", "", message)[:MAX_REFUSAL_CHARS])
    return result.stdout.decode("utf-8", "replace")


def _title(value: Any) -> str:
    title = " ".join(str(value if value is not None else "").split())[:MAX_TITLE_CHARS]
    if not title:
        raise ValueError("donne un titre au ticket")
    return title


def _text(value: Any, what: str = "la description") -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(what + " : du texte attendu")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    if len(value) > MAX_TEXT_CHARS:
        raise ValueError(what + " : 100 000 caractères au plus")
    return value


def _repo(value: Any) -> str | None:
    if value in (None, "", "aucun"):
        return None
    if not isinstance(value, str) or value not in repos():
        raise ValueError("dépôt inconnu")
    return value


def _dev_model_arg(value: Any) -> list[str]:

    if value in (None, ""):
        return []
    if value not in DEV_MODELS:
        raise ValueError("modèle inconnu")
    return ["--dev-model", value]


def _status_of(tid: Any) -> str:
    ticket = _json(ticket_dir(tid) / "ticket.json", {}) or {}
    return ticket.get("status") if ticket.get("status") in STATUSES else "draft"


def create(body: dict[str, Any]) -> str:

    title, description, repo = _title(body.get("title")), _text(body.get("description")), _repo(body.get("repo"))
    args = (
        ["new", "--title", title, "--by", OWNER_ACCOUNT]
        + (["--repo", repo] if repo else [])
        + (["--ready"] if body.get("ready") is True else [])
        + _dev_model_arg(body.get("dev_model"))
    )
    output = [row.strip() for row in _cli(args, description).splitlines() if row.strip()]
    ticket_id = output[-1].split()[-1].lstrip("#") if output else ""
    ticket_dir(ticket_id)
    return ticket_id


def edit(body: dict[str, Any]) -> str:

    ticket_id = ticket_dir(body.get("id")).name
    args, description = ["edit", ticket_id], None
    if "title" in body:
        args += ["--title", _title(body["title"])]
    if "repo" in body:
        repo = _repo(body["repo"])
        args += ["--repo", repo] if repo else ["--no-repo"]
    if "description" in body:
        description = _text(body["description"])
        args.append("--description-stdin")
    if body.get("dev_model"):
        args += _dev_model_arg(body["dev_model"])
    if len(args) == 2:
        raise ValueError("rien à changer")
    _cli(args, description or "")
    return ticket_id


def set_status(tid: Any, status: Any, note: Any = "") -> str:
    """« Prêt », « Pas prêt », relaunch after a question, cancel or reopen, « Mettre en production » or take it back."""
    ticket_id = ticket_dir(tid).name
    if status not in TRANSITIONS:
        raise ValueError("état refusé")
    current = _status_of(ticket_id)
    if current == status:
        return ticket_id
    if current not in TRANSITIONS[status]:
        raise ValueError("impossible depuis cet état : l’agent tient le ticket")
    note = _text(note, "la note").strip()
    _cli(["status", ticket_id, status, "--by", OWNER_ACCOUNT] + (["--note-stdin"] if note else []), note)
    return ticket_id


def comment(body: dict[str, Any]) -> str:

    ticket_id = ticket_dir(body.get("id")).name
    text = _text(body.get("text"), "le commentaire").strip()
    if not text:
        raise ValueError("commentaire vide")
    relaunch = body.get("relaunch") is True
    if relaunch and _status_of(ticket_id) not in TRANSITIONS["ready"]:
        raise ValueError("seul un ticket en brouillon, en question ou à valider se relance")
    _cli(["comment", ticket_id, "--by", OWNER_ACCOUNT], text)
    if relaunch:
        set_status(ticket_id, "ready")
    return ticket_id


def skip_framing(ticket_id: Any) -> str:

    tid = ticket_dir(ticket_id).name
    ticket = _json(ROOT / tid / "ticket.json", {}) or {}
    current_status = ticket.get("status")
    if current_status not in ("draft", "ready"):
        raise ValueError("seul un brouillon ou en attente peut passer sans cadrage")
    spec = ticket.get("spec")
    if isinstance(spec, dict) and spec.get("status") in ("framed", "skipped"):
        raise ValueError("le ticket a déjà un cadrage ou un cadrage ignoré")
    now = datetime.datetime.fromtimestamp(time.time(), tz=datetime.UTC).isoformat()
    spec_entry = {"status": "skipped", "by": OWNER_ACCOUNT, "at": now}
    _cli(["edit", tid, "--spec", json.dumps(spec_entry, ensure_ascii=False), "--by", OWNER_ACCOUNT])
    if current_status == "draft":
        set_status(tid, "ready")
    return tid


def approve_direct(ticket_id: Any) -> str:

    tid = ticket_dir(ticket_id).name
    current = _status_of(tid)
    if current != "auto_review":
        raise ValueError("seul un ticket en revue auto se valide directement")
    set_status(tid, "approved")
    return tid


def safe_name(name: Any) -> str:
    """A file name kept readable but harmless: no folder, no leading dot, no control character, 120 chars at most."""
    name = re.split(r"[/\\]", str(name or ""))[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "-", name).strip().lstrip(".").strip()
    name = re.sub(r"\s+", " ", name)
    if not name:
        name = "fichier"
    stem, dot, extension = name.rpartition(".")
    if dot and 0 < len(extension) <= MAX_EXTENSION_CHARS:
        return stem[:MAX_STEM_CHARS].rstrip() + "." + extension
    return name[:MAX_NAME_CHARS]


def _decode_upload(data: Any) -> bytes:
    """The bytes of an uploaded file (base64, or a data: URL); ValueError when empty, unreadable or too big."""
    if not isinstance(data, str) or not data:
        raise ValueError("fichier vide")
    if "," in data[:DATA_URL_HEADER_CHARS] and data.startswith("data:"):
        data = data.split(",", 1)[1]
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("fichier illisible") from error
    if not raw:
        raise ValueError("fichier vide")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("25 Mo au plus par fichier")
    return raw


def _stored_name(folder: Path, before: set[str], said: str, requested: str) -> str:
    """The name the CLI stored the file under (it may rename a duplicate): the new file, else what it printed."""
    new = [file.name for file in _attachments(folder) if file.name not in before]
    if len(new) == 1:
        return new[0]
    if said and (folder / "attachments" / Path(said).name).is_file():
        return Path(said).name
    return requested


def attach(body: dict[str, Any]) -> tuple[str, str]:

    folder = ticket_dir(body.get("id"))
    raw = _decode_upload(body.get("data"))
    name = safe_name(body.get("name"))
    before = {file.name for file in _attachments(folder)}
    with tempfile.TemporaryDirectory(prefix="ticket-upload-") as temporary:
        upload = Path(temporary) / name
        upload.write_bytes(raw)
        output = _cli(
            ["attach", folder.name, str(upload), "--name", name, "--by", OWNER_ACCOUNT], timeout=ATTACH_TIMEOUT_SECONDS
        )
    said = (output.strip().splitlines() or [""])[-1].strip()
    return folder.name, _stored_name(folder, before, said, name)


def reorder(ids: Any) -> list[str]:

    if not isinstance(ids, list) or not ids or len(ids) > MAX_ORDER_IDS:
        raise ValueError("ordre attendu")
    ids = [ticket_dir(item).name for item in ids]
    if len(set(ids)) != len(ids):
        raise ValueError("ordre en double")
    current = order()
    slots = sorted(current.index(item) for item in ids)
    new_order = list(current)
    for position, item in zip(slots, ids, strict=False):
        new_order[position] = item
    changed = [index for index, (before, after) in enumerate(zip(current, new_order, strict=False)) if before != after]
    if changed:
        _cli(["order", *new_order[: changed[-1] + 1]])
    return ids


def move(body: dict[str, Any]) -> str:

    ticket_id = ticket_dir(body.get("id")).name
    if body.get("status") not in ("ready", "draft"):
        raise ValueError("cette colonne est celle de l’agent")
    set_status(ticket_id, body["status"])
    if isinstance(body.get("ids"), list) and ticket_id in [str(item) for item in body["ids"]]:
        reorder([str(item) for item in body["ids"]])
    return ticket_id


def set_config(body: dict[str, Any]) -> dict[str, int]:

    value = body.get("max_active")
    if not isinstance(value, int) or isinstance(value, bool) or value not in MAX_ACTIVE_RANGE:
        raise ValueError("de 1 à 3 tickets à la fois")
    _cli(["config", "--max-active", str(value)])
    return config()


def activity_key() -> tuple[tuple[str, int], ...] | None:

    if not available():
        return None
    try:
        return tuple(sorted((tid, (ROOT / tid / "ticket.json").stat().st_mtime_ns) for tid in _ids()))
    except OSError:
        return None


def _activity_action(index: int, entry: HistoryEntry) -> str:
    """What the entry says in the journal: the creation, the status reached, or the kind of change."""
    if entry.kind != "status":
        return KIND_ACTIONS[entry.kind]
    return "créé" if index == 0 else ACTIONS.get(entry.status, "état changé")


def activity_events() -> list[ActivityEvent]:

    events: list[ActivityEvent] = []
    for tid in _ids():
        ticket = _json(ROOT / tid / "ticket.json")
        if not isinstance(ticket, dict):
            continue
        title = " ".join(str(ticket.get("title") or "").split())[:MAX_ACTIVITY_TITLE_CHARS]
        for index, entry in enumerate(_history(ticket)):
            if not entry.t:
                continue
            event: ActivityEvent = {
                "t": entry.t,
                "action": _activity_action(index, entry),
                "object": f"#{tid} {title}",
                "from": WHO[entry.by],
            }
            if entry.kind == "attachment" and entry.file:
                event["detail"] = entry.file[:MAX_ACTIVITY_DETAIL_CHARS]
            elif entry.text:
                event["detail"] = _first_line(entry.text, MAX_ACTIVITY_DETAIL_CHARS)
            events.append(event)
    return events


def main(argv: list[str]) -> int:

    document = detail(argv[1]) if len(argv) > 1 and argv[0] == "show" else state()
    sys.stdout.write(json.dumps(document, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
