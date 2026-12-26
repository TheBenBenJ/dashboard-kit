"""Loans, car financing section, and wealth/patrimoine builders.

This module keeps what reads the configuration, the day and the stores (the tests patch `CONFIG`, `DAY_DATA`,
`WEB_DATA`, `store_path` and `date_fr` here) and assembles the pure pieces of `build/wealth/formatting.py`,
`car_loan.py`, `mortgage.py` and `overview.py`; it re-exports `build_amortization_schedule`.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from build.budget.portfolio import portfolio_worth
from build.context import CONFIG, DAY_DATA, INCIDENTS, TITLES, WEB_DATA, date_fr
from build.formatters import MONTH_NAMES, MONTHS_PER_YEAR, PERCENT
from build.store_incidents import report_store_failure
from build.wealth.car_contract import CarContract, read_car_contract
from build.wealth.car_loan import (
    _car_analysis_points,
    _car_change_table,
    _car_charts_block,
    _car_contacts_table,
    _car_contract_table,
    _car_documents_block,
    _car_insurance_table,
    _car_kpi_block,
    _car_loan_state,
    _car_milestones,
    _car_remaining_schedule_table,
    _CarLoanState,
)
from build.wealth.formatting import (
    _entry_date,
    _eur,
    _fmt_k,
    _fr1,
    _short_date,
    _tag_section,
)
from build.wealth.mortgage import (
    _loan_area_blocks,
    _loan_kpi_block,
    _loan_lines_table,
    _LoanTimeline,
    _mortgage_context,
    _mortgage_schedule_block,
    _mortgage_step_point,
    _MortgageReadingContext,
    _yearly_bars_block,
    _yearly_buckets,
    build_amortization_schedule,
)
from build.wealth.overview import (
    _buffer_point,
    _emergency_fund_block,
    _wealth_charts_block,
    _wealth_kpi_block,
    _WealthReadingContext,
)
from build.wealth.records import LoansTold, OtherDebt, loans_with_records, other_debts, wealth_with_records
from build.wealth.settings import loan_settings, wealth_settings
from core.followed_car import followed_car
from core.given_records import WEALTH, part_setting, records_of
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    MilestonesBlock,
    NoteBlock,
    TableBlock,
    TableColumn,
    Theme,
)
from core.owner import owner
from core.paths import store_path

STATEMENT_TOLERANCE_EUR = 0.02
MAX_READING_POINTS = 4
# Read by `src/js/blocks/01l-wealth.js` to net the car of its loan.
CAR_CREDIT_LABEL = "Crédit de la voiture"


def _told_loans() -> LoansTold:
    """The loans of the settings, corrected by the records of the program around this one."""
    return loans_with_records(CONFIG.get("emprunt"), records_of(WEALTH, "loan"))


def _car_reference_tables(
    contract: dict[str, Any],
    plan_count: int,
    next_due: dict[str, Any],
    remaining: list[dict[str, Any]],
    texts: CarContract,
) -> list[TableBlock]:
    """Reference tables shown under the car loan charts, in display order."""
    return [
        _car_contract_table(contract, plan_count, texts),
        _car_insurance_table(contract, texts),
        _car_change_table(next_due, texts),
        _car_contacts_table(texts),
        _car_remaining_schedule_table(remaining),
    ]


def _current_car_loan() -> _CarLoanState | None:
    """Car loan position at the brief date from emprunt-voiture.json (out of git); None if missing or unreadable."""
    try:
        data = json.loads(store_path("emprunt-voiture.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "voiture", "emprunt-voiture.json", "Financement de la voiture", error)
        return None
    return _car_loan_state(data, datetime.date.fromisoformat(DAY_DATA["date"]))


def build_car_loan_section() -> list[dict[str, Any]]:
    """Build the car financing section; [] without a car loan file."""
    state = _current_car_loan()
    if state is None:
        return []
    contract, plan, remaining, today = state.contract, state.plan, state.remaining, state.today
    if not remaining:
        return [
            AnalysisBlock(
                eyebrow="Emprunt voiture",
                title="Crédit de la voiture soldé.",
                part="voiture",
            ).to_dict()
        ]

    balloon = plan[-1]
    balloon_date, next_due = _entry_date(balloon), remaining[0]
    months_to_balloon = max(1, (balloon_date.year - today.year) * MONTHS_PER_YEAR + balloon_date.month - today.month)
    regular_count = len(remaining) - 1
    texts = read_car_contract()

    blocks: list[Any] = [
        AnalysisBlock(
            eyebrow="Lecture du crédit voiture",
            title=(
                f"{_eur(state.balance, 0)} restant dû, dont {_eur(balloon['hors'], 0)} à sortir en "
                f"{MONTH_NAMES[balloon_date.month - 1]} {balloon_date.year}"
            ),
            points=_car_analysis_points(state, months_to_balloon, texts),
        ),
        _car_kpi_block(state, next_due, balloon),
        MilestonesBlock(
            title="À prévoir",
            items=_car_milestones(state, months_to_balloon, texts),
        ),
        _car_charts_block(state, next_due, regular_count, texts),
        *_car_reference_tables(contract, len(plan), next_due, remaining, texts),
        *([_car_documents_block(texts)] if texts.files else []),
        *(
            [NoteBlock(text=texts.schedule_note.replace("{last}", _short_date(balloon_date)))]
            if texts.schedule_note
            else []
        ),
    ]
    return _tag_section(blocks, "voiture")


def _mortgage_statement_point(ctx: _MortgageReadingContext) -> AnalysisPoint | None:
    """Reading point comparing the model with the bank statement, when one is configured."""
    statement = ctx.cfg.get("releve")
    if not statement:
        return None
    kr = statement["echeances"]
    diffs = [abs(s["echeances"][kr - 1]["fin"] - statement["restant"][i]) for i, s in enumerate(ctx.schedules)]
    return AnalysisPoint(
        tone="bon" if max(diffs) < STATEMENT_TOLERANCE_EUR else "mauvais",
        title="Contrôle.",
        text=(
            f"Relevé {statement.get('source', 'banque')} du {date_fr(statement['date'])} "
            f"après {kr} échéances : "
            + (
                "modèle juste au centime sur les trois lignes."
                if max(diffs) < STATEMENT_TOLERANCE_EUR
                else "écart de " + _eur(round(max(diffs), 2)) + " avec le modèle, à vérifier."
            )
        ),
    )


def _interest_point(ctx: _MortgageReadingContext) -> AnalysisPoint | None:
    """What the loan has cost so far; None for a loan without interest."""
    if not ctx.total_interest:
        return None
    share = ctx.paid_interest / ctx.total_interest * PERCENT
    return AnalysisPoint(
        tone="info",
        title="Intérêts.",
        value=f"{share:.0f} %",
        subtitle=f"payés : {_eur(ctx.paid_interest, 0)} sur {_eur(ctx.total_interest, 0)}",
        text=f"{_eur(ctx.paid_interest)} déjà payés sur {_eur(ctx.total_interest)} au total, soit {share:.0f} %.",
    )


def _mortgage_analysis_points(ctx: _MortgageReadingContext) -> list[AnalysisPoint]:
    """Editorial reading points of the home loan, capped at MAX_READING_POINTS."""
    repaid = ctx.cfg["operation"]["total"] - ctx.remaining_cap
    points = [
        AnalysisPoint(
            tone="info",
            title="Où tu en es.",
            value=f"{ctx.paid_count} / {ctx.total_months}",
            subtitle=f"échéances payées, {_eur(round(repaid), 0)} de capital remboursé",
            text=(
                f"{ctx.paid_count} échéances payées sur {ctx.total_months}, {_eur(round(repaid, 2))} "
                f"de capital remboursé, {_eur(ctx.remaining_cap)} restant dû. "
                f"Dernière échéance en {ctx.end_label}."
            ),
        )
    ]
    if ctx.next_row and ctx.next_date:
        next_label = ctx.month_label(ctx.paid_count + 1)
        points.append(
            AnalysisPoint(
                tone="info",
                title="Prochaine échéance.",
                brand=owner().banks.lender_brand,
                value=_eur(ctx.next_row["mensualite"]),
                subtitle=f"le {ctx.next_date.day} {next_label}, dont {_eur(ctx.next_row['interets'])} d'intérêts",
                text=(
                    f"Le {ctx.next_date.day} {next_label} : {_eur(ctx.next_row['mensualite'])}, "
                    f"dont {_eur(ctx.next_row['capital'])} de capital et {_eur(ctx.next_row['interets'])} d'intérêts."
                ),
            )
        )
    last = (_interest_point(ctx), _mortgage_step_point(ctx), _mortgage_statement_point(ctx))
    points.extend(point for point in last if point)
    return points[:MAX_READING_POINTS]


def _loan_file_table(cfg: dict[str, Any]) -> TableBlock | None:
    """The contract sheet ("Le dossier") with lender/insurer logos looked up from the budget."""
    file_rows = cfg.get("fiche")
    if not file_rows:
        return None
    orgs = {p["libelle"]: p.get("organisme") for p in CONFIG["finances"].get("budget", {}).get("postes") or []}
    return TableBlock(
        title="Le dossier",
        columns=[TableColumn("Élément"), TableColumn("Détail")],
        rows=file_rows,
        brands=[row[1] if row[0] == "Banque" else orgs.get(row[0]) for row in file_rows],
    )


def _home_loan_blocks(ctx: _MortgageReadingContext, timeline: _LoanTimeline) -> list[Any]:
    """All blocks of the "Maison" sub-section, in display order."""
    cfg = ctx.cfg
    by_year = _yearly_buckets(ctx.consolidated, timeline)
    area_blocks = _loan_area_blocks(ctx, timeline)
    blocks: list[Any] = [
        AnalysisBlock(
            eyebrow="Lecture de l'emprunt",
            title=(
                f"{_eur(ctx.remaining_cap, 0)} restant dû, {ctx.total_months - ctx.paid_count} échéances "
                f"jusqu'en {ctx.end_label}"
            ),
            points=_mortgage_analysis_points(ctx),
        ),
        _loan_kpi_block(ctx, timeline),
        *area_blocks,
        _yearly_bars_block(by_year),
        _loan_lines_table(ctx, timeline),
        _mortgage_schedule_block(ctx),
    ]
    file_table = _loan_file_table(cfg)
    if file_table:
        blocks.append(file_table)
    blocks.append(
        NoteBlock(
            text=(
                "Calcul mois par mois au centime depuis les conditions du contrat, "
                f"échéances comptées payées à partir du {cfg.get('jour_echeance', 1)} du mois. "
                "Un remboursement anticipé ou une modulation doit être reporté dans la configuration pour rester juste."
            )
        )
    )
    return blocks


def build_loan_theme() -> dict[str, Any] | None:
    """Build mortgage and car loan theme (later merged as sub-sections of Patrimoine)."""
    cfg = loan_settings(_told_loans().settings)
    if cfg is None:
        return None
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    start_year, start_month = map(int, cfg["debut"].split("-"))
    timeline = _LoanTimeline(start_year, start_month)
    ctx = _mortgage_context(cfg, today, timeline)

    home_blocks = _tag_section(_home_loan_blocks(ctx, timeline), "maison")
    car_blocks = build_car_loan_section()
    parts: list[dict[str, Any]] | None = (
        [
            {"id": "maison", "titre": "Maison"},
            {"id": "voiture", "titre": "Voiture", "resume": car_blocks[0].get("titre")},
        ]
        if car_blocks
        else None
    )
    return Theme(
        id="emprunt",
        title=TITLES.get("emprunt", "Emprunt"),
        summary=(
            f"{ctx.paid_count} échéances sur {ctx.total_months}, {_eur(ctx.remaining_cap, 0)} restant dû, "
            f"fin en {ctx.end_label}."
        ),
        blocks=home_blocks + car_blocks,
        parts=parts,
    ).to_dict()


def remaining_mortgage_principal() -> float | None:
    """Return total remaining mortgage principal at the brief date, or None if unconfigured."""
    cfg = loan_settings(_told_loans().settings)
    if cfg is None:
        return None
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    y0, m0 = map(int, cfg["debut"].split("-"))
    paid_count = (
        (today.year - y0) * MONTHS_PER_YEAR
        + (today.month - m0)
        + 1
        - (1 if today.day < cfg.get("jour_echeance", 1) else 0)
    )
    total = 0.0
    for loan in cfg["prets"]:
        schedule = build_amortization_schedule(loan)["echeances"]
        idx = max(0, min(len(schedule), paid_count))
        total += schedule[idx - 1]["fin"] if idx else loan["capital"]
    return round(total, 2)


def _net_worth_point(ctx: _WealthReadingContext) -> AnalysisPoint:
    """What the person owns once the debts are paid, and where that stands at their age."""
    net, financial = _eur(ctx.net_worth, 0), _eur(ctx.financial_net, 0)
    if ctx.usage_goods_net:
        without = f"sans {ctx.goods_label}"
        credit = " moins son crédit" if ctx.car_debt else ""
        text = f"{net} en comptant {ctx.goods_label}{credit}, {financial} sans"
    else:
        without, text = "dettes déduites", f"{net}, dettes déduites"
    if ctx.ben and ctx.median_ratio is not None:
        low, high = ctx.ben["patrimoine_moyen"]
        without = f"{without}, {ctx.position} des {ctx.ben['tranche']}"
        average = _eur(low, 0) if low == high else f"{_eur(low, 0)} à {_eur(high, 0)}"
        text += (
            f" : {_fr1(ctx.median_ratio)} fois la médiane des {ctx.ben['tranche']} "
            f"({_eur(ctx.ben['patrimoine_median'], 0)}) et {ctx.position} ({average})"
        )
    return AnalysisPoint(
        tone="bon", title="Patrimoine net.", value=financial, subtitle=without, detail=True, text=text + "."
    )


def _estimate_origin(home: dict[str, Any]) -> str:
    """« MeilleursAgents, 15 octobre 2026, fiabilité bonne »: who estimated the home, when, how surely."""
    parts = [
        home.get("source"),
        date_fr(home["date"]) if home.get("date") else None,
        f"fiabilité {home['fiabilite']}" if home.get("fiabilite") else None,
    ]
    return ", ".join(part for part in parts if part)


def _home_point(ctx: _WealthReadingContext, home: dict[str, Any]) -> AnalysisPoint:
    """The home, net of what is left to repay."""
    origin = _estimate_origin(home)
    estimate, net = _eur(home["valeur"], 0), _eur(ctx.real_estate_net, 0)
    spread = (
        f", entre {_eur(ctx.real_estate_net_low, 0)} et {_eur(ctx.real_estate_net_high, 0)} selon la fourchette"
        if home.get("fourchette")
        else ""
    )
    return AnalysisPoint(
        tone="info",
        title="Immobilier.",
        value=net,
        subtitle=f"net : {estimate} estimés moins {_eur(ctx.debt, 0)} restant dû",
        brand=home.get("source"),
        detail=True,
        text=f"Estimé {estimate}{f' ({origin})' if origin else ''} moins {_eur(ctx.debt, 0)} restant dû : "
        f"{net} net{spread}. Ce chiffre monte à chaque échéance.",
    )


def _investments_point(ctx: _WealthReadingContext) -> AnalysisPoint:
    """The part that is invested, and how small it is beside a home when it is."""
    share = f"{ctx.share_of(ctx.investments):.0f} % du patrimoine"
    lever = (
        " : la part investie reste faible face à l'immobilier, c'est le levier de croissance des prochaines années"
        if ctx.investments < ctx.real_estate_net
        else ""
    )
    return AnalysisPoint(
        tone="info",
        title="Placements.",
        brand=ctx.investments_brand,
        value=_eur(ctx.investments, 0),
        subtitle=f"{share}, en bourse et crypto",
        detail=True,
        text=f"{_eur(ctx.investments, 0)} en bourse et crypto, soit {share}{lever}.",
    )


def _wealth_analysis_points(ctx: _WealthReadingContext) -> list[AnalysisPoint]:
    """Editorial reading points of the wealth tab, one per part somebody filled."""
    return [
        _net_worth_point(ctx),
        *([_home_point(ctx, ctx.real_estate)] if ctx.real_estate else []),
        *([_buffer_point(ctx)] if ctx.savings else []),
        *([_investments_point(ctx)] if ctx.investments else []),
    ]


def _mortgage_lender() -> str:
    """Name of the mortgage bank from config.emprunt.fiche, defaulting to the owner's lender."""
    for row in CONFIG.get("emprunt", {}).get("fiche") or []:
        if isinstance(row, list) and len(row) > 1 and row[0] == "Banque" and row[1]:
            return str(row[1])
    return owner().banks.lender


