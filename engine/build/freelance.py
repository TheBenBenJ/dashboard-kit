"""Freelance dashboard theme and direct Free-Work missions."""

from __future__ import annotations

import datetime
import json
from typing import Any

from build.activity import typed_activity
from build.context import CONFIG, DAY_DATA, INCIDENTS, ROOT, TITLES, date_fr
from build.formatters import ISO_TIME_HHMM, MONTH_NAMES, PERCENT, euros
from build.store_incidents import report_store_failure
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    BarsBlock,
    BarSeries,
    BreakdownBlock,
    ChartSegment,
    DeadlineItem,
    DeadlinesBlock,
    DonutBlock,
    KpiBlock,
    KpiItem,
    LineBlock,
    LinkItem,
    LinksBlock,
    TableBlock,
    TableColumn,
    Theme,
    TwoColumnBlock,
    serialize,
)
from core.owner import owner
from core.paths import store_path

ADVANCE_PACE_TOLERANCE = 0.03
DUE_SOON_ALERT_DAYS = 15
DEADLINES_HORIZON_DAYS = 60
MISSIONS_MAX_AGE_HOURS = 26
SECONDS_PER_HOUR = 3600
MAX_READING_POINTS = 4

MONTH_ABBREVS = {
    "janvier": "janv",
    "février": "févr",
    "avril": "avr",
    "juillet": "juil",
    "septembre": "sept",
    "octobre": "oct",
    "novembre": "nov",
    "décembre": "déc",
}


def _load_freelance_data() -> dict[str, Any] | None:
    """Load freelance metrics from jour.json, caching and falling back to the last backup; without a Sheet, those
    typed in the settings."""
    data = DAY_DATA.get("freelance")
    if data:
        backup = store_path("freelance-dernier.json", root=ROOT, ensure=True)
        backup.write_text(
            json.dumps({"date": DAY_DATA["date"], "freelance": data}, ensure_ascii=False), encoding="utf-8"
        )
        return data
    backup = store_path("freelance-dernier.json", root=ROOT)
    if backup.exists():
        saved = json.loads(backup.read_text(encoding="utf-8"))
        INCIDENTS.append(("freelance", f"Google Sheet non lu par la routine : relevé du {saved['date']} repris"))
        return saved["freelance"]
    if CONFIG["freelance"].get("spreadsheet_id"):
        INCIDENTS.append(("freelance", "Google Sheet non lu par la routine, aucun relevé précédent"))
        return None
    return typed_activity(CONFIG["freelance"], datetime.date.fromisoformat(DAY_DATA["date"]))


def _build_due_dates(raw_deadlines: list[dict[str, Any]], today: datetime.date) -> list[DeadlineItem]:
    """Build sorted upcoming tax/URSSAF deadlines as typed `DeadlineItem` objects."""
    items: list[DeadlineItem] = []
    for entry in raw_deadlines:
        due_date = datetime.date.fromisoformat(entry["date"])
        days = (due_date - today).days
        if days < 0:
            continue
        items.append(
            DeadlineItem(
                label=entry["libelle"],
                amount_text=euros(entry["montant"]),
                value=entry["montant"],
                days=days,
                date=due_date.isoformat(),
                date_label=f"{due_date.day} {MONTH_NAMES[due_date.month - 1]}",
            )
        )
    return sorted(items, key=lambda item: item.days)


def _progress_point(months: list[dict[str, Any]], done: list[dict[str, Any]]) -> AnalysisPoint:
    """Reading point comparing the revenue billed so far with the share of the calendar elapsed."""
    ht_done = sum(month["ht"] for month in done)
    ht_total = sum(month["ht"] for month in months)
    elapsed_pct = len(done) / len(months) * PERCENT
    return AnalysisPoint(
        tone="bon" if ht_done / ht_total >= len(done) / len(months) - ADVANCE_PACE_TOLERANCE else "alerte",
        title="Avancement.",
        value=euros(ht_done),
        subtitle=f"HT facturés, reste {euros(ht_total - ht_done)} · {elapsed_pct:.0f} % du calendrier écoulé",
        text=(
            f"{euros(ht_done)} HT facturés, {ht_done / ht_total * PERCENT:.0f} % de l'année à "
            f"{elapsed_pct:.0f} % du calendrier. Reste {euros(ht_total - ht_done)}."
        ),
    )


