"""Followed team, evening matches, football articles and the match analysis."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import Any, cast

from core.clubs import followed_teams
from core.dates_fr import date_fr
from core.lfp import league_name
from core.owner import owner
from core.sport_articles import is_article
from write_brief_parts.context import RunContext
from write_brief_parts.fallbacks import (
    fallback_sports_summary,
    format_rank,
    summarize_form,
)
from write_brief_parts.generated_text import (
    daily_text,
    format_day_label,
    format_french_time,
    relative_date,
    write_reading,
)
from write_brief_parts.shapes import JsonDict
from write_brief_parts.sports_section import football_blocks, summary_line
from write_brief_parts.text import (
    slugify,
)
from write_brief_parts.tunables import (
    ARTICLE_DUPLICATE_SLUG_CHARS,
    ARTICLE_SUMMARY_CHARS,
    ARTICLE_TOPIC_SLUG_CHARS,
    CLUB_TEAM_ID,
    CUP_LEAGUE_NAMES,
    FRENCH_LEAGUES,
    LEAGUE_NAMES,
    MATCH_NEXT_DAY_CUTOFF_HOUR,
    MAX_ANALYSIS_KEYS,
    MAX_FOOTBALL_ARTICLES,
    MAX_PRESS_ARTICLES,
    MAX_RIVAL_ABSENTEES,
    MIN_TEAM_WORD_CHARS,
    PRESS_EXCERPT_CHARS,
    SPORTS_REFRESH_MIN,
    TEAM_SCORE_WEIGHT,
)

CLUB = owner().club


@dataclass(slots=True)
class UpcomingMatch:
    """The followed team's next match in `jour.json` (`prochain` for the league, `coupe` for any other competition).

    Only the league match knows its relative day, channels and place: they stay None, and their keys absent, for a
    cup match read from the lineups file.
    """

    poster: str
    date: str
    time: str
    when: str
    competition: str | None  # a cup name missing from CUP_LEAGUE_NAMES comes from the lineups file as is
    home: str
    away: str
    followed_home: bool
    relative_day: str | None = None
    channel: str | None = None
    place: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of jour.json, the league-only keys where the league match has them."""
        payload: dict[str, Any] = {"affiche": self.poster, "date": self.date, "heure": self.time, "quand": self.when}
        if self.relative_day is not None:
            payload["c_est"] = self.relative_day
        payload["competition"] = self.competition
        if self.channel is not None:
            payload["chaine"] = self.channel
        if self.place is not None:
            payload["lieu"] = self.place
        payload["domicile"] = self.home
        payload["exterieur"] = self.away
        payload["suivie_domicile"] = self.followed_home
        return payload


@dataclass(slots=True)
class LastLeagueMatch:
    """The followed team's last league result in `jour.json` (`dernier`)."""

    poster: str
    score: str
    date: str
    relative_day: str
    game_week: str | None
    place: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of jour.json."""
        return {
            "affiche": self.poster,
            "score": self.score,
            "date": self.date,
            "c_etait": self.relative_day,
            "journee": self.game_week,
            "lieu": self.place,
        }


@dataclass(slots=True)
class EveningMatch:
    """A match of tonight's bets file; `ranking` and `last_five` are None unless both teams have them."""

    key: str
    poster: str
    competition: str | None
    time: str | None
    ranking: str | None
    last_five: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "cle": self.key,
            "affiche": self.poster,
            "competition": self.competition,
            "heure": self.time,
            "classement": self.ranking,
            "forme_5_derniers": self.last_five,
        }


def evening_sports_matches(ctx: RunContext) -> list[JsonDict]:
    """Tonight's matches of the bets file, with rank and form summaries when both teams have them."""
    bets = ctx.read_json("paris.json", {}) or {}
    if bets.get("date") != ctx.today.isoformat():
        return []
    matches: list[JsonDict] = []
    for match in bets.get("matchs", []):
        ranks = match.get("rang") or [None, None]
        forms = match.get("forme") or [None, None]
        matches.append(
            EveningMatch(
                key=match["cle"],
                poster=match["titre"],
                competition=match.get("competition"),
                time=match.get("heure"),
                ranking=f"{match['dom']} {format_rank(ranks[0])}, {match['ext']} {format_rank(ranks[1])}"
                if format_rank(ranks[0]) and format_rank(ranks[1])
                else None,
                last_five=(
                    f"{match['dom']} : {summarize_form(forms[0])} ; {match['ext']} : {summarize_form(forms[1])}"
                    if summarize_form(forms[0]) and summarize_form(forms[1])
                    else None
                ),
            ).to_dict()
        )
    return matches


