"""Deterministic day data: events, bank, freelance payments, weather, market tiles."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import Any, cast

from core.dates_fr import date_fr
from core.models import ActionTile
from core.owner import owner
from write_brief_parts.bank_section import build_bank_section
from write_brief_parts.context import RunContext
from write_brief_parts.generated_text import format_french_time
from write_brief_parts.mail_constants import priority_rank
from write_brief_parts.shapes import JsonDict
from write_brief_parts.text import (
    format_euros,
)
from write_brief_parts.tunables import (
    BANK_WINDOW_HOURS,
    DEFAULT_MARKET_ALERT_PCT,
    DRY_RAIN_PCT,
    EVENING_HOUR,
    EVENT_TITLE_CHARS,
    ISO_DATE_CHARS,
    MAX_EVENTS_SHOWN,
    MAX_TILES,
    NOON_HOUR,
    PAYMENT_HORIZON_DAYS,
    RAIN_HOURS,
    RAIN_THRESHOLD_PCT,
    URGENT_PAYMENT_DAYS,
)

_SPORT_KEYWORDS = re.compile(
    r"\b(match|stade|ligue|football|tennis|rugby|sport|sportif|sportive|tournoi|compétition)\b",
    re.I,
)


@dataclass(slots=True)
class UpcomingPayment:
    """A freelance payment due soon."""

    label: str
    amount: str
    date: str
    days_left: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "libelle": self.label,
            "montant": self.amount,
            "date": self.date,
            "dans_jours": self.days_left,
        }


def _event_nature(event: JsonDict) -> str:
    """Return the nature of a calendar event for the daily agenda.

    Returns ``"événement sportif"`` when the event comes from a sports calendar
    or contains sports keywords in its title, calendar, location or description;
    otherwise returns ``"rendez-vous personnel"`` (never the raw calendar address).
    """
    fields = (
        event.get("titre"),
        event.get("calendrier"),
        event.get("adresse"),
        event.get("lieu"),
        event.get("description"),
    )
    text_fields = " ".join(str(v) for v in fields if v).lower()
    if event.get("sport") or _SPORT_KEYWORDS.search(text_fields):
        return "événement sportif"
    return "rendez-vous personnel"


def upcoming_events(ctx: RunContext) -> list[JsonDict]:
    """Return personal appointments for today and tomorrow, excluding TV reminders and sports sessions."""
    events: list[JsonDict] = []
    for day in (ctx.read_json("agenda.json", {}) or {}).get("jours", []):
        date = datetime.date.fromisoformat(day["date"])
        if date not in (ctx.today, ctx.today + datetime.timedelta(days=1)):
            continue
        for event in day.get("evenements", []):
            if event.get("titre", "").startswith("📺") or event.get("sport"):
                continue
            hours = ""
            if event.get("heure"):
                hours = f", {format_french_time(event['heure'])}" + (
                    f" – {format_french_time(event['fin'])}" if event.get("fin") else ""
                )
            item = {
                "date": day["date"],
                "quand": ("aujourd'hui" if date == ctx.today else "demain") + hours,
                "titre": event["titre"],
                "lieu": event.get("adresse") or event.get("lieu") or "",
                "calendrier": event.get("calendrier") or "",
                "nature": _event_nature(event),
            }
            if event.get("description"):
                item["description"] = event["description"]
            events.append(item)
    return events


def bank_activity(ctx: RunContext) -> JsonDict | None:
    """Build banking activity and alerts from the last 24 hours without using the model."""
    data = ctx.read_json("banque-mouvements.json", {}) or {}
    limit = (ctx.now - datetime.timedelta(hours=BANK_WINDOW_HOURS)).isoformat(timespec="minutes")
    movements = [x for x in data.get("mouvements", []) if x["recu"] >= limit]
    alerts = [x for x in data.get("alertes", []) if x["recu"] >= limit]
    if not movements and not alerts:
        return None
    ctx.sources.append(f"{owner().banks.service} (Gmail)" if owner().banks.service else "Banque")
    return build_bank_section(movements, alerts)


def without_short_alert_fields(bank_data: JsonDict | None) -> JsonDict | None:
    """Copy of the bank section without the `court` field of its alerts (used only by the home tiles)."""
    if not bank_data:
        return bank_data
    return {
        **bank_data,
        "alertes": [{key: value for key, value in alert.items() if key != "court"} for alert in bank_data["alertes"]],
    }


def load_freelance_data(ctx: RunContext) -> JsonDict | None:
    """Load freelance data only when its timestamp matches the current day."""
    data = ctx.read_json("freelance.json", {}) or {}
    if data.get("lu_le", "")[:ISO_DATE_CHARS] == ctx.today.isoformat():
        ctx.sources.append("Google Sheets")
        return cast(JsonDict, data["freelance"])
    return None


def upcoming_payments(ctx: RunContext, freelance: JsonDict | None) -> list[JsonDict]:
    """Return freelance payments due within 15 days from today's sheet or the latest snapshot."""
    data = freelance or (ctx.read_json("freelance-dernier.json", {}) or {}).get("freelance") or {}
    payments: list[JsonDict] = []
    for entry in data.get("echeances", []):
        due = datetime.date.fromisoformat(entry["date"])
        days = (due - ctx.today).days
        if 0 <= days <= PAYMENT_HORIZON_DAYS:
            payments.append(
                UpcomingPayment(
                    label=entry["libelle"],
                    amount=format_euros(entry["montant"]),
                    date=date_fr(due),
                    days_left=days,
                ).to_dict()
            )
    return payments


