"""Meal boxes of the groceries tab: the HelloFresh pause, unpaid invoices and schedule, PrepMyMeal deliveries.

Pure: the tracking store is read by `build/groceries/__init__.py` (the tests patch its `store_path`) and passed in; the
configuration is the shared `CONFIG` dict. `build.groceries` re-exports `hellofresh_pause`, which the tests and the
finances builders read.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.context import CONFIG, DAY_DATA, date_fr
from build.formatters import DAYS_PER_WEEK, ISO_DATE_LENGTH, plural
from core.models import AnalysisPoint, KpiItem, MilestoneItem
from core.owner import owner

# Rules of the groceries theme, coded with it: no instruction from the owner is recorded for them (CLAUDE.md,
# decisions.md, changelog), so change one only after asking them. Config keys (`courses.*`) override the defaults.
SATURDAY = 5  # `date.weekday()` of Saturday: the HelloFresh recipe-picking milestone falls on the next one
HELLOFRESH_UNPAID_WINDOW_DAYS = 21  # an unpaid invoice older than this is considered settled or forgotten
NEVER_HAD = datetime.date.min  # the « pause » of a box nobody ordered: the Drive covers its meals all the same
HELLOFRESH_REMINDER_SILENCE_DAYS = 5  # default of `hellofresh.relance_silence_jours`


def hellofresh_pause() -> datetime.date | None:
    """Return the date HelloFresh stopped (`datetime.date`), or None while it is active.

    `courses.hellofresh.actif` and `.depuis` say it; the owner's history does for settings older than these keys. A
    pause whose date cannot be read counts from today.
    """
    hf = (CONFIG.get("courses") or {}).get("hellofresh") or {}
    stopped_on = owner().history.meal_box_stopped_on
    active = hf.get("actif", not stopped_on)
    if active is not False and str(active).lower() not in ("false", "non", "0"):
        return None
    for told in (hf.get("depuis"), stopped_on):
        try:
            return datetime.date.fromisoformat(str(told or "")[:ISO_DATE_LENGTH])
        except ValueError:
            continue
    return datetime.date.fromisoformat(DAY_DATA["date"])


def hellofresh_stop(tracking: dict[str, Any], hfc: dict[str, Any]) -> datetime.date | None:
    """`hellofresh_pause`, or NEVER_HAD without that box: its meals are not set and none of its mails came."""
    seen = tracking.get("hellofresh") or {}
    if not (hfc.get("repas") or seen.get("rappels_recettes") or seen.get("impayes")):
        return NEVER_HAD
    return hellofresh_pause()


def _box_contents(hfc: dict[str, Any]) -> str:
    """« 4 repas et les fruits de la semaine », from the meals set."""
    meals = f"{len(hfc['repas'])} repas" if hfc.get("repas") else "Les repas"
    return meals + (" et les fruits de la semaine" if hfc.get("fruits") else " de la semaine")


def _relative_days_fr(target: datetime.date, today: datetime.date) -> str:
    """Format a relative date offset in French (`aujourd'hui`, `demain`, `dans N jours`, `il y a N jours`)."""
    if target == today:
        return "aujourd'hui"
    if target == today + datetime.timedelta(days=1):
        return "demain"
    return f"dans {(target - today).days} jours" if target > today else f"il y a {(today - target).days} jours"


def _recent_unpaid_invoices(
    tracking: dict[str, Any], hfc: dict[str, Any], today: datetime.date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return `(recent, unpaid)` HelloFresh reminders: unpaid ones still within the reminder-silence window."""
    parse_date = datetime.date.fromisoformat
    recent = [
        x
        for x in tracking.get("hellofresh", {}).get("impayes", [])
        if (today - parse_date(x["date"])).days <= HELLOFRESH_UNPAID_WINDOW_DAYS
    ]
    unpaid = (
        recent
        if recent
        and (today - parse_date(recent[-1]["date"])).days
        <= hfc.get("relance_silence_jours", HELLOFRESH_REMINDER_SILENCE_DAYS)
        else []
    )
    return recent, unpaid


