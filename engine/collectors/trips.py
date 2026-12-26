#!/usr/bin/env python3
"""Google Maps location history, received by mail.

The owner exports their Timeline from the Maps app and mails the file to themselves (a .json, or a .zip for a big one:
Gmail refuses an attachment over 25 MB). This script, without AI:
1. looks in Gmail (IMAP, read-only, core/gmail_imap.py) for recent mails with a .json or .zip attachment, sent by one
   of the addresses of routine-config.json -> deplacements.expediteurs or by the Gmail account itself: anything else
   is ignored (a mail is data, and a stranger could send a forged history);
2. reads each attachment with core/trips_store.py (phone export, Android or iPhone shape, or former Takeout files),
   merges it into deplacements-historique.json (the days of the new export replace the same days, the others stay);
3. names the frequent and recent places by reverse geocoding (Nominatim, OpenStreetMap, one request a second, at most
   deplacements.noms_par_passage per run, cached for good in lieux-cache.json); home and work keep the names Google
   gives them;
4. writes deplacements.json, the summary the tab reads (GET /trips).

A mail already read is never read again (its Gmail id is kept).
By hand: python3 collectors/trips.py [--fichier export.json|export.zip [--sans-noms]]
The page's Import button (POST /trips/import, api/write/__init__.py) runs it the same way, without naming places.
"""

from __future__ import annotations

import datetime
import email
import email.header
import email.message
import email.utils
import fcntl
import http.client
import imaplib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import trips_store  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import config_path, log_path, store_path  # noqa: E402

CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
TRIPS_CONFIG = CONFIG.get("deplacements", {})
# Besides the Gmail account itself; routine-config.json -> deplacements.expediteurs replaces this list.
DEFAULT_SENDERS = owner().trip_senders
USER_AGENT = {"User-Agent": "brief-perso/1.0 (tableau de bord personnel, usage privé)"}
NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse?"
NOMINATIM_TIMEOUT_SECONDS = 12
NOMINATIM_DELAY_SECONDS = 1.1  # the service allows one request a second
NOMINATIM_ZOOM_BUILDING = 18  # OpenStreetMap zoom level that resolves a building
ISO_DATE_CHARS = 10  # YYYY-MM-DD
GEOCODE_ERROR_MAX_CHARS = 60
MAX_UNZIPPED_BYTES = 700 * 2**20  # an attachment, once unzipped: beyond this it is not opened
BYTES_PER_MEGABYTE = 2**20
IMAP_TIMEOUT_SECONDS = 60
MAILS_READ_PER_PASS = 20  # the most recent matching mails
MAILS_REMEMBERED = 200
DEFAULT_MAIL_DAYS = 30
DEFAULT_NAMES_PER_PASS = 30
RECENT_PLACE_DAYS = 60
GEOCODE_RETRY_DAYS = 7  # a failed lookup is asked again after this many days
SUBJECT_MAX_CHARS = 40
DATE_HEADER_MAX_CHARS = 25
GMAIL_ALL_MAIL = '"[Gmail]/Tous les messages"'
LOCK_NAME = ".deplacements.verrou"
_GEOCODE_ERRORS = (OSError, urllib.error.URLError, http.client.HTTPException, ValueError, KeyError, TypeError)
_MAIN_ERRORS = (*_GEOCODE_ERRORS, imaplib.IMAP4.error, zipfile.BadZipFile, RuntimeError)

JsonSources = list[tuple[str, Any]]


@dataclass(slots=True)
class PlaceStats:
    """How often a place was visited, and whether it was visited recently: the order places get named in."""

    visit: dict[str, Any]
    visit_count: int = 0
    recent: bool = False


def _emit(*parts: object) -> None:
    """Write a line on stdout: refresh.py parses it and the journal shows it."""
    sys.stdout.write(" ".join(str(part) for part in parts) + "\n")


