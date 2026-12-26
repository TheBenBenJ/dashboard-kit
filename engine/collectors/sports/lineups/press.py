"""Probable lineups: Rue des joueurs, club squad, press articles and the local model reading."""

from __future__ import annotations

import datetime
import email.utils
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET

from collectors.sports.lineups import seams
from collectors.sports.lineups.model import (
    ARTICLE_LOOKAHEAD_HOURS,
    ARTICLE_LOOKBACK_HOURS,
    ARTICLE_SUMMARY_CHARS,
    CLUB,
    CLUB_TEAM_ID,
    FRENCH_MONTHS,
    LOCAL_MODEL_URL,
    OF_RSS,
    PRESS_ARTICLE_MIN_CHARS,
    PRESS_MODEL_MAX_TOKENS,
    PRESS_MODEL_TIMEOUT_S,
    PRESS_SOURCES_KEPT,
    PRESS_SYSTEM_PROMPT,
    RDJ_PAGES,
    RDJ_SIDE_MIN_ROSTER_HITS,
    RECENT_ARTICLES_KEPT,
    SQUAD_CHECK_MAX_UNKNOWN,
    SQUAD_LINES,
    SQUAD_LINKS_READ,
    SQUAD_MAX_AGE_DAYS,
    SQUAD_MAX_PLAYERS,
    SQUAD_MIN_PLAYERS,
    SQUAD_NAME_MAX_CHARS,
    SRO_BODY_CHARS,
    SRO_SEARCH_CHARS,
    Match,
    OuestFranceArticle,
    Player,
    PressArticle,
    PressEleven,
    RdjPlayer,
    RdjSide,
)
from collectors.sports.lineups.text import (
    _is_plausible_eleven,
    _parse_rdj_teams,
    _regroup_by_position,
    display_name_from_roster,
    find_player,
    formation_hint,
    names_opponent,
    opponent_keywords_of,
    plain_text,
    words,
)


def find_rdj_page(m: Match, known: str | None = None) -> tuple[str | None, str | None]:
    """Find the match prediction page on Rue des joueurs by teams in URL and date in title."""
    kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])
    if known:
        return known, seams.http_get(known)
    opponent = opponent_keywords_of(m)
    views = []
    for source in RDJ_PAGES:
        for u in re.findall(
            r'href="(https://www\.ruedesjoueurs\.com/pronostic/([a-z0-9-]+)-\d+\.html)"', seams.http_get(source)
        ):
            slug = u[1].split("-")
            if u[0] in views or not CLUB.is_named_in(" ".join(slug)) or not names_opponent(opponent, slug):
                continue
            views.append(u[0])
            page = seams.http_get(u[0])
            title = re.search(r"<title>(.*?)</title>", page, re.S)
            if title and kickoff.strftime("%d/%m/%Y") in title.group(1):
                return u[0], page
    return None, None


def rdj_probable_lineups(m: Match, squads: dict[str, list[Player]], known: str | None = None) -> dict | None:
    """Return both probable elevens read from Rue des joueurs, matched to each team's roster, or None."""
    link, page = find_rdj_page(m, known)
    if not page:
        return None
    teams = _parse_rdj_teams(page)
    if not teams:
        return None
    # Match each parsed eleven to the roster whose players match best (Rue des joueurs labels can be swapped).
    sides = {}
    for page_rank, team in enumerate(teams[:2]):
        names = [n for r in team["rangs"] for n, _ in r]
        scores = {
            c: sum(1 for n in names if find_player(n, squads.get(m[c]["id"], []))) for c in ("domicile", "exterieur")
        }
        side = (
            max(scores, key=lambda c: scores[c])
            if max(scores.values()) >= RDJ_SIDE_MIN_ROSTER_HITS
            else ("domicile", "exterieur")[page_rank]
        )
        if side in sides:
            side = "exterieur" if side == "domicile" else "domicile"
        squad_list = squads.get(m[side]["id"], [])
        players, alternatives = [], []
        for r in team["rangs"]:
            for n, alt in r:
                j = find_player(n, squad_list)
                players.append(
                    RdjPlayer(press_name=n, display_name=display_name_from_roster(n, j), alternative=alt).to_dict()
                )
                if alt:
                    alternatives.append(f"{alt} pour {n}")
        sides[side] = RdjSide(
            formation="-".join(str(len(r)) for r in team["rangs"][1:]),
            players=players,
            alternatives=alternatives,
            absent=team["absents"],
            doubtful=team["incertains"],
        ).to_dict()
    return {
        "source": "Rue des joueurs",
        "lien": link,
        "releve_a": seams.current_time().isoformat(timespec="minutes"),
        **sides,
    }


def _club_texts(page: str) -> list[str]:
    """The article texts of a page of the club's site, whatever attributes the site adds around the class."""
    bodies = re.findall(r'<div\b[^>]*\bclass="[^"]*\btext--wysiwyg\b[^"]*"[^>]*>\s*(.*?)\s*</div>', page, re.S)
    return [plain_text(body) for body in bodies]


