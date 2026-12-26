"""Two-way sync between the home « Rappels » card and a « Rappels » list of Google Tasks.

The week's tasks already sync with Google's default list (`core/google_tasks.py`). The reminders get their own list so
that neither sync adopts the other's tasks. `api/background.py` runs one pass after each tasks pass (every minute).

Each line of today's « Rappels » (`tuiles` of the first brief of `brief-data.json`) has one Google task, linked in
`rappels-google.json` (not in git):
- a line appears: its task is created (title, the reason as notes), completed if the line is already ticked;
- the line is ticked on the page: the task is completed, and the other way round;
- the task is deleted in Google: the line counts as done and is not recreated while it stays in the card;
- the line leaves the card (the situation is settled): its task is deleted.

A line is ticked in one of three places, so the page side goes through `PageSide` (written by `api/`, which owns the
stores): a standalone line through the shared ticks, a mail line through `mails.traites`, a treatment reminder through
`traitements.json`. The page is rebuilt minutes after a change: for `PAGE_SETTLE_SECONDS` after a tick brought from
Google, the page's reading of that line is not sent back. A failure goes to incidents.json, never to the page.
"""

from __future__ import annotations

import datetime
import json
import threading
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core.clock import utc_now
from core.google_tasks import GONE_FROM_GOOGLE_CODES, call_api, write_json_atomically
from core.keychain_secrets import read_json_secret
from core.paths import ROOT, output_path, store_path
from core.refresh_log import record_incident as _record_refresh_incident

LIST_TITLE = "Rappels"
LISTS_PATH = "/users/@me/lists"
STATE_FILE = "rappels-google.json"
PAGE_SIZE = 100
TITLE_MAX_LENGTH = 120
NOTES_MAX_LENGTH = 400
LINE_KEY_MAX_LENGTH = 160  # the page cuts its standalone tick keys there (`navTodoAddStandaloneCheckbox`)
PAGE_SETTLE_SECONDS = 15 * 60  # time for the page to be rebuilt after a tick brought from Google
INCIDENT_ERROR_MAX_CHARS = 160
CLOCK_SKEW_MARGIN = datetime.timedelta(minutes=5)
SYNC_LOCK = threading.Lock()
_BRIEF_CACHE: dict[str, Any] = {}

KIND_STANDALONE = "seul"
KIND_MAIL = "mail"
KIND_TREATMENT = "traitement"

ACTION_CREATE = "creer"
ACTION_TICK = "cocher"
ACTION_DELETE = "supprimer"


@dataclass(frozen=True, slots=True)
class ReminderLine:
    """One line of the « Rappels » card. `key` is stable across days; `target` is what the page ticks: the day's
    shared tick key (standalone), the mail key or the treatment reminder id."""

    key: str
    kind: str
    target: str
    title: str
    notes: str
    done: bool


@dataclass(frozen=True, slots=True)
class Action:
    """One thing to do in Google: create (`value` = body), tick (`value` = bool) or delete (`value` = Google id)."""

    kind: str
    key: str
    value: Any


@dataclass(slots=True)
class Reconciliation:
    """What a comparison found: ticks to bring to the page, and actions to send to Google."""

    page_ticks: list[tuple[ReminderLine, bool]] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PageSide:
    """How the page's ticks are read and written; given by `api/`, which owns the stores."""

    is_ticked: Callable[[ReminderLine], bool]
    tick: Callable[[ReminderLine, bool], None]


def _item_keys(brief: dict[str, Any]) -> dict[str, str]:
    """The key (`cle`, else `id`) of every brief item by its `id`, as `navTodoItemKey` finds it."""
    keys: dict[str, str] = {}
    blocks = [block for theme in brief.get("themes") or [] for block in theme.get("blocs") or []]
    while blocks:
        block = blocks.pop()
        blocks.extend(block.get("blocs") or [])
        if block.get("type") == "items":
            for item in block.get("items") or []:
                if item.get("id"):
                    keys[item["id"]] = item.get("cle") or item["id"]
    return keys


