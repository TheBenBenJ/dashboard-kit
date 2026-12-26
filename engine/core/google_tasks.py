#!/usr/bin/env python3
"""Two-way sync between the dashboard's tasks and the default Google Tasks list.

The dashboard side is `routine-config.json` -> `taches_semaine.items`. `server.py` makes one pass every minute and one
right after an addition, a tick or a deletion. It is the only one talking to Google: the token is in the secrets store
(`python3 core/keychain_secrets.py set google_taches`), out of reach of the voice assistants started over SSH, which go
through POST /taches. With no token nothing happens and the dashboard works alone.

Every dashboard task has its Google task, linked in `taches-google.json` (not in git):
- "every week": once ticked it stays done in Google and a new one is created the following week. Deleted in Google
  ("Delete completed tasks"), it comes back the following week: only the page's x removes it;
- "this week only": not done by the end of the week, it disappears on both sides;
- created in Google or by an assistant (`jusqua_fait`): stays until ticked, then until the end of the tick's week.

Ticks are compared with the state of the last pass: the side that changed wins (when both changed, it is in the same
direction). The title comes from Google, the page cannot edit it. The due date moves from both sides: each link keeps
the date Google last had (`echeance`), so that a task re-read just after the page moved it does not bring its former
date back. A task's shopping list (`liste`) is written once, in the notes. Google subtasks stay in Google. A failure
goes to incidents.json, never to the page.

The persisted keys (`cle`, `libelle`, `jusqua_fait`, `liens`, ...) are French wire keys shared with the page and the
files on disk: they are never renamed here.
"""

from __future__ import annotations

import datetime
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.clock import paris_today, utc_now
from core.keychain_secrets import read_json_secret
from core.paths import ROOT, config_path, output_path, store_path
from core.refresh_log import record_incident as _record_refresh_incident

API_URL = "https://tasks.googleapis.com/tasks/v1"
TASKS_PATH = "/lists/@default/tasks"
TOKEN_URL = "https://oauth2.googleapis.com/token"
HTTP_UNAUTHORIZED = 401
REQUEST_TIMEOUT_SECONDS = 6  # per call: a voice assistant waits for the pass that follows its addition
TOKEN_EXPIRY_MARGIN_SECONDS = 60
DEFAULT_TOKEN_LIFETIME_SECONDS = 3000
PAGE_SIZE = 100
TITLE_MAX_LENGTH = 80
# Possible gap between the Mac's clock and Google's; reading a change twice has no effect.
ISO_DATE_CHARS = 10  # YYYY-MM-DD
INCIDENT_ERROR_MAX_CHARS = 160  # how much of an error the incident journal keeps
CLOCK_SKEW_MARGIN = datetime.timedelta(minutes=5)
SYNC_LOCK = threading.Lock()
_TOKEN_CACHE: dict[str, Any] = {}
FileSignature = tuple[int, int, int]  # inode, modification time in ns, size in bytes
# The last answer of ticked_by_page, by (path, week, signature of brief-data.json): one entry at most.
_TICKED_BY_PAGE_CACHE: dict[tuple[str, str, FileSignature], frozenset[str]] = {}

ACTION_CREATE = "creer"
ACTION_TICK = "cocher"
ACTION_DELETE = "supprimer"
ACTION_RESCHEDULE = "dater"
GONE_FROM_GOOGLE_CODES = (404, 410)
REFUSED_AUTHORIZATION_CODES = (400, 401)


@dataclass(frozen=True, slots=True)
class Action:
    """One thing to do in Google. `value` is the body to create, the tick state, or the Google id to delete."""

    kind: str
    key: str
    value: Any


@dataclass(slots=True)
class Reconciliation:
    """What a comparison of Google and the dashboard found."""

    changes: int = 0  # changes brought into the dashboard's config
    ticks: dict[str, str | None] = field(default_factory=dict)  # shared ticks to write, by "perso:tache:<week>:<key>"
    actions: list[Action] = field(default_factory=list)  # what is left to send to Google


def week_key(day: datetime.date) -> str:
    """The ISO week of `day` as "2026-W46"."""
    return "{}-W{:02d}".format(*day.isocalendar()[:2])


