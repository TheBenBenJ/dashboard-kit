"""A mailbox whose mails can be moved to folders: what a chore that sorts them needs, above `kit/mailbox.py`.

Folders have three writings: the person's (`Achats/Billets`), the server's, with its own separator and sometimes a
prefix (`INBOX.Achats.Billets`), and its form in ASCII, a UTF-7 of IMAP's own (RFC 3501, 5.1.3).
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from kit.contract import ProviderError
from kit.mailbox import Mailbox, imap_day

INBOX = "INBOX"
BATCH = 100  # mails in one command: a longer line is refused by some servers
NAMESPACE = re.compile(rb'^\(\("((?:[^"\\]|\\.)*)" (?:"((?:[^"\\]|\\.)*)"|NIL)')
UID = re.compile(rb"\bUID (\d+)")
FLAGS = re.compile(rb"\bFLAGS \(([^)]*)\)")
CHANGED = "la boîte a changé pendant le tri : le prochain passage reprendra"


def _batches(items: list[str]) -> Iterator[str]:
    """The numbers of some mails as commands name them."""
    for start in range(0, len(items), BATCH):
        yield ",".join(items[start : start + BATCH])


def in_utf7(name: str) -> str:
    """The name of a folder as IMAP writes it, without its quotes."""

    def coded(found: re.Match[str]) -> str:
        if found.group() == "&":
            return "&-"
        text = base64.b64encode(found.group().encode("utf-16-be")).decode()
        return f"&{text.rstrip('=').replace('/', ',')}-"

    return re.sub(r"&|[^\x20-\x7e]+", coded, name)


def quoted(name: str) -> str:
    """A name of a folder ready for a command."""
    escaped = in_utf7(name).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


@dataclass(frozen=True, slots=True)
class Fetched:
    """One mail of an answer: its number, its flags and the headers asked."""

    uid: str
    flags: frozenset[str]
    headers: bytes


def read_fetch(answer: list[Any]) -> Iterator[Fetched]:
    """The mails of an answer to FETCH. A server may write the flags before the headers or after them."""
    for index, piece in enumerate(answer):
        if not isinstance(piece, tuple):
            continue
        after = answer[index + 1] if index + 1 < len(answer) else b""
        around = piece[0] + b" " + (after if isinstance(after, bytes) else b"")
        uid, flags = UID.search(around), FLAGS.search(around)
        if uid:
            words = flags.group(1).decode("ascii", "replace").split() if flags else []
            yield Fetched(uid.group(1).decode(), frozenset(words), piece[1])


class FilingMailbox(Mailbox):
    """Reads the inbox and the folders, and moves mails from the one to the others. It never deletes one."""

    def _answer(self, command: str, *arguments: str) -> list[Any]:
        status, answer = self._connection.uid(command, *arguments)
        if status != "OK":
            raise ProviderError("la boîte mail a refusé cette demande")
        return answer or []

    def _can(self, ability: str) -> bool:
        """What the server knows how to do. It is asked again: many say more once the person is known."""
        _, answer = self._connection.capability()
        return ability in b" ".join(filter(None, answer)).decode("ascii", "replace").upper().split()

    def _path(self, folder: str) -> str:
        """The name of a folder in the server's writing."""
        found = None
        if self._can("NAMESPACE"):
            _, answer = self._connection.namespace()
            found = NAMESPACE.match(answer[0] or b"") if answer else None
        prefix, separator = (item.decode("ascii", "replace") for item in found.groups(b"/")) if found else ("", "/")
        return quoted(prefix + folder.replace("/", separator))

    def _opens(self, path: str, *, readonly: bool = True) -> bool:
        return self._connection.select(path, readonly=readonly)[0] == "OK"

    def _stamp(self) -> str:
        """What the numbers of the open folder are worth: when it changes, they name other mails."""
        _, found = self._connection.response("UIDVALIDITY")
        return found[-1].decode() if found and found[-1] else ""

    def arrived(self, since: date, part: str) -> Iterator[tuple[str, Fetched]]:
        """The mails of the inbox since a day, each with the name `move` knows it by."""
        self._select(INBOX)
        stamp, numbers = self._stamp(), self._answer("SEARCH", f"(UNDELETED SINCE {imap_day(since)})")
        for some in _batches((numbers[0] or b"").decode().split() if numbers else []):
            for item in read_fetch(self._answer("FETCH", some, f"(UID FLAGS {part})")):
                yield f"{stamp}-{item.uid}", item

    def latest_in(self, folder: str, count: int, part: str) -> Iterator[Fetched]:
        """The last mails that came into a folder; none when it does not exist."""
        status, found = self._connection.select(self._path(folder), readonly=True)
        held = int(found[0]) if status == "OK" and found and found[0] else 0
        if held:
            _, answer = self._connection.fetch(f"{max(held - count, 0) + 1}:{held}", f"(UID {part})")
            yield from read_fetch(answer or [])

    def move(self, idents: list[str], folder: str) -> None:
        """Take mails out of the inbox and put them in a folder, created when it is missing."""
        path = self._path(folder)
        if not self._opens(path):
            if self._connection.create(path)[0] != "OK":
                raise ProviderError(f"la boîte refuse de créer « {folder} » : choisis un autre nom")
            self._connection.subscribe(path)  # without it, many mail programs do not show the folder
        if not self._opens(INBOX, readonly=False):
            raise ProviderError("la boîte ne se laisse pas modifier")
        stamp = self._stamp()
        if any(ident.rpartition("-")[0] != stamp for ident in idents):
            raise ProviderError(CHANGED)
        for some in _batches([ident.rpartition("-")[2] for ident in idents]):
            self._move_out(some, path)

    def _move_out(self, uids: str, path: str) -> None:
        if self._can("MOVE"):
            self._answer("MOVE", uids, path)
            return
        # The same thing in three steps, as RFC 6851 describes it. Only a server that can remove precise mails is asked:
        # the older command would also remove those another program is about to delete.
        if not self._can("UIDPLUS"):
            raise ProviderError("cette boîte ne sait pas déplacer un mail")
        self._answer("COPY", uids, path)
        self._answer("STORE", uids, "+FLAGS.SILENT", r"(\Deleted)")
        self._answer("EXPUNGE", uids)
