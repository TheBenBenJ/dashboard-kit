"""Messages on Telegram, sent by a bot the person creates."""

import json
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json
from kit.shapes import Message

API = "https://api.telegram.org"
TEXT_CHARS = 4096
BAD_REQUEST, UNKNOWN_BOT = 400, (401, 404)


def _ask(context: Context, method: str, values: dict[str, Any]) -> Any:
    """One call of the bot. The failures never carry the address, which holds the key."""
    request = Request(
        f"{API}/bot{context.text('token')}/{method}",
        method="POST",
        headers={"Content-Type": "application/json"},
        body=json.dumps(values).encode(),
    )
    try:
        return send_json(request)["result"]
    except HttpFailure as error:
        if error.status in UNKNOWN_BOT:
            raise ProviderError("Telegram ne reconnaît pas la clé du bot") from error
        if error.status == BAD_REQUEST:
            raise ProviderError("écris d'abord un message à ton bot, puis recommence") from error
        raise


def _chat(context: Context) -> str:
    """The conversation chosen, else the last one that wrote to the bot."""
    if context.text("chat"):
        return context.text("chat")
    updates = _ask(context, "getUpdates", {"allowed_updates": ["message"]})
    chats = [update["message"]["chat"]["id"] for update in updates if update.get("message")]
    if not chats:
        raise ProviderError("écris d'abord un message à ton bot, puis recommence")
    return str(chats[-1])


def send(context: Context, message: Message) -> None:
    """Send one message, as plain text."""
    text = f"{message.title}\n{message.text}"[:TEXT_CHARS]
    _ask(context, "sendMessage", {"chat_id": _chat(context), "text": text})


def test(context: Context) -> str:
    """Send a message, and say the conversation it went to: Telegram forgets it after a day."""
    chat = _chat(context)
    _ask(context, "sendMessage", {"chat_id": chat, "text": "Dashboard\nLes notifications fonctionnent."})
    return f"Message envoyé. Écris {chat} dans « Numéro de la conversation », puis enregistre."
