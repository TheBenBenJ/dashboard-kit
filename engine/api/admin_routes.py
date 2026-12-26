

from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
import urllib.parse
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from api.security import send_json
from api.state import RECOVERABLE_ERRORS, HttpHandler
from core.clock import paris_now
from panels import ai_provider as ai_provider_panel
from panels import cloud_login as cloud_login_panel
from panels import notifications as notifications_panel
from panels import office_activity, office_live
from panels import problems as problems_panel
from panels import system as system_panel
from panels import tickets as tickets_panel

MEGABYTE = 1024 * 1024
TICKET_BODY_MAX_BYTES = MEGABYTE
TICKET_ATTACH_BODY_MAX_BYTES = 36 * MEGABYTE
SMALL_BODY_MAX_BYTES = 1024
PROBLEM_BODY_MAX_BYTES = 2048
ERROR_TEXT_MAX_CHARS = 160
STORAGE_ERROR_TEXT_MAX_CHARS = 200
ATTACHMENT_CACHE_SECONDS = 3600
GPU_LIVE_SECONDS = 2
ATTACHMENT_PATH_PARTS = 3
ATTACHMENT_CSP = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox"
UNREADABLE_REQUEST = {"ok": False, "erreur": "demande illisible"}


def send_ticket_attachment(handler: HttpHandler, file_path: Path, content_type: str, inline: bool) -> None:

    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(file_path.stat().st_size))
    disposition = "inline" if inline else "attachment"
    handler.send_header("Content-Disposition", disposition + "; filename*=UTF-8''" + urllib.parse.quote(file_path.name))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Content-Security-Policy", ATTACHMENT_CSP)
    handler.send_header("Cache-Control", f"private, max-age={ATTACHMENT_CACHE_SECONDS}")
    handler.end_headers()
    with open(file_path, "rb") as handle:
        shutil.copyfileobj(handle, handler.wfile)


def _office_activity() -> dict[str, Any]:
    """The routines and their day, for the office view; unavailable when the registry or a journal cannot be read."""
    try:
        system = system_panel.state()
        activity = office_activity.from_system(system).to_wire()
        activity["cloud_provider"] = (system.get("agent_cloud") or {}).get("fournisseur")
        activity["server_slots"] = office_activity.model_slots()
        activity["mac_model"] = office_activity.mac_model_activity()
        activity["power"] = {"kwh": (system.get("power") or {}).get("today_kwh")}
        activity["per_day"] = ((system.get("summary") or {}).get("events") or {}).get("per_day")
        entries, _, events = system_panel.merged_activity(system_panel.load_registry())
        activity["recent"] = office_activity.local_events(entries, events)
        activity["feed"] = office_activity.feed(entries, events)
        midnight = paris_now().replace(hour=0, minute=0, second=0, microsecond=0)
        activity["day"] = dataclasses.asdict(office_activity.day(events, midnight.timestamp()))
    except RECOVERABLE_ERRORS:
        return office_activity.OfficeActivity(False, None, []).to_wire()
    return activity


def _office_live() -> dict[str, Any]:
    """The models' gauges and the running routines, read at each poll of the office view."""
    system = system_panel.state()
    return {
        **office_live.live_state(
            system, lambda: system_panel.gpu_state(max_age=GPU_LIVE_SECONDS), system_panel.cpu_temperature
        ),
        "routines": office_activity.from_system(system).to_wire()["routines"],
    }


def read_tickets(handler: HttpHandler, path: str) -> None:

    parts = [urllib.parse.unquote(p) for p in path.split("/")[2:]]
    try:
        if not parts:
            data = tickets_panel.state()
            if data.get("available"):
                data["office_activity"] = _office_activity()
            return send_json(handler, HTTPStatus.OK, data)
        if parts == ["live"]:
            return send_json(handler, HTTPStatus.OK, _office_live())
        if len(parts) == 1:
            return send_json(handler, HTTPStatus.OK, tickets_panel.detail(parts[0]))
        if len(parts) == ATTACHMENT_PATH_PARTS and parts[1] == "attachments":
            return send_ticket_attachment(handler, *tickets_panel.attachment(parts[0], parts[2]))
    except ValueError as error:
        return send_json(handler, HTTPStatus.NOT_FOUND, {"erreur": str(error)})
    except (*RECOVERABLE_ERRORS, tickets_panel.Refused, tickets_panel.Unavailable) as error:
        return send_json(handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"erreur": str(error)[:ERROR_TEXT_MAX_CHARS]})
    return handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def _ticket_write_actions(body: dict[str, Any]) -> dict[str, Callable[[], dict[str, Any]]]:

    return {
        "/tickets/new": lambda: {"id": tickets_panel.create(body)},
        "/tickets/edit": lambda: {"id": tickets_panel.edit(body)},
        "/tickets/status": lambda: {
            "id": tickets_panel.set_status(body.get("id"), body.get("status"), body.get("note") or "")
        },
        "/tickets/comment": lambda: {"id": tickets_panel.comment(body)},
        "/tickets/order": lambda: {"ids": tickets_panel.reorder(body.get("ids"))},
        "/tickets/move": lambda: {"id": tickets_panel.move(body)},
        "/tickets/skip-framing": lambda: {"id": tickets_panel.skip_framing(body.get("id"))},
        "/tickets/approve-direct": lambda: {"id": tickets_panel.approve_direct(body.get("id"))},
    }


