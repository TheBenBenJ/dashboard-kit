"""POST write routes and persistent state mutators (ticks, tasks, context, budget, pacing)."""

from __future__ import annotations

import datetime
import http.client
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

from api.addon_routes import addon_post_routes
from api.answers import ERROR_DETAIL_MAX_CHARS
from api.background import rerun_after_context, schedule_rebuild, sync_tasks
from api.home import (
    HOME_STATE,
    add_tv_wish,
    car_command,
    car_logbook_write,
    remove_tv_wish,
    run_home_shortcut,
)
from api.home.given import run_given_gesture
from api.route_aliases import adopt_english_path
from api.screens import show_screen
from api.section_chat import post_section_chat
from api.security import is_allowed_post, send_json
from api.settings_rows import ROWS, merge_rows, read_rows, validate_rows
from api.settings_week import DAYS, WEEK, validate_days, validate_week
from api.state import (
    ALLOWED_POST_PATHS,
    CONTEXT_STATE,
    GAME_MODE_RESPONSE,
    LOCK_CONFIG,
    REFRESH_SCOPES,
    ROOT,
    RUNNING_REFRESH,
    TASKS_SYNC_EVENT,
    HttpHandler,
    context_schemas,
)
from api.write.health import write_pacing, write_treatments
from api.write.outlook import post_outlook_decision
from api.write.ticks import read_shared_ticks, write_shared_ticks
from build.wire_fields import OMITTED, add_set
from core import budget_categories
from core import google_tasks as taches_google
from core import music as musique
from core import refresh_log as journal
from core import trips_store as deplacements
from core.around import have_services_read
from core.budget_models import REFUND_MARK_AUTO, REFUND_MARKS
from core.given_home import is_driven
from core.given_notes import change_note
from core.json_store import write_text_atomic
from core.paths import config_path, store_path

IMPORT_MAX_BYTES = 200 * 2**20
IMPORT_TIMEOUT_SECONDS = 240  # the trips collector on a Timeline export
IMPORT_READ_CHUNK_BYTES = 1 << 20
SMALL_BODY_MAX_BYTES = 1024
NOTE_BODY_MAX_BYTES = 131_072  # a note of 20 000 characters, accents and quotes escaped
FORM_BODY_MAX_BYTES = 2048
LIST_FIELD_MAX_ITEMS = 40
LIST_ITEM_MAX_CHARS = 80
TASK_LIST_MAX_ITEMS = 80  # products of one shopping reminder
LABEL_MAX_CHARS = 80
SHORT_TEXT_MAX_CHARS = 200
LONG_TEXT_MAX_CHARS = 1000
ISO_DATE_CHARS = 10  # YYYY-MM-DD
NUMBER_FIELD_LIMIT = 1e12  # default bound of a numeric field: far above any amount the page edits
MONTHS_PER_YEAR = 12
ISO_YEAR_CHARS = 4
ISO_MONTH_START = 5  # YYYY-MM: the month digits start here
ISO_MONTH_END = 7
HOME_SHORTCUT_DEFAULT_DELAY_SECONDS = 10
HOME_SHORTCUT_MIN_DELAY_SECONDS = 1.0
HOME_SHORTCUT_MAX_DELAY_SECONDS = 60.0
REFUSED_VALUE_ECHO_CHARS = 60  # how much of a refused key or label the error message repeats
IMPORT_FILENAME_MAX_CHARS = 80
IMPORT_SUMMARY_MAX_CHARS = 300
GAME_MODE_MESSAGE_MAX_CHARS = 400
EXPENSE_DEFER_MAX_MONTHS = 6
ENVELOPE_MONTHLY_MAX_EUR = 100000
GAME_MODE_START_TIMEOUT_SECONDS = 60
GAME_MODE_CLOCK_SKEW_SECONDS = 2  # the answer may be stamped just before our own start time

__all__ = ["handle_post", "read_context", "read_shared_ticks", "write_shared_ticks"]

_WRITE_ERRORS = (
    OSError,
    LookupError,
    TypeError,
    AttributeError,
    ArithmeticError,
    RuntimeError,
    subprocess.SubprocessError,
    urllib.error.URLError,
    http.client.HTTPException,
)


def _read_json_body(handler: HttpHandler, max_bytes: int | None = None) -> Any:
    """The request's JSON body, reading at most `max_bytes` (an empty body is {})."""
    length = int(handler.headers.get("Content-Length") or 0)
    if max_bytes is not None:
        length = min(length, max_bytes)
    return json.loads(handler.rfile.read(length) or b"{}")


# ---- Weekly Tasks ----


def clean_task_list(raw: Any) -> list[str]:
    """The products of a reminder's list, trimmed and without blanks (ValueError when it is not a list)."""
    if not isinstance(raw, list):
        raise ValueError("liste illisible")
    products = [str(product).strip()[:LIST_ITEM_MAX_CHARS] for product in raw]
    return [product for product in products if product][:TASK_LIST_MAX_ITEMS]


