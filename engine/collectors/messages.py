#!/usr/bin/env python3
"""Recent conversations of Messages and WhatsApp for Mac, and missed calls, read on the Mac for « À traiter ».

Only the Mac holds them: Messages keeps iMessage, SMS and RCS in `~/Library/Messages/chat.db`, WhatsApp for Mac in its
group container, the call history (the iPhone's calls, synced by iCloud) in `~/Library/Application Support/
CallHistoryDB`. All are read locally and read-only by the small « Dashboard messages » app compiled from
`collectors/mac/messages-reader.swift`, which alone carries the Full Disk Access and the Contacts access (granted once).
No unofficial WhatsApp API, no account linked anywhere: nothing can get the account banned.

  python3 collectors/messages.py --relay   on the Mac, run by the Mac relay (home-server mac/mac-relay.sh) every
                                           5 minutes: writes dashboard-messages.json into ~/Library/Caches, which the
                                           relay pushes to the server (core/messages_relay.py)

Without the Full Disk Access (lost at each rebuild of the app), macOS opens a window at every launch: the relay then
starts the app once every 6 hours only. Typed in a Terminal, the command starts it at once.

The server only reads the relayed file (write_brief_parts/message_pipeline.py). Settings: the optional `messages`
section of routine-config.json (`jours`, `par_conversation`, `conversations`).
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import math
import os
import plistlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.incident_log import report_incident  # noqa: E402
from collectors.shared.mac_apps import adopt_legacy_apps, app_path  # noqa: E402
from core.clock import paris_now  # noqa: E402
from core.json_store import write_json_atomic  # noqa: E402
from core.messages_relay import (  # noqa: E402
    READ_SOURCES,
    RELAY_FILE,
    SOURCE_STATE_DENIED,
    SOURCES,
    Conversation,
    MessagesRelay,
    MissedCall,
    RelayedMessage,
    read_relay,
)
from core.owner import owner  # noqa: E402
from core.paths import config_path, mac_collector_path, mac_relay_path  # noqa: E402

APP = app_path("Dashboard messages.app")
APP_BINARY = APP / "Contents" / "MacOS" / "messages-reader"
APP_SOURCE_HASH = APP / "Contents" / "Resources" / "source.sha256"  # the reader's source the app was built from
APP_BUNDLE_ID = (
    f"{owner().mac.app_prefix}.dashboard.messages"  # macOS attaches the granted accesses to it: never rename
)
READER_SOURCE = "messages-reader.swift"
APP_COMPILE_TIMEOUT_S = 300
READER_TIMEOUT_S = 120  # the first run waits up to a minute for the Contacts access request
ACCESS_RETRY_HOURS = 6  # without the Full Disk Access every launch makes macOS ask: at most one window per period
SECONDS_PER_HOUR = 3600
UNANSWERED_READING = subprocess.TimeoutExpired.__name__  # how the relay's error starts when a window got no answer
RAW_READING_PREFIX = "dashboard-messages-raw-"  # what the app writes for this script, in the user's caches
COMPILE_ERROR_TAIL_CHARS = 300
RELAY_FILE_MODE = 0o600  # the conversations are private: readable by their owner alone
DEFAULT_DAYS = 3  # days of conversation read, like the mails' window
DEFAULT_MESSAGES_PER_CONVERSATION = 12  # the last messages of a conversation given to the model
DEFAULT_MAX_CONVERSATIONS = 40  # the most recent conversations relayed
MESSAGE_TEXT_MAX_CHARS = 400  # a long message is cut: an event fits in its first lines
READER_ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError)
CALL_SERVICES = {"com.apple.telephony": "phone", "com.apple.facetime": "facetime", "net.whatsapp.whatsapp": "whatsapp"}
DEFAULT_CALL_SERVICE = "phone"
UNKNOWN_CALLER_MIN_CALLS = 2  # a number missing from the contacts counts from its second call: canvassing rings once
PHONE_KEY_DIGITS = 9  # as the reader's PHONE_SUFFIX_DIGITS: +33 6 12 34 56 78 and 06 12 34 56 78 are one caller


@dataclass(frozen=True, slots=True)
class RelayLimits:
    """How much of the conversations is relayed."""

    days: int = DEFAULT_DAYS
    messages_per_conversation: int = DEFAULT_MESSAGES_PER_CONVERSATION
    max_conversations: int = DEFAULT_MAX_CONVERSATIONS

    @classmethod
    def from_settings(cls, settings: dict[str, Any]) -> RelayLimits:
        """The limits of the `messages` section of routine-config.json, defaults for what it does not set."""
        return cls(
            days=int(settings.get("jours", DEFAULT_DAYS)),
            messages_per_conversation=int(settings.get("par_conversation", DEFAULT_MESSAGES_PER_CONVERSATION)),
            max_conversations=int(settings.get("conversations", DEFAULT_MAX_CONVERSATIONS)),
        )


def say(text: str) -> None:
    """Print the collector's summary line (the relay's log keeps it)."""
    sys.stdout.write(text + "\n")


def clean_text(text: str) -> str:
    """One line of at most MESSAGE_TEXT_MAX_CHARS characters, without the object replacement of attachments."""
    flat = " ".join(text.replace("￼", " ").split())
    return flat[:MESSAGE_TEXT_MAX_CHARS]


def _raw_message(row: dict[str, Any]) -> RelayedMessage | None:
    """One message read by the app, None when it has no words (a photo, a reaction, an empty bubble)."""
    text = clean_text(str(row.get("text") or ""))
    if not text or not row.get("at"):
        return None
    from_me = bool(row.get("from_me"))
    return RelayedMessage(
        at=str(row["at"]),
        from_me=from_me,
        sender="" if from_me else str(row.get("sender") or ""),
        text=text,
        message_id=str(row.get("id") or ""),
    )


def _group_conversations(rows: list[dict[str, Any]]) -> dict[str, Conversation]:
    """The app's messages grouped by conversation, keyed `<source>:<chat>` (an SMS and an iMessage thread with the
    same number make one conversation)."""
    conversations: dict[str, Conversation] = {}
    for row in rows:
        message = _raw_message(row)
        source = str(row.get("source") or "")
        if message is None or source not in SOURCES or not row.get("chat"):
            continue
        key = f"{source}:{row['chat']}"
        conversation = conversations.get(key)
        if conversation is None:
            conversation = Conversation(
                key=key,
                source=source,
                name=str(row.get("chat_name") or row.get("contact") or row["chat"]),
                group=bool(row.get("group")),
                contact=str(row.get("contact") or ""),
            )
            conversations[key] = conversation
        conversation.messages.append(message)
    return conversations


@dataclass(frozen=True, slots=True)
class CallRow:
    """One call of the Mac's call history, as the reader app wrote it."""

    address: str
    name: str
    known: bool
    at: datetime.datetime
    answered: bool
    originated: bool
    service: str
    junk: bool | None  # None: the reader could not tell (the junk column is absent), so the call is not known safe

    @classmethod
    def from_raw(cls, row: dict[str, Any]) -> CallRow | None:
        """One call of the app's reading, None without a valid date."""
        try:
            at = datetime.datetime.fromisoformat(str(row.get("at") or ""))
        except ValueError:
            return None
        return cls(
            address=str(row.get("address") or "").strip(),
            name=str(row.get("name") or "").strip(),
            known=bool(row.get("known")),
            at=at,
            answered=bool(row.get("answered")),
            originated=bool(row.get("originated")),
            service=str(row.get("service") or ""),
            junk=None if row.get("junk") is None else bool(row["junk"]),
        )


