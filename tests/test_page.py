"""What the page shows: each block from the data of the services and the choices of the person."""

from __future__ import annotations

import re
import unittest
from datetime import date
from pathlib import Path
from typing import Any

from kit.contract import ProviderError
from kit.page.assembly import page_script, page_style
from kit.page.brief import Page, brief
from kit.page.choices import ChoiceBook, Choices
from kit.page.health import health_blocks, health_summary
from kit.page.inbox import mail_lines
from kit.page.merchants import merchant_key, merchant_name
from kit.page.money import (
    COLOURS,
    OTHER_COLOURS,
    accounts_block,
    budget_block,
    figures,
    ledger_of,
    movements_block,
    summary,
)
from kit.page.music import Credit, music_blocks
from kit.page.news import ARTICLES_SHOWN, news_blocks
from kit.page.today import marks_by_day, week_strip, week_tasks
from kit.shapes import (
    Account,
    Article,
    Artist,
    BankData,
    CalendarData,
    DayForecast,
    Event,
    File,
    FilesData,
    HealthData,
    HealthDay,
    HourForecast,
    Mail,
    MailData,
    MusicData,
    NewsData,
    Note,
    Track,
    Transaction,
    WeatherData,
    Workout,
    to_wire,
)
from tests.support import NOW, KitTest

TODAY = NOW.date()  # Thursday 24 December 2026
WEEK, WEEK_BEFORE = "2026-W52", "2026-W51"
WEB = Path(__file__).resolve().parent.parent / "web"


def plain(value: Any) -> Any:
    """The same data with ordinary spaces: the typography has its own test."""
    if isinstance(value, str):
        return value.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2212", "-")
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    return [plain(item) for item in value] if isinstance(value, list | tuple) else value


def spent(day: str, label: str, amount: float, category: str = "", account: str = "Courant") -> Transaction:
    """One operation, named after its label."""
    return Transaction(label, day, label, amount, account, category)


BANK = BankData(
    accounts=[Account("Banque A", "Courant", 1000.4), Account("Banque A", "Livret", 500, "savings")],
    transactions=[
        spent("2026-12-26", "A VENIR", -999),
        spent("2026-12-24", "CB MARCHE 24/12", -40, "Courses"),
        spent("2026-12-22", "CAFE", -10),
        spent("2026-12-21", "VIR LIVRET", -200),
        spent("2026-12-22", "VIR RECU", 200, account="Livret"),
        spent("2026-12-02", "LOYER", -700, "Logement"),
        spent("2026-11-30", "SALAIRE", 2000),
    ],
    balances_day="2026-12-24",
)


