"""Claude through its API, with the person's own key.

Plain HTTP on purpose: the dashboard installs no Python package (docs/decisions.md).
"""

import json

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json
from kit.shapes import Question

MESSAGES_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MAX_TOKENS = 16_000  # the model's own reflection counts in it
ANSWER_TIMEOUT_SECONDS = 180


def _failure(error: HttpFailure) -> ProviderError:
    """The API's own explanation when there is one (no credit left, unknown model…)."""
    try:
        detail = str(json.loads(error.body)["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return error
    return error if error.status == 401 else ProviderError(f"Claude refuse la demande : {detail}")


def ask(context: Context, question: Question) -> str:
    """Claude's answer to one question; a short summary needs little effort."""
    payload = {
        "model": context.text("model"),
        "max_tokens": MAX_TOKENS,
        "output_config": {"effort": "low"},
        "system": question.instruction,
        "messages": [{"role": "user", "content": question.data}],
    }
    request = Request(
        MESSAGES_URL,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": context.text("key"),
            "anthropic-version": API_VERSION,
        },
        body=json.dumps(payload).encode(),
        timeout=ANSWER_TIMEOUT_SECONDS,
    )
    try:
        reply = send_json(request)
    except HttpFailure as error:
        raise _failure(error) from error
    if reply.get("stop_reason") == "refusal":
        raise ProviderError("Claude a refusé de répondre à cette demande")
    text = "".join(block.get("text", "") for block in reply.get("content", []) if block.get("type") == "text").strip()
    if not text:
        raise ProviderError("Claude a rendu une réponse vide")
    return text


def test(context: Context) -> str:
    """Ask for one word."""
    ask(context, Question("Réponds seulement par le mot OK.", "Es-tu là ?"))
    return "Claude répond."