def caller_key(address: str) -> str:
    """Who called, whatever the number's spelling: an e-mail in lower case, else the number's last nine digits; ""
    for a hidden number, which nobody can call back."""
    if "@" in address:
        return address.lower()
    return "".join(character for character in address if character.isdigit())[-PHONE_KEY_DIGITS:]


def dial_number(address: str) -> str:
    """The number to dial (« + » and digits), "" for an e-mail address (FaceTime)."""
    if "@" in address:
        return ""
    digits = "".join(character for character in address if character.isdigit())
    return ("+" + digits) if address.startswith("+") and digits else digits


def _missed_since_last_contact(calls: list[CallRow]) -> list[CallRow]:
    """The incoming calls left unanswered after the last one that reached someone or that the owner made."""
    missed: list[CallRow] = []
    for call in calls:
        missed = [] if call.answered or call.originated else [*missed, call]
    return missed


def _may_call_back(missed: list[CallRow], known: bool) -> bool:
    """A call flagged as junk settles nobody. A contact is always to call back; a number missing from the contacts
    only once it rang twice, and only if none of its calls is unknown to the junk filter (canvassing rings once)."""
    if any(call.junk for call in missed):
        return False
    if known:
        return True
    return len(missed) >= UNKNOWN_CALLER_MIN_CALLS and all(call.junk is False for call in missed)


def _missed_call(key: str, calls: list[CallRow]) -> MissedCall | None:
    """The caller to call back, None when nobody is to call back: contact made since, or not to call back (see
    `_may_call_back`). The key holds the last missed call's instant: a new missed call is a new reminder, even on the
    day the previous one was ticked as done."""
    missed = _missed_since_last_contact(calls)
    known = any(call.known for call in calls)
    if not missed or not _may_call_back(missed, known):
        return None
    last = missed[-1]
    last_at = last.at.isoformat(timespec="seconds")
    return MissedCall(
        key=f"call:{key}:{last_at}",
        caller=next((call.name for call in reversed(calls) if call.name), "") or last.address,
        number=dial_number(last.address),
        service=CALL_SERVICES.get(last.service.lower(), DEFAULT_CALL_SERVICE),
        count=len(missed),
        last_at=last_at,
        known=known,
    )


