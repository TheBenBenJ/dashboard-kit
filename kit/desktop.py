"""What the other programs of the machine already know: mail accounts, calendars, feeds. A shared door for providers.

Only the settings files listed here are opened, never a password store nor a browser. An address may be a secret by
itself (the private link of a calendar): it is given to the provider, whose manifest says which fields are hidden.
"""

from __future__ import annotations

import configparser
import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

THUNDERBIRD, GNOME, NEWSBOAT = "Thunderbird", "Comptes en ligne GNOME", "Newsboat"
THUNDERBIRD_PROFILES = (
    ".thunderbird/*/prefs.js",
    ".var/app/org.mozilla.Thunderbird/.thunderbird/*/prefs.js",  # Flatpak
    "snap/thunderbird/common/.thunderbird/*/prefs.js",
    "Library/Thunderbird/Profiles/*/prefs.js",  # macOS
)
GNOME_ACCOUNTS = ".config/goa-1.0/accounts.conf"
NEWSBOAT_FEEDS = (".newsboat/urls", ".config/newsboat/urls")
PREFERENCE = re.compile(r'^user_pref\("([^"]+)", (.+)\);$', re.MULTILINE)
GOOGLE_MAIL = "imap.gmail.com"
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MailAccount:
    """A mailbox read over IMAP by a program."""

    host: str
    user: str
    source: str


@dataclass(frozen=True, slots=True)
class KnownCalendar:
    """A calendar followed by a program: `kind` is ics (a link), caldav, or google (whose link is not known)."""

    kind: str
    name: str
    address: str
    user: str
    source: str


def _text(path: Path) -> str:
    """A settings file, empty when it is not there or not ours to read."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        LOG.debug("%s left out: %s", path, error)
        return ""


def _value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return ""


def _thunderbird(home: Path) -> Iterator[tuple[Path, dict[str, dict[str, Any]], dict[str, dict[str, Any]]]]:
    """Each profile: its folder, its servers and its calendars, by id."""
    for pattern in THUNDERBIRD_PROFILES:
        for path in sorted(home.glob(pattern)):
            found = {key: _value(raw) for key, raw in PREFERENCE.findall(_text(path))}
            yield path.parent, _grouped(found, "mail.server."), _grouped(found, "calendar.registry.")


def _grouped(preferences: dict[str, Any], prefix: str) -> dict[str, dict[str, Any]]:
    """« mail.server.server1.hostname » under its server: {server1: {hostname: …}}."""
    groups: dict[str, dict[str, Any]] = {}
    for key, value in preferences.items():
        if key.startswith(prefix) and key.count(".") > prefix.count("."):
            ident, name = key.removeprefix(prefix).split(".", 1)
            groups.setdefault(ident, {})[name] = value
    return groups


def _gnome(home: Path) -> Iterator[configparser.SectionProxy]:
    """The accounts of GNOME's settings (Google, Nextcloud, IMAP…)."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(_text(home / GNOME_ACCOUNTS))
    except configparser.Error as error:
        LOG.debug("GNOME accounts left out: %s", error)
    for name in parser.sections():
        yield parser[name]


def mail_accounts(home: Path) -> list[MailAccount]:
    """The IMAP mailboxes known here, each one once."""
    found = []
    for _, servers, _ in _thunderbird(home):
        for server in servers.values():
            if server.get("type") == "imap" and server.get("hostname") and server.get("userName"):
                found.append(MailAccount(server["hostname"], server["userName"], THUNDERBIRD))
    for account in _gnome(home):
        user = account.get("PresentationIdentity") or account.get("Identity") or ""
        if account.get("Provider") == "google" and account.get("MailEnabled") != "false":
            found.append(MailAccount(GOOGLE_MAIL, user, GNOME))
        elif account.get("Provider") == "imap_smtp" and account.get("ImapHost"):
            found.append(MailAccount(account["ImapHost"], account.get("ImapUserName") or user, GNOME))
    return list({(item.host, item.user): item for item in reversed(found)}.values())[::-1]


def calendars(home: Path) -> list[KnownCalendar]:
    """The calendars that come from the web; those kept only in a program are left out."""
    found = []
    for _, _, registry in _thunderbird(home):
        for item in registry.values():
            address = str(item.get("uri") or "")
            if item.get("type") in ("ics", "caldav") and re.match(r"(https?|webcal)://", address):
                name, user = str(item.get("name") or ""), str(item.get("username") or "")
                found.append(KnownCalendar(item["type"], name, address, user, THUNDERBIRD))
    for account in _gnome(home):
        user = account.get("PresentationIdentity") or account.get("Identity") or ""
        if account.get("CalendarEnabled") == "false":
            continue
        if account.get("Provider") == "google":
            found.append(KnownCalendar("google", user, "", user, GNOME))
        elif account.get("Provider") == "owncloud" and (account.get("CalDavUri") or account.get("Uri")):
            address = account.get("CalDavUri") or account.get("Uri") or ""
            found.append(KnownCalendar("caldav", user, address, account.get("Identity") or "", GNOME))
    return found


def feeds(home: Path) -> dict[str, list[str]]:
    """The news feeds followed, by program."""
    lines = [line.split()[0] for path in NEWSBOAT_FEEDS for line in _text(home / path).splitlines() if line.strip()]
    found = {NEWSBOAT: lines, THUNDERBIRD: []}
    for profile, _, _ in _thunderbird(home):
        for path in sorted(profile.glob("Mail/*/feeds.json")):
            subscriptions = _value(_text(path))
            if isinstance(subscriptions, list):
                found[THUNDERBIRD] += [str(item.get("url")) for item in subscriptions if isinstance(item, dict)]
    web = {name: [url for url in dict.fromkeys(urls) if url.startswith("http")] for name, urls in found.items()}
    return {name: urls for name, urls in web.items() if urls}