def lines_from_brief(brief: dict[str, Any]) -> list[ReminderLine]:
    """The « Rappels » lines of a brief, keyed as the page keys their ticks (done state left False)."""
    item_keys = _item_keys(brief)
    lines: dict[str, ReminderLine] = {}
    for tile in brief.get("tuiles") or []:
        title = " ".join(str(tile.get("titre") or "").split())[:TITLE_MAX_LENGTH]
        if not title:
            continue
        notes = " ".join(str(tile.get("motif") or "").split())[:NOTES_MAX_LENGTH]
        if tile.get("ref") and tile["ref"] in item_keys:
            kind, target = KIND_MAIL, item_keys[tile["ref"]]
        elif tile.get("rappel"):
            kind, target = KIND_TREATMENT, str(tile["rappel"])
        else:
            kind = KIND_STANDALONE
            raw = str(tile.get("ref") or tile.get("rappel") or tile.get("cle") or tile["titre"])[:LINE_KEY_MAX_LENGTH]
            key = f"{kind}:{raw}"
            target = f"perso:{brief.get('date', '')}:afaire:{raw}"
            lines.setdefault(key, ReminderLine(key, kind, target, title, notes, bool(tile.get("fait"))))
            continue
        key = f"{kind}:{target}"
        lines.setdefault(key, ReminderLine(key, kind, target, title, notes, bool(tile.get("fait"))))
    return list(lines.values())


def google_body(line: ReminderLine, done: bool) -> dict[str, Any]:
    """The body that creates the line's task in Google."""
    body: dict[str, Any] = {"title": line.title}
    if line.notes:
        body["notes"] = line.notes
    if done:
        body["status"] = "completed"
    return body


class _Reconciler:
    """Compares Google, the page and the last pass without any network call, updating the links in place."""

    def __init__(self, lines: list[ReminderLine], links: dict[str, dict[str, Any]], now: float, day: str) -> None:
        self.lines = {line.key: line for line in lines}
        self.links = links
        self.now, self.day = now, day
        self.key_by_id = {row["id"]: key for key, row in links.items() if row.get("id")}
        self.result = Reconciliation()
        self.changed_keys: set[str] = set()

    def run(self, changed: list[dict[str, Any]]) -> Reconciliation:
        """Apply Google's changes first, then send the page's lines, then delete the settled ones."""
        for task in changed:
            self._apply_google_change(task)
        for line in self.lines.values():
            if line.key not in self.changed_keys:
                self._send_line(line)
        self._delete_settled()
        return self.result

    def _apply_google_change(self, task: dict[str, Any]) -> None:
        key = self.key_by_id.get(task.get("id", ""))
        if key is None or task.get("parent"):
            return
        link = self.links[key]
        gone = bool(task.get("deleted"))
        done = gone or task.get("status") == "completed"
        if gone:
            link["id"] = None
        if done == link["fait"]:
            return
        link.update(fait=done, applique=self.now, jour=self.day)
        self.changed_keys.add(key)
        line = self.lines.get(key)
        if line and line.done != done:
            self.result.page_ticks.append((line, done))

    def _send_line(self, line: ReminderLine) -> None:
        link = self.links.get(line.key)
        if link is None:
            self.result.actions.append(Action(ACTION_CREATE, line.key, google_body(line, line.done)))
            return
        if line.kind == KIND_STANDALONE and link["fait"] and not line.done and link.get("jour") != self.day:
            # a standalone tick only holds for its day: a line done in Google stays done until it leaves the card
            link.update(applique=self.now, jour=self.day)
            self.result.page_ticks.append((line, True))
            return
        settling = self.now - link.get("applique", 0) < PAGE_SETTLE_SECONDS
        if line.done == link["fait"] or settling:
            return
        link["jour"] = self.day
        if link.get("id"):
            self.result.actions.append(Action(ACTION_TICK, line.key, line.done))
        elif not line.done:  # deleted in Google, then unticked on the page: back in Google
            self.result.actions.append(Action(ACTION_CREATE, line.key, google_body(line, False)))

    def _delete_settled(self) -> None:
        for key, link in list(self.links.items()):
            if key in self.lines:
                continue
            if link.get("id"):
                self.result.actions.append(Action(ACTION_DELETE, key, link["id"]))
            else:
                del self.links[key]


def reconcile(
    lines: list[ReminderLine], links: dict[str, dict[str, Any]], changed: list[dict[str, Any]], *, now: float, day: str
) -> Reconciliation:
    """Compare Google (`changed` since the last pass), the page (`lines`) and `links`, no network.

    `now` is in seconds since the epoch, `day` the brief's date; `links` is updated in place.
    """
    return _Reconciler(lines, links, now, day).run(changed)


def _tasks_path(list_id: str) -> str:
    return "/lists/" + urllib.parse.quote(list_id, safe="") + "/tasks"