class Home(unittest.TestCase):
    """The day and the order of its parts."""

    data: dict[str, Any] = {
        "calendar": CalendarData([Event("Coiffeur", "2026-12-24T18:00:00+01:00", "2026-12-24T19:00:00+01:00", False)]),
        "mail": MailData(1, [Mail("Alice", "Bonjour", "2026-12-24T08:00:00+01:00", "alice@example.org")]),
        "weather": WeatherData("Nantes", 5, 3, [DayForecast("2026-12-24", 3, 1, 8)]),
        "news": NewsData([Article("Titre", "https://example.org/1", "Journal")]),
        "music": MusicData(recent=[Track("Titre", "Une", played="2026-12-24T08:00:00+01:00", source="S")]),
        "bank": BANK,
        "health": HealthData([HealthDay("2026-12-24", sleep_minutes=425)]),
    }
    notes: dict[str, Any] = {"notes": [to_wire(Note("1", "Menu", "2026-12-24T07:00:00+00:00"))], "writable": True}
    files = to_wire(FilesData("Drive", [File("1", "Bail.pdf", "2026-12-24T07:00:00+00:00", "Papiers")]))

    def page(self, tabs: list[str], **changes: Any) -> dict[str, Any]:
        """The day as the page receives it."""
        data = {**{key: to_wire(value) for key, value in self.data.items()}, "files": {"sources": [self.files]}}
        data["notes"] = self.notes
        known: dict[str, Any] = {"data": data, "choices": Choices(), "capabilities": frozenset(data)}
        found: dict[str, Any] = brief(Page(now=NOW, **{**known, **changes}), tabs)["briefs"][0]
        return found

    def test_the_screens_kept_in_the_menu_then_the_settings(self) -> None:
        settings = ["services", "routines", "affichage"]
        self.assertEqual([item["id"] for item in self.page(["news", "bank"])["themes"]], ["actu", "budget", *settings])
        self.assertEqual([item["id"] for item in self.page([])["themes"]], settings)

    def test_a_screen_nothing_feeds_says_what_to_plug_in(self) -> None:
        for capabilities, is_waiting in ((frozenset(), False), (frozenset({"news"}), True)):
            with self.subTest(capabilities=capabilities):
                screen = self.page(["news"], data={}, capabilities=capabilities)["themes"][0]["blocs"]
                self.assertEqual(screen, [{"type": "ecran", "nom": "vide", "besoin": "news", "attente": is_waiting}])

    def test_the_home_page_offers_to_plug_in_what_it_waits_for(self) -> None:
        def offered(tabs: list[str], plugged: set[str], hidden: set[str]) -> list[str]:
            return self.page(tabs, data={}, capabilities=frozenset(plugged), hidden=frozenset(hidden))["a_brancher"]

        self.assertEqual(offered(["calendar"], set(), set()), ["calendar", "weather"])
        self.assertEqual(offered(["calendar"], {"calendar"}, set()), ["weather"])
        self.assertEqual(offered([], set(), {"weather"}), [])

    def test_each_part_of_the_home_page_can_be_taken_off(self) -> None:
        def parts(hidden: set[str]) -> set[str]:
            day = self.page(["news", "bank", "music", "health", "files", "notes"], hidden=frozenset(hidden))
            summed_up = {
                theme["id"] for theme in day["themes"] if any(block.get("masque_rubrique") for block in theme["blocs"])
            }
            return {
                name
                for name, shown in {
                    "weather": day["semaine"]["meteo"],
                    "mail": day["tuiles"],
                    "news": day["photos"],
                    "bank": day["chiffres"] and "budget" in summed_up,
                    "music": "musique" in summed_up,
                    "health": "sante" in summed_up,
                    "files": "fichiers" in summed_up,
                    "notes": "notes" in summed_up,
                    "tasks": not day["taches_semaine"]["masquees"],
                }.items()
                if shown
            }

        everything = parts(set())
        self.assertEqual(everything, {"weather", "mail", "news", "bank", "music", "health", "files", "notes", "tasks"})
        for name in everything:
            with self.subTest(hidden=name):
                self.assertEqual(parts({name}), everything - {name})

    def test_the_answer_of_a_routine_is_a_title_and_its_points(self) -> None:
        text = "**Coiffeur à 18 h.** Prends un parapluie.\n- Appelle Louise"
        found = self.page([], readings=[{"name": "Résumé", "text": text}, {"name": "Vide", "text": ""}])["lectures"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["sur_titre"], "Résumé")
        self.assertEqual([point["texte"] for point in found[0]["points"]][-1], "Appelle Louise")


class Days(unittest.TestCase):
    """The week, its appointments and its tasks."""

    def test_an_event_is_on_each_day_it_covers(self) -> None:
        events = [
            Event("Séjour", "2026-12-24", "2026-12-27", True),
            Event("Soirée", "2026-12-24T20:00:00+01:00", "2026-12-25T00:00:00+01:00", False),
        ]
        marks = marks_by_day([to_wire(event) for event in events], NOW)
        found = {f"{day}": [(mark.title, mark.before, mark.after) for mark in marks[day]] for day in marks}
        self.assertEqual(found["2026-12-24"], [("Séjour", False, True), ("Soirée", False, False)])
        self.assertEqual(found["2026-12-26"], [("Séjour", True, False)])
        self.assertNotIn("2026-12-27", found)

    def test_the_weather_of_the_day_and_its_curve(self) -> None:
        hours = [HourForecast(f"2026-12-24T{hour:02d}:00", 4.6, 3, 20) for hour in (3, 9, 23)]
        day = DayForecast("2026-12-24", 61, 1.2, 8.7, 60, 2.44, "2026-12-24T08:41", "2026-12-24T17:24")
        strip = week_strip({"weather": to_wire(WeatherData("Nantes", 5, 3, [day], hours))}, Choices(), NOW)
        weather = strip["meteo"]
        self.assertEqual((weather["tmax"], weather["tmin"], weather["libelle"]), (9, 1, "pluie faible"))
        self.assertEqual((weather["mm"], weather["lever"], weather["coucher"]), (2.4, "08:41", "17:24"))
        self.assertEqual([hour["h"] for hour in weather["heures"]], ["09", "23"])
        self.assertEqual((strip["jours"][0]["meteo"]["pluie"], strip["jours"][1]["meteo"]), (60, None))