def write_json(path: Path, data: Any, indent: int | None = None) -> None:
    """Write through a temporary file so a reader (the server) never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    separators = None if indent else (",", ":")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=indent, separators=separators), encoding="utf-8")
    os.replace(temporary, path)


def decode_header_text(header: str | None) -> str:
    """A MIME-encoded mail header as plain text."""
    text = ""
    for chunk, charset in email.header.decode_header(header or ""):
        text += chunk.decode(charset or "utf-8", "replace") if isinstance(chunk, bytes) else chunk
    return text


def json_files(name: str | None, body: bytes) -> Iterator[tuple[str, Any]]:
    """Yield (name, decoded JSON) for a .json attachment or every .json inside a .zip."""
    name = (name or "").lower()
    if name.endswith(".zip") or body[:2] == b"PK":
        yield from _json_files_of_zip(body)
    elif name.endswith(".json"):
        try:
            yield name, json.loads(body.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            return


def _json_files_of_zip(body: bytes) -> Iterator[tuple[str, Any]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return
    for info in archive.infolist():
        if not info.filename.lower().endswith(".json") or info.is_dir():
            continue
        if info.file_size > MAX_UNZIPPED_BYTES:
            size_mb = info.file_size // BYTES_PER_MEGABYTE
            _emit(f"  {info.filename} : {size_mb} Mo une fois décompressé, trop gros, laissé de côté")
            continue
        try:
            yield info.filename, json.loads(archive.read(info).decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            continue


def import_sources(history: dict[str, Any], sources: JsonSources, origin: str) -> str | None:
    """Read the files of one mail (or file given by hand) and merge them into `history`.

    Returns a line for the journal, or None if none was a location history.
    """
    content = trips_store.ExportContent()
    names = []
    for name, data in sources:
        before = len(content.visits) + len(content.moves) + len(content.points)
        trips_store.read_export(data, content)
        if len(content.visits) + len(content.moves) + len(content.points) > before:
            names.append(name)
    if not names:
        return None
    days = trips_store.merge_into_history(history, content)
    history.setdefault("imports", []).append(
        {
            "quand": datetime.datetime.now().isoformat(timespec="minutes"),
            "origine": origin,
            "format": content.format,
            "fichiers": len(names),
            "visites": len(content.visits),
            "trajets": len(content.moves),
            "points": len(content.points),
            "du": min(days) if days else None,
            "au": max(days) if days else None,
        }
    )
    if not days:
        return f"{content.format} : vide"
    return (
        f"{content.format} : {len(content.visits)} visites, {len(content.moves)} trajets, "
        f"{len(content.points)} points, {len(days)} jours ({min(days)} → {max(days)})"
    )


def _fetched_tuple(response: tuple[str, list[Any]]) -> tuple[Any, ...] | None:
    """The (envelope, payload) pair of an IMAP FETCH answer, or None when the answer is not usable."""
    status, data = response
    if status != "OK" or not data or not isinstance(data[0], tuple):
        return None
    return data[0]


def _attachment_sources(message: email.message.Message) -> JsonSources:
    """The decoded JSON files of every .json or .zip attachment of a mail."""
    sources: JsonSources = []
    for part in message.walk():
        name = decode_header_text(part.get_filename() or "")
        if name.lower().endswith((".json", ".zip")):
            payload = part.get_payload(decode=True)
            sources.extend(json_files(name, payload if isinstance(payload, bytes) else b""))
    return sources


def _import_mail(
    mailbox: imaplib.IMAP4, mail_index: bytes, history: dict[str, Any], allowed: set[str], seen: set[str]
) -> str | None:
    """Import one mail; returns its journal line, or None when it is skipped (left out of the mails already seen)."""
    header = _fetched_tuple(
        mailbox.fetch(mail_index, "(X-GM-MSGID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")  # type: ignore[arg-type]  # typeshed says str; imaplib accepts the bytes id it listed
    )
    if header is None:
        return None
    gmail_id = re.search(r"X-GM-MSGID (\d+)", header[0].decode("ascii", "replace"))
    if not gmail_id or gmail_id.group(1) in seen:
        return None
    envelope = email.message_from_bytes(header[1])
    sender = email.utils.parseaddr(decode_header_text(envelope.get("From", "")))[1].lower()
    if sender not in allowed:
        return None  # not kept in mails_vus: adding the address to the settings makes the mail count
    body = _fetched_tuple(mailbox.fetch(mail_index, "(BODY.PEEK[])"))  # type: ignore[arg-type]  # typeshed says str; imaplib accepts the bytes id it listed
    if body is None:
        return None
    sources = _attachment_sources(email.message_from_bytes(body[1]))
    origin = "mail du " + (envelope.get("Date") or "?")[:DATE_HEADER_MAX_CHARS].strip()
    summary = import_sources(history, sources, origin) if sources else None
    seen.add(gmail_id.group(1))
    subject = decode_header_text(envelope.get("Subject", ""))[:SUBJECT_MAX_CHARS]
    return f"mail « {subject} » : " + (summary or "aucun historique de position dans les pièces jointes")


def read_gmail(history: dict[str, Any]) -> list[str]:
    """Import the recent export mails of authorized senders; returns the journal lines."""
    from core import gmail_imap
    from core.keychain_secrets import read_json_secret

    credentials = read_json_secret("gmail")
    if not credentials:
        return ["gmail non configuré"]
    senders = TRIPS_CONFIG.get("expediteurs", DEFAULT_SENDERS)
    allowed = {sender.lower() for sender in senders} | {credentials["adresse"].lower()}
    seen = set(history.setdefault("mails_vus", []))
    mailbox = gmail_imap.connect(credentials, timeout=IMAP_TIMEOUT_SECONDS)
    lines = []
    try:
        if mailbox.select(GMAIL_ALL_MAIL, readonly=True)[0] != "OK":
            mailbox.select("INBOX", readonly=True)
        days = TRIPS_CONFIG.get("jours_mail", DEFAULT_MAIL_DAYS)
        query = f"has:attachment newer_than:{days}d {{filename:json filename:zip}}"
        status, found = mailbox.search(None, "X-GM-RAW", '"' + query + '"')
        for mail_index in (found[0].split() if status == "OK" and found and found[0] else [])[-MAILS_READ_PER_PASS:]:
            line = _import_mail(mailbox, mail_index, history, allowed, seen)
            if line is not None:
                lines.append(line)
    finally:
        try:
            mailbox.logout()
        except (OSError, imaplib.IMAP4.error):
            pass  # the session is closed anyway: nothing useful to do about a failed goodbye
    history["mails_vus"] = sorted(seen)[-MAILS_REMEMBERED:]
    return lines


def _places_to_name(history: dict[str, Any], cache: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(key, visit) of the places that have no name yet: recent first, then the most visited."""
    recent_since = (datetime.date.today() - datetime.timedelta(days=RECENT_PLACE_DAYS)).isoformat()
    places: dict[str, PlaceStats] = {}
    for visit in history.get("visites", []):
        stats = places.setdefault(trips_store.place_key(visit), PlaceStats(visit))
        stats.visit_count += 1
        stats.recent = stats.recent or visit["t0"][:ISO_DATE_CHARS] >= recent_since
    retry_after = (datetime.date.today() - datetime.timedelta(days=GEOCODE_RETRY_DAYS)).isoformat()
    pending = []
    for key, stats in sorted(places.items(), key=lambda item: (not item[1].recent, -item[1].visit_count)):
        if trips_store.place_name(key, stats.visit, history, {})[0]:
            continue
        cached = cache.get(key)
        if cached and (cached.get("nom") or cached.get("le", "") >= retry_after):
            continue
        pending.append((key, stats.visit))
    return pending


