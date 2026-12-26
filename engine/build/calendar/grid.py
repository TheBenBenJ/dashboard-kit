"""Pure helpers of the agenda grid: sport marker matching, MMA evenings, France, Formula 1 and budget events.

They read no store and no configuration: the orchestrators of `build/calendar/__init__.py` do and pass the data in,
so the tests that patch `build.calendar` (CONFIG, DAY_DATA, WEB_DATA, store_path, mma_agenda_evenings) keep reaching
every read. `build.calendar` re-exports the public names.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from typing import Any

from build.budget.finances import debit_home_card, is_debited_in
from build.calendar.models import GridEvent, SportGridEvent
from build.context import date_fr
from build.formatters import HH_MM_LENGTH, MONTHS_PER_YEAR

LAST_HOUR_OF_DAY = 23  # "23:59" is the last slot of a day
MAX_NAMED_BOUTS = 4  # MMA event cards name at most this many bouts
MIN_MATCH_WORD_LENGTH = 4  # shorter words are too common to identify a match
MATCH_WORD_PREFIX_LENGTH = 5  # words are compared on their first letters, to tolerate suffixes
BUDGET_GRID_FIRST_MONTH_OFFSET = -1  # budget debits are projected onto the grid from last month...
BUDGET_GRID_LAST_MONTH_OFFSET = 6  # ... through six months ahead
MATCH_DURATION_HOURS = 2  # grid end time assumed for a match, a race or a bout card that gives none

# MMA evening matching: a calendar entry belongs to an event when it starts between these offsets.
MMA_EVENING_BEFORE_HOURS = 2
MMA_EVENING_AFTER_HOURS = 10

_MATCH_STOPWORDS = ("stade", "olympique", "racing", "athletic", "sporting")


def same_match(marker: dict[str, Any], time: str, title: str) -> bool:
    """Return True if a calendar/week sport marker represents the same match as `(time, title)`."""
    tokens = [
        word[:MATCH_WORD_PREFIX_LENGTH].lower()
        for word in re.split(r"[\s\-–/]+", title)
        if len(word) >= MIN_MATCH_WORD_LENGTH and word.lower() not in _MATCH_STOPWORDS
    ]
    return marker.get("cat") == "sport" and (
        (bool(time) and marker.get("heure") == time) or any(tok in marker.get("titre", "").lower() for tok in tokens)
    )


def _format_mma_bout(
    bout: dict[str, Any],
    followed: set[str],
    methods_mma: list[tuple[str, str]],
    strip_accents: Callable[[Any], str],
) -> str:
    """Format a single MMA bout with French/followed fighters first, result method, or title stake."""

    def fighter_name(fighter: dict[str, Any]) -> str:
        """Short name when known, so the card stays readable on a phone."""
        return fighter.get("court") or fighter.get("nom") or "?"

    fighters = sorted(
        bout["combattants"],
        key=lambda x: (not x.get("francais"), strip_accents(x.get("nom")) not in followed),
    )
    raw_method = (bout.get("resultat") or {}).get("methode") or ""
    method = next((fr for pat, fr in methods_mma if re.search(pat, raw_method, re.I)), None) if raw_method else None
    winner = next((x for x in fighters if x.get("vainqueur")), None)
    if winner:
        loser = next(x for x in fighters if x is not winner)
        return f"{fighter_name(winner)} bat {fighter_name(loser)}" + (f" ({method})" if method else "")
    suffix = f" ({method})" if method else " (titre en jeu)" if bout.get("titre") else ""
    return f"{fighter_name(fighters[0])} – {fighter_name(fighters[1])}{suffix}"


def _format_mma_card_detail(
    bouts: list[dict[str, Any]],
    bout_times: dict[int, datetime.datetime],
    all_times: list[datetime.datetime],
    format_bout: Callable[[dict[str, Any]], str],
    category_fn: Callable[[Any], str],
) -> str:
    """Build the detail text for an MMA event card (up to four named bouts plus overflow count)."""
    first_bout, named = bouts[0], bouts[:MAX_NAMED_BOUTS]
    named_times = sorted({bout_times[id(c)] for c in named})
    if len(bouts) == 1 and first_bout.get("principal") and not (first_bout.get("resultat") or {}).get("methode"):
        detail = ", ".join(
            x
            for x in (
                category_fn(first_bout.get("categorie")),
                "titre en jeu" if first_bout.get("titre") else "",
                "combat principal",
            )
            if x
        )
    elif len(bouts) == 1:
        has_result = bool((first_bout.get("resultat") or {}).get("methode"))
        cat_suffix = (
            "" if has_result or not first_bout.get("categorie") else ", " + category_fn(first_bout["categorie"])
        )
        detail = format_bout(first_bout) + cat_suffix
    elif named_times == all_times[:1]:
        detail = ", ".join(format_bout(c) for c in named)
    else:
        detail = " · ".join(
            date_fr(t.strftime("%H:%M"), "heure")
            + " : "
            + ", ".join(format_bout(c) for c in named if bout_times[id(c)] == t)
            for t in named_times
        )
    if len(bouts) > len(named):
        extra = len(bouts) - len(named)
        pl = "s" if extra > 1 else ""
        detail += f" · {extra} autre{pl} combat{pl} retenu{pl}"
    return detail


def same_mma_evening(x: dict[str, Any], day_iso: str, s: dict[str, Any]) -> bool:
    """Return True if a sport/TV calendar marker on `day_iso` matches the MMA event `s`."""
    from build.health.sports_agenda import strip_accents_mma

    if x.get("cat") not in ("sport", "tv") and not str(x.get("titre") or "").startswith("📺"):
        return False
    text = strip_accents_mma(x.get("titre"))
    if not any(name and re.search(r"\b" + re.escape(name) + r"\b", text) for name in s["noms"]):
        return False
    if not x.get("heure"):
        return day_iso == s["date"]
    try:
        dt = datetime.datetime.fromisoformat(f"{day_iso}T{x['heure'][:HH_MM_LENGTH]}")
    except ValueError:
        return False
    return (
        s["debut"] - datetime.timedelta(hours=MMA_EVENING_BEFORE_HOURS)
        <= dt
        <= s["debut"] + datetime.timedelta(hours=MMA_EVENING_AFTER_HOURS)
    )


def mma_evening_days(s: dict[str, Any]) -> set[str]:
    """Return ISO dates spanned by an MMA event matching window (-2h to +10h from start)."""
    return {
        (s["debut"] + datetime.timedelta(hours=k)).date().isoformat()
        for k in (-MMA_EVENING_BEFORE_HOURS, 0, MMA_EVENING_AFTER_HOURS)
    }


def _add_grid_event(by_date: dict[str, list[dict[str, Any]]], date_iso: str, event: GridEvent | SportGridEvent) -> None:
    """Append a calendar grid event to its day; empty fields and a redundant short title are dropped."""
    by_date.setdefault(date_iso, []).append(event.to_dict())


def _add_grid_match(
    by_date: dict[str, list[dict[str, Any]]],
    date_iso: str,
    event: SportGridEvent,
) -> None:
    """Insert a rich sports match event, replacing any duplicate calendar/TV marker on the same day."""
    by_date[date_iso] = [
        x
        for x in by_date.get(date_iso, [])
        if not same_match({**x, "cat": "sport"} if x["cat"] == "tv" else x, event.time, event.title)
    ]
    event.end = f"{min(int(event.time[:2]) + MATCH_DURATION_HOURS, LAST_HOUR_OF_DAY):02d}{event.time[2:]}"
    _add_grid_event(by_date, date_iso, event)


def _add_bleus_grid_events(by_date: dict[str, list[dict[str, Any]]], sport: dict[str, Any], lfp: Any) -> None:
    """Add the France national team's last and upcoming matches."""
    from build.health.sports_logos import COMPETITIONS_EN, COUNTRIES_EN_TO_FR, team_logo

    bleus = ((sport.get("bleus") or {}).get("derniers") or []) + ((sport.get("bleus") or {}).get("a_venir") or [])
    for match in bleus:
        dt = lfp.to_paris_time(match["debut"])
        home = COUNTRIES_EN_TO_FR.get(match["domicile"], match["domicile"])
        away = COUNTRIES_EN_TO_FR.get(match["exterieur"], match["exterieur"])
        score = (
            " - ".join(map(str, match["score"]))
            if match.get("termine") and all(x is not None for x in match.get("score") or [None])
            else ""
        )
        _add_grid_match(
            by_date,
            dt.date().isoformat(),
            SportGridEvent(
                time=dt.strftime("%H:%M"),
                end="",
                title=f"{home} - {away}",
                detail=COMPETITIONS_EN.get(match.get("competition"), match.get("competition") or ""),
                place=match.get("lieu"),
                logos=match.get("logos")
                or [team_logo("football", match["domicile"]), team_logo("football", match["exterieur"])],
                score=score,
            ),
        )