def _is_squad_of_match(title: str, published: str, texts: list[str], m: Match) -> bool:
    """Whether a squad article is about this match.

    The club writes the match date under the list, but not always (Dinamo Zagreb): the title must then name the opponent
    and the article must date from the match day or the day before.
    """
    kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])

    def french_date(day: datetime.datetime) -> re.Pattern[str]:
        """Pattern of a date as the club writes it."""
        return re.compile(rf"\b{day.day}(?:er)? {FRENCH_MONTHS[day.month - 1]} {day.year}")

    if len(texts) > 1:
        return bool(french_date(kickoff).search(texts[1]))
    recent = (kickoff - datetime.timedelta(days=age) for age in range(SQUAD_MAX_AGE_DAYS + 1))
    return names_opponent(opponent_keywords_of(m), words(title)) and any(
        french_date(day).search(published) for day in recent
    )


def _squad_names(text: str) -> list[list[str]]:
    """The called-up players of a squad article, one list per block separated by a blank line."""
    blocks = ([name.strip() for name in block.split("\n")] for block in re.split(r"\n\s*\n", text.strip()))
    kept = ([name for name in block if name and len(name) < SQUAD_NAME_MAX_CHARS] for block in blocks)
    return [block for block in kept if block]


def club_squad(m: Match, excluded: list[str]) -> dict | None:
    """Return the club's squad article (« Le groupe … ») for this match: the called-up list, published that day.

    `ecartes` keeps the already-read squad articles about another match so they are not read again.
    """
    if not CLUB.site:
        return None
    links: list[str] = []
    # Nine articles a page: on a busy day the squad is already on the second one.
    index = "".join(seams.http_get(CLUB.site + path) for path in ("/actualites", "/actualites?page=1"))
    for h in re.findall(r'href="(/actualites/[^"#?]*)"', index):
        # The squad article is usually « Le groupe pour… », but it was once « Les 23 pour défier l'Olympiacos »
        if re.search(r"groupe|convoqu|/les-\d+-", h) and h not in links and h not in excluded:
            links.append(h)
    for h in links[:SQUAD_LINKS_READ]:
        page = seams.http_get(CLUB.site + h)
        texts = _club_texts(page)
        title_tag = re.search(r"<title>(.*?)(?: \|[^<]*)?</title>", page, re.S)
        published_tag = re.search(r"Publié (?:à|le) ([^<\n]+)", page)
        title = html.unescape(title_tag.group(1)).strip() if title_tag else ""
        published = published_tag.group(1).strip() if published_tag else ""
        if not texts or not _is_squad_of_match(title, published, texts, m):
            excluded.append(h)
            continue
        lines = _squad_names(texts[0])
        names = [name for line in lines for name in line]
        if SQUAD_MIN_PLAYERS <= len(names) <= SQUAD_MAX_PLAYERS:
            squad: dict = {"lien": CLUB.site + h, "titre": title, "publie": published, "joueurs": names}
            if len(lines) == SQUAD_LINES:
                squad["lignes"] = lines
            return squad
    return None


def sro_articles(m: Match) -> list[dict]:
    """Read the club paper's articles about the opponent around kickoff (36 h before, 3 h after)."""
    if not CLUB.press_feed:
        return []
    kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])
    opponent = opponent_keywords_of(m)
    root = ET.fromstring(seams.http_get(CLUB.press_feed).encode("utf-8"))
    result = []
    for item in root.iter("item"):
        title = html.unescape(item.findtext("title") or "").strip()
        when = item.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
        try:
            date = datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone()
        except ValueError:
            continue
        if names_opponent(opponent, words(title)) and kickoff - datetime.timedelta(
            hours=ARTICLE_LOOKBACK_HOURS
        ) <= date <= kickoff + datetime.timedelta(hours=ARTICLE_LOOKAHEAD_HOURS):
            result.append(
                PressArticle(
                    title=title,
                    link=(item.findtext("link") or "").strip(),
                    source=CLUB.press_name,
                    date=date.isoformat(timespec="minutes"),
                ).to_dict()
            )
    return sorted(result, key=lambda x: x["date"], reverse=True)[:RECENT_ARTICLES_KEPT]


