"""The one door to the Google APIs that ask for the access of a person."""

from __future__ import annotations

from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query

FORBIDDEN = 403
NOT_ENABLED = "accessNotConfigured"


def ask(context: Context, url: str, api: str, **query: object) -> dict[str, Any]:
    """One answer of an API; `api` is its name in the Google console, for the person who forgot to turn it on."""
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {"Authorization": f"Bearer {context.access_token()}"}
    try:
        answer: dict[str, Any] = send_json(Request(with_query(url, **query), headers=headers))
    except HttpFailure as error:
        if error.status == FORBIDDEN and NOT_ENABLED in error.body:
            raise ProviderError(f"il reste à activer « {api} » dans ton projet Google") from error
        raise
    return answer