def _upcoming_league_match(ctx: RunContext, match: JsonDict, league: str = "Ligue 1") -> JsonDict:
    """The followed team's next league match with its place, channel and relative day."""
    home_is_followed = CLUB.is_named_in(match["domicile"]["court"])
    return UpcomingMatch(
        poster=f"{match['domicile']['court']} - {match['exterieur']['court']}",
        date=match["date"],
        time=match["heure"],
        when=f"{date_fr(datetime.date.fromisoformat(match['date']))}, {format_french_time(match['heure'])}",
        relative_day=relative_date(ctx, datetime.date.fromisoformat(match["date"])),
        competition=league,
        channel=", ".join(match.get("chaines") or []),
        place=CLUB.at_home
        if home_is_followed
        else f"à l'extérieur : {CLUB.town} se déplace chez {match['domicile']['court']}",
        home=match["domicile"]["court"],
        away=match["exterieur"]["court"],
        followed_home=home_is_followed,
    ).to_dict()


def _last_league_match(ctx: RunContext, match: JsonDict, league: str = "Ligue 1") -> JsonDict:
    """The followed team's last league result."""
    day = datetime.date.fromisoformat(match["date"])
    return LastLeagueMatch(
        poster=f"{match['domicile']['court']} - {match['exterieur']['court']}",
        score=f"{match['domicile']['score']}-{match['exterieur']['score']}",
        date=date_fr(day),
        relative_day=relative_date(ctx, day),
        game_week=f"{match.get('journee')}e journée de {league}" if match.get("journee") else None,
        place="à domicile" if CLUB.is_named_in(match["domicile"]["court"]) else "à l'extérieur",
    ).to_dict()


def _next_cup_match(lineups_match: JsonDict) -> JsonDict:
    """The next match in a competition other than the league, from the lineups file."""
    kickoff = datetime.datetime.fromisoformat(lineups_match["coup_envoi"])
    time_label = kickoff.strftime("%H:%M")
    return UpcomingMatch(
        poster=f"{lineups_match['domicile']['nom']} - {lineups_match['exterieur']['nom']}",
        date=kickoff.date().isoformat(),
        time=time_label,
        when=f"{date_fr(kickoff.date())}, {format_french_time(time_label)}",
        competition=CUP_LEAGUE_NAMES.get(lineups_match.get("ligue") or "", lineups_match.get("competition", "Coupe")),
        home=lineups_match["domicile"]["nom"],
        away=lineups_match["exterieur"]["nom"],
        followed_home=lineups_match["domicile"].get("id") == CLUB_TEAM_ID,
    ).to_dict()


def followed_team(ctx: RunContext) -> JsonDict:
    """Collect the followed team's next and last league matches plus its next match in any competition."""
    calendar = ctx.read_json("foot-l1.json", {}) or {}
    followed, league = calendar.get("suivies", {}), league_name(calendar)
    team: JsonDict = next(iter(followed.values()), {}) if followed else {}
    upcoming, last = team.get("prochain"), team.get("dernier")
    result: JsonDict = {}
    if upcoming:
        result["prochain"] = _upcoming_league_match(ctx, upcoming, league)
        ctx.sources.append("LFP (ligue1.com)")
    if last and last.get("domicile", {}).get("score") is not None:
        result["dernier"] = _last_league_match(ctx, last, league)
    cup = (ctx.read_json("compos.json", {}) or {}).get("match") or {}
    if cup and cup.get("ligue") not in FRENCH_LEAGUES and cup.get("coup_envoi"):
        result["coupe"] = _next_cup_match(cup)
    return result