def modify_tasks(body: dict[str, Any]) -> dict[str, Any]:
    """Add, move or delete a weekly task in routine-config.json under LOCK_CONFIG."""
    with LOCK_CONFIG:
        path = config_path("routine-config.json")
        cfg = json.loads(path.read_text(encoding="utf-8"))
        section = cfg.setdefault("taches_semaine", {"items": []})
        items = section.setdefault("items", [])
        if body.get("action") == "ajouter":
            label = str(body.get("libelle", "")).strip()[:LABEL_MAX_CHARS]
            if not label:
                raise ValueError("tâche sans titre")
            number = int(time.time())
            while any(x.get("cle") == f"t-{number}" for x in items):
                number += 1
            new_item: dict[str, Any] = {"cle": f"t-{number}", "libelle": label}
            if body.get("liste"):
                new_item["liste"] = clean_task_list(body["liste"])
            if body.get("assistant") or body.get("echeance"):
                new_item["jusqua_fait"] = True
                taches_google.set_due_date(new_item, body.get("echeance"))
            elif not body.get("chaque_semaine"):
                # Manual one-off tasks stay across weeks until checked off (or explicitly deleted).
                new_item["jusqua_fait"] = True
            items.append(new_item)
            response = {
                "cle": new_item["cle"],
                "semaine": None,
                "tache": {
                    "cle": new_item["cle"],
                    "libelle": label,
                    "fait": False,
                    "auto": False,
                    "supprimable": True,
                    "ponctuelle": bool(new_item.get("jusqua_fait") or new_item.get("ponctuelle_semaine")),
                },
            }
        elif body.get("action") == "deplacer":
            key = str(body.get("cle", ""))
            moved = next((x for x in items if x.get("cle") == key and x.get("jusqua_fait")), None)
            if moved is None:
                raise ValueError("rappel introuvable ou sans date")
            taches_google.set_due_date(moved, body.get("vers"))
            response = {"cle": key, "echeance": moved.get("echeance")}
        elif body.get("action") == "supprimer":
            key = str(body.get("cle", ""))
            if not key.startswith("t-"):
                raise ValueError("tâche non supprimable")
            section["items"] = [x for x in items if x.get("cle") != key]
            response = {"cle": key}
        else:
            raise ValueError("action inconnue")
        write_text_atomic(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        return {"taches": len(section["items"]), **response}


# ---- Editable Section Context ----


def _read_config_path(cfg: Any, dotted_key: str) -> Any:
    """The value at a dotted path of nested dicts, None when any step is missing."""
    val = cfg
    for part in dotted_key.split("."):
        val = val.get(part) if isinstance(val, dict) else None
    return val


def choice_options(field: dict[str, Any]) -> list[list[str]]:
    """The [value, label] options of a choice field (workout sessions are read from the programme)."""
    if field.get("options_de") == "seances":
        try:
            prog = json.loads(config_path("programme-sport.json").read_text(encoding="utf-8"))
            return [["", "Repos"]] + [
                [s["nom"], s["nom"].replace("Séance ", "") + (" (course)" if s.get("cat") == "cardio" else " (muscu)")]
                for s in prog.get("seances", [])
            ]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return [["", "Repos"]]
    return [list(o) for o in field.get("options", [])]


def read_context() -> dict[str, Any]:
    """Return whitelisted editable settings schema and current values per section."""
    cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    out = {}
    for section_id, schema in context_schemas(cfg).items():
        values, fields = {}, []
        for field in schema["champs"]:
            cur = _read_config_path(cfg, field["cle"])
            if field["type"] == ROWS:
                cur = read_rows(field, cur)
            values[field["cle"]] = field.get("defaut") if cur is None else cur
            item = {k: v for k, v in field.items() if k not in ("defaut", "options_de")}
            if field["type"] == "choix":
                item["options"] = choice_options(field)
            fields.append(item)
        out[section_id] = {
            "titre": schema["titre"],
            "aide": schema.get("aide", ""),
            "relance": schema.get("apres", []),
            "champs": fields,
            "valeurs": values,
        }
    return out


def _validate_list_value(field: dict[str, Any], value: Any) -> list[str]:
    """A deduplicated list of short strings."""
    if not isinstance(value, list):
        raise ValueError("liste attendue pour " + field["libelle"])
    out = []
    for item in value[:LIST_FIELD_MAX_ITEMS]:
        cleaned = " ".join(str(item).split())[:LIST_ITEM_MAX_CHARS]
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def _validate_number_value(field: dict[str, Any], value: Any) -> int | float:
    """A number within the field's bounds (comma decimals and thin spaces accepted)."""
    if isinstance(value, bool) or isinstance(value, (list, dict)):
        raise ValueError("nombre attendu pour " + field["libelle"])
    try:
        num = float(str(value).replace(",", ".").replace(" ", "").replace("\u202f", ""))
    except ValueError as error:
        raise ValueError("nombre attendu pour " + field["libelle"]) from error
    if num != num or num < field.get("min", -NUMBER_FIELD_LIMIT) or num > field.get("max", NUMBER_FIELD_LIMIT):
        raise ValueError(f"{field['libelle']} : entre {field.get('min', '…')} et {field.get('max', '…')}")
    return int(num) if num.is_integer() else round(num, 2)


def _validate_choice_value(field: dict[str, Any], value: Any) -> str:
    """One of the field's options."""
    if isinstance(value, (list, dict)):
        raise ValueError("choix attendu pour " + field["libelle"])
    text = "" if value is None else str(value)
    if text not in [o[0] for o in choice_options(field)]:
        raise ValueError(f"{field['libelle']} : valeur inconnue")
    return text


def _validate_text_value(field: dict[str, Any], value: Any) -> str:
    """Whitespace-normalised text, multi-line for \"long\" fields, truncated."""
    if isinstance(value, (list, dict)):
        raise ValueError("texte attendu pour " + field["libelle"])
    kind = field["type"]
    lines = [" ".join(line.split()) for line in str(value).splitlines()]
    joined = "\n".join(lines).strip() if kind == "long" else " ".join(lines).strip()
    return joined[: LONG_TEXT_MAX_CHARS if kind == "long" else SHORT_TEXT_MAX_CHARS]


def _validate_day_value(field: dict[str, Any], value: Any) -> str:
    """An ISO day, or an ISO month for a `mois` field; empty when nothing is told."""
    text, shape = str(value or "").strip(), "%Y-%m" if field["type"] == "mois" else "%Y-%m-%d"
    try:
        return datetime.datetime.strptime(text, shape).strftime(shape) if text else ""
    except ValueError as error:
        example = "2026-03" if field["type"] == "mois" else "2026-03-15"
        raise ValueError(f"{field['libelle']} : écris-le comme {example}") from error


def _validate_rows_value(field: dict[str, Any], value: Any) -> list[dict[str, Any]]:
    """Lines of the same columns, each column checked like a field."""
    return validate_rows(field, value, validate_context_value)


_CONTEXT_VALIDATORS = {
    "date": _validate_day_value,
    "mois": _validate_day_value,
    ROWS: _validate_rows_value,
    WEEK: validate_week,
    DAYS: validate_days,
    "liste": _validate_list_value,
    "nombre": _validate_number_value,
    "choix": _validate_choice_value,
    "texte": _validate_text_value,
    "long": _validate_text_value,
}


def validate_context_value(field: dict[str, Any], value: Any) -> Any:
    """Validate one context value against its field type."""
    validator = _CONTEXT_VALIDATORS.get(field["type"])
    if not validator:
        raise ValueError("type inconnu")
    return validator(field, value)


def write_context(section_id: str, values: Any) -> dict[str, Any]:
    """Persist whitelisted context keys for a section and return its schema (its title, the collectors to rerun)."""
    path = config_path("routine-config.json")
    schema = context_schemas(json.loads(path.read_text(encoding="utf-8"))).get(section_id)
    if not schema or not isinstance(values, dict):
        raise ValueError("rubrique inconnue")
    fields = {f["cle"]: f for f in schema["champs"]}
    cleaned = {}
    for key, val in values.items():
        if key not in fields:
            raise ValueError("clé refusée : " + str(key)[:REFUSED_VALUE_ECHO_CHARS])
        cleaned[key] = validate_context_value(fields[key], val)
    if not cleaned:
        raise ValueError("rien à enregistrer")
    with LOCK_CONFIG:
        cfg = json.loads(path.read_text(encoding="utf-8"))
        for key, val in cleaned.items():
            node, parts = cfg, key.split(".")
            for part in parts[:-1]:
                if not isinstance(node.get(part), dict):
                    node[part] = {}
                node = node[part]
            is_list = fields[key]["type"] == ROWS
            node[parts[-1]] = merge_rows(fields[key], val, node.get(parts[-1])) if is_list else val
        write_text_atomic(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    return schema


# ---- Budget Mutators ----


def toggle_budget_item(body: dict[str, Any]) -> bool:
    """Count or exclude a fixed charge from the budget total; returns the new state."""
    group, label, counted = body.get("groupe"), body.get("libelle"), body.get("compte")
    if not isinstance(group, str) or not isinstance(label, str) or not isinstance(counted, bool):
        raise ValueError("groupe, libelle et compte attendus")
    with LOCK_CONFIG:
        path = config_path("routine-config.json")
        cfg = json.loads(path.read_text(encoding="utf-8"))
        items = [
            x
            for x in budget_categories.normalize_fixed_charges(
                cfg.get("finances", {}).get("budget", {}).get("postes", [])
            )
            or []
            if x.get("groupe") == group and x.get("libelle") == label
        ]
        if len(items) != 1:
            raise ValueError("prélèvement inconnu : " + label[:REFUSED_VALUE_ECHO_CHARS])
        if counted:
            items[0].pop("hors_total", None)
        else:
            items[0]["hors_total"] = True
        write_text_atomic(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    return counted


def _month_index(iso: str) -> int:
    """Months since year 0 of a `YYYY-MM...` text, so two dates subtract into a month gap."""
    return int(iso[:ISO_YEAR_CHARS]) * MONTHS_PER_YEAR + int(iso[ISO_MONTH_START:ISO_MONTH_END])


def defer_expense(body: dict[str, Any]) -> None:
    """Move an expense to a later month (up to 6), or back to its own month."""
    uid, month = body.get("id"), body.get("mois")
    if not isinstance(uid, str) or not isinstance(month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("id et mois attendus")
    with LOCK_CONFIG:
        tx = json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))["mouvements"].get(uid)
        if not tx:
            raise ValueError("dépense inconnue")
        diff = _month_index(month) - _month_index(tx["date"])
        if not 0 <= diff <= EXPENSE_DEFER_MAX_MONTHS:
            raise ValueError("mois hors de portée")
        path = store_path("depenses-reports.json", ensure=True)
        try:
            deferred = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            deferred = {}
        if diff:
            deferred[uid] = month
        else:
            deferred.pop(uid, None)
        write_text_atomic(path, json.dumps(deferred, ensure_ascii=False, indent=2) + "\n")


def categorize_expense(body: dict[str, Any]) -> None:
    """Assign a budget category to an expense, and to its merchant when asked."""
    uid, category, apply_merchant = body.get("id"), body.get("categorie"), body.get("marchand", False)
    if not isinstance(uid, str) or not isinstance(category, str) or not isinstance(apply_merchant, bool):
        raise ValueError("id, categorie et marchand attendus")
    with LOCK_CONFIG:
        cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
        budget = cfg.get("finances", {}).get("budget", {})
        envelopes = [
            e.get("nom")
            for e in (
                budget_categories.add_shared_health_envelope(
                    budget_categories.drop_removed_envelopes(budget.get("suivi", {}))
                )
                or {}
            ).get("enveloppes", [])
        ]
        category = budget_categories.OLD_HEALTH_NAMES.get(category, category)
        valid = (
            set(envelopes)
            | {"Hors budget"}
            | set(
                budget_categories.fixed_only_groups(
                    budget_categories.normalize_fixed_charges(budget.get("postes")), envelopes
                )
            )
        )
        if category not in valid:
            raise ValueError("catégorie inconnue : " + category[:REFUSED_VALUE_ECHO_CHARS])
        tx = json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))["mouvements"].get(uid)
        if not tx:
            raise ValueError("dépense inconnue")
        path = store_path("depenses-categories.json", ensure=True)
        try:
            store = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            store = {}
        store.setdefault("ops", {})[uid] = category
        if apply_merchant:
            key = re.sub(r"^(cb|prlv|paiement)\s+", "", tx["libelle"].lower().replace("…", "")).strip()
            store.setdefault("marchands", {})[key] = category
        write_text_atomic(path, json.dumps(store, ensure_ascii=False, indent=1) + "\n")


