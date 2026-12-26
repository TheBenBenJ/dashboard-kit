"""Pure pieces of the car financing section: reading points, milestones, tables, KPIs, charts, documents.

`build_car_loan_section` in `build/wealth/__init__.py` reads the contract store and the configuration (which the tests
patch there) and assembles these pieces.
"""

from __future__ import annotations

import datetime
import urllib.parse
from dataclasses import dataclass
from typing import Any

from build.wealth.car_contract import CarContract
from build.wealth.formatting import _entry_date, _eur, _full_date, _short_date
from core.models import (
    AnalysisPoint,
    AreaBlock,
    AreaMarker,
    BarSeries,
    BreakdownBlock,
    ChartSegment,
    KpiBlock,
    KpiItem,
    LinkItem,
    LinksBlock,
    MilestoneItem,
    TableBlock,
    TableColumn,
    TwoColumnBlock,
)

CONTRACT_SECOND_TITLE_ROW = 8  # row index of the second title in the contract table
EMPTY_BRAND_SLOTS = 7  # blank brand cells between the lender and the vehicle in the contract table
CAR_CT_AGE_YEARS = 4


def _car_analysis_points(state: _CarLoanState, months_to_balloon: int, texts: CarContract) -> list[AnalysisPoint]:
    """Reading points of the car loan: the last payment, where it stands, then what the contract calls for."""
    balloon = state.plan[-1]
    balloon_date = _entry_date(balloon)
    paid_count, plan_count = len(state.paid), len(state.plan)
    monthly_save = _eur(balloon["hors"] / months_to_balloon, 0)
    return [
        AnalysisPoint(
            tone="alerte",
            title="Dernière échéance.",
            brand=texts.lender,
            value=_eur(balloon["hors"], 0),
            subtitle=f"le {_full_date(balloon_date)}, soit {monthly_save} à mettre de côté par mois",
            text=(
                f"{_eur(balloon['hors'])} à payer le {_full_date(balloon_date)}, "
                f"soit {monthly_save} à mettre de côté par mois d'ici là."
            ),
        ),
        AnalysisPoint(
            tone="info",
            title="Où tu en es.",
            value=f"{paid_count} / {plan_count}",
            subtitle="échéances payées",
            text=f"{paid_count} échéances payées sur {plan_count}, {_eur(state.balance)} de capital restant dû.",
        ),
        *(
            AnalysisPoint(tone=notice.tone, title=notice.title, subtitle=notice.subtitle, text=notice.text)
            for notice in texts.notices
        ),
    ]


def _car_milestones(state: _CarLoanState, months_to_balloon: int, texts: CarContract) -> list[MilestoneItem]:
    """Upcoming car milestones: first technical inspection and the final loan installment."""
    today, balloon = state.today, state.plan[-1]
    balloon_date = _entry_date(balloon)
    milestones: list[MilestoneItem] = []
    reg_date = datetime.date.fromisoformat(state.contract["mise_en_circulation"])
    ct_date = reg_date.replace(year=reg_date.year + CAR_CT_AGE_YEARS)
    if today <= ct_date:
        limit = f"Limite des 4 ans de la voiture, mise en circulation le {_short_date(reg_date)}."
        milestones.append(
            MilestoneItem(
                date=ct_date.isoformat(),
                when=_short_date(ct_date),
                in_text=f"dans {(ct_date - today).days} j",
                title="Premier contrôle technique",
                picto="vt-cle",
                detail=f"{limit} {texts.inspection_detail}".strip(),
            )
        )
    milestones.append(
        MilestoneItem(
            date=balloon_date.isoformat(),
            when=_short_date(balloon_date),
            in_text=f"dans {months_to_balloon} mois",
            title="Dernière échéance du crédit",
            brand=texts.lender,
            detail=f"{_eur(balloon['hors'])} en une fois. {texts.last_payment_detail}".strip(),
        )
    )
    return milestones


def _with_detail(fact: str, detail: str, separator: str = ", ") -> str:
    """A fact of the store followed by what the papers add to it, when they do."""
    return separator.join(part for part in (fact, detail) if part)


