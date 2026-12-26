"""The loan and the wealth as somebody types them in the settings: what they leave out is worked out here.

A person types a few figures (an amount borrowed, a rate, what a flat is worth). The screens need more (a colour per
loan, a total, a label), and a part nobody filled must be left out of them instead of failing. Pure functions.
"""

from __future__ import annotations

from typing import Any

from build.formatters import MONTHS_PER_YEAR
from build.wealth.benchmark import age_benchmark

LOAN_COLORS = ("serie-1", "serie-3", "cat-4", "cat-2")
DEFAULT_LOAN_NAME = "Prêt"
DEFAULT_HOME = "Logement"
DEFAULT_SAVINGS = "Livrets et comptes d'épargne"
DEFAULT_INVESTMENTS = "Au dernier cours connu"
BENCHMARK_FIGURES = ("tranche", "patrimoine_median", "patrimoine_moyen", "epargne_mediane")


def loan_settings(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """The loan with all its screen reads; None until a line has an amount and a duration, and the loan a start."""
    settings = raw or {}
    typed = [line for line in settings.get("prets") or [] if line.get("capital") and line.get("duree")]
    if not typed or not settings.get("debut"):
        return None
    lines = []
    for index, line in enumerate(typed):
        name = line.get("nom") or DEFAULT_LOAN_NAME
        color = LOAN_COLORS[index % len(LOAN_COLORS)]
        lines.append({"court": name, "couleur": color, **line, "nom": name, "taux": line.get("taux") or 0})
    operation = settings.get("operation") or {}
    total = operation.get("total") or sum(line["capital"] for line in lines)
    return {**settings, "operation": {**operation, "total": total}, "prets": lines}


def duration_label(months: int) -> str:
    """« 15 ans », « 12 ans et 6 mois », « 9 mois »."""
    years, rest = divmod(months, MONTHS_PER_YEAR)
    parts = [f"{years} an{'s' if years > 1 else ''}"] if years else []
    parts += [f"{rest} mois"] if rest else []
    return " et ".join(parts)


def wealth_settings(raw: dict[str, Any] | None, bank_savings: float, year: int) -> dict[str, Any]:
    """The wealth with all its screen reads; a home without a value is None, so is a benchmark nothing tells.

    `bank_savings`: the savings accounts of the bank, which stand for an amount nobody typed. `year`: the current one,
    which gives an age to who told the year they were born.
    """
    settings = raw or {}
    home = settings.get("immobilier") or {}
    savings, investments = settings.get("epargne") or {}, settings.get("placements") or {}
    benchmark = settings.get("benchmark") or {}
    return {
        **settings,
        "immobilier": {**home, "libelle": home.get("libelle") or DEFAULT_HOME} if home.get("valeur") else None,
        "epargne": {
            **savings,
            "valeur": savings.get("valeur") or bank_savings,
            "libelle": savings.get("libelle") or DEFAULT_SAVINGS,
        },
        "placements": {
            **investments,
            "valeur": investments.get("valeur") or 0,
            "libelle": investments.get("libelle") or DEFAULT_INVESTMENTS,
        },
        "biens_usage": [item for item in settings.get("biens_usage") or [] if item.get("nom") and item.get("valeur")],
        "benchmark": benchmark
        if all(benchmark.get(key) for key in BENCHMARK_FIGURES)
        else age_benchmark(settings.get("naissance"), year),
    }
