#!/usr/bin/env python3
"""Characterization of hand-built wire dicts moved to dataclasses.

Each scenario serializes the shapes with `json.dumps` WITHOUT sorting the keys, so the frozen text pins the keys,
their insertion order, the optional keys left out and the values. The texts in `GOLDEN` were captured on the code as
it was before the dataclasses replaced the literal dicts (commit 9a9284d); they must not change. Offline: no network,
no subprocess, nothing written outside a temporary folder.

python3 -I tests/test_wire_shapes_characterization.py
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api.home import batteries as home_batteries  # noqa: E402
from api.home import kit as home_kit  # noqa: E402
from collectors import garmin, strava  # noqa: E402
from collectors.sports.lineups import press  # noqa: E402
from core import batteries, dates_fr, lfp  # noqa: E402
from write_brief_parts import bank_section, mail_rules, news_pipeline, sports_pipeline, sports_section  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402


def wire(value: object) -> str:
    """The JSON text of a value, keys in insertion order."""
    return json.dumps(value, ensure_ascii=False)


BLUETOOTH_DEVICES = [
    (
        "AirPods",
        {
            "device_minorType": "Headphones",
            "device_batteryLevelLeft": "80 %",
            "device_batteryLevelRight": "70 %",
            "device_batteryLevelCase": "50 %",
        },
        True,
    ),
    ("Magic Keyboard", {"device_minorType": "Keyboard"}, True),
    ("Manette", {"device_minorType": "Gamepad", "device_batteryLevelMain": "40"}, False),
    ("Souris", {"device_minorType": "Mouse"}, False),
    ("Inconnu", {"device_minorType": "Speaker"}, True),
]


def bluetooth_rows(module: Any) -> str:
    """Bluetooth device rows parsed by the batteries module, as a JSON string."""
    hid = {"Magic Keyboard": {"niveau": 91, "charge": True}}
    accessories = {"Souris": {"niveau": 12}}
    return wire(
        [
            module._parse_bt_device(name, values, connected, hid, accessories)
            for name, values, connected in BLUETOOTH_DEVICES
        ]
    )


def bank_alerts() -> str:
    """Bank alert wire shape, as a JSON string."""
    alerts = [
        {"compte": "Courant", "banque": "CIC Ouest", "solde": -12.5, "type": "negatif"},
        {"compte": "Joint", "solde": -480.0, "type": "decouvert"},
        {"compte": "Courant", "banque": "CIC Ouest", "solde": -40.0, "type": "decouvert"},
    ]
    return wire([bank_section.latest_alert_rows(alerts), bank_section.latest_alert_rows(alerts[:1])])


def rule_triage() -> str:
    """Rule-based mail triage wire shape, as a JSON string."""
    mail = {"de": "Free", "adresse": "a@free.fr", "objet": "Relance facture " + "x" * 120, "quand": "lun."}
    return wire(
        [
            mail_rules.classify_by_rules({**mail, "categorie": "relance", "extrait": "Payez " * 80}),
            mail_rules.classify_by_rules({**mail, "categorie": "colis"}),
            mail_rules.classify_by_rules({**mail, "categorie": "autre"}),
        ]
    )


def upcoming_matches() -> str:
    """Upcoming league match wire shape, as a JSON string."""
    ctx = RunContext(now=datetime.datetime(2026, 11, 25, 9, 0), config={}, cache={}, previous_day={})
    home = {
        "date": "2026-11-28",
        "heure": "21:05",
        "domicile": {"court": "Rennes"},
        "exterieur": {"court": "Lille"},
        "chaines": ["Ligue 1+", "beIN"],
    }
    away = {"date": "2026-11-26", "heure": "19:00", "domicile": {"court": "Lens"}, "exterieur": {"court": "Rennes"}}
    cup = {
        "coup_envoi": "2026-12-02T20:45:00+01:00",
        "ligue": "fra.coupe_de_france",
        "domicile": {"nom": "Stade Rennais", "id": "-"},
        "exterieur": {"nom": "Brest", "id": "x"},
    }
    return wire(
        [
            sports_pipeline._upcoming_league_match(ctx, home),
            sports_pipeline._upcoming_league_match(ctx, away),
            sports_pipeline._next_cup_match(cup),
            sports_pipeline._next_cup_match({**cup, "ligue": "unknown", "competition": "Trophée"}),
        ]
    )


def last_league_matches() -> str:
    """Last league match wire shape, as a JSON string."""
    ctx = RunContext(now=datetime.datetime(2026, 11, 25, 9, 0), config={}, cache={}, previous_day={})
    played = {
        "date": "2026-11-22",
        "domicile": {"court": "Rennes", "score": 2},
        "exterieur": {"court": "Nice", "score": 1},
        "journee": 13,
    }
    away = {
        "date": "2026-11-24",
        "domicile": {"court": "PSG", "score": 0},
        "exterieur": {"court": "Rennes", "score": 0},
    }
    return wire([sports_pipeline._last_league_match(ctx, played), sports_pipeline._last_league_match(ctx, away)])


def accessory_states() -> str:
    """HomeKit accessory state wire shape, as a JSON string."""

    def read(outcome: object, output: str | None = None) -> Any:
        with tempfile.TemporaryDirectory() as folder:

            def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                if isinstance(outcome, BaseException):
                    raise outcome
                if output is not None:
                    Path(cmd[cmd.index("--output-path") + 1]).write_text(output, encoding="utf-8")
                code, stderr = outcome  # type: ignore[misc]
                return subprocess.CompletedProcess(cmd, code, stdout="", stderr=stderr)

            with mock.patch.object(home_kit.subprocess, "run", fake_run):
                return home_kit.read_accessory_state("Lampe/salon", folder)

    answers = [
        read(subprocess.TimeoutExpired("shortcuts", 1)),
        read(OSError("no shortcuts")),
        read((1, "line\nError: Accessory unreachable\n")),
        read((0, ""), ""),
        read((0, ""), "Oui"),
        read((0, ""), "off"),
        read((0, ""), "0,0"),
        read((0, ""), "2.5"),
        read((0, ""), "peut-être " * 10),
    ]
    with mock.patch.object(home_kit, "is_accessory_online", return_value=False):
        answers.append(home_kit.read_accessory_state("Lampe", "/nonexistent", {"port": 1}))
    return wire(answers)


def press_elevens() -> str:
    """Press lineup wire shape, as a JSON string."""
    body = "x" * press.PRESS_ARTICLE_MIN_CHARS
    lines = [["A", "B", "C", "D"], ["E", "F", "G"], ["H", "I", "J"]]
    answer = {"onze_annonce": True, "lignes": [*lines, []], "sources": ["L'Équipe", " ", "OF", "Le Parisien", "X"]}
    with (
        mock.patch.object(press, "_ask_press_model", side_effect=[{}, answer, answer]),
        mock.patch.object(press, "_regroup_by_position", side_effect=lambda rows, squad: rows),
        mock.patch.object(press, "_is_plausible_eleven", side_effect=[False, True]),
    ):
        return wire([press.press_eleven(text, [], None, []) for text in ("court", body, body, body)])


def bank_sections() -> str:
    """Bank section wire shape, as a JSON string."""
    movements = [
        {"date": "2026-11-24", "compte": "Courant", "banque": "CIC Ouest", "libelle": "Loyer", "montant": -700.0},
        {"date": "2026-11-24", "compte": "Joint", "libelle": "Salaire", "categorie": "Revenus", "montant": 2100.5},
    ]
    alerts = [{"compte": f"C{index}", "solde": -10.0 * index, "type": "decouvert"} for index in range(5)]
    return wire([bank_section.build_bank_section(movements, alerts), bank_section.build_bank_section([], [])])


def match_blocks() -> str:
    """Match block wire shape, as a JSON string."""
    fixture = {
        "date": "2026-11-28",
        "heure": "21:05",
        "quand": "sam. 28 nov.",
        "domicile": "Rennes",
        "exterieur": "Lille",
        "suivie_domicile": False,
        "competition": "Ligue 1",
        "extra": "ignored",
    }
    return wire(
        [sports_section._match_block(fixture), sports_section._match_block({**fixture, "suivie_domicile": True})]
    )


def headlines() -> str:
    """Press headline wire shape, as a JSON string."""
    long_summary = "Un résumé " + "très long " * 60
    return wire(
        [
            news_pipeline._headline({"titre": "T", "resume": long_summary, "lien": "https://x", "image": "i.jpg"}),
            news_pipeline._headline({"titre": "T2", "lien": "https://y", "date": "2026-11-25"}),
        ]
    )


def personal_records() -> str:
    """Garmin personal records wire shape, as a JSON string."""
    record = {"typeId": 3, "value": 1500.2, "actStartDateTimeInGMTFormatted": "2026-11-20T08:00:00.0", "activityId": 9}
    return wire([garmin.personal_record(record), garmin.personal_record({"typeId": 1, "activityName": "Run"})])


def lfp_matches() -> str:
    """LFP match wire shape, as a JSON string."""
    match = {
        "matchId": "m1",
        "gameWeekNumber": 13,
        "date": "2026-11-28T20:05:00Z",
        "period": "preMatch",
        "isLive": 0,
        "home": {
            "score": None,
            "clubIdentity": {
                "displayName": "Paris",
                "name": "Paris SG",
                "officialName": "Paris Saint-Germain",
                "assets": {"logo": {"small": "psg.png"}},
            },
        },
        "away": {"score": 2, "clubIdentity": {"name": "Rennes", "shortName": "Rennes"}},
        "broadcasters": {"local": [{"name": {"fr-FR": "Ligue 1+"}}, {"code": "BEIN"}, {}]},
    }
    matches = [lfp.normalize_match(match), lfp.normalize_match({"date": "2026-11-29T15:00:00+01:00"})]
    for side in (side for normalized in matches for side in (normalized["domicile"], normalized["exterieur"])):
        side["noms"].sort()  # built from a set: their order follows the per-process string hash, not frozen here
    return wire(matches)


def strava_entries() -> str:
    """Strava session wire shape, as a JSON string."""
    activity = {
        "id": 42,
        "start_date_local": "2026-11-24T18:30:12Z",
        "name": "Musculation",
        "moving_time": 2710,
        "elapsed_time": 3000,
        "distance": 5012.6,
        "total_elevation_gain": 31.4,
        "average_heartrate": 121.36,
        "max_heartrate": 150.6,
        "suffer_score": 12,
    }
    bare = {"id": 7}
    return wire(
        [
            strava._strength_entry(activity),
            strava._strength_entry(bare),
            strava._run_entry(activity),
            strava._run_entry(bare),
        ]
    )


SCENARIOS = {
    "bluetooth_core": lambda: bluetooth_rows(batteries),
    "bluetooth_api": lambda: bluetooth_rows(home_batteries),
    "bank_alerts": bank_alerts,
    "rule_triage": rule_triage,
    "upcoming_matches": upcoming_matches,
    "accessory_states": accessory_states,
    "press_elevens": press_elevens,
    "bank_sections": bank_sections,
    "match_blocks": match_blocks,
    "headlines": headlines,
    "personal_records": personal_records,
    "last_league_matches": last_league_matches,
    "lfp_matches": lfp_matches,
    "strava_entries": strava_entries,
}

GOLDEN_FILE = ROOT / "tests" / "golden" / "wire_shapes.json"


class WireShapeCharacterizationTests(unittest.TestCase):
    """Every hand-built wire dict compared with its frozen text."""

    maxDiff = None

    def test_every_scenario_matches_its_frozen_text(self) -> None:
        golden = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(golden), sorted(SCENARIOS))
        with mock.patch.object(dates_fr, "paris_today", return_value=datetime.date(2026, 11, 25)):
            for name, scenario in SCENARIOS.items():
                with self.subTest(name):
                    self.assertEqual(scenario(), golden[name])


if __name__ == "__main__":
    unittest.main()
