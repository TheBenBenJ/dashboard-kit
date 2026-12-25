"""A mailbox in memory behind a real socket, so that `imaplib` itself speaks to it: quotes, literals and numbers."""

from __future__ import annotations

import contextlib
import imaplib
import re
import socketserver
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import EmailMessage
from unittest import mock

TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\([^()]*(?:\([^()]*\)[^()]*)*\)|\S+')
PASSWORD = "abcdefgh"
READ, STARRED = "\\Seen", "\\Flagged"


def written(subject: str, sender: str, day: str = "Thu, 24 Dec 2026 07:00:00 +0100") -> bytes:
    """A mail as a server keeps it."""
    message = EmailMessage()
    message["Subject"], message["From"], message["Date"] = subject, sender, day
    message["Message-ID"] = f"<{abs(hash((subject, sender)))}@example.org>"
    message.set_content("text")
    return message.as_bytes()


@dataclass
class Kept:
    """One mail of a folder."""

    uid: int
    raw: bytes
    flags: set[str]


@dataclass
class ImapServer:
    """The folders of one person, under the names the server gives them, and what was asked."""

    abilities: str = "IMAP4rev1 NAMESPACE UIDPLUS MOVE"
    namespace: str = '(("" "/")) NIL NIL'
    folders: dict[str, list[Kept]] = field(default_factory=lambda: {"INBOX": []})
    log: list[str] = field(default_factory=list)
    validity: int = 7
    last: int = 0

    def put(self, folder: str, raw: bytes, *flags: str) -> None:
        """Add a mail to a folder."""
        self.last += 1
        self.folders.setdefault(folder, []).append(Kept(self.last, raw, set(flags)))

    def subjects(self, folder: str) -> list[str]:
        """What a folder holds."""
        found = (re.search(rb"^Subject: (.*)$", item.raw, re.M) for item in self.folders.get(folder, []))
        return [item.group(1).decode() for item in found if item]

    def serve(self, clean: Callable[..., None]) -> None:
        """Listen until the end of a test, in the place of every server of mails."""
        server = _Listener(("127.0.0.1", 0), _Conversation)
        server.mailbox = self
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        port = server.server_address[1]

        def connect(_host: str, _port: int, timeout: float) -> imaplib.IMAP4:
            return imaplib.IMAP4("127.0.0.1", port, timeout)

        patch = mock.patch("kit.mailbox.imaplib.IMAP4_SSL", connect)
        patch.start()
        for step in (server.server_close, server.shutdown, patch.stop):
            clean(step)


class _Listener(socketserver.ThreadingTCPServer):
    daemon_threads = True
    mailbox: ImapServer


class _Conversation(socketserver.StreamRequestHandler):
    """One connection. An unknown command is refused, as a server does."""

    server: _Listener
    disable_nagle_algorithm = True  # each line leaves at once: waiting for more costs 40 ms every time

    def handle(self) -> None:
        self.box, self.open, self.is_open = self.server.mailbox, "", True
        self.say("* OK ready")
        while self.is_open and (line := self.rfile.readline()):
            tag, name, *arguments = TOKEN.findall(line.decode())
            self.box.log.append(line.decode().strip().split(" ", 1)[1])
            answer = getattr(self, f"on_{name.lower()}", None)
            try:
                status = answer(arguments) if answer else "BAD unknown"
            except KeyError:
                status = "NO no such folder"
            self.say(f"{tag} {status or 'OK done'}")

    def say(self, text: str) -> None:
        """Send one line."""
        with contextlib.suppress(OSError):
            self.wfile.write(f"{text}\r\n".encode())

    def on_capability(self, _: list[str]) -> None:
        self.say(f"* CAPABILITY {self.box.abilities}")

    def on_login(self, arguments: list[str]) -> str:
        return "OK in" if arguments[1].strip('"') == PASSWORD else "NO wrong"

    def on_logout(self, _: list[str]) -> None:
        self.say("* BYE")
        self.is_open = False

    def on_namespace(self, _: list[str]) -> None:
        self.say(f"* NAMESPACE {self.box.namespace}")

    def on_list(self, _: list[str]) -> None:
        for name in self.box.folders:
            self.say(f'* LIST (\\HasNoChildren) "/" "{name}"')

    def on_create(self, arguments: list[str]) -> str | None:
        if "[" in arguments[0]:
            return "NO reserved"
        self.box.folders[_name(arguments[0])] = []
        return None

    def on_subscribe(self, _: list[str]) -> None:
        return None

    def on_select(self, arguments: list[str]) -> str:
        self.open = _name(arguments[0])
        self.say(f"* {len(self.box.folders[self.open])} EXISTS")
        self.say(f"* OK [UIDVALIDITY {self.box.validity}] valid")
        return "OK [READ-WRITE] done"

    def on_examine(self, arguments: list[str]) -> str:
        self.on_select(arguments)
        return "OK [READ-ONLY] done"

    def on_fetch(self, arguments: list[str]) -> None:
        self.send(self.chosen(arguments[0], by_uid=False))

    def on_uid(self, arguments: list[str]) -> str | None:
        """The commands that name mails by their number."""
        command, *rest = arguments
        kept = self.box.folders[self.open]
        if command == "SEARCH":
            self.say(f"* SEARCH {' '.join(str(item.uid) for item in kept)}")
            return None
        some = self.chosen(rest[0], by_uid=True)
        if command == "FETCH":
            self.send(some)
        elif command == "STORE":
            for item in some:
                item.flags.add("\\Deleted")
        elif command == "EXPUNGE":
            self.box.folders[self.open] = [item for item in kept if item not in some or "\\Deleted" not in item.flags]
        else:
            self.carry(some, _name(rest[1]), is_move=command == "MOVE")
        return None

    def carry(self, some: list[Kept], folder: str, *, is_move: bool) -> None:
        """Put mails in another folder, where each has a new number."""
        target = self.box.folders[folder]
        for item in some:
            self.box.last += 1
            target.append(Kept(self.box.last, item.raw, set(item.flags)))
        if is_move:
            self.box.folders[self.open] = [item for item in self.box.folders[self.open] if item not in some]

    def chosen(self, numbers: str, *, by_uid: bool) -> list[Kept]:
        """The mails a command names."""
        kept, wanted = self.box.folders[self.open], set()
        for part in numbers.split(","):
            first, _, last = part.partition(":")
            wanted |= set(range(int(first), int(last or first) + 1))
        return [item for rank, item in enumerate(kept, 1) if (item.uid if by_uid else rank) in wanted]

    def send(self, some: list[Kept]) -> None:
        """The headers of mails; one in two has its flags after them, as some servers do."""
        for rank, item in enumerate(some, 1):
            headers, flags = item.raw.partition(b"\n\n")[0] + b"\r\n\r\n", f"FLAGS ({' '.join(sorted(item.flags))})"
            before, after = (f" {flags}", "") if rank % 2 else ("", f" {flags}")
            self.say(f"* {rank} FETCH (UID {item.uid}{before} BODY[HEADER] {{{len(headers)}}}")
            self.wfile.write(headers)
            self.say(f"{after})")


def _name(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text.strip('"'))