def _due_dates_point(months: list[dict[str, Any]], forecast_index: int, due_dates: list[DeadlineItem]) -> AnalysisPoint:
    """Reading point of the next two payments to make, against the savings forecast when there is one."""
    total_due = sum(item.value for item in due_dates[:2])
    savings = months[min(forecast_index, len(months) - 1)].get("epargne")
    share = f"{total_due / savings * PERCENT:.0f} % de l'épargne prévue" if savings else ""
    next_due = due_dates[0]
    return AnalysisPoint(
        tone="alerte" if next_due.days <= DUE_SOON_ALERT_DAYS else "info",
        title="À sortir.",
        value=next_due.amount_text,
        subtitle=f"dans {next_due.days} j"
        + (f", puis {due_dates[1].amount_text} dans {due_dates[1].days} j" if len(due_dates) > 1 else "")
        + (f" · {share}" if share else ""),
        brand=next_due.label,
        text=" puis ".join(f"{item.amount_text} dans {item.days} j" for item in due_dates[:2])
        + (f", soit {share}." if share else "."),
    )


def _net_point(done: list[dict[str, Any]]) -> AnalysisPoint:
    """Reading point of the net income kept per 100 euros billed and the days worked per month."""
    ht_done = sum(month["ht"] for month in done)
    days_done = sum(month["jours"] for month in done)
    net_done = sum(month["net"] for month in done)
    avg_days_txt = f"{days_done / len(done):.1f} jours par mois en moyenne".replace(".", ",") if days_done else ""
    return AnalysisPoint(
        tone="info",
        title="Net.",
        value=f"{net_done / ht_done * PERCENT:.0f} %",
        subtitle=", ".join(filter(None, ("de net sur le facturé", avg_days_txt))),
        text=(
            ", ".join(filter(None, (f"{net_done / ht_done * PERCENT:.0f} € de net pour 100 € facturés", avg_days_txt)))
            + "."
        ),
    )


def _year_end_point(upcoming: list[dict[str, Any]], done: list[dict[str, Any]]) -> AnalysisPoint | None:
    """Reading point when the planned days per month exceed the pace held so far."""
    days_done = sum(month["jours"] for month in done)
    if not upcoming or sum(month["jours"] for month in upcoming) / len(upcoming) <= days_done / len(done):
        return None
    avg_up = sum(month["jours"] for month in upcoming) / len(upcoming)
    return AnalysisPoint(
        tone="info",
        title="Fin d'année.",
        value=f"{avg_up:.0f} j",
        subtitle="par mois prévus, au-dessus du rythme tenu",
        text=f"{avg_up:.0f} jours par mois prévus, au-dessus du rythme tenu.",
    )


def _build_freelance_points(
    months: list[dict[str, Any]],
    done: list[dict[str, Any]],
    upcoming: list[dict[str, Any]],
    forecast_index: int,
    due_dates: list[DeadlineItem],
) -> list[AnalysisPoint]:
    """Build the top-level editorial reading points for the Freelance tab."""
    points = [_progress_point(months, done)]
    if due_dates:
        points.append(_due_dates_point(months, forecast_index, due_dates))
    points.append(_net_point(done))
    year_end = _year_end_point(upcoming, done)
    if year_end:
        points.append(year_end)
    return points[:MAX_READING_POINTS]


