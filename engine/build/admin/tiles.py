"""The to-do, file-tidying and Outlook tiles of the admin tabs (read from the files the routines write).

"To do" of the home screen, files to tidy and Outlook mails to check, item by item: each tile carries its sheet
(`afFiche` in the template).

A state is read where it is live, whoever builds the page. While the Mac hosts (home-server docs/host-switch.md), the
units' variables point at the state the switch exported (hosted-apps/data), but file-sorter's audit writes next to its
own code, and only the Outlook pass still writes the count of mails to check (mail-state.json, which carried it, is no
longer written).

The dict keys of the tiles and the French texts are the page's wire contract and copy: they are not renamed here.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from build.context import CONFIG, INCIDENTS, date_fr
from build.formatters import PERCENT, SECONDS_PER_HOUR, plural
from build.store_incidents import report_store_failure
from build.wire_fields import OMITTED, add_set
from core.paths import store_path

# Beyond this age (hours), a figure is dated on its tile and the gap goes to incidents.json.
MAX_STATE_AGE_HOURS = {"files": 6, "outlook": 3}
TODO_STATE_FILE = store_path(
    "a-faire-etat.json"
)  # the Outlook mails already identified and the subfolders listed (not in git)
# A folder is listed again after 6 h: on the server, each listing is a call to Apple or Google.
SUBFOLDER_CACHE_SECONDS = 6 * SECONDS_PER_HOUR
SUBFOLDER_NAMES_SHOWN = 6
DRIVE_ID_TIMEOUT_SECONDS = 5
BYTES_PER_KB = 1e3
BYTES_PER_MB = 1e6
FRENCH_SPACING_KEYS = (
    "title",
    "action",
    "info",
    "why",
    "proposals",
    "dated",
    "more",
    "meta",
    "since",
    "motif",
    "reason",
)
SHOWN_NAME_FLAWS = 2  # reasons given for one badly named file


def candidate_dirs(variable: str, *others: Any) -> list[Path]:
    """Where a sorting's state may be: the unit's variable first, then the known places, without duplicates."""
    found: list[Path] = []
    for place in (os.environ.get(variable), *others):
        path = Path(place).expanduser() if place else None
        if path and path not in found:
            found.append(path)
    return found


def freshest_copy(
    name: str, dirs: list[Path], key: str | None = None
) -> tuple[Any, datetime.datetime | None, Path | None]:
    """The freshest copy of `name` in dirs: (data, naive local datetime, path), or (None, None, None).

    Freshness is the date written in the file under `key`, else the file's own.
    """
    best: tuple[Any, datetime.datetime | None, Path | None] = (None, None, None)
    for directory in dirs:
        try:
            data = json.loads((directory / name).read_text(encoding="utf-8"))
            when = (
                datetime.datetime.fromisoformat(data[key])
                if key and isinstance(data, dict) and data.get(key)
                else datetime.datetime.fromtimestamp((directory / name).stat().st_mtime)
            )
        except (OSError, ValueError, TypeError):
            continue
        when = when.astimezone().replace(tzinfo=None) if when.tzinfo else when
        if best[1] is None or when > best[1]:
            best = (data, when, directory / name)
    return best


def when_text(when: datetime.datetime) -> str:
    """ "lun. 16 nov., 22 h 20" (charter "Dates")."""
    return date_fr(when)


def page_safe_text(text: Any) -> str | None:
    """A text written by someone else (a spam's subject, a model's reason), safe to put in the page's data.

    Never "</script" in it: the build would refuse the whole page.
    """
    return str(text).replace("<", "‹") if text is not None else None


def french_spacing(node: Any, keys: tuple[str, ...] = FRENCH_SPACING_KEYS) -> Any:
    """French spacing in the texts of a tile and its sheet, in place.

    No line starts with ":", ";", "»", "%" or a month, none ends with "«".
    """
    if isinstance(node, list):
        for child in node:
            french_spacing(child, keys)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key in keys and isinstance(value, str):
                node[key] = re.sub(
                    r"(\d) (%|[a-zéû]+\.?)(?=[\s,.;)]|$)",
                    "\\1\u00a0\\2",
                    re.sub(r" ([:;»%])", "\u00a0\\1", value.replace("« ", "«\u00a0")),
                    flags=re.I,
                )
            else:
                french_spacing(value, keys)
    return node


def read_state_part(part: str) -> dict[str, Any]:
    """One part of a-faire-etat.json ({} when missing)."""
    return _read_state().get(part) or {}


def _read_state() -> dict[str, Any]:
    try:
        state = json.loads(TODO_STATE_FILE.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "a-traiter", TODO_STATE_FILE.name, "Tuiles à faire", error)
        return {}


def write_state_part(part: str, value: Any) -> None:
    """Write one part of a-faire-etat.json back (the file is read again just before: two parts, two writers)."""
    state = _read_state()
    state[part] = value
    temporary = TODO_STATE_FILE.with_name(f".{TODO_STATE_FILE.name}.{os.getpid()}.tmp")
    try:
        TODO_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        temporary.replace(TODO_STATE_FILE)
    except OSError as error:
        sys.stdout.write(f"accueil : a-faire-etat.json non écrit, {error}\n")


TIDY_KINDS = (  # file-sorter's audit (audit.py): its key, the sheet's group, what to do; in the sheet's order
    (
        "vrac",
        "En vrac, à côté de sous-dossiers",
        "Un dossier qui a des sous-dossiers ne garde pas de fichier à côté d'eux : range chacun dans un "
        "sous-dossier, crée-en un pour eux, ou archive ce que le tri propose d'archiver "
        "(dans 90 Archives, au même chemin).",
    ),
    (
        "noms",
        "Mal nommés",
        "Renomme-les « AAAA-MM-JJ Émetteur - Objet ». Un « (2) » porte le nom d'un autre document du dossier : "
        "précise son objet, ou supprime-le si c'est le même.",
    ),
    (
        "a_trier_vieux",
        "Dans « 00 À trier » depuis plus de 7 jours",
        "Le tri automatique n'a pas pu les ranger seul : range-les à la main, ou supprime-les.",
    ),
    (
        "telechargements_vieux",
        "Dans les Téléchargements du Mac depuis plus de 7 jours",
        "Ni des documents, ni assez petits pour le Drive : le tri les laisse sur le Mac. "
        "Range-les ailleurs, ou supprime-les.",
    ),
)


TIDY_PLACES = {
    "iCloud": ("iCloud Drive", "iCloud"),
    "Drive": ("Google Drive", "Drive"),
    "Téléchargements": ("Mac › Téléchargements", "Mac"),
}  # path, tile


# Why the audit (audit.py, SUSPECT_NAME, case-insensitive) finds a name outside the convention, the most telling
# first; {} is the part that matched.
TIDY_NAME_FLAWS = (
    (r"\(\d+\)", "« {} » : même nom qu'un autre document"),
    (r"^(?:Document|Scan|Numériser|image|téléchargement)\b", "nom donné par le scanner ou le navigateur"),
    (r"^IMG_\d", "nom donné par l'appareil photo"),
    (r"compressed", "« compressed » dans le nom"),
    (r"_", "tiret bas dans le nom"),
    (r"[0-9a-f]{8}-[0-9a-f]{4}", "« {} » passe pour un identifiant"),
    (r"^(?!.*[a-zà-ÿ]).{8,}\.\w+$", "nom sans lettre"),
)


REVIEW_DECISIONS = (
    "archiver",
    "garder",
    "supprimer",
)  # the review of the theme folders (file-sorter, review.json), proposals while it is on trial


def tidy_name_flaw(name: str) -> str:
    """Why the audit flags this name.

    A name in the convention ("AAAA-MM-JJ Émetteur - Objet") flagged only for a number that looks like an identifier
    (an invoice's "02F8EBBC-0002") is the audit's mistake, said as such.
    """
    matches = [(re.search(pattern, name, re.I), text) for pattern, text in TIDY_NAME_FLAWS]
    flaws = [text.format(match.group(0)) for match, text in matches if match]
    only_identifier = bool(flaws) and all("passe pour un identifiant" in flaw for flaw in flaws)
    if only_identifier and re.match(r"\d{4}-\d{2}(?:-\d{2})? .+ - .+", name):
        return flaws[0] + " : le nom suit la convention, rien à faire"
    return ", ".join(flaws[:SHOWN_NAME_FLAWS]) or "hors de la convention"


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _drive_item_id(path: Path) -> str | None:
    """Google Drive for desktop keeps each item's identifier in an attribute; none on the server's mount."""
    if sys.platform != "darwin":
        return None
    try:
        result = subprocess.run(
            ["/usr/bin/xattr", "-p", "com.google.drivefs.item-id#S", str(path)],
            capture_output=True,
            text=True,
            timeout=DRIVE_ID_TIMEOUT_SECONDS,
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _files_app_link(folder: str) -> str:
    """The Files app of the iPhone at an iCloud Drive folder: shareddocuments://, used by Shortcuts, not documented."""
    prefix = "shareddocuments:///private/var/mobile/Library/Mobile%20Documents/com~apple~CloudDocs/"
    return prefix + urllib.parse.quote(folder)


def _place_label(where: str, folder: str) -> str:
    return " › ".join([TIDY_PLACES.get(where, (where,))[0]] + (folder.split("/") if folder else []))


def _read_review(data: Any) -> dict[tuple[str | None, str], dict[str, Any]]:
    """The latest review decision per path ("root|path|size" keys), whatever the size."""
    review: dict[tuple[str | None, str], dict[str, Any]] = {}
    for key, entry in ((data if isinstance(data, dict) else {}).get("files") or {}).items():
        root, _, rest = key.partition("|")
        if isinstance(entry, dict) and entry.get("decision") in REVIEW_DECISIONS:
            place = (root, _nfc(rest.rpartition("|")[0]))
            if place not in review or (entry.get("time") or 0) > (review[place].get("time") or 0):
                review[place] = entry
    return review


@dataclass(slots=True)
class _TidyContext:
    """What the tile's groups share: the roots, what the page serves, the review, the subfolder cache."""

    roots: dict[str, Path]
    served_extensions: set[str]
    hidden_folders: set[str]
    review: dict[tuple[str | None, str], dict[str, Any]]
    cache: dict[str, Any]
    now: float
    listed: dict[str, Any] = field(default_factory=dict)

    def item(self, where: str, rel: str) -> dict[str, Any]:
        """One file of a group: its name, folder, the links to open it, the review's decision."""
        folder, _, name = rel.rpartition("/")
        entry: dict[str, Any] = {"name": name, "folder": _place_label(where, folder)}
        if where == "iCloud":
            served = Path(name).suffix.lower().lstrip(".") in self.served_extensions
            if served and rel.split("/")[0] not in self.hidden_folders:
                entry["open"] = "/documents/" + urllib.parse.quote(rel)
            entry["files_app"] = _files_app_link(folder)
        elif where == "Drive":
            ident = _drive_item_id(self.roots["Drive"] / rel)
            entry["open"] = (
                f"https://drive.google.com/open?id={ident}"
                if ident
                else "https://drive.google.com/drive/search?q=" + urllib.parse.quote(Path(name).stem)
            )
        if where == "Téléchargements" and os.path.isdir(
            self.roots[where] / rel
        ):  # a folder left there (an unzipped export)
            entry["folder_item"] = True
        decision = self.review.get(({"iCloud": "icloud", "Drive": "drive"}.get(where), rel))
        if decision:
            entry.update(decision=decision["decision"], reason=page_safe_text((decision.get("reason") or "").strip()))
        return entry

    def subfolders(self, where: str, folder: str) -> list[str]:
        """The subfolders of a folder, from the cache while it is younger than SUBFOLDER_CACHE_SECONDS."""
        key = f"{where}/{folder}"
        cached = self.cache.get(key)
        if not (cached and self.now - cached[0] < SUBFOLDER_CACHE_SECONDS):
            try:
                names = sorted(
                    _nfc(e.name)
                    for e in os.scandir(self.roots[where] / folder)
                    if e.is_dir() and not e.name.startswith(".")
                )
                cached = [self.now, names]
            except (OSError, KeyError):
                cached = cached or [self.now, []]
        self.listed[key] = cached
        return cached[1]


def _subfolder_info(subs: list[str], archive_count: int) -> str:
    if len(subs) > 1:
        shown = ", ".join(subs[:SUBFOLDER_NAMES_SHOWN]) + (" …" if len(subs) > SUBFOLDER_NAMES_SHOWN else "")
        first = f"À côté de {len(subs)} sous-dossiers : " + shown
    elif subs:
        first = (
            f"Un seul sous-dossier à côté, « {subs[0]} » : le sortir d'ici suffit, "
            "ou range ces fichiers dans un sous-dossier"
        )
    else:
        first = ""
    second = f"le tri propose d'en archiver {archive_count}" if archive_count else ""
    return " · ".join(filter(None, [first, second]))


def _loose_files_group(group: dict[str, Any], paths: list[str], context: _TidyContext) -> None:
    """The "loose files" group: files next to subfolders, by folder (most files first)."""
    by_folder: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for path in paths:
        where, _, rel = path.partition("/")
        entry = context.item(where, rel)
        entry.pop("folder")
        entry.pop("files_app", None)  # said once, by its folder
        by_folder.setdefault((where, rel.rpartition("/")[0]), []).append(entry)
    group["folders"] = []
    for (where, folder), files in sorted(by_folder.items(), key=lambda x: (-len(x[1]), x[0])):
        archive_count = sum(f.get("decision") == "archiver" for f in files)
        row = {
            "label": _place_label(where, folder),
            "count": len(files),
            "info": _subfolder_info(context.subfolders(where, folder), archive_count),
            "files": files,
        }
        if where == "iCloud":
            row["files_app"] = _files_app_link(folder)
        elif where == "Drive":
            ident = _drive_item_id(context.roots["Drive"] / folder)
            if ident:
                row["drive"] = f"https://drive.google.com/drive/folders/{ident}"
        group["folders"].append(row)


def _old_file_meta(path: Path) -> str | None:
    """ "1,2 Mo · depuis le 3 nov." for a file left in "00 À trier": its size and how long it has been there."""
    try:
        stat = path.stat()
    except OSError:
        return None
    since = datetime.datetime.fromtimestamp(max(stat.st_mtime, stat.st_ctime))
    if stat.st_size >= BYTES_PER_MB:
        size = f"{stat.st_size / BYTES_PER_MB:.1f} Mo".replace(".", ",")
    else:
        size = f"{max(1, round(stat.st_size / BYTES_PER_KB))} Ko"
    return f"{size} · depuis le {date_fr(since, 'date')}"


def _listed_files_group(group: dict[str, Any], key: str, paths: list[str], context: _TidyContext) -> None:
    """A plain list of files, with why a name is flagged or how old a forgotten file is."""
    group["files"] = []
    for path in paths:
        where, _, rel = path.partition("/")
        entry = context.item(where, rel)
        if key == "noms":
            entry["why"] = tidy_name_flaw(entry["name"])
        elif key == "a_trier_vieux" and where in context.roots:  # its size and how long it has been there, to decide
            meta = _old_file_meta(context.roots[where] / rel)
            if meta:
                entry["meta"] = meta
        group["files"].append(entry)


def _tidy_groups(
    audit: dict[str, Any], context: _TidyContext, review_when: datetime.datetime | None
) -> list[dict[str, Any]]:
    groups = []
    for key, title, action in TIDY_KINDS:
        paths = [_nfc(p) for p in audit.get(key) or [] if "/" in p]
        if not paths:
            continue
        group: dict[str, Any] = {"title": title, "count": len(paths), "action": action}
        if key == "vrac":
            _loose_files_group(group, paths, context)
        else:
            _listed_files_group(group, key, paths, context)
        files = group.get("files") or [f for row in group.get("folders") or [] for f in row["files"]]
        if review_when and any(f.get("decision") for f in files):
            group["proposals"] = (
                f"relecture du tri du {date_fr(review_when, 'date')}, à l'essai : rien ne bouge sans toi"
            )
        groups.append(group)
    return groups


def _tidy_reason(audit: dict[str, Any]) -> str:
    """The tile's one line: where the files are and how many of each kind."""
    counts = {key: len(audit.get(key) or []) for key, _, _ in TIDY_KINDS}
    places = [
        short
        for where, (_, short) in TIDY_PLACES.items()
        if any(p.startswith(where + "/") for key in counts for p in audit.get(key) or [])
    ]
    loose_folders = len({p.rpartition("/")[0] for p in audit["vrac"]}) if counts["vrac"] else 0
    parts = [
        " et ".join(", ".join(places).rsplit(", ", 1)),
        f"{counts['vrac']} en vrac dans {plural(loose_folders, 'dossier')}" if counts["vrac"] else "",
        f"{counts['noms']} mal nommé{'s' if counts['noms'] > 1 else ''}" if counts["noms"] else "",
        f"{counts['a_trier_vieux']} dans « 00 À trier »" if counts["a_trier_vieux"] else "",
        f"{counts['telechargements_vieux']} dans les Téléchargements du Mac" if counts["telechargements_vieux"] else "",
    ]
    return " · ".join(filter(None, parts))


def _tidy_roots(home: Path, papers: dict[str, Any]) -> dict[str, Path]:
    return {
        "iCloud": Path(papers.get("racine") or "~/Library/Mobile Documents/com~apple~CloudDocs").expanduser(),
        "Drive": Path((papers.get("drive") or {}).get("racine") or "~/Google Drive").expanduser(),
        "Téléchargements": home / "Downloads",
    }


def tidy_tile() -> dict[str, Any] | None:
    """The "files to tidy" tile and its sheet, or None.

    Sources: file-sorter's audit (tidiness-state.json, written by every pass of the Mac's sorting and relayed to the
    server every 5 minutes by mac-relay), the review's proposals (review.json, the server's sorting; the copy the switch
    exported while the Mac hosts), the folders themselves for their subfolders, and Google Drive for desktop for the
    Drive's links (Mac).
    """
    home = Path.home()
    audit, when, _ = freshest_copy(
        "tidiness-state.json",
        candidate_dirs(
            "DASHBOARD_FILE_SORTING",
            home / ".local/share/file-sorter",
            home / ".local/share/hosted-apps/data/file-sorting",
            home / "data/file-sorting",
        ),
        "date",
    )
    if not audit or not audit.get("total") or when is None:  # `when` is None only when no audit copy was found
        return None
    papers = CONFIG.get("papiers") or {}
    review_dirs = candidate_dirs(
        "DASHBOARD_FILE_SORTING", home / ".local/share/hosted-apps/data/file-sorting", home / "data/file-sorting"
    )
    review_data, review_when, _ = freshest_copy("review.json", review_dirs)
    context = _TidyContext(
        roots=_tidy_roots(home, papers),
        served_extensions={e.lower() for e in papers.get("extensions", ["pdf"])},  # what /documents/ serves (server.py)
        hidden_folders=set(papers.get("dossiers_exclus", [])),
        review=_read_review(review_data),
        cache=read_state_part("subfolders"),
        now=time.time(),
    )
    groups = _tidy_groups(audit, context, review_when)
    write_state_part("subfolders", context.listed)
    reason = _tidy_reason(audit)
    sheet: dict[str, Any] = {"kind": "files", "groups": groups}
    if (datetime.datetime.now() - when).total_seconds() > MAX_STATE_AGE_HOURS["files"] * SECONDS_PER_HOUR:
        INCIDENTS.append(("papiers", f"Audit des fichiers à ranger pas à jour : dernier relevé le {when_text(when)}"))
        reason = f"Au relevé du {when_text(when)} : {reason}"
        sheet["dated"] = f"État du relevé du {when_text(when)}, le dernier reçu."
    return french_spacing(
        {
            "theme": "papiers",
            "rubrique": "Fichiers",
            "ico": "papiers",
            "titre": f"{plural(audit['total'], 'fichier')} à ranger",
            "motif": reason,
            "priorite": "basse",
            "fiche": sheet,
        }
    )


OUTLOOK_JUNK, OUTLOOK_INBOX = (
    "Courrier indésirable",
    "Boîte de réception Outlook",
)  # the pass's names for its folders (imap-pass.py, PLACE)


OUTLOOK_GONE = {
    "remis en boîte",
    "spam supprimé",
    "archivé",
    "récupéré dans Gmail",
}  # the pass moved the mail: it no longer waits


OUTLOOK_FOLDERS = {
    "junk": ("le courrier indésirable", "https://outlook.live.com/mail/0/junkemail"),
    "inbox": ("la boîte de réception", "https://outlook.live.com/mail/0/inbox"),
}


@dataclass(slots=True)
class OutlookTile:
    """A home tile of the Outlook pass, in the "À traiter" section with the Outlook brand.

    Wire keys in order: theme, rubrique, ico, marque, titre, motif, priorite, then fiche when the tile opens a sheet.
    """

    title: str
    reason: str
    priority: str
    sheet: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {
            "theme": "a-traiter",
            "rubrique": "À traiter",
            "ico": "mail",
            "marque": "outlook.live.com",
            "titre": self.title,
            "motif": self.reason,
            "priorite": self.priority,
        }
        add_set(out, ("fiche", self.sheet))
        return out


# (folder, verdict, the group's title, what to look at, why the mail waits), in the sheet's order.
OUTLOOK_GROUPS = (
    (
        "junk",
        "legitime",
        "Courrier indésirable · jugés légitimes",
        "Tu l'attendais ? Remets-le en boîte.",
        "Le tri le juge légitime, mais il ne remet seul en boîte que les expéditeurs qu'il connaît.",
    ),
    (
        "junk",
        "douteux",
        "Courrier indésirable · douteux",
        "Regarde l'adresse de l'expéditeur.",
        "Le tri n'a pas su trancher. Si elle ne correspond pas au nom affiché, c'est de l'hameçonnage : "
        "supprime sans ouvrir de lien.",
    ),
    (
        "junk",
        "spam",
        "Courrier indésirable · spam",
        "Sans doute à supprimer.",
        "Le tri le juge indésirable, mais il n'en est pas assez sûr, ou l'expéditeur est connu.",
    ),
    (
        "junk",
        "",
        "Courrier indésirable · sans avis",
        "Rien à faire pour l'instant.",
        "Le modèle local n'a pas répondu : le passage suivant réessaie.",
    ),
    (
        "inbox",
        "spam",
        "Boîte de réception · jugés spam",
        "Sans doute de la publicité.",
        "Resté dans Outlook, sans partir vers Gmail.",
    ),
    (
        "inbox",
        "douteux",
        "Boîte de réception · douteux",
        "Regarde l'adresse de l'expéditeur.",
        "Le tri n'a pas su trancher : le mail reste dans Outlook, sans partir vers Gmail.",
    ),
    (
        "inbox",
        "",
        "Boîte de réception · expéditeurs inconnus",
        "Tu connais cet expéditeur ?",
        "Un mail d'un inconnu n'entre jamais dans Gmail sans toi.",
    ),
    (
        "inbox",
        "refuse",
        "Boîte de réception · refusés par Gmail",
        "Tu l'attendais ? Envoie-le dans Gmail.",
        "Le dépôt automatique a été refusé : expéditeur inconnu ou mal authentifié.",
    ),
    (
        "inbox",
        "legitime",
        "Boîte de réception · jugés légitimes",
        "Sans doute à garder.",
        "Pas encore déposé dans Gmail.",
    ),
)


OUTLOOK_OTHERS = (  # a verdict not above
    ("junk", None, "Courrier indésirable · à vérifier", "Lis-le avant de choisir.", ""),
    ("inbox", None, "Boîte de réception · à vérifier", "Lis-le avant de choisir.", ""),
)


def _waiting_keys(raw: Any) -> list[tuple[str, str, str]]:
    """(folder, UID, verdict) of each mail still waiting, from "FOLDER:UID[:verdict]" strings."""
    parts = [key.split(":") for key in raw if isinstance(key, str)]
    return [(p[0], p[1], p[2] if len(p) > 2 else "") for p in parts if len(p) >= 2 and p[1].isdigit()]


def _place_of(folder: str) -> str:
    return OUTLOOK_INBOX if folder == "INBOX" else OUTLOOK_JUNK


def _signature(row: dict[str, Any]) -> tuple[Any, ...]:
    return (row["place"], row["sender"], row["subject"], row["since"])


def _verdict_of(rest: str, match: re.Match[str] | None) -> str:
    if match:
        return {"légitime": "legitime"}.get(match.group(1), match.group(1))
    return "refuse" if "dépôt dans Gmail refusé" in rest else ""


def _read_activity(lines: list[str]) -> tuple[list[dict[str, Any]], str | None]:
    """Every mail the journal saw waiting, in order of arrival (flagged closed once the pass moved it), and the time
    of the last complete pass."""
    mails: list[dict[str, Any]] = []
    by_identity: dict[tuple[Any, str, str], list[dict[str, Any]]] = {}  # (place, sender, subject) -> still waiting
    last = None
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        action = event.get("action")
        if action == "passage terminé":
            last = event.get("time")
        if action != "à vérifier" and action not in OUTLOOK_GONE:
            continue
        sender, _, rest = (event.get("detail") or "").partition(" : ")
        mine = by_identity.setdefault((event.get("from"), sender, event.get("object") or ""), [])
        if action in OUTLOOK_GONE:
            if mine:
                mine.pop(0)["open"] = False
            continue
        match = re.search(r"jugé (légitime|douteux|spam) \(sûr à (\d+) %\)", rest)
        verdict = _verdict_of(rest, match)
        # A mail already waiting is logged again only when its verdict changes: the same verdict again is another mail.
        row = next((r for r in mine if r["run"] != event.get("run") and r["verdict"] != verdict), None)
        if row is None:
            row = {
                "place": event.get("from"),
                "sender": sender,
                "subject": event.get("object") or "",
                "since": event.get("time") or "",
                "open": True,
            }
            mine.append(row)
            mails.append(row)
        confidence = event.get("confidence")
        row.update(
            run=event.get("run"),
            verdict=verdict,
            confidence=confidence
            if isinstance(confidence, (int, float))
            else int(match.group(2)) / PERCENT
            if match
            else None,
            reason=re.split(r", jugé | ; ", rest)[0],
        )
    return mails, last


def _bind_keys_to_mails(keys: list[tuple[str, str, str]], waiting: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Bind each waiting (folder, UID) once to a journal mail, by order of arrival and verdict; the binding is kept.

    The events carry no UID, but a folder's UIDs grow with it: a mail the owner deletes themselves (which logs nothing)
    never shifts the others.
    """
    wanted = {f"{f}:{u}" for f, u, _ in keys}
    bound = {k: v for k, v in read_state_part("outlook").items() if k in wanted and isinstance(v, dict)}
    taken = {_signature(v) for v in bound.values() if all(x in v for x in ("place", "sender", "subject", "since"))}
    for where in {_place_of(f) for f, _, _ in keys}:
        unbound = sorted(
            (k for k in keys if _place_of(k[0]) == where and f"{k[0]}:{k[1]}" not in bound), key=lambda k: int(k[1])
        )
        candidates = [r for r in waiting if r["place"] == where and _signature(r) not in taken]
        first, position = [], 0  # the earliest place of each key, the keys before it placed as early as possible
        for key in unbound:
            while position < len(candidates) and candidates[position]["verdict"] != key[2]:
                position += 1
            first.append(position)
            position += 1
        if not unbound or first[-1] >= len(candidates):
            continue  # no binding in order and by verdict: these mails are listed without their details
        end = len(candidates)
        for i in range(len(unbound) - 1, -1, -1):  # then each as late as it can: unbound keys are the latest mails
            position = end - 1
            while position > first[i] and candidates[position]["verdict"] != unbound[i][2]:
                position -= 1
            chosen = candidates[position]
            bound[f"{unbound[i][0]}:{unbound[i][1]}"] = {x: chosen[x] for x in ("place", "sender", "subject", "since")}
            end = position
    return bound


@dataclass(slots=True)
class OutlookWaitingMail:
    """A mail the last Outlook pass left to check (English wire keys); `key` names it in POST /outlook-decision."""

    key: str
    folder: str
    verdict: Any
    subject: Any
    sender: Any
    since: str | None
    order: str
    confidence: Any
    reason: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "key": self.key,
            "folder": self.folder,
            "verdict": self.verdict,
            "subject": self.subject,
            "sender": self.sender,
            "since": self.since,
            "order": self.order,
            "confidence": self.confidence,
            "reason": self.reason,
        }


@dataclass(slots=True)
class OutlookGroup:
    """A group of the Outlook sheet (English wire keys)."""

    title: str
    count: int
    action: str
    why: str
    folder: str
    link: str
    mails: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "title": self.title,
            "count": self.count,
            "action": self.action,
            "why": self.why,
            "folder": self.folder,
            "link": self.link,
            "mails": self.mails,
        }


def outlook_waiting(directory: Path) -> tuple[list[dict[str, Any]], datetime.datetime | None]:
    """The mails the last Outlook pass left "à vérifier", one by one, and the time of its last complete pass.

    activity-waiting.json gives each one's folder, IMAP UID and verdict (imap-pass.py, save_waiting); activity.jsonl its
    sender, subject and reason, logged when it starts waiting or its verdict changes (review_once), and its end when the
    pass moves it (OUTLOOK_GONE). The binding of UIDs to events is kept in a-faire-etat.json.
    """
    try:
        raw_keys = json.loads((directory / "activity-waiting.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], None
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "a-traiter", "activity-waiting.json", "Tri Outlook", error)
        return [], None
    try:
        lines = (directory / "activity.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return [], None
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "a-traiter", "activity.jsonl", "Tri Outlook", error)
        return [], None
    keys = _waiting_keys(raw_keys)
    mails, last = _read_activity(lines)
    waiting = [m for m in mails if m["open"]]
    bound = _bind_keys_to_mails(keys, waiting)
    write_state_part("outlook", bound)
    rows = []
    for folder, uid, verdict in keys:
        binding = bound.get(f"{folder}:{uid}") or {}
        mail = next((m for m in waiting if binding and _signature(m) == _signature(binding)), None)
        since = datetime.datetime.fromisoformat(binding["since"]) if binding.get("since") else None
        rows.append(
            OutlookWaitingMail(
                key=f"{folder}:{uid}",
                folder="inbox" if folder == "INBOX" else "junk",
                verdict=verdict,
                subject=page_safe_text(binding.get("subject")),
                sender=page_safe_text(binding.get("sender")),
                since=date_fr(since, "date") if since else None,
                order=binding.get("since") or "",
                confidence=mail["confidence"] if mail and mail["verdict"] == verdict else None,
                reason=page_safe_text(mail["reason"]) if mail else None,
            ).to_dict()
        )
    if not last:
        return rows, None
    last_seen = datetime.datetime.fromisoformat(last)
    return rows, last_seen.astimezone().replace(tzinfo=None) if last_seen.tzinfo else last_seen


def outlook_groups(mails: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sheet's groups, in order: each (folder, verdict) of OUTLOOK_GROUPS, then the verdicts not listed there."""
    known = {g[:2] for g in OUTLOOK_GROUPS}
    groups = []
    for folder, verdict, title, action, why in OUTLOOK_GROUPS + OUTLOOK_OTHERS:
        selected = [
            m
            for m in mails
            if m["folder"] == folder
            and (m["verdict"] == verdict if verdict is not None else (folder, m["verdict"]) not in known)
        ]
        if selected:
            groups.append(
                OutlookGroup(
                    title=title,
                    count=len(selected),
                    action=action,
                    why=why,
                    folder=OUTLOOK_FOLDERS[folder][0],
                    link=OUTLOOK_FOLDERS[folder][1],
                    mails=selected,
                ).to_dict()
            )
    return groups


@dataclass(slots=True)
class ReconnectSheet:
    """Sheet of a tile asking for a sign-in: the page opens the « Se reconnecter » steps of `key`
    (RK_RECONNECTIONS of src/js/blocks/10c-reconnect.js), the same sheet as the car and the problems."""

    key: str

    def to_dict(self) -> dict[str, str]:
        """Serialize to the wire dict."""
        return {"kind": "reconnexion", "cle": self.key}


def _reconnect_tile() -> dict[str, Any]:
    """The tile asking to sign in to Outlook again once the hourly pass can no longer read the mailbox."""
    return OutlookTile(
        title="Reconnecter le compte Outlook",
        reason="le passage horaire ne lit plus la boîte",
        priority="moyenne",
        sheet=ReconnectSheet("outlook").to_dict(),
    ).to_dict()


def _freshest_outlook_state() -> tuple[Any, datetime.datetime | None, Path | None]:
    """The freshest copy of the Outlook pass's state across the hosts' data folders."""
    home, mail = Path.home(), os.environ.get("DASHBOARD_MAIL_SORTING")
    return freshest_copy(
        "outlook-state.json",
        candidate_dirs(
            "DASHBOARD_OUTLOOK_SORTING",
            Path(mail).expanduser().parent / "outlook-sorting" if mail else None,
            home / ".local/share/hosted-apps/data/outlook-sorting",
            home / "data/outlook-sorting",
            home / ".local/share/outlook-spam-sorter",
        ),
        "maj",
    )


def outlook_state_folder() -> Path | None:
    """The folder where the Outlook pass keeps its state on this host, None without a readable state."""
    state_path = _freshest_outlook_state()[2]
    return state_path.parent if state_path else None


def _outlook_sheet(mails: list[dict[str, Any]], to_check: int) -> dict[str, Any]:
    """The sheet of the mails to check, with a note for those the sorting journal does not detail."""
    sheet: dict[str, Any] = {
        "kind": "outlook",
        "groups": outlook_groups(mails),
    }
    if to_check > len(mails):
        missing = plural(to_check - len(mails), "mail")
        sheet["more"] = (
            f"{'Et ' if mails else ''}{missing} que le journal du tri ne détaille pas : "
            "ouvre le courrier indésirable et la boîte de réception d'Outlook."
        )
    return sheet


def outlook_tiles() -> list[dict[str, Any]]:
    """The Outlook tiles: the mails to check, with their sheet, and the reconnection once the grant has expired.

    The state is the Outlook pass's own (outlook-state.json, every hour at :20), in its data folder, next to mail
    sorting's on both hosts (data/outlook-sorting).
    """
    state, when, state_path = _freshest_outlook_state()
    if not state or when is None or state_path is None:  # a parsed copy always has a date and a path
        return []
    tiles: list[dict[str, Any]] = []
    failure = state.get("echec") or ""
    if "Session Outlook" in failure:
        tiles.append(_reconnect_tile())
    elif failure:
        INCIDENTS.append(("a-traiter", f"Tri Outlook en échec : {failure}"))
    to_check = state.get("a_verifier") or 0
    if not to_check:
        return tiles
    mails, last = outlook_waiting(state_path.parent)
    # A failed pass rewrites the state's date, not its count: the last complete pass says how old the count is.
    last = last or when
    per_folder = {k: sum(m["folder"] == k for m in mails) for k in OUTLOOK_FOLDERS}  # where they are, details or not
    mails = sorted((m for m in mails if m["subject"] is not None), key=lambda m: m.pop("order"))
    reason = ", ".join(f"{per_folder[k]} dans {OUTLOOK_FOLDERS[k][0]}" for k in ("junk", "inbox") if per_folder[k])
    sheet = _outlook_sheet(mails, to_check)
    if (datetime.datetime.now() - last).total_seconds() > MAX_STATE_AGE_HOURS["outlook"] * SECONDS_PER_HOUR:
        INCIDENTS.append(("a-traiter", f"Tri Outlook : aucun passage terminé depuis le {date_fr(last)}"))
        reason = f"Au passage du {when_text(last)} : {reason}"
        sheet["dated"] = f"État du passage du {when_text(last)}, le dernier terminé."
    tiles.insert(
        0,
        french_spacing(
            OutlookTile(
                title=f"{plural(to_check, 'mail')} Outlook à vérifier", reason=reason, priority="basse", sheet=sheet
            ).to_dict()
        ),
    )
    return tiles
