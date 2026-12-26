"""Match lineups (the followed club) and evening sports betting odds block builders."""

from __future__ import annotations

import datetime
import json
import re
from typing import Any

from build.context import CONFIG, DAY_DATA, date_fr
from build.formatters import ISO_DATE_LENGTH, ISO_TIME_HHMM, MONTH_SHORT_FORMS, PERCENT
from build.health.match_lineup import SIDES, drawable_probable, is_full_eleven, squad_lines, without_eleven
from build.health.sport_models import BetItem, BetsBlock, BetsHeader
from core.owner import owner
from core.paths import store_path

CLUB_TEAM_ID = owner().club.team_id
NEXT_DAY_EARLY_KICKOFF_HOUR = 15
DEFAULT_VALUE_THRESHOLD_PCT = 3
DEFAULT_TOLERANCE_PCT = -5

SHORT_MONTHS_FR = (
    "janv.",
    "févr.",
    "mars",
    "avril",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)

NO_LINEUP_PATTERN = re.compile(
    r"aucun onze|aucune compo|sans compo|ni compo|lecture de duel|une fois les onze connus|"
    r"onzes? (?:pas |non )?(?:encore )?(?:connus?|publiés?)|compos\w* (?:non |pas (?:encore )?)publiée|"
    r"compos\w* attendue|compos\w* (?:pas encore |non )?(?:connue|relevée)",
    re.I,
)

# Verdict label from paris.json -> (template code, French display label).
BETTING_VERDICTS = {
    "Value": ("favorable", "Cote favorable"),
    "Correct": ("correcte", "Cote correcte"),
    "Cher": ("basse", "Cote trop basse"),
    "Sans repère": ("sans", "Sans référence"),
}

BETTING_OPERATOR_NAMES: dict[Any, str] = {"betclic": "Betclic", "winamax": "Winamax", "pinnacle": "Pinnacle"}

VERDICT_COUNT_LABELS: dict[str, tuple[str, str]] = {
    "favorable": ("favorable", "favorables"),
    "correcte": ("correcte", "correctes"),
    "basse": ("trop basse", "trop basses"),
    "sans": ("sans référence", "sans référence"),
}

BETTING_LEVEL_NOTES: dict[str, str] = {
    "journee": "Pas de match ce soir dans tes compétitions : ceux de la journée.",
    "repli": "Rien ce soir dans tes compétitions : matchs des championnats de repli.",
    "demain": "Rien aujourd'hui dans tes compétitions : les matchs de demain.",
    "demain_repli": "Rien aujourd'hui ni demain soir dans tes compétitions : championnats de repli, demain.",
}


def _fmt_hm(iso: str) -> str:
    return date_fr(iso, "heure")


def _fmt_when(iso: str, brief_date: datetime.date) -> str:
    dt = datetime.datetime.fromisoformat(iso)
    if dt.date() == brief_date:
        day_part = ""
    elif dt.date() == brief_date - datetime.timedelta(days=1):
        day_part = "hier, "
    else:
        day_part = f"{dt.day} {SHORT_MONTHS_FR[dt.month - 1]}, "
    return day_part + _fmt_hm(iso)


def _strip_missing_lineup_sentences(text: Any) -> str:
    return " ".join(
        sentence
        for sentence in re.split(r"(?<=[.!?])\s+", str(text or "").strip())
        if sentence and not NO_LINEUP_PATTERN.search(sentence)
    )


def hide_missing_lineups(theme: dict[str, Any], lineup: dict[str, Any]) -> None:
    """Strip stale 'lineups not yet published' sentences once official/probable lineups are attached."""
    if lineup.get("analyse"):
        lineup["analyse"] = "\n\n".join(
            cleaned
            for cleaned in (_strip_missing_lineup_sentences(par) for par in re.split(r"\n\s*\n", lineup["analyse"]))
            if cleaned
        )
    lineup["cles"] = [item for item in lineup.get("cles", []) if not NO_LINEUP_PATTERN.search(item)]
    theme["resume"] = _strip_missing_lineup_sentences(theme.get("resume"))
    for block in theme["blocs"]:
        if block.get("type") == "analyse":
            block["titre"] = re.sub(r",?\s*(?:sans|ni) compos\w*(?: ni [^,.;:]+)?", "", block.get("titre") or "")
            block["points"] = [
                pt
                for pt in block.get("points", [])
                if not NO_LINEUP_PATTERN.search((pt.get("titre") or "") + " " + (pt.get("texte") or ""))
            ]
    for tile in DAY_DATA.get("tuiles", []):
        if tile.get("theme") == "foot" and NO_LINEUP_PATTERN.search(tile.get("motif") or ""):
            parts = [
                part
                for part in re.split(r"\s*;\s*", tile["motif"].rstrip(". "))
                if part and not NO_LINEUP_PATTERN.search(part)
            ]
            tile["motif"] = " ; ".join(parts) + "."


