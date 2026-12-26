"""Pure text and ordering helpers of the lineups collector: names, press lines, formations."""

from __future__ import annotations

import datetime
import difflib
import html
import re
import unicodedata

from collectors.sports.lineups.model import (
    ATTACK_RANK,
    ATTACKER_MIN_DEPTH,
    BACK_FIVE,
    CLUB_ALIASES,
    CLUB_TEAM_ID,
    DEFENCE_RANK,
    DEFENDER_MAX_DEPTH,
    GENERIC_WORDS,
    MIDFIELD_RANK,
    OUTFIELD_PLAYERS,
    PLAUSIBLE_MAX_LINES,
    PLAUSIBLE_MAX_PLAYERS_PER_LINE,
    PLAUSIBLE_MIN_LINES,
    POSITION_DEPTH,
    POSITION_WIDTH,
    PRESS_MIN_RDJ_PLAYERS,
    RDJ_TEXT_CHARS,
    ROSTER_ALL_WORDS_SCORE,
    ROSTER_MATCH_MIN_KEY_CHARS,
    ROSTER_MATCH_MIN_SCORE,
    SIMILAR_NAME_MIN_CHARS,
    SIMILAR_NAME_MIN_RATIO,
    SIMILAR_NAME_PREFIX_CHARS,
    UNKNOWN_POSITION_DEPTH,
    WINGBACKS,
    Match,
    Player,
    RdjTeam,
)


def format_clock(iso: str) -> str:
    """Format an ISO timestamp as French clock text, e.g. `18 h 05`."""
    moment = datetime.datetime.fromisoformat(iso).astimezone()
    return f"{moment.hour} h {moment.minute:02d}"


def words(text: str) -> list[str]:
    """Split text into lowercase ASCII words (accents stripped)."""
    return re.findall(r"[a-z]+", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower())


def opponent_keywords(name: str) -> list[str]:
    """Words that designate the opponent in a URL or a title: `juventus`, `paris`, `om`."""
    ms = [m for m in words(name) if m not in GENERIC_WORDS and len(m) > 2]
    return ms + [CLUB_ALIASES[m] for m in ms if m in CLUB_ALIASES]


def opponent_keywords_of(m: Match) -> list[str]:
    """Return the opponent keywords of the club's match."""
    return opponent_keywords((m["exterieur"] if m["domicile"]["id"] == CLUB_TEAM_ID else m["domicile"])["nom"])


def names_opponent(opponent: list[str], ms: list[str]) -> bool:
    """Return whether opponent keywords match URL/title words (allowing spellings like Olympiacos/Olympiakos)."""
    return any(
        a == x
        or (
            min(len(a), len(x)) >= SIMILAR_NAME_MIN_CHARS
            and x[:SIMILAR_NAME_PREFIX_CHARS] == a[:SIMILAR_NAME_PREFIX_CHARS]
            and difflib.SequenceMatcher(None, a, x).ratio() >= SIMILAR_NAME_MIN_RATIO
        )
        for a in opponent
        for x in ms
    )


def display_name(number: str, family_name: str) -> str:
    """Format `48 Aït Boudlal` with a non-breaking space so compound surnames stay on one line."""
    family_name = family_name.strip().replace(" ", " ")
    return f"{number} {family_name}" if number else family_name


def display_name_from_roster(player_name: str, j: Player | None) -> str:
    """Format jersey number and ESPN roster name, keeping full name when press uses it."""
    if not j:
        return player_name
    return display_name(
        j["numero"], j["complet"] if "".join(words(player_name)) == "".join(words(j["complet"])) else j["famille"]
    )


