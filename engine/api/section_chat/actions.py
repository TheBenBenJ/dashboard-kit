

from __future__ import annotations

import datetime
import json
import urllib.error
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from api.background import schedule_rebuild
from api.state import TASKS_SYNC_EVENT
from build.section_chat_context import SECTIONS, mask_references
from core.addons import addon_action
from core.message_calendar import (
    build_event_times,
    calendar_available,
    calendar_id_from_config,
    default_calendar_call,
)
from core.paths import config_path
from core.section_chat_actions import EVENT, TASK, TICKET, FieldError, Proposal

EVENT_ID_PREFIX = "chat"
TICKET_REPO = "dashboard"


def add_task(proposal: Proposal, today: datetime.date) -> str:
    """A task of the page, copied to Google Tasks; with a due date it shows on the page from the Monday of its week."""
    from api.write import modify_tasks

    modify_tasks(
        {
            "action": "ajouter",
            "assistant": True,
            "libelle": proposal.value("titre"),
            "echeance": proposal.value("jour"),
        }
    )
    schedule_rebuild("Tâches")
    TASKS_SYNC_EVENT.set()
    monday = proposal.day - datetime.timedelta(days=proposal.day.weekday()) if proposal.day else today
    if monday > today:
        return f"Ajouté à tes tâches, affiché ici à partir du {monday:%d/%m}"
    return "Ajouté à tes tâches"


def add_event(proposal: Proposal, key: str) -> str:
    """An event of the calendar the Dashboard already writes in."""
    if proposal.day is None:
        raise FieldError("il manque le jour")
    if not calendar_available():
        raise FieldError("l'agenda Google n'est pas relié au Dashboard")
    start, end = build_event_times(proposal.day, proposal.value("debut"), proposal.value("fin"))
    body: dict[str, Any] = {
        "id": EVENT_ID_PREFIX + key,
        "summary": proposal.value("titre"),
        "start": start,
        "end": end,
        "reminders": {"useDefault": True},
    }
    if proposal.value("lieu"):
        body["location"] = proposal.value("lieu")
    config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    try:
        default_calendar_call(calendar_id_from_config(config))("", "POST", body)
    except urllib.error.HTTPError as error:
        if error.code != HTTPStatus.CONFLICT:
            raise
    return "Ajouté à ton agenda"


def add_ticket(proposal: Proposal, section: str) -> str:

    create = addon_action("create_ticket")
    if create is None:
        raise FieldError("il n'y a pas de tickets sur ce Dashboard")
    ticket_id = create(
        {
            "title": mask_references(proposal.value("titre")),
            "description": f"{mask_references(proposal.value('texte'))}\n\nDemandé depuis « {SECTIONS[section]} ».",
            "repo": TICKET_REPO,
        }
    )
    return f"Ticket {ticket_id} créé en brouillon"


def perform(section: str, proposal: Proposal, *, key: str, today: datetime.date) -> str:
    """Run one checked proposal; what the panel then says of it."""
    runs: dict[str, Callable[[], str]] = {
        TASK: lambda: add_task(proposal, today),
        EVENT: lambda: add_event(proposal, key),
        TICKET: lambda: add_ticket(proposal, section),
    }
    return runs[proposal.kind]()
