"""What the owner decides on an Outlook mail to check, handed to the Outlook pass (repository outlook-spam-sorter).

The pass alone holds the mailbox's grant. The page leaves it a request in the `decisions/` folder of its state, starts
it, and reads its answer there (`decisions.py` of that repository). The request carries the sender and the subject the
sheet showed: the pass compares them with the mailbox before it moves anything.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.json_store import write_json_atomic

FOLDER = "decisions"
RESULT_SUFFIX = ".result.json"
PRIVATE_FILE_MODE = 0o600
PRIVATE_FOLDER_MODE = 0o700
CHOICES = {"supprimer": "delete", "garder": "keep"}  # the page's word: the pass's


@dataclass(slots=True)
class DecisionRequest:
    """One decision on one waiting mail, in the words of the pass."""

    folder: str
    uid: str
    sender: str
    subject: str
    choice: str

    def to_dict(self) -> dict[str, str]:
        """Serialize to the file the pass reads."""
        return {
            "folder": self.folder,
            "uid": self.uid,
            "sender": self.sender,
            "subject": self.subject,
            "choice": self.choice,
        }


@dataclass(slots=True)
class DecisionAnswer:
    """What the pass did: `done`, `missing` (no such mail any more), `changed` (another mail) or `failed`."""

    result: str
    reason: str


def build_request(key: Any, choice: Any, bindings: dict[str, Any]) -> DecisionRequest:
    """The request for the mail `key` (« folder:UID »); ValueError when it no longer waits or the choice is unknown.

    `bindings` is what the last build knew of each waiting mail (`a-faire-etat.json`): the page only names a mail.
    """
    mail = bindings.get(key) if isinstance(key, str) else None
    folder, _, uid = key.rpartition(":") if isinstance(key, str) else ("", "", "")
    if not isinstance(mail, dict) or not folder or not uid.isdigit():
        raise ValueError("Ce mail n’est plus à vérifier.")
    if choice not in CHOICES:
        raise ValueError("choix inconnu")
    return DecisionRequest(
        folder=folder,
        uid=uid,
        sender=str(mail.get("sender") or ""),
        subject=str(mail.get("subject") or ""),
        choice=CHOICES[choice],
    )


def leave_request(state_folder: Path, request: DecisionRequest) -> Path:
    """Write the request where the pass looks for it, and return its path."""
    folder = state_folder / FOLDER
    folder.mkdir(mode=PRIVATE_FOLDER_MODE, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.json"
    write_json_atomic(path, request.to_dict(), mode=PRIVATE_FILE_MODE)
    return path


def take_answer(request_path: Path) -> DecisionAnswer | None:
    """The pass's answer to a request, removed once read; None while there is none."""
    path = request_path.with_name(request_path.stem + RESULT_SUFFIX)
    try:
        reply = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    path.unlink(missing_ok=True)
    return DecisionAnswer(result=str(reply.get("result")), reason=str(reply.get("reason") or ""))