def checked_in_earlier_week(task: dict[str, Any], week: str, ticked: set[str]) -> bool:
    """Whether the task was ticked in a week before `week`."""
    return any(
        entry.startswith("tache:")
        and entry.endswith(":" + task["cle"])
        and entry != "tache:{}:{}".format(week, task["cle"])
        for entry in ticked
    )


def is_visible(task: dict[str, Any], day: datetime.date, week: str, ticked: set[str]) -> bool:
    """Whether the task is to be shown this week. `ticked`: the "tache:..." keys of mails.traites."""
    if task.get("ponctuelle_semaine") and task["ponctuelle_semaine"] != week:
        return False  # a task added for another week does not come back
    if task.get("a_partir_du") and day.isoformat() < task["a_partir_du"]:
        return False
    if task.get("mensuelle"):
        # A task of the month (invoices): visible from the 1st until ticked; ticked in an earlier week of the month,
        # it does not come back.
        first = day.replace(day=1)
        weeks_of_month = {week_key(first + datetime.timedelta(days=k)) for k in range((day - first).days + 1)}
        if any(f"tache:{other}:{task['cle']}" in ticked for other in weeks_of_month - {week}):
            return False
    return not (task.get("jusqua_fait") and checked_in_earlier_week(task, week, ticked))


def set_due_date(item: dict[str, Any], due: Any) -> None:
    """Set or remove the due date (YYYY-MM-DD..., ValueError otherwise).

    In a coming week the task only shows on the page from its Monday.
    """
    day = datetime.date.fromisoformat(str(due)[:ISO_DATE_CHARS]) if due else None
    item.pop("echeance", None)
    item.pop("a_partir_du", None)
    if day:
        monday = day - datetime.timedelta(days=day.weekday())
        item.update(echeance=day.isoformat(), a_partir_du=monday.isoformat())


def same_title(first: str, second: str) -> bool:
    """Whether two titles are the same once spaces and case are ignored."""
    return " ".join(first.split()).casefold() == " ".join(second.split()).casefold()


def access_token() -> str:
    """A valid OAuth access token, renewed from the refresh token when the cached one is about to expire."""
    if _TOKEN_CACHE.get("expire", 0) > time.time() + TOKEN_EXPIRY_MARGIN_SECONDS:
        return _TOKEN_CACHE["valeur"]
    body = urllib.parse.urlencode(
        {
            **read_json_secret("google_oauth_app"),
            **read_json_secret("google_taches_jeton"),
            "grant_type": "refresh_token",
        }
    ).encode()
    try:
        request = urllib.request.Request(TOKEN_URL, data=body)
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            reply = json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        if error.code in REFUSED_AUTHORIZATION_CODES:
            raise ValueError(
                "autorisation refusée par Google, à refaire : python3 secrets_trousseau.py set google_taches"
            ) from error
        raise
    lifetime = reply.get("expires_in", DEFAULT_TOKEN_LIFETIME_SECONDS)
    _TOKEN_CACHE.update(valeur=reply["access_token"], expire=time.time() + lifetime)
    return _TOKEN_CACHE["valeur"]