def hide_expense(body: dict[str, Any]) -> None:
    """Hide or show an expense."""
    uid, hidden = body.get("id"), body.get("masque")
    if not isinstance(uid, str) or not isinstance(hidden, bool):
        raise ValueError("id et masque attendus")
    with LOCK_CONFIG:
        if uid not in json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))["mouvements"]:
            raise ValueError("dépense inconnue")
        path = store_path("depenses-masquees.json", ensure=True)
        try:
            ids = set(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            ids = set()
        (ids.add if hidden else ids.discard)(uid)
        write_text_atomic(path, json.dumps(sorted(ids), ensure_ascii=False, indent=1) + "\n")


def mark_care_refund(body: dict[str, Any]) -> None:
    """Tick the refund of a care by hand; « auto » drops the mark and lets the matching decide."""
    uid, mark = body.get("id"), body.get("pointage")
    if not isinstance(uid, str) or mark not in REFUND_MARKS:
        raise ValueError("id et pointage attendus")
    with LOCK_CONFIG:
        if uid not in json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))["mouvements"]:
            raise ValueError("dépense inconnue")
        path = store_path("remboursements-pointage.json", ensure=True)
        try:
            marks = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            marks = {}
        if not isinstance(marks, dict):
            marks = {}
        if mark == REFUND_MARK_AUTO:
            marks.pop(uid, None)
        else:
            marks[uid] = mark
        write_text_atomic(path, json.dumps(marks, ensure_ascii=False, indent=1) + "\n")