def _resolve_block_date(block: dict[str, Any], kickoff: datetime.datetime) -> str:
    day_str = str(block.get("date") or "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_str):
        return day_str
    match_date = re.search(r"\b(\d{1,2})(?:er)?\s+([a-zéû]{3,9})\.?", str(block.get("quand", "")).lower())
    if not match_date:
        return ""
    month = next((val for key, val in MONTH_SHORT_FORMS.items() if match_date.group(2).startswith(key)), None)
    return f"{kickoff.year}-{month:02d}-{int(match_date.group(1)):02d}" if month else ""


def _block_matches_entry(
    block: dict[str, Any],
    kickoff: datetime.datetime,
    opponent: str,
    brief_date: datetime.date,
) -> bool:
    if block.get("type") != "match":
        return False
    day_str = _resolve_block_date(block, kickoff)
    names = (str(block.get("domicile", "")) + " " + str(block.get("exterieur", ""))).lower()
    if day_str and day_str != kickoff.date().isoformat():
        return False
    if not day_str and not any(word in names for word in re.findall(r"[a-zà-ÿ]{4,}", opponent.lower())):
        return False
    if block.get("compos"):
        return True
    next_day = brief_date + datetime.timedelta(days=1)
    return kickoff.date() == brief_date or (kickoff.date() == next_day and kickoff.hour < NEXT_DAY_EARLY_KICKOFF_HOUR)


def _populate_lineup_sides(
    lineup: dict[str, Any],
    official: dict[str, Any] | None,
    probable: dict[str, Any],
) -> None:
    for side in ("domicile", "exterieur"):
        prev_side = lineup.get(side) or {}
        prob_side = probable.get(side) or {}
        missing_players = prob_side.get("absents") or prev_side.get("absents") or []
        if official:
            lineup[side] = {
                "systeme": official[side]["systeme"],
                "joueurs": official[side]["joueurs"],
                "remplacants": official[side]["remplacants"],
                "absents": missing_players,
            }
        elif prob_side.get("joueurs"):
            lineup[side] = {
                "systeme": prob_side["systeme"],
                "joueurs": prob_side["joueurs"],
                "absents": missing_players,
                "note": prob_side.get("note", ""),
                **({"remplacants": prob_side["remplacants"]} if prob_side.get("remplacants") else {}),
            }


def _apply_lineup_metadata(
    lineup: dict[str, Any],
    entry: dict[str, Any],
    squad: dict[str, Any] | None,
    written_at: str,
) -> None:
    official = entry.get("officielle")
    probable = entry.get("probable") or {}
    if official:
        analysis_note = (
            f" La lecture du match a été écrite à {_fmt_hm(written_at)}, avant leur sortie."
            if lineup.get("analyse") and written_at
            else ""
        )
        lineup.update(
            {
                "fiabilite": "officielle",
                "source": (
                    f"feuille de match {official.get('source') or 'ESPN'}, relevée à {_fmt_hm(official['releve_a'])}"
                ),
                "lien": official["lien"],
                "note": f"Onze officiels publiés avant le coup d'envoi.{analysis_note}",
            }
        )
        return
    if not any((probable.get(name) or {}).get("joueurs") for name in SIDES):
        return
    published = (squad or {}).get("publie", "")
    published_suffix = (
        f", publié à {date_fr(published)}" if ":" in published else (f", publié le {published}" if published else "")
    )
    check_txt = (
        f"Côté {owner().club.town}, onze vérifié sur le groupe officiel du club{published_suffix}."
        if probable.get("controle_groupe")
        else "Groupe officiel du club pas encore publié : onze non vérifié."
    )
    summary = probable.get("resume") or f"Onze probables de Rue des joueurs, relevés à {_fmt_hm(probable['releve_a'])}."
    analysis_note = (
        f" La lecture du match a été écrite à {_fmt_hm(written_at)}, avant ce relevé."
        if lineup.get("analyse") and written_at and written_at < probable["releve_a"]
        else ""
    )
    lineup.update(
        {
            "fiabilite": "probable",
            "source": probable.get("source", "Rue des joueurs")
            + (", groupe officiel du club" if probable.get("controle_groupe") else ""),
            "lien": probable["lien"],
            "note": (
                f"{summary} {check_txt} "
                "Les onze officiels les remplacent tout seuls dès leur sortie, "
                f"environ une heure avant le coup d'envoi.{analysis_note}"
            ),
        }
    )


def _attach_squad(lineup: dict[str, Any], squad: dict[str, Any] | None, club_side: str) -> None:
    """Put the official club squad on the club's side while no eleven can be drawn there."""
    lines = squad_lines(squad)
    if not squad or not lines or (lineup.get(club_side) or {}).get("joueurs"):
        return
    lineup[club_side] = {**(lineup.get(club_side) or {}), "groupe": lines}
    if any((lineup.get(name) or {}).get("joueurs") for name in SIDES):
        return  # the header keeps the source of the opponent's eleven
    published = f", publié le {squad['publie']}" if squad.get("publie") else ""
    lineup.update({"source": f"{owner().club.site_name}{published}", "lien": squad.get("lien")})


def _drop_incomplete_elevens(blocks: list[dict[str, Any]]) -> None:
    """Remove from the match cards the elevens written by the routine that cannot be drawn."""
    for lineup in (block.get("compos") for block in blocks if block.get("type") == "match"):
        for name in SIDES:
            if lineup and (lineup.get(name) or {}).get("joueurs") and not is_full_eleven(lineup[name]):
                lineup[name] = without_eleven(lineup[name])


def _format_press_links(entry: dict[str, Any], brief_date: datetime.date) -> list[dict[str, Any]]:
    return [
        {
            "titre": article["titre"],
            "lien": article["lien"],
            "source": article["source"],
            "date": _fmt_when(article["date"], brief_date),
            **({"resume": article["resume"]} if article.get("resume") else {}),
        }
        for article in (entry.get("articles_of") or []) + (entry.get("articles") or [])
    ]


def apply_lineups(theme: dict[str, Any]) -> None:
    """Attach official or probable lineups and press links from compos.json to the match card."""
    blocks = theme["blocs"]
    _drop_incomplete_elevens(blocks)
    path = store_path("compos.json")
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    brief_date = datetime.date.fromisoformat(DAY_DATA["date"])

    for entry in (data, data.get("precedent") or {}):
        match = entry.get("match")
        if not match or not (entry.get("officielle") or entry.get("probable") or entry.get("groupe")):
            continue
        kickoff = datetime.datetime.fromisoformat(match["coup_envoi"])
        is_club_home = match["domicile"]["id"] == CLUB_TEAM_ID
        opponent = match["exterieur"]["nom"] if is_club_home else match["domicile"]["nom"]
        club_side = "domicile" if is_club_home else "exterieur"
        drawable = {**entry, "probable": drawable_probable(entry, club_side)}
        for block in blocks:
            if not _block_matches_entry(block, kickoff, opponent, brief_date):
                continue
            lineup = block.setdefault("compos", {})
            written_at = lineup.get("analyse_le") or DAY_DATA.get("genere_a", "")
            _populate_lineup_sides(lineup, entry.get("officielle"), drawable["probable"])
            _apply_lineup_metadata(lineup, drawable, entry.get("groupe"), written_at)
            _attach_squad(lineup, entry.get("groupe"), club_side)
            if lineup.get(club_side, {}).get("joueurs"):
                hide_missing_lineups(theme, lineup)
            if entry.get("articles") or entry.get("articles_of"):
                lineup["liens"] = _format_press_links(entry, brief_date)


def _extract_words(text: str) -> set[str]:
    return set(re.findall(r"[a-zà-ÿ]{4,}", text.lower()))


def _player_name(player: Any) -> str:
    raw = (player.get("presse") or player.get("affiche") or "") if isinstance(player, dict) else str(player)
    return re.sub(r"^\d+\s+", "", raw).replace("\xa0", " ")


def _build_lineup_paragraph(match: dict[str, Any], lineups: dict[str, Any]) -> str | None:
    cm = lineups.get("match") or {}
    if (
        not match
        or not match.get("suivie")
        or not cm
        or cm.get("coup_envoi", "")[:ISO_DATE_LENGTH] != match.get("jour")
    ):
        return None
    opponent = cm["exterieur"]["nom"] if cm["domicile"].get("id") == CLUB_TEAM_ID else cm["domicile"]["nom"]
    if not (_extract_words(opponent) & (_extract_words(match["dom"]) | _extract_words(match["ext"]))):
        return None
    club_side = "domicile" if cm["domicile"].get("id") == CLUB_TEAM_ID else "exterieur"
    official, probable = lineups.get("officielle"), drawable_probable(lineups, club_side)
    src = official or probable
    if not (src.get("domicile") or src.get("exterieur")):
        return None
    sides = (
        [(match["dom"], "domicile"), (match["ext"], "exterieur")]
        if cm["domicile"].get("id") != CLUB_TEAM_ID or owner().club.is_named_in(match["dom"])
        else [(match["ext"], "domicile"), (match["dom"], "exterieur")]
    )
    elevens = [
        f"{team} en {src[side]['systeme']} ({', '.join(_player_name(p) for p in src[side].get('joueurs', []))})"
        for team, side in sides
        if (src.get(side) or {}).get("joueurs")
    ]
    if not elevens:
        return None
    missing_players = [
        f"{team}, {', '.join((probable.get(side) or {}).get('absents') or [])}"
        for team, side in sides
        if (probable.get(side) or {}).get("absents")
    ]
    if official:
        intro = f"Onze officiels, feuille de match ESPN relevée à {_fmt_hm(official['releve_a'])} : "
    else:
        prob_base = (
            probable.get("resume") or f"Onze probables de Rue des joueurs, relevés à {_fmt_hm(probable['releve_a'])}"
        ).rstrip(".")
        group_suffix = (
            f", onze {owner().club.adjective} vérifié sur le groupe du club" if probable.get("controle_groupe") else ""
        )
        intro = f"{prob_base}{group_suffix} : "
    text = intro + " ; ".join(elevens) + "."
    if missing_players:
        text += " Absents : " + " ; ".join(missing_players) + "."
    return "**Compositions.** " + text


def _analysis_paragraphs(
    prop: dict[str, Any],
    reading: dict[str, Any],
    match: dict[str, Any],
    lineups: dict[str, Any],
    missing_reading: list[str],
) -> list[str]:
    """Analysis paragraphs: proposal parts, lineup paragraph, then the football reading."""
    paras = [f"**{title}.** {body}" for title, body in prop["parties"]]
    pos = next((idx for idx, (title, _) in enumerate(prop["parties"]) if title == "Ce qui l'invaliderait"), len(paras))
    lineup_paragraph = _build_lineup_paragraph(match, lineups)
    if lineup_paragraph:
        paras.insert(pos, lineup_paragraph)
        pos += 1
    foot_paras = [par.strip() for par in re.split(r"\n\s*\n", reading.get("analyse") or "") if par.strip()]
    if foot_paras:
        foot_paras[0] = "**Lecture foot.** " + foot_paras[0]
        paras[pos:pos] = foot_paras
    else:
        missing_reading.append(prop["titre"].split(" : ")[0])
        paras.insert(
            pos,
            "**Lecture foot.** Pas encore écrite pour ce match : absents, enjeu et compositions "
            "arrivent avec la routine du matin, ou sur demande (« actualise les paris »).",
        )
    return paras


def _other_operator_odds(prop: dict[str, Any], match: dict[str, Any]) -> list[list[Any]]:
    """Odds of the same outcome at the other operators (the chosen one and Pinnacle excluded)."""
    return [
        [BETTING_OPERATOR_NAMES[op], odd]
        for op in BETTING_OPERATOR_NAMES
        if op not in (prop.get("operateur"), "pinnacle")
        for odd in [((match.get("cotes") or {}).get(op) or {}).get(prop.get("marche"), {}).get(prop.get("issue"))]
        if odd
    ]


def _build_bet_item(
    prop: dict[str, Any],
    readings: dict[str, Any],
    matches: dict[str, Any],
    lineups: dict[str, Any],
    missing_reading: list[str],
) -> dict[str, Any]:
    reading = readings.get(str(prop["cle_match"])) or {}
    match = matches.get(prop["cle_match"]) or {}
    paras = _analysis_paragraphs(prop, reading, match, lineups, missing_reading)
    to_check = (
        "À vérifier : " + reading["a_verifier"].strip().rstrip(".") + "."
        if reading.get("a_verifier")
        else prop["a_verifier"]
    )
    code, label = BETTING_VERDICTS.get(prop["etiquette"], BETTING_VERDICTS["Sans repère"])
    if code == "sans" and not prop.get("cote"):
        label = "Cote non relevée"
    other_odds = _other_operator_odds(prop, match)
    return BetItem(
        label=label,
        verdict=code,
        title=prop["titre"],
        bet=prop["titre"].split(" : ", 1)[-1],
        teams=[match.get("dom"), match.get("ext")] if match else None,
        kickoff=match.get("debut"),
        odds=prop.get("cote"),
        operator=BETTING_OPERATOR_NAMES.get(prop.get("operateur")),
        other_odds=other_odds,
        fair_odds=prop.get("cote_juste"),
        gap=prop.get("ecart"),
        probability=prop.get("p"),
        confidence=next((item.split(" ", 1)[1] for item in prop["puces"] if item.startswith("Confiance ")), None),
        reference="Pinnacle"
        if any(item.startswith("Source : Pinnacle") for item in prop["calcul"])
        else "moyenne des opérateurs",
        summary=(reading.get("resume") or prop["phrase_match"]).strip(),
        to_check=to_check,
        bullets=prop["puces"],
        analysis="\n\n".join(paras),
        calculation=prop["calcul"],
        source=prop["source"] + (" · " + reading["sources"] if reading.get("sources") else ""),
        date=prop["date"],
        url=prop["lien"],
    ).to_dict()


def _format_betting_when(bets_data: dict[str, Any], brief_day: str) -> str:
    if bets_data.get("date") != brief_day:
        return "le " + date_fr(bets_data["date"])
    level = bets_data.get("niveau")
    if level in ("demain", "demain_repli"):
        return "demain"
    if level == "journee":
        return "aujourd'hui"
    return "ce soir"


def _format_betting_summary(
    items: list[dict[str, Any]],
    counts: dict[str, int],
    when: str,
) -> tuple[str, str]:
    fav = counts["favorable"]
    title = (
        f"{fav} cote{'s' * (fav > 1)} favorable{'s' * (fav > 1)} {when}" if fav else f"Aucun pari intéressant {when}"
    )
    gaps = sorted(
        round(-item["ecart"] * PERCENT) for item in items if item["verdict"] == "basse" and item["ecart"] is not None
    )
    if items and counts["basse"] == len(items) and len(gaps) == len(items):
        if len(items) == 1:
            sub = f"La meilleure cote est à {gaps[0]} % sous sa cote juste"
        else:
            gap_range = f"à {gaps[0]}" if gaps[0] == gaps[-1] else f"de {gaps[0]} à {gaps[-1]}"
            sub = f"Les {len(items)} meilleures cotes sont {gap_range} % sous leur cote juste"
        return title, sub
    non_zero = [(key, count) for key, count in counts.items() if count]
    sub = ", ".join(
        f"{count} {'cote' + 's' * (count > 1) + ' ' if idx == 0 else ''}{VERDICT_COUNT_LABELS[key][count > 1]}"
        for idx, (key, count) in enumerate(non_zero)
    )
    return title, sub


def _fmt_signed_pct(value: int | float) -> str:
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value)} %"


