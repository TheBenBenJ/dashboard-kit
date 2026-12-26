"""Demo « Sport » theme of the captures: a match day, Ligue 1, the Bleus, Formula 1, MMA, the bets and the TV guide.

Why a module of its own: the tab is only judged with its five parts filled. Club and country names are real so that
their crests load; every score, driver, fighter, odds and story is invented. The caller gives the date.
"""

from __future__ import annotations

import datetime
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.health.sport_models import (  # noqa: E402
    BetItem,
    BetsBlock,
    BetsHeader,
    DriverStandings,
    Fighter,
    FormulaOneBlock,
    FranceBlock,
    FranceMatch,
    GrandPrix,
    GrandPrixSession,
    LastGrandPrix,
    Ligue1Match,
    Ligue1MatchdayBlock,
    Ligue1StandingRow,
    Ligue1StandingsBlock,
    MmaBlock,
    MmaBout,
    MmaEvening,
    MmaResult,
)
from build_pipeline.sports import assign_sport_parts  # noqa: E402
from core.models import AnalysisBlock, AnalysisPoint, LinkItem, LinksBlock, Theme, TvDay  # noqa: E402

RENNES, LYON = "Stade Rennais", "Olympique Lyonnais"
FLAG = "https://a.espncdn.com/i/teamlogos/countries/500/{}.png"
CREST = "https://a.espncdn.com/i/teamlogos/soccer/500/{}.png"
MATCHDAY, MATCHDAYS, ROUND, ROUNDS = 17, 34, 22, 24
POINTS_PER_WIN = 3

# (club, won, drawn, lost, goals for, goals against), best first
STANDINGS = (
    ("Paris Saint-Germain", 12, 3, 1, 38, 12),
    ("Olympique de Marseille", 11, 2, 3, 33, 17),
    ("RC Lens", 10, 3, 3, 27, 14),
    (RENNES, 9, 4, 3, 29, 18),
    ("LOSC Lille", 9, 3, 4, 28, 19),
    (LYON, 8, 4, 4, 25, 18),
    ("AS Monaco", 8, 2, 6, 27, 24),
    ("RC Strasbourg", 7, 4, 5, 26, 21),
    ("OGC Nice", 6, 4, 6, 21, 23),
    ("Toulouse FC", 6, 4, 6, 20, 20),
    ("Stade Brestois", 5, 5, 6, 19, 23),
    ("Paris FC", 5, 4, 7, 21, 26),
    ("Angers SCO", 5, 3, 8, 15, 22),
    ("FC Lorient", 4, 5, 7, 18, 27),
    ("Le Havre AC", 4, 4, 8, 14, 23),
    ("FC Nantes", 3, 5, 8, 15, 26),
    ("AJ Auxerre", 3, 3, 10, 13, 27),
    ("FC Metz", 2, 4, 10, 14, 33),
)
FORMS = (list("VVNVV"), list("VDVVN"), list("NVVDV"))


@dataclass(slots=True, frozen=True)
class _DemoFixture:
    """One Ligue 1 match, placed by its distance to today; a score means it is over."""

    days_ahead: int
    time: str
    home: str
    away: str
    channel: str
    score: tuple[int, int] | None = None


FIXTURES = (
    _DemoFixture(-1, "19:00", "RC Lens", "OGC Nice", "Ligue 1+", (2, 0)),
    _DemoFixture(-1, "21:05", "Paris Saint-Germain", "FC Metz", "Ligue 1+", (4, 1)),
    _DemoFixture(0, "17:00", "Stade Brestois", "Angers SCO", "Ligue 1+", (1, 1)),
    _DemoFixture(0, "21:00", RENNES, LYON, "beIN Sports 1"),
    _DemoFixture(1, "15:00", "LOSC Lille", "Toulouse FC", "Ligue 1+"),
    _DemoFixture(1, "20:45", "Olympique de Marseille", "AS Monaco", "Ligue 1+"),
)