class Tasks(KitTest):
    """The tasks, and the small choices of the page."""

    def setUp(self) -> None:
        super().setUp()
        self.book = ChoiceBook(self.store)

    def shown(self) -> list[tuple[str, bool]]:
        return [(line["libelle"], line["fait"]) for line in week_tasks(self.book.read(), TODAY)["items"]]

    def add(self, label: str, **details: Any) -> str:
        found: str = self.book.task({"action": "ajouter", "libelle": label, **details})["tache"]["cle"]
        return found

    def test_a_task_is_added_moved_and_removed(self) -> None:
        ident = self.add("  Appeler   Louise ", echeance="2026-12-25")
        self.assertEqual(self.shown(), [("Appeler Louise", False)])
        day = week_strip({}, self.book.read(), NOW)["jours"][1]
        self.assertEqual([mark["titre"] for mark in day["marques"]], ["Appeler Louise"])
        self.book.task({"action": "deplacer", "cle": ident, "vers": "2026-12-29"})
        self.assertEqual(self.shown(), [])  # next week
        self.book.task({"action": "supprimer", "cle": ident})
        self.assertEqual(self.book.read().tasks, [])

    def test_only_a_weekly_task_comes_back(self) -> None:
        once, weekly = self.add("Une fois"), self.add("Poubelles", chaque_semaine=True)
        for ident in (once, weekly):
            self.book.tick({"cle": f"tache:{WEEK}:{ident}", "fait": True})
        self.assertEqual(self.shown(), [("Une fois", True), ("Poubelles", True)])
        for ident in (once, weekly):
            self.book.tick({"cle": f"tache:{WEEK}:{ident}", "fait": False})
            self.book.tick({"cle": f"tache:{WEEK_BEFORE}:{ident}", "fait": True})
        self.assertEqual(self.shown(), [("Poubelles", False)])

    def test_what_is_not_a_task_is_refused(self) -> None:
        for payload in ({"action": "ajouter", "libelle": " "}, {"action": "voler"}, {}):
            with self.subTest(payload=payload), self.assertRaises(ProviderError):
                self.book.task(payload)

    def test_the_marks_of_old_days_are_forgotten(self) -> None:
        marks = {"perso:2026-01-01:x": "1", "perso:2026-12-24:x": "1", "perso:order": "a", "foreign": "1"}
        self.book.mark({"cles": marks}, TODAY)
        self.assertEqual(set(self.book.marks()), {"perso:2026-12-24:x", "perso:order"})
        self.book.mark({"k": "perso:order", "v": None}, TODAY)
        self.assertEqual(set(self.book.marks()), {"perso:2026-12-24:x"})

    def test_a_sender_set_aside_no_longer_shows(self) -> None:
        self.book.tick({"cle": "mail:1", "fait": True, "date": "2026-12-24", "ignorer": True, "expediteur": "Promo"})
        mails = [to_wire(Mail(name, "x", "2026-12-24T08:00:00+01:00")) for name in ("PROMO", "Alice")]
        self.assertEqual([line["expediteur"] for line in mail_lines(mails, self.book.read().muted, NOW)], ["Alice"])