def _dispatch_ticket_write(path: str, body: dict[str, Any]) -> dict[str, Any]:

    if path == "/tickets/attach":
        ticket_id, name = tickets_panel.attach(body)
        return {"id": ticket_id, "name": name}
    action = _ticket_write_actions(body).get(path)
    return action() if action else {"config": tickets_panel.set_config(body)}


def write_tickets(handler: HttpHandler) -> None:

    length = int(handler.headers.get("Content-Length") or 0)
    limit = TICKET_ATTACH_BODY_MAX_BYTES if handler.path == "/tickets/attach" else TICKET_BODY_MAX_BYTES
    if length > limit:
        return send_json(handler, HTTPStatus.CONTENT_TOO_LARGE, {"ok": False, "erreur": "25 Mo au plus par fichier"})
    try:
        body = json.loads(handler.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("demande illisible")
        reply = _dispatch_ticket_write(handler.path, body)
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except tickets_panel.Refused as error:
        return send_json(handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)})
    except tickets_panel.Unavailable as error:
        return send_json(handler, HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "erreur": str(error)})
    except subprocess.TimeoutExpired:
        return send_json(
            handler, HTTPStatus.GATEWAY_TIMEOUT, {"ok": False, "erreur": "la commande ticket n’a pas répondu"}
        )
    except RECOVERABLE_ERRORS as error:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(error)[:ERROR_TEXT_MAX_CHARS]}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, **reply})


def _read_small_json_object(handler: HttpHandler, max_bytes: int) -> dict[str, Any] | None:
    """Read a bounded JSON body; None when it is not valid JSON or not an object."""
    try:
        body = json.loads(handler.rfile.read(min(int(handler.headers.get("Content-Length") or 0), max_bytes)) or b"{}")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def update_notification_group(handler: HttpHandler) -> None:
    """Handle POST /notifications/group {"id", "on"}."""
    body = _read_small_json_object(handler, SMALL_BODY_MAX_BYTES)
    if body is None:
        return send_json(handler, HTTPStatus.BAD_REQUEST, UNREADABLE_REQUEST)
    try:
        state = notifications_panel.set_group(body.get("id"), body.get("on"))
    except notifications_panel.Unavailable:
        return send_json(
            handler, HTTPStatus.NOT_FOUND, {"ok": False, "erreur": "groupes de notifications absents sur cette machine"}
        )
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except OSError as error:
        return send_json(
            handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)[:STORAGE_ERROR_TEXT_MAX_CHARS]}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": state})


def answer_problem(handler: HttpHandler) -> None:
    """Handle POST /problems {"id", "action"}."""
    body = _read_small_json_object(handler, PROBLEM_BODY_MAX_BYTES)
    if body is None:
        return send_json(handler, HTTPStatus.BAD_REQUEST, UNREADABLE_REQUEST)
    if not problems_panel.available():
        return send_json(
            handler, HTTPStatus.NOT_FOUND, {"ok": False, "erreur": "pas de liste de problèmes sur cette machine"}
        )
    try:
        state = problems_panel.answer(body.get("id"), body.get("action"))
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except OSError as error:
        return send_json(
            handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)[:STORAGE_ERROR_TEXT_MAX_CHARS]}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": state})


def set_cloud_agent(handler: HttpHandler) -> None:
    """Handle POST /system/cloud-agent {"fournisseur"}, or {"fournisseur", "modele_cadrage"} for the framing model."""
    body = _read_small_json_object(handler, SMALL_BODY_MAX_BYTES)
    if body is None:
        return send_json(handler, HTTPStatus.BAD_REQUEST, UNREADABLE_REQUEST)
    try:
        if "modele_cadrage" in body:
            state = ai_provider_panel.set_spec_model(body.get("fournisseur"), body.get("modele_cadrage"))
        else:
            state = ai_provider_panel.set_provider(body.get("fournisseur"))
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except OSError as error:
        return send_json(
            handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)[:STORAGE_ERROR_TEXT_MAX_CHARS]}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": state})


def sign_in_cloud_agent(handler: HttpHandler) -> None:
    """Handle POST /system/sign-in {"agent", "action": demarrer | code | annuler | etat, "code"}."""
    body = _read_small_json_object(handler, SMALL_BODY_MAX_BYTES)
    if body is None:
        return send_json(handler, HTTPStatus.BAD_REQUEST, UNREADABLE_REQUEST)
    try:
        state = cloud_login_panel.answer(body)
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except OSError as error:
        return send_json(handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)[:ERROR_TEXT_MAX_CHARS]})
    return send_json(handler, HTTPStatus.OK, {"ok": True, "etat": state})


def start_system_routine(handler: HttpHandler) -> None:
    """Handle POST /system/run {"id"}."""
    try:
        length = min(int(handler.headers.get("Content-Length") or 0), SMALL_BODY_MAX_BYTES)
        body = json.loads(handler.rfile.read(length) or b"{}")
    except ValueError:
        return send_json(handler, HTTPStatus.BAD_REQUEST, UNREADABLE_REQUEST)
    try:
        started = system_panel.start(body.get("id") if isinstance(body, dict) else None)
    except PermissionError as error:
        return send_json(handler, HTTPStatus.FORBIDDEN, {"ok": False, "erreur": str(error)})
    except ValueError as error:
        return send_json(handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)})
    except RECOVERABLE_ERRORS as error:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(error)[:ERROR_TEXT_MAX_CHARS]}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, **started})