def select_football_articles(ctx: RunContext) -> list[JsonDict]:
    """Select up to five relevant football articles, excluding transfer rumors and duplicate titles."""
    feed = ((ctx.read_json("web-data.json", {}) or {}).get("flux") or {}).get("foot", [])
    teams = [slugify(team) for team in followed_teams(ctx.config)]
    team_words = {slugify(word) for word in CLUB.words}
    team_words |= {w for team in teams for w in team.split("-") if len(w) >= MIN_TEAM_WORD_CHARS}
    competition_words = {"ligue-1", "ligue-europa", "bleus", "equipe-de-france", "ligue-des-nations", "coupe-de-france"}
    rumor = re.compile(r"\b(?:rumeur|piste|pisté|intéresse|intéresserait|convoite|aurait|serait proche)\b", re.I)
    scored = []
    for index, article in enumerate(feed):
        slug = slugify(article["titre"] + " " + article.get("resume", ""), ARTICLE_TOPIC_SLUG_CHARS)
        score = TEAM_SCORE_WEIGHT * any(f"-{w}-" in f"-{slug}-" for w in team_words) + sum(
            1 for c in competition_words if c in slug
        )
        if rumor.search(article["titre"]) or not is_article(article["titre"], article["lien"]):
            continue
        scored.append((score, -index, article))
    chosen: list[JsonDict] = []
    seen_titles: set[str] = set()
    for _, _, article in sorted(scored, key=lambda t: (t[0], t[1]), reverse=True):
        title_key = slugify(article["titre"], ARTICLE_DUPLICATE_SLUG_CHARS)
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        chosen.append(article)
        if len(chosen) == MAX_FOOTBALL_ARTICLES:
            break
    return [
        {
            "titre": x["titre"],
            "resume": x.get("resume", "")[:ARTICLE_SUMMARY_CHARS],
            "source": x.get("flux") or "L'Équipe",
            "date": x.get("date", ""),
            "lien": x["lien"],
            "image": x.get("image"),
        }
        for x in chosen
    ]


def _followed_side(match: JsonDict) -> str:
    """Return which side (`domicile` or `exterieur`) the followed club plays."""
    return "domicile" if match["domicile"].get("id") == CLUB_TEAM_ID else "exterieur"


def _fallback_match_reading(
    match: JsonDict, lineup: JsonDict, *, is_official: bool, facts: JsonDict, club_data: JsonDict
) -> JsonDict:
    """Use collected match facts when no model-generated analysis passes validation."""
    side = _followed_side(match)
    squad = lineup.get(side) or {}
    names = [re.sub(r"^\d+\s+", "", player) for player in squad.get("joueurs", [])]
    intro = f"{facts['match']}, {facts['coup_envoi']}." + (
        f" Dernier match {CLUB.of_town} : {club_data['dernier']['affiche']} "
        f"{club_data['dernier']['score']}, {club_data['dernier']['date']}."
        if club_data.get("dernier")
        else ""
    )
    club_line = (
        (f"{CLUB.town} en {squad['systeme']}" if squad.get("systeme") else CLUB.town)
        + (f" : {', '.join(names)}." if names else ".")
        + (f" Absents : {', '.join(squad.get('absents', []))}." if squad.get("absents") else "")
    )
    if not (squad.get("systeme") or names or squad.get("absents")):
        club_line = ""  # no lineup collected: no lone name of the club in the match reading
    rival_side = "exterieur" if side == "domicile" else "domicile"
    rival_name, rival = match[rival_side]["nom"], lineup.get(rival_side) or {}
    rival_line = (f"{rival_name} en {rival['systeme']}." if rival.get("systeme") else "") + (
        f" Absents : {', '.join(rival.get('absents', [])[:MAX_RIVAL_ABSENTEES])}." if rival.get("absents") else ""
    )
    absents = squad.get("absents") or []
    keys = [
        key
        for key in (
            f"Système {CLUB.of_town} : {squad['systeme']}." if squad.get("systeme") else None,
            f"Absents {CLUB.to_town} : {', '.join(absents[:MAX_ANALYSIS_KEYS])}." if absents else None,
            f"{rival_name} en {rival['systeme']}." if rival.get("systeme") else None,
            f"Onze {'officiel' if is_official else 'probable'} : {facts['source_onze']}."
            if facts["source_onze"]
            else None,
        )
        if key
    ]
    return {
        "analyse": "\n\n".join(part for part in (intro, club_line, rival_line.strip()) if part),
        "cles": keys[:MAX_ANALYSIS_KEYS] or ["Onze à venir, environ une heure avant le coup d'envoi."],
    }