def set_budget_envelope(body: dict[str, Any]) -> None:
    """Set an envelope's monthly amount, or make it unlimited when None."""
    name, monthly = body.get("nom"), body.get("mois")
    if not isinstance(name, str) or (
        monthly is not None
        and (
            isinstance(monthly, bool)
            or not isinstance(monthly, (int, float))
            or not 0 <= monthly <= ENVELOPE_MONTHLY_MAX_EUR
        )
    ):
        raise ValueError("nom et mois attendus")
    with LOCK_CONFIG:
        path = config_path("routine-config.json")
        cfg = json.loads(path.read_text(encoding="utf-8"))
        envelopes = [
            e
            for e in cfg.get("finances", {}).get("budget", {}).get("suivi", {}).get("enveloppes", [])
            if e.get("nom") == name
        ]
        if len(envelopes) != 1:
            raise ValueError("enveloppe inconnue : " + name[:REFUSED_VALUE_ECHO_CHARS])
        if monthly is None:
            envelopes[0].pop("mois", None)
            envelopes[0]["sans_limite"] = True
        else:
            envelopes[0].pop("sans_limite", None)
            envelopes[0]["mois"] = round(monthly, 2)
        envelopes[0].pop("propose", None)  # chosen now: build/budget/suggestions.py leaves it alone
        write_text_atomic(path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")


# ---- Trips Import & Game Mode ----


def import_trips(handler: HttpHandler) -> None:
    """Handle POST /trips/import (raw .json or .zip Google Maps Timeline export)."""
    size = int(handler.headers.get("Content-Length") or 0)
    if not 0 < size <= IMPORT_MAX_BYTES:
        if size > 0:
            handler.rfile.read(min(size, IMPORT_MAX_BYTES))
        return send_json(
            handler,
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE if size else HTTPStatus.BAD_REQUEST,
            {"ok": False, "erreur": "Fichier vide ou trop gros (200 Mo au plus)"},
        )
    filename = urllib.parse.unquote(handler.headers.get("X-Nom") or "export.json")
    chunks, remaining = [], size
    while remaining:
        chunk = handler.rfile.read(min(remaining, IMPORT_READ_CHUNK_BYTES))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    payload = b"".join(chunks)
    suffix = ".zip" if payload[:2] == b"PK" else ".json"
    with tempfile.TemporaryDirectory(prefix="deplacements-") as tmp_dir:
        tmp_file = Path(tmp_dir) / ("export" + suffix)
        tmp_file.write_bytes(payload)
        try:
            res = subprocess.run(
                [sys.executable, str(ROOT / "collectors/trips.py"), "--fichier", str(tmp_file), "--sans-noms"],
                capture_output=True,
                text=True,
                timeout=IMPORT_TIMEOUT_SECONDS,
                cwd=ROOT,
            )
        except subprocess.TimeoutExpired:
            return send_json(handler, HTTPStatus.GATEWAY_TIMEOUT, {"ok": False, "erreur": "Import trop long"})
    summary_lines = (res.stdout or res.stderr or "").strip().splitlines()[-1:] or [""]
    summary = summary_lines[0].replace("export" + suffix, filename[:IMPORT_FILENAME_MAX_CHARS])
    if res.returncode != 0 or "aucun historique" in summary:
        err = (
            "Aucun historique de position dans ce fichier"
            if "aucun historique" in summary
            else summary[:SHORT_TEXT_MAX_CHARS]
        )
        return send_json(handler, HTTPStatus.UNPROCESSABLE_ENTITY, {"ok": False, "erreur": err})
    schedule_rebuild("Import des déplacements")
    try:
        resume = json.loads(deplacements.SUMMARY_FILE.read_text(encoding="utf-8"))

        def fmt_date(d: str) -> str:
            """ISO date (YYYY-MM-DD) to the French day-first form (DD/MM/YYYY)."""
            return "/".join(reversed(d.split("-")))

        first_day, last_day = fmt_date(resume["premier"]), fmt_date(resume["dernier"])
        summary = f"{resume['n_jours']:,} jours d'historique, du {first_day} au {last_day}".replace(",", "\u202f")
    except (FileNotFoundError, KeyError):
        pass  # no summary or no history span in it: the collector's own line is the answer
    except (OSError, ValueError) as error:
        cause = f"{type(error).__name__} {str(error)[:ERROR_DETAIL_MAX_CHARS]}"
        journal.record_incident("deplacements", f"trips summary (deplacements.json) : {cause}")
    return send_json(handler, HTTPStatus.OK, {"ok": True, "bilan": summary[:IMPORT_SUMMARY_MAX_CHARS]})


def trigger_game_mode(handler: HttpHandler) -> None:
    """Handle POST /game-mode {} or {"essai": true} via systemd game-mode services."""
    try:
        body = _read_json_body(handler, SMALL_BODY_MAX_BYTES)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": "demande illisible"})
    unit = "game-mode-check.service" if body.get("essai") is True else "game-mode@dashboard.service"
    started_at = time.time()
    try:
        subprocess.run(
            ["systemctl", "start", "--no-ask-password", unit],
            capture_output=True,
            timeout=GAME_MODE_START_TIMEOUT_SECONDS,
        )
        reply = json.loads(GAME_MODE_RESPONSE.read_text())
        fresh = datetime.datetime.fromisoformat(reply["time"]).timestamp() >= started_at - GAME_MODE_CLOCK_SKEW_SECONDS
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        reply, fresh = None, False
    if not fresh:
        return send_json(
            handler,
            HTTPStatus.BAD_GATEWAY,
            {"ok": False, "erreur": "Le serveur n’a pas répondu à la demande de mode jeu."},
        )
    return send_json(
        handler,
        HTTPStatus.OK,
        {"ok": bool(reply.get("ok")), "message": str(reply.get("message") or "")[:GAME_MODE_MESSAGE_MAX_CHARS]},
    )


# ---- POST Route Handlers ----


def _post_music(handler: HttpHandler, path: str) -> None:
    """POST /music/<action>."""
    try:
        body = _read_json_body(handler, FORM_BODY_MAX_BYTES)
        action = path.rsplit("/", 1)[1]
        dispatch = {
            "command": lambda: musique.remote_command(body.get("action"), body),
            "add": lambda: musique.add_track(body.get("playlist"), body.get("uri") or ""),
            "like": lambda: musique.like_track(body.get("id")),
            "dismiss": lambda: musique.dismiss_suggestion(body.get("playlist"), body.get("uri") or ""),
            "genre": lambda: musique.choose_genre(body.get("id") or "", body.get("uri") or "", body.get("genre") or ""),
        }[action]
        return send_json(handler, HTTPStatus.OK, {"ok": True, **dispatch()})
    except (ValueError, KeyError) as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]})
    except PermissionError as exc:
        return send_json(handler, HTTPStatus.FORBIDDEN, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(handler, HTTPStatus.BAD_GATEWAY, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]})