def _build_betting_note(
    level: str | None,
    threshold: int | float,
    tol: int | float,
    fetched_at: str,
    missing_reading: list[str],
) -> str:
    missing_suffix = (
        f" Lecture foot à venir pour {', '.join(dict.fromkeys(missing_reading))}." if missing_reading else ""
    )
    return (
        f"{BETTING_LEVEL_NOTES.get(level or '', '')} Pour chaque match, la meilleure cote relevée chez Betclic "
        "et Winamax, comparée à sa cote juste : 1 divisé par la probabilité de l'issue "
        "selon Pinnacle, bookmaker à faible marge dont la marge est retirée (méthode proportionnelle), "
        "ou, sans Pinnacle, selon la moyenne des opérateurs. "
        f"Écart : la cote divisée par la cote juste, moins 1. Cote favorable : {_fmt_signed_pct(threshold)} "
        "ou plus, le prix paie plus que la probabilité de référence. "
        f"Cote correcte : de {_fmt_signed_pct(tol)} à {_fmt_signed_pct(threshold)}, la marge habituelle d'un "
        f"opérateur, sans avantage. Cote trop basse : sous {_fmt_signed_pct(tol)}, le prix paie moins "
        "que la probabilité de référence. Sans référence : pas de probabilité de référence, ou aucune cote "
        "relevée chez Betclic ni Winamax. "
        "Sans cote favorable, le bloc montre quand même la meilleure cote de chaque match, pour information : "
        "ce n'est pas une proposition. "
        "Confiance : haute quand Pinnacle sert de référence, que l'issue a au moins 55 % de chances et que "
        "Betclic et Winamax la proposent ; moyenne à partir de 38 % ; basse sinon. "
        "Sur l'échelle de l'écart, le trait marque la cote juste, la bande grise les cotes correctes. "
        f"Cotes relevées à {fetched_at} sur les pages publiques de Betclic et Winamax, puis toutes les "
        "30 minutes jusqu'au coup d'envoi : elles bougent à la sortie des compositions. "
        "Aucun compte de paris n'est lu, rien n'est misé, aucune mise n'est conseillée."
        f"{missing_suffix}"
    ).strip()


