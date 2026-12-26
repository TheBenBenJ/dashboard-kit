"""Home tiles stage: treatment reminders, file/VAT/mail-sorting alerts, car deadlines and fuel, daily knowledge."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
from typing import Any

from build.admin.tiles import candidate_dirs, freshest_copy, outlook_tiles, tidy_tile
from build.context import INCIDENTS, date_fr
from build.due_reminders import booster_tiles, car_due_tiles
from build.health.treatments import pharmacy_reminder_tile, treatments_state
from build.store_incidents import report_store_failure
from core.car_records import with_car_records
from core.clock import PARIS_TZ
from core.follow_ups import due_follow_ups, read_follow_ups
from core.given_records import CAR, MEDICAL, records_of
from core.models import ActionTile
from core.paths import store_path
from core.problem_answers import done_follow_ups

from .common import BUILD_ERRORS, record_build_failure, say
from .inbox import spam_tile_title
from .shapes import DailyKnowledge

Tiles = list[dict[str, Any]]

MAIL_SORTING_STALE_SECONDS = 3600
MAIL_WITHOUT_FOLDER_ALERT_COUNT = 5
SPAM_SUBJECT_MAX_CHARS = 60
# Gmail's web spam folder: the mails to review are there, so the tile opens it directly.
GMAIL_SPAM_URL = "https://mail.google.com/mail/u/0/#spam"
RULES_ERROR_MAX_CHARS = 140
# Fuel left in the car's tank (hybrid: the battery has its own reading), in percent of the tank and in km of range:
# at or under the low marks a « Faire le plein » reminder shows, at or under the urgent ones it turns « Urgent ».
FUEL_LOW_PERCENT = 20
FUEL_LOW_RANGE_KM = 100
FUEL_URGENT_PERCENT = 10
FUEL_URGENT_RANGE_KM = 50
ISO_DATE_LENGTH = 10  # YYYY-MM-DD


def _append_treatment_tiles(tiles: Tiles) -> None:
    """Add the pharmacy visit, then the pending and done treatment reminders of the Pacing tab."""
    try:
        state = treatments_state() or {}
        pharmacy_tile = pharmacy_reminder_tile(state) if state else None
        if pharmacy_tile:
            tiles.append(pharmacy_tile)
        for r in (state.get("rappels") or []) + (state.get("rappels_faits") or []):
            tiles.append(
                ActionTile(
                    theme="pacing",
                    section="Traitement",
                    reminder_id=r["id"],
                    done=bool(r.get("fait")),
                    icon=r.get("icone") or "rk-tel",
                    title=r.get("court") or r["titre"],
                    reason=r.get("sous", ""),
                    priority="moyenne",
                ).to_dict()
            )
    except BUILD_ERRORS as exc:
        say(f"accueil : rappels non lus, {exc}")
        record_build_failure("pacing", "Rappels de traitement : tuiles non construites", exc)


def _epoch_date(epoch: int) -> datetime.date:
    """Calendar date in Europe/Paris, matching `brief_date` and `paris_today()`."""
    if PARIS_TZ is not None:
        return datetime.datetime.fromtimestamp(epoch, PARIS_TZ).date()
    return datetime.date.fromtimestamp(epoch)


def _follow_up_tiles(today: datetime.date) -> Tiles:
    """The due follow-ups; a ticked one stays, ticked, for the rest of its day."""
    done = done_follow_ups()
    tiles: Tiles = []
    for follow_up in due_follow_ups(read_follow_ups(store_path("follow-ups.json")), today):
        done_at = done.get(follow_up.identifier)
        if done_at and _epoch_date(done_at) != today:
            continue
        tiles.append(
            ActionTile(
                theme="a-traiter",
                section="Rappel daté",
                reminder_id=follow_up.identifier,
                done=bool(done_at),
                icon="rk-epingle",
                title=follow_up.text,
                reason=follow_up.todo or f"Prévu le {follow_up.day:%d/%m}",
                priority="moyenne",
            ).to_dict()
        )
    return tiles


def _append_follow_up_tiles(tiles: Tiles, brief_date: str) -> None:
    """Add the owner's dated follow-ups."""
    try:
        tiles.extend(_follow_up_tiles(datetime.date.fromisoformat(brief_date)))
    except (OSError, ValueError) as exc:
        say(f"accueil : rappels datés non lus, {exc}")
        record_build_failure("a-traiter", "Rappels datés : tuiles non construites", exc)


def _vat_tile() -> dict[str, Any] | None:
    """The VAT-check tile when the file-sorter state says receipts are missing."""
    state_dir = Path(os.environ.get("DASHBOARD_FILE_SORTING") or Path.home() / ".local/share/file-sorter")
    vat_path = state_dir / "vat-state.json"
    vat = json.loads(vat_path.read_text(encoding="utf-8")) if vat_path.exists() else {}
    if not vat.get("a_faire"):
        return None
    return ActionTile(
        theme="papiers",
        section="Fichiers",
        icon="rk-calcul",
        title=vat.get("titre") or "Contrôle TVA : justificatifs à compléter",
        reason=vat.get("resume", ""),
        priority="moyenne",
        url=vat.get("lien"),
    ).to_dict()