def _build_freelance_overview_row(months: list[dict[str, Any]], done: list[dict[str, Any]]) -> TwoColumnBlock:
    """Build the revenue donut and 100 € HT breakdown row."""
    ht_done = sum(month["ht"] for month in done)
    ht_total = sum(month["ht"] for month in months)
    net_done = sum(month["net"] for month in done)

    row: list[Any] = [
        DonutBlock(
            title="Avancement du chiffre d'affaires",
            subtitle="HT facturé contre prévision annuelle",
            unit="€",
            total=ht_total,
            center=f"{ht_done / ht_total * PERCENT:.0f} %",
            center_sub="de l'année",
            segments=[
                ChartSegment("Facturé", ht_done, "serie-1"),
                ChartSegment("Reste prévu", ht_total - ht_done, "surface-2"),
            ],
        )
    ]
    if all(key in done[0] for key in ("charges", "impots", "cfe")):
        base = ht_done / PERCENT
        row.append(
            BreakdownBlock(
                title="Où partent 100 € HT facturés",
                subtitle="Moyenne des mois facturés, en euros",
                unit="€",
                segments=[
                    ChartSegment("Revenu net", round(net_done / base, 1), "cat-3"),
                    ChartSegment("Charges sociales", round(sum(m["charges"] for m in done) / base, 1), "cat-1"),
                    ChartSegment("Impôt", round(sum(m["impots"] for m in done) / base, 1), "cat-2"),
                    ChartSegment("CFE", round(sum(m["cfe"] for m in done) / base, 1), "cat-4"),
                ],
                note="La TVA collectée (20 % en plus du HT) n'est pas comptée : elle ne fait que transiter.",
            )
        )
    return TwoColumnBlock(blocks=row)


def _activity_chart_blocks(data: dict[str, Any], short_months: list[str]) -> list[Any]:
    """Build the revenue/savings two-column row and the billed-days bars of the Freelance tab, without what nobody
    follows (the savings, the days)."""
    months, forecast_from, year = data["mois"], data.get("previsionnel_depuis"), data.get("annee")
    row: list[Any] = [
        BarsBlock(
            title="Chiffre d'affaires HT et revenu net",
            subtitle=f"Par mois de {year}, en euros" if year else "Par mois, en euros",
            unit="€",
            categories=short_months,
            series=[
                BarSeries("CA HT", "serie-1", [month["ht"] for month in months]),
                BarSeries("Revenu net", "serie-3", [month["net"] for month in months]),
            ],
            infos=[f"{month['jours']:g} j facturés".replace(".", ",") for month in months],
            forecast_from=forecast_from,
        )
    ]
    if all("epargne" in month for month in months):
        row.append(
            LineBlock(
                title="Épargne en fin de mois",
                subtitle="En euros",
                unit="€",
                points=[[label, month["epargne"]] for label, month in zip(short_months, months)],
                forecast_from=forecast_from,
            )
        )
    days = BarsBlock(
        title="Jours facturés par mois",
        subtitle="En jours",
        unit="j",
        categories=short_months,
        series=[BarSeries("Jours", "serie-1", [month["jours"] for month in months])],
        forecast_from=forecast_from,
    )
    return [TwoColumnBlock(blocks=row), *([days] if any(month["jours"] for month in months) else [])]


def _reference_blocks(data: dict[str, Any]) -> list[Any]:
    """The figures at a glance, the declarations and the way to the Sheet, each when there is one."""
    settings = CONFIG["freelance"]
    blocks: list[Any] = [KpiBlock(items=data["kpis"])] if data["kpis"] else []
    if data["trimestres"]:
        blocks.append(
            TableBlock(
                title="Déclarations trimestrielles",
                columns=[
                    TableColumn("Trimestre"),
                    TableColumn("CA déclaré", numeric=True),
                    TableColumn("URSSAF", numeric=True),
                    TableColumn("TVA", numeric=True),
                    TableColumn("Prélèvement URSSAF"),
                    TableColumn("Prélèvement impôt"),
                ],
                rows=data["trimestres"],
            )
        )
    if settings.get("lien"):
        link = LinkItem(
            title=f"Ouvrir « {settings['titre']} »",
            summary=data.get("note"),
            source=f"Google Sheets, onglet {settings['onglet']}",
            url=settings["lien"],
        )
        blocks.append(LinksBlock(items=[link]))
    return blocks


