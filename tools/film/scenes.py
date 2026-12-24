"""The scenes of the film, in order. Each one is a clip of its own, so that one can be filmed again alone."""

import re

from playwright.sync_api import Locator, Page

from tools.film.studio import Actor, Studio

LOGO = (
    '<svg viewBox="6 6 20 20"><path d="M7 8a1 1 0 0 1 1-1h7v11H7zM17 7h7a1 1 0 0 1 1 1v5h-8z'
    'M17 15h8v9a1 1 0 0 1-1 1h-7zM7 20h8v5H8a1 1 0 0 1-1-1z"/></svg>'
)
REPOSITORY = "github.com/TheBenBenJ/dashboard-kit"
PHONE_TEXT = "<main><h1>Aussi sur<br>ton téléphone</h1><p>En clair ou en sombre.</p></main>"
PHONES = '<i style="left:790px"></i><i style="left:1110px"></i>'
LINE_MS, LETTER_MS = 420, 45


def opening(studio: Studio) -> None:
    """The name, and the promise."""
    page = studio.card("")
    with studio.filming(page, "opening") as actor:
        promise = "Agenda, mails, budget, météo, actu et musique,<br>réunis sur un seul écran."
        page.evaluate(
            "body => { document.body.innerHTML = body }", f"<main>{LOGO}<h1>Ton Dashboard</h1><p>{promise}</p></main>"
        )
        actor.rest(3.2)


def terminal(studio: Studio) -> None:
    """One command, and the address it answers."""
    page = studio.card("<main><pre></pre></main>")
    answer = [
        "",
        "Ouvre cette adresse pour installer ton Dashboard :",
        "",
        f"  http://localhost:8787/#code={studio.code}",
        "",
        "IA trouvées ici : Claude Code. L'assistant te proposera de les brancher.",
    ]
    with studio.filming(page, "terminal") as actor:
        actor.rest(0.7)
        for letter in "$ ./install.sh":
            page.evaluate("letter => { document.querySelector('pre').textContent += letter }", letter)
            page.wait_for_timeout(LETTER_MS)
        actor.rest(0.4)
        for line in answer:
            page.evaluate("line => { document.querySelector('pre').textContent += `\\n${line}` }", line)
            page.wait_for_timeout(LINE_MS if line else 0)
        actor.rest(2)


def assistant(studio: Studio) -> None:
    """The first installation, question after question."""
    page = studio.context().new_page()
    page.goto(f"{studio.empty}#code={studio.code}")
    page.get_by_label("Choisis un mot de passe").fill("un mot de passe")
    page.get_by_role("button", name="Commencer").click()
    page.get_by_text("Bienvenue").first.wait_for()
    with studio.filming(page, "assistant") as actor:
        actor.say("Un assistant te guide pour l'installer")
        actor.rest(0.8)
        actor.write(page.get_by_label("Ton prénom"), "Alice")
        actor.press("Continuer")
        page.get_by_text("Que veux-tu voir ?").wait_for()
        actor.say("Choisis ce que tu veux y voir")
        actor.rest(1.4)
        actor.press("Continuer")
        _first_source(actor)
        _other_questions(actor)


def _first_source(actor: Actor) -> None:
    """The calendar, with its steps, up to the first reading."""
    page = actor.page
    actor.say("Pour chaque service, les étapes à suivre sont écrites")
    actor.rest(0.8)
    actor.line("Lien d'agenda")
    actor.rest(1.8)
    actor.write(page.get_by_label("Lien de l\u2019agenda"), "https://calendar.example/a")
    actor.press("Enregistrer")
    page.get_by_text("À jour").first.wait_for()
    actor.rest(0.8)
    actor.press("Continuer")


def _other_questions(actor: Actor) -> None:
    """The choice of each question goes by; the weather and the AI are plugged in."""
    page = actor.page
    actor.say("Plusieurs services au choix à chaque question")
    for question in ("Quelle boîte mail", "viennent tes comptes", "Quels journaux", "Où écoutes-tu", "Quel temps"):
        page.get_by_text(re.compile(re.escape(question))).first.wait_for()
        actor.rest(1)
        actor.press("Plus tard")
    page.get_by_text("Quelle IA veux-tu utiliser").first.wait_for()
    actor.say("Si une IA est déjà installée sur ton ordinateur, il la trouve")
    actor.rest(1)
    actor.press("Brancher")
    page.get_by_text("est branché").first.wait_for()
    actor.rest(1.6)


