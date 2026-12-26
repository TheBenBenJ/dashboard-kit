#!/usr/bin/env python3
"""Collect the lineups of the followed club's next match into `compos.json` for `build_site.py`.

- Probable lineups (the club): its own paper first (`club.press_feed` of config/owner.json,
  articles summarizing L'Équipe,
  Ouest-France, or Le Parisien), parsed by the local model with a strict JSON schema restricted to
  official squad names; otherwise Rue des joueurs, also used for the opponent. Checked against the
  official matchday squad published on the club's site.
- Official lineups: LFP (`ligue1.com`) for Ligue 1, ESPN public API for other competitions, polled
  from 100 minutes before kickoff until 15 minutes after.
- Matchday articles: the club's paper and Ouest-France RSS feeds from the last 36 hours.

Players are ordered in French press convention: goalkeeper, then defence, midfield, attack, from
right to left from the team's perspective on each line.

Layout: this file assembles the state and runs `main`; the sources live in `collectors/sports/lineups/`: `official`
(schedule, rosters, ESPN and LFP sheets), `press` (Rue des joueurs, club squad, press articles, local model), `text`
(pure name and line helpers), `model` (constants) and `seams` (HTTP, clock, files: the one place tests patch).
"""

from __future__ import annotations

import datetime
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
# A collector started by its path has only collectors/ on sys.path: the sibling modules and `core` need ROOT.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.sports.lineups import seams  # noqa: E402
from collectors.sports.lineups.model import (  # noqa: E402
    ARTICLE_WINDOW_HOURS,
    CLUB,
    CLUB_TEAM_ID,
    FETCH_ERRORS,
    MATCH_OVER_AFTER_HOURS,
    MAX_PRESS_READ_ATTEMPTS,
    OFFICIAL_SHEET_LEAD_HOURS,
    OFFICIAL_SHEET_STOP_HOURS,
    PRESS_READING_BUDGET_SECONDS,
    PROBABLE_WINDOW_HOURS,
    SCHEDULE_REFRESH_MINUTES,
    SECONDS_PER_HOUR,
    SOURCE_REFRESH_MINUTES,
    SQUAD_LOOKAHEAD_HOURS,
    SQUAD_REFRESH_MINUTES,
    Match,
    Player,
)
from collectors.sports.lineups.official import fetch_roster, match_sheet, next_match  # noqa: E402
from collectors.sports.lineups.press import (  # noqa: E402
    articles_of,
    check_against_squad,
    club_squad,
    press_eleven,
    rdj_probable_lineups,
    sro_article_body,
    sro_articles,
)
from collectors.sports.lineups.seams import say  # noqa: E402
from collectors.sports.lineups.text import display_name, find_player, format_clock  # noqa: E402


def _collect_sources(result: dict, m: dict, club_side: str) -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    for c in (club_side, "exterieur" if club_side == "domicile" else "domicile"):
        if result.get(c) and result[c]["source"] not in [x[1] for x in sources]:
            sources.append((m[c]["nom"], result[c]["source"]))
    return sources


def _latest_press_eleven(state: dict, club_side: str, rdj: dict | None, followed_squad: list[Player]) -> dict | None:
    """Return the latest press eleven with its goalkeeper (from Rue des joueurs or the previous official sheet)."""
    press = max(
        (x for x in (state.get("presse_lus") or {}).values() if x.get("statut") == "onze"),
        key=lambda x: x["date"],
        default=None,
    )
    if not press:
        return press
    r_rdj = ((rdj or {}).get(club_side) or {}).get("joueurs") or []
    previous_side = state.get("precedent") or {}
    prev_side = (
        "domicile" if previous_side.get("match", {}).get("domicile", {}).get("id") == CLUB_TEAM_ID else "exterieur"
    )
    before = ((previous_side.get("officielle") or {}).get(prev_side) or {}).get("joueurs") or []
    goalkeeper = (
        r_rdj[0]["presse"] if r_rdj else re.sub(r"^\d+\s+", "", before[0]).replace("\u00a0", " ") if before else None
    )
    return (
        {**press, "gardien": (find_player(goalkeeper, followed_squad) or {}).get("complet") or goalkeeper}
        if goalkeeper
        else None
    )


