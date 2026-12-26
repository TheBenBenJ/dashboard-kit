"""POST /outlook-decision: delete or keep an Outlook mail to check, from its sheet."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path

from api.background import schedule_rebuild
from api.security import send_json
from api.state import RECOVERABLE_ERRORS, HttpHandler
from build.admin.tiles import outlook_state_folder, read_state_part
from core.addons import addon_action
from core.outlook_decisions import DecisionAnswer, build_request, leave_request, take_answer

OUTLOOK_UNIT = "outlook-sorting.service"
BODY_MAX_BYTES = 1024
ERROR_TEXT_MAX_CHARS = 160
ANSWER_POLL_SECONDS = 1
# A pass takes 2 to 3 seconds; the same unit cannot start twice within 20 (`start_unit`), hence a little more.
ANSWER_MAX_POLLS = 25


def wait_for_answer(
    request_path: Path, start: Callable[[], object], sleep: Callable[[float], None] = time.sleep
) -> DecisionAnswer | None:
    """Start the pass and wait for its answer; None when it comes later (the hourly pass applies the request).

    The start is asked again at each turn: a pass already past its first step, or one that just ended, has not seen
    the request.
    """
    for _ in range(ANSWER_MAX_POLLS):
        try:
            start()
        except ValueError:
            pass  # started a moment ago from the page: the next turn asks again
        except (PermissionError, RuntimeError):
            return None  # not on this host, or refused: the hourly pass applies it
        sleep(ANSWER_POLL_SECONDS)
        answer = take_answer(request_path)
        if answer:
            return answer
    return None


def _start_pass() -> None:
    """Start the pass through the module that drives the machine; without one, the hourly pass applies the request."""
    start = addon_action("start_unit")
    if start is None:
        raise PermissionError("no module starts a unit here")
    start(OUTLOOK_UNIT)


def _error_text(answer: DecisionAnswer) -> str:
    """Why nothing moved, as the sheet says it."""
    if answer.result == "changed":
        return "Ce n’est plus le même mail : rien n’a bougé, actualise la page."
    return "Rien n’a bougé : " + (answer.reason or "le tri a échoué")[:ERROR_TEXT_MAX_CHARS]


def post_outlook_decision(handler: HttpHandler) -> None:
    """Handle POST /outlook-decision {"cle", "decision": supprimer | garder}; `etat` is fait, absent or attente."""
    try:
        length = min(int(handler.headers.get("Content-Length") or 0), BODY_MAX_BYTES)
        body = json.loads(handler.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("demande illisible")
        request = build_request(body.get("cle"), body.get("decision"), read_state_part("outlook"))
        state_folder = outlook_state_folder()
        if state_folder is None:
            raise ValueError("Le tri Outlook n’est pas sur ce serveur.")
        request_path = leave_request(state_folder, request)
        answer = wait_for_answer(request_path, _start_pass)
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)[:ERROR_TEXT_MAX_CHARS]})
    except RECOVERABLE_ERRORS as error:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(error)[:ERROR_TEXT_MAX_CHARS]}
        )
    if answer is None:
        return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": "attente"})
    if answer.result not in ("done", "missing"):
        return send_json(handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": _error_text(answer)})
    schedule_rebuild("Mail Outlook trié")
    return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": "fait" if answer.result == "done" else "absent"})
