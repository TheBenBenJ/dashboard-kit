"""Pieces of today's screen that read no store: daily figures, priorities taken from the other tabs, rituals.

The priorities are sorted by weight (the lowest first, ties on the time). `build/calendar/__init__.py` keeps the
readers of stores and configuration, which the tests patch, and re-exports `today_figures`; the logger keeps the name
of `build.calendar` so the log lines do not change.
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass
from typing import Any

from build.budget.finances import debit_home_card
from build.budget.tracking.month import SAVINGS_LABEL
from build.calendar.models import DailyFigure, ScheduleItem, TodayFigure, TodayPriority
from build.calendar.week import _parse_next_month_day
from build.context import date_fr
from build.wire_fields import OMITTED
from core.weekly_workouts import normalize_title

LOGGER = logging.getLogger("build.calendar")

MAX_OVERVIEW_ITEMS = 5  # items kept in the day overview
MIN_VISIBLE_MAIL_RATIO = 0.12  # keeps the mail bar visible when a few mails are pending
DEFAULT_SESSIONS_PER_WEEK = 3  # sessions ring denominator when the program lists none

# Sort weights of the 'priorites' of the today card: the lowest weight is listed first, ties break on the time, and the
# card keeps the first MAX_TODAY_PRIORITIES. Rule coded with the home card; no dated instruction from the owner is
# recorded for the individual values (CLAUDE.md, decisions.md and the changelog only fix the card's purpose), so change
# them only after asking them.
WEIGHT_PACING_LIGHT = 0  # orange or red pacing light: protects the day before anything else
WEIGHT_STOCK_URGENT = 0  # medication out of stock or urgent
WEIGHT_MAIL_HIGH = 1  # mail marked "haute"
WEIGHT_TREATMENT_REMINDER = 1
WEIGHT_TREATMENT_APPOINTMENT = 1  # doctor appointment within TREATMENT_APPOINTMENT_DAYS
WEIGHT_WORKOUT_TODO = 2
WEIGHT_AGENDA_EVENT = 2
WEIGHT_FREELANCE_DEBIT_IMMINENT = 2
WEIGHT_STOCK_LOW = 3
WEIGHT_PRESCRIPTION_RENEWAL = 3
WEIGHT_MILESTONE_ALERT = 3
WEIGHT_BUDGET_DEBIT_TODAY = 4
WEIGHT_FREELANCE_DEBIT_UPCOMING = 4
WEIGHT_MILESTONE = 5
WEIGHT_MAIL_MEDIUM = 6
WEIGHT_REST_DAY = 7
WEIGHT_DAY_TILE = 8  # day tiles not already covered by another priority
MAX_TODAY_PRIORITIES = 4
TREATMENT_APPOINTMENT_DAYS = 3
FREELANCE_DEBIT_WINDOW_DAYS = 7  # a debit due within a week shows up on the home card
FREELANCE_DEBIT_IMMINENT_DAYS = 2

_FIGURE_THEMES = (
    ("patrimoine", "Patrimoine"),
    ("emprunt", "Emprunt"),
    ("forme", "Forme"),
    ("budget", "Budget"),
    ("sante", "Santé"),
)


@dataclass(frozen=True, slots=True)
class HomeFigureChoice:
    """One cell of the home banner: the theme it comes from and the KPI labels it accepts (first found wins)."""

    theme: str
    labels: tuple[str, ...]


# The home banner: recovery, resting heart rate, savings and net worth. Their colours are set once, on the theme KPIs
# (d-energie, d-coeur, rk-vert, rk-c-violet), so that a figure has the same colour in its theme and here.
HOME_FIGURES: tuple[HomeFigureChoice, ...] = (
    HomeFigureChoice("pacing", ("Récupération",)),
    HomeFigureChoice("sante", ("FC au repos",)),
    HomeFigureChoice("budget", (SAVINGS_LABEL,)),
    HomeFigureChoice("patrimoine", ("Patrimoine net",)),
)


def _theme_kpis(themes: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Every KPI of the themes, by (theme id, label); the first of a label within a theme wins."""
    kpis: dict[tuple[str, str], dict[str, Any]] = {}
    for theme in themes:
        for block in theme["blocs"]:
            if block["type"] == "kpis":
                for kpi in block["items"]:
                    kpis.setdefault((theme["id"], kpi["libelle"]), kpi)
    return kpis


