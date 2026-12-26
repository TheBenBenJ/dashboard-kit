"""The « Discuter » panel of a section: conversations, answers in the background and their two HTTP routes.

An answer runs in a thread of the page server, so a locked phone or a closed page changes nothing: the panel reads the
text again when it comes back. A deployment restarts the server and ends the running answer with it: the message stays
marked « en_cours » in the store and `resume_interrupted` asks again once at the next start.
"""

from __future__ import annotations

import json
import logging
import threading
import urllib.parse
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Protocol

from api.section_chat.actions import perform
from api.section_chat.engine import ClaudeAnswer, Outcome
from api.section_chat.served import ServedAnswer
from api.security import send_json
from api.state import RECOVERABLE_ERRORS, HttpHandler
from build.section_chat_context import HEALTH_SECTIONS, SECTIONS, ChatContext, build_prompt, card_sections
from core import section_chat_store as store
from core.addons import ActionRefusedError
from core.chat_models import is_chat_model
from core.clock import paris_now
from core.dates_fr import MONTHS, WEEKDAYS
from core.given import given_ai
from core.paths import output_path, store_path
from core.refresh_log import record_incident
from core.section_chat_actions import CARD, FieldError, Proposal, checked_proposal, parse_proposals

logger = logging.getLogger(__name__)

MESSAGE_MAX_CHARS = 4000
BODY_MAX_BYTES = 200_000  # a memory card of three full parts, accents and escapes included
MAX_RELAUNCHES = 1
INCIDENT_CATEGORY = "Discussion"
# What the page loads outside the day's data: {section: {store: keys sent}}. Neither the car's papers nor its place.
LIVE_STORES = {
    "voiture": {
        "voiture.json": ("entretiens", "echeances"),
        "voiture-releve.json": ("etat", "revision"),
    }
}


class BusyError(ValueError):
    """Another answer is being written."""


class Answer(Protocol):
    """What the service needs of an engine."""

    def run(self, on_text: Callable[[str], None], /) -> Outcome:
        """Block until the answer ends."""
        ...

    def stop(self) -> None:
        """End it early."""
        ...


@dataclass(slots=True)
class Turn:
    """The answer being written."""

    section: str
    message_id: str
    answer: Answer
    text: str = ""


@dataclass(slots=True)
class PanelState:
    """What the panel shows for one section."""

    section: str
    messages: list[store.ChatMessage]
    previous: list[store.PreviousChat]
    card: store.MemoryCard

    def to_dict(self) -> dict[str, Any]:
        """The wire form (French keys)."""
        return {
            "rubrique": self.section,
            "messages": [_message_dict(message) for message in self.messages],
            "anciennes": [chat.to_dict() for chat in self.previous],
            "fiche": self.card.to_dict(),
        }


def _proposals(message: store.ChatMessage) -> list[Proposal]:
    """What a finished answer offers to do."""
    if message.role != store.MODEL or message.status != store.DONE:
        return []
    return parse_proposals(message.text)


def _message_dict(message: store.ChatMessage) -> dict[str, Any]:
    return {**message.to_dict(), "propositions": [proposal.to_dict() for proposal in _proposals(message)]}


def _now() -> int:
    return int(paris_now().timestamp())


def _today_label() -> str:
    now = paris_now()
    return f"{WEEKDAYS[now.weekday()]} {now.day} {MONTHS[now.month - 1]} {now.year}, {now.hour} h {now.minute:02d}"


def _read_brief() -> dict[str, Any]:
    """Today's page data; {} when unreadable, the model is then told that the figures are missing."""
    try:
        return json.loads(output_path("brief-data.json").read_text(encoding="utf-8"))["briefs"][0]
    except (OSError, ValueError, LookupError, TypeError) as error:
        record_incident(INCIDENT_CATEGORY, f"chiffres du jour illisibles ({type(error).__name__})")
        return {}