def push_actions(actions: list[Action], links: dict[str, dict[str, Any]], list_id: str) -> int:
    """Run the actions one by one: `links` keeps only what Google confirmed, the rest is redone at the next pass."""
    path = _tasks_path(list_id)
    for action in actions:
        try:
            if action.kind == ACTION_CREATE:
                created = call_api("POST", path, action.value)
                links[action.key] = {"id": created["id"], "fait": created.get("status") == "completed"}
            elif action.kind == ACTION_TICK:
                body = {"status": "completed"} if action.value else {"status": "needsAction", "completed": None}
                call_api("PATCH", path + "/" + urllib.parse.quote(links[action.key]["id"], safe=""), body)
                links[action.key]["fait"] = action.value
            else:
                call_api("DELETE", path + "/" + urllib.parse.quote(action.value, safe=""))
                del links[action.key]
        except urllib.error.HTTPError as error:
            if error.code not in GONE_FROM_GOOGLE_CODES:
                raise
            links.pop(action.key, None)  # gone from Google meanwhile: recreated next pass if the line is still there
    return len(actions)


def reminders_list_id(state: dict[str, Any]) -> str:
    """The id of the « Rappels » list, found by its title or created, and remembered in `state`."""
    if state.get("liste"):
        return state["liste"]
    reply = call_api("GET", LISTS_PATH, maxResults=PAGE_SIZE)
    found = next((x["id"] for x in reply.get("items", []) if x.get("title") == LIST_TITLE), None)
    state["liste"] = found or call_api("POST", LISTS_PATH, {"title": LIST_TITLE})["id"]
    return state["liste"]


def _changed_tasks(list_id: str, since: str | None) -> list[dict[str, Any]]:
    """The list's tasks changed since `since` (all of them the first time), page after page."""
    params = {"showCompleted": "true", "showHidden": "true", "showDeleted": "true", "maxResults": PAGE_SIZE}
    if since:
        params["updatedMin"] = since
    tasks: list[dict[str, Any]] = []
    while True:
        reply = call_api("GET", _tasks_path(list_id), **params)
        tasks += reply.get("items", [])
        if not reply.get("nextPageToken"):
            return tasks
        params["pageToken"] = reply["nextPageToken"]


def today_brief() -> dict[str, Any] | None:
    """The first brief of the last built page, or None when there is none.

    The pass runs every minute but the page (about 10 MB) is rebuilt every few minutes: the parse is kept while the
    file's inode, modification time and size stay the same.
    """
    path = output_path("brief-data.json", root=ROOT)
    try:
        info = path.stat()
        signature = (info.st_ino, info.st_mtime_ns, info.st_size)
        if _BRIEF_CACHE.get("signature") != signature:
            briefs = json.loads(path.read_text(encoding="utf-8"))["briefs"]
            _BRIEF_CACHE.update(signature=signature, brief=briefs[0] if briefs else None)
    except (OSError, ValueError, KeyError, IndexError):
        return None
    return _BRIEF_CACHE["brief"]


def _page_lines(brief: dict[str, Any], page: PageSide) -> list[ReminderLine]:
    """The brief's lines with their done state as the page reads it now."""
    return [ReminderLine(x.key, x.kind, x.target, x.title, x.notes, page.is_ticked(x)) for x in lines_from_brief(brief)]


def sync_pass(page: PageSide, now: float) -> dict[str, Any]:
    """One round trip with Google: {"etat": "ok" | "sans_jeton" | "sans_page" | "echec", "page": n, "google": n}."""
    if not read_json_secret("google_taches_jeton"):
        return {"etat": "sans_jeton", "page": 0, "google": 0}
    brief = today_brief()
    if brief is None:
        return {"etat": "sans_page", "page": 0, "google": 0}
    summary = {"etat": "ok", "page": 0, "google": 0}
    with SYNC_LOCK:
        state_path = store_path(STATE_FILE, root=ROOT, ensure=True)
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        links = state.setdefault("liens", {})
        started = utc_now()
        try:
            list_id = reminders_list_id(state)
            changed = _changed_tasks(list_id, state.get("depuis"))
            found = reconcile(_page_lines(brief, page), links, changed, now=now, day=str(brief.get("date", "")))
            for line, done in found.page_ticks:
                page.tick(line, done)
            summary["page"] = len(found.page_ticks)
            summary["google"] = push_actions(found.actions, links, list_id)
            state["depuis"] = (started - CLOCK_SKEW_MARGIN).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except urllib.error.HTTPError as error:
            summary["etat"] = "echec"
            if error.code in GONE_FROM_GOOGLE_CODES and state.get("liste"):
                state.clear()  # the « Rappels » list was deleted in Google: found or created again next pass
            _record_refresh_incident("taches", f"Rappels Google : {str(error)[:INCIDENT_ERROR_MAX_CHARS]}", root=ROOT)
        except (OSError, ValueError, KeyError) as error:
            summary["etat"] = "echec"
            _record_refresh_incident("taches", f"Rappels Google : {str(error)[:INCIDENT_ERROR_MAX_CHARS]}", root=ROOT)
        finally:
            write_json_atomically(state_path, state)
    return summary