# (name, short name, country code, team, points, wins)
DRIVERS = (
    ("Lucas Exemple", "Exemple", "gbr", "McLaren", 368, 8),
    ("Marco Démonte", "Démonte", "ned", "Red Bull", 351, 6),
    ("Théo Fictif", "Fictif", "fra", "Ferrari", 289, 3),
    ("Jan Modell", "Modell", "ger", "Mercedes", 244, 2),
    ("Paul Essai", "Essai", "fra", "Alpine", 121, 0),
)


@dataclass(slots=True, frozen=True)
class _DemoStory:
    """One invented article: its sport as the tile names it, the tab of that sport ("" without one), its age."""

    title: str
    source: str
    colours: str
    sport: str
    part: str = ""
    hours_ago: int = 3


HEADLINES = (
    _DemoStory("Rennes : le groupe retenu pour recevoir Lyon", "L’Équipe", "5a1d2b-e58a7b", "Ligue 1", "foot", 2),
    _DemoStory("La grille du prochain Grand Prix se précise", "Motorsport.com", "1d2f5a-7ba6e5", "Formule 1", "f1", 5),
    _DemoStory("Une finale en cinq sets pour ouvrir la saison", "RMC Sport", "1f4a33-8fd8a8", "Tennis", "", 6),
    _DemoStory(
        "Marseille met la pression sur le leader avant un mois de janvier chargé",
        "L’Équipe",
        "1f3f5a-8cc4e0",
        "Ligue 1",
        "foot",
        20,
    ),
    _DemoStory("Lucas Démo retrouve la cage dès samedi", "RMC Sport", "4a1f55-e09fe8", "MMA", "omnisports", 22),
    _DemoStory("Le Top 14 reprend avec un derby", "L’Équipe", "4a321f-d8b88f", "Rugby", "", 23),
    _DemoStory("Trois équipes en deux points", "RMC Sport", "2a1f55-b09fe8", "Premier League", "foot", 26),
    _DemoStory("Les Bleues s’imposent en relais", "Le Monde", "2b2f55-9fa8e8", "Sport", "", 28),
    _DemoStory(
        "Ce que les essais d’hiver ont appris aux ingénieurs d’Alpine",
        "Motorsport.com",
        "20406a-8cc4e2",
        "Formule 1",
        "f1",
        44,
    ),
)
FOOTBALL_STORIES = (
    _DemoStory("Le milieu rennais retrouve ses cadres avant Lyon", "RMC Sport", "551f22-e08c8f", "Ligue 1", "foot", 7),
    _DemoStory(
        "Mercato d’hiver : ce que cherchent les clubs français", "RMC Sport", "3a3a1f-d4d08a", "Ligue 1", "foot", 30
    ),
)
WORLD_STORIES = (
    _DemoStory("Liga : un but à la dernière seconde", "L’Équipe", "1f4a4a-8fd8d0", "Football", "foot", 25),
    _DemoStory(
        "Serie A : le champion d’automne se joue ce week-end, avec quatre prétendants",
        "RMC Sport",
        "20406a-8cc4e2",
        "Football",
        "foot",
        31,
    ),
    _DemoStory("Bundesliga : la trêve commence", "L’Équipe", "5a1f24-e28c8c", "Football", "foot", 33),
    _DemoStory(
        "Ligue des champions : le calendrier des huitièmes de finale et les affiches à suivre",
        "RMC Sport",
        "3a3a1f-d4d08c",
        "Ligue des champions",
        "foot",
        40,
    ),
    _DemoStory(
        "Les clubs anglais regardent vers la France", "RMC Sport", "2a1f55-b09fe8", "Premier League", "foot", 47
    ),
    _DemoStory("Coupe du Roi : un petit poucet en quarts", "L’Équipe", "1f4a4a-8fd8d0", "Football", "foot", 52),
)
OTHER_STORIES = (
    _DemoStory("Le marathon de Paris affiche complet", "Le Monde", "1f4a33-8fd8a8", "Sport", "", 30),
    _DemoStory("Trois Français dans le dernier carré", "RMC Sport", "4a321f-d8b88f", "Basket", "", 34),
)
RACE_STORIES = (
    _DemoStory("Théo Fictif : « La voiture a changé »", "Motorsport.com", "5a1f24-e28c8c", "Formule 1", "f1", 8),
    _DemoStory("Un nouvel aileron pour Ferrari", "Motorsport.com", "551f22-e08c8f", "Formule 1", "f1", 27),
)
FIGHT_STORIES = (
    _DemoStory("La carte complète de samedi à Paris", "RMC Sport", "2b2f55-9fa8e8", "MMA", "omnisports", 9),
    _DemoStory("« Je suis prêt pour cinq reprises »", "RMC Sport", "3a3a1f-d4d08a", "MMA", "omnisports", 29),
)


