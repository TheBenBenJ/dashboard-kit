"""Who this Dashboard belongs to: the only place where the program learns a name, a city, a bank or a machine."""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from core.clubs import OwnerClub, read_chosen_club
from core.paths import config_path
from core.stadiums import DEFAULT_STADIUMS

OWNER_FILENAME = "owner.json"
SETTINGS_FILENAME = "routine-config.json"
NEUTRAL_FIRST_NAME = "toi"
DEFAULT_HISTORY = datetime.timedelta(days=365)

HOST_SETTINGS = os.environ.get("DASHBOARD_SETTINGS_URL", "")

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OwnerCar:
    """The car: its full name (model, then version), the model alone, and the few characters of a narrow row."""

    name: str = "Voiture"
    model: str = "Voiture"
    short: str = "Voiture"
    brand: str = ""
    lender_site: str = ""


@dataclass(frozen=True, slots=True)
class OwnerBanks:
    """The banks: those of the statements, the mortgage's, and the one that holds the investments."""

    statements: tuple[str, ...] = ()
    service: str = ""
    aliases: tuple[str, ...] = ()
    co_ownership: tuple[str, ...] = ()
    dropped_suffix: str = ""
    lender: str = ""
    lender_brand: str | None = None
    lender_site: str = ""
    investments: str = ""
    investments_site: str = ""

    @property
    def reporter(self) -> str:
        """Who reports a movement or a balance, inside a sentence."""
        return self.service or "ta banque"

    @property
    def reporter_first(self) -> str:
        """The same, as the first word of a sentence."""
        return self.service or "Ta banque"

    @property
    def read_in(self) -> str:
        """Where the movements are read, inside a sentence."""
        return f"les mails de {self.service}" if self.service else "ta banque"

    def short_name(self, bank: str | None) -> str:
        """A bank's name without the suffix the owner does not need to read."""
        name = bank or ""
        return name.replace(self.dropped_suffix, "") if self.dropped_suffix else name

    @property
    def pattern(self) -> str:
        """A regular expression of every spelling of the banks, longest first; it matches nothing without a bank."""
        names = sorted({*self.statements, *self.aliases}, key=len, reverse=True)
        return "|".join(re.escape(name) for name in names) or r"(?!)"

    @property
    def held_at(self) -> str:
        """« N26 » after a noun (« Épargne N26 »), with its space, or nothing when the bank is not told."""
        return f" {self.investments}" if self.investments else ""


@dataclass(frozen=True, slots=True)
class OwnerHistory:
    """Dates and events the texts quote."""

    easy_run_day: str = ""
    easy_run_heart: int = 0
    easy_run_story: str = ""
    resting_heart_story: str = ""
    index_story: str = ""
    steps_since: str = ""
    counted_sets_since: str = ""
    food_mails_since: str = ""
    meal_box_stopped_on: str = ""
    workouts_since: str = ""
    strength_since: str = ""

    @staticmethod
    def first_day(told: str, today: datetime.date) -> str:
        """The ISO day a history starts on: the one told, else a year before `today`."""
        return told or (today - DEFAULT_HISTORY).isoformat()

    @staticmethod
    def after(introduction: str, story: str) -> str:
        """`introduction` then the story, or nothing at all when there is no story."""
        return introduction + story if story else ""


@dataclass(frozen=True, slots=True)
class OwnerMac:


    host: str = "localhost"
    folder: str = ""
    app_prefix: str = "local.dashboard"


