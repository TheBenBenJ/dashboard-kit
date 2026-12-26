#!/usr/bin/env python3
"""Freeze the points of the deterministic readings (mails, sport, news).

python3 -I tests/test_dto_fallback_points.py
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from write_brief_parts import fallbacks  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


def _point(tone: str, title: str, text: str) -> dict[str, str]:
    """The expected wire form of a point."""
    return {"ton": tone, "titre": title, "texte": text}


class FallbackPointsTest(unittest.TestCase):
    """Every point writes `ton`, `titre`, `texte`, in this order and nothing else."""

    def _assert_points(self, reading: dict[str, Any], *points: dict[str, str]) -> None:
        self.assertEqual(_wire(reading["points"]), _wire(list(points)))

    def test_sport(self) -> None:
        """Next match, last match and tonight."""
        rennes = {
            "prochain": {"affiche": "Rennes - Lyon", "quand": "samedi, 21 h", "chaine": "Ligue 1+"},
            "dernier": {"affiche": "Nice - Rennes", "score": "0-2", "date": "20 novembre"},
        }
        self._assert_points(
            fallbacks.fallback_sports_summary(rennes, [{}, {}]),
            _point("info", "Prochain match.", "Rennes - Lyon, samedi, 21 h, sur Ligue 1+."),
            _point("info", "Dernier match.", "Nice - Rennes 0-2, le 20 novembre."),
            _point("info", "Ce soir.", "2 matchs au programme des paris du soir."),
        )
        rennes["prochain"]["chaine"] = ""
        points = fallbacks.fallback_sports_summary(rennes, [])["points"]
        self.assertEqual(points[0]["texte"], "Rennes - Lyon, samedi, 21 h.")

    def test_sport_without_match(self) -> None:
        """No match at all: one quiet point."""
        self._assert_points(
            fallbacks.fallback_sports_summary({}, []),
            _point("info", "Calme.", "Pas de match de l'équipe suivie cette semaine."),
        )

    def test_news(self) -> None:
        """The first headline of France and of the world, or one quiet point."""
        sections = {"France": [{"titre": "Un titre"}, {"titre": "Deux"}], "Monde": [{"titre": "Ailleurs"}]}
        self._assert_points(
            fallbacks.fallback_news_summary(sections),
            _point("info", "France.", "Un titre"),
            _point("info", "Monde.", "Ailleurs"),
        )
        self._assert_points(fallbacks.fallback_news_summary({}), _point("info", "Calme.", "Peu de titres ce matin."))

    def test_mails(self) -> None:
        """An urgent mail is an alert; no mail, one reassuring point."""
        items = [
            {"priorite": "haute", "expediteur": "La Poste", "action": "Retirer le colis."},
            {"priorite": "basse", "expediteur": "Mairie", "action": "Lire."},
        ]
        self._assert_points(
            fallbacks.fallback_action_summary(items),
            _point("alerte", "La Poste.", "Retirer le colis."),
            _point("info", "Mairie.", "Lire."),
        )
        self._assert_points(
            fallbacks.fallback_action_summary([]),
            _point("bon", "Rien en attente.", "Aucun mail ne demande de geste aujourd'hui."),
        )


if __name__ == "__main__":
    unittest.main()
