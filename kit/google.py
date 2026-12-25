"""The one door to the Google APIs that ask for the access of a person."""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, replace
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query

FORBIDDEN = 403
NOT_ENABLED = "accessNotConfigured"
SENDING_SECONDS = 120  # a big file on a slow line


@dataclass(frozen=True, slots=True)
class Content:
    """What a request sends, and its kind."""

    body: bytes
    kind: str = "application/json; charset=UTF-8"

    @classmethod
    def facts(cls, facts: dict[str, Any]) -> Content:
        """A description alone."""
        return cls(json.dumps(facts).encode())

    @classmethod
    def file(cls, facts: dict[str, Any], content: bytes) -> Content:
        """A file with its description, in the two parts Google expects."""
        mark = secrets.token_hex(16)
        head = f"--{mark}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(facts)}"
        middle = f"\r\n--{mark}\r\nContent-Type: application/octet-stream\r\n\r\n"
        body = head.encode() + middle.encode() + content + f"\r\n--{mark}--".encode()
        return cls(body, f"multipart/related; boundary={mark}")


def ask(context: Context, url: str, api: str, **query: object) -> dict[str, Any]:
    """One answer of an API; `api` is its name in the Google console, for the person who forgot to turn it on."""
    return _answer(context, api, Request(with_query(url, **query)))


def tell(context: Context, url: str, api: str, content: Content, method: str = "POST") -> dict[str, Any]:
    """Send something to an API, which answers with what it made of it."""
    request = Request(url, method, {"Content-Type": content.kind}, content.body or None, SENDING_SECONDS)
    return _answer(context, api, request)


def _answer(context: Context, api: str, request: Request) -> dict[str, Any]:
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {**request.headers, "Authorization": f"Bearer {context.access_token()}"}
    try:
        answer: dict[str, Any] = send_json(replace(request, headers=headers), may_be_empty=True)
    except HttpFailure as error:
        if error.status == FORBIDDEN and NOT_ENABLED in error.body:
            raise ProviderError(f"il reste à activer « {api} » dans ton projet Google") from error
        raise
    return answer
