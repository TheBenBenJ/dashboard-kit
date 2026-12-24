"""Finds what the machine already has: the AI programs installed on it, the model servers that run on it.

Nothing is plugged in here, and no program is started: the person chooses, and the usual test follows.
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from kit.connections import Connections, Draft, usual_name
from kit.contract import Context, Found, Option, ProviderError
from kit.registry import Provider

WORKERS = 8


@dataclass(frozen=True, slots=True)
class Offer:
    """A service of this machine, ready to plug in: the form's settings are already known."""

    provider: str
    name: str
    detail: str
    caution: str
    settings: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "provider": self.provider,
            "name": self.name,
            "detail": self.detail,
            "caution": self.caution,
            "settings": self.settings,
        }


def _choices(connections: Connections, capability: str) -> Iterator[tuple[Provider, Draft, Option]]:
    """Every preset of the providers able to say whether the machine has it."""
    for provider in connections.providers.values():
        item = provider.manifest.preset()
        if item and provider.detects and provider.manifest.capability == capability:
            for option in item.options:
                yield provider, Draft(provider.manifest.id, settings={item.key: option.value}), option


def _found(provider: Provider, context: Context) -> Found | None:
    try:
        found: Found | None = provider.call("available", context)
    except ProviderError:  # a door that does not open is not there: the person asked for nothing yet
        return None
    return found


def _offer(connections: Connections, provider: Provider, draft: Draft, option: Option) -> tuple[str, Offer] | None:
    try:
        context = connections.draft_context(draft)
    except ProviderError:  # « other »: the person has to fill the form
        return None
    found = _found(provider, context)
    if found is None:
        return None
    hidden = provider.manifest.secret_keys()
    settings = {key: value for key, value in context.settings.items() if key not in hidden}
    name = usual_name(provider.manifest, context.settings)
    return found.key, Offer(draft.provider, name, found.detail, option.caution, {**settings, **found.settings})


def _plugged_keys(connections: Connections, capability: str, pool: ThreadPoolExecutor) -> set[str]:
    """What the connections already use, so that it is not offered twice."""
    known = [(connections.provider(item.provider), item) for item in connections.of_capability(capability)]
    detecting = [(provider, connections.context(item)) for provider, item in known if provider.detects]
    return {found.key for found in pool.map(lambda pair: _found(*pair), detecting) if found}


def detect(connections: Connections, capability: str) -> list[Offer]:
    """What this machine has for a capability and the person has not plugged in, the easiest first."""
    with ThreadPoolExecutor(WORKERS) as pool:
        searches = [pool.submit(_offer, connections, *choice) for choice in _choices(connections, capability)]
        plugged = _plugged_keys(connections, capability, pool)
        answers = [search.result() for search in searches]
    found = dict(answer for answer in answers if answer and answer[0] not in plugged)
    return list(found.values())
