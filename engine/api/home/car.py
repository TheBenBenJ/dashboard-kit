"""Client of the car's bridge: state, commands, remembered reading and the car logbook.

The bridge (psa-car-controller via car_bridge.py) can be stopped or expired, so readers keep
the last known value."""

from __future__ import annotations

import datetime
import json
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any

from api.state import RECOVERABLE_ERRORS
from core import budget_categories
from core.car_records import RecordedCost, recorded_costs, with_car_records
from core.clock import paris_today
from core.documents_index import document_url, read_documents_index
from core.followed_car import CAR, car_charges, is_described, typed_vehicle
from core.given import given
from core.given_records import records_of
from core.paths import config_path, documents_root, store_path
from core.refresh_log import record_incident

logger = logging.getLogger(__name__)

# ---- Car bridge (psa-car-controller via voiture-pont.py) ----

CAR_BRIDGE_URL = "http://127.0.0.1:5051"
CAR_BRIDGE_DIR = Path(os.environ.get("DASHBOARD_CAR_BRIDGE") or Path.home() / ".local/share/psa-car-controller")
CAR_ACTIONS = {
    "verrouiller": "/lock_door/{vin}/1",
    "deverrouiller": "/lock_door/{vin}/0",
    "clim_on": "/preconditioning/{vin}/1",
    "clim_off": "/preconditioning/{vin}/0",
    "charge_on": "/charge_now/{vin}/1",
    "charge_off": "/charge_now/{vin}/0",
    "klaxon": "/horn/{vin}/1",
    "feux": "/lights/{vin}/10",
    "reveil": "/wakeup/{vin}",
    "heure_charge": "/charge_hour?vin={vin}&hour={heure}&minute={minute}",
}
CAR_COOLDOWNS = {"reveil": 1200}  # seconds between two wake-up requests
CAR_STATE: dict[str, Any] = {"vin": None, "last_summary": None, "sent_at": {}, "caches": {}, "remembered": None}
CAR_MEMORY_FILE = store_path("voiture-releve.json", ensure=True)
LOCK_CAR_MEMORY = threading.Lock()
HOSTING_DIR = Path.home() / ".local/share/hosted-apps"


SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
PRIVATE_FILE_MODE = 0o600  # owner read/write only: the car memory and logbook are personal
ISO_DATE_CHARS = 10  # YYYY-MM-DD
ISO_MINUTE_CHARS = 16  # YYYY-MM-DDTHH:MM
MAX_HOUR = 23
MAX_MINUTE = 59
LOGBOOK_UID_CHARS = 10
SECONDS_PER_DAY = 86400
CAR_BRIDGE_TIMEOUT_SECONDS = 15
CAR_COMMAND_TIMEOUT_SECONDS = 30
CAR_DEFAULT_COOLDOWN_SECONDS = 15
CAR_COOLDOWN_IN_MINUTES_ABOVE_SECONDS = 90
CAR_SHEET_TTL_SECONDS = SECONDS_PER_DAY
CAR_SERVICE_TTL_SECONDS = 6 * SECONDS_PER_HOUR
CAR_ALERTS_TTL_SECONDS = SECONDS_PER_HOUR
CAR_HISTORY_TTL_SECONDS = 600
CAR_HISTORY_ITEMS = 8
CAR_MEMORY_INCIDENT_CATEGORY = "voiture"
LOGBOOK_SUBJECT_MAX_CHARS = 160
LOGBOOK_GARAGE_MAX_CHARS = 120
LOGBOOK_NUMBER_LIMITS = (("km", 2_000_000), ("montant", 100_000))