def _post_car(handler: HttpHandler) -> None:
    """POST /car (command) and /car/logbook (logbook entry)."""
    try:
        body = _read_json_body(handler, FORM_BODY_MAX_BYTES)
        if handler.path == "/car":
            car_command(body)
            return handler.reply(HTTPStatus.OK, b'{"ok": true}')
        logbook = car_logbook_write(body)
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except urllib.error.URLError:
        return send_json(
            handler,
            HTTPStatus.BAD_GATEWAY,
            {"ok": False, "erreur": "Service Peugeot injoignable ou commandes pas encore activées"},
        )
    except _WRITE_ERRORS as exc:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]}
        )
    schedule_rebuild("Carnet de la voiture")
    return send_json(handler, HTTPStatus.OK, {"ok": True, "carnet": logbook})


def _post_mutator(
    handler: HttpHandler,
    mutator: Callable[[Any], Any],
    rebuild_origin: str | None,
    max_bytes: int = SMALL_BODY_MAX_BYTES,
    result_key: str | None = None,
) -> None:
    """Run a JSON mutator, answer 400/500 on failure, otherwise schedule a rebuild (none without an origin)."""
    try:
        result = mutator(_read_json_body(handler, max_bytes))
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]}
        )
    if rebuild_origin:
        schedule_rebuild(rebuild_origin)
    if result_key is None:
        return handler.reply(HTTPStatus.OK, b'{"ok": true}')
    return send_json(handler, HTTPStatus.OK, {"ok": True, result_key: result})


