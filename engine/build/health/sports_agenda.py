"""France football, Formula 1, MMA, Ligue 1, official match sync, and Sport tab ordering."""

from __future__ import annotations

import datetime
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build.context import CONFIG, DAY_DATA, INCIDENTS, WEB_DATA
from build.formatters import HH_MM_LENGTH, ISO_DATE_LENGTH
from build.health.sport_models import (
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
    SportKpi,
)
from build.health.sports_logos import (
    CITIES_EN_TO_FR,
    COMPETITIONS_EN,
    COUNTRIES_EN_TO_FR,
    _ligue1_data,
    grand_prix_name,
    relative_day,
    team_logo,
)
from build.store_incidents import report_store_failure
from build.wire_fields import OMITTED
from core.clubs import followed_teams
from core.models import TwoColumnBlock
from core.owner import owner
from core.paths import store_path

OPPONENT_PREFIX_LENGTH = 4  # leading letters of an opponent name used to match it across sources
MAX_EVENTS_SHOWN = 4  # MMA events listed in the sports tab
MAX_RESULTS_SHOWN = 3  # results listed in the sports tab
MIN_SHORT_LABEL_LENGTH = 4  # a short name shorter than this is not used as a label
MAX_UPCOMING_GRAND_PRIX = 3  # grands prix listed after the next one

MMA_CATEGORIES = {
    "heavyweight": "poids lourds",
    "light heavyweight": "poids mi-lourds",
    "middleweight": "poids moyens",
    "welterweight": "poids mi-moyens",
    "lightweight": "poids légers",
    "featherweight": "poids plumes",
    "bantamweight": "poids coqs",
    "flyweight": "poids mouches",
    "strawweight": "poids pailles",
    "catch weight": "poids négocié",
    "catchweight": "poids négocié",
    "open weight": "toutes catégories",
}

MMA_METHODS = [
    (r"^decision\s*-\s*unanimous", "décision unanime"),
    (r"^decision\s*-\s*split", "décision partagée"),
    (r"^decision\s*-\s*majority", "décision majoritaire"),
    (r"^decision", "décision"),
    (r"^submission", "soumission"),
    (r"^ko|^tko", "KO"),
    (r"^draw", "match nul"),
    (r"^no contest", "sans décision"),
    (r"disqualif|^dq", "disqualification"),
    (r"doctor", "arrêt médical"),
]

MMA_MOVES = {
    "rear naked choke": "étranglement arrière",
    "guillotine choke": "guillotine",
    "guillotine": "guillotine",
    "arm triangle": "triangle de bras",
    "triangle choke": "triangle",
    "armbar": "clé de bras",
    "kimura": "kimura",
    "anaconda choke": "étranglement anaconda",
    "d'arce choke": "étranglement d'arce",
    "heel hook": "clé de talon",
    "kneebar": "clé de genou",
    "punch": "coup de poing",
    "punches": "coups de poing",
    "kick": "coup de pied",
    "head kick": "coup de pied à la tête",
    "knee": "coup de genou",
    "knees": "coups de genou",
    "elbow": "coup de coude",
    "elbows": "coups de coude",
    "slam": "projection",
}

# Display order of the Sport tab, what matters most to the owner first. Figures, the club's match and line-ups, Ligue 1,
# Bleus, Formula 1 then its news, the day's reading, MMA; then the news, international football, other sports, evening
# betting, readings and notes. Lower ranks come first.
RANK_KPIS = 0
RANK_CLUB_MATCH = 1  # the match card and its line-ups
RANK_LIGUE1 = 2
RANK_BLEUS = 3
RANK_F1 = 4
RANK_F1_NEWS = 5
RANK_DAY_READING = 6
RANK_MMA = 7
RANK_NEWS_HEADLINES = 8
RANK_INTERNATIONAL_FOOTBALL = 9
RANK_TV = 10
RANK_OTHER_SPORTS = 11
RANK_EVENING_BETTING = 12
RANK_READINGS = 13
RANK_UNLISTED_SECONDARY = 13.5  # a secondary block no rule above knows: just after the readings
RANK_SPORT_TV = 14  # the guide of one sport is long: after the rest of its part
RANK_NOTES = 15

_PRIMARY_SPORT_RANKS: dict[str, float] = {
    "kpis": RANK_KPIS,
    "match": RANK_CLUB_MATCH,
    "bleus": RANK_BLEUS,
    "f1": RANK_F1,
    "tv": RANK_TV,
    "analyse": RANK_DAY_READING,
    "mma": RANK_MMA,
}