class Inbox(unittest.TestCase):
    """The mails, by age."""

    def test_a_mail_is_sorted_by_its_age_and_opens_when_it_can(self) -> None:
        cases = {
            "2026-12-24T08:05:00+01:00": ("haute", "Alice · 8 h 05"),
            "2026-12-20T08:00:00+01:00": ("moyenne", "Alice · 20 déc."),
            "2026-12-01T08:00:00+01:00": ("basse", "Alice · 1er déc."),
            "": ("basse", "Alice"),
        }
        for received, expected in cases.items():
            with self.subTest(received=received):
                line = plain(mail_lines([to_wire(Mail("Alice", "", received))], [], NOW))[0]
                self.assertEqual((line["priorite"], line["meta"], line["titre"]), (*expected, "(sans objet)"))
                self.assertNotIn("lien", line)
        mail = Mail("Alice", "x", "2026-12-24T08:05:00+01:00", "alice@shop.example", "https://mail.example/1")
        line = mail_lines([to_wire(mail)], [], NOW)[0]
        self.assertEqual((line["domaine"], line["lien"]), ("shop.example", "https://mail.example/1"))


class News(unittest.TestCase):
    """The lists of articles."""

    def test_the_usual_lists_come_first_then_the_others_by_name(self) -> None:
        sections = ("Zen", "Sport", "", "art", "À la une", "Monde")
        articles = [to_wire(Article("T", f"https://e.org/{n}", "J", section=name)) for n, name in enumerate(sections)]
        blocks = news_blocks(articles, NOW)
        self.assertEqual([block["titre"] for block in blocks], ["À la une", "Monde", "Sport", "art", "Zen"])
        self.assertEqual(len(blocks[0]["items"]), 2)
        self.assertNotIn("image", blocks[0]["items"][0])

    def test_a_list_stays_short(self) -> None:
        articles = [to_wire(Article("T", f"https://e.org/{number}", "J")) for number in range(50)]
        self.assertEqual(len(news_blocks(articles, NOW)[0]["items"]), ARTICLES_SHOWN)


class Music(unittest.TestCase):
    """The lists of music and the services they come from."""

    def test_a_list_names_its_own_services_only(self) -> None:
        music = MusicData(
            playing=Track("Maintenant", "Une", played=NOW.isoformat(), source="A", image="https://e.org/1"),
            top=[Track("Titre", "Une", "Disque", played="2026-01-01T00:00:00+01:00", source="B")],
            artists=[Artist("Une", source="A")],
        )
        credits = [Credit(name.lower(), name, f"https://{name}.example", False) for name in ("A", "B")]
        recent, top, artists = music_blocks(to_wire(music), credits)
        self.assertEqual((recent["items"][0]["en_cours"], recent["items"][0]["image"]), (True, "https://e.org/1"))
        self.assertEqual((top["items"][0]["sous"], top["items"][0]["moment"]), ("Une · Disque", ""))
        self.assertEqual([item["nom"] for item in top["mentions"]], ["B"])
        self.assertEqual(artists["titre"], "Artistes préférés")