def _append_file_and_vat_tiles(tiles: Tiles) -> None:
    """Add the 'files to tidy' and VAT-check tiles."""
    try:
        tile = tidy_tile()
        if tile:
            tiles.append(tile)
    except BUILD_ERRORS as exc:
        say(f"accueil : fichiers à ranger non lus, {exc}")
        record_build_failure("papiers", "Fichiers à ranger : tuile non construite", exc)
    try:
        vat = _vat_tile()
        if vat:
            tiles.append(vat)
    except (OSError, ValueError) as exc:
        say(f"accueil : état des fichiers non lu, {exc}")
        record_build_failure("papiers", "Contrôle TVA : état non lu", exc)


def _record_gmail_state_incidents(state: dict[str, Any]) -> None:
    """Queue incidents for stale or blocked Gmail sorting state."""
    sync = state.get("sync") or {}
    if sync.get("statut") in ("a_activer", "erreur", "retard"):
        INCIDENTS.append(("a-traiter", f"Filtres Gmail non synchronisés : {sync.get('detail') or sync['statut']}"))
    if state.get("regles_erreur"):
        INCIDENTS.append(
            ("a-traiter", f"Règles Gmail bloquées par le contrôle : {state['regles_erreur'][:RULES_ERROR_MAX_CHARS]}")
        )
    if (state.get("sans_libelle") or 0) >= MAIL_WITHOUT_FOLDER_ALERT_COUNT:
        INCIDENTS.append(
            ("a-traiter", f"{state['sans_libelle']} mails récents sans dossier : le rangement ne suit plus")
        )


def _gmail_sorting_state() -> dict[str, Any]:
    """Freshest `mail-state.json`, or `{}` (with an incident) when it stopped being written."""
    dirs = candidate_dirs(
        "DASHBOARD_MAIL_SORTING",
        Path.home() / ".local/share/mail-sorter",
        Path.home() / ".local/share/hosted-apps/data/mail-sorting",
        Path.home() / "data/mail-sorting",
    )
    state, updated, _ = freshest_copy("mail-state.json", dirs, "maj")
    state = state or {}
    if updated and (datetime.datetime.now() - updated).total_seconds() > MAIL_SORTING_STALE_SECONDS:
        _, seen, _ = freshest_copy("state.json", dirs, "maj")
        still_running = seen and (datetime.datetime.now() - seen).total_seconds() <= MAIL_SORTING_STALE_SECONDS
        INCIDENTS.append(
            (
                "a-traiter",
                f"Rangement Gmail : mail-state.json n'est plus écrit depuis le {date_fr(updated)}, "
                "le rangement tourne pourtant"
                if still_running
                else f"Rangement Gmail à l'arrêt : dernier passage le {date_fr(updated)}",
            )
        )
        state = {}
    return state


def _spam_tile(spam: list[dict[str, Any]]) -> dict[str, Any]:
    """The tile listing spam-folder mails awaiting review."""
    return ActionTile(
        theme="a-traiter",
        section="À traiter",
        icon="mail",
        title=spam_tile_title(len(spam)),
        reason=f"{spam[0]['de']} : {spam[0]['objet'][:SPAM_SUBJECT_MAX_CHARS]}",
        priority="basse",
        url=GMAIL_SPAM_URL,
    ).to_dict()


def _append_mail_sorting_tiles(tiles: Tiles) -> None:
    """Add Outlook and Gmail sorting tiles and incidents."""
    try:
        tiles.extend(outlook_tiles())
    except BUILD_ERRORS as exc:
        say(f"accueil : état du tri Outlook non lu, {exc}")
        record_build_failure("a-traiter", "Tri Outlook : tuile non construite", exc)
    try:
        state = _gmail_sorting_state()
        _record_gmail_state_incidents(state)
        if state.get("spam_a_verifier"):
            tiles.append(_spam_tile(state["spam_a_verifier"]))
    except (OSError, ValueError) as exc:
        say(f"accueil : état des mails non lu, {exc}")
        record_build_failure("a-traiter", "Rangement Gmail : état non lu", exc)


def _read_store(name: str) -> dict[str, Any]:
    """A JSON object of the stores, empty when the file does not exist."""
    path = store_path(name)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return data if isinstance(data, dict) else {}