def theme_freelance() -> dict[str, Any] | None:
    """Build the Freelance activity theme from the Google Sheet read in jour.json (with cached fallback), or from the
    months typed in the settings."""
    data = _load_freelance_data()
    if not data and not CONFIG["freelance"].get("spreadsheet_id"):
        return None
    if not data:
        return Theme(id="freelance", title=TITLES["freelance"]).to_dict()

    months = data["mois"]
    forecast_index = data.get("previsionnel_depuis") or len(months)
    short_months = [MONTH_ABBREVS.get(month["mois"], month["mois"]) for month in months]
    done, upcoming = months[:forecast_index], months[forecast_index:]
    ht_done, ht_total = sum(month["ht"] for month in done), sum(month["ht"] for month in months)
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    due_dates = _build_due_dates(data.get("echeances", []), today)

    headline = f"{ht_done / ht_total * PERCENT:.0f} % du chiffre annuel facturé" + (
        f", {due_dates[0].amount_text} à sortir dans {due_dates[0].days} jours" if due_dates else ""
    )
    blocks: list[Any] = [
        AnalysisBlock(
            eyebrow="Lecture de l'activité",
            title=headline,
            points=_build_freelance_points(months, done, upcoming, forecast_index, due_dates),
        ),
        _build_freelance_overview_row(months, done),
    ]
    if due_dates:
        blocks.append(DeadlinesBlock(title="Prochains prélèvements", horizon=DEADLINES_HORIZON_DAYS, items=due_dates))

    blocks += [*_activity_chart_blocks(data, short_months), *_reference_blocks(data)]
    return Theme(id="freelance", title=TITLES["freelance"], summary=None, blocks=blocks).to_dict()


def _build_mission_kpis(
    offers: list[dict[str, Any]],
    full_remote: list[dict[str, Any]],
    nearby: list[dict[str, Any]],
    total_read: int,
    current_rate: int | None,
) -> list[KpiItem]:
    """Build KPI cards summarizing Free-Work offers."""
    bounds = [val for offer in offers for val in (offer.get("tjm_min"), offer.get("tjm_max")) if val]
    rate_txt = (
        f"{min(bounds)} à {max(bounds)} €/j"
        if len(bounds) >= 2 and min(bounds) != max(bounds)
        else f"{bounds[0]} €/j"
        if bounds
        else "non précisé"
    )
    return [
        KpiItem(
            label="Offres retenues",
            value=str(len(offers)),
            note=f"sur {total_read} offres freelance de moins de 30 jours (Free-Work)",
        ),
        KpiItem(
            label="100 % télétravail",
            value=str(len(full_remote)),
            note=f"et {len(nearby)} à {owner().city} ou autour",
        ),
        KpiItem(
            label="TJM relevé",
            value=rate_txt,
            note=f"ton TJM actuel : {current_rate} €" if current_rate else "sur les offres retenues",
        ),
    ]


def _no_offer_point(total_read: int) -> AnalysisPoint:
    """Reading point shown when no Free-Work offer is remote or near the owner's city."""
    return AnalysisPoint(
        tone="info",
        title="Rien de recevable.",
        text=(
            f"Aucune des {total_read} offres freelance de moins de 30 jours "
            f"n'est en 100 % télétravail ni autour de {owner().city}."
        ),
    )


def _top_offer_point(top: dict[str, Any], lfp: Any) -> AnalysisPoint:
    """Reading point of the first offer to look at."""
    published_label = lfp.short_date(datetime.date.fromisoformat(top["publie_le"]))
    return AnalysisPoint(
        tone="bon",
        title="À regarder en premier.",
        brand="Free-Work",
        value=top["tjm"] if "€" in top["tjm"] else None,
        subtitle=f"{top['titre']}, {top['entreprise']}",
        text=(
            f"{top['titre']} ({top['entreprise']}), {top['teletravail']}, {top['tjm']}, publiée le {published_label}."
        ),
    )


def _higher_rate_point(
    offers: list[dict[str, Any]], higher: list[dict[str, Any]], current_rate: int | None
) -> AnalysisPoint:
    """Reading point counting the offers that pay more than the current daily rate (TJM)."""
    max_rate = max(offer["tjm_max"] for offer in higher)
    plural_s = "s" if len(higher) > 1 else ""
    verb_end = "nt" if len(higher) > 1 else ""
    return AnalysisPoint(
        tone="info",
        title="TJM.",
        value=f"{max_rate} €/j",
        subtitle=f"au mieux, {len(higher)} offre{plural_s} sur {len(offers)} au-dessus de tes {current_rate} €/j",
        text=(
            f"{len(higher)} offre{plural_s} sur {len(offers)} paie{verb_end} plus que tes "
            f"{current_rate} €/j (jusqu'à {max_rate} €)."
        ),
    )


