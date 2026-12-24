"""Lets the program of the page (`engine/`) ask the AIs the person plugged in, whatever they are.

It speaks the chat format of the servers of models (`/v1/chat/completions`): the program knows no other. It listens on
this machine only, and its address holds a key: another account of the machine cannot ask anything.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
from collections import defaultdict
from contextlib import suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.shapes import Question

AI = "ai"
BODY_LIMIT = 2_000_000  # bytes: a day of mails and figures is far below
IN_JSON = "Réponds par un seul objet JSON, sans rien autour, conforme à ce schéma :"
POLL_SECONDS = 0.2


def _only_json(text: str) -> str:
    """The object of an answer, without what some models write around it."""
    found = re.search(r"\{.*\}", text, re.DOTALL)
    return found.group() if found else text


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
        data = json.dumps(content).encode()
        with suppress(ConnectionError):  # the program no longer waits for this answer
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    do_GET = do_POST = _reply  # noqa: N815 - the names http.server calls

    def log_message(self, format: str, *args: Any) -> None:
        """Keep no journal: the address holds the key."""


class Gateway:
    """The AIs of the person as one server of models: each connection is a model, named by its id."""

    def __init__(self, connections: Connections) -> None:
        self._connections = connections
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

    def answer(self, method: str, path: str, body: bytes) -> tuple[HTTPStatus, dict[str, Any]]:
        """What a request receives. Without the key, nothing says that somebody is there."""
        wanted = path.removeprefix(f"/{self._key}") if path.startswith(f"/{self._key}/") else ""
        if (method, wanted) == ("GET", "/health"):
            return HTTPStatus.OK, {"status": "ok"}
        if (method, wanted) == ("GET", "/v1/models"):
            return HTTPStatus.OK, {"data": [{"id": item.id} for item in self._connections.usable(AI)]}
        if (method, wanted) != ("POST", "/v1/chat/completions"):
            return HTTPStatus.NOT_FOUND, {}
        try:
            payload = json.loads(body)
            text = self.ask(payload if isinstance(payload, dict) else {})
        except ValueError as error:
            return HTTPStatus.BAD_REQUEST, {"error": {"message": str(error)}}
        except ProviderError as error:
            return HTTPStatus.BAD_GATEWAY, {"error": {"message": str(error)}}
        return HTTPStatus.OK, {"choices": [{"message": {"role": "assistant", "content": text}}]}