def car_call(path: str, timeout: int = CAR_BRIDGE_TIMEOUT_SECONDS) -> Any:
    """GET one endpoint of the local psa-car-controller bridge and decode its JSON (null when empty)."""
    req = urllib.request.Request(CAR_BRIDGE_URL + path, headers={"X-Dashboard": "1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read() or b"null")


def car_cached(key: str, path: str, ttl: int) -> Any:
    """Cache slow-moving car endpoints; keep previous value if Stellantis does not respond."""
    cached = CAR_STATE["caches"].get(key)
    if cached and time.time() - cached[0] < ttl:
        return cached[1]
    try:
        value = car_call(path)
    except RECOVERABLE_ERRORS:
        value = cached[1] if cached else None
    CAR_STATE["caches"][key] = (time.time(), value)
    return value


@dataclass(slots=True)
class CarSummary:
    """The car's reading as the page shows it (and voiture-releve.json remembers it); None when the bridge lacks it.

    Levels in percent, ranges and mileage in km, durations as ISO 8601 (`PT1H`), temperature in °C, 12 V battery
    in volts.
    """

    battery: Any
    electric_range: Any
    fuel: Any
    fuel_range: Any
    mileage: Any
    plugged: Any
    charging: Any
    charge_remaining: Any
    charge_time: Any
    air_conditioning: Any
    doors: Any
    temperature: Any
    ignition: Any
    moving: Any
    lat: Any
    lon: Any
    battery_health: Any
    battery_12v: Any
    read_at: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the flat wire keys of the car screen."""
        return {
            "batterie": self.battery,
            "autonomie_elec": self.electric_range,
            "carburant": self.fuel,
            "autonomie_carburant": self.fuel_range,
            "km": self.mileage,
            "branchee": self.plugged,
            "charge": self.charging,
            "charge_reste": self.charge_remaining,
            "charge_heure": self.charge_time,
            "clim": self.air_conditioning,
            "portes": self.doors,
            "temperature": self.temperature,
            "contact": self.ignition,
            "roule": self.moving,
            "lat": self.lat,
            "lon": self.lon,
            "sante_batterie": self.battery_health,
            "batterie_12v": self.battery_12v,
            "releve": self.read_at,
        }


@dataclass(slots=True)
class CarDocument:
    """A car paper found in the iCloud papers folder, with the address that serves it."""

    name: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the car screen."""
        return {"nom": self.name, "url": self.url}


@dataclass(slots=True)
class CarCost:
    """A fixed charge of the budget tagged as the car's."""

    label: Any
    amount: Any
    provider: Any
    rhythm: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the budget items."""
        return {"libelle": self.label, "montant": self.amount, "organisme": self.provider, "rythme": self.rhythm}


@dataclass(slots=True)
class CarExtras:
    """The local part of the car screen: logbook, papers and budget costs."""

    logbook: dict[str, Any]
    documents: list[dict[str, Any]]
    costs: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the car screen."""
        return {"carnet": self.logbook, "documents": self.documents, "couts": self.costs}


def car_summary(status: dict[str, Any]) -> dict[str, Any]:
    """Project psa-car-controller status to the flat structure expected by the UI."""
    energy = {e.get("type"): e for e in status.get("energy") or []}
    elec, fuel = energy.get("Electric") or {}, energy.get("Fuel") or {}
    charging_state = elec.get("charging") or {}
    coords = ((status.get("last_position") or {}).get("geometry") or {}).get("coordinates") or []
    dates: list[Any] = [e.get("updated_at") for e in (elec, fuel) if e.get("updated_at")]
    return CarSummary(
        battery=elec.get("level"),
        electric_range=elec.get("autonomy"),
        fuel=fuel.get("level"),
        fuel_range=fuel.get("autonomy"),
        mileage=(status.get("timed_odometer") or {}).get("mileage"),
        plugged=charging_state.get("plugged"),
        charging=charging_state.get("status"),
        charge_remaining=charging_state.get("remaining_time"),
        charge_time=charging_state.get("next_delayed_time"),
        air_conditioning=((status.get("preconditionning") or {}).get("air_conditioning") or {}).get("status"),
        doors=(status.get("doors_state") or {}).get("locked_state"),
        temperature=((status.get("environment") or {}).get("air") or {}).get("temp"),
        ignition=(status.get("ignition") or {}).get("type"),
        moving=(status.get("kinetic") or {}).get("moving"),
        lat=coords[1] if len(coords) > 1 else None,
        lon=coords[0] if coords else None,
        battery_health=((elec.get("battery") or {}).get("health") or {}).get("capacity"),
        battery_12v=(status.get("battery") or {}).get("voltage"),
        read_at=max(dates) if dates else None,
    ).to_dict()


def given_summary(told: dict[str, Any]) -> dict[str, Any]:
    """The reading of a service plugged in around this program (`car.json`), in the words of the bridge."""
    minutes, is_locked = told.get("charge_minutes"), told.get("locked")
    return CarSummary(
        battery=told.get("battery"),
        electric_range=told.get("electric_range"),
        fuel=told.get("fuel"),
        fuel_range=told.get("fuel_range"),
        mileage=told.get("mileage"),
        plugged=told.get("plugged"),
        charging="InProgress" if told.get("charging") else None,
        charge_remaining=f"PT{minutes}M" if minutes else None,
        charge_time=None,
        air_conditioning="Enabled" if told.get("climate") else None,
        doors=None if is_locked is None else ["Locked" if is_locked else "Unlocked"],
        temperature=told.get("temperature"),
        ignition=None,
        moving=None,
        lat=told.get("lat"),
        lon=told.get("lon"),
        battery_health=told.get("battery_health"),
        battery_12v=told.get("battery_12v"),
        read_at=told.get("read_at"),
    ).to_dict()


def car_logbook_read() -> dict[str, Any]:
    """Read the local car logbook (voiture.json), or an empty one when it does not exist yet."""
    try:
        return json.loads(store_path("voiture.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"vehicule": {}, "entretiens": [], "echeances": []}


def _with_recorded_costs(charges: list[dict[str, Any]], recorded: list[RecordedCost]) -> list[dict[str, Any]]:
    """The charges of the budget, then what only the papers tell: the same company or name is one cost."""
    known = {str(charge.get(key) or "").casefold() for charge in charges for key in ("libelle", "organisme")} - {""}
    added = [cost for cost in recorded if not {cost.label.casefold(), cost.company.casefold()} & known]
    return charges + [CarCost(cost.label, cost.monthly, cost.company, None).to_dict() for cost in added]


def _documents_in(folder: str, files_cfg: dict[str, Any]) -> list[PurePath]:
    """The documents of a folder of the owner, by their place; from the last index when the disk cannot be read."""
    root = documents_root(files_cfg)
    if not folder or root is None:
        return []
    if not root.is_dir():
        index = read_documents_index(files_cfg)
        return list(index.documents_in(folder)) if index else []
    try:
        return [path.relative_to(root) for path in (root / folder).rglob("*") if path.is_file()]
    except OSError as error:
        logger.warning("papers of the car unreadable: %s", error)
        return []


def _car_papers(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The papers of the car, the last name first: the files of its folder that carry one of its names."""
    files_cfg = cfg.get("papiers") or {}
    patterns = (cfg.get("voiture") or {}).get("documents") or {}
    extensions = {extension.lower() for extension in files_cfg.get("extensions", ["pdf"])}
    documents = _documents_in(patterns.get("dossier", ""), files_cfg)
    return [
        CarDocument(name=document.stem, url=document_url(str(document))).to_dict()
        for document in sorted(documents, key=lambda document: document.name, reverse=True)
        if document.suffix.lower().lstrip(".") in extensions
        and any(word in document.name for word in patterns.get("motifs", []))
    ]


def car_extras() -> dict[str, Any]:
    """Return local car logbook, matching iCloud documents, and car budget items."""
    cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    items = (
        budget_categories.normalize_fixed_charges(((cfg.get("finances") or {}).get("budget") or {}).get("postes") or [])
        or []
    )
    costs = [
        CarCost(
            label=p.get("libelle"), amount=p.get("montant"), provider=p.get("organisme"), rhythm=p.get("rythme")
        ).to_dict()
        for p in car_charges(items, cfg)
    ]
    records = records_of(CAR)
    costs = _with_recorded_costs(costs, recorded_costs(records, paris_today()))
    logbook = car_logbook_read()
    if vehicle := typed_vehicle(cfg):
        logbook["vehicule"] = {**vehicle, **(logbook.get("vehicule") or {})}
    logbook = with_car_records(logbook, records)
    return CarExtras(logbook=logbook, documents=_car_papers(cfg), costs=costs).to_dict()


def car_hosting() -> dict[str, str | None] | None:
    """On macOS, read home-server hosting switch timestamps; None on Linux server."""
    if sys.platform != "darwin":
        return None
    result: dict[str, str | None] = {"depuis": None, "serveur_eteint": None}
    try:
        lines = (HOSTING_DIR / ".host").read_text(encoding="utf-8").splitlines()
        if lines and lines[0].strip().startswith("mac") and len(lines) > 1:
            result["depuis"] = lines[1].strip().replace(" ", "T")[:ISO_MINUTE_CHARS] or None
    except OSError:
        pass
    try:
        since = json.loads((HOSTING_DIR / ".server-off").read_text(encoding="utf-8")).get("since")
        if isinstance(since, (int, float)):
            result["serveur_eteint"] = datetime.datetime.fromtimestamp(since).isoformat(timespec="minutes")
    except (OSError, ValueError, AttributeError, OverflowError):
        pass
    return result


def car_remember(payload: dict[str, Any]) -> None:
    """Persist the last valid bridge reading (0600, gitignored) whenever it changes."""
    sheet = payload.get("fiche")
    snapshot = {
        "etat": payload.get("etat"),
        "revision": payload.get("revision"),
        "fiche": {"pictures": ((sheet.get("pictures") if isinstance(sheet, dict) else None) or [])[:1]},
        "trajets": payload.get("trajets") or [],
        "charges": payload.get("charges") or [],
    }
    if not snapshot["etat"] or CAR_STATE["remembered"] == snapshot:
        return
    with LOCK_CAR_MEMORY:
        tmp = CAR_MEMORY_FILE.with_name(CAR_MEMORY_FILE.name + ".tmp")
        try:
            with os.fdopen(
                os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE), "w", encoding="utf-8"
            ) as out:
                json.dump(
                    {**snapshot, "garde_le": datetime.datetime.now().isoformat(timespec="minutes")},
                    out,
                    ensure_ascii=False,
                    indent=1,
                    default=str,
                )
            os.chmod(tmp, PRIVATE_FILE_MODE)
            tmp.replace(CAR_MEMORY_FILE)
            CAR_STATE["remembered"] = snapshot
        except OSError as error:
            record_incident(
                CAR_MEMORY_INCIDENT_CATEGORY, f"dernier relevé de la voiture non enregistré ({type(error).__name__})"
            )


def car_recall(payload: dict[str, Any]) -> None:
    """Populate payload from last saved snapshot when the car bridge is unreachable."""
    try:
        saved = json.loads(CAR_MEMORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(saved, dict) or not isinstance(saved.get("etat"), dict):
        return
    payload["etat"] = payload["etat"] or saved["etat"]
    payload["garde_le"] = saved.get("garde_le")
    try:
        delta_days = max(
            0, (datetime.date.today() - datetime.date.fromisoformat(str(saved.get("garde_le"))[:ISO_DATE_CHARS])).days
        )
    except ValueError:
        delta_days = 0
    rev: Any = saved.get("revision") if isinstance(saved.get("revision"), dict) else {}
    rev = {k: v - delta_days if k.startswith("days") and isinstance(v, (int, float)) else v for k, v in rev.items()}
    if any(v is not None for v in rev.values()):
        payload["revision"] = rev
    for key in ("fiche", "trajets", "charges"):
        if saved.get(key):
            payload[key] = saved[key]


def _state_without_bridge(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The screen of a car no bridge reads: a service plugged in around does, or only what the person writes.

    None when the car is the bridge's. `saisie` lets the page add due dates.
    """
    told = given(CAR)
    if told is None and (is_described() or CAR_BRIDGE_DIR.is_dir()):
        return None
    kept = {**payload, "commandes": False, "saisie": True}
    if told is None:
        return {**kept, "connexion": "a_la_main"}
    kept |= {"connexion": "service", "etat": given_summary(told)}
    car_remember(kept)
    return kept


def car_state() -> dict[str, Any]:
    """Return latest known car state from the local bridge without waking the vehicle."""
    payload = {
        "connexion": "ok",
        "commandes": (CAR_BRIDGE_DIR / "otp.bin").exists(),
        "etat": None,
        **car_extras(),
    }
    if (kept := _state_without_bridge(payload)) is not None:
        return kept
    hosting = car_hosting()
    if hosting is not None:
        payload["hebergement"] = hosting
    elif not (CAR_BRIDGE_DIR / "config.json").exists():
        return {**payload, "connexion": "a_connecter", "commandes": False}
    try:
        if not CAR_STATE["vin"]:
            vehicles: Any = car_call("/get_vehicles") or [{}]
            CAR_STATE["vin"] = vehicles[0].get("vin")
        status = car_call(f"/get_vehicleinfo/{CAR_STATE['vin']}?from_cache=1")
        CAR_STATE["last_summary"] = car_summary(status)
    except urllib.error.HTTPError:
        payload["connexion"] = "expiree"
    except (urllib.error.URLError, OSError, ValueError, AttributeError, IndexError):
        payload["connexion"] = "sur_le_mac" if hosting is not None else "pont_arrete"
    payload["etat"] = CAR_STATE["last_summary"]
    if payload["connexion"] == "ok":
        payload["fiche"] = car_cached("fiche", "/pont/vehicule", CAR_SHEET_TTL_SECONDS)
        revision = car_cached("revision", "/pont/entretien", CAR_SERVICE_TTL_SECONDS) or {}
        payload["revision"] = {
            k: revision.get(k) for k in ("mileageBeforeMaintenance", "daysBeforeMaintenance", "daysBeforeMaintenace")
        }
        alerts = car_cached("alertes", "/pont/alertes", CAR_ALERTS_TTL_SECONDS)
        payload["alertes"] = (
            None
            if alerts is None
            else [
                {k: a.get(k) for k in ("type", "active")} for a in (alerts.get("_embedded") or {}).get("alerts") or []
            ]
        )
        trips = car_cached("trajets", "/vehicles/trips", CAR_HISTORY_TTL_SECONDS) or []
        payload["trajets"] = [
            {
                k: t.get(k)
                for k in ("start_at", "distance", "duration", "consumption_km", "consumption_fuel_km", "speed_average")
            }
            for t in trips[-CAR_HISTORY_ITEMS:]
        ]
        payload["charges"] = (car_cached("charges", "/vehicles/chargings", CAR_HISTORY_TTL_SECONDS) or [])[
            -CAR_HISTORY_ITEMS:
        ]
        car_remember(payload)
    else:
        car_recall(payload)
    return payload


def car_command(body: dict[str, Any] | None) -> bool:
    """Send a whitelisted command to the car bridge with per-action cooldown checks."""
    action = str((body or {}).get("action", ""))
    if action not in CAR_ACTIONS:
        raise ValueError("Commande inconnue")
    params = {}
    if action == "heure_charge":
        hour, minute = (body or {}).get("heure"), (body or {}).get("minute")
        if not (type(hour) is int and type(minute) is int and 0 <= hour <= MAX_HOUR and 0 <= minute <= MAX_MINUTE):
            raise ValueError("Heure invalide")
        params = {"heure": hour, "minute": minute}
    if not CAR_STATE["vin"]:
        vehicles: Any = car_call("/get_vehicles") or [{}]
        CAR_STATE["vin"] = vehicles[0].get("vin")
    if not CAR_STATE["vin"]:
        raise ValueError("Voiture pas encore connectée")
    cooldown = CAR_COOLDOWNS.get(action, CAR_DEFAULT_COOLDOWN_SECONDS)
    remaining = cooldown - (time.time() - CAR_STATE["sent_at"].get(action, 0))
    if remaining > 0:
        msg = (
            f"Déjà demandé, réessaie dans {int(remaining // SECONDS_PER_MINUTE)} min"
            if remaining > CAR_COOLDOWN_IN_MINUTES_ABOVE_SECONDS
            else f"Déjà demandé, réessaie dans {int(remaining) + 1} s"
        )
        raise ValueError(msg)
    CAR_STATE["sent_at"][action] = time.time()
    reply = car_call(CAR_ACTIONS[action].format(vin=CAR_STATE["vin"], **params), timeout=CAR_COMMAND_TIMEOUT_SECONDS)
    if reply is False or (isinstance(reply, dict) and reply.get("error")):
        CAR_STATE["sent_at"].pop(action, None)
        raise ValueError((reply or {}).get("error") or "Commande refusée par le service Peugeot")
    return True


def _parse_logbook_day(value: Any) -> str:
    """Normalize a logbook date to ISO format, or refuse it with the message the form shows."""
    try:
        return datetime.date.fromisoformat(str(value)).isoformat()
    except ValueError as error:
        raise ValueError("Date invalide") from error


def _build_maintenance_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Validate one maintenance form entry and give it a short unique id."""
    subject = str(entry.get("objet") or "").strip()[:LOGBOOK_SUBJECT_MAX_CHARS]
    if not subject:
        raise ValueError("Dis ce qui a été fait")
    row: dict[str, Any] = {
        "uid": uuid.uuid4().hex[:LOGBOOK_UID_CHARS],
        "date": _parse_logbook_day(entry.get("date")),
        "objet": subject,
        "garage": str(entry.get("garage") or "").strip()[:LOGBOOK_GARAGE_MAX_CHARS],
    }
    for key, maximum in LOGBOOK_NUMBER_LIMITS:
        if entry.get(key) not in (None, ""):
            try:
                row[key] = float(str(entry[key]).replace(",", ".").replace(" ", ""))
            except ValueError as error:
                raise ValueError("Nombre invalide") from error
            if not 0 <= row[key] <= maximum:
                raise ValueError("Nombre invalide")
    return row


def _build_due(entry: dict[str, Any]) -> dict[str, Any]:
    """Validate a due date typed on the page; `ajoutee` lets the page take it away again."""
    title = str(entry.get("titre") or "").strip()[:LOGBOOK_SUBJECT_MAX_CHARS]
    if not title:
        raise ValueError("Dis ce qui est à prévoir")
    return {
        "id": uuid.uuid4().hex[:LOGBOOK_UID_CHARS],
        "titre": title,
        "date": _parse_logbook_day(entry.get("date")),
        "ajoutee": True,
    }


def _apply_logbook_mutation(data: dict[str, Any], body: dict[str, Any]) -> None:
    """Apply exactly one logbook change (add, remove, confirm or re-date) to the loaded logbook."""
    if body.get("entretien"):
        data.setdefault("entretiens", []).append(_build_maintenance_entry(body["entretien"]))
    elif body.get("retirer"):
        data["entretiens"] = [x for x in data.get("entretiens", []) if x.get("uid") != str(body["retirer"])]
    elif body.get("prevoir"):
        data.setdefault("echeances", []).append(_build_due(body["prevoir"]))
    elif body.get("oublier"):
        data["echeances"] = [x for x in data.get("echeances", []) if x.get("id") != str(body["oublier"])]
    elif body.get("echeance"):
        target = next((x for x in data.get("echeances", []) if x.get("id") == str(body["echeance"].get("id"))), None)
        if not target:
            raise ValueError("Échéance inconnue")
        target["date"], target["a_verifier"] = _parse_logbook_day(body["echeance"].get("date")), False
    elif body.get("confirmer"):
        target = next((x for x in data.get("entretiens", []) if x.get("uid") == str(body["confirmer"])), None)
        if not target:
            raise ValueError("Intervention inconnue")
        target["a_verifier"] = False
    else:
        raise ValueError("Requête invalide")


def car_logbook_write(body: Any) -> dict[str, Any]:
    """Update voiture.json (0600, gitignored): add/remove/confirm maintenance or update due dates."""
    if not isinstance(body, dict):
        raise ValueError("Requête invalide")
    data = car_logbook_read()
    _apply_logbook_mutation(data, body)
    path = store_path("voiture.json", ensure=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, PRIVATE_FILE_MODE)
    tmp.replace(path)
    return data