def _home_figure(choice: HomeFigureChoice, kpi: dict[str, Any]) -> TodayFigure:
    """The banner cell of a theme KPI: its figures, pictogram, colour and mini-chart."""
    return TodayFigure(
        theme=choice.theme,
        label=kpi["libelle"],
        value=kpi["valeur"],
        note=kpi.get("note", ""),
        icon=kpi.get("ico", OMITTED),
        tint=kpi.get("teinte", OMITTED),
        visual=kpi.get("visuel", OMITTED),
        no_visual=kpi.get("sans_visuel", OMITTED),
    )


def today_figures(themes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the home banner from the KPIs the themes already built, in the order of `HOME_FIGURES`."""
    kpis = _theme_kpis(themes)
    out: list[dict[str, Any]] = []
    for choice in HOME_FIGURES:
        kpi = next((kpis[(choice.theme, label)] for label in choice.labels if (choice.theme, label) in kpis), None)
        if kpi is not None:
            out.append(_home_figure(choice, kpi).to_dict())
    return out[:MAX_OVERVIEW_ITEMS]


def _add_pacing_light_priority(priorities: list[TodayPriority]) -> None:
    """Append the pacing alert when today's light is orange or red."""
    from build import pacing as pacing_mod

    pacing = pacing_mod.cached_pacing_state()
    if pacing and pacing.get("feu") in ("orange", "rouge"):
        window = pacing.get("fenetre")
        priorities.append(
            TodayPriority(
                title=f"Traitement : feu {pacing['feu']}",
                detail=(pacing_mod.current_window_label(window) + " · " if window else "")
                + pacing["conseil"].split(":")[0].lower(),
                theme="pacing",
                cat="pacing",
                weight=WEIGHT_PACING_LIGHT,
            )
        )


def _add_treatment_priorities(priorities: list[TodayPriority]) -> None:
    """Append low medication stock, prescription renewals, reminders, and an imminent appointment."""
    from build.health.treatments import treatments_state

    try:
        treatments = treatments_state()
        if not treatments:
            return
        low_stock = [m for m in treatments["meds"] if m["etat"] in ("epuise", "urgent", "pharmacie")]
        if low_stock:
            priorities.append(
                TodayPriority(
                    title="Pharmacie : " + ", ".join(m["nom"] for m in low_stock),
                    detail=" · ".join(
                        m["nom"].split(" ")[0]
                        + (" : plus rien" if m["etat"] == "epuise" else f" jusqu'au {m['dernier_txt']}")
                        for m in low_stock
                    ),
                    theme="pacing",
                    cat="pacing",
                    weight=WEIGHT_STOCK_URGENT
                    if any(m["etat"] in ("epuise", "urgent") for m in low_stock)
                    else WEIGHT_STOCK_LOW,
                )
            )
        for prescription in treatments["ordonnances"]:
            if prescription["a_renouveler"]:
                priorities.append(
                    TodayPriority(
                        title=f"Ordonnance de {prescription['prescripteur']}",
                        detail=f"fin le {prescription['fin_txt']} : rendez-vous chez le médecin",
                        theme="pacing",
                        cat="pacing",
                        weight=WEIGHT_PRESCRIPTION_RENEWAL,
                    )
                )
        for rem in treatments.get("rappels") or []:
            priorities.append(
                TodayPriority(
                    title=rem["titre"],
                    detail=(rem.get("detail") or "").split(". ")[0],
                    theme="pacing",
                    cat="pacing",
                    weight=WEIGHT_TREATMENT_REMINDER,
                )
            )
        if treatments["rdv"] and treatments["rdv"]["dans"] <= TREATMENT_APPOINTMENT_DAYS:
            priorities.append(
                TodayPriority(
                    title=treatments["rdv"]["titre"],
                    detail=treatments["rdv"]["quand"] + " · dossier prêt dans Traitement",
                    theme="pacing",
                    cat="pacing",
                    weight=WEIGHT_TREATMENT_APPOINTMENT,
                )
            )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("accueil : traitements non lus, %s", exc)


def _add_today_pacing_and_treatments(priorities: list[TodayPriority]) -> None:
    """Append pacing alert, low medication stock, prescription renewals, reminders, and upcoming appointments."""
    _add_pacing_light_priority(priorities)
    _add_treatment_priorities(priorities)


def _add_groceries_milestones(
    blocks: dict[str, list[dict[str, Any]]],
    items: list[ScheduleItem],
    priorities: list[TodayPriority],
    today_iso: str,
) -> None:
    """Turn today's groceries milestones into timed items (when they have an hour) or priorities."""
    for block in blocks.get("courses", []):
        if block["type"] != "jalons":
            continue
        for milestone in block["items"]:
            if milestone["date"] != today_iso:
                continue
            if milestone.get("heure") and not any("drive" in (x.title or "").lower() for x in items):
                items.append(
                    ScheduleItem(
                        time=milestone["heure"],
                        title=milestone["titre"],
                        detail=milestone.get("detail", ""),
                        theme="courses",
                        cat="courses",
                    )
                )
            elif not milestone.get("heure"):
                priorities.append(
                    TodayPriority(
                        title=milestone["titre"],
                        detail=milestone.get("detail", ""),
                        theme="courses",
                        cat="courses",
                        weight=WEIGHT_MILESTONE_ALERT if milestone.get("etat") == "alerte" else WEIGHT_MILESTONE,
                    )
                )


def _add_budget_debit_priorities(blocks: dict[str, list[dict[str, Any]]], priorities: list[TodayPriority]) -> None:
    """Add a priority for each recurring debit that falls today."""
    for block in blocks.get("budget", []):
        if block["type"] == "frise":
            for item in block["items"]:
                if item.get("auj"):
                    title, detail = debit_home_card(item)
                    priorities.append(
                        TodayPriority(
                            title=title,
                            detail=detail + ", aujourd'hui",
                            theme="budget",
                            cat="budget",
                            weight=WEIGHT_BUDGET_DEBIT_TODAY,
                        )
                    )


def _add_today_mail_and_workout_priorities(
    priorities: list[TodayPriority],
    blocks: dict[str, list[dict[str, Any]]],
    today_prog: dict[str, Any] | None,
) -> None:
    """Append high/medium priority emails and today's workout or rest status."""
    for block in blocks.get("a-traiter", []):
        if block["type"] == "items":
            for item in block["items"]:
                if item.get("priorite") in ("haute", "moyenne") and not item.get("dans_agenda"):
                    priorities.append(
                        TodayPriority(
                            title=item["titre"],
                            detail=item.get("action") or item.get("meta", ""),
                            theme="a-traiter",
                            cat="mail",
                            key=item.get("cle") or item.get("id"),
                            weight=WEIGHT_MAIL_HIGH if item["priorite"] == "haute" else WEIGHT_MAIL_MEDIUM,
                        )
                    )

    if today_prog and today_prog.get("etat") not in ("repos", "fait"):
        priorities.append(
            TodayPriority(
                title=today_prog["libelle"].replace("Rattrapage : ", "")
                + (" à rattraper" if today_prog["etat"] == "rattrapage" else ""),
                detail=(today_prog.get("texte") or "").split(".")[0],
                theme="forme",
                cat=today_prog.get("cat") or "muscu",
                weight=WEIGHT_WORKOUT_TODO,
            )
        )
    elif today_prog and today_prog.get("etat") == "repos":
        next_session = (today_prog.get("texte") or "").replace("Prochaine : ", "").split(",")[0]
        priorities.append(
            TodayPriority(
                title="Repos",
                detail=f"Prochaine séance : {next_session}" if next_session else "",
                theme="forme",
                cat="muscu",
                weight=WEIGHT_REST_DAY,
            )
        )


def _add_freelance_debit_priorities(
    priorities: list[TodayPriority],
    blocks: dict[str, list[dict[str, Any]]],
    today_date: datetime.date,
) -> None:
    """Add a priority for each freelance debit due within the next 7 days."""
    for block in blocks.get("freelance", []):
        if block["type"] != "kpis":
            continue
        for kpi in block["items"]:
            parsed = _parse_next_month_day(kpi.get("note", ""), today_date)
            if kpi["libelle"].startswith("Prochain") and parsed:
                due_date, month_name = parsed
                delta = (due_date - today_date).days
                if 0 <= delta <= FREELANCE_DEBIT_WINDOW_DAYS:
                    label = kpi["libelle"].replace("Prochain ", "").capitalize()
                    when_str = "aujourd'hui" if delta == 0 else f"dans {delta} j"
                    priorities.append(
                        TodayPriority(
                            title=f"{label} de {kpi['valeur']} {when_str}",
                            amount=kpi["valeur"],
                            detail=(
                                f"Prélevé le {due_date.day} {month_name} : vérifier que le compte pro est provisionné."
                            ),
                            theme="freelance",
                            cat="budget",
                            weight=WEIGHT_FREELANCE_DEBIT_IMMINENT
                            if delta <= FREELANCE_DEBIT_IMMINENT_DAYS
                            else WEIGHT_FREELANCE_DEBIT_UPCOMING,
                        )
                    )


def _add_event_priorities(
    priorities: list[TodayPriority],
    items: list[ScheduleItem],
    *,
    workout_title: str | None = None,
) -> None:
    """Add today's agenda and sport events as priorities, skipping duplicates of today's program workout."""
    skip = normalize_title(workout_title.replace("Rattrapage : ", "")) if workout_title else ""
    for ev in items:
        if ev.cat not in ("agenda", "sport"):
            continue
        if skip and normalize_title(ev.title) == skip:
            continue
        priorities.append(
            TodayPriority(
                title=ev.title,
                detail=date_fr(ev.time) + (" · " + ev.detail if ev.detail else ""),
                theme="a-traiter",
                cat=ev.cat,
                time=ev.time,
                weight=WEIGHT_AGENDA_EVENT,
                link=ev.link_or_none,
            )
        )


@dataclass(slots=True)
class TodayRitual:
    """One ring of the home "Aujourd'hui" card (steps, sessions, Uber Eats streak, inbox).

    `to_dict()` writes the wire keys that `src/js` reads, in the historical order; `serie` only exists for steps.
    """

    key: str
    label: str
    value: str
    sub: str
    ratio: float
    theme: str
    streak: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys."""
        data: dict[str, Any] = {
            "cle": self.key,
            "libelle": self.label,
            "valeur": self.value,
            "sous": self.sub,
            "ratio": self.ratio,
            "theme": self.theme,
        }
        if self.streak is not None:
            data["serie"] = self.streak
        return data


def _sessions_ritual(prog: dict[str, Any]) -> TodayRitual:
    """Ring of this week's done sessions against the planned ones (3 when nothing is planned yet)."""
    week = prog.get("semaine", [])
    planned = sum(1 for x in week if x.get("seance"))
    done = sum(1 for x in week if x.get("fait"))
    return TodayRitual(
        key="sport",
        label="Séances",
        value=f"{done}/{planned or DEFAULT_SESSIONS_PER_WEEK}",
        sub="cette semaine",
        ratio=min(1.0, done / (planned or DEFAULT_SESSIONS_PER_WEEK)),
        theme="forme",
    )


def _inbox_ritual(blocks: dict[str, list[dict[str, Any]]]) -> TodayRitual:
    """Ring of the mails waiting in the inbox (full when empty)."""
    mail_count = sum(len(b["items"]) for b in blocks.get("a-traiter", []) if b["type"] == "items")
    return TodayRitual(
        key="boite",
        label="À traiter",
        value=str(mail_count),
        sub="boîte vide" if mail_count == 0 else "mails en attente",
        ratio=1.0 if mail_count == 0 else max(MIN_VISIBLE_MAIL_RATIO, 1 / (mail_count + 1)),
        theme="a-traiter",
    )


def _pick_daily_figure(
    blocks: dict[str, list[dict[str, Any]]],
    today_date: datetime.date,
) -> dict[str, Any] | None:
    """Select one rotating daily highlight figure from freelance and theme KPIs."""
    candidates: list[dict[str, Any]] = []
    for block in blocks.get("freelance", []):
        if block["type"] == "analyse":
            for pt in block["points"]:
                if pt["titre"].startswith("Avancement"):
                    candidates.append(
                        DailyFigure(
                            label="Freelance",
                            value=pt["texte"].split(",")[0],
                            text=pt["texte"].split(". ", 1)[-1],
                            theme="freelance",
                        ).to_dict()
                    )
    for tid, label in _FIGURE_THEMES:
        for block in blocks.get(tid, []):
            if block["type"] == "kpis" and block["items"] and block.get("partie") != "voiture":
                first_kpi = (
                    next(
                        (
                            k
                            for k in block["items"]
                            if k["libelle"].startswith("Projection") or k["libelle"].startswith("Course")
                        ),
                        block["items"][0],
                    )
                    if tid == "forme"
                    else block["items"][0]
                )
                if first_kpi["libelle"] == "Séance du jour":
                    continue
                candidates.append(
                    DailyFigure(
                        label=label + " · " + first_kpi["libelle"],
                        value=first_kpi["valeur"],
                        text=first_kpi.get("note", ""),
                        theme=tid,
                    ).to_dict()
                )
                break
    return candidates[today_date.timetuple().tm_yday % len(candidates)] if candidates else None
