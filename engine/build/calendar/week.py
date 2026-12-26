"""Markers of the 7-day strip taken from the other tabs' blocks: pacing, treatments, workouts, groceries,
finance, football.

They read no store and no configuration (`build/calendar/__init__.py` keeps the readers, which the tests patch); the
logger keeps the name of `build.calendar` so the log lines do not change.
"""

from __future__ import annotations

import datetime
import logging
import re
from collections.abc import Callable
from typing import Any

from build.budget.finances import debit_home_card, is_debited_in
from build.calendar.grid import same_match
from build.calendar.models import WeekMarker, WeekTaskItem
from build.formatters import DAY_OF_MONTH_SLICE, ISO_MONTH_SLICE, MONTH_NAMES
from build.wire_fields import OMITTED
from core import google_tasks
from core.weekly_workouts import normalize_title

LOGGER = logging.getLogger("build.calendar")
MONTH_ABBR_FR = ["janv.", "févr.", "mars", "avril", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _parse_next_month_day(note: str, anchor: datetime.date) -> tuple[datetime.date, str] | None:
    """Parse a French `le DD mois` date from a KPI note, rolling to next year if already past."""
    match = re.search(r"le (\d{1,2}) ([a-zéû]+)", note)
    if not match or match.group(2) not in MONTH_NAMES:
        return None
    day = datetime.date(anchor.year, MONTH_NAMES.index(match.group(2)) + 1, int(match.group(1)))
    if day < anchor:
        day = day.replace(year=anchor.year + 1)
    return day, match.group(2)


def _add_week_pacing_and_treatments(
    mark: Callable[[str, WeekMarker], None],
    today_iso: str,
) -> None:
    """Add today's pacing alert to the 7-day home strip; the pharmacy visit is a « Rappels » line."""
    from build import pacing as pacing_mod

    pacing = pacing_mod.cached_pacing_state()
    if pacing and pacing.get("feu") in ("orange", "rouge"):
        window = pacing.get("fenetre")
        mark(
            today_iso,
            WeekMarker(
                cat="pacing",
                time="",
                title=f"Traitement : feu {pacing['feu']}",
                detail=pacing["conseil"].split(" : ")[0]
                + (", " + pacing_mod.current_window_label(window) if window else ""),
                theme="pacing",
            ),
        )


def _consume_matching_agenda_workout(
    by_date: dict[str, dict[str, Any]],
    date_iso: str,
    session_name: str,
) -> dict[str, Any] | None:
    """Drop agenda/sport duplicates of `session_name` on `date_iso`, returning the first removed marker if any."""
    day = by_date.get(date_iso)
    if day is None:
        return None
    target = normalize_title(session_name)
    kept: list[dict[str, Any]] = []
    matched: dict[str, Any] | None = None
    for marker in day["marques"]:
        if marker.get("cat") in ("agenda", "sport") and normalize_title(marker.get("titre")) == target:
            matched = matched or marker
        else:
            kept.append(marker)
    day["marques"] = kept
    return matched


def _workout_marker(item: dict[str, Any], agenda_copy: dict[str, Any] | None) -> WeekMarker:
    """Build the single Forme marker for a planned workout, keeping time/place/link if the agenda copy had any."""
    base_detail = "séance faite" if item.get("fait") else "séance prévue"
    extra_detail = (agenda_copy or {}).get("detail") or ""
    return WeekMarker(
        cat=item.get("cat") or "muscu",
        time=(agenda_copy or {}).get("heure") or "",
        end=agenda_copy["fin"] if agenda_copy and agenda_copy.get("fin") else OMITTED,
        title=item["seance"] + (" · faite" if item.get("fait") else ""),
        detail=f"{base_detail} · {extra_detail}" if extra_detail else base_detail,
        link=agenda_copy["lien"] if agenda_copy and agenda_copy.get("lien") else OMITTED,
        done=bool(item.get("fait")),
        theme="forme",
    )


def _add_week_workout_markers(
    by_date: dict[str, dict[str, Any]],
    mark: Callable[[str, WeekMarker], None],
    blocks: dict[str, list[dict[str, Any]]],
    today_iso: str,
) -> None:
    """Add planned/completed workouts and catch-up reminders from the Forme program block.

    Replaces any matching Google Calendar copy of the same workout on that day (the Dashboard itself mirrors
    program workouts into Google Calendar) so a session never appears twice on the Home strip. A past session the
    watch did not record is left out, its calendar copy included: it did not take place.
    """
    for block in blocks.get("forme", []):
        if block["type"] != "programme":
            continue
        for item in block.get("semaine", []):
            if item.get("seance") and not item.get("agenda"):
                agenda_copy = _consume_matching_agenda_workout(by_date, item["date"], item["seance"])
                if item.get("passe") and not item.get("fait"):
                    continue  # no watch activity that day: the session did not take place
                mark(item["date"], _workout_marker(item, agenda_copy))
        today_prog = block.get("aujourdhui") or {}
        if today_prog.get("etat") == "rattrapage":
            mark(
                today_iso,
                WeekMarker(
                    cat=today_prog.get("cat") or "muscu",
                    time="",
                    title=today_prog["libelle"].replace("Rattrapage : ", "") + " à rattraper",
                    detail=(today_prog.get("texte") or "").split(".")[0],
                    theme="forme",
                ),
            )


def _add_week_groceries_markers(
    mark: Callable[[str, WeekMarker], None],
    blocks: dict[str, list[dict[str, Any]]],
) -> None:
    """Add groceries milestones to the 7-day strip."""
    for block in blocks.get("courses", []):
        if block["type"] == "jalons":
            for milestone in block["items"]:
                mark(
                    milestone["date"],
                    WeekMarker(
                        cat="courses",
                        time=milestone.get("heure") or "",
                        title=milestone["titre"],
                        detail=milestone.get("detail", ""),
                        state=milestone.get("etat"),
                        theme="courses",
                    ),
                )


def describe_dated_task(item: WeekTaskItem, task: dict[str, Any]) -> None:
    """Complete the wire item of a one-off task: its day, which the page can change, and its shopping list."""
    item.due = task.get("echeance")
    if item.due:
        due = datetime.date.fromisoformat(item.due)
        item.subtitle = f"pour le {due.day}{'er' if due.day == 1 else ''} {MONTH_ABBR_FR[due.month - 1]}"
    if task.get("liste"):
        item.products = task["liste"]


def _add_week_task_markers(
    mark: Callable[[str, WeekMarker], None], config: dict[str, Any], today: datetime.date
) -> None:
    """Add the dated one-off tasks to their day of the strip, next week's included: the task card hides those."""
    week = google_tasks.week_key(today)
    ticked = {str(handled.get("cle", "")) for handled in config["mails"].get("traites", [])}
    for task in (config.get("taches_semaine") or {}).get("items") or []:
        if not (task.get("jusqua_fait") and task.get("echeance")):
            continue
        if google_tasks.checked_in_earlier_week(task, week, ticked):
            continue
        done = f"tache:{week}:{task['cle']}" in ticked
        item = WeekTaskItem(key=task["cle"], label=task["libelle"], done=done, auto=False, removable=True, one_off=True)
        describe_dated_task(item, task)
        products = task.get("liste") or []
        mark(
            task["echeance"],
            WeekMarker(
                cat="tache",
                icon="courses" if products else "checks",
                time="",
                title=task["libelle"],
                detail=f"{len(products)} produit{'s' if len(products) > 1 else ''}" if products else "",
                done=done,
                task=item.to_dict(),
                theme="accueil",
            ),
        )


def _add_week_finance_markers(
    mark: Callable[[str, WeekMarker], None],
    blocks: dict[str, list[dict[str, Any]]],
    days: list[dict[str, Any]],
    today_date: datetime.date,
) -> None:
    """Add recurring budget debits and freelance tax due dates to the 7-day strip."""
    for block in blocks.get("budget", []):
        if block["type"] == "frise":
            for item in block["items"]:
                if not item.get("jour"):
                    continue
                for day in days:
                    if int(day["date"][DAY_OF_MONTH_SLICE]) == item["jour"] and is_debited_in(
                        item, int(day["date"][ISO_MONTH_SLICE])
                    ):
                        title, detail = debit_home_card(item)
                        mark(
                            day["date"],
                            WeekMarker(cat="budget", time="", title=title, detail=detail, theme="budget"),
                        )

    for block in blocks.get("freelance", []):
        if block["type"] == "kpis":
            for kpi in block["items"]:
                parsed = _parse_next_month_day(kpi.get("note", ""), today_date)
                if kpi["libelle"].startswith("Prochain") and parsed:
                    due_date, _ = parsed
                    mark(
                        due_date.isoformat(),
                        WeekMarker(
                            cat="budget",
                            time="",
                            title=kpi["libelle"].replace("Prochain ", "").capitalize() + " " + kpi["valeur"],
                            detail="prélèvement sur le compte pro",
                            theme="freelance",
                        ),
                    )


def _mark_foot_blocks(
    by_date: dict[str, dict[str, Any]],
    mark: Callable[[str, WeekMarker], None],
    blocks: dict[str, list[dict[str, Any]]],
) -> None:
    """Mark the football match blocks, replacing the agenda entries of the same match."""
    for block in blocks.get("foot", []):
        if block["type"] == "match" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(block.get("date", ""))):
            if block["date"] in by_date:
                match_title = f"{block.get('domicile', '')} - {block.get('exterieur', '')}"
                by_date[block["date"]]["marques"] = [
                    m
                    for m in by_date[block["date"]]["marques"]
                    if not same_match(m, block.get("heure") or "", match_title)
                ]
            mark(
                block["date"],
                WeekMarker(
                    cat="sport",
                    time=block.get("heure") or "",
                    title=f"{block.get('domicile', '')} - {block.get('exterieur', '')}".strip(" -") or "Match",
                    detail=(
                        block.get("competition", "") + (" · " + block["chaine"] if block.get("chaine") else "")
                    ).strip(" ·"),
                    theme="foot",
                ),
            )