def _car_contract_table(contract: dict[str, Any], plan_count: int, texts: CarContract) -> TableBlock:
    """The financing contract sheet."""
    delivered = _short_date(datetime.date.fromisoformat(contract["livraison"]))
    return TableBlock(
        title="Le contrat",
        columns=[TableColumn("Élément"), TableColumn("Détail")],
        rows=[
            ["Prêteur", contract["preteur"]],
            ["Type", _with_detail(f"{contract['type']}, {plan_count} mois", texts.kind_detail)],
            ["N° de contrat", contract["numero"]],
            ["N° de client", contract["client"]],
            ["Montant emprunté", _with_detail(_eur(contract["capital"]), texts.capital_detail)],
            ["Taux", f"{contract['taux']:.2f} % fixe, TAEG {contract['taeg']:.3f} %".replace(".", ",")],
            ["Prélèvement", texts.debit],
            ["Sûreté", _with_detail(contract["surete"], texts.security_detail, " ")],
            ["Véhicule", contract["vehicule"]],
            ["Immatriculation", contract["immatriculation"]],
            ["N° de série", contract["serie"]],
            ["Mise en circulation", _short_date(datetime.date.fromisoformat(contract["mise_en_circulation"]))],
            ["Livraison", f"{delivered}, " + f"{contract['km_livraison']:,} km".replace(",", " ")],
            ["Vendeur", contract["vendeur"]],
        ],
        brands=[contract["preteur"]] + [None] * EMPTY_BRAND_SLOTS + [contract["vehicule"]],
        title_rows=[0, CONTRACT_SECOND_TITLE_ROW],
    )


def _car_insurance_table(contract: dict[str, Any], texts: CarContract) -> TableBlock:
    """Insurance and warranty cover of the car, each at its own price."""
    return TableBlock(
        title="Assurances et garanties",
        columns=[TableColumn("Garantie"), TableColumn("Coût"), TableColumn("Ce qu'elle fait")],
        rows=[
            [
                cover.name,
                f"{_eur(contract.get(cover.monthly, 0))} / mois" if cover.monthly else cover.cost,
                cover.detail,
            ]
            for cover in texts.covers
        ],
    )


def _car_change_table(next_due: dict[str, Any], texts: CarContract) -> TableBlock:
    """What the contract says about settling, deferring or defaulting."""
    settle = f"{_eur(next_due['solde'])} après l'échéance du {_short_date(_entry_date(next_due))}."
    return TableBlock(
        title="Si tu veux changer quelque chose",
        columns=[TableColumn("Cas"), TableColumn("Ce que dit le contrat")],
        rows=[
            ["Solder", f"{settle} {texts.settling}".strip()],
            *([change.name, change.detail] for change in texts.changes),
        ],
    )


def _car_contacts_table(texts: CarContract) -> TableBlock:
    """Phone numbers and mails of the lender, warranty and insurer."""
    return TableBlock(
        title="Qui appeler",
        columns=[TableColumn("Pour quoi"), TableColumn("Contact")],
        rows=[[contact.name, contact.detail] for contact in texts.contacts],
    )


def _car_remaining_schedule_table(remaining: list[dict[str, Any]]) -> TableBlock:
    """Remaining installments with the settlement amount."""
    return TableBlock(
        title="Échéancier restant",
        columns=[
            TableColumn("N°"),
            TableColumn("Date"),
            TableColumn("Prélevé", numeric=True),
            TableColumn("Agios", numeric=True),
            TableColumn("Capital restant", numeric=True),
            TableColumn("Pour solder", numeric=True),
        ],
        rows=[
            [
                str(entry["n"]),
                _short_date(_entry_date(entry)),
                _eur(entry["avec"]),
                _eur(entry["agios"]),
                _eur(entry["restant"]),
                _eur(entry["solde"]) if entry["solde"] else "soldé",
            ]
            for entry in remaining
        ],
    )


@dataclass(slots=True)
class _CarLoanState:
    """Car loan position at the brief date, derived from the financing plan."""

    contract: dict[str, Any]
    plan: list[dict[str, Any]]
    today: datetime.date
    paid: list[dict[str, Any]]
    remaining: list[dict[str, Any]]
    balance: float

    @property
    def last_paid(self) -> dict[str, Any] | None:
        """Most recent paid installment, or None before the first payment."""
        return self.paid[-1] if self.paid else None


