"""Calendar grid, weather, daily KPIs, week summary, and daily overview.

This module keeps every reader of stores and configuration (the tests patch `CONFIG`, `DAY_DATA`, `WEB_DATA`,
`store_path` and `mma_agenda_evenings` here); the pure pieces live in `build/calendar/grid.py`,
`build/calendar/week.py` and `build/calendar/today.py`, and the names other modules read are re-exported.
"""

from __future__ import annotations

import datetime
import json
import logging
import re
from collections.abc import Callable
from typing import Any

from build.calendar.grid import (
    _add_bleus_grid_events,
    _add_budget_grid_events,
    _add_f1_grid_events,
    _add_grid_event,
    _add_grid_match,
    _format_mma_bout,
    _format_mma_card_detail,
    mma_evening_days,
    same_match,
    same_mma_evening,
)
from build.calendar.models import (
    GridEvent,
    MmaAgendaEvening,
    RunProjection,
    ScheduleItem,
    SportGridEvent,
    StripDayWeather,
    StripTodayWeather,
    TodayOverview,
    TodayPriority,
    WeatherDay,
    WeatherHour,
    WeatherSummary,
    WeekMarker,
    WeekOverview,
    WeekStripDay,
    WeekTaskItem,
    WeekTasks,
)
from build.calendar.today import (
    MAX_TODAY_PRIORITIES,
    WEIGHT_DAY_TILE,
    TodayRitual,
    _add_budget_debit_priorities,
    _add_event_priorities,
    _add_freelance_debit_priorities,
    _add_groceries_milestones,
    _add_today_mail_and_workout_priorities,
    _add_today_pacing_and_treatments,
    _inbox_ritual,
    _pick_daily_figure,
    _sessions_ritual,
    today_figures,
)
from build.calendar.week import (
    MONTH_ABBR_FR,
    _add_week_finance_markers,
    _add_week_groceries_markers,
    _add_week_pacing_and_treatments,
    _add_week_task_markers,
    _add_week_workout_markers,
    _mark_foot_blocks,
    describe_dated_task,
)
from build.calendar.workout_filter import WorkoutEvidence, hide_unconfirmed_workouts, removed_sessions
from build.context import CONFIG, DAY_DATA, INCIDENTS, WEB_DATA, date_fr
from build.formatters import (
    DAY_OF_MONTH_SLICE,
    DAYS_PER_WEEK,
    ISO_DATE_LENGTH,
    ISO_MONTH_SLICE,
    SECONDS_PER_MINUTE,
    SUNDAY,
    THOUSAND,
)
from build.store_incidents import report_store_failure
from build.wire_fields import OMITTED
from core import google_tasks
from core import weekly_workouts as core_weekly_workouts
from core.clubs import followed_teams
from core.dates_fr import duration_fr
from core.owner import owner
from core.paths import store_path

LOGGER = logging.getLogger(__name__)

# Daily step goal used when `sante.objectif_pas` is not set in routine-config.json (steps per day).
DEFAULT_STEP_GOAL = 8000

# Named values of the calendar builder: each one says what the number counts.
WEEKDAY_ABBREVIATION_LENGTH = 3  # "lun", "mar", ...
TEAM_PREFIX_LENGTH = 4  # leading letters of a team name used to match it across sources
MIN_SHORT_LABEL_LENGTH = 4  # a short name shorter than this is not used as a label

# Run slot scoring (run_slot): the best two-hour window minimises
# rain % + temperature gap to the ideal x weight + wind above the comfortable speed.
RUN_SLOT_FIRST_HOUR = 7
RUN_SLOT_LAST_HOUR = 20
RUN_IDEAL_TEMPERATURE_C = 14
RUN_TEMPERATURE_PENALTY_PER_C = 2.5
RUN_COMFORT_WIND_KMH = 20
RUN_WINDY_KMH = 25  # wind worth mentioning in the slot text
RUN_RAIN_GOOD_PERCENT = 30
RUN_RAIN_ALERT_PERCENT = 60
RAIN_NOTICEABLE_PERCENT = 50  # half-day rain probability that deserves a mention in the weather line

MAX_PLAUSIBLE_AGE_YEARS = 110  # a birthday age at or above this is treated as a typo and not shown

# Race-time projection looks at the best measurable run of the last 8 weeks.
RUN_PROJECTION_WINDOW_DAYS = 56


_WEEKDAY_NAMES_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

__all__ = [
    "agenda_grid",
    "mma_agenda_evenings",
    "mma_evening_days",
    "read_agenda",
    "run_projection",
    "run_slot",
    "same_match",
    "same_mma_evening",
    "today_figures",
    "today_overview",
    "today_weather",
    "week_overview",
    "week_tasks",
]


def _read_store_json(filename: str, category: str) -> dict[str, Any]:
    """Read a JSON file from the data store: `{}` when missing, or unreadable (then reported under `category`)."""
    try:
        return json.loads(store_path(filename).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, category, filename, "Accueil et agenda", error)
        return {}