def find_player(player_name: str, squad: list[Player]) -> Player | None:
    """Match a press player name against the roster (`Aït-Boudlal`, `Nico Gonzalez`), or return None."""
    entry_key = "".join(words(player_name))
    if len(entry_key) < ROSTER_MATCH_MIN_KEY_CHARS:
        return None
    best, score = None, 0.0
    for j in squad:
        full_name = words(j["complet"])
        keys = {"".join(words(j["famille"])), "".join(full_name)} | {
            "".join(full_name[i:]) for i in range(len(full_name))
        }
        if entry_key in keys:
            s = 1.0
        elif set(words(player_name)) <= set(full_name):
            s = ROSTER_ALL_WORDS_SCORE
        else:
            s = max(difflib.SequenceMatcher(None, entry_key, k).ratio() for k in keys if k)
        if s > score:
            best, score = j, s
    return best if score >= ROSTER_MATCH_MIN_SCORE else None


def position_key(p: dict) -> tuple[float, int, int]:
    """Sort key of an ESPN lineup player: (depth, width right-positive, formation place)."""
    base, _, side = ((p.get("position") or {}).get("abbreviation") or "").upper().partition("-")
    return (
        POSITION_DEPTH.get(base, UNKNOWN_POSITION_DEPTH),
        POSITION_WIDTH.get(base, {"L": -1, "R": 1}.get(side, 0)),
        int(p.get("formationPlace") or 0),
    )


def espn_display_name(p: dict) -> str:
    """Format an ESPN lineup player as `number family name`."""
    a = p.get("athlete") or {}
    return display_name(p.get("jersey") or "", a.get("lastName") or (a.get("displayName") or "?").split()[-1])


def order_lineup(starters: list[dict], formation: str | None) -> tuple[str, list[str]]:
    """Order goalkeeper then outfield lines right-to-left using ESPN position codes (`RB`, `CD-L`, `AM-R`)."""
    goalkeeper = min(starters, key=lambda p: position_key(p)[0])
    rest = sorted([p for p in starters if p is not goalkeeper], key=lambda p: (position_key(p)[0], position_key(p)[2]))
    ranks = [int(x) for x in re.findall(r"\d", formation or "")]
    if sum(ranks) != len(rest):
        d, a = (
            sum(1 for p in rest if position_key(p)[0] <= DEFENDER_MAX_DEPTH),
            sum(1 for p in rest if position_key(p)[0] >= ATTACKER_MIN_DEPTH),
        )
        ranks = [x for x in (d, len(rest) - d - a, a) if x]
    players, i = [espn_display_name(goalkeeper)], 0
    for n in ranks:
        players += [
            espn_display_name(p)
            for p in sorted(rest[i : i + n], key=lambda p: (-position_key(p)[1], position_key(p)[2]))
        ]
        i += n
    return "-".join(map(str, ranks)), players


def plain_text(fragment: str) -> str:
    """Turn an HTML fragment into plain text, keeping block boundaries as newlines."""
    t = re.sub(r"<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", fragment)
    return html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")


def singularize_reason(reason: str) -> str:
    """Singularize a French absence reason (`blessés` -> `blessé`)."""
    return " ".join(re.sub(r"([éute])s$", r"\1", m) for m in reason.split())


def parse_absence_list(body: str) -> list[str]:
    """Parse `Locatelli, Yildiz (blessés), Zhegrova (choix).` into singularized absence labels."""
    body = body.strip().rstrip(".").strip()
    if not body or re.match(r"(?i)aucun|incertain", body):
        return []
    result: list[str] = []
    pending: list[str] = []
    for x in (y.strip(" .") for y in re.split(r",(?![^()]*\))", body)):
        mm = re.match(r"(.+?)\s*\((.+)\)$", x)
        if mm:
            result += [f"{n} ({singularize_reason(mm.group(2))})" for n in pending + [mm.group(1)]]
            pending = []
        elif x:
            pending.append(x)
    return result + pending


def parse_rdj_lines(line: str) -> list[list[tuple[str, str | None]]]:
    """Parse a Rue des joueurs lineup string into lines of `(starter, alternative)` tuples."""
    ranks = []
    for section in re.split(r"\s+[-–—]\s+", line.strip().rstrip(".")):
        rank = []
        for raw in re.split(r",(?![^()]*\))", section):
            mm = re.match(r"\s*(.+?)\s*(?:\((?:ou|voire)\s+(.+?)\))?\s*$", raw)
            if mm and mm.group(1):
                rank.append((mm.group(1).strip(), (mm.group(2) or "").strip() or None))
        if rank:
            ranks.append(rank)
    return ranks