def _followed_match_claude_reading(ctx: RunContext) -> JsonDict | None:
    """Return today's Claude-routine reading of the followed match, if one was written."""
    readings, bets = ctx.read_json("paris-lecture.json", {}) or {}, ctx.read_json("paris.json", {}) or {}
    followed_key = (
        next((str(x["cle"]) for x in bets.get("matchs", []) if x.get("suivie")), None)
        if bets.get("date") == ctx.today.isoformat()
        else None
    )
    if readings.get("date") != ctx.today.isoformat() or not followed_key:
        return None
    return cast("JsonDict | None", (readings.get("lectures") or {}).get(followed_key))


@dataclass(slots=True)
class FollowedMatch:
    """The followed match under `_match` of the analysis: local date and time, teams, the followed side."""

    date: str
    time: str
    when: str
    home: str
    away: str
    followed_side: str
    competition: str

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys of jour.json."""
        return {
            "date": self.date,
            "heure": self.time,
            "quand": self.when,
            "domicile": self.home,
            "exterieur": self.away,
            "suivie": self.followed_side,
            "competition": self.competition,
        }


@dataclass(slots=True)
class MatchAnalysis:
    """The lineup analysis of the followed match (jour.json), official or probable."""

    reliability: str
    source: str
    analysis: Any
    keys: Any
    analysed_at: str
    note: str
    match: FollowedMatch

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys of jour.json."""
        return {
            "fiabilite": self.reliability,
            "source": self.source,
            "analyse": self.analysis,
            "cles": self.keys,
            "analyse_le": self.analysed_at,
            "note": self.note,
            "_match": self.match.to_dict(),
        }


@dataclass(slots=True)
class SportsTheme:
    """The Foot theme of jour.json: summary line and blocks."""

    theme_id: str
    summary: str
    blocks: list[JsonDict]

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys of jour.json."""
        return {"id": self.theme_id, "resume": self.summary, "blocs": self.blocks}


def _is_match_today_or_early_tomorrow(ctx: RunContext, kickoff: datetime.datetime) -> bool:
    """True for a kickoff today, or tomorrow before the cutoff hour."""
    return kickoff.date() == ctx.today or (
        kickoff.date() == ctx.today + datetime.timedelta(days=1) and kickoff.hour < MATCH_NEXT_DAY_CUTOFF_HOUR
    )


def _match_facts(ctx: RunContext, lineups: JsonDict, kickoff: datetime.datetime, club_data: JsonDict) -> JsonDict:
    """Facts about the followed match shared by the fallback reading and the output."""
    match = lineups["match"]
    probable, official = lineups.get("probable") or {}, lineups.get("officielle") or {}
    return {
        "match": f"{match['domicile']['nom']} - {match['exterieur']['nom']}",
        "competition": match.get("competition"),
        "coup_envoi": f"{date_fr(kickoff.date())}, {format_french_time(kickoff.strftime('%H:%M'))}",
        "onze_officiel": {k: official.get(k) for k in ("domicile", "exterieur")} if official else None,
        "onze_probable": {k: probable.get(k) for k in ("domicile", "exterieur")} if probable else None,
        "source_onze": (official or probable).get("source"),
        "articles": [
            {"titre": a.get("titre"), "extrait": (a.get("resume") or a.get("extrait") or "")[:PRESS_EXCERPT_CHARS]}
            for a in lineups.get("articles", [])[:MAX_PRESS_ARTICLES]
        ],
        "dernier_match_du_club": club_data.get("dernier"),
        "matchs_du_soir": [x for x in evening_sports_matches(ctx) if CLUB.is_named_in(x["affiche"])],
    }


def _claude_match_view(reading: JsonDict) -> tuple[JsonDict, str]:
    """Analysis and note taken from the Claude routine's reading."""
    view = {
        "analyse": reading["analyse"],
        "cles": [
            x
            for x in (
                reading.get("resume"),
                ("À vérifier : " + reading["a_verifier"].rstrip(".") + ".") if reading.get("a_verifier") else None,
            )
            if x
        ],
    }
    note = "Lecture de la routine Claude du matin" + (f" ({reading['sources']})." if reading.get("sources") else ".")
    return view, note