def _flatten_theme_blocks(themes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Index all theme blocks by theme ID, unwrapping two-column containers."""
    return {t["id"]: [b for bb in t["blocs"] for b in (bb["blocs"] if bb["type"] == "deux" else [bb])] for t in themes}


def today_weather() -> dict[str, Any] | None:
    """Build today and tomorrow weather summary for the Agenda panel."""
    weather = WEB_DATA.get("meteo")
    if not weather or not weather.get("jours"):
        return None
    today_iso = DAY_DATA["date"]
    days = [j for j in weather["jours"] if j["date"] >= today_iso][:2]
    if not days:
        return None
    today_weather = days[0]
    told = [x for x in today_weather["heures"] if x["p"] is not None]  # some services give no chance of rain
    afternoon = [x for x in told if "12:00" <= x["h"] <= "19:00"]
    morning = [x for x in told if "07:00" <= x["h"] < "12:00"]
    moment = ""
    if afternoon and morning:
        pm_rain = max(x["p"] for x in afternoon)
        am_rain = max(x["p"] for x in morning)
        moment = (
            " l'après-midi"
            if pm_rain >= RAIN_NOTICEABLE_PERCENT > am_rain
            else " le matin"
            if am_rain >= RAIN_NOTICEABLE_PERCENT > pm_rain
            else ""
        )
    return WeatherSummary(
        city=weather["ville"],
        today=WeatherDay(
            tmin=today_weather["tmin"],
            tmax=today_weather["tmax"],
            label=today_weather["libelle"],
            rain_percent=today_weather["pluie_pct"],
            moment=moment,
            sunrise=today_weather["lever"],
            sunset=today_weather["coucher"],
            hours=[
                WeatherHour(hour=x["h"][:2], temperature=x["t"], rain=x["p"])
                for x in today_weather["heures"]
                if int(x["h"][:2]) % 2 == 0
            ],
        ),
        tomorrow=(
            WeatherDay(
                tmin=days[1]["tmin"],
                tmax=days[1]["tmax"],
                label=days[1]["libelle"],
                rain_percent=days[1]["pluie_pct"],
            )
            if len(days) > 1
            else None
        ),
        read_at=weather.get("releve_a"),
    ).to_dict()


def _is_run_hour(hour: dict[str, Any]) -> bool:
    """Whether an hour can be proposed for a run: during the day, and with a chance of rain to tell."""
    return hour["p"] is not None and RUN_SLOT_FIRST_HOUR <= int(hour["h"][:2]) <= RUN_SLOT_LAST_HOUR


def run_slot() -> dict[str, Any] | None:
    """Find the best two-hour running window today based on rain, temperature, and wind when it is known."""
    weather = WEB_DATA.get("meteo")
    if not weather:
        return None
    today_weather = next((x for x in weather["jours"] if x["date"] == DAY_DATA["date"]), None)
    if not today_weather:
        return None
    hours = [x for x in today_weather["heures"] if _is_run_hour(x)]
    current_hour = datetime.datetime.now().hour if DAY_DATA["date"] == datetime.date.today().isoformat() else 0
    best: dict[str, Any] | None = None
    for idx in range(len(hours) - 1):
        slot_a, slot_b = hours[idx], hours[idx + 1]
        if int(slot_a["h"][:2]) < current_hour:
            continue
        rain = max(slot_a["p"], slot_b["p"])
        temp = (slot_a["t"] + slot_b["t"]) / 2
        wind_avg = ((slot_a["vent"] or 0) + (slot_b["vent"] or 0)) / 2
        score = (
            rain
            + abs(temp - RUN_IDEAL_TEMPERATURE_C) * RUN_TEMPERATURE_PENALTY_PER_C
            + max(0, wind_avg - RUN_COMFORT_WIND_KMH)
        )
        if best is None or score < best["score"]:
            best = {
                "score": score,
                "de": slot_a["h"][:2].lstrip("0") or "0",
                "a": str(int(slot_b["h"][:2]) + 1),
                "t": round(temp),
                "pluie": rain,
                "vent": round(wind_avg),
            }
    if not best:
        return None
    best["texte"] = f"{best['de']} h – {best['a']} h, {best['t']}°, pluie {best['pluie']} %" + (
        f", vent {best['vent']} km/h" if best["vent"] >= RUN_WINDY_KMH else ""
    )
    best["ton"] = (
        "bon"
        if best["pluie"] <= RUN_RAIN_GOOD_PERCENT
        else "alerte"
        if best["pluie"] <= RUN_RAIN_ALERT_PERCENT
        else "mauvais"
    )
    return best


def run_projection() -> dict[str, Any] | None:
    """Estimate target-distance race time from the best measurable run in the last 8 weeks (stops included)."""
    from build.health.running import estimated_time, is_measurable_run, run_history

    goal = CONFIG["sante"].get("course_objectif")
    if not goal:
        return None
    since = (
        datetime.date.fromisoformat(DAY_DATA["date"]) - datetime.timedelta(days=RUN_PROJECTION_WINDOW_DAYS)
    ).isoformat()
    runs = [c for c in run_history() if c["date"] >= since and is_measurable_run(c)]
    if not runs:
        return None
    dist_km = goal["distance_km"]
    ref = min(runs, key=lambda c: estimated_time(c, dist_km))
    est_seconds = estimated_time(ref, dist_km)
    pace_s = round(est_seconds / dist_km)
    pace_str = f"{pace_s // SECONDS_PER_MINUTE}:{pace_s % SECONDS_PER_MINUTE:02d}"
    duration_str = duration_fr(est_seconds)
    goal_min, goal_sec = goal["allure"].split(":")
    return RunProjection(
        distance_km=dist_km,
        duration=duration_str,
        pace=pace_str,
        target_pace=goal["allure"],
        gap_s=pace_s - (int(goal_min) * SECONDS_PER_MINUTE + int(goal_sec)),
        reference_run=ref,
        text=(
            f"{dist_km} km estimés en {duration_str} ({pace_str}/km), arrêts compris, "
            f"d'après ta sortie du {date_fr(ref['date'])} ; objectif {goal['allure']}/km."
        ),
    ).to_dict()


def read_agenda() -> dict[str, Any] | None:
    """Read `agenda.json` keeping today/future days with refreshed French labels and staleness notice."""
    path = store_path("agenda.json")
    if not path.exists():
        return None
    agenda = json.loads(path.read_text(encoding="utf-8"))
    today = datetime.date.today()
    days: list[dict[str, Any]] = []
    for day_entry in agenda.get("jours", []):
        day = datetime.date.fromisoformat(day_entry["date"])
        if day >= today:
            suffix = (
                " · aujourd’hui" if day == today else " · demain" if day == today + datetime.timedelta(days=1) else ""
            )
            days.append({**day_entry, "libelle": date_fr(day, "jour") + suffix})
    agenda["jours"] = days
    generated_at = datetime.datetime.fromisoformat(agenda["genere_a"])
    if datetime.datetime.now() - generated_at > datetime.timedelta(hours=1):
        when = date_fr(generated_at, "heure")
        if generated_at.date() != today:
            when = (
                "hier à " + when
                if generated_at.date() == today - datetime.timedelta(days=1)
                else "le " + date_fr(generated_at)
            )
        err = agenda.get("erreur")
        agenda["perime"] = f"Agenda non relu depuis {when}" + (f" : {err}" if err else ".")
    return agenda


def mma_agenda_evenings() -> list[dict[str, Any]]:
    """Build calendar-ready MMA event cards from `sport-agenda.json` in Europe/Paris time."""
    from build.health.sports_agenda import (
        MMA_METHODS,
        mma_category,
        mma_channel,
        mma_event,
        strip_accents_mma,
    )
    from build.health.sports_logos import CITIES_EN_TO_FR, _ligue1_data

    lfp = _ligue1_data()
    mma = _read_store_json("sport-agenda.json", "foot").get("mma") or {}
    if not mma:
        return []
    followed = {strip_accents_mma(n) for n in mma.get("suivis") or []}

    def format_bout(bout: dict[str, Any]) -> str:
        """Format one bout with the followed fighters first."""
        return _format_mma_bout(bout, followed, MMA_METHODS, strip_accents_mma)

    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for event in (mma.get("evenements") or []) + (mma.get("resultats") or []):
        bouts = [c for c in event.get("combats") or [] if len(c.get("combattants") or []) == 2]
        if not event.get("debut") or not bouts or (event.get("nom"), event["debut"]) in seen:
            continue
        seen.add((event.get("nom"), event["debut"]))
        bout_times = {id(c): lfp.to_paris_time(c.get("debut") or event["debut"]).replace(tzinfo=None) for c in bouts}
        all_times = sorted(set(bout_times.values()))
        detail = _format_mma_card_detail(bouts, bout_times, all_times, format_bout, mma_category)
        channel = mma_channel(event)
        title = mma_event(event.get("nom")) or event.get("org") or "MMA"
        first_dt, end_dt = all_times[0], all_times[-1] + datetime.timedelta(hours=2)
        out.append(
            MmaAgendaEvening(
                date=first_dt.date().isoformat(),
                start=first_dt.strftime("%H:%M"),
                end=end_dt.strftime("%H:%M") if end_dt.date() == first_dt.date() else "23:59",
                title=title,
                short=re.sub(r"^UFC Fight Night\b", "UFC", title),
                detail=detail[:1].upper() + detail[1:] + (f" · {channel}" if channel else ""),
                place=", ".join(
                    x for x in (event.get("lieu"), CITIES_EN_TO_FR.get(event.get("ville"), event.get("ville"))) if x
                ),
                starts_at=lfp.to_paris_time(event["debut"]).replace(tzinfo=None),
                names=[(event.get("org") or "").lower()]
                + [
                    strip_accents_mma(g["court"])
                    for c in bouts
                    for g in c["combattants"]
                    if len(g.get("court") or "") >= MIN_SHORT_LABEL_LENGTH
                ],
            ).to_dict()
        )
    return out


def _add_mac_calendar_events(
    by_date: dict[str, list[dict[str, Any]]],
    cfg: dict[str, Any],
    ignored_locations: list[str],
) -> None:
    """Populate grid events from macOS calendar exports (holidays, birthdays, TV reminders, appointments)."""
    grid_calendars = cfg.get("calendriers_grille") or []
    days = (
        _read_store_json("agenda-calendrier.json", "a-traiter").get("jours") or (read_agenda() or {}).get("jours") or []
    )
    for day_entry in days:
        seen: set[tuple[str, Any]] = set()
        for ev in day_entry["evenements"]:
            title = ev["titre"]
            if (title, ev.get("heure")) in seen:
                continue
            seen.add((title, ev.get("heure")))
            contact = re.fullmatch(r"(.+?)[’']s(?: (\d+)e)? Birthday", title)
            if ev["calendrier"] in grid_calendars:
                _add_grid_event(by_date, day_entry["date"], GridEvent(cat="ferie", title=title))
            elif contact:
                name, age = contact.group(1), int(contact.group(2) or 0)
                prefix = "Anniversaire d’" if name[0].lower() in "aeéiouy" else "Anniversaire de "
                birthday = GridEvent(
                    cat="anniv",
                    title=prefix + name,
                    short_title=name,
                    detail=f"{age} ans" if 0 < age < MAX_PLAUSIBLE_AGE_YEARS else "",
                )
                _add_grid_event(by_date, day_entry["date"], birthday)
            elif re.match(r"anniversaire\b", title, re.I):
                birthday = GridEvent(
                    cat="anniv",
                    title=title,
                    short_title=re.sub(r"^anniversaire d(?:e |['’])", "", title, flags=re.I),
                    time=ev.get("heure"),
                    end=ev.get("fin"),
                )
                _add_grid_event(by_date, day_entry["date"], birthday)
            elif title.startswith("📺"):
                tv_slot = GridEvent(
                    cat="tv", title=title.replace("📺", "").strip(), time=ev.get("heure"), end=ev.get("fin")
                )
                _add_grid_event(by_date, day_entry["date"], tv_slot)
            else:
                loc = ev.get("lieu") or ""
                appointment = GridEvent(
                    cat="sport" if ev.get("sport") else "agenda",
                    title=title,
                    short_title=re.sub(r"^rendez-vous (?:chez|avec) ", "", title, flags=re.I),
                    place="" if loc.lower() in ignored_locations else ev.get("lieu"),
                    route=ev.get("itineraire"),
                    travel_minutes=ev.get("trajet_min"),
                    departure=ev.get("depart"),
                    time=ev.get("heure"),
                    end=ev.get("fin"),
                )
                _add_grid_event(by_date, day_entry["date"], appointment)


def _add_ligue1_grid_events(by_date: dict[str, list[dict[str, Any]]], lfp: Any) -> None:
    """Add the followed Ligue 1 teams' matches (with the score once full time is reached)."""
    teams = followed_teams(CONFIG)
    calendar = _read_store_json("foot-l1.json", "foot")
    for match in calendar.get("matchs") or []:
        home, away = match["domicile"], match["exterieur"]
        if any(lfp.is_same_team(q, home) or lfp.is_same_team(q, away) for q in teams):
            score = (
                f"{home['score']} - {away['score']}"
                if match.get("etat") == "fullTime" and home.get("score") is not None
                else ""
            )
            _add_grid_match(
                by_date,
                match["date"],
                SportGridEvent(
                    time=match["heure"],
                    end="",
                    title=f"{home['court']} - {away['court']}",
                    detail=" · ".join([lfp.league_name(calendar), *(match.get("chaines") or [])]),
                    logos=[home.get("logo"), away.get("logo")],
                    score=score,
                ),
            )


def _add_mma_grid_events(by_date: dict[str, list[dict[str, Any]]]) -> None:
    """Add the MMA evenings, replacing the grid entries the same evening already produced."""
    mma_events = mma_agenda_evenings()
    for ev in mma_events:
        for day_iso in mma_evening_days(ev):
            by_date[day_iso] = [x for x in by_date.get(day_iso, []) if not same_mma_evening(x, day_iso, ev)]
    for ev in mma_events:
        evening = SportGridEvent(
            icon="rk-eclair",
            time=ev["heure"],
            end=ev["fin"],
            title=ev["titre"],
            short_title=ev["court"],
            detail=ev["detail"],
            place=ev["lieu"],
        )
        _add_grid_event(by_date, ev["date"], evening)


def _add_sports_grid_events(by_date: dict[str, list[dict[str, Any]]]) -> None:
    """Populate Ligue 1, France national team, Formula 1 (races + qualifying), and MMA grid events."""
    from build.health.sports_logos import _ligue1_data

    lfp = _ligue1_data()
    _add_ligue1_grid_events(by_date, lfp)
    sport = _read_store_json("sport-agenda.json", "foot")
    _add_bleus_grid_events(by_date, sport, lfp)
    _add_f1_grid_events(by_date, sport, lfp)
    _add_mma_grid_events(by_date)


def _workout_evidence() -> WorkoutEvidence:
    """Programme sessions, the watch's recorded workouts and the removed sessions, for the grid's workout filter."""
    from build.health.shared import watch_recorded_days

    plan = _read_store_json("seances-semaine-plan.json", "agenda")
    week = plan.get("semaine", "")
    replaced = {(week, core_weekly_workouts.normalize_title(name)) for name in plan.get("remplacees", [])}
    state = core_weekly_workouts.read_state()
    return WorkoutEvidence(
        categories={**core_weekly_workouts.session_categories(), **core_weekly_workouts.added_categories(state)},
        recorded=frozenset((day, category) for day, category in watch_recorded_days() if day),
        removed=removed_sessions(state) | replaced,
    )


def agenda_grid(themes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the full Agenda calendar grid combining macOS calendars, sports, MMA, and budget debits."""
    today = datetime.date.today()
    cfg = CONFIG.get("agenda") or {}
    ignored_locations = [x.lower() for x in (cfg.get("trajets") or {}).get("adresses_ignorees", [])]
    by_date: dict[str, list[dict[str, Any]]] = {}

    _add_mac_calendar_events(by_date, cfg, ignored_locations)
    hide_unconfirmed_workouts(by_date, today, _workout_evidence())
    _add_sports_grid_events(by_date)
    _add_budget_grid_events(by_date, themes, today)

    one_day = datetime.timedelta(days=1)
    for date_iso, events in by_date.items():
        day = datetime.date.fromisoformat(date_iso)
        prev_day = by_date.get((day - one_day).isoformat(), [])
        next_day = by_date.get((day + one_day).isoformat(), [])
        for ev in events:
            ev["avant"] = not ev.get("heure") and any(x["titre"] == ev["titre"] for x in prev_day)
            ev["apres"] = any(x["titre"] == ev["titre"] and not x.get("heure") for x in next_day)

    for events in by_date.values():
        events.sort(
            key=lambda e: (
                e["cat"] != "ferie",
                e["cat"] == "budget",
                not (e["avant"] or e["apres"]),
                bool(e.get("heure")),
                e.get("heure") or "",
            )
        )
        for ev in events:
            for key in ("avant", "apres"):
                if not ev[key]:
                    del ev[key]
    return [{"date": k, "evenements": by_date[k]} for k in sorted(by_date) if by_date[k]]


def _populate_week_weather(by_date: dict[str, dict[str, Any]], today_iso: str) -> dict[str, Any] | None:
    """Attach daily forecasts onto the 7-day strip and return today's detailed weather payload."""
    raw = WEB_DATA.get("meteo") or {}
    today_weather_entry: dict[str, Any] | None = None
    for day_w in raw.get("jours", []):
        if day_w["date"] in by_date:
            by_date[day_w["date"]]["meteo"] = StripDayWeather(
                tmax=day_w["tmax"],
                tmin=day_w["tmin"],
                label=day_w["libelle"],
                rain_percent=day_w.get("pluie_pct", 0),
            ).to_dict()
        if day_w["date"] == today_iso:
            today_weather_entry = StripTodayWeather(
                city=raw.get("ville", owner().city),
                tmin=day_w["tmin"],
                tmax=day_w["tmax"],
                label=day_w["libelle"],
                rain_percent=day_w.get("pluie_pct", 0),
                rain_mm=day_w.get("pluie_mm", 0),
                sunrise=day_w.get("lever"),
                sunset=day_w.get("coucher"),
                hours=[
                    WeatherHour(
                        hour=x["h"][:2],
                        temperature=x["t"],
                        rain=x.get("p", 0),
                        code=x.get("code"),
                        exact_temperature=x.get("t_exact", OMITTED),
                    )
                    for x in day_w.get("heures", [])
                    if x.get("jour", today_iso) == today_iso
                ],
                credits=raw.get("mentions", OMITTED),
            ).to_dict()
    return today_weather_entry


def _add_week_agenda_events(mark: Callable[[str, WeekMarker], None]) -> None:
    """Add upcoming agenda appointments (with transit info) and flag stale exports."""
    agenda = read_agenda()
    if agenda and agenda.get("perime"):
        INCIDENTS.append(("a-traiter", agenda["perime"]))
    if not agenda:
        return
    for day_entry in agenda["jours"]:
        for ev in day_entry["evenements"]:
            detail = ev.get("lieu") or ""
            if ev.get("trajet_min"):
                detail = (
                    detail + " · " if detail else ""
                ) + f"{ev['trajet_min']} min de route, partir à {date_fr(ev['depart'])}"
            mark(
                day_entry["date"],
                WeekMarker(
                    cat="sport" if ev.get("sport") else "agenda",
                    time=ev.get("heure") or "",
                    end=ev.get("fin"),
                    title=ev["titre"],
                    detail=detail,
                    link=ev.get("itineraire"),
                    theme="a-traiter",
                ),
            )


def _mark_tv_matches(
    by_date: dict[str, dict[str, Any]],
    mark: Callable[[str, WeekMarker], None],
) -> None:
    """Mark the followed teams' TV guide matches that no sport marker covers yet."""
    for item in (WEB_DATA.get("tv") or {}).get("matchs_equipes", []):
        existing = by_date.get(item["date"], {"marques": []})["marques"]
        if any(
            m.get("cat") == "sport"
            and (
                m.get("heure") == item["heure"]
                or item["titre"].split(" / ")[0][:TEAM_PREFIX_LENGTH].lower() in m["titre"].lower()
            )
            for m in existing
        ):
            continue
        mark(
            item["date"],
            WeekMarker(
                cat="sport",
                time=item["heure"],
                title=item["titre"].replace(" / ", " - "),
                detail=(item.get("sous_titre", "") + " · " + item["chaine"]).strip(" ·"),
                theme="foot",
            ),
        )


def _mark_mma_evenings(
    by_date: dict[str, dict[str, Any]],
    mark: Callable[[str, WeekMarker], None],
) -> None:
    """Mark the MMA evenings of the week, replacing the markers the same evening already produced."""
    mma_events = [s for s in mma_agenda_evenings() if s["date"] in by_date]
    for ev in mma_events:
        for day_iso in mma_evening_days(ev) & by_date.keys():
            by_date[day_iso]["marques"] = [
                m for m in by_date[day_iso]["marques"] if not same_mma_evening(m, day_iso, ev)
            ]
    for ev in mma_events:
        mark(
            ev["date"],
            WeekMarker(
                cat="sport",
                icon="rk-eclair",
                time=ev["heure"],
                end=ev["fin"],
                title=ev["titre"],
                detail=ev["detail"],
                theme="foot",
            ),
        )


def _add_week_sport_markers(
    by_date: dict[str, dict[str, Any]],
    mark: Callable[[str, WeekMarker], None],
    blocks: dict[str, list[dict[str, Any]]],
) -> None:
    """Add football matches, TV guide matches, and MMA evenings to the 7-day strip with deduplication."""
    _mark_foot_blocks(by_date, mark, blocks)
    _mark_tv_matches(by_date, mark)
    _mark_mma_evenings(by_date, mark)


def week_overview(themes: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the home 7-day strip and today's weather from the real clock and built themes."""
    today_date = max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())
    today_iso = today_date.isoformat()
    blocks = _flatten_theme_blocks(themes)
    days: list[dict[str, Any]] = [
        WeekStripDay(
            date=(d := today_date + datetime.timedelta(days=i)).isoformat(),
            short_name=_WEEKDAY_NAMES_FR[d.weekday()][:WEEKDAY_ABBREVIATION_LENGTH],
            name=_WEEKDAY_NAMES_FR[d.weekday()],
            number=d.day,
            is_today=i == 0,
        ).to_dict()
        for i in range(DAYS_PER_WEEK)
    ]
    by_date = {j["date"]: j for j in days}

    def mark(date_iso: str, marker: WeekMarker) -> None:
        """Attach a marker to its day, ignoring days outside the 7-day strip."""
        if date_iso in by_date:
            by_date[date_iso]["marques"].append(marker.to_dict())

    _add_week_pacing_and_treatments(mark, today_iso)
    week_weather = _populate_week_weather(by_date, today_iso)
    _add_week_agenda_events(mark)
    _add_week_workout_markers(by_date, mark, blocks, today_iso)
    _add_week_groceries_markers(mark, blocks)
    _add_week_task_markers(mark, CONFIG, today_date)
    _add_week_finance_markers(mark, blocks, days, today_date)
    _add_week_sport_markers(by_date, mark, blocks)
    for day in days:
        day["marques"].sort(key=lambda x: (x["heure"] == "", x["heure"]))
    return WeekOverview(weather=week_weather, days=days).to_dict()


def _find_week_carrefour_orders(monday: datetime.date, sunday: datetime.date) -> list[dict[str, Any]]:
    """Return Carrefour Drive orders placed or picked up during `[monday, sunday]` (including direct Gmail hits)."""
    mon_iso, sun_iso = monday.isoformat(), sunday.isoformat()
    carrefour = store_path("courses-carrefour.json")
    orders = json.loads(carrefour.read_text(encoding="utf-8")).get("commandes", []) if carrefour.exists() else []
    this_week = [
        x
        for x in orders
        if mon_iso <= str(x.get("commande_le", ""))[:ISO_DATE_LENGTH] <= sun_iso
        or mon_iso <= str(x.get("retrait", "")) <= sun_iso
    ]
    directs_path = store_path("mails-direct.json")
    if not this_week and directs_path.exists():
        for mail in json.loads(directs_path.read_text(encoding="utf-8")).get("mails", []):
            if (
                "carrefour" in (mail["de"] + mail["adresse"]).lower()
                and re.search(r"commande|drive|retrait", mail["objet"], re.I)
                and mon_iso <= mail.get("quand", "")[:ISO_DATE_LENGTH] <= sun_iso
            ):
                return [{"commande_le": mail["quand"], "total": 0}]
    return this_week


def week_tasks() -> dict[str, Any] | None:
    """Build the weekly recurring and one-off checklist, auto-checking groceries when a Drive order exists."""
    cfg = CONFIG.get("taches_semaine")
    if not cfg or not cfg.get("items"):
        return None
    today = max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())
    monday = today - datetime.timedelta(days=today.weekday())
    sunday = monday + datetime.timedelta(days=SUNDAY)
    iso_week = f"{monday.isocalendar()[0]}-W{monday.isocalendar()[1]:02d}"
    all_done = {x["cle"] for x in CONFIG["mails"].get("traites", []) if str(x.get("cle", "")).startswith("tache:")}
    done_this_week = {c for c in all_done if c.startswith("tache:" + iso_week + ":")}
    week_orders = _find_week_carrefour_orders(monday, sunday)

    items: list[WeekTaskItem] = []
    for task in cfg["items"]:
        if not google_tasks.is_visible(task, today, iso_week, all_done):
            continue
        item = WeekTaskItem(
            key=task["cle"],
            label=task["libelle"],
            done=f"tache:{iso_week}:{task['cle']}" in done_this_week,
            auto=False,
            removable=str(task["cle"]).startswith("t-"),
            one_off=bool(task.get("ponctuelle_semaine") or task.get("jusqua_fait")),
        )
        if task.get("auto") == "carrefour" and week_orders:
            last_order = week_orders[-1]
            total = last_order.get("total")
            item.done, item.auto = True, True
            item.note = f"commande Drive du {date_fr(last_order.get('commande_le', '')[:ISO_DATE_LENGTH])}" + (
                f", {total:.0f} €" if total else ""
            )
        if task.get("jusqua_fait"):
            describe_dated_task(item, task)
        items.append(item)

    week_label = (
        f"Semaine du {monday.day} au {sunday.day} {MONTH_ABBR_FR[sunday.month - 1]}"
        if monday.month == sunday.month
        else f"Semaine du {monday.day} {MONTH_ABBR_FR[monday.month - 1]} "
        f"au {sunday.day} {MONTH_ABBR_FR[sunday.month - 1]}"
    )
    return WeekTasks(iso_week=iso_week, label=week_label, items=items).to_dict()


def _collect_today_agenda_items(today_iso: str) -> list[ScheduleItem]:
    """Collect today's agenda events and departure transit markers from `agenda.json`."""
    items: list[ScheduleItem] = []
    agenda_path = store_path("agenda.json")
    if not agenda_path.exists():
        return items
    for day_entry in json.loads(agenda_path.read_text(encoding="utf-8")).get("jours", []):
        if day_entry["date"] != today_iso:
            continue
        for ev in day_entry["evenements"]:
            detail = ev.get("lieu") or ""
            if ev.get("trajet_min"):
                detail = (detail + " · " if detail else "") + f"{ev['trajet_min']} min de route"
                km_str = str(ev["trajet_km"]).replace(".", ",")
                items.append(
                    ScheduleItem(
                        time=ev["depart"],
                        title="Départ pour " + ev["titre"],
                        detail=f"{ev['trajet_min']} min de route, {km_str} km, marge comprise",
                        theme="a-traiter",
                        cat="trajet",
                        link=ev.get("itineraire"),
                    )
                )
            items.append(
                ScheduleItem(
                    time=ev.get("heure") or "",
                    end=ev.get("fin"),
                    title=ev["titre"],
                    detail=detail,
                    theme="a-traiter",
                    cat="sport" if ev.get("sport") else "agenda",
                    link=ev.get("itineraire"),
                )
            )
    return items


def _add_run_slot_item(items: list[ScheduleItem], today_prog: dict[str, Any] | None) -> None:
    """Add the weather-picked running window when today's program is an unfinished cardio session."""
    slot = run_slot()
    if slot and today_prog and today_prog.get("cat") == "cardio" and today_prog.get("etat") != "fait":
        items.append(
            ScheduleItem(
                time=f"{int(slot['de']):02d}:00",
                end=f"{int(slot['a']):02d}:00",
                title="Créneau pour courir",
                detail=f"{slot['t']}°, pluie {slot['pluie']} %",
                theme="forme",
                cat="cardio",
            )
        )


def _collect_today_schedule_items(
    blocks: dict[str, list[dict[str, Any]]],
    priorities: list[TodayPriority],
    today_iso: str,
) -> tuple[list[ScheduleItem], dict[str, Any] | None, dict[str, Any] | None]:
    """Collect today's timed events (agenda, transit, run window, Drive pickup) and same-day debits."""
    items = _collect_today_agenda_items(today_iso)

    prog = next((b for b in blocks.get("forme", []) if b["type"] == "programme"), None)
    today_prog = prog["aujourdhui"] if prog else None
    _add_run_slot_item(items, today_prog)
    _add_groceries_milestones(blocks, items, priorities, today_iso)
    _add_budget_debit_priorities(blocks, priorities)
    items.sort(key=lambda x: x.time)
    return items, prog, today_prog


def _add_tile_priorities(priorities: list[TodayPriority]) -> None:
    """Add the day tiles that no existing priority already covers (by shared words or amount).

    Called before `reconcile_home_items()` deduplicates `tuiles`. This function adds tiles
    to `priorities` that don't overlap with existing priorities (by shared words or amount).
    The final deduplication across all three home sections is applied later by
    `reconcile_home_items()` in `DashboardBuilder._reconcile_home()`.
    """

    def already_present(title: str) -> bool:
        """True when a priority already shares two long words or the amount with `title`."""
        words = set(re.findall(r"[a-zà-ü0-9]{4,}", title.lower()))
        return any(
            len(words & set(re.findall(r"[a-zà-ü0-9]{4,}", x.title.lower()))) >= 2
            or (x.amount_text and x.amount_text in title)
            for x in priorities
        )

    for tile in DAY_DATA.get("tuiles", []):
        if tile.get("theme") not in ("a-traiter",) and not already_present(tile["titre"]):
            priorities.append(
                TodayPriority(
                    title=tile["titre"],
                    detail=tile.get("motif", ""),
                    theme=tile.get("theme"),
                    cat="tuile",
                    weight=WEIGHT_DAY_TILE,
                )
            )


def _add_today_priorities(
    priorities: list[TodayPriority],
    items: list[ScheduleItem],
    blocks: dict[str, list[dict[str, Any]]],
    today_prog: dict[str, Any] | None,
    today_date: datetime.date,
) -> list[TodayPriority]:
    """Append urgent mails, workout status, imminent freelance debits, appointments, and deduplicated tiles."""
    _add_today_mail_and_workout_priorities(priorities, blocks, today_prog)

    _add_freelance_debit_priorities(priorities, blocks, today_date)
    workout_label = today_prog.get("libelle") if today_prog and today_prog.get("etat") != "repos" else None
    _add_event_priorities(priorities, items, workout_title=workout_label)
    _add_tile_priorities(priorities)
    priorities.sort(key=lambda x: (x.weight, x.sort_time))
    return priorities[:MAX_TODAY_PRIORITIES]


def _steps_ritual(today_date: datetime.date, today_iso: str) -> TodayRitual | None:
    """Ring of the latest step count against the daily goal, with the streak of days at goal."""
    health_path = store_path("sante.json")
    health = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else {}
    step_goal = CONFIG["sante"].get("objectif_pas") or DEFAULT_STEP_GOAL
    step_days = [journal for journal in health.get("jours", []) if journal.get("pas") and journal["date"] <= today_iso]
    if not step_days:
        return None
    latest = step_days[-1]
    when = (
        "aujourd'hui"
        if latest["date"] == today_iso
        else "hier"
        if latest["date"] == (today_date - datetime.timedelta(days=1)).isoformat()
        else "le " + latest["date"][DAY_OF_MONTH_SLICE] + "/" + latest["date"][ISO_MONTH_SLICE]
    )
    streak = 0
    for day_row in reversed(step_days):
        if day_row["pas"] >= step_goal:
            streak += 1
        else:
            break
    return TodayRitual(
        key="pas",
        label="Pas",
        value=f"{int(latest['pas']):,}".replace(",", " "),
        sub=f"{when} · {step_goal // THOUSAND} 000 visés",
        ratio=min(1.0, latest["pas"] / step_goal),
        theme="sante",
        streak=streak,
    )


def _uber_eats_ritual(today_date: datetime.date) -> TodayRitual | None:
    """Ring of the days since the last Uber Eats order against the 7-day goal."""
    tracking_path = store_path("courses-suivi.json")
    tracking = json.loads(tracking_path.read_text(encoding="utf-8")) if tracking_path.exists() else {}
    order_dates = sorted(x["date"] for x in tracking.get("ubereats", []) if x.get("date"))
    if not order_dates:
        return None
    days_without = (today_date - datetime.date.fromisoformat(order_dates[-1])).days
    return TodayRitual(
        key="maison",
        label="Sans Uber Eats",
        value=f"{days_without} j",
        sub="objectif 7 jours",
        ratio=min(1.0, days_without / DAYS_PER_WEEK),
        theme="courses",
    )


def _build_today_rituals(
    blocks: dict[str, list[dict[str, Any]]],
    prog: dict[str, Any] | None,
    today_date: datetime.date,
    today_iso: str,
) -> list[dict[str, Any]]:
    """Build the four home ritual rings: steps, weekly workouts, Uber Eats streak, and inbox."""
    rituals = [
        _steps_ritual(today_date, today_iso),
        _sessions_ritual(prog) if prog else None,
        _uber_eats_ritual(today_date),
        _inbox_ritual(blocks),
    ]
    return [ritual.to_dict() for ritual in rituals if ritual is not None]


def today_overview(themes: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the home 'Aujourd'hui' card: rituals, top priorities, daily figure, and timed appointments."""
    today_iso = DAY_DATA["date"]
    today_date = datetime.date.fromisoformat(today_iso)
    blocks = _flatten_theme_blocks(themes)
    priorities: list[TodayPriority] = []

    _add_today_pacing_and_treatments(priorities)
    items, prog, today_prog = _collect_today_schedule_items(blocks, priorities, today_iso)
    top_priorities = _add_today_priorities(priorities, items, blocks, today_prog, today_date)
    rituals = _build_today_rituals(blocks, prog, today_date, today_iso)
    figure = _pick_daily_figure(blocks, today_date)
    return TodayOverview(
        items=items,
        priorities=top_priorities,
        rituals=rituals,
        figure=figure,
        first_name=CONFIG.get("prenom", owner().first_name),
    ).to_dict()
