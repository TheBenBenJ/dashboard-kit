"""The whole page, from the data of the services and the choices of the person: what `/brief-data.json` answers."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from kit.capabilities import TASKS_CARD
from kit.page.blocks import Figure, Point, Reading, Theme, Tile, Wire
from kit.page.car import car_blocks, car_tiles
from kit.page.choices import Choices
from kit.page.files import files_blocks, files_summary
from kit.page.french import capital, long_day
from kit.page.groceries import groceries_blocks, groceries_tiles
from kit.page.health import health_blocks, health_summary
from kit.page.inbox import calendar_block, mail_lines, mails_block
from kit.page.medical import medical_blocks, medical_tiles
from kit.page.money import figures, ledger_of, money_blocks
from kit.page.music import Credit, music_blocks, music_summary
from kit.page.news import news_blocks
from kit.page.notes import notes_block, notes_summary
from kit.page.today import marks_by_day, tiles, week_strip, week_tasks
from kit.page.treatment import treatment_blocks, treatment_tiles
from kit.page.wealth import PARTS as WEALTH_PARTS
from kit.page.wealth import wealth_blocks, wealth_figures

SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
BUDGET_PARTS = (("suivi", "Suivi"), ("comptes", "Comptes"))
Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Page:
    """What the page is made of. `readings` are the last answers of the routines the person keeps on the home page."""

    data: Data
    choices: Choices
    now: datetime
    capabilities: frozenset[str] = frozenset()  # those a service is plugged in for
    readings: list[Data] = field(default_factory=list)
    prepared: list[Data] = field(default_factory=list)
    credits: list[Credit] = field(default_factory=list)
    hidden: frozenset[str] = frozenset()  # what the person took off the home page, by capability or card

    def at_home(self, capability: str) -> bool:
        """Whether the home page shows what a capability gives, or this card."""
        return capability not in self.hidden


def reading(answer: Data) -> Wire:
    """The answer of a routine: its first sentence is the title, the others its points."""
    lines = [line.strip(" -*•#\t") for line in answer["text"].splitlines()]
    sentences = [part for line in lines if line for part in SENTENCE_END.split(line)]
    title, *others = sentences or [answer["name"]]
    return Reading(title, [Point("", text=text) for text in others], eyebrow=answer["name"]).to_dict()


def _screen(capability: str, wanted: bool, blocks: list[Wire]) -> list[Wire]:
    """The blocks of a screen, or the way to plug its first service when nothing feeds it yet."""
    return blocks or [{"type": "ecran", "nom": "vide", "besoin": capability, "attente": wanted}]


def _summed_up(page: Page, capability: str, blocks: list[Wire]) -> list[Wire]:
    """The blocks of a screen, without the summary the home page shows of it when the person took it off."""
    return blocks if page.at_home(capability) else [block for block in blocks if not block.get("masque_rubrique")]


def _inbox(page: Page, mails: list[Wire]) -> list[Wire]:
    blocks = []
    if "mail" in page.data:
        blocks.append(mails_block(mails, page.data["mail"]["unread"]))
    if "calendar" in page.data:
        marks = marks_by_day(page.data["calendar"]["events"], page.now)
        blocks.append(calendar_block(marks, page.data.get("weather"), page.now))
    return blocks


def _music(page: Page) -> list[Wire]:
    music = page.data.get("music")
    lists = music_blocks(music, page.credits) if music else []
    return [music_summary(music, page.now), *lists] if music and lists else []


def _health(page: Page) -> list[Wire]:
    health = page.data.get("health")
    cards = health_blocks(health, page.now) if health else []
    return [health_summary(health, page.now), *cards] if health and cards else []


def _files(page: Page) -> list[Wire]:
    sources = page.data.get("files", {}).get("sources", [])
    blocks = files_blocks(sources, page.now)
    return [files_summary(sources, page.now), *blocks] if blocks else []


def _notes(page: Page) -> list[Wire]:
    notes = page.data.get("notes")
    if not notes or not (notes["notes"] or notes["writable"]):
        return []
    return [*([notes_summary(notes, page.now)] if notes["notes"] else []), notes_block(notes)]


def _treatment(page: Page) -> list[Wire]:
    treatment = page.data.get("treatment")
    return treatment_blocks(treatment, page.now) if treatment else []


def _medical(page: Page) -> list[Wire]:
    medical = page.data.get("medical")
    return medical_blocks(medical, page.data.get("treatment"), page.now) if medical else []


def _car(page: Page) -> list[Wire]:
    car = page.data.get("car")
    return car_blocks(car, page.now) if car else []


def _groceries(page: Page) -> list[Wire]:
    groceries = page.data.get("groceries")
    return groceries_blocks(groceries, page.now) if groceries else []


REMINDERS = {"treatment": treatment_tiles, "medical": medical_tiles, "car": car_tiles, "groceries": groceries_tiles}


def _reminders(page: Page) -> list[Tile]:
    """What the screens made of records remind of."""
    kept = {name: tiles_of for name, tiles_of in REMINDERS.items() if page.at_home(name)}
    return [tile for name, tiles_of in kept.items() for tile in tiles_of(page.data.get(name), page.now)]


def _wealth(page: Page) -> list[Wire]:
    wealth = page.data.get("wealth")
    return wealth_blocks(wealth, page.now) if wealth else []


def _money(page: Page) -> tuple[list[Wire], list[Figure]]:
    bank = page.data.get("bank")
    if not bank:
        return [], []
    ledger = ledger_of(bank, page.choices, page.now.date())
    return money_blocks(bank, ledger), figures(bank, ledger)


def _themes(page: Page, mails: list[Wire], money: list[Wire]) -> list[Theme]:
    budget = _summed_up(page, "bank", money)
    wealth = _summed_up(page, "wealth", _wealth(page))
    music = _summed_up(page, "music", _music(page))
    health = _summed_up(page, "health", _health(page))
    treatment = _summed_up(page, "treatment", _treatment(page))
    medical = _summed_up(page, "medical", _medical(page))
    groceries = _summed_up(page, "groceries", _groceries(page))
    car = _summed_up(page, "car", _car(page))
    files = _summed_up(page, "files", _files(page))
    notes = _summed_up(page, "notes", _notes(page))
    news = news_blocks(page.data.get("news", {}).get("articles", []), page.now)
    has = page.capabilities
    return [
        Theme("a-traiter", "À traiter", _screen("mail", bool({"mail", "calendar"} & has), _inbox(page, mails))),
        Theme("actu", "Actu", _screen("news", "news" in has, news)),
        Theme(
            "budget",
            "Budget",
            _screen("bank", "bank" in has, budget),
            BUDGET_PARTS if money else (),
        ),
        Theme("patrimoine", "Patrimoine", _screen("wealth", "wealth" in has, wealth), WEALTH_PARTS if wealth else ()),
        Theme("sante", "Santé", _screen("health", "health" in has, health)),
        Theme("traitement", "Traitement", _screen("treatment", "treatment" in has, treatment)),
        Theme("dossier", "Dossier santé", _screen("medical", "medical" in has, medical)),
        Theme("courses", "Courses", _screen("groceries", "groceries" in has, groceries)),
        Theme("voiture", "Voiture", _screen("car", "car" in has, car)),
        Theme("notes", "Notes", _screen("notes", "notes" in has, notes)),
        Theme("fichiers", "Fichiers", _screen("files", "files" in has, files)),
        Theme("musique", "Musique", _screen("music", "music" in has, music)),
        *_settings(),
    ]


def _settings() -> list[Theme]:
    """The screens of the kit itself."""
    return [Theme(name, title, [{"type": "ecran", "nom": name}]) for name, title in SETTINGS]


def settings_only(now: datetime) -> Data:
    """The screens of the kit alone, when another program shows the day."""
    today = now.date()
    day = {
        "date": f"{today}",
        "genere_a": f"{now:%Y-%m-%dT%H:%M}",
        "jour_libelle": capital(long_day(today)),
        "seuls_reglages": True,
        "semaine": {"jours": [], "meteo": None},
        "taches_semaine": {"items": [], "masquees": True},
        "a_brancher": [],
        "lectures": [],
        "tuiles": [],
        "chiffres": [],
        "themes": [theme.to_dict() for theme in _settings()],
    }
    return {"briefs": [day]}


SETTINGS = (("services", "Services"), ("routines", "Routines"), ("affichage", "Affichage"))
SCREEN_TABS = {
    "actu": "news",
    "budget": "bank",
    "patrimoine": "wealth",
    "musique": "music",
    "sante": "health",
    "traitement": "treatment",
    "dossier": "medical",
    "courses": "groceries",
    "voiture": "car",
    "fichiers": "files",
    "notes": "notes",
    "a-traiter": "mail",
}


def _to_plug(page: Page, tabs: list[str]) -> list[str]:
    """What the home page waits for and no service feeds: it offers to plug it in, rather than showing a free week."""
    wanted = [
        name
        for name, is_wanted in (("calendar", "calendar" in tabs), ("weather", page.at_home("weather")))
        if is_wanted
    ]
    return [name for name in wanted if name not in page.capabilities]


def brief(page: Page, tabs: list[str]) -> Data:
    """The day as the page reads it; `tabs` are the screens the person keeps in the menu."""
    today, week = page.now.date(), week_strip(page.data, page.choices, page.now)
    mails = mail_lines(page.data.get("mail", {}).get("mails", []), page.choices.muted, page.now)
    money, chiffres = _money(page)
    chiffres = chiffres if page.at_home("bank") else []
    if page.at_home("wealth") and "wealth" in page.data:
        chiffres = [*chiffres, *wealth_figures(page.data["wealth"], page.now)]
    shown = [theme for theme in _themes(page, mails, money) if SCREEN_TABS.get(theme.id, "") in {"", *tabs}]
    day = {
        "date": f"{today}",
        "genere_a": f"{page.now:%Y-%m-%dT%H:%M}",
        "jour_libelle": capital(long_day(today)),
        "semaine": week if page.at_home("weather") else {**week, "meteo": None},
        "tuiles": tiles(
            page.prepared,
            _reminders(page),
            mails if page.at_home("mail") else [],
        ),
        "taches_semaine": {**week_tasks(page.choices, today), "masquees": not page.at_home(TASKS_CARD)},
        "chiffres": [figure.to_dict() for figure in chiffres],
        "photos": page.at_home("news"),
        "a_brancher": _to_plug(page, tabs),
        "lectures": [reading(answer) for answer in page.readings if answer.get("text")],
        "themes": [theme.to_dict() for theme in shown],
    }
    return {"briefs": [day]}