@dataclass(frozen=True, slots=True)
class OwnerServer:
    """The server the System tab looks at: how to reach it, and the wording of what only this one runs."""

    ssh: str = ""
    repositories: str = ""
    accounts: dict[str, str] = field(default_factory=dict)
    alerts: dict[str, str] = field(default_factory=dict)
    icons: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Owner:
    """The owner's facts, typed."""

    first_name: str = NEUTRAL_FIRST_NAME
    last_name: str = ""
    contact_url: str = "https://example.org/dashboard"
    account: str = "owner"
    job: str = ""
    employers: tuple[str, ...] = ()
    city: str = ""
    region: str = ""
    city_area: tuple[str, ...] = ()
    health_note: str = ""
    calendar: str = "primary"
    trip_senders: tuple[str, ...] = ()
    car: OwnerCar = field(default_factory=OwnerCar)
    banks: OwnerBanks = field(default_factory=OwnerBanks)
    club: OwnerClub = field(default_factory=OwnerClub)
    history: OwnerHistory = field(default_factory=OwnerHistory)
    mac: OwnerMac = field(default_factory=OwnerMac)
    server: OwnerServer = field(default_factory=OwnerServer)
    brands: tuple[dict[str, str], ...] = ()
    hosts: tuple[str, ...] = ()
    logos: bool = True

    @property
    def told_first_name(self) -> str:
        """The first name, or nothing when nobody gave one."""
        return "" if self.first_name == NEUTRAL_FIRST_NAME else self.first_name

    @property
    def surroundings(self) -> str:
        """« Rennes et sa région », the places looked at after remote work."""
        return f"{self.city} et sa région" if self.region else self.city

    @property
    def introduction(self) -> str:

        role = " à ".join(part for part in (self.job, self.city) if part) if self.job else ""
        return ", ".join(part for part in (self.first_name, role) if part)

    def to_page(self) -> dict[str, Any]:
        """What the page must know of its owner (`RK_OWNER`, src/js/core/00a-owner.js): French wire keys."""
        return {
            "prenom": self.first_name,
            "nom": " ".join(part for part in (self.first_name, self.last_name) if part),
            "ville": self.city,
            "compte": self.account,
            "prefixe_mac": self.mac.app_prefix,
            "serveur": {
                "ssh": self.server.ssh,
                "depots": self.server.repositories,
                "icones": self.server.icons,
            },
            "banques": {
                "service": self.banks.service,
                "placements": self.banks.investments,
                "site_placements": self.banks.investments_site,
                "site_pret": self.banks.lender_site,
            },
            "voiture": {"modele": self.car.model, "marque": self.car.brand, "site_credit": self.car.lender_site},
            "club": {
                "nom": self.club.name,
                "ville": self.club.town,
                "mots": list(self.club.words),
                "site": self.club.site_name,
                "photo": DEFAULT_STADIUMS.get(self.club.stadium, {}).get("image", ""),
            },
            "marques": [{"mot": brand["word"], "site": brand["site"]} for brand in self.brands],
            "reglages": HOST_SETTINGS,
            **({} if self.logos else {"sans_logos": True}),
        }

    def lives_near(self, place: str) -> bool:
        """Whether a place's name is in the owner's city or around it (the city alone when nothing more is told)."""
        lowered = place.lower()
        around = self.city_area or ((self.city.lower(),) if self.city else ())
        return any(word in lowered for word in around)


def _typed(shape: type[Section], raw: Any) -> Section:
    """One section from its JSON object: known keys only, lists as tuples, defaults for the rest."""
    fields = shape.__dataclass_fields__
    known = {key: value for key, value in raw.items() if key in fields} if isinstance(raw, dict) else {}
    return shape(**{key: tuple(value) if isinstance(value, list) else value for key, value in known.items()})


def owner_from(raw: dict[str, Any]) -> Owner:
    """The owner described by the content of `config/owner.json`."""
    sections = {
        "car": OwnerCar,
        "banks": OwnerBanks,
        "club": OwnerClub,
        "history": OwnerHistory,
        "mac": OwnerMac,
        "server": OwnerServer,
    }
    return _typed(Owner, {**raw, **{key: _typed(shape, raw.get(key)) for key, shape in sections.items()}})


def read_owner(path: Path) -> Owner:
    """The owner of `path`; the neutral one, with a word in the log, when the file is missing or unreadable."""
    try:
        return owner_from(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        logger.warning("owner settings unread (%s): %s", path, error)
        return Owner()


@lru_cache(maxsize=1)
def _told_owner() -> Owner:
    return read_owner(config_path(OWNER_FILENAME))


def is_club_told() -> bool:
    """Whether the owner's file describes the club: the person then has none to choose."""
    return _told_owner().club != OwnerClub()


@lru_cache(maxsize=1)
def owner() -> Owner:
    """The owner of this installation, read once per process, with the club chosen in the settings if none is told."""
    told = _told_owner()
    return told if is_club_told() else replace(told, club=read_chosen_club(config_path(SETTINGS_FILENAME)))