def _photo(colours: str) -> str:
    """The address of an invented photo, drawn by the capture server."""
    return f"/demo-photo/{colours}.svg"


def _moment(today: datetime.date, days_ahead: int, time: str) -> str:
    """The wire form of a moment: a day by its distance to today, and a time."""
    return f"{(today + datetime.timedelta(days=days_ahead)).isoformat()}T{time}"


def _links(today: datetime.date, title: str, stories: tuple[_DemoStory, ...]) -> dict[str, Any]:
    """An illustrated list of invented stories, their age counted from noon."""
    noon = datetime.datetime.combine(today, datetime.time(12))
    items = [
        LinkItem(
            title=story.title,
            url=f"https://example.org/{title}/{rank}",
            source=story.source,
            image=_photo(story.colours),
            sport=story.sport,
            part=story.part,
            published_at=(noon - datetime.timedelta(hours=story.hours_ago)).isoformat(timespec="minutes"),
        )
        for rank, story in enumerate(stories)
    ]
    return LinksBlock(title=title, items=items).to_dict()


def _side(system: str, players: str, missing: str) -> dict[str, Any]:
    """One team of the line-ups, its eleven from the goalkeeper to the attack."""
    return {"systeme": system, "joueurs": players.split(", "), "absents": missing.split(", ")}


def _match(today: datetime.date) -> dict[str, Any]:
    """The Rennes match of the day, with its probable line-ups and its reading."""
    names = (
        "1 Gardien, 2 Morvan, 4 Kerbrat, 5 Le Goff, 3 Tanguy, 6 Rival, 8 Cadiou, 10 Meneur, 7 Ailier, 9 Buteur, 11 Vif"
    )
    return {
        "type": "match",
        "domicile": RENNES,
        "exterieur": LYON,
        "logos": [CREST.format(169), CREST.format(167)],
        "suivie": RENNES,
        "competition": "Ligue 1",
        "date": today.isoformat(),
        "heure": "21:00",
        "quand": "Ce soir à 21 h",
        "rebours": "Aujourd'hui",
        "lieu": "Roazhon Park",
        "chaine": "beIN Sports 1",
        "image": _photo("123a2c-6fa8d8"),
        "forme": [{"issue": issue, "texte": text} for issue, text in (("V", "2-0"), ("N", "1-1"), ("V", "3-1"))],
        "compos": {
            "fiabilite": "probable",
            "source": "Rue des joueurs",
            "domicile": _side("4-3-3", names, "Perrin (genou), Salaün (suspendu)"),
            "exterieur": _side("4-2-3-1", names.replace("Le Goff", "Bellecour"), "Rhône (cuisse)"),
            "analyse": "Rennes presse haut chez lui et marque souvent dans la première demi-heure. Lyon répond en "
            "transition, surtout sur son côté gauche.",
            "cles": ["Le duel au milieu", "Les coups de pied arrêtés"],
        },
    }