def _reverse_geocode(visit: dict[str, Any]) -> dict[str, Any]:
    """The cache entry of one place from Nominatim (name, city, day of the lookup)."""
    query = {
        "lat": visit["lat"],
        "lon": visit["lon"],
        "format": "jsonv2",
        "zoom": NOMINATIM_ZOOM_BUILDING,
        "accept-language": "fr",
    }
    request = urllib.request.Request(NOMINATIM_URL + urllib.parse.urlencode(query), headers=USER_AGENT)
    with urllib.request.urlopen(request, timeout=NOMINATIM_TIMEOUT_SECONDS) as response:
        result = json.loads(response.read().decode("utf-8"))
    address = result.get("address") or {}
    street = " ".join(part for part in (address.get("house_number"), address.get("road")) if part)
    return {
        "nom": result.get("name") or street or None,
        "ville": address.get("city") or address.get("town") or address.get("village") or address.get("municipality"),
        "le": datetime.date.today().isoformat(),
    }


def name_places(history: dict[str, Any], cache: dict[str, Any], limit: int) -> int:
    """Reverse geocode frequent then recent places, never twice (failures retried after 7 days).

    Fills `cache` in place and returns the number of places named.
    """
    if limit <= 0:
        return 0
    named = 0
    for key, visit in _places_to_name(history, cache)[:limit]:
        try:
            cache[key] = _reverse_geocode(visit)
            named += 1
        except _GEOCODE_ERRORS as error:
            cache[key] = {"nom": None, "le": datetime.date.today().isoformat()}
            _emit(f"  nom de lieu : {type(error).__name__} {str(error)[:GEOCODE_ERROR_MAX_CHARS]}")
        time.sleep(NOMINATIM_DELAY_SECONDS)
    return named