def call_api(method: str, path: str, body: Any = None, **params: Any) -> Any:
    """One call to the Google Tasks API; a 401 drops the cached token so the next call renews it."""
    url = API_URL + path + ("?" + urllib.parse.urlencode(params) if params else "")
    request = urllib.request.Request(
        url,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + access_token(), "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        if error.code == HTTP_UNAUTHORIZED:
            _TOKEN_CACHE.clear()
        raise
    return json.loads(raw) if raw else {}


def list_tasks(**params: Any) -> list[dict[str, Any]]:
    """Every task Google returns for these filters, page after page."""
    tasks: list[dict[str, Any]] = []
    page: dict[str, str] = {}
    while True:
        reply = call_api("GET", TASKS_PATH, maxResults=PAGE_SIZE, **params, **page)
        tasks += reply.get("items", [])
        if not reply.get("nextPageToken"):
            return tasks
        page = {"pageToken": reply["nextPageToken"]}


def google_body(item: dict[str, Any], done: bool) -> dict[str, Any]:
    """The body that creates the dashboard's task in Google."""
    body = {"title": item["libelle"]}
    if done:
        body["status"] = "completed"
    if item.get("echeance"):
        body["due"] = google_due(item["echeance"])
    if item.get("liste"):
        body["notes"] = "\n".join(f"- {product}" for product in item["liste"])
    return body


def google_due(day: str) -> str | None:
    """A date as Google Tasks takes it; an empty one removes the due date."""
    return day + "T00:00:00.000Z" if day else None


def _known_due(link: dict[str, Any], due: str) -> None:
    """Remember in the link the due date Google has; a task without one keeps no key."""
    link.pop("echeance", None)
    if due:
        link["echeance"] = due


class _Reconciler:
    """Compares Google and the dashboard without any network call, updating the config and the state in place."""

    def __init__(
        self, config: dict[str, Any], state: dict[str, Any], day: datetime.date, auto: frozenset[str] | set[str]
    ) -> None:
        self.day, self.auto = day, auto
        self.week = week_key(day)
        self.items = config.setdefault("taches_semaine", {"items": []}).setdefault("items", [])
        self.treated = config["mails"].setdefault("traites", [])
        self.ticked = {x["cle"] for x in self.treated if str(x.get("cle", "")).startswith("tache:")}
        self.links = state["liens"]
        self.key_by_id = {row["id"]: key for key, row in self.links.items() if row["id"]}
        self.result = Reconciliation()

    def run(self, changed: list[dict[str, Any]]) -> Reconciliation:
        """Apply Google's changes first, then push the Dashboard's own tasks and delete the removed ones."""
        for task in changed:
            if not task.get("parent"):
                self._apply_google_change(task)
        self._send_dashboard_tasks()
        self._delete_removed_tasks()
        return self.result

    def _tick(self, key: str, done: bool) -> None:
        entry = f"tache:{self.week}:{key}"
        kept = [x for x in self.treated if x.get("cle") != entry]
        self.treated[:] = kept + ([{"cle": entry, "date": self.day.isoformat()}] if done else [])
        (self.ticked.add if done else self.ticked.discard)(entry)
        self.result.ticks["perso:" + entry] = "1" if done else None

    def _visible(self, item: dict[str, Any]) -> bool:
        return is_visible(item, self.day, self.week, self.ticked)

    def _apply_google_change(self, task: dict[str, Any]) -> None:
        key = self.key_by_id.get(task["id"])
        title = (task.get("title") or "").strip()
        done = task.get("status") == "completed"
        if key is None:
            self._adopt_unlinked(task, title, done)
            return
        link = self.links[key]
        item = next((x for x in self.items if x["cle"] == key), None)
        if task.get("deleted"):
            self._forget_deleted(key, task, item)
            return
        if done != link["fait"]:
            link["fait"] = done
            if item:
                self._tick(key, done)
                self.result.changes += 1
        if item and title and title[:TITLE_MAX_LENGTH] != item["libelle"]:
            item["libelle"] = title[:TITLE_MAX_LENGTH]
            self.result.changes += 1
        due = (task.get("due") or "")[:ISO_DATE_CHARS]
        if item and item.get("jusqua_fait") and due != link.get("echeance", ""):
            _known_due(link, due)
            if due != item.get("echeance", ""):
                set_due_date(item, due)
                self.result.changes += 1

    def _adopt_unlinked(self, task: dict[str, Any], title: str, done: bool) -> None:
        """A Google task the dashboard does not know: match it to a task still unlinked, or create the task."""
        if task.get("deleted") or done or not title:
            return
        # Same title as a task still unlinked: the same task (first sync, lost state, a Google answer never received).
        item = next(
            (
                x
                for x in self.items
                if x["cle"] not in self.links and same_title(x["libelle"], title) and self._visible(x)
            ),
            None,
        )
        if item is None:
            item = {"cle": "t-g" + task["id"], "libelle": title[:TITLE_MAX_LENGTH], "jusqua_fait": True}
            set_due_date(item, task.get("due"))
            self.items.append(item)
            self.result.changes += 1
        elif item["libelle"] != title[:TITLE_MAX_LENGTH]:
            item["libelle"] = title[:TITLE_MAX_LENGTH]
            self.result.changes += 1
        self.links[item["cle"]] = {"id": task["id"], "fait": False, "semaine": self.week}
        _known_due(self.links[item["cle"]], (task.get("due") or "")[:ISO_DATE_CHARS])
        self.key_by_id[task["id"]] = item["cle"]

    def _forget_deleted(self, key: str, task: dict[str, Any], item: dict[str, Any] | None) -> None:
        del self.links[key], self.key_by_id[task["id"]]
        if item and (item.get("jusqua_fait") or item.get("ponctuelle_semaine")):
            self.items.remove(item)
            self.result.changes += 1
        elif item:  # "every week": comes back in Google next week
            self.links[key] = {"id": None, "fait": False, "semaine": self.week}

    def _send_dashboard_tasks(self) -> None:
        """What the dashboard owes Google: creations and ticks."""
        for item in list(self.items):
            key, link = item["cle"], self.links.get(item["cle"])
            if item.get("jusqua_fait"):  # copied as soon as added, even if its due date still hides it on the page
                if checked_in_earlier_week(item, self.week, self.ticked):
                    self.items.remove(item)
                    self.links.pop(key, None)
                    self.result.changes += 1
                    continue
            elif not self._visible(item):
                # Legacy week-scoped task: never delete an unchecked task from Google Tasks on week rollover.
                if item.get("ponctuelle_semaine") and link and (link["fait"] or not link["id"]):
                    del self.links[key]
                continue
            done = f"tache:{self.week}:{key}" in self.ticked or key in self.auto
            if link is None or (link["semaine"] != self.week and (link["fait"] or not link["id"])):
                self.result.actions.append(Action(ACTION_CREATE, key, google_body(item, done)))
            elif link["id"] and done != link["fait"]:
                self.result.actions.append(Action(ACTION_TICK, key, done))
            else:
                link["semaine"] = self.week
                self._send_due_date(item, link)

    def _send_due_date(self, item: dict[str, Any], link: dict[str, Any]) -> None:
        """A task moved on the page to another day than the one Google has."""
        due = item.get("echeance", "")
        if item.get("jusqua_fait") and link["id"] and due != link.get("echeance", ""):
            self.result.actions.append(Action(ACTION_RESCHEDULE, item["cle"], due))

    def _delete_removed_tasks(self) -> None:
        """Tasks deleted with the page's x."""
        present = {x["cle"] for x in self.items}
        for key, link in list(self.links.items()):
            if key in present:
                continue
            if link["id"]:
                self.result.actions.append(Action(ACTION_DELETE, key, link["id"]))
            else:
                del self.links[key]


def reconcile(
    config: dict[str, Any],
    state: dict[str, Any],
    changed: list[dict[str, Any]],
    day: datetime.date,
    auto: frozenset[str] | set[str] = frozenset(),
) -> Reconciliation:
    """Compare Google and the dashboard, no network: update `config` and `state` in place.

    `changed`: the Google tasks changed since the last pass; `auto`: tasks the page ticked by itself.
    """
    return _Reconciler(config, state, day, auto).run(changed)


def push_actions(actions: list[Action], state: dict[str, Any], week: str) -> int:
    """Run the actions one by one: `state` keeps only what Google confirmed, the rest is redone at the next pass."""
    links = state["liens"]
    for action in actions:
        key = action.key
        try:
            if action.kind == ACTION_CREATE:
                created = call_api("POST", TASKS_PATH, action.value)
                links[key] = {"id": created["id"], "fait": created.get("status") == "completed", "semaine": week}
                _known_due(links[key], (action.value.get("due") or "")[:ISO_DATE_CHARS])
            elif action.kind == ACTION_RESCHEDULE:
                quoted = urllib.parse.quote(links[key]["id"], safe="")
                call_api("PATCH", TASKS_PATH + "/" + quoted, {"due": google_due(action.value)})
                _known_due(links[key], action.value)
            elif action.kind == ACTION_TICK:
                quoted = urllib.parse.quote(links[key]["id"], safe="")
                body = {"status": "completed"} if action.value else {"status": "needsAction", "completed": None}
                call_api("PATCH", TASKS_PATH + "/" + quoted, body)
                links[key].update(fait=action.value, semaine=week)
            else:
                call_api("DELETE", TASKS_PATH + "/" + urllib.parse.quote(action.value, safe=""))
                del links[key]
        except urllib.error.HTTPError as error:
            if error.code not in GONE_FROM_GOOGLE_CODES:
                raise
            # Gone from Google in the meantime: recreated at the next pass if the dashboard still has it.
            links.pop(key, None)
    return len(actions)


def _file_signature(path: Path) -> FileSignature | None:
    """The inode, modification time (ns) and size of `path`, or None when it cannot be stat'ed.

    The build rewrites the file minutes apart, which moves its modification time (an atomic replace also changes the
    inode), so an unchanged signature means the last parse still describes the file.
    """
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_ino, info.st_mtime_ns, info.st_size


def _auto_ticked_keys(briefs: Any, week: str) -> frozenset[str]:
    """The keys of the `week` tasks that a brief of `briefs` marks as ticked by the build itself."""
    return frozenset(
        item["cle"]
        for brief in briefs
        if (brief.get("taches_semaine") or {}).get("semaine") == week
        for item in brief["taches_semaine"]["items"]
        if item.get("auto")
    )


def ticked_by_page(week: str) -> frozenset[str]:
    """Tasks that the page build ticked by itself (Carrefour order seen), from the last built page.

    The sync asks every minute, but brief-data.json (about 10 MB) only changes when the page is rebuilt, every few
    minutes: parsing it costs about 70 ms and about 90 MB of memory at its peak. The answer is therefore kept,
    keyed by the path, the week and the file signature, and the file is parsed again only once it has changed. A
    missing or unreadable file still gives an empty set and is never cached, so the next pass reads it again.
    """
    path = output_path("brief-data.json", root=ROOT)
    signature = _file_signature(path)
    if signature is None:
        return frozenset()
    cache_key = (str(path), week, signature)
    cached = _TICKED_BY_PAGE_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        briefs = json.loads(path.read_text(encoding="utf-8"))["briefs"]
    except (OSError, ValueError, KeyError):
        return frozenset()
    ticked = _auto_ticked_keys(briefs, week)
    if _file_signature(path) == signature:  # not rewritten while being read: the parse matches the signature
        _TICKED_BY_PAGE_CACHE.clear()
        _TICKED_BY_PAGE_CACHE[cache_key] = ticked
    return ticked


def write_json_atomically(path: Path, value: Any, indent: int | None = None) -> None:
    """Atomic write: the page build and the collectors may read the file at the same moment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def record_incident(text: str) -> None:
    """Log a sync failure into incidents.json (once a day per text), never on the page."""
    _record_refresh_incident("taches", text, root=ROOT)


def _fetch_changed_tasks(state: dict[str, Any]) -> list[dict[str, Any]]:
    if state.get("depuis"):
        # showHidden: the ticks made in the Google applications
        return list_tasks(updatedMin=state["depuis"], showCompleted="true", showHidden="true", showDeleted="true")
    return list_tasks(showCompleted="false")  # first time: only what is left to do, not the whole history


def sync_pass(config_lock: Any, write_ticks: Any, today: datetime.date | None = None) -> dict[str, Any]:
    """One round trip with Google.

    Returns {"etat": "ok" | "sans_jeton" | "echec", "dashboard": changes from Google, "google": changes sent}.
    `config_lock` protects routine-config.json, also written by the server; `write_ticks` records the ticks shared
    between devices (`write_shared_ticks` of the server).
    """
    if not read_json_secret("google_taches_jeton"):
        return {"etat": "sans_jeton", "dashboard": 0, "google": 0}
    day = today or paris_today()
    summary = {"etat": "ok", "dashboard": 0, "google": 0}
    with SYNC_LOCK:
        state_path = store_path("taches-google.json", root=ROOT, ensure=True)
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {"liens": {}}
        started = utc_now()
        try:
            changed = _fetch_changed_tasks(state)
            # Read before taking the lock: brief-data.json is written by the build, not under config_lock.
            auto = ticked_by_page(week_key(day))
            with config_lock:
                cfg_path = config_path("routine-config.json", root=ROOT)
                config = json.loads(cfg_path.read_text(encoding="utf-8"))
                found = reconcile(config, state, changed, day, auto)
                summary["dashboard"] = found.changes
                if found.changes:
                    write_json_atomically(cfg_path, config, indent=2)
            if found.ticks:
                write_ticks(found.ticks)
            summary["google"] = push_actions(found.actions, state, week_key(day))
            state["depuis"] = (started - CLOCK_SKEW_MARGIN).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except (OSError, ValueError) as error:
            summary["etat"] = "echec"
            record_incident(f"Google Tasks : {str(error)[:INCIDENT_ERROR_MAX_CHARS]}")
        finally:
            write_json_atomically(state_path, state)
    return summary