def _apply_press_club(state: dict, club_side: str, rdj: dict | None, result: dict) -> tuple[dict | None, bool]:
    """Replace the club's probable eleven with the press one when it passes the squad check; return it and the check."""
    followed_squad = (state.get("effectifs") or {}).get(CLUB_TEAM_ID, [])
    called_up = [{"complet": n, "famille": n.split()[-1]} for n in (state.get("groupe") or {}).get("joueurs", [])]
    press = _latest_press_eleven(state, club_side, rdj, followed_squad)
    outside = [
        n
        for n in ([press["gardien"]] + [n for row in press["lignes"] for n in row] if press else [])
        if called_up and not find_player(n, called_up)
    ]
    if not press or len(outside) > 1:
        return press, False

    def family_name(n: str) -> str:
        """Return the roster family name of a press player."""
        return (find_player(n, followed_squad) or {}).get("famille") or n.split()[-1]

    def affiche(n: str) -> str:
        """Format a press player, or `?` when absent from the squad."""
        return (
            "?"
            if n in outside
            else display_name((find_player(n, followed_squad) or {}).get("numero", ""), family_name(n))
        )

    names = [press["gardien"]] + [n for row in press["lignes"] for n in row]
    cited = " et ".join(", ".join(press["cite"]).rsplit(", ", 1)) if press["cite"] else ""
    note = [
        f"D'après {cited}, repris par {CLUB.press_name} à {format_clock(press['date'])}."
        if cited
        else f"D'après {CLUB.press_name}, {format_clock(press['date'])}."
    ]
    note += [f"{n} n'est pas dans le groupe : poste à pourvoir." for n in outside]
    r = (rdj or {}).get(club_side)
    if r:
        in_press = [{"complet": n, "famille": family_name(n)} for n in names]
        outgoing = [j["presse"] for j in r["joueurs"] if not find_player(j["presse"], in_press)]
        incoming = [
            family_name(n)
            for n in names
            if not any(find_player(j["presse"], [{"complet": n, "famille": family_name(n)}]) for j in r["joueurs"])
        ]
        if outgoing:
            note.append(
                f"Rue des joueurs donnait un {r['systeme']}, "
                f"avec {', '.join(outgoing)} au lieu de {', '.join(incoming)}."
            )
    result[club_side] = {
        "systeme": "-".join(str(len(row)) for row in press["lignes"]),
        "joueurs": [affiche(n) for n in names],
        "absents": (result.get(club_side) or {}).get("absents", []),
        "note": " ".join(note),
        "source": CLUB.press_name + (f" ({cited})" if cited else ""),
    }
    return press, bool(called_up)


def _apply_manual_override(
    m: dict, club_side: str, called_up: list[dict], result: dict, link: str | None
) -> dict | None:
    manual = json.loads(seams.MANUAL_PATH.read_text(encoding="utf-8")) if seams.MANUAL_PATH.exists() else {}
    if manual.get("match_id") != m["id"] or not any(
        manual.get(c, {}).get("joueurs") for c in ("domicile", "exterieur")
    ):
        return None
    for c in ("domicile", "exterieur"):
        team = manual.get(c) or {}
        if not team.get("joueurs"):
            continue
        outside = [
            n
            for n in team["joueurs"]
            if called_up and c == club_side and not find_player(re.sub(r"^\d+\s+", "", n), called_up)
        ]
        outside_names = [re.sub(r"^\d+\s+", "", name) for name in outside]
        result[c] = {
            "systeme": team.get("systeme", ""),
            "joueurs": team["joueurs"],
            "remplacants": team.get("remplacants") or [],
            "source": manual.get("source", "saisie à la main"),
            "absents": team.get("absents") or (result.get(c) or {}).get("absents", []),
            "note": " ".join(
                x
                for x in [
                    team.get("note", ""),
                    *(f"{name} n'est pas dans le groupe du club." for name in outside_names),
                ]
                if x
            ),
        }
    sources = _collect_sources(result, m, club_side)
    summary = (
        f"Onze probables d'{sources[0][1]}, relevés à "
        f"{format_clock(manual.get('releve_a') or seams.current_time().isoformat())}."
        if len(sources) == 1
        else "Onze probables : " + " ; ".join(f"{name} d'après {src}" for name, src in sources) + "."
    )
    return {
        "source": ", ".join(dict.fromkeys(x[1] for x in sources)),
        "lien": manual.get("lien") or link,
        "releve_a": manual.get("releve_a") or seams.current_time().isoformat(timespec="minutes"),
        "controle_groupe": bool(called_up),
        "resume": summary,
        "manuel": True,
        "arbitre": manual.get("arbitre"),
        **result,
    }