def _parse_rdj_teams(page: str) -> list[dict]:
    start = page.find("La composition probable")
    if start < 0:
        return []
    teams = []
    for block in plain_text(page[start : start + RDJ_TEXT_CHARS]).split("La composition probable")[1:]:
        mm = re.match(r"[^:\n]*:\s*([^\n]+)", block)
        if not mm:
            continue
        ranks = parse_rdj_lines(mm.group(1))
        if sum(len(r) for r in ranks) < PRESS_MIN_RDJ_PLAYERS:
            continue

        def absence_list(label: str, text: str = block) -> list[str]:
            """Read one absence list (`Absents`, `Incertains`) from a team block."""
            found = re.search(rf"\b{label}\s*:\s*([^\n]*)", text)
            return parse_absence_list(found.group(1)) if found else []

        team = RdjTeam(ranks=ranks, absent=absence_list("Absents?"), doubtful=absence_list("Incertains?"))
        teams.append(team.to_dict())
    return teams


def formation_hint(body: str) -> str | None:
    """Read `3-5-2`, « défense à trois » or « défense à quatre » in a title or standfirst, else None."""
    t = body.lower()
    m = re.search(r"\b([34])-(\d)-(\d)(?:-(\d))?\b", t)
    if m:
        return m.group(0)
    if re.search(r"défense à trois|trois défenseurs|trois axiaux|3 défenseurs|trois derrière", t):
        return "une défense à trois"
    if re.search(r"défense à quatre|quatre défenseurs|4 défenseurs|quatre derrière", t):
        return "une défense à quatre"
    return None


def _regroup_by_position(views: list[list[str]], followed_squad: list[Player]) -> list[list[str]]:
    """Rebuild the lines from ESPN positions; defenders outside the core backline are wingbacks on the flanks."""

    def rank(n: str) -> int:
        """Line rank of a press player from his ESPN position: 1 defence, 2 midfield, 3 attack."""
        return {"D": DEFENCE_RANK, "M": MIDFIELD_RANK, "F": ATTACK_RANK}.get(
            (find_player(n, followed_squad) or {}).get("poste", ""), MIDFIELD_RANK
        )

    if not (followed_squad and all((find_player(n, followed_squad) or {}).get("poste") for row in views for n in row)):
        return views
    defense = [n for row in views for n in row if rank(n) == DEFENCE_RANK]
    back_core = max(views, key=lambda row: sum(rank(n) == DEFENCE_RANK for n in row))
    wingbacks = [n for n in defense if n not in back_core]
    if len(wingbacks) == WINGBACKS and len(defense) == BACK_FIVE:
        defense = [wingbacks[0]] + [n for n in defense if n not in wingbacks] + [wingbacks[1]]
    return [
        row
        for row in (
            defense,
            [n for row in views for n in row if rank(n) == MIDFIELD_RANK],
            [n for row in views for n in row if rank(n) == ATTACK_RANK],
        )
        if row
    ]


def _is_plausible_eleven(lines: list[list[str]], body: str, followed_squad: list[Player]) -> bool:
    """Check ten distinct outfield players, all cited in the article, no goalkeeper, in two to four lines."""
    outfield = [n for row in lines for n in row]
    cited_names = set(words(body))
    return not (
        len(outfield) != OUTFIELD_PLAYERS
        or len(set(outfield)) != OUTFIELD_PLAYERS
        or not PLAUSIBLE_MIN_LINES <= len(lines) <= PLAUSIBLE_MAX_LINES
        or max(map(len, lines)) > PLAUSIBLE_MAX_PLAYERS_PER_LINE
        or any(words(n)[-1] not in cited_names for n in outfield)
        or any((find_player(n, followed_squad) or {}).get("poste") == "G" for n in outfield)
    )
