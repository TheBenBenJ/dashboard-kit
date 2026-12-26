#!/usr/bin/env python3
"""Offline unit tests for `core.models` wire-JSON serialization."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.models import (  # noqa: E402
    ActionTile,
    AgendaBlock,
    AnalysisBlock,
    AnalysisPoint,
    AreaBlock,
    AreaMarker,
    BarsBlock,
    BarSeries,
    BreakdownBlock,
    ChartSegment,
    DeadlineItem,
    DeadlinesBlock,
    DonutBlock,
    FileCard,
    FileFolder,
    FilesBlock,
    KpiBlock,
    KpiItem,
    LineBlock,
    LinesBlock,
    LineSeries,
    LinkItem,
    LinksBlock,
    MilestoneItem,
    MilestonesBlock,
    NoteBlock,
    QuotesBlock,
    SimpleBlock,
    TableBlock,
    TableColumn,
    Theme,
    TvBlock,
    TvDay,
    TwoColumnBlock,
)


class TestCoreModels(unittest.TestCase):
    """Wire JSON of the core models, optional fields and key order included."""

    def test_theme_omits_optional_fields_unless_explicit(self) -> None:
        minimal = Theme(id="courses", title="Courses", blocks=[NoteBlock("Test")]).to_dict()
        self.assertEqual(
            minimal,
            {"id": "courses", "titre": "Courses", "blocs": [{"type": "note", "texte": "Test"}]},
        )

        admin_tab = Theme(
            id="tickets",
            title="Tickets",
            summary=None,
            admin=True,
            questions=2,
            blocks=[SimpleBlock("tickets_kanban")],
        ).to_dict()
        self.assertEqual(
            admin_tab,
            {
                "id": "tickets",
                "titre": "Tickets",
                "resume": None,
                "admin": True,
                "questions": 2,
                "blocs": [{"type": "tickets_kanban"}],
            },
        )

    def test_analysis_and_kpi_blocks(self) -> None:
        """The analysis and KPI blocks write their wire keys in order."""
        analysis = AnalysisBlock(
            eyebrow="Lecture",
            title="Titre",
            points=[
                AnalysisPoint(
                    tone="bon",
                    title="Avancement.",
                    value="12 000 €",
                    subtitle="sous-titre",
                    brand="URSSAF",
                    text="Texte complet.",
                )
            ],
            hide_in_section=True,
        ).to_dict()
        self.assertEqual(
            analysis,
            {
                "type": "analyse",
                "sur_titre": "Lecture",
                "titre": "Titre",
                "points": [
                    {
                        "ton": "bon",
                        "titre": "Avancement.",
                        "valeur": "12 000 €",
                        "sous": "sous-titre",
                        "marque": "URSSAF",
                        "texte": "Texte complet.",
                    }
                ],
                "masque_rubrique": True,
            },
        )

        kpis = KpiBlock(
            items=[KpiItem(label="Net", value="65 %", note="en moyenne", icon="euro", tint="cat-1", brand="Revolut")],
            hide_in_section=True,
        ).to_dict()
        self.assertEqual(
            kpis,
            {
                "type": "kpis",
                "items": [
                    {
                        "libelle": "Net",
                        "valeur": "65 %",
                        "note": "en moyenne",
                        "ico": "euro",
                        "teinte": "cat-1",
                        "marque": "Revolut",
                    }
                ],
                "masque_rubrique": True,
            },
        )

    def test_chart_blocks_and_two_column_container(self) -> None:
        """The donut and other chart blocks, and the two-column container, write their wire keys."""
        donut = DonutBlock(
            title="CA",
            subtitle="HT",
            unit="€",
            total=100,
            center="50 %",
            center_sub="de l'année",
            segments=[ChartSegment("Facturé", 50, "serie-1")],
        )
        breakdown = BreakdownBlock(
            title="Répartition",
            decimals=0,
            unit="€",
            segments=[ChartSegment("Net", 60, "cat-3")],
            note="Note",
        )
        two_col = TwoColumnBlock(blocks=[donut, breakdown]).to_dict()
        self.assertEqual(two_col["type"], "deux")
        self.assertEqual(two_col["blocs"][0]["type"], "anneau")
        self.assertEqual(two_col["blocs"][0]["segments"], [{"nom": "Facturé", "valeur": 50, "couleur": "serie-1"}])
        self.assertEqual(two_col["blocs"][1]["decimales"], 0)

        bars = BarsBlock(
            title="CA HT",
            categories=["janv", "févr"],
            series=[BarSeries("CA", "serie-1", [100, 200])],
            forecast_from=1,
            unit="€",
        ).to_dict()
        self.assertEqual(bars["previsionnel_depuis"], 1)
        self.assertEqual(bars["series"], [{"nom": "CA", "couleur": "serie-1", "valeurs": [100, 200]}])

        line = LineBlock(title="Épargne", points=[["janv", 1000]], forecast_from=None).to_dict()
        self.assertIn("previsionnel_depuis", line)
        self.assertIsNone(line["previsionnel_depuis"])

        lines = LinesBlock(
            title="ETF vs Crypto",
            reference=100,
            series=[LineSeries("ETF", "cat-4", [["2026-01-01", 100]])],
        ).to_dict()
        self.assertEqual(lines["repere"], 100)
        self.assertEqual(lines["series"][0]["nom"], "ETF")

    def test_bars_block_writes_every_wire_key_in_a_fixed_order(self) -> None:
        full = BarsBlock(
            title="T",
            categories=["a"],
            series=[BarSeries("S", "c", [1])],
            values=[1, None],
            subtitle="sub",
            unit="u",
            orientation="h",
            as_numbers=True,
            infos=["i"],
            notes=["n"],
            note="note",
            forecast_from=None,
            stacked=True,
            reference=0,
            reference_label="r",
            missing=[0],
            missing_label="m",
            estimated=[1],
        ).to_dict()
        self.assertEqual(
            list(full),
            [
                "type", "orientation", "en_chiffres", "titre", "sous_titre", "unite", "categories", "manquants",
                "manquant_libelle", "series", "valeurs", "infos", "notes", "previsionnel_depuis", "empile", "repere",
                "repere_libelle", "estimes", "note",
            ],
        )  # fmt: skip
        self.assertEqual(full["repere"], 0)
        self.assertIsNone(full["previsionnel_depuis"])
        self.assertEqual(
            BarsBlock(title="T", categories=[]).to_dict(), {"type": "barres", "titre": "T", "categories": []}
        )

    def test_table_links_deadlines_milestones_and_quotes(self) -> None:
        """The table, links, deadlines, milestones and quotes blocks write their wire keys."""
        table = TableBlock(
            title="Trimestres",
            columns=[TableColumn("Trimestre"), TableColumn("CA", numeric=True)],
            rows=[["T1", "10 000 €"]],
            fixed=True,
        ).to_dict()
        self.assertEqual(
            table,
            {
                "type": "table",
                "titre": "Trimestres",
                "fixe": True,
                "colonnes": [{"libelle": "Trimestre"}, {"libelle": "CA", "num": True}],
                "lignes": [["T1", "10 000 €"]],
            },
        )

        links = LinksBlock(
            style="offres",
            title="Offres",
            items=[LinkItem(title="Dev PHP", url="https://example.com", bullets=["Rennes"])],
            empty_text="Rien",
        ).to_dict()
        self.assertEqual(links["style"], "offres")
        self.assertEqual(links["items"][0]["puces"], ["Rennes"])

        deadlines = DeadlinesBlock(
            title="Prélèvements",
            horizon=60,
            items=[DeadlineItem("URSSAF", "500 €", 500, 10, "10 nov.", date="2026-11-10")],
        ).to_dict()
        self.assertEqual(deadlines["items"][0]["date_libelle"], "10 nov.")

        milestones = MilestonesBlock(
            title="Jalons",
            items=[
                MilestoneItem(
                    date="2026-11-25",
                    when="mer. 25 nov.",
                    title="Drive",
                    detail="24 articles",
                    category="carrefour",
                    state="a_faire",
                    in_text="dans 2 jours",
                )
            ],
        ).to_dict()
        self.assertEqual(milestones["items"][0]["dans"], "dans 2 jours")

        quotes = QuotesBlock(title="Plans", items=[{"nom": "BTC"}]).to_dict()
        self.assertEqual(quotes, {"type": "cours", "titre": "Plans", "items": [{"nom": "BTC"}]})

    def test_area_block(self) -> None:
        """The area block writes its series and markers."""
        area = AreaBlock(
            title="Capital restant dû",
            subtitle="Mois par mois",
            unit="€",
            categories=["janv. 2026"],
            x_labels=[[0, "M1"]],
            markers=[AreaMarker(index=0, label="Aujourd'hui", accent=True)],
            series=[BarSeries("Prêt", "serie-1", [100000])],
        ).to_dict()
        self.assertEqual(area["type"], "aires")
        self.assertEqual(area["reperes"], [{"i": 0, "libelle": "Aujourd'hui", "accent": True}])

    def test_files_block(self) -> None:
        """The files block writes its file cards."""
        card = FileCard(
            name="2026-01-01 EDF - Facture",
            title="Facture",
            issuer="EDF",
            date_from_name="2026-01-01",
            folder="Logement",
            path_label="Logement",
            url="/documents/facture.pdf",
            file_type="pdf",
            size_label="120 Ko",
            modified_iso="2026-01-02",
            mtime=12345.0,
        )
        pinned = card.as_pinned("Dernière facture")
        files_block = FilesBlock(
            title="iCloud Drive",
            pinned=[pinned],
            folders=[FileFolder(name="Logement", recent_iso="2026-01-02", files=[card])],
            note="Note",
        ).to_dict()
        self.assertEqual(files_block["type"], "papiers")
        self.assertEqual(files_block["epingles"][0]["libelle"], "Dernière facture")
        self.assertNotIn("mtime", files_block["dossiers"][0]["fichiers"][0])
        self.assertEqual(files_block["dossiers"][0]["nb"], 1)

    def test_tv_block(self) -> None:
        """The TV block writes its days."""
        tv = TvBlock(
            title="Sport à la télé",
            subtitle="Directs",
            days=[TvDay("2026-11-23", "Aujourd'hui", [{"titre": "Rennes / Lyon"}])],
            note="Guide TV",
        ).to_dict()
        self.assertEqual(tv["type"], "tv")
        self.assertEqual(tv["jours"][0]["libelle"], "Aujourd'hui")

    def test_agenda_block(self) -> None:
        """The agenda block writes its empty text and note."""
        agenda = AgendaBlock(title="Agenda", days=[], empty_text="Rien", note=None).to_dict()
        self.assertEqual(agenda, {"type": "agenda", "titre": "Agenda", "jours": [], "vide": "Rien", "note": None})

    def test_action_tile(self) -> None:
        """An action tile writes its wire keys."""
        tile = ActionTile(
            theme="a-traiter",
            ref="m-01",
            section="Mail",
            title="Facture",
            reason="À payer",
            priority="haute",
            auto=True,
        ).to_dict()
        self.assertEqual(
            tile,
            {
                "theme": "a-traiter",
                "ref": "m-01",
                "rubrique": "Mail",
                "titre": "Facture",
                "motif": "À payer",
                "priorite": "haute",
                "auto": True,
            },
        )


if __name__ == "__main__":
    unittest.main()