def _car_loan_state(data: dict[str, Any], today: datetime.date) -> _CarLoanState:
    """Split the car plan into paid and remaining entries at `today`."""
    contract, plan = data["contrat"], data["plan"]
    paid = [entry for entry in plan if _entry_date(entry) <= today]
    last_paid = paid[-1] if paid else None
    return _CarLoanState(
        contract=contract,
        plan=plan,
        today=today,
        paid=paid,
        remaining=plan[len(paid) :],
        balance=last_paid["restant"] if last_paid else contract["capital"],
    )


def _car_kpi_block(state: _CarLoanState, next_due: dict[str, Any], balloon: dict[str, Any]) -> KpiBlock:
    """Four headline figures of the car loan."""
    last_paid = state.last_paid
    return KpiBlock(
        items=[
            KpiItem(
                label="Capital restant dû",
                value=_eur(state.balance, 0),
                note=f"sur {_eur(state.contract['capital'], 0)} empruntés",
            ),
            KpiItem(
                label="Prélevé par mois",
                value=_eur(next_due["avec"]),
                note=f"prochain le {_short_date(_entry_date(next_due))}",
            ),
            KpiItem(
                label="Échéances",
                value=f"{len(state.paid)} / {len(state.plan)}",
                note=f"fin le {_short_date(_entry_date(balloon))}",
            ),
            KpiItem(
                label="Agios payés",
                value=_eur(last_paid["cumul"] if last_paid else 0, 0),
                note=f"sur {_eur(balloon['cumul'], 0)} au total",
            ),
        ]
    )


def _car_left_to_pay_block(
    state: _CarLoanState, next_due: dict[str, Any], regular_count: int, texts: CarContract
) -> BreakdownBlock:
    """What is still to pay: principal, interest, and the options charged with each payment but the last."""
    remaining = state.remaining
    amounts = [(option, state.contract.get(option.monthly, 0)) for option in texts.options]
    parts = [f"{_eur(next_due['hors'])} de crédit"]
    parts += [f"{_eur(amount)} {option.in_a_sentence}" for option, amount in amounts]
    composition = " et ".join(part for part in (", ".join(parts[:-1]), parts[-1]) if part)
    return BreakdownBlock(
        title=f"Ce qu'il te reste à payer : {_eur(sum(entry['avec'] for entry in remaining), 0)}",
        subtitle=f"Les {len(remaining)} prélèvements restants, si tu vas au bout du contrat",
        unit="€",
        decimals=0,
        segments=[
            ChartSegment("Capital", round(state.balance), "serie-1"),
            ChartSegment("Agios", round(sum(entry["agios"] for entry in remaining)), "cat-2"),
            *(ChartSegment(option.label, round(regular_count * amount), option.color) for option, amount in amounts),
        ],
        note=f"Le prélèvement de {_eur(next_due['avec'])} se compose de {composition}.",
    )


def _car_charts_block(
    state: _CarLoanState, next_due: dict[str, Any], regular_count: int, texts: CarContract
) -> TwoColumnBlock:
    """Remaining-principal area chart next to the breakdown of what is still to pay."""
    plan, paid = state.plan, state.paid
    return TwoColumnBlock(
        blocks=[
            AreaBlock(
                title="Capital restant dû",
                subtitle="Après chaque échéance : le capital ne tombe à zéro qu'avec la dernière",
                unit="€",
                categories=[_short_date(_entry_date(entry)) for entry in plan],
                x_labels=[
                    [i, str(_entry_date(entry).year)]
                    for i, entry in enumerate(plan)
                    if _entry_date(entry).month == 1 or i == 0
                ],
                markers=[AreaMarker(index=len(paid) - 1, label=f"Aujourd'hui · {len(paid)}e", accent=True)]
                if paid
                else [],
                series=[
                    BarSeries(
                        name="Capital restant dû",
                        color="serie-1",
                        values=[entry["restant"] for entry in plan],
                    )
                ],
            ),
            _car_left_to_pay_block(state, next_due, regular_count, texts),
        ]
    )


def _car_documents_block(texts: CarContract) -> LinksBlock:
    """Links to the car documents stored in the folder of papers."""
    paths = [(entry.name, "/documents/" + urllib.parse.quote(texts.folder + entry.file)) for entry in texts.files]
    return LinksBlock(
        title="Tes documents",
        items=[
            LinkItem(
                title=name,
                summary=texts.place,
                source=texts.lender,
                url="http://127.0.0.1:8765" + path,
                relative_url=path,
            )
            for name, path in paths
        ],
    )