def _post_budget(handler: HttpHandler) -> None:
    """POST /budget."""
    try:
        counted = toggle_budget_item(_read_json_body(handler, SMALL_BODY_MAX_BYTES))
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]}
        )
    schedule_rebuild("Budget")
    return handler.reply(HTTPStatus.OK, json.dumps({"ok": True, "compte": counted}).encode())


def _post_weekly_workout(handler: HttpHandler) -> None:
    """POST /weekly-workout: move, remove or plan a session of the week; the answer names the session planned."""
    try:
        from collectors import weekly_workouts as seances_semaine

        body = _read_json_body(handler)
        name = str(body.get("nom", ""))
        reply: dict[str, Any] = {"ok": True}
        if body.get("action") == "retirer":
            seances_semaine.retirer(name)
        elif body.get("action") == "planifier":
            reply["nom"] = seances_semaine.plan_session(name, str(body.get("vers", "")))
        else:
            seances_semaine.deplacer(name, str(body.get("vers", "")))
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]}
        )
    schedule_rebuild("Séance planifiée" if "nom" in reply else "Séance de la semaine déplacée ou retirée")
    return handler.reply(HTTPStatus.OK, json.dumps(reply).encode())


def _post_tv_wish(handler: HttpHandler) -> None:
    """POST /tv-wish: add or remove a TV wish."""
    try:
        body = _read_json_body(handler)
        if body.get("action") == "retirer":
            return handler.reply(HTTPStatus.OK, json.dumps({"ok": remove_tv_wish(str(body.get("cle", "")))}).encode())
        item = add_tv_wish(body)
        return send_json(handler, HTTPStatus.OK, {"ok": True, "uid": item.get("uid")})
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)[:ERROR_DETAIL_MAX_CHARS]}
        )