def _add_f1_grid_events(by_date: dict[str, list[dict[str, Any]]], sport: dict[str, Any], lfp: Any) -> None:
    """Add each Formula 1 race and its qualifying sessions."""
    from build.health.sports_logos import grand_prix_name

    for race in (sport.get("f1") or {}).get("courses") or []:
        dt = lfp.to_paris_time(race["debut"])
        gp_name = grand_prix_name(race.get("nom"))
        gp_short = gp_name.replace("Grand Prix", "GP")
        race_event = SportGridEvent(
            icon="volant",
            time=dt.strftime("%H:%M"),
            end=f"{min(dt.hour + MATCH_DURATION_HOURS, LAST_HOUR_OF_DAY):02d}:{dt.minute:02d}",
            title=gp_name,
            short_title=gp_short,
            detail=f"Formule 1, manche {race.get('manche')}",
            place=race.get("circuit"),
        )
        _add_grid_event(by_date, dt.date().isoformat(), race_event)
        for session in race.get("seances") or []:
            if session.get("nom") in ("Qualifications", "Qualifications sprint") and session.get("debut"):
                sdt = lfp.to_paris_time(session["debut"])
                qualifying = SportGridEvent(
                    icon="volant",
                    time=sdt.strftime("%H:%M"),
                    end="23:59" if sdt.hour == LAST_HOUR_OF_DAY else f"{sdt.hour + 1:02d}:{sdt.minute:02d}",
                    title=f"{session['nom']} · {gp_name}",
                    short_title=f"{session['nom']} {gp_short}",
                    detail=f"Formule 1, manche {race.get('manche')}",
                    place=race.get("circuit"),
                )
                _add_grid_event(by_date, sdt.date().isoformat(), qualifying)