def build_match_analysis(ctx: RunContext, club_data: JsonDict) -> JsonDict | None:
    """Build matchday analysis from lineup and press data for the followed club."""
    lineups = ctx.read_json("compos.json", {}) or {}
    match = lineups.get("match") or {}
    if not match.get("coup_envoi"):
        return None
    kickoff = datetime.datetime.fromisoformat(match["coup_envoi"])
    if not _is_match_today_or_early_tomorrow(ctx, kickoff):
        return None
    probable, official = lineups.get("probable") or {}, lineups.get("officielle") or {}
    facts = _match_facts(ctx, lineups, kickoff, club_data)

    # The 9B model has invented match details in trials; prefer Claude's summary or collected facts.
    reading = _followed_match_claude_reading(ctx)
    if reading and reading.get("analyse"):
        ctx.text_origins["compos"] = "routine Claude"
        view, note = _claude_match_view(reading)
    else:
        ctx.text_origins["compos"] = "calcul"
        view = _fallback_match_reading(
            match, official or probable, is_official=bool(official), facts=facts, club_data=club_data
        )
        note = (
            "Faits relevés (onze, absents, dernier résultat) ; "
            "la lecture du match arrive avec la routine Claude du matin."
        )
    return MatchAnalysis(
        reliability="officielle" if official else "probable",
        source=facts["source_onze"] or "",
        analysis=view["analyse"],
        keys=view["cles"],
        analysed_at=ctx.now.isoformat(timespec="minutes"),
        note=note,
        match=FollowedMatch(
            date=kickoff.date().isoformat(),
            time=kickoff.strftime("%H:%M"),
            when=facts["coup_envoi"],
            home=match["domicile"]["nom"],
            away=match["exterieur"]["nom"],
            followed_side=_followed_side(match),
            competition=LEAGUE_NAMES.get(match.get("ligue") or "", match.get("competition") or "Ligue 1"),
        ),
    ).to_dict()


def _football_reading(
    ctx: RunContext, club_data: JsonDict, evening: list[JsonDict], articles: list[JsonDict]
) -> JsonDict:
    """The reading of the Sport tab (model text, cache or fallback)."""
    data = {
        "date": format_day_label(ctx.today),
        "club_suivi": club_data,
        "matchs_du_soir": [{k: v for k, v in x.items() if k != "cle"} for x in evening],
        "titres_a_lire": [x["titre"] for x in articles],
    }

    def verify(text: str) -> list[str]:
        """Problems of a generated sports reading against the followed team's facts (empty when valid)."""
        problems = []
        upcoming = club_data.get("prochain") or {}
        if (
            upcoming
            and not upcoming["suivie_domicile"]
            and re.search(r"\b(?:reçoit|accueille|recevra|accueillera)\b", text, re.I)
        ):
            problems.append(f"{CLUB.town} joue à l'extérieur, chez {upcoming['domicile']} : il ne reçoit pas")
        if upcoming and upcoming["suivie_domicile"] and re.search(r"\bse déplace|déplacement\b", text, re.I):
            problems.append(f"{CLUB.town} joue à domicile : ce n'est pas un déplacement")
        if re.search(r"début de saison|commence la saison|ouverture de la saison|reprise du championnat", text, re.I):
            problems.append("contexte inventé : la saison est en cours (voir la journée dans les données)")
        return problems

    return daily_text(
        ctx,
        "foot",
        data,
        f"Tu écris la lecture du jour de la rubrique Sport : le prochain match du club suivi ({CLUB.name}) "
        "(son horaire vient de la LFP, ne le mets jamais en doute ; "
        "respecte le lieu indiqué, domicile ou extérieur), son dernier résultat, "
        "les matchs du soir et ce que disent les titres. "
        "N'invente aucun contexte (série, enjeu, moment de la saison) absent des données. "
        "Aucune cote, aucun pari, aucun pronostic chiffré.",
        fallback=lambda: fallback_sports_summary(club_data, evening),
        min_interval_min=SPORTS_REFRESH_MIN,
        builder=lambda instruction, payload: write_reading(ctx, instruction, payload, verify),
    )


def build_sports_theme(
    ctx: RunContext,
    club_data: JsonDict,
    evening: list[JsonDict],
    *,
    analysis: JsonDict | None,
    articles: list[JsonDict],
) -> JsonDict:
    """The Foot theme: reading, KPIs, match blocks with the lineup analysis, and articles."""
    reading = _football_reading(ctx, club_data, evening, articles)
    return SportsTheme(
        theme_id="foot",
        summary=summary_line(club_data, evening),
        blocks=football_blocks(club_data, evening, reading, analysis, articles, ctx.today),
    ).to_dict()