def day(studio: Studio) -> None:
    """The home page, from top to bottom."""
    page = studio.visit(studio.context())
    with studio.filming(page, "day") as actor:
        actor.say("Météo, rendez-vous, mails, tâches, dépenses : ta journée")
        actor.rest(2.4)
        bottom = page.evaluate("document.documentElement.scrollHeight - innerHeight")
        actor.scroll(min(bottom, 1500), 4)
        actor.rest(0.4)


def screens(studio: Studio) -> None:
    """The money, the news and the music."""
    page = studio.visit(studio.context())
    actor = Actor(page)
    actor.open("budget")
    page.wait_for_timeout(500)
    with studio.filming(page, "screens") as actor:
        for screen, caption in (
            ("budget", "Tes dépenses, triées toutes seules"),
            ("actu", "Les articles des journaux que tu as choisis"),
            ("musique", "Ce que tu écoutes, sur Spotify, Deezer ou Last.fm"),
        ):
            actor.open(screen)
            actor.say(caption)
            actor.rest(1.2)
            actor.scroll(330, 1.5)
            actor.rest(0.3)


def source(studio: Studio) -> None:
    """Another newspaper, from the card itself."""
    page = studio.visit(studio.context())
    Actor(page).open("actu")
    page.wait_for_timeout(600)
    with studio.filming(page, "source") as actor:
        actor.say("Ajoute ou change une source depuis le menu de chaque carte")
        actor.rest(0.6)
        actor.touch(page.locator(".rk-kebab:visible").first)
        actor.rest(0.7)
        actor.touch(page.locator(".rk-menu.ouvert").get_by_text("Choisir les sources"))
        actor.rest(1)
        sheet = page.locator(".rk-fiche")
        actor.touch(sheet.get_by_role("button", name="Ajouter une source"))
        actor.rest(0.6)
        actor.touch(sheet.get_by_text("Hacker News", exact=True).first)
        actor.rest(0.9)
        actor.touch(sheet.get_by_role("button", name="Enregistrer"))
        actor.rest(1.8)


def rhythm(studio: Studio) -> None:
    """How often each service is read."""
    page = studio.visit(studio.context())
    Actor(page).open("routines")
    page.wait_for_timeout(600)
    with studio.filming(page, "rhythm") as actor:
        actor.say("Règle la fréquence de mise à jour de chaque service")
        actor.rest(1)
        actor.choose(_frequency(page, "Gmail"), "Toutes les 15 min")
        actor.rest(0.7)
        actor.choose(_frequency(page, "Nantes"), "Toutes les 3 h")
        actor.rest(0.7)
        actor.choose(_frequency(page, "Bankin'"), "Personnalisée…")
        actor.rest(0.8)
        actor.choose(page.get_by_label("Rythme", exact=True), "À heures fixes")
        actor.rest(2)


def _frequency(page: Page, name: str) -> Locator:
    return page.get_by_label(f"Fréquence de {name}")


def routine(studio: Studio) -> None:
    """A routine, written with the words of the person."""
    page = studio.visit(studio.context())
    Actor(page).open("routines")
    page.wait_for_timeout(600)
    with studio.filming(page, "routine") as actor:
        actor.say("Demande à ton IA un résumé, à l'heure que tu veux")
        actor.press("Ajouter une routine")
        actor.rest(1.2)
        actor.line("Une routine à toi")
        actor.write(page.get_by_label("Nom", exact=True), "Avant de partir")
        actor.write(page.get_by_label("Consigne"), "Dis-moi ce que je dois emporter demain matin.")
        actor.rest(1.6)


def phone(studio: Studio) -> None:
    """The phone, light then dark: two clips, laid on `stage`."""
    for name, dark in (("phone-light", False), ("phone-dark", True)):
        page = studio.visit(studio.context(phone=True, dark=dark))
        with studio.filming(page, name, phone=True) as actor:
            actor.rest(1.2)
            actor.scroll(900, 2.4)
            actor.open("budget" if dark else "musique")
            actor.rest(1.2)
            actor.scroll(420, 1.6)
        studio.close()
    stage = studio.card(PHONES + PHONE_TEXT, "phones", still=True)
    stage.screenshot(path=studio.folder / "stage.png", omit_background=True)


def ending(studio: Studio) -> None:
    """What stays at home, and where to find it."""
    page = studio.card("")
    with studio.filming(page, "ending") as actor:
        text = f"Tes données et tes mots de passe restent sur ta machine.<br>{REPOSITORY}"
        page.evaluate(
            "body => { document.body.innerHTML = body }", f"<main>{LOGO}<h1>Installe le tien</h1><p>{text}</p></main>"
        )
        actor.rest(3.6)


SCENES = (opening, terminal, assistant, day, screens, source, rhythm, routine, phone, ending)
