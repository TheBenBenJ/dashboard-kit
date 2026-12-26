"""Playing on the Apple TV: Spotify only lists it once its app is open, and it refuses the first commands.

`core/music.py` opens the app (pyatv), then `play` waits for the Apple TV in the device list, starts the music there and
checks that it really plays before saying so. Pure logic: the Spotify call, the start and the wait are given by the
caller.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Collection
from typing import Any

# tvOS announces the name of the room, not the model: « Séjour » is the name of an Apple TV in the living room.
_NAME = re.compile(r"\bapple\s?tv\b|^s[ée]jour$", re.IGNORECASE)
_OTHER_KINDS = {"Computer", "Smartphone", "Tablet", "CastVideo", "CastAudio"}
DEVICE_TRIES = 14
DEVICE_WAIT_SECONDS = 1.5
UNNAMED_AFTER_TRIES = 5  # waking the Apple TV wakes the television, whose own Spotify may show up first
START_TRIES = 3
CHECKS_PER_START = 2
CHECK_WAIT_SECONDS = 1.5

SpotifyCall = Callable[..., Any]


class SpotifyPaused(RuntimeError):
    """Spotify asked for a pause: insisting would only make it longer."""


def is_apple_tv(device: dict[str, Any]) -> bool:
    """Whether a device of Spotify's list is the Apple TV, by its name."""
    return device.get("type") not in _OTHER_KINDS and bool(_NAME.search(str(device.get("name") or "").strip()))


def list_devices(call: SpotifyCall) -> list[dict[str, Any]]:
    """The devices that accept commands: one without an id cannot be addressed."""
    return [device for device in (call("GET", "/me/player/devices") or {}).get("devices", []) if device.get("id")]


def find(
    devices: list[dict[str, Any]], known_ids: Collection[str], *, accept_unnamed: bool = True
) -> dict[str, Any] | None:
    """The Apple TV by its name, else a device that appeared since its app was opened (it may have been renamed)."""
    named = next((device for device in devices if is_apple_tv(device)), None)
    if named or not accept_unnamed:
        return named
    return next((d for d in devices if d["id"] not in known_ids and d.get("type") not in _OTHER_KINDS), None)


def _wait_for_device(call: SpotifyCall, known_ids: Collection[str]) -> dict[str, Any]:
    for attempt in range(DEVICE_TRIES):
        if attempt:
            time.sleep(DEVICE_WAIT_SECONDS)
        device = find(list_devices(call), known_ids, accept_unnamed=attempt >= UNNAMED_AFTER_TRIES)
        if device:
            return device
    raise RuntimeError("Spotify est ouvert sur l’Apple TV mais ne répond pas encore : appuie de nouveau sur lecture")


def _plays_on(call: SpotifyCall, device_id: str) -> bool:
    player = call("GET", "/me/player") or {}
    return bool(player.get("is_playing")) and (player.get("device") or {}).get("id") == device_id


def play(call: SpotifyCall, known_ids: Collection[str], start: Callable[[str], None]) -> str:
    """Start the music on the Apple TV and return its device id once it plays there."""
    device_id = str(_wait_for_device(call, known_ids)["id"])
    refusal: RuntimeError | None = None
    for _ in range(START_TRIES):
        try:
            start(device_id)
            refusal = None
        except SpotifyPaused:
            raise
        except RuntimeError as error:  # a device that has just appeared refuses its first commands
            refusal = error
        for _check in range(CHECKS_PER_START):
            time.sleep(CHECK_WAIT_SECONDS)
            if _plays_on(call, device_id):
                return device_id
    raise refusal or RuntimeError("L’Apple TV est prête mais la lecture n’a pas démarré : appuie de nouveau")