def _rain_text(ctx: RunContext, day: JsonDict, with_moment: bool) -> str:
    """Rain phrase of a forecast day: 'sec', 'averses possibles' or the rainy period with its peak chance."""
    first_hour, last_hour = RAIN_HOURS
    rainy = [
        x
        for x in day.get("heures", [])
        if x.get("p", 0) >= RAIN_THRESHOLD_PCT
        and first_hour <= int(x["h"][:2]) <= last_hour
        and (day["date"] != ctx.today.isoformat() or int(x["h"][:2]) >= ctx.now.hour)
    ]
    if not rainy:
        return "sec" if day.get("pluie_pct", 0) < DRY_RAIN_PCT else f"averses possibles ({day['pluie_pct']} %)"
    hours = [int(x["h"][:2]) for x in rainy]
    moment = ""
    if with_moment:
        if max(hours) < NOON_HOUR:
            moment = " ce matin"
        elif min(hours) >= NOON_HOUR and max(hours) < EVENING_HOUR:
            moment = " cet après-midi"
        elif min(hours) >= EVENING_HOUR:
            moment = " ce soir"
    return f"pluie{moment} ({max(x['p'] for x in rainy)} %)"


def build_weather_summary(ctx: RunContext) -> str:
    """Build the weather summary from the Open-Meteo data collected for the dashboard."""
    days = ((ctx.read_json("web-data.json", {}) or {}).get("meteo") or {}).get("jours", [])
    today = next((d for d in days if d["date"] == ctx.today.isoformat()), None)
    if not today:
        return ""
    text = f"{today['libelle'].capitalize()}, {today['tmin']} à {today['tmax']} °C, {_rain_text(ctx, today, True)}"
    tomorrow = next((d for d in days if d["date"] == (ctx.today + datetime.timedelta(days=1)).isoformat()), None)
    if tomorrow:
        text += f" ; demain {tomorrow['libelle']}, {_rain_text(ctx, tomorrow, False)}"
    return text + "."


def build_tiles(
    ctx: RunContext, bank: JsonDict | None, payments: list[JsonDict], events: list[JsonDict]
) -> list[JsonDict]:
    """Build action tiles from banking, payment, market, and calendar data.

    These tiles go into "À faire" (the right column of the home page). Calendar events are included here and will be
    deduplicated by `reconcile_home_items()` in the build pipeline: purely informational events that already appear in
    "Aujourd'hui, à venir" (the calendar section) are dropped there, while events requiring a real gesture are promoted
    as `a-traiter` tiles.

    Banking and freelance payment tiles are always actionable (overdraft alerts, upcoming
    payments). Market tiles are informational only and do not require action.
    """
    tiles: list[JsonDict] = []
    overdrafts = [a for a in (bank or {}).get("alertes", []) if a["titre"].startswith("Découvert")]
    if overdrafts:
        tiles.append(
            ActionTile(
                theme="finances",
                section="Banque",
                title="Découvert proche" + (f" sur {len(overdrafts)} comptes" if len(overdrafts) > 1 else ""),
                reason=f"{owner().banks.reporter_first} : " + ", ".join(a["court"] for a in overdrafts) + ".",
                priority="haute",
            ).to_dict()
        )
    for payment in payments:
        days = payment["dans_jours"]
        tiles.append(
            ActionTile(
                theme="freelance",
                section="Freelance",
                title=f"{payment['libelle'].split(' (')[0]} de {payment['montant']} le {payment['date']}",
                reason=f"Prélèvement dans {days} jour{'s' * (days > 1)}, d'après le Sheet.",
                priority="haute" if days <= URGENT_PAYMENT_DAYS else "moyenne",
            ).to_dict()
        )
    for event in events[:MAX_EVENTS_SHOWN]:
        tiles.append(
            ActionTile(
                theme="a-traiter",
                section="Agenda",
                title=event["titre"][:EVENT_TITLE_CHARS],
                reason=event["quand"].capitalize() + (f", {event['lieu']}" if event["lieu"] else "") + ".",
                priority="moyenne",
            ).to_dict()
        )
    tiles.extend(_market_tiles(ctx))
    return sorted(tiles, key=lambda tile: priority_rank(tile["priorite"]))[:MAX_TILES]


def _market_tiles(ctx: RunContext) -> list[JsonDict]:
    """Tiles for holdings whose daily move today passes the alert threshold.

    The title follows the quote, so the tick is kept under the holding and the day: a ticked alert stays ticked
    when the quote moves, and a new day alerts again.
    """
    threshold = ctx.config.get("finances", {}).get("seuil_alerte_jour_pct", DEFAULT_MARKET_ALERT_PCT)
    names = {
        x.get("symbole"): x.get("nom") for x in ctx.config.get("finances", {}).get("lignes", []) if isinstance(x, dict)
    }
    tiles: list[JsonDict] = []
    for quote in (ctx.read_json("web-data.json", {}) or {}).get("cours", []):
        if (
            quote.get("var_jour_pct") is not None
            and abs(quote["var_jour_pct"]) >= threshold
            and str(quote.get("horodatage", ""))[:ISO_DATE_CHARS] == ctx.today.isoformat()
        ):
            label = f"{names.get(quote['symbole']) or quote['symbole']} {quote['var_jour_pct']:+.1f} % aujourd'hui"
            tiles.append(
                ActionTile(
                    theme="finances",
                    section="Bourse",
                    title=label.replace(".", ","),
                    reason=f"Variation au-delà du seuil de {threshold} %.",
                    priority="basse",
                    tick_key=f"bourse:{quote['symbole']}:{ctx.today.isoformat()}",
                ).to_dict()
            )
    return tiles