SECONDS_PER_DAY = 86400
PODIUM_SIZE = 3
F1_STANDINGS_SHOWN = 5  # drivers listed in the standings card
MMA_TV_BEFORE_HOURS = 2  # a TV listing counts for an MMA evening from this long before the first bout
MMA_TV_AFTER_HOURS = 10  # ... until this long after it
SPORT_STORE_MAX_AGE_DAYS = 3  # sport-agenda.json and foot-l1.json older than this are ignored
MATCH_CARD_HORIZON_DAYS = 14  # a followed club's match card is added within this many days
BLEUS_MATCHES_SHOWN = 3  # upcoming and last France matches listed in the Bleus card
LAST_MATCH_KPI_DAYS = 4  # the 'Dernier match' KPI is kept for this many days
BLEUS_LIVE_GRACE_HOURS = 2  # a France match stays 'upcoming' this long after kickoff
F1_LIVE_GRACE_HOURS = 3  # a grand prix stays 'upcoming' this long after the start
MMA_LIVE_GRACE_HOURS = 10  # an MMA event stays 'upcoming' this long after the start
MMA_RESULTS_DAYS = 21  # MMA results older than this are dropped
MMA_BOUTS_SHOWN = 4  # bouts listed per event card
_UNCERTAIN_KICKOFF_TIME_RE = re.compile(r"\b\d{1,2} ?h ?\d{0,2}\b")
_UNCERTAIN_KICKOFF_HINT_RE = re.compile(
    r"confirmer|autre site|un autre site|diverg|incertain|selon les sources|à vérifier",
    re.I,
)


@dataclass(slots=True)
class _OfficialMatchContext:
    """Normalized upcoming/last match metadata from official LFP data for one followed club."""

    team: str
    nxt: dict[str, Any]
    last: dict[str, Any] | None
    when: str
    match_date: datetime.date
    delta_days: int
    countdown: str
    channels: str
    followed_home: bool
    source: str | None
    league: str = "Ligue 1"


def _load_fresh_store_json(filename: str, max_age_days: int) -> dict[str, Any] | None:
    """Load a store JSON file when present, valid, and fresher than `max_age_days`."""
    try:
        data = json.loads(store_path(filename).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None  # the collector has not written this store yet
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "foot", filename, "Agenda sportif", error)
        return None
    recorded = datetime.datetime.fromisoformat(data.get("releve_a", "2000-01-01T00:00"))
    if (datetime.datetime.now() - recorded).total_seconds() > max_age_days * SECONDS_PER_DAY:
        return None
    return data


def bleus_channel(kickoff: str, opponent: str) -> str | None:
    """Return TV channel for a France national team match from the TV guide if present."""
    lfp = _ligue1_data()
    opp_key = max(lfp.name_words(opponent), key=len, default="")[:OPPONENT_PREFIX_LENGTH]
    for tv_day in (WEB_DATA.get("tv") or {}).get("jours") or []:
        if tv_day.get("date") != kickoff[:ISO_DATE_LENGTH]:
            continue
        for item in tv_day.get("items") or []:
            title_words = " ".join(lfp.name_words(item.get("titre", "")))
            if (
                item.get("sport") == "Football"
                and opp_key
                and re.search(r"\bfrance\b", title_words)
                and opp_key in title_words
                and not re.search(
                    r"fémin|feminin|espoirs|\bu ?\d{2}\b|futsal|plage",
                    f"{item.get('titre', '')} {item.get('sous_titre', '')}",
                    re.I,
                )
            ):
                return item.get("chaine")
    return None


def _local_iso(lfp: Any, iso: str) -> str:
    """ISO instant converted to Paris time, minute precision."""
    return lfp.to_paris_time(iso).strftime("%Y-%m-%dT%H:%M")


def _format_bleus_match(lfp: Any, match: dict[str, Any]) -> dict[str, Any]:
    """Wire entry of a France national team match, with French country names."""

    def fr_country(name: str) -> str:
        """French name of a national team, the English name when unknown."""
        return COUNTRIES_EN_TO_FR.get(name, name)

    return FranceMatch(
        when=_local_iso(lfp, match["debut"]),
        home=fr_country(match.get("domicile") or ""),
        away=fr_country(match.get("exterieur") or ""),
        logos=match.get("logos")
        or [
            team_logo("football", match.get("domicile") or ""),
            team_logo("football", match.get("exterieur") or ""),
        ],
        competition=COMPETITIONS_EN.get(match.get("competition"), match.get("competition") or ""),
        place=", ".join(
            x for x in (match.get("lieu"), CITIES_EN_TO_FR.get(match.get("ville"), match.get("ville"))) if x
        ),
    ).to_dict()


def _upcoming_bleus(lfp: Any, ag: dict[str, Any], now: datetime.datetime) -> list[dict[str, Any]]:
    """Upcoming France matches (still running within 2 h), with the TV channel when known."""
    upcoming: list[dict[str, Any]] = []
    for match in ag.get("a_venir") or []:
        if not match.get("debut") or lfp.parse_instant(match["debut"]) < now - datetime.timedelta(
            hours=BLEUS_LIVE_GRACE_HOURS
        ):
            continue
        entry = _format_bleus_match(lfp, match)
        opponent = entry["exterieur"] if entry["domicile"] == "France" else entry["domicile"]
        channel = bleus_channel(entry["quand"], opponent)
        if channel:
            entry["chaine"] = channel
        upcoming.append(entry)
    return upcoming