def _post_home(handler: HttpHandler) -> None:
    """POST /home: run a Home shortcut, or turn a switch of the home plugged in around this program."""
    try:
        body = _read_json_body(handler)
        name, follow_up = str(body.get("nom", "")), str(body.get("puis", "") or "")
        delay = min(
            max(float(body.get("delai") or HOME_SHORTCUT_DEFAULT_DELAY_SECONDS), HOME_SHORTCUT_MIN_DELAY_SECONDS),
            HOME_SHORTCUT_MAX_DELAY_SECONDS,
        )
    except (ValueError, TypeError):
        return handler.reply(HTTPStatus.BAD_REQUEST, b"{}")
    result = (run_given_gesture if is_driven() else run_home_shortcut)(name, follow_up, delay)
    if result is None:
        return handler.reply(HTTPStatus.NOT_FOUND, json.dumps({"ok": False, "erreur": "raccourci inconnu"}).encode())
    HOME_STATE["t_state"] = 0
    return send_json(handler, HTTPStatus.OK, result)


def _post_context(handler: HttpHandler) -> None:
    """POST /context: save a section's settings and rerun its collectors."""
    try:
        body = _read_json_body(handler)
        schema = write_context(str(body.get("rubrique", "")), body.get("valeurs"))
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return send_json(handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": str(exc)})
    rerun_scripts = schema.get("apres", [])
    rerun_after_context(rerun_scripts, "Réglage · " + schema["titre"])
    return handler.reply(HTTPStatus.OK, json.dumps({"ok": True, "relance": rerun_scripts}).encode())


def _post_tasks(handler: HttpHandler) -> None:
    """POST /tasks: add, move or delete a weekly task."""
    try:
        body = _read_json_body(handler)
        done = modify_tasks(body)
        if body.get("assistant"):
            google_status = sync_tasks()
            schedule_rebuild("Tâches")
            return send_json(handler, HTTPStatus.OK, {**done, "google": google_status})
        schedule_rebuild("Tâches")
        TASKS_SYNC_EVENT.set()
        return send_json(handler, HTTPStatus.OK, {"ok": True, **done})
    except ValueError as exc:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"erreur": str(exc)})
    except _WRITE_ERRORS as exc:
        return handler.reply(HTTPStatus.INTERNAL_SERVER_ERROR, json.dumps({"erreur": str(exc)}).encode())


def _post_shared_ticks(handler: HttpHandler) -> None:
    """POST /ticks: store cross-device UI ticks."""
    try:
        body = _read_json_body(handler)
        keys = body.get("cles") if isinstance(body.get("cles"), dict) else {str(body.get("k", "")): body.get("v")}
        count = write_shared_ticks(keys)
        return handler.reply(HTTPStatus.OK, json.dumps({"ecrites": count}).encode())
    except (ValueError, *_WRITE_ERRORS) as exc:
        return handler.reply(HTTPStatus.INTERNAL_SERVER_ERROR, json.dumps({"erreur": str(exc)}).encode())


@dataclass(slots=True)
class IgnoredSender:
    """A sender the owner asked to ignore, as routine-config.json keeps it."""

    sender: str
    reason: str
    date: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "expediteur": self.sender,
            "motif": self.reason,
            "date": self.date,
        }


@dataclass(slots=True)
class HandledMail:
    """A ticked mail; `expediteur` is only written when known."""

    key: str
    date: str
    sender: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        out: dict[str, Any] = {"cle": self.key, "date": self.date}
        add_set(out, ("expediteur", self.sender))
        return out


