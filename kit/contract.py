"""The contract between the core and a provider: what `provider.json` declares and what `provider.py` receives.

A provider is one folder. Its manifest describes the settings to ask, the steps a person follows to obtain them and,
when needed, the OAuth endpoints; the setup assistant is drawn from it, so adding a service touches no screen.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

FIELD_TYPES = ("text", "url", "secret", "number", "textarea", "select", "checks", "file", "connection")
VALUE_TYPES = ("text", "textarea", "number", "money", "percent", "day", "time", "select")  # what a record may hold
PRESET_KEYS = ("service", "tool")
FORBIDDEN_USES = ("ai", "disk")
LOGOS = ("logo.svg", "logo-dark.svg")
PROVIDER_ID = re.compile(r"^[a-z][a-z0-9-]*$")
DEFAULT_REFRESH_MINUTES = 30
DEFAULT_RANK = 50


class ProviderError(Exception):
    """A failure the person can act on; its text is shown as is, so it is written in French and holds no secret."""


PROGRAM_PAGE, KIT_PAGE = "program", "kit"  # the two pages that can show the day


class ManifestError(Exception):
    """A `provider.json` that does not follow the contract."""


@dataclass(frozen=True, slots=True)
class Option:
    """One choice of a `select` or `checks` field.

    `fill` gives values to other fields when it is picked. `caution` is what to know before choosing it: it is shown
    under the field, and such a choice is never plugged in at one touch. `brand` says whose service it is.
    """

    value: str
    label: str
    fill: dict[str, str] = field(default_factory=dict)
    caution: str = ""
    brand: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {"value": self.value, "label": self.label, "fill": self.fill, "caution": self.caution}


@dataclass(frozen=True, slots=True)
class Field:
    """One setting the assistant asks for. `when` shows it only for some values of the other fields."""

    key: str
    label: str
    type: str = "text"
    required: bool = True
    default: Any = ""
    help: str = ""
    placeholder: str = ""
    capability: str = ""
    options: tuple[Option, ...] = ()
    when: dict[str, list[str]] = field(default_factory=dict)
    unit: str = ""  # said after a number: « mois », « km »
    asked: bool = False  # of the AI only: no form shows it, `settle` of the provider makes other fields of it

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "default": self.default,
            "help": self.help,
            "placeholder": self.placeholder,
            "capability": self.capability,
            "options": [option.to_dict() for option in self.options],
            "when": self.when,
            "unit": self.unit,
            "asked": self.asked,
        }


@dataclass(frozen=True, slots=True)
class Kind:
    """One kind of record (« fiche ») a part of the dashboard is made of: a loan, a car, a consultation.

    The person writes it, or an AI reads it in a document they import (`kit/records.py`). `about` tells that AI what it
    is. The first field names the record; `figure` is the one said first, `notes` those said after it. A new paper
    corrects the record of the same name, unless one of the fields `apart` differs: two blood tests are two results.
    """

    id: str
    name: str
    many: str
    fields: tuple[Field, ...]
    about: str = ""
    figure: str = ""
    notes: tuple[str, ...] = ()
    apart: tuple[str, ...] = ()

    @property
    def title(self) -> str:
        """The key of the field that names the record."""
        return self.fields[0].key

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "id": self.id,
            "name": self.name,
            "many": self.many,
            "fields": [item.to_dict() for item in self.fields],
            "title": self.title,
            "figure": self.figure,
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class Step:
    """One gesture of the guide: a sentence, and the page to open or the text to copy when there is one."""

    text: str
    link: str = ""
    link_label: str = ""
    copy: str = ""
    when: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "text": self.text,
            "link": self.link,
            "linkLabel": self.link_label,
            "copy": self.copy,
            "when": self.when,
        }


@dataclass(frozen=True, slots=True)
class Guide:
    """What to do outside the dashboard before filling the form, and what to know before choosing the provider."""

    duration: str
    cost: str
    steps: tuple[Step, ...]
    needs: str = ""
    limits: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "duration": self.duration,
            "cost": self.cost,
            "needs": self.needs,
            "limits": list(self.limits),
            "steps": [step.to_dict() for step in self.steps],
        }


@dataclass(frozen=True, slots=True)
class OAuth:
    """The OAuth 2.0 endpoints of a provider whose access is granted on its own site."""

    authorize_url: str
    token_url: str
    scope: str
    params: dict[str, str] = field(default_factory=dict)
    grants: dict[str, str] = field(default_factory=dict)  # what an ability asks for in addition, when a chore uses it
    prepare: str = ""  # what the person does on the site of the service before that

    def extra(self, does: Iterable[str]) -> set[str]:
        """The accesses some abilities need, beyond those of the screens."""
        return {scope for ability in does for scope in self.grants.get(ability, "").split()}


@dataclass(frozen=True, slots=True)
class Credit:
    """The mention a service asks for next to its data; `logo` when its brand rules impose the logo itself."""

    name: str
    link: str
    logo: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {"name": self.name, "link": self.link, "logo": self.logo}


@dataclass(frozen=True, slots=True)
class Manifest:
    """A provider as its `provider.json` declares it.

    `forbids` is what the service's terms refuse: « ai », its data never goes to an AI; « disk », it is never written.
    """

    id: str
    name: str
    capability: str
    summary: str
    fields: tuple[Field, ...]
    guide: Guide
    refresh_minutes: int = DEFAULT_REFRESH_MINUTES
    rank: int = DEFAULT_RANK  # the assistant lists the easiest first: the lowest rank
    oauth: OAuth | None = None
    forbids: tuple[str, ...] = ()
    credit: Credit | None = None
    domain: str = ""  # the site of the service, for its logo
    brand: str = ""  # whose service it is (`kit/brands.py`), when it is not said by each choice of its form
    records: tuple[Kind, ...] = ()  # what the person writes or imports there: no `provider.py` is needed then
    shown_by: str = ""  # the only page that shows it: « program » (`engine/`), « kit » (its own), or both when empty

    def secret_keys(self) -> set[str]:
        """The fields that never leave the server once saved: secrets, and imported files."""
        return {item.key for item in self.fields if item.type in ("secret", "file")}

    def preset(self) -> Field | None:
        """The field that chooses the service: it fills the others and names the connection."""
        return next((item for item in self.fields if item.type == "select" and item.key in PRESET_KEYS), None)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "id": self.id,
            "name": self.name,
            "capability": self.capability,
            "summary": self.summary,
            "fields": [item.to_dict() for item in self.fields],
            "guide": self.guide.to_dict(),
            "refresh_minutes": self.refresh_minutes,
            "oauth": self.oauth is not None,
            "prepare": self.oauth.prepare if self.oauth else "",
            "forbids": list(self.forbids),
            "credit": self.credit.to_dict() if self.credit else None,
            "domain": self.domain,
            "records": [kind.to_dict() for kind in self.records],
        }


@dataclass(frozen=True, slots=True)
class Found:
    """What a provider's `available` answers when the machine has the service; else None, or ProviderError.

    `key` tells whether two connections use the same thing; `settings` completes those of the form.
    """

    key: str
    detail: str
    settings: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Lead:
    """What a provider's `search` finds in the files of the machine: some settings, and `source`, where they come from.

    It is a lead, not a fact: the account may be old. What is missing is asked to the person.
    """

    settings: dict[str, Any]
    source: str
    name: str = ""


@dataclass(frozen=True, slots=True)
class Context:
    """What a provider receives: its settings, the moment, the person's time zone and the doors it may need."""

    settings: dict[str, Any]
    now: datetime
    timezone: ZoneInfo
    access_token: Callable[[], str] | None = None
    linked: dict[str, dict[str, Any]] = field(default_factory=dict)
    received: dict[str, Any] = field(default_factory=dict)  # what `receive` kept of what was sent here
    connection: str = ""  # its id, empty for a trial
    name: str = ""  # the one the person gave it

    def text(self, key: str) -> str:
        """A setting as stripped text, empty when it is missing."""
        return str(self.settings.get(key) or "").strip()

    def number(self, key: str, default: int) -> int:
        """A setting as a whole number, `default` when it is missing or unreadable."""
        try:
            return int(self.settings.get(key) or default)
        except (TypeError, ValueError):
            return default