def articles_of(m: Match) -> list[dict]:
    """Read the club's articles from Ouest-France's sport RSS feed for the last 36 hours."""
    kickoff = datetime.datetime.fromisoformat(m["coup_envoi"])
    opponent = opponent_keywords_of(m)
    root = ET.fromstring(seams.http_get(OF_RSS).encode("utf-8"))
    result = []
    for item in root.iter("item"):
        link = re.sub(r"[?#].*$", "", (item.findtext("link") or "").strip())
        if not CLUB.press_slug or CLUB.press_slug not in link:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", item.findtext("title") or "")).strip()
        summary = re.sub(
            r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))
        ).strip()
        try:
            date = email.utils.parsedate_to_datetime(item.findtext("pubDate") or "").astimezone()
        except (TypeError, ValueError):
            continue
        if not (
            kickoff - datetime.timedelta(hours=ARTICLE_LOOKBACK_HOURS)
            <= date
            <= kickoff + datetime.timedelta(hours=ARTICLE_LOOKAHEAD_HOURS)
        ) or not names_opponent(opponent, words(title + " " + summary)):
            continue
        lineup_data = bool(
            re.search(r"compos|composition|onze probable|équipes? probables?", (title + " " + summary).lower())
        )
        result.append(
            OuestFranceArticle(
                title=title,
                link=link,
                source="Ouest-France",
                date=date.isoformat(timespec="minutes"),
                summary=summary[:ARTICLE_SUMMARY_CHARS],
                has_lineup=lineup_data,
                formation=formation_hint(title + " " + summary) if lineup_data else None,
            ).to_dict()
        )
    return sorted(result, key=lambda x: (x["compos"], x["date"]), reverse=True)[:RECENT_ARTICLES_KEPT]


def sro_article_body(url: str) -> str:
    """Return the plain text of an article of the club's paper (`SRO_BODY_CHARS` characters at most)."""
    page = re.sub(r"<script.*?</script>|<style.*?</style>", "", seams.http_get(url), flags=re.S)
    i = page.find(">", page.find('class="blog_content"')) + 1
    if i <= 0:
        return ""
    j = page.find('id="comments"', i)
    return re.sub(r"\s+", " ", plain_text(page[i : j if j > i else i + SRO_SEARCH_CHARS])).strip()[:SRO_BODY_CHARS]


def _ask_press_model(body: str, names: list[str], model: str | None) -> dict:
    """Ask the local model for the eleven announced by one article, constrained to the official squad names."""
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["onze_annonce", "lignes", "sources"],
        "properties": {
            "onze_annonce": {"type": "boolean"},
            "lignes": {"type": "array", "items": {"type": "array", "items": {"enum": names}}},
            "sources": {"type": "array", "items": {"type": "string"}},
        },
    }
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": PRESS_MODEL_MAX_TOKENS,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": PRESS_SYSTEM_PROMPT},
            {"role": "user", "content": "Groupe officiel : " + ", ".join(names) + "\n\nArticle :\n" + body},
        ],
        "response_format": {"type": "json_schema", "json_schema": {"name": "onze", "schema": schema, "strict": True}},
    }
    request = urllib.request.Request(
        LOCAL_MODEL_URL + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=PRESS_MODEL_TIMEOUT_S) as response:
        return json.loads(json.loads(response.read())["choices"][0]["message"]["content"])


def press_eleven(body: str, names: list[str], model: str | None, followed_squad: list[Player]) -> dict:
    """Read the ten outfield players an article announces, as squad names.

    Returns `{"statut": "onze", "lignes", "cite"}`; status `aucun` when the article announces no eleven,
    `douteux` when the model sees one that fails the checks (ten distinct players, all cited in the article,
    no goalkeeper). The goalkeeper never comes from the model.
    """
    if len(body) < PRESS_ARTICLE_MIN_CHARS:
        return PressEleven("aucun").to_dict()
    answer = _ask_press_model(body, names, model)
    if not answer.get("onze_annonce"):
        return PressEleven("aucun").to_dict()
    lines = _regroup_by_position([row for row in answer.get("lignes", []) if row], followed_squad)
    if not _is_plausible_eleven(lines, body, followed_squad):
        return PressEleven("douteux").to_dict()
    return PressEleven(
        "onze", lines=lines, cited=[x for x in answer.get("sources", []) if x.strip()][:PRESS_SOURCES_KEPT]
    ).to_dict()


def check_against_squad(probable: dict, squad_group: dict | None, m: Match, followed_squad: list[Player]) -> dict:
    """Cross-check the club's probable eleven against the club's official matchday squad."""
    side = "domicile" if m["domicile"]["id"] == CLUB_TEAM_ID else "exterieur"
    team = probable.get(side)
    called_up = [{"complet": n, "famille": n.split()[-1]} for n in (squad_group or {}).get("joueurs", [])]
    probable["controle_groupe"] = bool(team and called_up)
    if team is None or not probable["controle_groupe"]:
        return probable
    if sum(1 for j in team["joueurs"] if not find_player(j["presse"], called_up)) > SQUAD_CHECK_MAX_UNKNOWN:
        probable["controle_groupe"] = False
        return probable
    remarks = []
    for j in team["joueurs"]:
        j["affiche_finale"] = j["affiche"]
        if find_player(j["presse"], called_up):
            continue
        if j["alternative"] and find_player(j["alternative"], called_up):
            j["affiche_finale"] = display_name_from_roster(
                j["alternative"], find_player(j["alternative"], followed_squad)
            )
            remarks.append(f"{j['presse']} n'est pas dans le groupe : {j['alternative']} à sa place.")
        else:
            j["affiche_finale"] = "?"
            remarks.append(f"{j['presse']}, annoncé par Rue des joueurs, n'est pas dans le groupe : poste à pourvoir.")
    team["remarques"] = remarks
    return probable