def _read_health_file() -> str:
    try:
        return store_path("sante-dossier.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _read_live(section: str) -> list[dict[str, Any]]:
    """The figures of `LIVE_STORES`; a store that cannot be read is left out, and logged unless it is only absent."""
    blocks: list[dict[str, Any]] = []
    for name, keys in LIVE_STORES.get(section, {}).items():
        try:
            data = json.loads(store_path(name).read_text(encoding="utf-8"))
            blocks.append({key: data[key] for key in keys if key in data})
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError) as error:
            record_incident(INCIDENT_CATEGORY, f"{name} illisible ({type(error).__name__})")
    return blocks


def _section(value: Any) -> str:
    if not isinstance(value, str) or value not in SECTIONS:
        raise ValueError("pas de discussion dans cette rubrique")
    return value


def _model(value: Any) -> str:
    if not isinstance(value, str) or not is_chat_model(value):
        raise ValueError("modèle inconnu")
    return value


def _start_answer(model: str, prompt: str) -> Answer:
    """Claude by its own program, or the model plugged in around this one."""
    return ClaudeAnswer(model, prompt) if given_ai() is None else ServedAnswer(model, prompt)


class ChatService:
    """The conversations of every section; one answer at a time."""

    def __init__(self, make_answer: Callable[[str, str], Answer] = _start_answer) -> None:
        self._make_answer = make_answer
        self._lock = threading.RLock()
        self._validating = threading.Lock()  # a slow Google call must not hold the panel, which reads under `_lock`
        self._turn: Turn | None = None

    def state(self, section: str) -> dict[str, Any]:
        """The panel's content, with the text written so far of a running answer."""
        with self._lock:
            chats = store.load_chats(section)
            if not self._is_running(section) and chats.forget_old(_now()):
                store.save_chats(section, chats)
            for message in chats.current:
                if message.status != store.RUNNING:
                    continue
                if self._turn and self._turn.message_id == message.id:
                    message.text = self._turn.text
                else:
                    message.status = store.INTERRUPTED
            return PanelState(section, chats.current, chats.previews(), store.load_card(section)).to_dict()

    def _is_running(self, section: str) -> bool:
        return self._turn is not None and self._turn.section == section

    def _refuse_if_busy(self) -> None:
        if self._turn:
            raise BusyError(f"une réponse est déjà en cours dans {SECTIONS[self._turn.section]}")

    def send(self, section: str, text: Any, model: str) -> None:
        """Add the owner's message and start the answer."""
        message = text.strip() if isinstance(text, str) else ""
        if not message:
            raise ValueError("message vide")
        if len(message) > MESSAGE_MAX_CHARS:
            raise ValueError(f"message trop long : {MESSAGE_MAX_CHARS} caractères au plus")
        with self._lock:
            self._refuse_if_busy()
            chats = store.load_chats(section)
            chats.forget_old(_now())
            chats.current.append(store.ChatMessage(uuid.uuid4().hex, store.USER, message, _now()))
            self._begin(section, chats, model)

    def retry(self, section: str, model: str) -> None:
        """Ask the last question again after an answer that did not come to its end."""
        with self._lock:
            self._refuse_if_busy()
            chats = store.load_chats(section)
            last = chats.current[-1] if chats.current else None
            if last is None or last.status not in (*store.RETRYABLE, store.RUNNING):
                raise ValueError("rien à relancer")
            chats.current.pop()
            self._begin(section, chats, model)

    def _begin(self, section: str, chats: store.SectionChats, model: str, relaunches: int = 0) -> None:
        """Append the empty answer to a conversation ending on a question, save it, write it in the background."""
        *history, question = chats.current
        prompt = build_prompt(
            ChatContext(
                section=section,
                today=_today_label(),
                brief=_read_brief(),
                health_file=_read_health_file() if section in HEALTH_SECTIONS else "",
                cards={name: store.load_card(name) for name in card_sections(section)},
                extra=_read_live(section),
                history=history,
                message=question.text,
            )
        )
        reply = store.ChatMessage(
            uuid.uuid4().hex, store.MODEL, "", _now(), model=model, status=store.RUNNING, relaunches=relaunches
        )
        chats.current.append(reply)
        store.save_chats(section, chats)
        turn = Turn(section, reply.id, self._make_answer(model, prompt))
        self._turn = turn
        threading.Thread(target=self._write, args=(turn,), daemon=True).start()

    def _write(self, turn: Turn) -> None:
        """Thread of one answer: always gives the place back, whatever happened."""

        def on_text(text: str) -> None:
            turn.text = text

        try:
            outcome = turn.answer.run(on_text)
        except RECOVERABLE_ERRORS as error:
            outcome = Outcome(store.FAILED, turn.text, reason=type(error).__name__)
        try:
            with self._lock:
                self._turn = None
                self._settle(turn, outcome)
        except RECOVERABLE_ERRORS as error:
            logger.warning("section chat: answer not saved (%s)", type(error).__name__)
        if outcome.reason:
            record_incident(INCIDENT_CATEGORY, f"{SECTIONS[turn.section]} : {outcome.reason}")

    @staticmethod
    def _settle(turn: Turn, outcome: Outcome) -> None:
        """Save how the answer ended.

        A program ended by SIGTERM means the whole service is stopping: the message stays « en_cours », which is
        what the next start looks for.
        """
        if outcome.status == store.INTERRUPTED:
            return
        chats = store.load_chats(turn.section)
        for message in chats.current:
            if message.id == turn.message_id:
                message.text, message.status = outcome.text, outcome.status
                message.resumes_at, message.at = outcome.resumes_at, _now()
        store.save_chats(turn.section, chats)

    def stop(self, section: str) -> None:
        """Stop the running answer of `section`; the text already received is kept."""
        with self._lock:
            turn = self._turn if self._is_running(section) else None
        if turn:
            turn.answer.stop()

    def _change_chats(self, section: str, change: Callable[[store.SectionChats], None]) -> None:
        with self._lock:
            if self._is_running(section):
                self._refuse_if_busy()
            chats = store.load_chats(section)
            change(chats)
            store.save_chats(section, chats)

    def start_new(self, section: str) -> None:
        """Archive the current conversation."""
        self._change_chats(section, store.SectionChats.archive)

    def reopen(self, section: str, chat_id: Any) -> None:
        """Go back to a previous conversation."""
        self._change_chats(section, lambda chats: chats.reopen(str(chat_id)))

    def save_card(self, section: str, card: Any) -> None:
        """Save the memory card written in the panel."""
        checked = store.MemoryCard.from_request(card, _now())
        with self._lock:
            store.save_card(section, checked)

    def validate(self, section: str, message_id: Any, rank: Any, fields: Any) -> None:
        """Run a proposal of an answer with the fields of its form, once: a second tap changes nothing."""
        if not self._validating.acquire(blocking=False):
            raise BusyError("une action est déjà en cours")
        try:
            with self._lock:
                message = store.load_chats(section).find(message_id)
            proposals = _proposals(message)
            if not isinstance(rank, int) or not 0 <= rank < len(proposals):
                raise ValueError("proposition introuvable")
            if str(rank) in message.validated:
                return
            proposal = checked_proposal(proposals[rank].kind, fields, paris_now().date())
            said = self._run_proposal(section, proposal, f"{message.id}{rank}")
            with self._lock:
                chats = store.load_chats(section)
                chats.find(message_id).validated[str(rank)] = f"{said} : {proposal.value('titre')}".removesuffix(" : ")
                store.save_chats(section, chats)
        finally:
            self._validating.release()

    def _run_proposal(self, section: str, proposal: Proposal, key: str) -> str:
        """What was done; a failure of the calendar, the tasks or the tickets is logged and said in plain words."""
        now = paris_now()
        if proposal.kind == CARD:
            with self._lock:
                card = store.load_card(section).with_addition(proposal.value("texte"), f"{now:%d/%m/%Y}", _now())
                store.save_card(section, card)
            return "Ajouté à ta fiche mémoire"
        try:
            return perform(section, proposal, key=key, today=now.date())
        except FieldError:
            raise
        except (*RECOVERABLE_ERRORS, ActionRefusedError) as error:
            record_incident(INCIDENT_CATEGORY, f"action « {proposal.kind} » en échec ({type(error).__name__})")
            raise ValueError("rien n'a été ajouté, réessaie") from error

    def resume_interrupted(self) -> None:
        """At the server's start: ask again, once, the question whose answer the previous stop cut."""
        for section in SECTIONS:
            try:
                self._resume(section)
            except RECOVERABLE_ERRORS as error:
                record_incident(INCIDENT_CATEGORY, f"reprise impossible ({type(error).__name__})")

    def _resume(self, section: str) -> None:
        with self._lock:
            chats = store.load_chats(section)
            forgotten = chats.forget_old(_now())
            last = chats.current[-1] if chats.current else None
            if last is not None and last.status == store.RUNNING:
                if last.relaunches < MAX_RELAUNCHES and is_chat_model(last.model) and not self._turn:
                    chats.current.pop()
                    self._begin(section, chats, last.model, last.relaunches + 1)
                    return
                last.status = store.INTERRUPTED
                forgotten = True
            if forgotten:
                store.save_chats(section, chats)