def _append_ouest_france_note(state: dict, m: dict, club_side: str, result: dict) -> dict | None:
    of = next((a for a in state.get("articles_of") or [] if a.get("compos")), None)
    if not of or not result.get(club_side):
        return of
    sys_r, ind = result[club_side]["systeme"], of.get("systeme")
    if ind:
        three, four = ind.startswith("3") or "trois" in ind, ind.startswith("4") or "quatre" in ind
        agreement = (three and sys_r.startswith("3")) or (four and sys_r.startswith("4"))
        official = format_clock(
            (datetime.datetime.fromisoformat(m["coup_envoi"]) - datetime.timedelta(hours=1)).isoformat()
        )
        note_of = (
            f"Ouest-France ({format_clock(of['date'])}) va dans le même sens : {ind}."
            if agreement
            else f"Ouest-France ({format_clock(of['date'])}) annonce {ind} ; "
            f"{result[club_side]['source']} donne un {sys_r}. "
            f"Ouest-France a souvent raison : les onze officiels tranchent vers {official}."
        )
    else:
        note_of = f"Ouest-France a publié ses compos probables à {format_clock(of['date'])} (lien ci-dessous)."
    result[club_side]["note"] = (result[club_side].get("note", "") + " " + note_of).strip()
    return of


def assemble_probable(state: dict, m: Match) -> dict:
    """Assemble the best probable lineup for each side from press, Rue des joueurs, and manual overrides."""
    club_side = "domicile" if m["domicile"]["id"] == CLUB_TEAM_ID else "exterieur"
    followed_squad = (state.get("effectifs") or {}).get(CLUB_TEAM_ID, [])
    called_up = [{"complet": n, "famille": n.split()[-1]} for n in (state.get("groupe") or {}).get("joueurs", [])]
    result = {}
    rdj = (
        check_against_squad(json.loads(json.dumps(state["rdj"])), state.get("groupe"), m, followed_squad)
        if state.get("rdj")
        else None
    )
    for c in ("domicile", "exterieur"):
        team = (rdj or {}).get(c)
        if team:
            note = (
                ["Alternatives : " + ", ".join(team["alternatives"]) + "."] if team["alternatives"] else []
            ) + team.get("remarques", [])
            result[c] = {
                "systeme": team["systeme"],
                "joueurs": [j.get("affiche_finale", j["affiche"]) for j in team["joueurs"]],
                "source": "Rue des joueurs",
                "absents": team["absents"] + [f"{x} (incertain)" for x in team["incertains"]],
                "note": " ".join(note),
            }
    check = bool(rdj and rdj.get("controle_groupe"))
    press: Any  # the press lineup dict, or None when the press has nothing for the club
    press, press_checked = _apply_press_club(state, club_side, rdj, result)
    if press_checked or (press and result.get(club_side, {}).get("source", "").startswith(CLUB.press_name)):
        check = press_checked
    sources = _collect_sources(result, m, club_side)
    if len(sources) == 1:
        # A single source comes from Rue des joueurs or the press; the empty clock is unreachable insurance.
        read_time = rdj["releve_a"] if rdj else (press or {}).get("date")
        read_at = format_clock(read_time) if read_time else ""
        summary = f"Onze probables de {sources[0][1]}, relevés à {read_at}."
    else:
        summary = "Onze probables : " + " ; ".join(f"{name} d'après {src}" for name, src in sources) + "."
    by_press = bool(press) and result.get(club_side, {}).get("source", "").startswith(CLUB.press_name)
    link = press["lien"] if by_press else (rdj or {}).get("lien")
    manual_result = _apply_manual_override(m, club_side, called_up, result, link)
    if manual_result is not None:
        return manual_result
    of = _append_ouest_france_note(state, m, club_side, result)
    return {
        "source": ", ".join(dict.fromkeys(x[1] for x in sources)),
        "lien": link,
        "releve_a": press["date"]
        if by_press
        else (rdj or {}).get("releve_a", seams.current_time().isoformat(timespec="minutes")),
        "controle_groupe": check,
        "resume": summary,
        "ouest_france": of,
        **result,
    }


def _is_due(attempts: dict, now: datetime.datetime, entry_key: str, minutes: int) -> bool:
    t = attempts.get(entry_key)
    if t and now - datetime.datetime.fromisoformat(t) < datetime.timedelta(minutes=minutes):
        return False
    attempts[entry_key] = now.isoformat(timespec="minutes")
    return True