class Health(unittest.TestCase):
    """The nights, the days and the sessions, as they were measured."""

    def blocks(self, *days: HealthDay, workouts: tuple[Workout, ...] = ()) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = plain(health_blocks(to_wire(HealthData(list(days), list(workouts))), NOW))
        return found

    def test_the_day_under_way_does_not_lower_the_average_of_the_steps(self) -> None:
        days = [HealthDay(f"2026-12-{day}", steps=steps) for day, steps in ((22, 4000), (23, 6000), (24, 100))]
        (figure,) = self.blocks(*days)[0]["items"]
        self.assertEqual((figure["valeur"], figure["note"]), ("5 000", "moyenne sur 7 jours"))

    def test_a_day_nothing_measured_is_not_a_zero(self) -> None:
        _, bars = self.blocks(HealthDay("2026-12-24", sleep_minutes=450), HealthDay("2026-12-22", sleep_minutes=390))
        self.assertEqual((bars["titre"], bars["series"][0]["valeurs"][-3:]), ("Durée de sommeil", [6.5, 0, 7.5]))
        self.assertEqual(bars["manquants"], [*range(11), 12])
        self.assertIn("12 sans relevé", bars["sous_titre"])

    def test_a_few_points_make_no_line(self) -> None:
        days = [HealthDay(f"2026-12-{day}", resting_bpm=58) for day in (20, 21, 22, 23)]
        self.assertEqual([block["type"] for block in self.blocks(*days[:3])], ["kpis"])
        self.assertEqual([block["type"] for block in self.blocks(*days)], ["kpis", "lignes"])

    def test_a_session_says_what_is_known_of_it(self) -> None:
        full = Workout("1", "", "walk", "2026-12-24T08:00:00+01:00", 65, 4.21, 98)
        bare = Workout("2", "Étirements", "other", "2026-12-20T18:30:00+01:00", 20, 0.0)
        (block,) = self.blocks(workouts=(full, bare))
        self.assertEqual([item["titre"] for item in block["items"]], ["Marche", "Étirements"])
        self.assertEqual([item["sous"] for item in block["items"]], ["1 h 05 · 4,2 km · 98 bpm", "20 min"])
        self.assertEqual(block["items"][1]["quand"], "20 déc.")

    def test_the_home_page_starts_with_the_last_night(self) -> None:
        session = Workout("1", "Marche", "walk", "2026-12-24T08:00:00+01:00", 30)
        nights = [HealthDay("2026-12-24", sleep_minutes=425)]
        for days, sessions, title in (
            (nights, [session], "Nuit de 7 h 05"),
            ([], [session], "1 séance"),
            ([HealthDay("2026-12-20", steps=10)], [], "Tes dernières mesures"),
        ):
            with self.subTest(title=title):
                said = health_summary(to_wire(HealthData(days, sessions)), NOW)
                self.assertEqual(plain(said)["titre"], title)


class Money(unittest.TestCase):
    """The spending, against the budgets of the person."""

    bank = to_wire(BANK)

    def ledger(self, today: date = TODAY, **choices: Any) -> Any:
        return ledger_of(self.bank, Choices(**choices), today)

    def test_neither_the_future_nor_a_transfer_is_spent(self) -> None:
        tiles = plain([figure.to_dict() for figure in figures(self.bank, self.ledger())])
        self.assertEqual([tile["valeur"] for tile in tiles], ["1 000 €", "500 €", "50 €", "750 €"])
        self.assertEqual(tiles[2]["visuel"]["vals"], [0, 10, 0, 40])

    def test_the_choices_change_the_sums(self) -> None:
        def month(**choices: Any) -> dict[str, float]:
            found = self.ledger(**choices).spent_between(date(2026, 12, 1), TODAY)
            return {name: amount for name, amount in found.items() if amount}

        usual = {"Courses": 40, "Sans catégorie": 10, "Logement": 700}
        self.assertEqual(month(), usual)
        self.assertEqual(month(hidden=["LOYER"]), {"Courses": 40, "Sans catégorie": 10})
        self.assertEqual(month(categories={"CAFE": "Sorties"}), {"Courses": 40, "Sorties": 10, "Logement": 700})
        self.assertEqual(month(merchants={"cafe": "Sorties"})["Sorties"], 10)
        self.assertEqual(month(moved={"LOYER": "2026-11"}), {"Courses": 40, "Sans catégorie": 10})

    def test_an_operation_moved_counts_on_the_first_monday_of_its_month(self) -> None:
        moved = next(item for item in self.ledger(moved={"CAFE": "2026-11"}).operations if item.id == "CAFE")
        self.assertEqual((moved.day, moved.to_wire(2)["od"]), (date(2026, 11, 2), "2026-12-22"))

    def test_the_week_is_summed_up_against_its_budget(self) -> None:
        cases = (
            ({}, "50 € dépensés cette semaine"),
            ({"Courses": 310.0}, "30 € de marge cette semaine, encore 3 jours"),
            ({"Courses": 31.0}, "33 € de trop cette semaine, encore 3 jours"),
        )
        for budgets, title in cases:
            with self.subTest(budgets=budgets):
                self.assertEqual(plain(summary(self.ledger(budgets=budgets)).title), title)

    def test_the_budget_goes_back_to_the_first_operation(self) -> None:
        block = budget_block(self.ledger(budgets={"Vacances": 100.0}))
        self.assertEqual([month["libelle"] for month in block["mois"]], ["Novembre", "Décembre"])
        self.assertEqual(block["semaines"][-1]["libelle"], "Cette semaine")
        names = [item["nom"] for item in block["cats"]]
        self.assertEqual((names[0], names[-1], "Vacances" in names), ("Logement", "Sans catégorie", True))

    def test_a_transfer_is_said_among_the_movements(self) -> None:
        lines = movements_block(self.ledger(), self.bank["accounts"])["mouvements"]
        self.assertEqual(
            {line["nom"] for line in lines if line.get("hors_suivi")}, {"Virement Livret", "Virement Recu"}
        )
        self.assertEqual((lines[0]["nom"], lines[0]["enveloppe"]["sans_limite"]), ("Marche", True))

    def test_a_debt_is_not_available(self) -> None:
        accounts = [*self.bank["accounts"], to_wire(Account("Banque B", "Prêt", -9000, "debt"))]
        reading = plain(accounts_block(accounts, "2026-12-24")["blocs"][0])
        self.assertEqual(reading["titre"], "1 500,40 € disponibles sur 2 comptes le 24 déc.")
        self.assertEqual(reading["points"][0]["valeur"], "9 000,00 €")

    def test_the_name_of_a_shop(self) -> None:
        cases = {
            "CB CARREFOUR CITY 23/12": "Carrefour City",
            "PRLV SEPA FREE MOBILE": "Free Mobile",
            "PAIEMENT CB SNCF.COM 23/12/26": "SNCF",
            "SUMUP *LE CAFE DU PORT": "Le Cafe du Port",
            "VIR INST vers Louise": "Virement vers Louise",
            "": "",
        }
        for label, name in cases.items():
            with self.subTest(label=label):
                self.assertEqual(merchant_name(label), name)
        self.assertEqual(merchant_key("CB CARREFOUR  CITY 23/12"), merchant_key("CARTE CARREFOUR CITY 02/01"))