def _bank_savings_accounts() -> list[dict[str, Any]]:
    """The savings accounts of the last day the bank told, [] when it told nothing."""
    try:
        data = json.loads(store_path("banque-soldes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    days_map = data.get("jours") if isinstance(data, dict) else None
    if not isinstance(days_map, dict) or not days_map:
        return []
    latest = days_map[max(days_map)]
    accounts = latest if isinstance(latest, list) else []
    return [acct for acct in accounts if isinstance(acct, dict) and acct.get("genre") == "epargne"]


def _savings_bank(cfg: dict[str, Any]) -> str | None:
    """Bank holding the savings/cash buffer: configured explicitly, or largest `epargne` account of the bank."""
    configured = cfg.get("epargne", {}).get("banque")
    if configured:
        return str(configured)
    named = [acct for acct in _bank_savings_accounts() if acct.get("banque")]
    return str(max(named, key=lambda acct: float(acct.get("solde") or 0))["banque"]) if named else None


def _investments_worth(cfg: dict[str, Any]) -> int:
    """The portfolio at its last prices, the amount of the Investissement tab; the typed amount without a held line."""
    worth = portfolio_worth(WEB_DATA.get("cours") or [], CONFIG["finances"])
    typed = cfg["placements"]
    return round(typed["valeur"] if worth is None else worth + typed.get("hors_cours", 0))


def _benchmark_position(net_worth: float, average: list[float]) -> str:
    """Where the net worth stands beside the average, a range."""
    low, high = average
    if low <= net_worth <= high:
        return "dans la moyenne"
    return "au-dessus de la moyenne" if net_worth > high else "sous la moyenne"


def _goods_label(items: list[dict[str, Any]], has_car_loan: bool) -> str:
    """« la voiture » when the goods in use are the car, « tes biens d'usage » otherwise."""
    car = followed_car(CONFIG).model.lower()
    is_car = has_car_loan or all(car in item["nom"].lower() for item in items)
    return "la voiture" if is_car else "tes biens d'usage"


def _wealth_context(cfg: dict[str, Any]) -> _WealthReadingContext:
    """Compute net worth, liquidity buffer and benchmark position from the wealth settings (`wealth_settings`)."""
    home, ben = cfg["immobilier"], cfg["benchmark"]
    debt = (remaining_mortgage_principal() or 0) if home else 0
    worth = home["valeur"] if home else 0
    low, high = (home or {}).get("fourchette") or (worth, worth)
    savings, investments = cfg["epargne"]["valeur"], _investments_worth(cfg)
    car_loan = _current_car_loan()
    car_debt = round(car_loan.balance) if car_loan else 0
    usage_goods_net = sum(item["valeur"] for item in cfg["biens_usage"]) - car_debt
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    known = (car_loan.contract["capital"],) if car_loan else ()
    debts = other_debts(_told_loans().others, known, today)
    net_worth = round(worth - debt) + savings + investments + usage_goods_net - sum(round(item.left) for item in debts)
    budget_items = CONFIG["finances"].get("budget", {}).get("postes", [])
    charges = sum(item["montant"] for item in budget_items) if isinstance(budget_items, list) else None
    return _WealthReadingContext(
        real_estate=home,
        ben=ben,
        debt=debt,
        real_estate_net=round(worth - debt),
        real_estate_net_low=round(low - debt),
        real_estate_net_high=round(high - debt),
        savings=savings,
        investments=investments,
        net_worth=net_worth,
        financial_net=net_worth - usage_goods_net,
        charges=charges,
        months_buffer=round(savings / charges, 1) if charges else None,
        median_ratio=net_worth / ben["patrimoine_median"] if ben else None,
        position=_benchmark_position(net_worth, ben["patrimoine_moyen"]) if ben else "",
        usage_goods_net=usage_goods_net,
        car_debt=car_debt,
        other_debts=debts,
        savings_brand=_savings_bank(cfg),
        investments_brand=str(cfg["placements"].get("banque") or owner().banks.investments),
        is_freelance="freelance" in owner().job,
        goods_label=_goods_label(cfg["biens_usage"], bool(car_loan)),
    )


def _usage_goods_rows(ctx: _WealthReadingContext, items: list[dict[str, Any]]) -> list[tuple[list[str], str | None]]:
    """Rows of the goods in use with their brand; the car loan follows the first one, the car it pays for."""
    rows: list[tuple[list[str], str | None]] = [
        (
            [item["nom"], _eur(item["valeur"], 0), "bien d'usage, non liquide, qui se déprécie"],
            item.get("marque") or item["nom"],
        )
        for item in items
    ]
    if ctx.car_debt:
        credit = [CAR_CREDIT_LABEL, "\u2212 " + _eur(ctx.car_debt, 0), "Plan de financement, à la date du jour"]
        rows.insert(1, (credit, None))
    return rows


def _debt_row(debt: OtherDebt) -> tuple[list[str], str | None]:
    """A loan beside the home one: a negative amount, which the page tells from what is owned."""
    until = f"jusqu'en {MONTH_NAMES[debt.last_day.month - 1]} {debt.last_day.year}" if debt.last_day else ""
    source = "Reste à rembourser" + (f", {until}" if until else "")
    return [debt.name, "\u2212 " + _eur(debt.left, 0), source], debt.lender or None


def _home_rows(ctx: _WealthReadingContext, home: dict[str, Any]) -> list[tuple[list[str], str | None]]:
    """The home, its loan, and the difference: three rows the page reads by their order."""
    loan = loan_settings(_told_loans().settings)
    lines = len(loan["prets"]) if loan else 0
    facts = [
        " ".join(part for part in (home.get("source"), date_fr(home["date"]) if home.get("date") else None) if part),
        f"{home['surface_m2']} m²" if home.get("surface_m2") else "",
        f"{_eur(home['prix_m2'], 0)}/m²" if home.get("prix_m2") else "",
        f"fiabilité {home['fiabilite']}" if home.get("fiabilite") else "",
    ]
    spread = f"fourchette {_eur(ctx.real_estate_net_low, 0)} à {_eur(ctx.real_estate_net_high, 0)}"
    return [
        (
            [home["libelle"], _eur(home["valeur"], 0), ", ".join(fact for fact in facts if fact) or "Ton estimation"],
            home.get("source"),
        ),
        (
            [
                "Capital restant dû" + (f" ({lines} lignes)" if lines > 1 else ""),
                "\u2212 " + _eur(ctx.debt, 0),
                "Modèle d'emprunt, à la date du jour",
            ],
            _mortgage_lender(),
        ),
        (
            ["Immobilier net", _eur(ctx.real_estate_net, 0), spread if home.get("fourchette") else "Dettes déduites"],
            None,
        ),
    ]


def _wealth_detail_table(ctx: _WealthReadingContext, cfg: dict[str, Any]) -> TableBlock:
    """Table of assets, debt and net worth with their sources."""
    note = f"{_eur(ctx.financial_net, 0)} hors biens d'usage" if ctx.usage_goods_net else "Dettes déduites"
    entries: list[tuple[list[str], str | None]] = _home_rows(ctx, ctx.real_estate) if ctx.real_estate else []
    if ctx.savings:
        row = ["Épargne et trésorerie", _eur(ctx.savings, 0), cfg["epargne"]["libelle"]]
        entries.append((row, ctx.savings_brand))
    if ctx.investments:
        row = ["Placements financiers", _eur(ctx.investments, 0), cfg["placements"]["libelle"]]
        entries.append((row, ctx.investments_brand))
    entries += _usage_goods_rows(ctx, cfg["biens_usage"]) + [_debt_row(debt) for debt in ctx.other_debts]
    entries.append((["Patrimoine net total", _eur(ctx.net_worth, 0), note], None))
    return TableBlock(
        title="Détail des actifs et de la dette",
        columns=[TableColumn("Poste"), TableColumn("Valeur", numeric=True), TableColumn("Source")],
        rows=[row for row, _ in entries],
        brands=[brand for _, brand in entries],
    )


def _wealth_note(ctx: _WealthReadingContext) -> NoteBlock:
    """How the figures are made, and which ones wait for a new value."""
    home = ctx.real_estate
    estimate = "Estimation immobilière à rafraîchir de temps en temps"
    return NoteBlock(
        text=(
            "Patrimoine net = actifs − dettes. "
            + (f"{ctx.ben['source']}. " if ctx.ben and ctx.ben.get("source") else "")
            + (f"{estimate}{' sur ' + home['source'] if home.get('source') else ''} ; " if home else "")
            + ("" if home else "Ton logement n'est pas compté tant que sa valeur n'est pas donnée ; ")
            + "placements au dernier cours connu ; "
            "épargne et véhicule sont des constantes à mettre à jour dans la configuration."
        )
    )


def build_wealth_theme() -> dict[str, Any] | None:
    """Build the Patrimoine tab: assets, liabilities, net worth, and age-bracket benchmarks; None with nothing told."""
    savings = round(sum(float(acct.get("solde") or 0) for acct in _bank_savings_accounts()))
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    typed = wealth_with_records(CONFIG.get("patrimoine"), records_of(WEALTH))
    if born := part_setting(WEALTH, "born"):
        typed = {"naissance": int(born), **(typed or {})}
    cfg = wealth_settings(typed, savings, today.year)
    ctx = _wealth_context(cfg)
    if not (ctx.real_estate or ctx.savings or ctx.investments or cfg["biens_usage"] or ctx.other_debts):
        return None
    headline = f"{_fmt_k(ctx.net_worth)} de patrimoine net"
    if ctx.ben and ctx.median_ratio is not None:
        headline += f", {_fr1(ctx.median_ratio)} fois la médiane des {ctx.ben['tranche']}"
    fund = _emergency_fund_block(ctx)
    blocks = [
        AnalysisBlock(
            eyebrow="Lecture du patrimoine",
            title=headline,
            points=_wealth_analysis_points(ctx),
        ),
        _wealth_kpi_block(ctx, cfg),
        _wealth_charts_block(ctx),
        *([fund] if fund else []),
        _wealth_detail_table(ctx, cfg),
        _wealth_note(ctx),
    ]
    return Theme(
        id="patrimoine",
        title=TITLES.get("patrimoine", "Patrimoine"),
        summary=f"{headline}.",
        blocks=blocks,
    ).to_dict()


def merge_loans_into_wealth(brief: dict[str, Any]) -> None:
    """Merge the Emprunt theme into Patrimoine as two sub-sections (home loan + car loan)."""
    themes = brief.get("themes", [])
    loan_theme = next((theme for theme in themes if theme["id"] == "emprunt"), None)
    wealth_theme = next((theme for theme in themes if theme["id"] == "patrimoine"), None)
    if not loan_theme or not wealth_theme:
        return
    themes.remove(loan_theme)
    for part, blocks in (("bilan", wealth_theme["blocs"]), ("maison", loan_theme["blocs"])):
        for block in blocks:
            for item in [block] + block.get("blocs", []):
                item.setdefault("partie", part)
    part_names = {"maison": "Emprunt maison", "voiture": "Emprunt voiture"}
    wealth_theme["parties"] = [{"id": "bilan", "titre": "Bilan", "resume": wealth_theme.get("resume")}] + [
        {**part, "titre": part_names[part["id"]], "resume": part.get("resume") or loan_theme.get("resume")}
        for part in loan_theme.get("parties") or [{"id": "maison"}]
    ]
    wealth_theme["blocs"] += loan_theme["blocs"]
    figure = (brief.get("journee") or {}).get("chiffre") or {}
    if figure.get("theme") == "emprunt":
        figure["theme"] = "patrimoine"
