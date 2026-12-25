"""The devices of Homebridge, by the API of its web interface."""

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from kit.contract import Context, ProviderError
from kit.home import described, home_data
from kit.http import HttpFailure, Request, send, send_json
from kit.shapes import Device, HomeData

# The services of HomeKit that turn on and off: their kind, what says their state, and what changes it.
SERVICES = {
    "Lightbulb": ("light", "On", "On"),
    "Outlet": ("plug", "On", "On"),
    "Switch": ("switch", "On", "On"),
    "Fan": ("fan", "On", "On"),
    "Fanv2": ("fan", "Active", "Active"),
    "Television": ("tv", "Active", "Active"),
    "LockMechanism": ("lock", "LockCurrentState", "LockTargetState"),
}
NUMBERED = ("Active", "LockTargetState")  # those that take 0 or 1; `On` takes a yes or a no
FIRST_ROOM = "Default Room"
LOCK_STATES = {0: False, 1: True}  # the others: jammed, unknown
REFUSED = (401, 403)
BAD_REQUEST, PRECONDITION_FAILED = 400, 412
Json = dict[str, Any]


def _address(context: Context, path: str) -> str:
    return f"{context.text('url').rstrip('/')}/api/{path}"


def _headers(context: Context) -> dict[str, str]:
    """Open a session. It is asked each time: the interface forgets it when it restarts."""
    asked = json.dumps({"username": context.text("user"), "password": context.settings.get("password", "")}).encode()
    request = Request(_address(context, "auth/login"), "POST", {"Content-Type": "application/json"}, asked)
    try:
        answer = send_json(request)
    except HttpFailure as error:
        if error.status in REFUSED:
            raise ProviderError("Homebridge refuse ce nom ou ce mot de passe") from error
        if error.status == PRECONDITION_FAILED:
            raise ProviderError("ce compte demande un code : crées-en un sans double authentification") from error
        raise
    return {"Authorization": f"Bearer {answer['access_token']}", "Content-Type": "application/json"}


def _accessories(context: Context, headers: dict[str, str]) -> list[Json]:
    try:
        found: list[Json] = send_json(Request(_address(context, "accessories"), headers=headers))
    except HttpFailure as error:
        if error.status == BAD_REQUEST:
            text = "Homebridge ne montre pas ses accessoires : active son mode « insecure », puis redémarre-le"
            raise ProviderError(text) from error
        raise
    return found


@dataclass(frozen=True, slots=True)
class Place:
    """Where the person put an accessory in the interface, and under which name."""

    room: str = ""
    name: str = ""
    is_hidden: bool = False


def _places(context: Context, headers: dict[str, str]) -> dict[str, Place]:
    """The place of each accessory; the room every account begins with is no room of the home."""
    rooms: list[Json] = send_json(Request(_address(context, "accessories/layout"), headers=headers))
    return {
        item["uniqueId"]: Place(
            "" if room["name"] == FIRST_ROOM else room["name"], item.get("customName") or "", bool(item.get("hidden"))
        )
        for room in rooms
        for item in room.get("services", [])
        if "uniqueId" in item
    }


def _is_on(item: Json, characteristic: str) -> bool | None:
    known = {found["type"]: found for found in item["serviceCharacteristics"]}.get(characteristic, {})
    value = known.get("value")
    if value is None or known.get("status"):
        return None
    return LOCK_STATES.get(value) if characteristic == "LockCurrentState" else bool(value)


def _device(item: Json, place: Place) -> Device:
    kind, state, _ = SERVICES[item["type"]]
    ident = f"{item['type']}.{item['uniqueId']}"
    return Device(ident, place.name or item["serviceName"], kind, place.room, _is_on(item, state))


def collect(context: Context) -> HomeData:
    """The devices that turn on and off, in the rooms of the interface."""
    headers = _headers(context)
    accessories, places = _accessories(context, headers), _places(context, headers)
    found = [(item, places.get(item["uniqueId"], Place())) for item in accessories if item["type"] in SERVICES]
    return home_data(context, [_device(item, place) for item, place in found if not place.is_hidden])


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))


def act(context: Context, ident: str, is_on: bool) -> None:
    """Turn a device on or off."""
    service, _, accessory = ident.partition(".")
    changed = SERVICES[service][2]
    content = {"characteristicType": changed, "value": int(is_on) if changed in NUMBERED else is_on}
    address = _address(context, f"accessories/{quote(accessory, safe='')}")
    send(Request(address, "PUT", _headers(context), json.dumps(content).encode()))