def _ligue1(today: datetime.date) -> list[dict[str, Any]]:
    """The matchday then the standings of Ligue 1."""
    matches = [
        Ligue1Match(
            when=_moment(today, item.days_ahead, item.time),
            home=item.home,
            away=item.away,
            logos=[None, None],
            channel=item.channel,
            followed=RENNES in (item.home, item.away),
            state="fini" if item.score else "a_venir",
            **({"score": list(item.score)} if item.score else {}),
        ).to_dict()
        for item in FIXTURES
    ]
    rows = [
        Ligue1StandingRow(
            rank=rank,
            name=name,
            logo=None,
            points=won * POINTS_PER_WIN + drawn,
            played=won + drawn + lost,
            won=won,
            drawn=drawn,
            lost=lost,
            goals_for=scored,
            goals_against=conceded,
            goal_difference=scored - conceded,
            form=FORMS[rank % len(FORMS)],
            followed=name == RENNES,
        ).to_dict()
        for rank, (name, won, drawn, lost, scored, conceded) in enumerate(STANDINGS, 1)
    ]
    first, last = (today + datetime.timedelta(days=FIXTURES[index].days_ahead) for index in (0, -1))
    played = sum(1 for item in FIXTURES if item.score)
    return [
        Ligue1MatchdayBlock(MATCHDAY, MATCHDAYS, first.isoformat(), last.isoformat(), played, matches, "").to_dict(),
        Ligue1StandingsBlock(MATCHDAY, MATCHDAY - 1, rows, "").to_dict(),
    ]


def _france(today: datetime.date) -> dict[str, Any]:
    """The Bleus: two matches to come and three results."""

    def game(days: int, home: tuple[str, str], away: tuple[str, str], competition: str) -> dict[str, Any]:
        logos = [FLAG.format(home[1]), FLAG.format(away[1])]
        return FranceMatch(_moment(today, days, "20:45"), home[0], away[0], logos, competition, "").to_dict()

    france = ("France", "fra")
    upcoming = [
        {**game(92, france, ("Belgique", "bel"), "Match amical"), "chaine": "TF1"},
        {**game(96, ("Portugal", "por"), france, "Match amical"), "chaine": "TF1"},
    ]
    recent = [
        {**game(-35, france, ("Italie", "ita"), "Ligue des nations"), "score": [2, 1], "issue": "Victoire"},
        {**game(-38, ("Espagne", "esp"), france, "Ligue des nations"), "score": [1, 1], "issue": "Nul"},
        {**game(-70, france, ("Croatie", "cro"), "Ligue des nations"), "score": [3, 0], "issue": "Victoire"},
    ]
    return FranceBlock(upcoming, recent, "").to_dict()


def _formula_one(today: datetime.date) -> dict[str, Any]:
    """Formula 1: the weekend to come, the last podium and the championship."""
    drivers = [
        {
            "rang": rank,
            "nom": name,
            "court": short,
            "drapeau": FLAG.format(country),
            "ecurie": team,
            "points": points,
            "victoires": wins,
        }
        for rank, (name, short, country, team, points, wins) in enumerate(DRIVERS, 1)
    ]
    sessions = (
        ("Essais libres 1", 2, "13:30"),
        ("Essais libres 2", 2, "17:00"),
        ("Essais libres 3", 3, "12:30"),
        ("Qualifications", 3, "16:00"),
        ("Course", 4, "15:00"),
    )
    following = [
        GrandPrix("Grand Prix du Qatar", _moment(today, 11, "17:00"), ROUND + 1, FLAG.format("qat"), "Losail"),
        GrandPrix("Grand Prix d’Abou Dabi", _moment(today, 18, "14:00"), ROUND + 2, FLAG.format("uae"), "Yas Marina"),
    ]
    podium = [drivers[2], drivers[0], drivers[1]]
    return FormulaOneBlock(
        rounds=ROUNDS,
        next_race={
            **GrandPrix(
                "Grand Prix du Brésil", _moment(today, 4, "15:00"), ROUND, FLAG.format("bra"), "Interlagos, São Paulo"
            ).to_dict(),
            "seances": [
                GrandPrixSession(
                    name, _moment(today, days, time), **({"is_race": True} if name == "Course" else {})
                ).to_dict()
                for name, days, time in sessions
            ],
        },
        following=[race.to_dict() for race in following],
        last_race=LastGrandPrix(
            "Grand Prix du Mexique", _moment(today, -10, "21:00"), ROUND - 1, FLAG.format("mex"), podium
        ).to_dict(),
        standings=DriverStandings(ROUND - 1, drivers).to_dict(),
    ).to_dict()