def _is_followed(match: dict) -> bool:
    """Whether the club followed today plays this match."""
    return CLUB_TEAM_ID in [(match.get(side) or {}).get("id") for side in ("domicile", "exterieur")]


def _refresh_schedule(state: dict, attempts: dict, now: datetime.datetime, errors: list[str]) -> tuple[dict, dict]:
    m = state.get("match")
    if m and not _is_followed(m):  # another club was chosen in the settings
        state, attempts, m = {}, {}, None
    past = (
        m is not None
        and bool(m)
        and now > datetime.datetime.fromisoformat(m["coup_envoi"]) + datetime.timedelta(hours=MATCH_OVER_AFTER_HOURS)
    )
    if not (_is_due(attempts, now, "calendrier", SCHEDULE_REFRESH_MINUTES) or past):
        return state, attempts
    attempts["calendrier"] = now.isoformat(timespec="minutes")
    try:
        fresh = next_match()
        if (fresh and (not m or fresh["id"] != m["id"])) or (not fresh and past):
            # New match: reset state while keeping the previous match's lineups for its card until next brief.
            previous = (
                {k: state[k] for k in ("match", "officielle", "probable", "articles") if k in state}
                if state.get("officielle") or state.get("probable")
                else state.get("precedent")
            )
            state, attempts = (
                ({"precedent": previous} if previous else {}),
                {"calendrier": attempts["calendrier"]},
            )
        if fresh:
            state["match"] = fresh
    except FETCH_ERRORS as e:
        attempts.pop("calendrier", None)
        errors.append(f"calendrier ESPN : {e}")
    return state, attempts


def _refresh_rosters(state: dict, m: dict, due: Callable[[str, int], bool], errors: list[str]) -> None:
    """Read the missing rosters, each on its own: a club ESPN cannot list must not cost the other its names."""
    rosters = state.get("effectifs") or {}
    missing = [m[c]["id"] for c in ("domicile", "exterieur") if not rosters.get(m[c]["id"])]
    if not missing or not due("effectifs", SQUAD_REFRESH_MINUTES):
        return
    for team_id in missing:
        try:
            rosters[team_id] = fetch_roster(m["ligue"], team_id)
        except FETCH_ERRORS as e:
            errors.append(f"effectifs ESPN : {e}")
    state["effectifs"] = rosters


def _refresh_probable_sources(
    state: dict, m: dict, hours_to_ko: float, due: Callable[[str, int], bool], errors: list[str]
) -> None:
    _refresh_rosters(state, m, due, errors)
    if due("rue_des_joueurs", SQUAD_REFRESH_MINUTES):
        try:
            p = rdj_probable_lineups(m, state.get("effectifs") or {}, (state.get("rdj") or {}).get("lien"))
            if p:

                def onze(x: dict) -> list[list[str]]:
                    """List the press names of both sides, to detect an unchanged lineup."""
                    return [
                        [j["presse"] for j in (x.get(c) or {}).get("joueurs", [])] for c in ("domicile", "exterieur")
                    ]

                if state.get("rdj") and onze(state["rdj"]) == onze(p):
                    p["releve_a"] = state["rdj"]["releve_a"]
                state["rdj"] = p
        except FETCH_ERRORS as e:
            errors.append(f"Rue des joueurs : {e}")
    if hours_to_ko <= SQUAD_LOOKAHEAD_HOURS and not state.get("groupe") and due("groupe", SOURCE_REFRESH_MINUTES):
        try:
            state["groupe"] = club_squad(m, state.setdefault("groupes_ecartes", []))
        except FETCH_ERRORS as e:
            errors.append(f"groupe du club : {e}")


