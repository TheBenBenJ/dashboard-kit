"""`DashboardBuilder`: runs the build stages in order; each stage lives in its own module of this package."""

from __future__ import annotations

import datetime
import json

from build.context import DAY_DATA, WEB_DATA
from build.health_fitness import pacing_reading_designs, reading_subjects
from build.live_part import add_live_parts
from build.mail_reading import FAILURE_PATTERN, reading_to_handle, without_failures
from core.paths import migrate_legacy_layout

from . import bank, consistency, free_themes, inbox, news, output, sports, themes, tiles
from .output import Brief
from .shapes import ThemeDict


class DashboardBuilder:
    """Staged pipeline assembling `brief-data.json`, `brief.html`, and published HTML variants."""

    def __init__(self) -> None:
        self.free_themes: dict[str, ThemeDict] = {}
        self.direct_mail_note: str | None = None
        self.themes: list[ThemeDict] = []
        self.balances_loaded: bool = False
        self.pacing_state = themes.PacingState()

    def run(self) -> None:
        """Execute all build stages in order and write output artifacts."""
        bank.settle_new_budget()
        self.prepare_free_themes()
        self.enrich_inbox_theme()
        self.enrich_news_theme()
        self.enrich_sport_theme()
        self.enrich_missions_and_stadiums()
        self.attach_calendar_block()
        self.compute_pacing_state()
        self.assemble_themes()
        self.attach_bank_balances()
        self.attach_bank_movements()
        self.finalize_themes()
        brief = self.build_brief_document()
        self.attach_home_tiles(brief)
        self._reconcile_home(brief)
        briefs = self.merge_with_archives(brief)
        output.tell_services()
        self.render_and_publish(brief, briefs)

    def prepare_free_themes(self) -> None:
        """Normalize AI-generated themes from jour.json and strip technical failures."""
        self.free_themes = free_themes.prepare_free_themes()

    def enrich_inbox_theme(self) -> None:
        """Merge direct Gmail alerts, filter handled/ignored mails, attach domains, and create action tiles."""
        if "a-traiter" not in self.free_themes:
            return
        mailbox = self.free_themes["a-traiter"]
        handled = inbox.handled_mails()
        mailbox_json = json.dumps(mailbox, ensure_ascii=False)
        gmail_ko = (bool(FAILURE_PATTERN.search(mailbox_json)) and "mail" in mailbox_json.lower()) or not any(
            "gmail" in str(x).lower() for x in DAY_DATA.get("sources", [])
        )
        self._merge_direct_gmail(mailbox, gmail_ko)
        inbox.filter_handled_and_ignored(mailbox, handled)
        reading_to_handle(self.free_themes, self.direct_mail_note)
        inbox.attach_sender_domains(mailbox)
        inbox.create_action_tiles(mailbox)

    def _merge_direct_gmail(self, mailbox: ThemeDict, gmail_ko: bool) -> None:
        """Merge urgent reminders and parcels read directly via Gmail IMAP."""
        note = inbox.merge_direct_gmail(mailbox, gmail_ko)
        if note:
            self.direct_mail_note = note

    def enrich_news_theme(self) -> None:
        """Top up Actu link blocks with recent illustrated articles from Le Monde RSS."""
        news.enrich_news_theme(self.free_themes)

    def enrich_sport_theme(self) -> None:
        """Attach TV guide, sports feeds, official fixtures, standings, lineups, and odds."""
        sports.enrich_sport_theme(self.free_themes)

    def _attach_sports_feeds(self, foot: ThemeDict) -> None:
        """Build the sports news blocks of the Foot theme."""
        sports.attach_sports_feeds(foot)

    def enrich_missions_and_stadiums(self) -> None:
        """Populate direct Free-Work missions, attach stadium backdrops, and order Sport blocks."""
        sports.enrich_missions_and_stadiums(self.free_themes)

    def attach_calendar_block(self) -> None:
        """Attach the Apple Calendar agenda block to the 'a-traiter' theme."""
        free_themes.attach_calendar_block(self.free_themes)

    def compute_pacing_state(self) -> None:
        """Compute shared pacing, easy-pace HR, and daily recovery once for all themes."""
        self.pacing_state = themes.compute_pacing_state()

    def assemble_themes(self) -> None:
        """Build all configured themes in order plus auto-enabled server/media/admin tabs."""
        self.themes = themes.assemble_themes(self.free_themes)

    def attach_bank_balances(self) -> None:
        """Insert daily Bankin' account balances and the liquidity trend into the Budget tab."""
        self.balances_loaded = bank.attach_bank_balances(self.themes)

    def attach_bank_movements(self) -> None:
        """Insert last-24h Bankin' movements and alerts into the Budget tab."""
        bank.attach_bank_movements(self.themes, self.balances_loaded)

    def finalize_themes(self) -> None:
        """Run cross-theme post-processing: cleanup, club logos, reading icons, and pacing visuals."""
        by_id = {t["id"]: t for t in self.themes}
        without_failures(by_id)
        reading_to_handle(by_id)
        for block in next((t["blocs"] for t in self.themes if t["id"] == "foot"), []):
            if block.get("type") == "analyse":
                block["clubs"] = True
        reading_subjects(self.themes)
        pacing_reading_designs(self.themes)
        add_live_parts(self.themes)

    def build_brief_document(self) -> Brief:
        """Construct the top-level daily brief dictionary with home KPIs, timeline, and agenda grid."""
        return output.build_brief_document(self.themes)

    def attach_home_tiles(self, brief: Brief) -> None:
        """Append reminders, sorting alerts, car deadlines, and daily knowledge to the home tiles."""
        tiles.attach_home_tiles(brief, now=datetime.datetime.now(), quotes_updated_at=WEB_DATA.get("genere_a"))

    def _reconcile_home(self, brief: Brief) -> None:
        """Reconcile and deduplicate the three home sections (À faire, Aujourd'hui, Tâches)."""
        handled = inbox.handled_mails()
        consistency.reconcile_home_items(brief, handled_mails=handled)

    def merge_with_archives(self, brief: Brief) -> list[Brief]:
        """Merge today's brief with archived days, normalizing sub-tabs and pruning archive bloat."""
        return output.merge_with_archives(brief)

    def render_and_publish(self, brief: Brief, briefs: list[Brief]) -> None:
        """Write brief-data.json + brief.html and publish static variants."""
        output.render_and_publish(brief, briefs, self.themes)


def main() -> None:
    """Run the full dashboard build pipeline."""
    migrate_legacy_layout()
    DashboardBuilder().run()