def _fighter(name: str, country: str, label: str) -> dict[str, Any]:
    """An invented fighter, with the flag of a real country."""
    identity = {
        "nom": name,
        "court": name.split()[-1],
        "drapeau": FLAG.format(country),
        "francais": country == "fra",
    }
    return Fighter(identity, label).to_dict()


def _mma(today: datetime.date) -> dict[str, Any]:
    """MMA: tonight's evening, a later one and two results."""
    morel, carter = _fighter("Thibault Morel", "fra", "France"), _fighter("Jay Carter", "usa", "États-Unis")
    delorme, balan = _fighter("Karim Delorme", "fra", "France"), _fighter("Andrei Balan", "rou", "Roumanie")
    vasseur, ashdown = _fighter("Hugo Vasseur", "fra", "France"), _fighter("Peter Ashdown", "eng", "Angleterre")
    start, later = _moment(today, 3, "21:00"), _moment(today, 17, "04:00")
    bouts = [
        MmaBout(start, "poids coqs", True, True, [morel, carter]).to_dict(),
        MmaBout(start, "poids mi-moyens", False, False, [delorme, balan]).to_dict(),
        MmaBout(start, "poids moyens", False, False, [vasseur, ashdown]).to_dict(),
    ]
    later_bouts = [MmaBout(later, "poids légers", True, True, [carter, balan]).to_dict()]
    evenings = [
        MmaEvening("PFL", "PFL Paris", start, FLAG.format("fra"), "Arena Démo, Paris", "RMC Sport 2", bouts, 6),
        MmaEvening("UFC", "UFC Démo", later, FLAG.format("usa"), "Las Vegas", "RMC Sport 2", later_bouts, 9),
    ]
    past = _moment(today, -11, "22:00")
    results = [
        MmaResult("UFC Exemple", past, "poids moyens", False, True, "KO", 2, "3:12", [vasseur, carter]),
        MmaResult("UFC Exemple", past, "poids légers", False, True, "décision", 3, "5:00", [balan, delorme]),
    ]
    return MmaBlock([item.to_dict() for item in evenings], [item.to_dict() for item in results], "").to_dict()


DEMO_BET_ANALYSIS = (
    "**Le prix.** Betclic paie un peu plus que la référence.\n\n"
    "**Lecture foot.** L'équipe qui reçoit reste sur trois victoires, l'autre voyage sans son buteur."
)


def _bet(teams: tuple[str, str], verdict: str, odds: float, fair: float, kickoff: str) -> dict[str, Any]:
    """One invented bet: its odds against the fair ones."""
    return BetItem(
        label="Cote favorable" if verdict == "favorable" else "Cote correcte",
        verdict=verdict,
        title=f"{teams[0]} - {teams[1]} : {teams[0]} gagne",
        bet=f"{teams[0]} gagne",
        teams=list(teams),
        kickoff=kickoff,
        odds=odds,
        operator="Betclic",
        other_odds=[["Winamax", round(odds - 0.05, 2)]],
        fair_odds=fair,
        gap=round(odds / fair - 1, 3),
        probability=round(1 / fair, 3),
        confidence="moyenne",
        reference="Pinnacle",
        summary="La cote relevée dépasse la cote juste." if odds > fair else "Le prix suit la référence.",
        to_check="À vérifier : les compositions, vers 20 h.",
        bullets=[],
        analysis=DEMO_BET_ANALYSIS,
        calculation=["Source : Pinnacle, relevée à 9 h", f"Cote juste : {fair}".replace(".", ",")],
        source="Betclic, Winamax, Pinnacle",
        date=kickoff[:10],
        url="https://example.org/",
    ).to_dict()