def _recent_bleus(lfp: Any, ag: dict[str, Any]) -> list[dict[str, Any]]:
    """Recent France results with score and outcome (matches without a valid score are skipped)."""
    recent: list[dict[str, Any]] = []
    for match in ag.get("derniers") or []:
        try:
            score = [int(match["score"][0]), int(match["score"][1])]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        entry = _format_bleus_match(lfp, match)
        gf, ga = (score[0], score[1]) if entry["domicile"] == "France" else (score[1], score[0])
        entry.update({"score": score, "issue": "Victoire" if gf > ga else "Nul" if gf == ga else "Défaite"})
        recent.append(entry)
    return recent


def bleus_agenda_block(
    ag: dict[str, Any],
    now: datetime.datetime,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Build 'Les Bleus' block and KPI from ESPN sport-agenda data."""
    lfp = _ligue1_data()
    upcoming = _upcoming_bleus(lfp, ag, now)
    recent = _recent_bleus(lfp, ag)
    if not upcoming and not recent:
        return None, None
    kpi = None
    if upcoming:
        nxt = upcoming[0]
        dt = datetime.datetime.fromisoformat(nxt["quand"])
        hour_str = lfp.french_hour(dt.strftime("%H:%M"))
        kpi = SportKpi(
            label="Les Bleus",
            value=relative_day(dt.date(), dt.strftime("%H:%M")),
            note=f"{nxt['domicile']} - {nxt['exterieur']}, {hour_str} · {nxt['competition']}",
            logos=nxt["logos"],
        ).to_dict()
    block = FranceBlock(
        upcoming=upcoming[:BLEUS_MATCHES_SHOWN],
        recent=recent[:BLEUS_MATCHES_SHOWN],
        note=(
            "Matchs et résultats de l'équipe de France relevés sur ESPN à chaque actualisation, sans IA, "
            "à l'heure de Paris. La chaîne vient du programme TV, quand il couvre le jour du match."
        ),
    ).to_dict()
    return block, kpi


def _format_grand_prix(lfp: Any, race: dict[str, Any]) -> dict[str, Any]:
    """Wire entry of a Formula 1 grand prix."""
    return GrandPrix(
        name=grand_prix_name(race.get("nom")),
        when=_local_iso(lfp, race["debut"]),
        round=race.get("manche"),
        flag=race.get("drapeau"),
        place=", ".join(
            x for x in (race.get("circuit"), CITIES_EN_TO_FR.get(race.get("ville"), race.get("ville"))) if x
        ),
    ).to_dict()


def _f1_next_race(
    lfp: Any, nxt: dict[str, Any], upcoming: list[dict[str, Any]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """`(next_race_entry, kpi)` for the next grand prix, with its session timetable."""
    dt = lfp.to_paris_time(nxt["debut"])
    entry = {
        **_format_grand_prix(lfp, nxt),
        "seances": [
            GrandPrixSession(name=s["nom"], when=_local_iso(lfp, s["debut"])).to_dict()
            for s in nxt.get("seances") or []
            if s.get("debut")
        ]
        + [GrandPrixSession(name="Course", when=_local_iso(lfp, nxt["debut"]), is_race=True).to_dict()],
    }
    kpi = SportKpi(
        label="Prochain GP",
        value=relative_day(dt.date(), dt.strftime("%H:%M")),
        note=f"{grand_prix_name(nxt.get('nom'))}, {lfp.french_hour(dt.strftime('%H:%M'))}",
        logos=[nxt["drapeau"]] if nxt.get("drapeau") else [],
    ).to_dict()
    return entry, kpi


def _f1_last_race(lfp: Any, last_gp: dict[str, Any]) -> dict[str, Any] | None:
    """Last grand prix with its podium, or None when unknown."""
    podium = last_gp.get("resultats") or [{"nom": n, "court": n.split()[-1]} for n in last_gp.get("podium") or []]
    if not (podium and last_gp.get("debut")):
        return None
    return LastGrandPrix(
        name=grand_prix_name(last_gp.get("nom")),
        when=_local_iso(lfp, last_gp["debut"]),
        round=last_gp.get("manche"),
        flag=last_gp.get("drapeau"),
        podium=podium[:PODIUM_SIZE],
    ).to_dict()


def _f1_standings(standings: dict[str, Any]) -> dict[str, Any] | None:
    """Top-5 drivers plus the best French driver, or None without standings."""
    if not standings.get("pilotes"):
        return None
    top5 = standings["pilotes"][:F1_STANDINGS_SHOWN]
    french = next((p for p in standings["pilotes"] if p.get("francais")), None)
    return DriverStandings(
        round=standings.get("manche"), drivers=top5 + ([french] if french and french not in top5 else [])
    ).to_dict()


def f1_agenda_block(ag: dict[str, Any], now: datetime.datetime) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Build 'Formule 1' block and 'Prochain GP' KPI from Jolpica sport-agenda data."""
    lfp = _ligue1_data()
    races = [c for c in ag.get("courses") or [] if c.get("debut")]
    upcoming = [c for c in races if lfp.parse_instant(c["debut"]) > now - datetime.timedelta(hours=F1_LIVE_GRACE_HOURS)]

    block = FormulaOneBlock(rounds=len(races))
    kpi = None
    if upcoming:
        block.next_race, kpi = _f1_next_race(lfp, upcoming[0], upcoming)
        block.following = [_format_grand_prix(lfp, x) for x in upcoming[1 : 1 + MAX_UPCOMING_GRAND_PRIX]]
    last_race = _f1_last_race(lfp, ag.get("dernier") or {})
    if last_race:
        block.last_race = last_race
    standings = _f1_standings(ag.get("classement") or {})
    if standings:
        block.standings = standings
    if all(part is OMITTED for part in (block.next_race, block.last_race, block.standings)):
        return None, None
    block.note = (
        "Calendrier, horaires des séances, podium et classement relevés sur Jolpica "
        "(successeur d'Ergast) à chaque actualisation, sans IA, à l'heure de Paris."
    )
    return block.to_dict(), kpi


def mma_category(weight_class: str | None) -> str:
    """Translate an English MMA weight class to French."""
    is_women = bool(re.match(r"women'?s\s+", weight_class or "", re.I))
    base = MMA_CATEGORIES.get(re.sub(r"^women'?s\s+", "", weight_class or "", flags=re.I).strip().lower())
    return (base + (" féminins" if is_women else "")) if base else (weight_class or "")


def mma_event(event_title: str | None) -> str:
    """Format an MMA event title: 'UFC 335: Oliveira vs. Lopes' -> 'UFC 335 : Oliveira – Lopes'."""
    return re.sub(r"\s+vs\.?\s+", " – ", re.sub(r"\s*:\s*", " : ", event_title or "", count=1))


def strip_accents_mma(text: str | None) -> str:
    """Return lowercased ASCII text stripped of diacritics for MMA matching."""
    return "".join(c for c in unicodedata.normalize("NFD", (text or "").lower()) if unicodedata.category(c) != "Mn")


def mma_channel(event_evening: dict[str, Any]) -> str | None:
    """Return TV channel broadcasting a live MMA event from the TV guide if present."""
    lfp = _ligue1_data()
    start = lfp.to_paris_time(event_evening["debut"]).replace(tzinfo=None)
    names = [event_evening["org"].lower()] + [
        strip_accents_mma(g["court"])
        for c in event_evening["combats"]
        for g in c["combattants"]
        if len(g.get("court") or "") >= MIN_SHORT_LABEL_LENGTH
    ]
    for tv_day in (WEB_DATA.get("tv") or {}).get("jours") or []:
        for item in tv_day.get("items") or []:
            try:
                slot = datetime.datetime.fromisoformat(f"{tv_day['date']}T{item['heure'][:HH_MM_LENGTH]}")
            except (KeyError, ValueError):
                continue
            blob = strip_accents_mma(" ".join(str(item.get(k) or "") for k in ("titre", "sous_titre", "desc")))
            if (
                item.get("sport") == "MMA"
                and start - datetime.timedelta(hours=MMA_TV_BEFORE_HOURS)
                <= slot
                <= start + datetime.timedelta(hours=MMA_TV_AFTER_HOURS)
                and any(re.search(r"\b" + re.escape(n) + r"\b", blob) for n in names)
            ):
                return item.get("chaine")
    return None


def _order_fighters(bout: dict[str, Any], followed: set[str]) -> list[dict[str, Any]]:
    """Fighters of a bout, French and followed ones first."""
    return sorted(
        bout["combattants"],
        key=lambda g: (not g.get("francais"), strip_accents_mma(g["nom"]) not in followed),
    )


def _format_fighter(fighter: dict[str, Any]) -> dict[str, Any]:
    """Wire entry of a fighter, with the country name in French."""
    return Fighter(
        identity={k: fighter.get(k) for k in ("nom", "court", "drapeau", "francais")},
        country=COUNTRIES_EN_TO_FR.get(fighter.get("pays"), fighter.get("pays")),
    ).to_dict()


def _format_bout(lfp: Any, bout: dict[str, Any], followed: set[str]) -> dict[str, Any]:
    """Wire entry of an upcoming bout."""
    return MmaBout(
        when=_local_iso(lfp, bout["debut"]),
        category=mma_category(bout.get("categorie")),
        title_fight=bool(bout.get("titre")),
        main_event=bool(bout.get("principal")),
        fighters=[_format_fighter(g) for g in _order_fighters(bout, followed)],
    ).to_dict()


def _upcoming_mma_events(
    lfp: Any, ag: dict[str, Any], now: datetime.datetime, followed: set[str]
) -> list[dict[str, Any]]:
    """Upcoming MMA events (still running within 10 h) with their first bouts and TV channel."""
    events: list[dict[str, Any]] = []
    for ev in ag.get("evenements") or []:
        if (
            not ev.get("debut")
            or lfp.parse_instant(ev["debut"]) < now - datetime.timedelta(hours=MMA_LIVE_GRACE_HOURS)
            or not ev.get("combats")
        ):
            continue
        bouts = [_format_bout(lfp, c, followed) for c in ev["combats"]]
        events.append(
            MmaEvening(
                org=ev.get("org") or "",
                name=mma_event(ev.get("nom")),
                when=min(c["quand"] for c in bouts),
                flag=ev.get("drapeau"),
                place=", ".join(
                    x for x in (ev.get("lieu"), CITIES_EN_TO_FR.get(ev.get("ville"), ev.get("ville"))) if x
                ),
                channel=mma_channel(ev),
                bouts=bouts[:MMA_BOUTS_SHOWN],
                others=max(0, len(bouts) - MMA_BOUTS_SHOWN),
            ).to_dict()
        )
    return events


def _mma_result(lfp: Any, event: dict[str, Any], bout: dict[str, Any], followed: set[str]) -> dict[str, Any] | None:
    """Wire entry of a finished bout, None when the result is incomplete."""
    res, fighters = bout.get("resultat") or {}, bout["combattants"]
    if not res.get("methode") or len(fighters) != 2:
        return None
    winner = next((x for x in fighters if x.get("vainqueur")), None)
    method = next((fr for pat, fr in MMA_METHODS if re.search(pat, res["methode"], re.I)), None)
    move = MMA_MOVES.get((res.get("detail") or "").strip().lower())
    ordered = [winner, next(x for x in fighters if x is not winner)] if winner else _order_fighters(bout, followed)
    return MmaResult(
        evening=mma_event((event.get("nom") or "").split(":")[0]),
        when=_local_iso(lfp, bout.get("debut") or event["debut"]),
        category=mma_category(bout.get("categorie")),
        title_fight=bool(bout.get("titre")),
        has_winner=bool(winner),
        method=(method or "") + (f" ({move})" if method and move else ""),
        round=res.get("reprise") if method not in ("match nul", "sans décision") else None,
        time=res.get("temps"),
        fighters=[_format_fighter(x) for x in ordered],
    ).to_dict()


def _recent_mma_results(
    lfp: Any, ag: dict[str, Any], now: datetime.datetime, followed: set[str]
) -> list[dict[str, Any]]:
    """Results of the last 21 days, newest first."""
    results: list[dict[str, Any]] = []
    for ev in ag.get("resultats") or []:
        if not ev.get("debut") or lfp.parse_instant(ev["debut"]) < now - datetime.timedelta(days=MMA_RESULTS_DAYS):
            continue
        for bout in ev.get("combats") or []:
            result = _mma_result(lfp, ev, bout, followed)
            if result:
                results.append(result)
    results.sort(key=lambda x: x["quand"], reverse=True)
    return results


def mma_agenda_block(ag: dict[str, Any], now: datetime.datetime) -> dict[str, Any] | None:
    """Build 'MMA' block (upcoming UFC/PFL events and recent results) from ESPN sport-agenda data."""
    lfp = _ligue1_data()
    followed = {strip_accents_mma(n) for n in ag.get("suivis") or []}
    events = _upcoming_mma_events(lfp, ag, now, followed)
    results = _recent_mma_results(lfp, ag, now, followed)
    if not events and not results:
        return None
    return MmaBlock(
        evenings=events[:MAX_EVENTS_SHOWN],
        results=results[:MAX_RESULTS_SHOWN],
        note=(
            "Soirées de l'UFC et du PFL relevées sur ESPN à chaque actualisation (toutes les deux heures), "
            "sans IA, à l'heure de Paris. Un combat est retenu quand un Français y combat, ou un combattant "
            "suivi (liste de collecte-foot.py, complétée par la config foot.mma_suivis), quand un titre est "
            "en jeu, ou pour le combat principal et le co-principal d'un UFC numéroté. "
            "La chaîne vient du programme TV, quand il a le direct."
        ),
    ).to_dict()


def _ligue1_match_entry(
    lfp: Any, match: dict[str, Any], is_followed: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    """Wire entry of one Ligue 1 match (state, score, minute)."""
    dt = lfp.to_paris_time(match["debut"])
    finished, live = match["etat"] == "fullTime", bool(match.get("en_direct"))
    entry = Ligue1Match(
        when=dt.strftime("%Y-%m-%dT%H:%M"),
        home=match["domicile"]["court"],
        away=match["exterieur"]["court"],
        logos=[match["domicile"].get("logo"), match["exterieur"].get("logo")],
        channel=", ".join(match.get("chaines") or []),
        followed=is_followed(match["domicile"]) or is_followed(match["exterieur"]),
        state="fini" if finished else "direct" if live else "a_venir",
    )
    score = [match["domicile"].get("score"), match["exterieur"].get("score")]
    if (finished or live) and all(isinstance(v, int) for v in score):
        entry.score = score
    if live and match.get("minute"):
        entry.minute = str(match["minute"])
    return entry.to_dict()


def _ligue1_standing_rows(
    table: list[dict[str, Any]], is_followed: Callable[[dict[str, Any]], bool]
) -> list[dict[str, Any]]:
    """Wire rows of the Ligue 1 standings table."""
    return [
        Ligue1StandingRow(
            rank=row["rang"],
            name=row["club"]["court"],
            logo=row["club"].get("logo"),
            points=row["points"],
            played=row["joues"],
            won=row.get("v"),
            drawn=row.get("n"),
            lost=row.get("d"),
            goals_for=row.get("buts"),
            goals_against=row.get("encaisses"),
            goal_difference=row["diff"],
            form=row["forme"],
            followed=is_followed(row["club"]),
        ).to_dict()
        for row in table
    ]


def ligue1_block() -> dict[str, Any] | None:
    """The matchday and the standings, side by side, of the league in foot-l1.json: Ligue 1, or the club's."""
    lfp = _ligue1_data()
    official = _load_fresh_store_json("foot-l1.json", max_age_days=SPORT_STORE_MAX_AGE_DAYS)
    if official is None:
        return None
    by_day: dict[Any, list[dict[str, Any]]] = {}
    for match in official.get("matchs") or []:
        by_day.setdefault(match.get("journee"), []).append(match)
    active = [n for n in sorted(k for k in by_day if k) if any(m["etat"] != "fullTime" for m in by_day[n])]
    if not active:
        return None
    matchday = active[0]
    followed = followed_teams(CONFIG)

    def is_followed(club: dict[str, Any]) -> bool:
        """True when the club is one of the followed teams."""
        return any(lfp.is_same_team(q, club) for q in followed)

    matches = [_ligue1_match_entry(lfp, m, is_followed) for m in sorted(by_day[matchday], key=lambda x: x["debut"])]
    table = official.get("classement") or []
    rows = _ligue1_standing_rows(table, is_followed)
    days = sorted({x["quand"][:ISO_DATE_LENGTH] for x in matches})
    note = (
        "Calendrier, scores et chaînes de la Ligue de Football Professionnel (ligue1.com), relevés à chaque "
        "actualisation, à l'heure de Paris. Le classement est recalculé sur les scores des matchs terminés "
        "(points, puis différence de buts, puis buts marqués) ; la forme est celle des cinq derniers matchs. Sans IA."
    )
    matches_block = Ligue1MatchdayBlock(
        matchday=matchday,
        matchdays=official.get("journees") or 0,
        first_day=days[0],
        last_day=days[-1],
        played=sum(x["etat"] == "fini" for x in matches),
        matches=matches,
        note=note,
        title=lfp.league_name(official),
    ).to_dict()
    if not rows:
        return matches_block
    standings_block = Ligue1StandingsBlock(
        matchday=matchday,
        after_played=min((row["joues"] for row in table), default=0),
        rows=rows,
        note=note,
        league=str(official.get("ligue") or ""),
    ).to_dict()
    return TwoColumnBlock(blocks=[matches_block, standings_block]).to_dict()


def official_sport_agenda(theme: dict[str, Any]) -> None:
    """Inject France football, F1, and MMA blocks and KPIs from sport-agenda.json into the Sport tab."""
    ag = _load_fresh_store_json("sport-agenda.json", max_age_days=SPORT_STORE_MAX_AGE_DAYS)
    if ag is None:
        return
    now = datetime.datetime.now(datetime.UTC)
    bleus, kpi_bleu = bleus_agenda_block(ag.get("bleus") or {}, now)
    f1, kpi_gp = f1_agenda_block(ag.get("f1") or {}, now)
    mma = mma_agenda_block(ag.get("mma") or {}, now)
    kpis = {k["libelle"]: k for k in (kpi_bleu, kpi_gp) if k}
    theme["blocs"] = [
        b
        for b in theme["blocs"]
        if not (
            b.get("type") in ("bleus", "f1", "mma")
            or (b.get("type") == "table" and re.search(r"bleus|formule", b.get("titre") or "", re.I))
        )
    ] + [b for b in (bleus, f1, mma) if b]
    for block in theme["blocs"]:
        if block.get("type") == "kpis":
            block["items"] = [x for x in block["items"] if x.get("libelle") != "Prochain Bleu"]
            for label, kpi in kpis.items():
                existing = next((x for x in block["items"] if x.get("libelle") == label), None)
                if existing:
                    existing.update(kpi)
                else:
                    block["items"].append(kpi)
            break
    for block in theme["blocs"]:
        if block.get("type") == "analyse":
            block["points"] = [
                p
                for p in block.get("points", [])
                if not re.search(
                    r"(grand prix|\bgp\b|bleus|équipe de france).{0,80}(à confirmer|incertain|pas confirmé)",
                    (p.get("titre", "") + " " + p.get("texte", "")).lower(),
                )
            ]


def _new_match_card(ctx: _OfficialMatchContext) -> dict[str, Any]:
    """Match card for the followed club's next official fixture."""
    home, away = ctx.nxt["domicile"], ctx.nxt["exterieur"]
    club = owner().club
    known = CONFIG.get("foot", {}).get("stades", {})
    stadium = club.stadium if ctx.followed_home and club.stadium in known else None
    new_card: dict[str, Any] = {
        "type": "match",
        "domicile": home["court"],
        "exterieur": away["court"],
        "suivie": "domicile" if ctx.followed_home else "exterieur",
        "competition": ctx.league,
        "quand": ctx.when,
        "date": ctx.nxt["date"],
        "heure": ctx.nxt["heure"],
        "rebours": ctx.countdown,
        "chaine": ctx.channels,
        "logos": [home.get("logo"), away.get("logo")],
        "source_horaire": ctx.source,
    }
    if stadium:
        new_card.update({"stade": stadium, "lieu": club.ground})
    return new_card


def _sync_official_match_card(theme: dict[str, Any], ctx: _OfficialMatchContext, lfp: Any) -> None:
    """Update existing match card(s) or insert a new upcoming card within 7 days."""
    home, away = ctx.nxt["domicile"], ctx.nxt["exterieur"]
    found = False
    for block in theme["blocs"]:
        if block.get("type") != "match":
            continue
        card_home, card_away = block.get("domicile", ""), block.get("exterieur", "")
        same_order = lfp.is_same_team(card_home, home) and lfp.is_same_team(card_away, away)
        swapped_order = lfp.is_same_team(card_home, away) and lfp.is_same_team(card_away, home)
        if not (same_order or swapped_order):
            continue
        if block.get("quand") and block["quand"] != ctx.when:
            INCIDENTS.append(
                (
                    "foot",
                    f"Horaire de la routine « {block['quand']} » remplacé par le calendrier officiel de la LFP : "
                    f"{ctx.when}",
                )
            )
        block.update(
            {
                "quand": ctx.when,
                "date": ctx.nxt["date"],
                "heure": ctx.nxt["heure"],
                "rebours": ctx.countdown,
                "chaine": ctx.channels or block.get("chaine"),
                "logos": [home.get("logo"), away.get("logo")]
                if lfp.is_same_team(card_home, home)
                else [away.get("logo"), home.get("logo")],
                "source_horaire": ctx.source,
            }
        )
        found = True
    if not found and 0 <= ctx.delta_days <= MATCH_CARD_HORIZON_DAYS:
        pos = next((i + 1 for i, b in enumerate(theme["blocs"]) if b.get("type") == "kpis"), 0)
        theme["blocs"].insert(pos, _new_match_card(ctx))


def _earlier_match_card(
    theme: dict[str, Any], ctx: _OfficialMatchContext, lfp: Any
) -> tuple[dict[str, Any], datetime.date] | None:
    """Keep the next visible match ahead of a later league fixture for the same club."""
    candidates = []
    for block in theme["blocs"]:
        if block.get("type") != "match":
            continue
        if not any(lfp.team_key(block.get(side)) == lfp.team_key(ctx.team) for side in ("domicile", "exterieur")):
            continue
        try:
            day = datetime.date.fromisoformat(block.get("date", ""))
        except (TypeError, ValueError):
            continue
        if ctx.match_date - datetime.timedelta(days=ctx.delta_days) <= day < ctx.match_date:
            candidates.append((block, day))
    return min(candidates, key=lambda item: item[1]) if candidates else None


def _next_match_payload(theme: dict[str, Any], ctx: _OfficialMatchContext, lfp: Any) -> dict[str, Any]:
    """Use an earlier displayed fixture, otherwise the official league fixture."""
    earlier = _earlier_match_card(theme, ctx, lfp)
    if earlier:
        block, day = earlier
        delta = (day - (ctx.match_date - datetime.timedelta(days=ctx.delta_days))).days
        label = "Aujourd'hui" if delta == 0 else "Demain" if delta == 1 else lfp.short_date(day).capitalize()
        time = block.get("heure")
        hour = lfp.french_hour(time) if isinstance(time, str) and re.fullmatch(r"\d{2}:\d{2}", time) else time
        details = [hour, block.get("competition"), block.get("chaine")]
        note = f"{block.get('domicile', '')} - {block.get('exterieur', '')}"
        return {
            "valeur": label,
            "note": note + (", " + " · ".join(str(value) for value in details if value) if any(details) else ""),
            "logos": block.get("logos") or [None, None],
        }
    home, away = ctx.nxt["domicile"], ctx.nxt["exterieur"]
    label = (
        "Aujourd'hui"
        if ctx.delta_days == 0
        else "Demain"
        if ctx.delta_days == 1
        else lfp.short_date(ctx.match_date).capitalize()
    )
    details = [lfp.french_hour(ctx.nxt["heure"]), ctx.league, ctx.channels]
    note = f"{home['court']} - {away['court']}, " + " · ".join(str(v) for v in details if v)
    return {"valeur": label, "note": note, "logos": [home.get("logo"), away.get("logo")]}


def _sync_official_match_kpis(theme: dict[str, Any], ctx: _OfficialMatchContext, lfp: Any) -> None:
    """Update or insert 'Prochain match' and recent 'Dernier match' KPIs in the Sport tab."""
    kpi_block = next((b for b in theme["blocs"] if b.get("type") == "kpis"), None)
    if kpi_block is None:
        return
    nxt_kpi = next((k for k in kpi_block["items"] if k.get("libelle") == "Prochain match"), None)
    payload = _next_match_payload(theme, ctx, lfp)
    if nxt_kpi:
        nxt_kpi.update(payload)
    else:
        kpi_block["items"].insert(0, {"libelle": "Prochain match", **payload})
    last = ctx.last
    if (
        last
        and last.get("domicile", {}).get("score") is not None
        and (datetime.date.today() - datetime.date.fromisoformat(last["date"])).days <= LAST_MATCH_KPI_DAYS
        and not any(k.get("libelle", "").startswith("Dernier") for k in kpi_block["items"])
    ):
        kpi_block["items"].insert(
            1,
            {
                "libelle": "Dernier match",
                "date": last["date"],
                "valeur": f"{last['domicile']['score']} - {last['exterieur']['score']}",
                "note": f"{last['domicile']['court']} - {last['exterieur']['court']}, {ctx.league}",
                "logos": [last["domicile"].get("logo"), last["exterieur"].get("logo")],
            },
        )


def _strip_uncertain_kickoff_points(theme: dict[str, Any]) -> None:
    """Drop analysis points claiming kickoff times are unconfirmed and log them as incidents."""
    for block in theme["blocs"]:
        if block.get("type") != "analyse":
            continue
        kept = []
        for pt in block.get("points", []):
            txt = (pt.get("titre") or "") + " " + (pt.get("texte") or "")
            if _UNCERTAIN_KICKOFF_TIME_RE.search(txt) and _UNCERTAIN_KICKOFF_HINT_RE.search(txt):
                INCIDENTS.append(("foot", txt.strip()))
                continue
            kept.append(pt)
        block["points"] = kept


def align_official_match(theme: dict[str, Any]) -> None:
    """Synchronize upcoming followed-club match card and KPIs with official LFP calendar (foot-l1.json)."""
    official = _load_fresh_store_json("foot-l1.json", max_age_days=2)
    if official is None:
        return
    lfp = _ligue1_data()
    ref_day = max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())
    for team, info in (official.get("suivies") or {}).items():
        nxt = info.get("prochain")
        if not nxt:
            continue
        match_date = datetime.date.fromisoformat(nxt["date"])
        delta_days = (match_date - ref_day).days
        ctx = _OfficialMatchContext(
            team=team,
            nxt=nxt,
            last=info.get("dernier"),
            when=lfp.french_when(nxt["debut"]),
            match_date=match_date,
            delta_days=delta_days,
            countdown="Aujourd'hui" if delta_days == 0 else f"J-{delta_days}" if delta_days > 0 else "",
            channels=", ".join(nxt.get("chaines") or []),
            followed_home=lfp.is_same_team(team, nxt["domicile"]),
            source=official.get("source"),
            league=lfp.league_name(official),
        )
        _sync_official_match_card(theme, ctx, lfp)
        _sync_official_match_kpis(theme, ctx, lfp)
        _strip_uncertain_kickoff_points(theme)


def is_ligue1(block: dict[str, Any]) -> bool:
    """Return True if block is the Ligue 1 matchday card or paired matchday/standings block."""
    return block.get("type") == "ligue1" or (
        block.get("type") == "deux" and any(x.get("type") == "ligue1" for x in block.get("blocs") or [])
    )


def _primary_sport_rank(block: dict[str, Any], btype: str, title: str) -> float | None:
    """Return sort rank (0..7) for primary Sport tab blocks, or None for secondary blocks."""
    if btype == "tv" and block.get("sport"):
        return RANK_SPORT_TV
    if btype in _PRIMARY_SPORT_RANKS:
        return _PRIMARY_SPORT_RANKS[btype]
    if "compo" in btype:
        return RANK_CLUB_MATCH
    if is_ligue1(block):
        return RANK_LIGUE1
    if btype == "liens" and re.search(r"formule|\bf1\b", title, re.I):
        return RANK_F1_NEWS
    return None


def _secondary_sport_rank(btype: str, title: str) -> float:
    """Return sort rank (8..15) for news, betting, reading, and note blocks."""
    if title == "À la une":
        return RANK_NEWS_HEADLINES
    if title == "Football international":
        return RANK_INTERNATIONAL_FOOTBALL
    if title.startswith("Sport, toutes"):
        return RANK_OTHER_SPORTS
    if title == "Paris du soir":
        return RANK_EVENING_BETTING
    if title.startswith("À lire"):
        return RANK_READINGS
    return RANK_NOTES if btype == "note" else RANK_UNLISTED_SECONDARY


def _sport_block_rank(block: dict[str, Any]) -> float:
    """Return deterministic display rank for a Sport tab block."""
    title, btype = (block.get("titre") or ""), block["type"]
    primary = _primary_sport_rank(block, btype, title)
    return primary if primary is not None else _secondary_sport_rank(btype, title)


def order_sport_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order Sport tab blocks by user interest: KPIs, the club's match, Ligue 1, Bleus, F1, reading, MMA, news."""
    return sorted(blocks, key=_sport_block_rank)