def _add_budget_grid_events(
    by_date: dict[str, list[dict[str, Any]]],
    themes: list[dict[str, Any]],
    today: datetime.date,
) -> None:
    """Project recurring budget debits from last month through six months ahead onto the grid."""
    timeline = next((b for t in themes if t["id"] == "budget" for b in t["blocs"] if b["type"] == "frise"), None)
    if not timeline:
        return
    for offset in range(BUDGET_GRID_FIRST_MONTH_OFFSET, BUDGET_GRID_LAST_MONTH_OFFSET + 1):
        month_idx = today.year * MONTHS_PER_YEAR + today.month - 1 + offset
        year, month = month_idx // MONTHS_PER_YEAR, month_idx % MONTHS_PER_YEAR + 1
        last_day = (
            datetime.date(year + month // MONTHS_PER_YEAR, month % MONTHS_PER_YEAR + 1, 1) - datetime.timedelta(days=1)
        ).day
        for item in timeline["items"]:
            if item.get("jour") and is_debited_in(item, month):
                title, detail = debit_home_card(item)
                debit = GridEvent(
                    cat="budget",
                    title=title,
                    short_title=item["libelle"],
                    detail=detail,
                    organization=item.get("organisme"),
                )
                _add_grid_event(by_date, f"{year}-{month:02d}-{min(item['jour'], last_day):02d}", debit)
