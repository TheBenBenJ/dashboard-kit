"""Who this Dashboard belongs to: the only place where the program learns a name, a city, a bank or a machine.

The code names nobody, so that the same program can serve someone else with another `config/owner.json` (and other
data). It is its own file because `routine-config.json` is never replaced by a deployment: a key added there would not
reach production. A missing file or key keeps a neutral default, never an error.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

from core.clubs import OwnerClub, read_chosen_club
from core.paths import config_path
from core.stadiums import DEFAULT_STADIUMS

Section = TypeVar("Section")

OWNER_FILENAME = "owner.json"
SETTINGS_FILENAME = "routine-config.json"
NEUTRAL_FIRST_NAME = "toi"  # what a text says when nobody gave a first name
DEFAULT_HISTORY = datetime.timedelta(days=365)  # how far back the sessions are read when nothing is told

# Address of the settings of the program that runs this one behind its own password (dashboard-kit): its page is then
# served live at another address, and the menu leads there.
HOST_SETTINGS = os.environ.get("DASHBOARD_SETTINGS_URL", "")

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OwnerCar:
    """The car: its full name (model, then version), the model alone, and the few characters of a narrow row."""

    name: str = "Voiture"
    model: str = "Voiture"
    short: str = "Voiture"
    brand: str = ""  # a logo the page keeps (`RK_KEPT_LOGOS`: « peugeot »), or the site of the brand
    lender_site: str = ""  # whose logo stands behind the reading of the car's loan
    warranty: str = ""  # who holds the extended warranty: its logo stands on that due date


@dataclass(frozen=True, slots=True)
class OwnerBanks:
    """The banks: those of the statements, the mortgage's, and the one that holds the investments."""

    statements: tuple[str, ...] = ()
    service: str = ""  # the app that mails the balances and movements of every bank (Bankin'), when there is one
    aliases: tuple[str, ...] = ()  # other spellings of the same banks in the statements
    co_ownership: tuple[str, ...] = ()  # how the statements write the building's call for funds
    dropped_suffix: str = ""  # end of a bank's name that says nothing on a narrow row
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
        """« Revolut » after a noun (« Épargne Revolut »), with its space, or nothing when the bank is not told."""
        return f" {self.investments}" if self.investments else ""


@dataclass(frozen=True, slots=True)
class OwnerHistory:
    """Dates and events the texts quote. Each one is left out of its text when it is not told."""

    easy_run_day: str = ""  # ISO day of a run made rested: its heart rate is the baseline of the easy pace
    easy_run_heart: int = 0  # that heart rate, in bpm, kept for the day the run itself is no longer stored
    easy_run_story: str = ""
    resting_heart_story: str = ""  # an example that a good resting heart is not enough
    index_story: str = ""  # an example that a good recovery index is not enough
    steps_since: str = ""
    counted_sets_since: str = ""
    food_mails_since: str = ""
    meal_box_stopped_on: str = ""  # ISO day the weekly meal box was paused
    workouts_since: str = ""  # ISO day the sessions are first read from
    strength_since: str = ""  # the same for the strength sessions, which go back further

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
    """The Mac that reads what only a Mac can: its name on the network, the Dashboard's folder, its apps' prefix."""

    host: str = "localhost"
    folder: str = ""
    app_prefix: str = "local.dashboard"


@dataclass(frozen=True, slots=True)
class OwnerServer:
    """The server the System tab looks at: how to reach it, and the wording of what only this one runs."""

    ssh: str = ""  # the name to type after `ssh` in a command shown on the page
    repositories: str = ""  # GitHub account of the repositories it deploys
    accounts: dict[str, str] = field(default_factory=dict)
    alerts: dict[str, str] = field(default_factory=dict)
    icons: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Owner:
    """The owner's facts, typed."""

    first_name: str = NEUTRAL_FIRST_NAME
    last_name: str = ""
    contact_url: str = "https://example.org/dashboard"  # what a public service that asks for a contact is told
    account: str = "owner"  # who the tickets and the settings say made a choice
    job: str = ""
    job_words: tuple[str, ...] = ()  # words of a mission's title that fit the profile best
    employers: tuple[str, ...] = ()  # their mails are work, never something to deal with here
    city: str = ""
    region: str = ""
    city_area: tuple[str, ...] = ()  # words that place an address in or around the city, in lower case
    health_note: str = ""  # what the chat must know before talking about effort, after the first name
    calendar: str = "primary"
    trip_senders: tuple[str, ...] = ()
    car: OwnerCar = field(default_factory=OwnerCar)
    banks: OwnerBanks = field(default_factory=OwnerBanks)
    club: OwnerClub = field(default_factory=OwnerClub)
    history: OwnerHistory = field(default_factory=OwnerHistory)
    mac: OwnerMac = field(default_factory=OwnerMac)
    server: OwnerServer = field(default_factory=OwnerServer)
    brands: tuple[dict[str, str], ...] = ()  # {word, site}: logos of names only the owner meets
    hosts: tuple[str, ...] = ()
    logos: bool = True  # whether the page asks the web for the logos of the brands, which tells whose names are read

    @property
    def told_first_name(self) -> str:
        """The first name, or nothing when nobody gave one."""
        return "" if self.first_name == NEUTRAL_FIRST_NAME else self.first_name

    @property
    def surroundings(self) -> str:
        """« Angers et sa région », the places looked at after remote work."""
        return f"{self.city} et sa région" if self.region else self.city

    @property
    def introduction(self) -> str:
        """The owner as a prompt introduces them: « Camille, graphiste à Lyon »."""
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
            "voiture": {
                "modele": self.car.model,
                "marque": self.car.brand,
                "site_credit": self.car.lender_site,
                "garantie": self.car.warranty,
            },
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
    fields = shape.__dataclass_fields__  # type: ignore[attr-defined]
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
