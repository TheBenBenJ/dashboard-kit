"""How to ask something to a Home Assistant: the home and the car do it the same way."""

import json
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json

REFUSED = 401
MISSING = 404


def request(context: Context, path: str, content: dict[str, Any]) -> Request:
    """A request to its REST API, with the token of the settings."""
    return Request(
        f"{context.text('url').rstrip('/')}/api/{path}",
        "POST",
        {"Authorization": f"Bearer {context.text('token')}", "Content-Type": "application/json"},
        json.dumps(content).encode(),
    )


def ask(context: Context, template: str) -> Any:
    """What a template answers: one question for all, as the list of the states says no room nor device."""
    try:
        return send_json(request(context, "template", {"template": template}))
    except HttpFailure as error:
        if error.status == REFUSED:
            text = "Home Assistant refuse ce jeton : crée-le avec un compte administrateur, et colle-le en entier"
            raise ProviderError(text) from error
        if error.status == MISSING:
            raise ProviderError("aucun Home Assistant ne répond à cette adresse") from error
        raise