def _settled_invoice_point(recent: list[dict[str, Any]]) -> AnalysisPoint:
    """Point saying the last reminded invoice is assumed paid because reminders stopped."""
    parse_date = datetime.date.fromisoformat
    bill_date = date_fr(parse_date(recent[-1].get("livraison", recent[-1]["date"])))
    last_reminder = date_fr(parse_date(recent[-1]["date"]))
    return AnalysisPoint(
        tone="info",
        title="HelloFresh.",
        text=(f"Facture du {bill_date} considérée réglée : plus de relance depuis le {last_reminder}."),
    )


def _unpaid_invoice_items(
    unpaid: list[dict[str, Any]], pause_hf: datetime.date | None, today: datetime.date
) -> tuple[AnalysisPoint, MilestoneItem]:
    """Alert point and "pay the invoice" milestone for an unpaid HelloFresh invoice."""
    parse_date = datetime.date.fromisoformat
    last = unpaid[-1]
    amount_str = f"{last['montant']:.2f} € ".replace(".", ",") if last.get("montant") else ""
    first_date = date_fr(parse_date(unpaid[0]["date"]))
    last_date = date_fr(parse_date(last["date"]))
    reminders = plural(len(unpaid), "relance")
    if pause_hf:
        subtitle = f"facture impayée, {reminders} depuis le {first_date}"
        text = (
            f"Facture de {amount_str}impayée, {reminders}, la dernière le {last_date}. "
            f"Box en pause depuis le {date_fr(pause_hf)} : il reste cette facture à régler."
        )
    else:
        subtitle = f"facture impayée, {len(unpaid)} relance{'s' if len(unpaid) > 1 else ''} · box du week-end menacée"
        text = (
            f"Facture de {amount_str}impayée, {reminders}, la dernière le {last_date}. "
            "La box du week-end peut être suspendue."
        )
    point = AnalysisPoint(
        tone="mauvais",
        title="HelloFresh.",
        value=amount_str.strip() or None,
        subtitle=subtitle,
        text=text,
    )
    milestone = MilestoneItem(
        date=today.isoformat(),
        when="Dès que possible",
        title=(
            f"Régler la facture HelloFresh ({amount_str.strip()})" if amount_str else "Régler la facture HelloFresh"
        ),
        detail=f"{len(unpaid)} relances depuis le {first_date}"
        + (f", box du {date_fr(parse_date(last['livraison']))}" if last.get("livraison") else ""),
        category="hellofresh",
        state="alerte",
        url=last.get("lien"),
    )
    return point, milestone


def _hellofresh_schedule_milestones(hfc: dict[str, Any], today: datetime.date, has_unpaid: bool) -> list[MilestoneItem]:
    """Delivery and recipe-picking milestones of an active (not paused) HelloFresh box."""
    milestones: list[MilestoneItem] = []
    saturday = today + datetime.timedelta(days=(SATURDAY - today.weekday()) % DAYS_PER_WEEK)
    delivery_day = hfc.get("livraison_jour")
    if delivery_day is not None:
        delivery_date = today + datetime.timedelta(days=(delivery_day - today.weekday()) % DAYS_PER_WEEK)
        milestones.append(
            MilestoneItem(
                date=delivery_date.isoformat(),
                when=date_fr(delivery_date),
                title="Livraison HelloFresh",
                detail=f"{_box_contents(hfc)}."
                + (" À confirmer : la facture précédente est impayée." if has_unpaid else ""),
                category="hellofresh",
                state="livraison",
                url=hfc.get("lien"),
            )
        )
    milestones.append(
        MilestoneItem(
            date=saturday.isoformat(),
            when=date_fr(saturday),
            title="Choisir les recettes HelloFresh",
            detail=f"{_box_contents(hfc)} suivante. Rappel reçu chaque samedi matin.",
            category="hellofresh",
            state="a_faire",
            url=hfc.get("lien"),
        )
    )
    return milestones


