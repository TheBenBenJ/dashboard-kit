#!/usr/bin/env python3
"""Tests for `build_pipeline.consistency.reconcile_home_items`.

Offline, no network, no clock. Tests the four reconciliation rules:
1. Checked tasks (``fait`` is ``True``) are removed from tiles by matching ``ref`` to ``cle``.
2. Handled mails (``mails.traites``) are excluded from tiles by cross-referencing through themes.
3. Duplicates across ``tuiles``, ``semaine``, and ``taches_semaine`` are deduplicated.
4. ``a-traiter`` tiles with ``ref`` must point to existing items (``cle``, ``id``, or ``items[].id``).

python3 -I tests/test_home_consistency.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from build_pipeline import consistency  # noqa: E402


class ReconcileHomeItemsTests(unittest.TestCase):
    """Test the reconciliation function with various scenarios."""

    def _make_brief(
        self,
        tiles=None,
        semaine_items=None,
        tache_items=None,
        themes=None,
        handled_mails=None,
    ) -> dict:
        """Create a minimal brief with all three sections."""
        brief: dict[str, Any] = {
            "tuiles": tiles or [],
            "semaine": {"jours": semaine_items or []},
            "taches_semaine": {"items": tache_items or []},
        }
        if handled_mails is not None:
            brief["mails"] = {"traites": handled_mails}
        if themes is not None:
            brief["themes"] = themes
        return brief

    def _make_theme_item(self, item_id: str, cle: str, titre: str) -> dict:
        """Create a theme item block entry with both id and cle."""
        return {"id": item_id, "cle": cle, "titre": titre}

    def _make_a_traiter_tile(self, ref: str, titre: str, rubrique: str = "Mail") -> dict:
        """Create an a-traiter tile referencing a theme item."""
        return {
            "titre": titre,
            "ref": ref,
            "theme": "a-traiter",
            "rubrique": rubrique,
        }

    def _make_task(
        self,
        cle: str,
        libelle: str,
        fait: bool,
    ) -> dict:
        """Create a WeekTaskItem with all wire keys."""
        return {
            "cle": cle,
            "libelle": libelle,
            "fait": fait,
            "auto": False,
            "supprimable": True,
            "ponctuelle": False,
        }

    def test_empty_sections(self):
        """Reconcile on an empty brief does nothing."""
        brief = self._make_brief()
        result = consistency.reconcile_home_items(brief)
        self.assertIs(result, brief)
        self.assertEqual(brief["tuiles"], [])
        self.assertEqual(brief["semaine"]["jours"], [])
        self.assertEqual(brief["taches_semaine"]["items"], [])

    def test_checked_task_removed_by_matching_cle(self):
        """When a tile's ref matches a checked task's cle, the tile is removed."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Rendez-vous médecin", "ref": "task-1", "theme": "a-traiter"},
                {"titre": "Paiement loyer", "ref": "tile-2", "theme": "finances"},
            ],
            tache_items=[
                self._make_task("task-1", "Rendez-vous médecin", True),
                self._make_task("task-2", "Acheter pain", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "tile-2")

    def test_checked_task_not_removed_when_unchecked(self):
        """A task with fait=False does not cause its tile to be removed."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Rendez-vous médecin", "ref": "task-1", "theme": "a-traiter"},
            ],
            tache_items=[
                self._make_task("task-1", "Rendez-vous médecin", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "task-1")

    def test_taches_semaine_none_does_not_crash(self):
        """When taches_semaine is None, no crash occurs."""
        brief = {"tuiles": [{"titre": "Rien", "theme": "info"}]}
        result = consistency.reconcile_home_items(brief)
        self.assertIs(result, brief)
        self.assertEqual(len(result["tuiles"]), 1)

    def test_semaine_none_does_not_crash(self):
        """When semaine is None, no crash occurs."""
        brief = {"tuiles": [], "semaine": None}
        result = consistency.reconcile_home_items(brief)
        self.assertIs(result, brief)

    def test_dedup_by_title_in_semaine(self):
        """A tile duplicating a semaine marker by title is dropped."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Réunion projet", "ref": "tile-1"},
                {"titre": "Paiement loyer", "ref": "tile-2"},
            ],
            semaine_items=[
                {
                    "date": "2026-11-26",
                    "nom": "Mercredi",
                    "num": 25,
                    "auj": False,
                    "marques": [
                        {
                            "cat": "agenda",
                            "titre": "Réunion projet",
                            "detail": "Préparer docs",
                            "theme": "agenda",
                            "heure": "14:00",
                        },
                    ],
                },
            ],
        )
        consistency.reconcile_home_items(brief)
        titles = [t["titre"] for t in brief["tuiles"]]
        self.assertNotIn("Réunion projet", titles)
        self.assertIn("Paiement loyer", titles)

    def test_dedup_by_title_in_taches(self):
        """A tile duplicating a tache by libelle is dropped."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Relire le budget", "ref": "tile-1"},
                {"titre": "Autre chose", "ref": "tile-2"},
            ],
            tache_items=[
                self._make_task("tache-1", "Relire le budget", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        titles = [t["titre"] for t in brief["tuiles"]]
        self.assertNotIn("Relire le budget", titles)
        self.assertIn("Autre chose", titles)

    def test_dedup_strips_accents(self):
        """Accents in titles are stripped for dedup comparison."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Reunion projet", "ref": "tile-1"},
                {"titre": "Autre", "ref": "tile-2"},
            ],
            tache_items=[
                self._make_task("tache-1", "Réunion projet", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        titles = [t["titre"] for t in brief["tuiles"]]
        self.assertNotIn("Reunion projet", titles)
        self.assertIn("Autre", titles)

    def test_dedup_collapses_multiple_spaces(self):
        """Multiple internal spaces are collapsed for dedup comparison."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Réunion  projet", "ref": "tile-1"},
                {"titre": "Autre", "ref": "tile-2"},
            ],
            tache_items=[
                self._make_task("tache-1", "Réunion projet", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        titles = [t["titre"] for t in brief["tuiles"]]
        self.assertNotIn("Réunion  projet", titles)
        self.assertIn("Autre", titles)

    def test_a_traiter_tile_with_valid_ref_kept(self):
        """A tile with a-traiter + ref pointing to an existing task cle is kept."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Rendez-vous médecin", "ref": "task-1", "theme": "a-traiter"},
            ],
            tache_items=[
                self._make_task("task-1", "Rendez-vous médecin", False),
            ],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "task-1")

    def test_a_traiter_tile_with_orphan_ref_removed(self):
        """A tile with a-traiter + ref pointing to no existing item is removed."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Action orpheline", "ref": "ghost-ref", "theme": "a-traiter"},
            ],
            tache_items=[],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 0)

    def test_a_traiter_ref_points_to_items_block(self):
        """An a-traiter tile ref matching an items[].id in themes is valid."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Mail urgent", "ref": "mail-123", "theme": "a-traiter", "rubrique": "Mail"},
            ],
            themes=[
                {
                    "id": "a-traiter",
                    "blocs": [
                        {
                            "type": "items",
                            "items": [
                                {
                                    "id": "mail-123",
                                    "cle": "mail:urgent",
                                    "titre": "Mail urgent",
                                },
                            ],
                        },
                    ],
                },
            ],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)

    def test_handled_mail_tile_removed(self):
        """A tile whose ref matches a handled mail's cle is removed.

        The handled mail has ``cle`` (e.g. ``mail:old``). The tile's ``ref`` points
        to ``items[].id``. We cross-reference through themes: items have both ``id``
        and ``cle``, so we map ``id -> cle`` and match against handled ``cle`` values.
        """
        brief = self._make_brief(
            tiles=[
                self._make_a_traiter_tile("mail-999", "Mail ancien"),
                self._make_a_traiter_tile("mail-888", "Mail non traité"),
            ],
            themes=[
                {
                    "id": "a-traiter",
                    "blocs": [
                        {
                            "type": "items",
                            "items": [
                                self._make_theme_item("mail-999", "mail:old", "Mail ancien"),
                                self._make_theme_item("mail-888", "mail:new", "Mail non traité"),
                            ],
                        },
                    ],
                },
            ],
            handled_mails=[
                {"cle": "mail:old", "date": "2026-11-25", "expediteur": "old@example.com"},
            ],
        )
        handled = [
            {"cle": "mail:old", "date": "2026-11-25", "expediteur": "old@example.com"},
        ]
        consistency.reconcile_home_items(brief, handled_mails=handled)
        refs = [t.get("ref") for t in brief["tuiles"]]
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(refs, ["mail-888"])

    def test_handled_mail_tile_kept_when_cle_does_not_match(self):
        """A tile whose item cle does not match any handled cle is kept."""
        brief = self._make_brief(
            tiles=[
                self._make_a_traiter_tile("mail-888", "Mail non traité"),
            ],
            themes=[
                {
                    "id": "a-traiter",
                    "blocs": [
                        {
                            "type": "items",
                            "items": [
                                self._make_theme_item("mail-888", "mail:new", "Mail non traité"),
                            ],
                        },
                    ],
                },
            ],
            handled_mails=[
                {"cle": "mail:old", "date": "2026-11-25", "expediteur": "old@example.com"},
            ],
        )
        handled = [
            {"cle": "mail:old", "date": "2026-11-25", "expediteur": "old@example.com"},
        ]
        consistency.reconcile_home_items(brief, handled_mails=handled)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "mail-888")

    def test_handled_mails_none_does_not_crash(self):
        """When handled_mails is None, no crash occurs."""
        brief = {"tuiles": [{"titre": "Rien", "theme": "info"}]}
        result = consistency.reconcile_home_items(brief)
        self.assertIs(result, brief)

    def test_tile_without_ref_is_kept(self):
        """A tile without ref (no a-traiter) is not affected by validation."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Info marché", "theme": "info"},
                {"titre": "Info calendrier", "ref": "tile-1"},
            ],
            tache_items=[],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 2)

    def test_non_a_traiter_tile_with_invalid_ref_kept(self):
        """A non-a-traiter tile is not dropped even with an invalid ref."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Finances", "ref": "fake-ref", "theme": "finances"},
            ],
            tache_items=[],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)

    def test_checked_task_removes_tile_by_cle(self):
        """A checked task (fait=True) removes the tile whose ref matches its cle."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Rendez-vous médecin", "ref": "task-1", "theme": "a-traiter"},
                {"titre": "Paiement loyer", "ref": "tile-2"},
            ],
            tache_items=[
                self._make_task("task-1", "Rendez-vous médecin", True),
            ],
        )
        consistency.reconcile_home_items(brief)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "tile-2")

    def test_multiple_handled_mails_all_removed(self):
        """All tiles whose items match handled cle values are removed."""
        brief = self._make_brief(
            tiles=[
                self._make_a_traiter_tile("mail-111", "Mail 1"),
                self._make_a_traiter_tile("mail-222", "Mail 2"),
                self._make_a_traiter_tile("mail-333", "Mail 3"),
            ],
            themes=[
                {
                    "id": "a-traiter",
                    "blocs": [
                        {
                            "type": "items",
                            "items": [
                                self._make_theme_item("mail-111", "mail:handled1", "Mail 1"),
                                self._make_theme_item("mail-222", "mail:handled2", "Mail 2"),
                                self._make_theme_item("mail-333", "mail:other", "Mail 3"),
                            ],
                        },
                    ],
                },
            ],
            handled_mails=[
                {"cle": "mail:handled1", "date": "2026-11-25"},
                {"cle": "mail:handled2", "date": "2026-11-24"},
            ],
        )
        handled = [
            {"cle": "mail:handled1", "date": "2026-11-25"},
            {"cle": "mail:handled2", "date": "2026-11-24"},
        ]
        consistency.reconcile_home_items(brief, handled_mails=handled)
        refs = [t.get("ref") for t in brief["tuiles"]]
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(refs, ["mail-333"])

    def test_no_crash_when_themes_is_none(self):
        """When themes is None, handled mail removal is a no-op (no cross-ref possible)."""
        brief: dict[str, Any] = {
            "tuiles": [{"titre": "Info marché", "theme": "info", "ref": "tile-1"}],
            "themes": None,
        }
        result = consistency.reconcile_home_items(
            brief,
            handled_mails=[{"cle": "mail:old", "date": "2026-11-25"}],
        )
        self.assertIs(result, brief)
        self.assertEqual(len(brief["tuiles"]), 1)
        self.assertEqual(brief["tuiles"][0]["ref"], "tile-1")

    def test_no_crash_when_themes_has_no_items_blocks(self):
        """When themes have no items blocks, handled mail removal is a no-op."""
        brief = self._make_brief(
            tiles=[
                {"titre": "Info marché", "theme": "info", "ref": "tile-1"},
            ],
            themes=[
                {"id": "budget", "blocs": [{"type": "kpis", "items": []}]},
            ],
        )
        handled = [
            {"cle": "mail:old", "date": "2026-11-25"},
        ]
        consistency.reconcile_home_items(brief, handled_mails=handled)
        self.assertEqual(len(brief["tuiles"]), 1)


if __name__ == "__main__":
    unittest.main()