def _post_tick(handler: HttpHandler) -> None:
    """POST /tick: mark a mail as handled, or ignore its sender."""
    try:
        body = _read_json_body(handler)
        key = str(body.get("cle", ""))[:SHORT_TEXT_MAX_CHARS]
        date = str(body.get("date", ""))[:ISO_DATE_CHARS]
        done = bool(body.get("fait"))
        sender = str(body.get("expediteur", ""))[:LABEL_MAX_CHARS].strip().lower()
        if not key or not date:
            return handler.reply(HTTPStatus.BAD_REQUEST, b"{}")
        with LOCK_CONFIG:
            cfg_path = config_path("routine-config.json")
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if body.get("ignorer") and sender:
                ignored = [x for x in cfg["mails"].get("ignores", []) if x.get("expediteur") != sender]
                if done:
                    ignored.append(
                        IgnoredSender(
                            sender=sender, reason=str(body.get("motif", ""))[:SHORT_TEXT_MAX_CHARS], date=date
                        ).to_dict()
                    )
                cfg["mails"]["ignores"] = ignored
                write_text_atomic(cfg_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
                schedule_rebuild("Expéditeur ignoré")
                return handler.reply(HTTPStatus.OK, json.dumps({"ignores": len(ignored)}).encode())
            handled = [x for x in cfg["mails"].get("traites", []) if x.get("cle") != key]
            if done:
                handled.append(HandledMail(key=key, date=date, sender=sender or OMITTED).to_dict())
            cfg["mails"]["traites"] = handled
            write_text_atomic(cfg_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        schedule_rebuild("Coche")
        if key.startswith("tache:"):
            TASKS_SYNC_EVENT.set()
        return handler.reply(HTTPStatus.OK, json.dumps({"traites": len(handled)}).encode())
    except (ValueError, *_WRITE_ERRORS) as exc:
        return handler.reply(HTTPStatus.INTERNAL_SERVER_ERROR, json.dumps({"erreur": str(exc)}).encode())


def _post_refresh(handler: HttpHandler) -> None:
    """POST /refresh: refresh one page (scope) or everything."""
    try:
        scope = _read_json_body(handler).get("portee")
    except (ValueError, AttributeError):
        return handler.reply(HTTPStatus.BAD_REQUEST, b"{}")
    if scope is not None:
        if scope not in REFRESH_SCOPES:
            return handler.reply(HTTPStatus.BAD_REQUEST, json.dumps({"erreur": "page inconnue"}).encode())
        have_services_read()
        if CONTEXT_STATE["en_cours"] or (RUNNING_REFRESH["p"] and RUNNING_REFRESH["p"].poll() is None):
            journal.log_refusal("demande", "Un passage était déjà en cours")
            return handler.reply(HTTPStatus.ACCEPTED, b'{"lance": false}')
        refresh_scope = REFRESH_SCOPES[scope]
        rerun_after_context(refresh_scope.scripts, "Page · " + refresh_scope.label)
        return handler.reply(HTTPStatus.ACCEPTED, b'{"lance": true}')
    have_services_read()
    proc = RUNNING_REFRESH["p"]
    if not (proc and proc.poll() is None):
        RUNNING_REFRESH["p"] = subprocess.Popen(
            [sys.executable, str(ROOT / "refresh.py"), "--tout"],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        journal.log_refusal("demande", "Un passage était déjà en cours")
    return handler.reply(HTTPStatus.ACCEPTED, b'{"lance": true}')


_POST_ROUTES = {
    "/trips/import": import_trips,
    "/outlook-decision": post_outlook_decision,
    "/game-mode": trigger_game_mode,
    "/section-chat": post_section_chat,
    "/car": _post_car,
    "/car/logbook": _post_car,
    "/budget": _post_budget,
    "/budget-envelope": lambda h: _post_mutator(h, set_budget_envelope, "Enveloppe du budget"),
    "/expense-deferral": lambda h: _post_mutator(h, defer_expense, "Report d'une dépense"),
    "/expense-category": lambda h: _post_mutator(h, categorize_expense, "Catégorie d'une dépense"),
    "/expense-visibility": lambda h: _post_mutator(h, hide_expense, "Dépense masquée ou réaffichée"),
    "/expense-refund": lambda h: _post_mutator(h, mark_care_refund, "Pointage d'un remboursement santé"),
    "/treatments": lambda h: _post_mutator(h, write_treatments, "Traitements", 2048, "traitement"),
    "/notes": lambda h: _post_mutator(h, change_note, None, NOTE_BODY_MAX_BYTES, "note"),
    "/pacing": lambda h: _post_mutator(h, write_pacing, "Journal du Pacing", 4096, "entree"),
    "/weekly-workout": _post_weekly_workout,
    "/tv-wish": _post_tv_wish,
    "/home": _post_home,
    "/context": _post_context,
    "/tasks": _post_tasks,
    "/ticks": _post_shared_ticks,
    "/tick": _post_tick,
    "/refresh": _post_refresh,
    "/screens": lambda h: _post_mutator(h, show_screen, "Écrans du menu"),
}


# ---- POST Dispatcher ----


def handle_post(handler: HttpHandler) -> None:
    """Enforce security headers and dispatch every POST route."""
    adopt_english_path(handler)
    added = addon_post_routes()
    if not is_allowed_post(handler, {*ALLOWED_POST_PATHS, *added}):
        return handler.reply(HTTPStatus.FORBIDDEN, b"{}")

    path = handler.path
    if path.startswith("/music/"):
        return _post_music(handler, path)
    route = _POST_ROUTES.get(path) or added.get(path)
    if route:
        return route(handler)
    return _post_refresh(handler)