def is_visible(when: dict[str, list[str]], values: dict[str, Any]) -> bool:
    """Whether a field or a step applies to the values already chosen (same rule as `isVisible` in the page)."""
    return all(str(values.get(key) or "") in accepted for key, accepted in when.items())


def read_field(raw: dict[str, Any], types: tuple[str, ...] = FIELD_TYPES) -> Field:
    """One field of a manifest; ManifestError when it cannot be drawn."""
    options = tuple(Option(**option) for option in raw.get("options", []))
    item = Field(**{**raw, "options": options})
    if item.type not in types:
        raise ManifestError(f"field {item.key}: unknown type {item.type}")
    if item.type in ("select", "checks") and not options:
        raise ManifestError(f"field {item.key}: no options")
    return item


def read_kind(raw: dict[str, Any]) -> Kind:
    """One kind of record; what is not said of a field is that it may stay empty, except the one that names it."""
    fields = tuple(
        read_field({"required": rank == 0, **item}, VALUE_TYPES) for rank, item in enumerate(raw.get("fields", []))
    )
    kind = Kind(**{**raw, "fields": fields, **{key: tuple(raw.get(key, [])) for key in ("notes", "apart")}})
    keys = {item.key for item in fields}
    if not fields or not {kind.figure, *kind.notes, *kind.apart} <= {"", *keys}:
        raise ManifestError(f"kind {kind.id}: it needs a field, and shows only its own")
    return kind


def _guide(raw: dict[str, Any]) -> Guide:
    steps = tuple(Step(**step) for step in raw.get("steps", []))
    return Guide(**{**raw, "steps": steps, "limits": tuple(raw.get("limits", []))})


def load_manifest(path: Path) -> Manifest:
    """Read and check one `provider.json`; ManifestError says which rule it breaks."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        manifest = Manifest(
            **{
                **raw,
                "fields": tuple(read_field(item) for item in raw.get("fields", [])),
                "guide": _guide(raw["guide"]),
                "oauth": OAuth(**raw["oauth"]) if raw.get("oauth") else None,
                "forbids": tuple(raw.get("forbids", [])),
                "credit": Credit(**raw["credit"]) if raw.get("credit") else None,
                "records": tuple(read_kind(item) for item in raw.get("records", [])),
            }
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ManifestError(f"{path}: {error}") from error
    if not PROVIDER_ID.match(manifest.id) or manifest.id != path.parent.name:
        raise ManifestError(f"{path}: the id must be the folder's name")
    if not set(manifest.forbids) <= set(FORBIDDEN_USES):
        raise ManifestError(f"{path}: forbids knows {', '.join(FORBIDDEN_USES)}")
    if manifest.shown_by not in ("", PROGRAM_PAGE, KIT_PAGE):
        raise ManifestError(f"{path}: shown_by knows {PROGRAM_PAGE} and {KIT_PAGE}")
    if manifest.credit and manifest.credit.logo and not all((path.parent / name).is_file() for name in LOGOS):
        raise ManifestError(f"{path}: the credit needs {' and '.join(LOGOS)}")
    return manifest