SERVICE = ChatService()


def apply_action(service: ChatService, body: Any) -> dict[str, Any]:
    """POST /section-chat {"rubrique", "action", …}: do it, return the panel's new state."""
    if not isinstance(body, dict):
        raise ValueError("demande illisible")
    section = _section(body.get("rubrique"))
    action = body.get("action")
    if action == "envoyer":
        service.send(section, body.get("message"), _model(body.get("modele")))
    elif action == "relancer":
        service.retry(section, _model(body.get("modele")))
    elif action == "arreter":
        service.stop(section)
    elif action == "nouvelle":
        service.start_new(section)
    elif action == "rouvrir":
        service.reopen(section, body.get("id"))
    elif action == "fiche":
        service.save_card(section, body.get("fiche"))
    elif action == "valider":
        service.validate(section, body.get("id"), body.get("numero"), body.get("champs"))
    else:
        raise ValueError("action inconnue")
    return service.state(section)


def _answer(handler: HttpHandler, produce: Callable[[], dict[str, Any]]) -> None:
    """Send `{ok, discussion}`, or the reason of a refusal; a failure never shows its detail on the page."""
    try:
        state = produce()
    except BusyError as error:
        return send_json(handler, HTTPStatus.CONFLICT, {"ok": False, "erreur": str(error)})
    except json.JSONDecodeError:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": "demande illisible ou trop longue"})
    except ValueError as error:
        return send_json(handler, HTTPStatus.BAD_REQUEST, {"ok": False, "erreur": str(error)})
    except RECOVERABLE_ERRORS as error:
        record_incident(INCIDENT_CATEGORY, f"demande en échec ({type(error).__name__})")
        return send_json(
            handler, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "erreur": "Discussion indisponible, réessaie"}
        )
    return send_json(handler, HTTPStatus.OK, {"ok": True, "discussion": state})


def get_section_chat(handler: HttpHandler, raw_path: str) -> None:
    """GET /section-chat/<section>: the conversation, the previous ones and the memory card."""
    section = urllib.parse.urlsplit(raw_path).path[len("/section-chat/") :]
    return _answer(handler, lambda: SERVICE.state(_section(section)))


def post_section_chat(handler: HttpHandler) -> None:
    """POST /section-chat: send, stop, ask again, new, reopen, save the memory card, validate a proposal."""

    def produce() -> dict[str, Any]:
        length = min(int(handler.headers.get("Content-Length") or 0), BODY_MAX_BYTES)
        return apply_action(SERVICE, json.loads(handler.rfile.read(length) or b"{}"))

    return _answer(handler, produce)