def _build_hellofresh_items(
    tracking: dict[str, Any],
    hfc: dict[str, Any],
    pause_hf: datetime.date | None,
    today: datetime.date,
) -> tuple[list[AnalysisPoint], list[MilestoneItem], list[dict[str, Any]]]:
    """Build HelloFresh points, milestones, and active unpaid invoice list."""
    points: list[AnalysisPoint] = []
    milestones: list[MilestoneItem] = []
    recent, unpaid = _recent_unpaid_invoices(tracking, hfc, today)
    if recent and not unpaid:
        points.append(_settled_invoice_point(recent))
    if unpaid:
        point, milestone = _unpaid_invoice_items(unpaid, pause_hf, today)
        points.append(point)
        milestones.append(milestone)
    if not pause_hf:
        milestones.extend(_hellofresh_schedule_milestones(hfc, today, bool(unpaid)))
    return points, milestones, unpaid


def _prepmymeal_delivery_items(
    last: dict[str, Any], delivery: datetime.date, next_order: datetime.date, today: datetime.date
) -> tuple[MilestoneItem, AnalysisPoint]:
    """Build the upcoming PrepMyMeal delivery milestone and its reading point."""
    rel_delivery = _relative_days_fr(delivery, today)
    next_order_label = date_fr(next_order)
    milestone = MilestoneItem(
        date=delivery.isoformat(),
        when=date_fr(delivery),
        title="Livraison PrepMyMeal",
        detail=(f"Commande {last['numero']} : les plats de la semaine prochaine. Être là ou prévoir le frigo."),
        category="prepmymeal",
        state="livraison",
        url=last.get("lien"),
    )
    point = AnalysisPoint(
        tone="info",
        title="PrepMyMeal.",
        value=date_fr(delivery),
        subtitle=f"livraison {rel_delivery} · prochaine commande le {next_order_label}",
        text=(f"Livraison {date_fr(delivery)}, {rel_delivery}. Prochaine commande lancée seule le {next_order_label}."),
    )
    return milestone, point


def _build_prepmymeal_items(
    tracking: dict[str, Any],
    cfg: dict[str, Any],
    today: datetime.date,
) -> tuple[list[AnalysisPoint], list[MilestoneItem], list[KpiItem]]:
    """Build PrepMyMeal analysis point, milestones, and KPI."""
    points: list[AnalysisPoint] = []
    milestones: list[MilestoneItem] = []
    kpis: list[KpiItem] = []
    pmm = tracking.get("prepmymeal", [])
    if not pmm:
        return points, milestones, kpis
    parse_date = datetime.date.fromisoformat
    last = pmm[-1]
    delivery = parse_date(last["livraison"])
    next_order = parse_date(last["commande_le"]) + datetime.timedelta(days=DAYS_PER_WEEK)
    while next_order < today:
        next_order += datetime.timedelta(days=DAYS_PER_WEEK)

    if delivery >= today:
        delivery_milestone, delivery_point = _prepmymeal_delivery_items(last, delivery, next_order, today)
        milestones.append(delivery_milestone)
        points.append(delivery_point)
    milestones.append(
        MilestoneItem(
            date=next_order.isoformat(),
            when=date_fr(next_order),
            title="PrepMyMeal : commande automatique",
            detail="Changer les plats ou sauter la semaine avant ce jour.",
            category="prepmymeal",
            state="a_faire",
            url=cfg["prepmymeal"].get("lien"),
        )
    )
    kpis.append(
        KpiItem(
            label="PrepMyMeal",
            value=date_fr(delivery) if delivery >= today else "livré",
            note=f"commande auto le {date_fr(next_order)}",
        )
    )
    return points, milestones, kpis
