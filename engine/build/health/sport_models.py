"""Typed wire shapes of the sport agenda blocks of the Foot screen: France matches, Formula 1 and MMA.

Wire keys stay French because `src/js` reads them; the attributes are English. Each `to_dict()` writes the keys in
the order the former hand-built dicts did (a field left at `OMITTED` is not written), so `brief-data.json` stays
byte for byte the same. `soiree` is a frozen wire key (tests/test_wire_keys.py). The JavaScript side describes these
shapes by hand in `src/js/core/00-types.js`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(slots=True)
class SportKpi:
    """KPI of the next France match or grand prix. Wire keys in order: libelle, valeur, note, logos."""

    label: str
    value: str
    note: str
    logos: list[Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"libelle": self.label, "valeur": self.value, "note": self.note, "logos": self.logos}


@dataclass(slots=True)
class FranceMatch:
    """A France national team match (`chaine`, or `score` and `issue`, are appended later on the dict).

    Wire keys in order: quand, domicile, exterieur, logos, competition, lieu.
    """

    when: str
    home: str
    away: str
    logos: list[Any]
    competition: str
    place: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "quand": self.when,
            "domicile": self.home,
            "exterieur": self.away,
            "logos": self.logos,
            "competition": self.competition,
            "lieu": self.place,
        }


@dataclass(slots=True)
class FranceBlock:
    """The 'Les Bleus' block (`type: "bleus"`). Wire keys in order: type, titre, prochains, derniers, note."""

    upcoming: list[dict[str, Any]]
    recent: list[dict[str, Any]]
    note: str
    title: str = "Les Bleus"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "bleus",
            "titre": self.title,
            "prochains": self.upcoming,
            "derniers": self.recent,
            "note": self.note,
        }


@dataclass(slots=True)
class GrandPrix:
    """A Formula 1 grand prix. Wire keys in order: nom, quand, manche, drapeau, lieu."""

    name: str
    when: str
    round: Any
    flag: Any
    place: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"nom": self.name, "quand": self.when, "manche": self.round, "drapeau": self.flag, "lieu": self.place}


@dataclass(slots=True)
class GrandPrixSession:
    """A session of the next grand prix. Wire keys in order: nom, quand, course (`course` only for the race)."""

    name: str
    when: str
    is_race: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {"nom": self.name, "quand": self.when}
        add_set(out, ("course", self.is_race))
        return out


@dataclass(slots=True)
class LastGrandPrix:
    """The last grand prix with its podium. Wire keys in order: nom, quand, manche, drapeau, podium."""

    name: str
    when: str
    round: Any
    flag: Any
    podium: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "nom": self.name,
            "quand": self.when,
            "manche": self.round,
            "drapeau": self.flag,
            "podium": self.podium,
        }


@dataclass(slots=True)
class DriverStandings:
    """Top drivers plus the best French one. Wire keys in order: manche, pilotes."""

    round: Any
    drivers: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"manche": self.round, "pilotes": self.drivers}


@dataclass(slots=True)
class FormulaOneBlock:
    """The 'Formule 1' block (`type: "f1"`).

    Wire keys in order: type, titre, manches, prochain, ensuite, dernier, classement, note (the middle ones only
    when known).
    """

    rounds: int
    next_race: Any = OMITTED
    following: Any = OMITTED
    last_race: Any = OMITTED
    standings: Any = OMITTED
    note: Any = OMITTED
    title: str = "Formule 1"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the parts that are unknown."""
        out: dict[str, Any] = {"type": "f1", "titre": self.title, "manches": self.rounds}
        add_set(
            out,
            ("prochain", self.next_race),
            ("ensuite", self.following),
            ("dernier", self.last_race),
            ("classement", self.standings),
            ("note", self.note),
        )
        return out


@dataclass(slots=True)
class Fighter:
    """A fighter of a bout. Wire keys: nom, court, drapeau, francais (copied from the store), then pays in French."""

    identity: dict[str, Any]
    country: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {**self.identity, "pays": self.country}


@dataclass(slots=True)
class MmaBout:
    """An upcoming bout. Wire keys in order: quand, categorie, titre, principal, combattants."""

    when: str
    category: str
    title_fight: bool
    main_event: bool
    fighters: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "quand": self.when,
            "categorie": self.category,
            "titre": self.title_fight,
            "principal": self.main_event,
            "combattants": self.fighters,
        }


@dataclass(slots=True)
class MmaEvening:
    """An upcoming MMA evening. Wire keys in order: org, nom, quand, drapeau, lieu, chaine, combats, autres."""

    org: str
    name: str
    when: str
    flag: Any
    place: str
    channel: str | None
    bouts: list[dict[str, Any]]
    others: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "org": self.org,
            "nom": self.name,
            "quand": self.when,
            "drapeau": self.flag,
            "lieu": self.place,
            "chaine": self.channel,
            "combats": self.bouts,
            "autres": self.others,
        }


@dataclass(slots=True)
class MmaResult:
    """A finished bout. Wire keys in order: soiree, quand, categorie, titre, gagnant, methode, reprise, temps,
    combattants.
    """

    evening: str
    when: str
    category: str
    title_fight: bool
    has_winner: bool
    method: str
    round: Any
    time: Any
    fighters: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "soiree": self.evening,
            "quand": self.when,
            "categorie": self.category,
            "titre": self.title_fight,
            "gagnant": self.has_winner,
            "methode": self.method,
            "reprise": self.round,
            "temps": self.time,
            "combattants": self.fighters,
        }