def _refresh_articles_and_press(
    state: dict, m: dict, hours_to_ko: float, due: Callable[[str, int], bool], errors: list[str]
) -> None:
    if -2 < hours_to_ko <= ARTICLE_WINDOW_HOURS and due("sro", SOURCE_REFRESH_MINUTES):
        try:
            state["articles"] = sro_articles(m)
        except FETCH_ERRORS as e:
            errors.append(f"{CLUB.press_name} : {e}")
    if -2 < hours_to_ko <= ARTICLE_WINDOW_HOURS and due("ouest_france", SOURCE_REFRESH_MINUTES):
        try:
            state["articles_of"] = articles_of(m)
        except FETCH_ERRORS as e:
            errors.append(f"Ouest-France : {e}")
    press_read = state.setdefault("presse_lus", {})
    to_read = [
        a
        for a in state.get("articles") or []
        if a["date"] < m["coup_envoi"]
        and (
            a["lien"] not in press_read
            or (
                press_read[a["lien"]]["statut"] == "douteux"
                and press_read[a["lien"]]["essais"] < MAX_PRESS_READ_ATTEMPTS
            )
        )
    ][:2]
    names = (state.get("groupe") or {}).get("joueurs") or [
        j["complet"] for j in (state.get("effectifs") or {}).get(CLUB_TEAM_ID, [])
    ]
    model = seams.local_model_name() if to_read and names and not state.get("officielle") else None
    start = time.time()
    for a in to_read if model else []:
        if time.time() - start > PRESS_READING_BUDGET_SECONDS:
            break  # `refresh.py` enforces a 60 s timeout; remaining articles wait for the next pass.
        try:
            o = press_eleven(
                sro_article_body(a["lien"]), names, model, (state.get("effectifs") or {}).get(CLUB_TEAM_ID, [])
            )
            press_read[a["lien"]] = {
                **o,
                "essais": (press_read.get(a["lien"]) or {}).get("essais", 0) + 1,
                "titre": a["titre"],
                "lien": a["lien"],
                "date": a["date"],
            }
        except FETCH_ERRORS as e:
            errors.append(f"modèle local : {e}")


def _format_summary(state: dict, m: dict, errors: list[str]) -> str:
    kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])
    states = []
    if state.get("officielle"):
        states.append("onze officiels relevés à " + format_clock(state["officielle"]["releve_a"]))
    elif state.get("probable"):
        states.append(
            "onze probables "
            + state["probable"]["source"]
            + (", contrôlés sur le groupe du club" if state["probable"]["controle_groupe"] else "")
        )
    if state.get("groupe"):
        states.append(f"groupe de {len(state['groupe']['joueurs'])}")
    if state.get("articles"):
        states.append(f"{len(state['articles'])} article(s) SRO")
    if state.get("articles_of"):
        states.append(
            f"{len(state['articles_of'])} article(s) Ouest-France"
            + (" dont les compos probables" if any(a.get("compos") for a in state["articles_of"]) else "")
        )
    return (
        f"compos : {m['domicile']['nom']} - {m['exterieur']['nom']}, {kickoff:%d/%m %H:%M} · "
        + (", ".join(states) or "rien à relever pour l'instant")
        + (f" · erreurs : {errors}" if errors else "")
    )


def main() -> int:
    """Refresh `compos.json` once and print a one-line summary for `refresh.py` logs."""
    state = json.loads(seams.OUTPUT_PATH.read_text(encoding="utf-8")) if seams.OUTPUT_PATH.exists() else {}
    attempts = state.get("tentatives", {})
    errors: list[str] = []
    now = seams.current_time()
    state, attempts = _refresh_schedule(state, attempts, now, errors)
    m = state.get("match")
    if m:
        kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])
        h = (kickoff - now).total_seconds() / SECONDS_PER_HOUR

        def due(entry_key: str, minutes: int) -> bool:
            """Whether a source is due for a new attempt (records the attempt)."""
            return _is_due(attempts, now, entry_key, minutes)

        if -2 <= h <= OFFICIAL_SHEET_LEAD_HOURS and not (state.get("officielle") and h < -OFFICIAL_SHEET_STOP_HOURS):
            try:
                o = match_sheet(m, state.get("effectifs") or {})
                if o:
                    state["officielle"] = o
            except FETCH_ERRORS as e:
                errors.append(f"feuille de match ESPN : {e}")
        if 0 < h <= PROBABLE_WINDOW_HOURS and not state.get("officielle"):
            _refresh_probable_sources(state, m, h, due, errors)
        _refresh_articles_and_press(state, m, h, due, errors)
        press_read = state.get("presse_lus") or {}
        manual = json.loads(seams.MANUAL_PATH.read_text(encoding="utf-8")) if seams.MANUAL_PATH.exists() else {}
        if (
            state.get("rdj")
            or any(x["statut"] == "onze" for x in press_read.values())
            or manual.get("match_id") == m["id"]
        ):
            state["probable"] = assemble_probable(state, m)
    state["tentatives"], state["erreurs"], state["maj"] = attempts, errors, now.isoformat(timespec="minutes")
    seams.OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    seams.OUTPUT_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    if not m:
        say("compos : aucun match à venir" + (f", erreurs : {errors}" if errors else ""))
        return 0
    say(_format_summary(state, m, errors))
    return 0


if __name__ == "__main__":
    sys.exit(main())
