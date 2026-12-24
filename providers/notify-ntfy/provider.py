"""Notifications on a phone through ntfy (https://docs.ntfy.sh/publish/): one message posted as JSON."""

import json
import re

from kit.contract import Context, ProviderError
from kit.http import Request, send_json
from kit.shapes import Message

# Beyond 4,096 bytes the server turns the message into an attached file.
MESSAGE_BYTES = 4000
TOPIC = re.compile(r"^[-_A-Za-z0-9]{1,64}$")


def _shortened(text: str) -> str:
    raw = text.encode()
    return text if len(raw) <= MESSAGE_BYTES else raw[:MESSAGE_BYTES].decode(errors="ignore").rstrip() + "…"


def send(context: Context, message: Message) -> None:
    """Send one notification."""
    topic, token = context.text("topic"), context.text("token")
    if not TOPIC.match(topic):
        raise ProviderError("le nom du sujet n'accepte que des lettres sans accent, des chiffres et des tirets")
    content = {"topic": topic, "title": message.title, "message": _shortened(message.text)}
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    # The JSON form is posted to the server itself: the topic is in the body, never in the address.
    address = context.text("server").rstrip("/") + "/"
    send_json(Request(address, method="POST", headers=headers, body=json.dumps(content).encode()))


def test(context: Context) -> str:
    """Send a message to be seen on the phone."""
    send(context, Message("Dashboard", "Les notifications fonctionnent."))
    return "Message envoyé : regarde ton téléphone."