def build_missed_calls(rows: list[dict[str, Any]]) -> list[MissedCall]:
    """The callers to call back, the most recent first, from every call of the period (both directions)."""
    by_caller: dict[str, list[CallRow]] = {}
    for call in sorted(filter(None, map(CallRow.from_raw, rows)), key=lambda call: call.at):
        key = caller_key(call.address)
        if key:
            by_caller.setdefault(key, []).append(call)
    found = [missed for key, calls in by_caller.items() if (missed := _missed_call(key, calls)) is not None]
    return sorted(found, key=lambda missed: missed.last_at, reverse=True)


def build_relay(raw: dict[str, Any], limits: RelayLimits) -> MessagesRelay:
    """The relay document from the app's reading: the conversations where someone else wrote, their last messages in
    time order, the most recent conversations first."""
    kept = []
    for conversation in _group_conversations(list(raw.get("messages") or [])).values():
        conversation.messages.sort(key=lambda message: message.at)
        conversation.messages = conversation.messages[-limits.messages_per_conversation :]
        if any(not message.from_me for message in conversation.messages):
            kept.append(conversation)
    kept.sort(key=lambda conversation: conversation.last_at, reverse=True)
    return MessagesRelay(
        read_at=str(raw.get("read_at") or ""),
        days=limits.days,
        sources={name: str((raw.get("sources") or {}).get(name, "")) for name in READ_SOURCES},
        conversations=kept[: limits.max_conversations],
        missed_calls=build_missed_calls(list(raw.get("calls") or [])),
    )


def failed_relay(previous: MessagesRelay | None, error: str, now: str, days: int) -> MessagesRelay:
    """The relay of a failed reading: the error for the server's journal, the last good conversations and calls kept."""
    return MessagesRelay(
        read_at=previous.read_at if previous else now,
        days=previous.days if previous else days,
        sources=previous.sources if previous else {},
        conversations=previous.conversations if previous else [],
        error=error,
        missed_calls=previous.missed_calls if previous else [],
    )


def relay_summary(relay: MessagesRelay) -> str:
    """The summary line: conversations per app, calls to return and the state of each source."""
    counts = {name: sum(1 for c in relay.conversations if c.source == name) for name in SOURCES}
    states = ", ".join(f"{name} {relay.sources.get(name) or '?'}" for name in READ_SOURCES)
    return (
        f"messages : {counts['messages']} conversation(s) Messages, {counts['whatsapp']} WhatsApp, "
        f"{len(relay.missed_calls)} appel(s) à rendre sur {relay.days} jours ({states})"
    )


def _source_hash() -> str:
    """The hash of the reader's source, written into the app to know when it must be rebuilt."""
    return hashlib.sha256(mac_collector_path(READER_SOURCE).read_bytes()).hexdigest()


def _write_app_plist() -> None:
    """Info.plist of the reader app: a background app with its Contacts usage text (shown in the access request)."""
    plist = {
        "CFBundleIdentifier": APP_BUNDLE_ID,
        "CFBundleName": "Dashboard messages",
        "CFBundleDisplayName": "Dashboard messages",
        "CFBundleExecutable": APP_BINARY.name,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1",
        "LSMinimumSystemVersion": "14.0",
        "LSUIElement": True,
        "NSContactsUsageDescription": (
            "Le Dashboard perso met le nom de tes contacts sur les messages qu'il lit pour te rappeler les événements."
        ),
    }
    (APP / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))


def ensure_app() -> None:
    """Compile the reader app when it is missing or its source changed.

    A rebuild changes its ad hoc signature: macOS then asks again for the Contacts access and the Full Disk Access
    must be granted again (the server's journal says « accès refusé »). The reader is small and stable on purpose.
    """
    adopt_legacy_apps()
    wanted = _source_hash()
    if APP_BINARY.exists() and APP_SOURCE_HASH.exists() and APP_SOURCE_HASH.read_text().strip() == wanted:
        return
    APP_BINARY.parent.mkdir(parents=True, exist_ok=True)
    APP_SOURCE_HASH.parent.mkdir(parents=True, exist_ok=True)
    _write_app_plist()
    for command in (
        ["xcrun", "swiftc", "-O", "-o", str(APP_BINARY), str(mac_collector_path(READER_SOURCE))],
        ["codesign", "--force", "--sign", "-", str(APP)],
    ):
        done = subprocess.run(command, capture_output=True, text=True, timeout=APP_COMPILE_TIMEOUT_S)
        if done.returncode:
            APP_BINARY.unlink(missing_ok=True)
            raise RuntimeError(command[1] + " : " + done.stderr.strip()[-COMPILE_ERROR_TAIL_CHARS:])
    APP_SOURCE_HASH.write_text(wanted + "\n")


