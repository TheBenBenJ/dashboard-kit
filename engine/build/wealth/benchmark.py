"""What the households of the same age own, for who only told the year they were born.

Net wealth of the households of France (Mayotte left out) at the start of 2024, by age of the reference person: INSEE,
« Enquête Histoire de vie et Patrimoine 2023-2024 », table « Montants moyen et médian de patrimoine brut et net »
(https://www.insee.fr/fr/statistiques/8736842). A next edition of the survey replaces `BY_AGE`, `SOURCE` and nothing
else. The settings may still hold their own figures (`patrimoine.benchmark`): they come first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SOURCE = "Repère par âge : INSEE, enquête Histoire de vie et Patrimoine 2023-2024"


@dataclass(frozen=True, slots=True)
class AgeBracket:
    """The net wealth of the households whose reference person is younger than `below` (None: no limit), in euros."""

    below: int | None
    label: str
    median: int
    mean: int


BY_AGE = (
    AgeBracket(30, "moins de 30 ans", 23_100, 68_600),
    AgeBracket(40, "30 à 39 ans", 65_700, 161_400),
    AgeBracket(50, "40 à 49 ans", 130_800, 271_800),
    AgeBracket(60, "50 à 59 ans", 205_900, 404_700),
    AgeBracket(70, "60 à 69 ans", 229_300, 442_600),
    AgeBracket(None, "70 ans ou plus", 245_600, 417_800),
)


def age_benchmark(born: int | None, year: int) -> dict[str, Any] | None:
    """The benchmark of the settings, worked out from a year of birth; None without one.

    No median savings: the survey does not publish them by age.
    """
    if not born:
        return None
    bracket = next(line for line in BY_AGE if line.below is None or year - born < line.below)
    average = [bracket.mean, bracket.mean]
    return {
        "tranche": bracket.label,
        "patrimoine_median": bracket.median,
        "patrimoine_moyen": average,
        "source": SOURCE,
    }
