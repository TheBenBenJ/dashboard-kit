"""« Patrimoine »: what the person owns, net of what is left to repay, and the schedule of each loan.

It adds up what the records say, on the day they say it. It never advises a placement.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from kit.loan import MOST_MONTHS, Loan
from kit.page.blocks import Figure, Point, Reading, Wire, documents_block
from kit.page.french import SHORT_MONTHS, SPACE, capital, euros, short_day
from kit.wording import counted

SCREEN = "patrimoine"
PARTS = (("bilan", "Bilan"), ("credits", "Crédits"))
# In the order of the ring, with the colours of the page.
FAMILIES = {
    "home": ("Immobilier", "rk-c-violet"),
    "account": ("Épargne et comptes", "rk-c-ciel"),
    "holding": ("Placements", "rk-c-bleu"),
    "good": ("Autres biens", "rk-c-ardoise"),
}
LOAN_COLOURS = ("serie-1", "serie-3", "cat-4", "cat-2")
TYPES = {
    "fund": "Fonds",
    "share": "Action",
    "insurance": "Assurance-vie",
    "retirement": "Épargne retraite",
    "property": "SCPI",
    "bond": "Obligation",
    "crypto": "Crypto",
}
Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Ages:
    """The net wealth of the French households whose reference person is younger than `below`, in euros."""

    below: int
    label: str
    median: int
    mean: int


# INSEE, « Histoire de vie et Patrimoine 2023-2024 » (https://www.insee.fr/fr/statistiques/8736842), start of 2024.
HOUSEHOLDS = (
    Ages(30, "moins de 30 ans", 23_100, 68_600),
    Ages(40, "30 à 39 ans", 65_700, 161_400),
    Ages(50, "40 à 49 ans", 130_800, 271_800),
    Ages(60, "50 à 59 ans", 205_900, 404_700),
    Ages(70, "60 à 69 ans", 229_300, 442_600),
    Ages(200, "70 ans ou plus", 245_600, 417_800),
)


@dataclass(frozen=True, slots=True)
class Debt:
    """A loan record: its schedule when the offer is known, else only what was left on some day."""

    ident: str
    values: Data
    loan: Loan | None
    left: float

    @property
    def name(self) -> str:
        """How the person calls it."""
        return str(self.values["name"])


@dataclass(slots=True)
class Asset:
    """Something owned, with the loans that paid for it."""

    ident: str
    family: str
    values: Data
    debts: list[Debt] = field(default_factory=list)

    @property
    def worth(self) -> float:
        """Its value, for the share the person owns."""
        return float(self.values["value"]) * float(self.values.get("share", 100)) / 100

    @property
    def net(self) -> float:
        """The same, once its loans are repaid."""
        return self.worth - sum(debt.left for debt in self.debts)


def _schedule(values: Data) -> Loan | None:
    """The schedule of a loan, None when what is known is not enough to work it out."""
    months, deferred = int(values.get("months", 0)), int(values.get("deferred", 0))
    last = float(values.get("last", 0))
    if not (0 <= deferred < months <= MOST_MONTHS) or not values.get("start") or values["amount"] <= last:
        return None
    start = date.fromisoformat(values["start"])
    return Loan(float(values["amount"]), float(values.get("rate", 0)), months, start, deferred, last)


def _debt(record: Data, today: date) -> Debt:
    values, loan = record["values"], _schedule(record["values"])
    left = loan.left_on(today) if loan else float(values.get("left", values["amount"]))
    return Debt(record["id"], values, loan, left)


@dataclass(slots=True)
class Wealth:
    """Everything the records say, put together."""

    assets: list[Asset]
    debts: list[Debt]  # all of them
    alone: list[Debt]  # those that no asset stands for
    born: int = 0

    @classmethod
    def of(cls, records: list[Data], today: date, born: int = 0) -> Wealth:
        """The assets with the loans whose record names them."""
        assets = [Asset(item["id"], item["kind"], item["values"]) for item in records if item["kind"] in FAMILIES]
        debts = [_debt(item, today) for item in records if item["kind"] == "loan"]
        by_name = {str(asset.values["name"]).casefold(): asset for asset in assets}
        alone: list[Debt] = []
        for debt in debts:
            asset = by_name.get(str(debt.values.get("for", "")).casefold())
            (asset.debts if asset else alone).append(debt)
        return cls(assets, debts, alone, born)

    @property
    def gross(self) -> float:
        """What everything is worth."""
        return sum(asset.worth for asset in self.assets)

    @property
    def owed(self) -> float:
        """What is left to repay."""
        return sum(debt.left for debt in self.debts)

    @property
    def net(self) -> float:
        """What would be left once everything is repaid."""
        return self.gross - self.owed


def _whole(amount: float) -> str:
    return euros(amount, cents=False)


def _dated(values: Data, today: date) -> str:
    """« au 3 déc. », with its year when it is another one."""
    if not values.get("day"):
        return ""
    day = date.fromisoformat(values["day"])
    return f"au {short_day(day)}{f' {day.year}' if day.year != today.year else ''}"


def _note(asset: Asset, today: date) -> str:
    values = asset.values
    if asset.debts:
        owed = _whole(sum(debt.left for debt in asset.debts))
        return f"{_whole(asset.worth)} estimés, {owed} à rembourser"
    share = f"{values['share']:g}{SPACE}% à toi" if values.get("share", 100) != 100 else ""
    facts = (TYPES.get(values.get("type", ""), ""), values.get("bank", ""), share, _dated(values, today))
    return ", ".join(filter(None, facts)) or FAMILIES[asset.family][0]


def _gain(asset: Asset) -> str:
    """What a placement earned since it was paid, when it is known."""
    paid = asset.values.get("paid")
    return euros(asset.worth - paid, cents=False, sign=True) if paid else ""


def _asset_wire(asset: Asset, today: date) -> Wire:
    return {
        "id": asset.ident,
        "nom": asset.values["name"],
        "marque": asset.values.get("bank", ""),
        "valeur": _whole(asset.net),
        "montant": asset.net,
        "couleur": FAMILIES[asset.family][1],
        "note": _note(asset, today),
        "gain": _gain(asset),
    }


def _families(wealth: Wealth) -> dict[str, float]:
    """What each family is worth, net of the loans that paid for it."""
    sums: defaultdict[str, float] = defaultdict(float)
    for asset in wealth.assets:
        sums[asset.family] += asset.net
    return {family: sums[family] for family in FAMILIES if family in sums}


def _ages(wealth: Wealth, today: date) -> Wire | None:
    """The households of the same age, when the year of birth is known."""
    age = today.year - wealth.born
    if not 15 < age < 120:
        return None
    ages = next(item for item in HOUSEHOLDS if age < item.below)
    return {
        "titre": f"Face aux Français de {ages.label}",
        "toi": wealth.net,
        "mediane": ages.median,
        "moyenne": ages.mean,
        "source": "INSEE, début 2024, patrimoine net des ménages",
    }


def _balance(wealth: Wealth, today: date) -> Wire:
    """The first card: the net total, its ring, and the list of what is owned."""
    note = f"{_whole(wealth.gross)} moins {_whole(wealth.owed)} à rembourser" if wealth.owed else "aucune dette"
    assets = sorted(wealth.assets, key=lambda item: item.net, reverse=True)
    parts = _families(wealth)
    return {
        "type": SCREEN,
        "partie": "bilan",
        "net": _whole(wealth.net),
        "note": note,
        "parts": [
            {"nom": FAMILIES[family][0], "valeur": max(amount, 0), "couleur": FAMILIES[family][1]}
            for family, amount in parts.items()
        ],
        "biens": [_asset_wire(asset, today) for asset in assets],
        "dettes": [
            {"id": debt.ident, "nom": debt.name, "note": debt.values.get("bank", ""), "valeur": _whole(-debt.left)}
            for debt in wealth.alone
        ],
        "ages": _ages(wealth, today),
    }


def _month(day: date) -> str:
    return f"{SHORT_MONTHS[day.month - 1]} {day.year}"


def _years(loan: Loan) -> tuple[list[int], list[int]]:
    """What is repaid, and what is paid in interest, year after year."""
    repaid: defaultdict[int, float] = defaultdict(float)
    interest: defaultdict[int, float] = defaultdict(float)
    for rank, payment in enumerate(loan.payments):
        year = loan.day_of(rank).year
        repaid[year] += payment.principal
        interest[year] += payment.interest
    return [round(repaid[year]) for year in sorted(repaid)], [round(interest[year]) for year in sorted(repaid)]


def _facts(debt: Debt) -> list[str]:
    """What the line of its record says: who lends, for what, and what else is paid."""
    values = debt.values
    facts = (
        values.get("bank", ""),
        f"pour {values['for']}" if values.get("for") else "",
        f"assurance {euros(values['insurance'])} par mois" if values.get("insurance") else "",
        f"dernier versement {_whole(values['last'])}" if values.get("last") else "",
    )
    return [fact for fact in facts if fact]


def _loan_wire(debt: Debt, loan: Loan, colour: str, today: date) -> Wire:
    """A loan whose whole schedule is known, in the words its cards read."""
    done, months, values = loan.paid_on(today), len(loan.payments), debt.values
    coming = loan.payments[done] if done < months else None
    paid = sum(item.interest for item in loan.payments[:done])
    total = sum(item.interest for item in loan.payments)
    repaid, interest = _years(loan)
    return {
        "type": "credit",
        "partie": "credits",
        "id": debt.ident,
        "nom": debt.name,
        "marque": values.get("bank", ""),
        "couleur": colour,
        "chiffres": [
            {"libelle": "Restant dû", "valeur": _whole(debt.left), "note": f"sur {_whole(loan.amount)} empruntés"},
            {
                "libelle": "Mensualité",
                "valeur": euros(coming.paid) if coming else "soldé",
                "note": f"le {short_day(loan.day_of(done))}" if coming else "",
            },
            {"libelle": "Échéances", "valeur": f"{done} / {months}"},
            {"libelle": "Intérêts payés", "valeur": _whole(paid), "note": f"sur {_whole(total)} au total"},
        ],
        "echeancier": {
            "type": "echeancier",
            "titre": "Échéancier",
            "debut": f"{loan.start:%Y-%m}",
            "jour_echeance": loan.start.day,
            "payees": done,
            "palier": months,
            "prets": [
                {
                    "nom": debt.name,
                    "court": debt.name,
                    "capital": loan.amount,
                    "duree": loan.months,
                    "taux": loan.rate,
                    "couleur": colour,
                    **({"differe": loan.deferred, "capital_differe": 0} if loan.deferred else {}),
                    **({"solde_final": loan.last} if loan.last else {}),
                }
            ],
        },
        "soldes": [payment.left for payment in loan.payments],
        "mois": [f"{_month(loan.day_of(rank))} (M{rank + 1})" for rank in range(months)],
        "capital": repaid,
        "interets": interest,
        "faits": _facts(debt),
    }


def _simple_loan(debt: Debt, today: date) -> Wire:
    """A loan whose schedule cannot be worked out."""
    known = _dated(debt.values, today)
    return {
        "type": "credit",
        "partie": "credits",
        "id": debt.ident,
        "nom": debt.name,
        "marque": debt.values.get("bank", ""),
        "reste": _whole(debt.left),
        "note": ", ".join(filter(None, (f"sur {_whole(debt.values['amount'])} empruntés", known))),
        "faits": _facts(debt),
    }


def _loans(wealth: Wealth, today: date) -> list[Wire]:
    found = []
    for rank, debt in enumerate(sorted(wealth.debts, key=lambda item: item.left, reverse=True)):
        colour = LOAN_COLOURS[rank % len(LOAN_COLOURS)]
        found.append(_loan_wire(debt, debt.loan, colour, today) if debt.loan else _simple_loan(debt, today))
    return found


def _summary(wealth: Wealth) -> Wire:
    """What the home page says of it."""
    points = [Point(FAMILIES[family][0], _whole(amount)) for family, amount in _families(wealth).items()]
    if wealth.owed:
        points.append(Point("À rembourser", _whole(wealth.owed)))
    title = f"{_whole(wealth.net)} de patrimoine net"
    return Reading(title, points, eyebrow="Ton patrimoine", part="bilan", hidden=True).to_dict()


def wealth_blocks(data: Data, now: datetime) -> list[Wire]:
    """The screen: nothing until a first record is there."""
    today = now.date()
    born = str(data["settings"].get("born") or "")
    wealth = Wealth.of(data["records"], today, int(born) if born.isdecimal() else 0)
    if not wealth.assets and not wealth.debts:
        return []
    return [_summary(wealth), _balance(wealth, today), *_loans(wealth, today), documents_block("wealth")]


def _short(amount: float) -> str:
    """« 117 k€ » from a hundred thousand: a tile has no room for more."""
    return _whole(amount) if abs(amount) < 100_000 else f"{amount / 1000:.0f}{SPACE}k€"


def wealth_figures(data: Data, now: datetime) -> list[Figure]:
    """The tile of the home page."""
    wealth = Wealth.of(data["records"], now.date())
    if not wealth.assets:
        return []
    note = capital(counted(len(wealth.debts), "crédit en cours", "crédits en cours")) if wealth.debts else ""
    return [Figure("Patrimoine net", _short(wealth.net), note, SCREEN, "patrimoine", "rk-c-violet")]