def _caches() -> Path:
    """The Mac user's caches, where the app leaves its reading."""
    return Path.home() / "Library" / "Caches"


def remove_late_readings(now: float) -> None:
    """Delete the readings nobody waits for any more: an app held by a macOS window writes its private messages once
    the window is answered, after `read_with_app` gave up."""
    for reading in _caches().glob(f"{RAW_READING_PREFIX}*.json"):
        with contextlib.suppress(FileNotFoundError):  # another run has just taken it
            if now - reading.stat().st_mtime > READER_TIMEOUT_S:
                reading.unlink()


def read_with_app(days: int) -> dict[str, Any]:
    """Start the reader app (by `open`, so that macOS applies its own accesses) and return what it wrote."""
    output = _caches() / f"{RAW_READING_PREFIX}{os.getpid()}.json"
    try:
        subprocess.run(
            ["open", "-W", "-g", "-j", "-n", str(APP), "--args", str(days), str(output)],
            capture_output=True,
            text=True,
            timeout=READER_TIMEOUT_S,
        )
        if not output.exists():
            raise RuntimeError("l'app Dashboard messages n'a rien rendu")
        raw = json.loads(output.read_text(encoding="utf-8"))
    finally:
        output.unlink(missing_ok=True)  # private messages: never left behind
    if not isinstance(raw, dict):
        raise ValueError("réponse de l'app illisible")
    return raw


def _settings() -> dict[str, Any]:
    """The `messages` section of routine-config.json (empty when absent)."""
    config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    section = config.get("messages") or {}
    return section if isinstance(section, dict) else {}


def _previous(target: Path) -> MessagesRelay | None:
    """The last relay written, None when there is none or it is damaged (it is then replaced)."""
    try:
        return read_relay(target)
    except (ValueError, OSError):
        return None


def stopped_by_macos(last: MessagesRelay | None) -> bool:
    """Whether the last reading lacked the Full Disk Access, or waited in vain at a macOS window.

    Messages tells it apart: macOS refuses its database without asking, whatever was answered about WhatsApp, for
    which it opens a window at every launch (an answer holds for that launch only).
    """
    if last is None:
        return False
    if last.error:
        return last.error.startswith(UNANSWERED_READING)
    return last.sources.get("messages") == SOURCE_STATE_DENIED


def access_wait_s(target: Path, now: float) -> float:
    """Seconds left before the app may be started unattended again, 0 when it may be now.

    The relay file is written by every attempt and left alone while waiting: its date is the last attempt's.
    """
    if not stopped_by_macos(_previous(target)):
        return 0
    elapsed = now - target.stat().st_mtime
    return max(0, ACCESS_RETRY_HOURS * SECONDS_PER_HOUR - elapsed) if elapsed >= 0 else 0


def relay(*, attended: bool = False) -> int:
    """Read the conversations with the app and write the relay file; a failure keeps the last conversations.

    `attended`: someone typed the command. The app then starts even while the 5-minute relay holds back for a missing
    access, which is how the owner checks an access they have just granted.
    """
    target = mac_relay_path(RELAY_FILE)
    now_s = paris_now().timestamp()
    remove_late_readings(now_s)
    wait_s = 0 if attended else access_wait_s(target, now_s)
    if wait_s:
        say(f"messages : accès refusé par macOS, prochain essai dans {math.ceil(wait_s / SECONDS_PER_HOUR)} h au plus")
        return 0
    limits = RelayLimits.from_settings(_settings())
    try:
        ensure_app()
        document = build_relay(read_with_app(limits.days), limits)
    except READER_ERRORS as error:
        report_incident("messages", "Lecture de Messages et WhatsApp", error)
        now = paris_now().isoformat(timespec="seconds")
        document = failed_relay(_previous(target), f"{type(error).__name__} {error}", now, limits.days)
    write_json_atomic(target, document.to_dict(), mode=RELAY_FILE_MODE)
    say(relay_summary(document) + (f" ; échec : {document.error}" if document.error else ""))
    return 0


def main(argv: list[str]) -> int:
    """`--relay` on the Mac; anywhere else there is nothing to read (the server reads the relayed file)."""
    if "--relay" not in argv or sys.platform != "darwin":
        say("messages : lus sur le Mac seulement (--relay, par le relais du Mac)")
        return 0
    return relay(attended=bool(sys.stdin and sys.stdin.isatty()))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