def _build_mission_reading(
    offers: list[dict[str, Any]],
    full_remote: list[dict[str, Any]],
    nearby: list[dict[str, Any]],
    total_read: int,
    current_rate: int | None,
    lfp: Any,
) -> tuple[str, list[AnalysisPoint]]:
    """Build the editorial headline and analysis points for Free-Work offers."""
    if not offers:
        return "Rien de recevable sur 30 jours", [_no_offer_point(total_read)]

    points = [_top_offer_point(offers[0], lfp)]
    higher = [offer for offer in offers if offer.get("tjm_max") and current_rate and offer["tjm_max"] > current_rate]
    if higher:
        points.append(_higher_rate_point(offers, higher, current_rate))
    if not nearby:
        points.append(
            AnalysisPoint(
                tone="info",
                title=f"{owner().city}.",
                text=f"Aucune mission freelance à {owner().city} publiée ces 30 derniers jours.",
            )
        )
    plural_missions = "s" if len(offers) > 1 else ""
    title = f"{len(offers)} mission{plural_missions} à regarder, dont {len(full_remote)} en 100 % télétravail"
    return title, points


def missions_direct(theme: dict[str, Any]) -> None:
    """Populate the Missions theme directly from missions.json (Free-Work API collector)."""
    from build.health.sports_logos import _ligue1_data

    try:
        payload = json.loads(store_path("missions.json", root=ROOT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return  # no collector pass yet: the Missions tab simply stays empty
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "freelance", "missions.json", "Missions Free-Work", error)
        return
    age_seconds = (
        datetime.datetime.now() - datetime.datetime.fromisoformat(payload.get("releve_a", "2000-01-01T00:00"))
    ).total_seconds()
    if age_seconds > MISSIONS_MAX_AGE_HOURS * SECONDS_PER_HOUR:
        return

    lfp = _ligue1_data()
    offers = payload.get("offres", [])
    current_rate = CONFIG.get("missions", {}).get("tjm_actuel")
    full_remote = [offer for offer in offers if offer["teletravail"] == "100 % télétravail"]
    nearby = [offer for offer in offers if owner().lives_near(offer["lieu"])]
    total_read = payload.get("lues", 0)

    items = [
        LinkItem(
            title=offer["titre"],
            summary=offer["entreprise"],
            bullets=[offer["lieu"], offer["teletravail"], offer["tjm"], offer["duree"]],
            source="Free-Work",
            date=lfp.short_date(datetime.date.fromisoformat(offer["publie_le"])) if offer.get("publie_le") else "",
            url=offer["lien"],
            logo=offer.get("logo"),
        )
        for offer in offers
    ]
    title, points = _build_mission_reading(offers, full_remote, nearby, total_read, current_rate, lfp)
    blocks = [
        AnalysisBlock(eyebrow="Lecture des missions", title=title, points=points),
        KpiBlock(items=_build_mission_kpis(offers, full_remote, nearby, total_read, current_rate)),
        LinksBlock(
            style="offres",
            title="Offres repérées",
            items=items,
            empty_text="Aucune offre retenue.",
            note="Free-Work, offres freelance de moins de 30 jours pour "
            + ", ".join(payload.get("mots_cles", []))
            + f" : 100 % télétravail d'abord, puis {owner().surroundings}. Relevé sans IA à "
            + date_fr(payload["releve_a"][ISO_TIME_HHMM])
            + ".",
        ),
    ]
    theme["blocs"] = serialize(blocks)
    theme["resume"] = title + "."


def merge_missions_into_freelance(brief: dict[str, Any]) -> None:
    """Merge the Missions theme as a sub-section of the Freelance tab (including archived briefs)."""
    themes = brief.get("themes", [])
    missions = next((theme for theme in themes if theme["id"] == "missions"), None)
    freelance = next((theme for theme in themes if theme["id"] == "freelance"), None)
    if not missions or not freelance:
        return
    themes.remove(missions)
    for part, blocks in (("activite", freelance["blocs"]), ("missions", missions["blocs"])):
        for block in blocks:
            for item in [block] + block.get("blocs", []):
                item["partie"] = part
    if freelance["blocs"] and missions["blocs"]:
        freelance["parties"] = [{"id": "activite", "titre": "Activité"}, {"id": "missions", "titre": "Missions"}]
    freelance["blocs"] += missions["blocs"]