def _bets(today: datetime.date) -> dict[str, Any]:
    """The bets of the evening: one worth reading, one fair."""
    evening = _moment(today, 0, "21:00")
    items = [
        _bet((RENNES, LYON), "favorable", 2.15, 2.02, evening),
        _bet(("Inter", "Naples"), "correcte", 1.9, 1.92, evening),
    ]
    items[0]["logos"] = [CREST.format(169), CREST.format(167)]
    items[1]["logos"] = [CREST.format(110), CREST.format(114)]
    header = BetsHeader("Une cote intéressante ce soir", "Rennes gagne à 2,15", "bon")
    return BetsBlock("", items, "Aucun match à proposer.", "", [0.02, 0.05], header).to_dict()


def _tv(today: datetime.date) -> dict[str, Any]:
    """The TV guide of tonight and tomorrow."""
    rows = (
        (0, "Football", "Rennes / Lyon", "Ligue 1, 17e journée", "21:00", "beIN Sports 1"),
        (0, "Football", "Inter / Naples", "Serie A", "20:45", "DAZN"),
        (0, "Rugby", "Toulouse / Bordeaux", "Top 14", "21:05", "Canal+"),
        (1, "Football", "Marseille / Monaco", "Ligue 1, 17e journée", "20:45", "Ligue 1+"),
        (1, "Tennis", "Finale du tournoi Démo", "Tournoi Démo", "18:30", "Eurosport 1"),
    )
    names = ("sport", "titre", "sous_titre", "heure", "chaine")
    days = [
        TvDay(
            date_iso=(today + datetime.timedelta(days=ahead)).isoformat(),
            label=label,
            items=[dict(zip(names, row[1:], strict=True)) for row in rows if row[0] == ahead],
        ).to_dict()
        for ahead, label in enumerate(("Ce soir", "Demain"))
    ]
    return {"type": "tv", "titre": "Programme TV", "jours": days}


def demo_sport_theme(today: datetime.date) -> dict[str, Any]:
    """The whole « Sport » tab for the given day, in the wire form, its blocks shared out as on the real page."""
    reading = AnalysisBlock(
        eyebrow="Lecture du jour",
        title="Rennes joue le top 4 ce soir",
        points=[
            AnalysisPoint("neutre", "Enjeu.", "Une victoire met Rennes à deux points du podium", icon="rk-cible"),
            AnalysisPoint("neutre", "Forme.", "Deux victoires et un nul sur trois matchs", icon="rk-eclair"),
            AnalysisPoint("neutre", "Absents.", "Perrin et Salaün manquent en défense", icon="personne"),
        ],
    )
    blocks = [
        _match(today),
        *_ligue1(today),
        _france(today),
        _formula_one(today),
        _links(today, "Actu Formule 1", RACE_STORIES),
        reading.to_dict(),
        _mma(today),
        _links(today, "Actu MMA", FIGHT_STORIES),
        _links(today, "À la une", HEADLINES),
        _links(today, "Football international", WORLD_STORIES),
        _tv(today),
        _links(today, "Sport, toutes disciplines", OTHER_STORIES),
        _bets(today),
        _links(today, "À lire · Football", FOOTBALL_STORIES),
    ]
    theme = Theme(id="foot", title="Sport", blocks=blocks).to_dict()
    assign_sport_parts(theme)
    return theme