def betting_block(brief_day: str) -> dict[str, Any] | None:
    """Build the 'Paris du soir' block from paris.json and jour.json -> paris_lecture."""
    path = store_path("paris.json")
    if not CONFIG["foot"].get("paris", {}).get("actif") or not path.exists():
        return None
    bets_data = json.loads(path.read_text(encoding="utf-8"))
    if bets_data.get("date", "") < brief_day:
        return None
    readings = DAY_DATA.get("paris_lecture") or {}
    matches = {match["cle"]: match for match in bets_data.get("matchs", [])}
    lineups_path = store_path("compos.json")
    lineups = json.loads(lineups_path.read_text(encoding="utf-8")) if lineups_path.exists() else {}

    missing_reading: list[str] = []
    items = [
        _build_bet_item(prop, readings, matches, lineups, missing_reading) for prop in bets_data.get("propositions", [])
    ]

    level = bets_data.get("niveau")
    fetched_at = date_fr(bets_data.get("releve_a", "")[ISO_TIME_HHMM])
    when = _format_betting_when(bets_data, brief_day)
    counts = {key: sum(item["verdict"] == key for item in items) for key in ("favorable", "correcte", "basse", "sans")}
    title, sub = _format_betting_summary(items, counts, when)

    betting_cfg = CONFIG["foot"]["paris"]
    threshold = betting_cfg.get("seuil_value_pct", DEFAULT_VALUE_THRESHOLD_PCT)
    tol = betting_cfg.get("tolerance_pct", DEFAULT_TOLERANCE_PCT)
    note = _build_betting_note(level, threshold, tol, fetched_at, missing_reading)

    empty_txt = bets_data.get("vide") or "Aucun match à proposer."
    if "injoignable" in empty_txt:
        empty_txt = "Pas de cotes relevées pour l'instant."
    point = (
        f"{title} : {sub[:1].lower() + sub[1:]}. Cotes relevées à {fetched_at}, remises à jour toutes les 30 minutes."
        if items
        else empty_txt
    )
    return BetsBlock(
        note=note,
        items=items,
        empty_text=empty_txt,
        point=point,
        thresholds=[tol / PERCENT, threshold / PERCENT],
        header=BetsHeader(
            title=title,
            subtitle=f"{sub} · cotes relevées à {fetched_at}",
            tone="bon" if counts["favorable"] else None,
        ),
    ).to_dict()