def _collect_lines(history: dict[str, Any]) -> list[str]:
    """Import the file given by hand (--fichier) or the Gmail mails; returns the journal lines."""
    if "--fichier" not in sys.argv:
        lines = read_gmail(history)
        write_json(
            store_path("deplacements-releve.json", ensure=True),
            {"le": datetime.datetime.now().isoformat(timespec="minutes"), "lignes": lines},
        )  # refresh.py's clock
        return lines
    path = Path(sys.argv[sys.argv.index("--fichier") + 1]).expanduser()
    summary = import_sources(history, list(json_files(path.name, path.read_bytes())), f"fichier {path.name}")
    return [f"{path.name} : " + (summary or "aucun historique de position")]


def _read_places_cache() -> dict[str, Any]:
    try:
        return json.loads(trips_store.PLACES_CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _run() -> int:
    history = trips_store.load_history()
    lines = _collect_lines(history)
    imported = any(" : " in line and "aucun" not in line for line in lines)
    if lines or not trips_store.HISTORY_FILE.exists():
        write_json(trips_store.HISTORY_FILE, history)
    if not history.get("visites") and not history.get("trajets") and not history.get("points"):
        _emit("; ".join(lines) or "aucun export Google Maps reçu")
        return 0
    cache = _read_places_cache()
    # An import from the page answers at once (--sans-noms); the next run names the places.
    names_per_pass = TRIPS_CONFIG.get("noms_par_passage", DEFAULT_NAMES_PER_PASS)
    named = 0 if "--sans-noms" in sys.argv else name_places(history, cache, names_per_pass)
    if named:
        write_json(trips_store.PLACES_CACHE_FILE, cache, indent=1)
    if imported or named or not trips_store.SUMMARY_FILE.exists():
        write_json(trips_store.SUMMARY_FILE, trips_store.build_summary(history, cache), indent=1)
    summary = json.loads(trips_store.SUMMARY_FILE.read_text(encoding="utf-8"))
    days_line = f"{summary.get('n_jours', 0)} jours du {summary.get('premier')} au {summary.get('dernier')}"
    _emit("; ".join([*lines, f"{days_line}, {named} lieu(x) nommé(s)"]))
    return 0


def main() -> int:
    """Entry point: import, name places, write the summary, print the journal line parsed by refresh.py."""
    # The page's import (api/write/__init__.py) and the refresh run never merge at the same time.
    with open(log_path(LOCK_NAME, ensure=True), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _run()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except _MAIN_ERRORS as error:
        _emit(f"déplacements : échec {type(error).__name__} {error}")
        sys.exit(1)
