"""The devices and the scenes of Home Assistant, by its REST API."""

import json
from dataclasses import replace
from typing import Any

from kit.contract import Context, ProviderError
from kit.home import described, home_data
from kit.http import HttpFailure, Request, send, send_json
from kit.shapes import Device, HomeData, Scene

DOMAINS = ("light", "switch", "input_boolean", "fan", "media_player", "lock")
SCENES = ("scene", "script")
OUTLET, TELEVISION = "outlet", "tv"  # the classes of a switch and of a player
OFF_WORDS = ("off", "standby", "unlocked", "open")
UNKNOWN_WORDS = ("unavailable", "unknown", "jammed", "locking", "unlocking", "opening")
EVERYWHERE = "all"  # the devices without a room too
REFUSED = 401
MISSING = 404
# One question for everything: the list of the states does not say the rooms.
TEMPLATE = """{% set seen = namespace(all=[]) %}
{% for state in states if state.domain in DOMAINS and not is_hidden_entity(state.entity_id) %}
{% set seen.all = seen.all + [{'id': state.entity_id, 'name': state.name, 'state': state.state,
 'class': state.attributes.get('device_class') or '', 'room': area_name(state.entity_id) or ''}] %}
{% endfor %}{{ seen.all | to_json }}""".replace("DOMAINS", json.dumps([*DOMAINS, *SCENES]))
Item = dict[str, str]


def _request(context: Context, path: str, content: dict[str, Any]) -> Request:
    return Request(
        f"{context.text('url').rstrip('/')}/api/{path}",
        "POST",
        {"Authorization": f"Bearer {context.text('token')}", "Content-Type": "application/json"},
        json.dumps(content).encode(),
    )


def _items(context: Context) -> list[Item]:
    try:
        found: list[Item] = send_json(_request(context, "template", {"template": TEMPLATE}))
    except HttpFailure as error:
        if error.status == REFUSED:
            text = "Home Assistant refuse ce jeton : crée-le avec un compte administrateur, et colle-le en entier"
            raise ProviderError(text) from error
        if error.status == MISSING:
            raise ProviderError("aucun Home Assistant ne répond à cette adresse") from error
        raise
    return found


def _domain(ident: str) -> str:
    return ident.partition(".")[0]


def _kind(item: Item) -> str:
    """The kind of a device, "" for what is not one: a speaker is no television, a scene is never left on."""
    domain = _domain(item["id"])
    if domain in SCENES:
        return ""
    if domain == "media_player":
        return "tv" if item["class"] == TELEVISION else ""
    if domain == "switch" and item["class"] == OUTLET:
        return "plug"
    return {"input_boolean": "switch"}.get(domain, domain)


def _is_on(state: str) -> bool | None:
    return None if state in UNKNOWN_WORDS else state not in OFF_WORDS


def collect(context: Context) -> HomeData:
    """The devices that turn on and off, then the scenes and the scripts."""
    items, is_everywhere = _items(context), context.text("scope") == EVERYWHERE
    return home_data(
        context,
        [
            Device(item["id"], item["name"], kind, item["room"], _is_on(item["state"]))
            for item in items
            if (kind := _kind(item)) and (is_everywhere or item["room"])
        ],
        [Scene(item["id"], item["name"]) for item in items if _domain(item["id"]) in SCENES],
    )


def test(context: Context) -> str:
    """Count what is found."""
    data = collect(context)
    if data.devices or context.text("scope") == EVERYWHERE:
        return described(data)
    everywhere = replace(context, settings={**context.settings, "scope": EVERYWHERE})
    if collect(everywhere).devices:
        return "L'accès fonctionne, mais aucun accessoire n'est rangé dans une pièce : choisis « Tous »."
    return described(data)


def act(context: Context, ident: str, is_on: bool) -> None:
    """Turn a device on or off, or start a scene."""
    domain = _domain(ident)
    if domain == "lock":
        service = "lock" if is_on else "unlock"
    else:
        service = "turn_on" if is_on or domain in SCENES else "turn_off"
    send(_request(context, f"services/{domain}/{service}", {"entity_id": ident}))
