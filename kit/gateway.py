"""Answers the program of the page (`engine/`) about what cannot be a file (`kit/giving.py`).

- The AIs the person plugged in, whatever they are, in the chat format of the servers of models.
- What was heard, which some services forbid to write on the disk, and the remote control of what plays.
- What is on at home, which changes at any time, and the switches of its page.
- The notes, which may hold a password and never leave the memory either.
- A change of a list the person writes (medicines, notes), made in its page.

It listens on this machine only, and its address holds a key: another account of the machine cannot ask anything.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
from collections import defaultdict
from collections.abc import Callable
from contextlib import suppress
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import unquote

from kit.connections import Connection
from kit.contract import ProviderError
from kit.dashboard import Dashboard
from kit.giving import HOME, MUSIC, NOTES, TREATMENT, Giving
from kit.http import HttpFailure
from kit.shapes import HomeData, MusicData, NotesData, Question, to_wire

AI = "ai"
PLAYER = "/spotify"  # the program speaks to a player in the words of Spotify, the only service that has one
BODY_LIMIT = 2_000_000  # bytes: a day of mails and figures is far below
IN_JSON = "Réponds par un seul objet JSON, sans rien autour, conforme à ce schéma :"
POLL_SECONDS = 0.2
HOME_SECONDS = 15  # what is on at home is asked again when it was read longer ago


def _only_json(text: str) -> str:
    """The object of an answer, without what some models write around it."""
    found = re.search(r"\{.*\}", text, re.DOTALL)
    return found.group() if found else text


def _read_object(body: bytes) -> dict[str, Any]:
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("an object is expected")
    return payload


def read_question(payload: dict[str, Any]) -> Question:
    """What is asked, from a request in the chat format: the instructions on one side, the rest on the other."""
    messages = payload.get("messages")
    if not isinstance(messages, list) or not all(isinstance(item, dict) for item in messages):
        raise ValueError("messages are missing")
    parts: defaultdict[bool, list[str]] = defaultdict(list)
    for item in messages:
        content = item.get("content")
        if not isinstance(content, str):
            raise ValueError("only text can be asked")
        parts[item.get("role") == "system"].append(content)
    schema = ((payload.get("response_format") or {}).get("json_schema") or {}).get("schema")
    if schema is not None:
        parts[True].append(f"{IN_JSON}\n{json.dumps(schema, ensure_ascii=False)}")
    return Question("\n\n".join(parts[True]), "\n\n".join(parts[False]), schema)


class Handler(BaseHTTPRequestHandler):
    """One request of the program. `gateway` is set by the one that answers."""

    gateway: Gateway

    def _reply(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > BODY_LIMIT:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        status, content = self.gateway.answer(self.command, self.path, self.rfile.read(length))
        data = content if isinstance(content, bytes) else json.dumps(content).encode()
        with suppress(ConnectionError):  # the program no longer waits for this answer
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    do_GET = do_POST = do_PUT = _reply  # noqa: N815 - the names http.server calls

    def log_message(self, format: str, *args: Any) -> None:
        """Keep no journal: the address holds the key."""


class Gateway:
    """What the program asks: each AI is a model named by its connection, the music is what the services just said."""

    def __init__(self, dashboard: Dashboard, giving: Giving) -> None:
        self._dashboard, self._giving = dashboard, giving
        self._connections, self._collector = dashboard.connections, dashboard.collector
        self._key = secrets.token_urlsafe(32)
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), type("BoundHandler", (Handler,), {"gateway": self}))
        self._server.daemon_threads = True

    @property
    def url(self) -> str:
        """The address the program asks."""
        return f"http://127.0.0.1:{self._server.server_port}/{self._key}"

    def start(self) -> None:
        """Answer in the background until `stop`."""
        threading.Thread(target=self._server.serve_forever, args=(POLL_SECONDS,), daemon=True).start()

    def stop(self) -> None:
        """Answer nobody any more."""
        self._server.shutdown()
        self._server.server_close()

    def ask(self, payload: dict[str, Any]) -> str:
        """The answer of the AI that is named. A local model answers one question at once: the others wait."""
        connection = self._named(payload.get("model"))
        question = read_question(payload)
        with self._locks[connection.id]:
            provider = self._connections.provider(connection.provider)
            answer = str(provider.call("ask", self._connections.context(connection), question))
        return answer if question.schema is None else _only_json(answer)

    def _named(self, ident: object) -> Connection:
        found = next((item for item in self._connections.usable(AI) if item.id == ident), None)
        if found is None:
            raise ProviderError("cette IA n'est plus branchée")
        return found

    def heard(self) -> dict[str, Any]:
        """What the music services said last, and how they ask to be named next to it."""
        music = self._collector.data().get(MUSIC) or to_wire(MusicData())
        return {"music": music, "credits": self._connections.credits(MUSIC)}

    def notes(self) -> dict[str, Any]:
        """Every note; what one that seems to hold a code says is left out, and asked for by a touch."""
        return self._collector.data().get(NOTES) or to_wire(NotesData())

    def home(self) -> dict[str, Any]:
        """The devices as they were last read, and the scenes: a page opens without waiting."""
        return self._collector.data().get(HOME) or to_wire(HomeData())

    def home_now(self) -> dict[str, Any]:
        """The same at this moment. What a silent service said before is not shown as if it were true."""
        found = self._collector.current(HOME, HOME_SECONDS) or to_wire(HomeData())
        silent = {item.id for item in self._connections.usable(HOME) if self._collector.entry(item.id).get("error")}
        devices = [
            {**item, "is_on": None} if item["id"].partition(".")[0] in silent else item for item in found["devices"]
        ]
        return {**found, "devices": devices}

    def drive(self, body: bytes) -> dict[str, Any]:
        """Turn something on or off at home, for a switch the person touched."""
        asked = _read_object(body)
        ident, is_on = asked.get("id"), asked.get("on")
        if not isinstance(ident, str) or not isinstance(is_on, bool):
            raise ValueError("an id and a state are expected")
        self._dashboard.drive(ident, is_on=is_on)
        return {"ok": True}

    def play(self, method: str, path: str, body: bytes) -> bytes:
        """Pass on a request of the remote control, with the access the person gave to the kit."""
        connection = self._connections.player()
        if connection is None:
            raise ProviderError("aucun lecteur n'est branché")
        provider = self._connections.provider(connection.provider)
        return bytes(provider.call("remote", self._connections.context(connection), method, path, body))

    def read_again(self) -> dict[str, Any]:
        """Read every service now, without having the page wait: what they answer is given as it comes."""
        threading.Thread(target=self._collector.refresh_all, daemon=True).start()
        return {"ok": True}

    def change(self, capability: str, body: bytes) -> dict[str, Any]:
        """Write in a list of the kit what the person changed in the page of the program, which then reads it again."""
        self._dashboard.edit(capability, _read_object(body))
        self._giving.tell_change(capability)
        return {"ok": True}

    def _talk(self, body: bytes) -> dict[str, Any]:
        text = self.ask(_read_object(body))
        return {"choices": [{"message": {"role": "assistant", "content": text}}]}

    def _content(self, method: str, wanted: str, body: bytes) -> dict[str, Any] | bytes | None:
        """What is at an address, None when nothing is."""
        if wanted.startswith(f"{PLAYER}/"):
            return self.play(method, wanted.removeprefix(PLAYER), body)
        if method == "GET" and wanted.startswith(f"/{NOTES}/"):
            return self._dashboard.note(unquote(wanted.removeprefix(f"/{NOTES}/")))
        places: dict[tuple[str, str], Callable[[], dict[str, Any]]] = {
            ("GET", "/health"): lambda: {"status": "ok"},
            ("GET", "/v1/models"): lambda: {"data": [{"id": item.id} for item in self._connections.usable(AI)]},
            ("POST", "/v1/chat/completions"): lambda: self._talk(body),
            ("GET", "/music"): self.heard,
            ("POST", "/refresh"): self.read_again,
            ("GET", f"/{NOTES}"): self.notes,
            ("GET", f"/{HOME}"): self.home,
            ("GET", f"/{HOME}/now"): self.home_now,
            ("POST", f"/{HOME}"): lambda: self.drive(body),
            **{("POST", f"/{name}"): partial(self.change, name, body) for name in (TREATMENT, NOTES)},
        }
        read = places.get((method, wanted))
        return read() if read else None

    def answer(self, method: str, path: str, body: bytes) -> tuple[int, dict[str, Any] | bytes]:
        """What a request receives. Without the key, nothing says that somebody is there."""
        key = f"/{self._key}"
        try:
            content = self._content(method, path.removeprefix(key), body) if path.startswith(f"{key}/") else None
        except ValueError as error:
            return HTTPStatus.BAD_REQUEST, {"error": {"message": str(error)}}
        except HttpFailure as error:
            return error.status or HTTPStatus.BAD_GATEWAY, {"error": {"message": str(error)}}
        except ProviderError as error:
            return HTTPStatus.BAD_GATEWAY, {"error": {"message": str(error)}}
        return (HTTPStatus.NOT_FOUND, {}) if content is None else (HTTPStatus.OK, content)