@dataclass(slots=True)
class MmaBlock:
    """The 'MMA' block (`type: "mma"`). Wire keys in order: type, titre, soirees, resultats, note."""

    evenings: list[dict[str, Any]]
    results: list[dict[str, Any]]
    note: str
    title: str = "MMA"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "mma",
            "titre": self.title,
            "soirees": self.evenings,
            "resultats": self.results,
            "note": self.note,
        }


@dataclass(slots=True)
class Ligue1Match:
    """One match of the Ligue 1 matchday, kick-off at Paris time.

    Wire keys in order: quand, domicile, exterieur, logos, chaine, suivi, etat (fini, direct, a_venir), then score
    once the match has started with both scores known, and minute while it is live.
    """

    when: str
    home: str
    away: str
    logos: list[Any]
    channel: str
    followed: bool
    state: str
    score: Any = OMITTED
    minute: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {
            "quand": self.when,
            "domicile": self.home,
            "exterieur": self.away,
            "logos": self.logos,
            "chaine": self.channel,
            "suivi": self.followed,
            "etat": self.state,
        }
        add_set(out, ("score", self.score), ("minute", self.minute))
        return out


@dataclass(slots=True)
class Ligue1StandingRow:
    """One club of the Ligue 1 standings.

    Wire keys in order: rang, nom, logo, points, joues, v, n, d, bp, bc, diff, forme, suivi.
    """

    rank: Any
    name: str
    logo: Any
    points: Any
    played: Any
    won: Any
    drawn: Any
    lost: Any
    goals_for: Any
    goals_against: Any
    goal_difference: Any
    form: Any
    followed: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "rang": self.rank,
            "nom": self.name,
            "logo": self.logo,
            "points": self.points,
            "joues": self.played,
            "v": self.won,
            "n": self.drawn,
            "d": self.lost,
            "bp": self.goals_for,
            "bc": self.goals_against,
            "diff": self.goal_difference,
            "forme": self.form,
            "suivi": self.followed,
        }


@dataclass(slots=True)
class Ligue1MatchdayBlock:
    """The 'Ligue 1' matchday block (`type: "ligue1"`).

    Wire keys in order: type, titre, journee, journees, du, au, joues (finished matches), matchs, note.
    """

    matchday: Any
    matchdays: Any
    first_day: str
    last_day: str
    played: int
    matches: list[dict[str, Any]]
    note: str
    title: str = "Ligue 1"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "ligue1",
            "titre": self.title,
            "journee": self.matchday,
            "journees": self.matchdays,
            "du": self.first_day,
            "au": self.last_day,
            "joues": self.played,
            "matchs": self.matches,
            "note": self.note,
        }


@dataclass(slots=True)
class Ligue1StandingsBlock:
    """The Ligue 1 'Classement' block (`type: "ligue1"`, `vue: "classement"`).

    Wire keys in order: type, vue, titre, journee, classement (`{apres, lignes}`: matches played by the club with
    the fewest, then the rows), note, then ligue when it is not Ligue 1.
    """

    matchday: Any
    after_played: Any
    rows: list[dict[str, Any]]
    note: str
    title: str = "Classement"
    league: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "ligue1",
            "vue": "classement",
            "titre": self.title,
            "journee": self.matchday,
            "classement": {"apres": self.after_played, "lignes": self.rows},
            "note": self.note,
            **({"ligue": self.league} if self.league else {}),
        }


@dataclass(slots=True)
class BetItem:
    """One proposal of the 'Paris du soir' block: the best odds of a match against its fair odds.

    Wire keys in order: etiquette, verdict, titre, pari, equipes, debut, cote, operateur, autres, cote_juste, ecart,
    p, confiance, reference, resume, a_verifier, puces, analyse, calcul, source, date, lien.
    """

    label: str
    verdict: str
    title: str
    bet: str
    teams: list[Any] | None
    kickoff: Any
    odds: Any
    operator: Any
    other_odds: list[list[Any]]
    fair_odds: Any
    gap: Any
    probability: Any
    confidence: str | None
    reference: str
    summary: str
    to_check: str
    bullets: list[str]
    analysis: str
    calculation: list[str]
    source: str
    date: Any
    url: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "etiquette": self.label,
            "verdict": self.verdict,
            "titre": self.title,
            "pari": self.bet,
            "equipes": self.teams,
            "debut": self.kickoff,
            "cote": self.odds,
            "operateur": self.operator,
            "autres": self.other_odds,
            "cote_juste": self.fair_odds,
            "ecart": self.gap,
            "p": self.probability,
            "confiance": self.confidence,
            "reference": self.reference,
            "resume": self.summary,
            "a_verifier": self.to_check,
            "puces": self.bullets,
            "analyse": self.analysis,
            "calcul": self.calculation,
            "source": self.source,
            "date": self.date,
            "lien": self.url,
        }


@dataclass(slots=True)
class BetsHeader:
    """The headline of the 'Paris du soir' block. Wire keys in order: titre, sous, ton ("bon" or None)."""

    title: str
    subtitle: str
    tone: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"titre": self.title, "sous": self.subtitle, "ton": self.tone}


@dataclass(slots=True)
class BetsBlock:
    """The 'Paris du soir' block (`type: "liens"`), with its reading point for the Foot analysis.

    Wire keys in order: type, titre, note, items, vide, _point, seuils (`[tolerance, threshold]` as ratios), tete.
    """

    note: str
    items: list[dict[str, Any]]
    empty_text: str
    point: str
    thresholds: list[float]
    header: BetsHeader
    title: str = "Paris du soir"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "liens",
            "titre": self.title,
            "note": self.note,
            "items": self.items,
            "vide": self.empty_text,
            "_point": self.point,
            "seuils": self.thresholds,
            "tete": self.header.to_dict(),
        }