class Names(unittest.TestCase):
    """What the kit names must be in the styles and the scripts the page is made of."""

    @classmethod
    def setUpClass(cls) -> None:
        """Read every style and every script once."""
        modules = (path.read_text(encoding="utf-8") for path in sorted(WEB.glob("js/*.js")))
        cls.styles, cls.scripts = page_style(), "\n".join([page_script(), *modules])
        kit = [*WEB.glob("seams/*.js"), *WEB.glob("js/*.js")]
        cls.kit_scripts = "\n".join(path.read_text(encoding="utf-8") for path in kit)

    def test_a_colour_the_kit_names_is_defined(self) -> None:
        defined = set(re.findall(r"--([\w-]+)\s*:", self.styles))
        kit = "\n".join(path.read_text(encoding="utf-8") for path in [*WEB.glob("seams/*.js"), WEB / "kit.css"])
        self.assertEqual(({name for _, name in COLOURS} | set(OTHER_COLOURS)) - defined, set())
        self.assertEqual(set(re.findall(r"var\(--([\w-]+)\)", kit)) - defined, set())

    def test_a_pictogram_that_is_named_is_drawn(self) -> None:
        tables = re.findall(r"^const (\w+) = \{\n(.*?)^\};", self.scripts, re.S | re.M)
        keys = {name: set(re.findall(r"^  '?([\w-]+)'?:", body, re.M)) for name, body in tables}
        drawn = keys["ICONS"] | keys["FILLED_ICONS"] | {f"rk-{name}" for name in keys["RK_PICTOGRAMS"]}
        drawn |= set(re.findall(r"ICONS(?:\.|\[')([\w-]+)(?:'\])? =", self.scripts)) | {"services", "affichage"}
        named = set(re.findall(r"(?:createIcon\(|icon: |mark: )'([\w-]+)'", self.kit_scripts)) | {"checks"}
        self.assertEqual(named - drawn, set())


if __name__ == "__main__":
    unittest.main()
