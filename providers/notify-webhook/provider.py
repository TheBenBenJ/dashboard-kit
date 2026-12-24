"""Messages to an address that accepts JSON: a Discord or Slack channel, Home Assistant, any automation."""

import json
from typing import Any

from kit.contract import Context
from kit.http import Request
from kit.http import send as post
from kit.shapes import Message

DISCORD_CHARS = 2000


def _content(service: str, message: Message) -> dict[str, Any]:
    """The JSON each service reads."""
    if service == "discord":
        text = f"**{message.title}**\n{message.text}"
        # What the AI read may hold « @everyone »: nobody is called by a message of the dashboard.
        return {"content": text[:DISCORD_CHARS], "allowed_mentions": {"parse": []}}
    if service == "slack":
        text = f"{message.title}\n{message.text}"
        for mark, written in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
            text = text.replace(mark, written)
        return {"text": text}
    return {"title": message.title, "text": message.text}


def send(context: Context, message: Message) -> None:
    """Send one message."""
    body = json.dumps(_content(context.text("service"), message)).encode()
    headers = {"Content-Type": "application/json"}
    post(Request(context.text("url"), method="POST", headers=headers, body=body))


def test(context: Context) -> str:
    """Send a message to be seen in the channel."""
    send(context, Message("Dashboard", "Les notifications fonctionnent."))
    return "Message envoyé : regarde s'il est arrivé."