def _append_car_deadline_tiles(tiles: Tiles, brief_date: str) -> None:
    """Add a tile per car deadline that is near, those of the papers included."""
    try:
        logbook = with_car_records(_read_store("voiture.json"), records_of(CAR))
        reading = _read_store("voiture-releve.json").get("etat") or {}
        mileage = reading.get("km") or (logbook.get("vehicule") or {}).get("km")
        tiles.extend(car_due_tiles(logbook, mileage, datetime.date.fromisoformat(brief_date)))
    except BUILD_ERRORS as exc:
        say(f"accueil : carnet de la voiture non lu, {exc}")
        record_build_failure("voiture", "Carnet de la voiture : échéances non lues", exc)


def _append_booster_tiles(tiles: Tiles, brief_date: str) -> None:
    """Add a tile per vaccine booster that is near, by the medical papers."""
    try:
        tiles.extend(booster_tiles(records_of(MEDICAL), datetime.date.fromisoformat(brief_date)))
    except BUILD_ERRORS as exc:
        say(f"accueil : rappels de vaccin non lus, {exc}")
        record_build_failure("pacing", "Rappels de vaccin : tuiles non construites", exc)


def _at_or_under(value: Any, mark: float) -> bool:
    """Whether a reading is known and at or under its mark (an unknown one never alerts)."""
    return isinstance(value, (int, float)) and value <= mark


def fuel_tile(reading: dict[str, Any], today: datetime.date) -> dict[str, Any] | None:
    """The « Faire le plein » reminder when the remembered car reading shows little fuel left, else None.

    `reading` is the `etat` of `voiture-releve.json` (`carburant` in %, `autonomie_carburant` in km, `releve`).
    """
    level, fuel_range = reading.get("carburant"), reading.get("autonomie_carburant")
    if not isinstance(level, (int, float)) and not isinstance(fuel_range, (int, float)):
        return None

    if not (_at_or_under(level, FUEL_LOW_PERCENT) or _at_or_under(fuel_range, FUEL_LOW_RANGE_KM)):
        return None
    urgent = _at_or_under(level, FUEL_URGENT_PERCENT) or _at_or_under(fuel_range, FUEL_URGENT_RANGE_KM)
    parts: list[str] = []
    if isinstance(level, (int, float)):
        parts.append(f"{level:.0f} % d'essence")
    if isinstance(fuel_range, (int, float)):
        parts.append(f"{fuel_range:.0f} km d'autonomie")
    read_day = str(reading.get("releve") or "")[:ISO_DATE_LENGTH]
    if read_day and read_day != today.isoformat():
        parts.append("relevé " + date_fr(read_day, "rel", today=today))
    return ActionTile(
        theme="voiture",
        section="Voiture",
        icon="rk-carburant",
        title="Faire le plein",
        reason=" · ".join(parts),
        priority="haute" if urgent else "moyenne",
    ).to_dict()


def _append_fuel_tile(tiles: Tiles, brief_date: str) -> None:
    """Add the fuel reminder from the car reading the page server keeps (`voiture-releve.json`, every 5 min)."""
    try:
        path = store_path("voiture-releve.json")
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        reading = saved.get("etat") if isinstance(saved, dict) else None
        tile = fuel_tile(reading, datetime.date.fromisoformat(brief_date)) if isinstance(reading, dict) else None
        if tile:
            tiles.append(tile)
    except (OSError, ValueError) as exc:
        say(f"accueil : relevé de la voiture non lu, {exc}")
        record_build_failure("voiture", "Relevé de la voiture : carburant non lu", exc)


def _daily_knowledge() -> dict[str, Any]:
    """The 'savoir' block; the file is optional: a missing one yields an empty list, a damaged one too, reported."""
    try:
        data = json.loads(store_path("savoir.json").read_text(encoding="utf-8"))
        return DailyKnowledge(
            date=data.get("date"), items=data.get("items", []), source=data.get("source", "")
        ).to_dict()
    except FileNotFoundError:
        return DailyKnowledge(items=[]).to_dict()
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "a-traiter", "savoir.json", "Savoir du jour", error)
        return DailyKnowledge(items=[]).to_dict()


def attach_home_tiles(brief: dict[str, Any], *, now: datetime.datetime, quotes_updated_at: str | None) -> None:
    """Append treatment reminders, file/VAT/Outlook/Gmail sorting alerts, car deadlines and fuel, daily knowledge."""
    tiles = brief.setdefault("tuiles", [])
    _append_treatment_tiles(tiles)
    _append_follow_up_tiles(tiles, brief["date"])
    _append_file_and_vat_tiles(tiles)
    _append_mail_sorting_tiles(tiles)
    _append_booster_tiles(tiles, brief["date"])
    _append_car_deadline_tiles(tiles, brief["date"])
    _append_fuel_tile(tiles, brief["date"])
    brief["savoir"] = _daily_knowledge()
    brief["donnees_a"] = now.isoformat(timespec="minutes")
    brief["cours_a"] = quotes_updated_at
