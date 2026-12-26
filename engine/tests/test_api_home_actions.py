#!/usr/bin/env python3
"""Characterization of api/home/, second half: HomeKit shortcuts and TV calendar wishes.

Same offline sandbox as test_api_home_routes.py (see harness_home_routes.py).

python3 -I tests/test_api_home_actions.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402,F401
from harness_home_routes import (  # noqa: E402
    CONFIG_DIR,
    SandboxCase,
    reset_state,
    write_config,
)

from api import home as hr  # noqa: E402
from api.home import kit as home_kit  # noqa: E402
from api.home import tv_wishes as home_tv_wishes  # noqa: E402
from core.paths import store_path  # noqa: E402


class TestHome(SandboxCase):
    """HomeKit routes: shortcut lists on Linux and on a Mac, accessory states, running a shortcut."""

    def test_home_index_normalizes_keys(self) -> None:
        self.assertEqual(hr.home_index(), {})
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps({"raccourcis": {"Éclairage": {"genre": "etat", "accessoire": "lampe"}}}), encoding="utf-8"
        )
        self.assertEqual(list(hr.home_index()["raccourcis"]), ["Éclairage"])
        store_path("maison-index.json").write_text("[1]", encoding="utf-8")
        self.assertEqual(hr.home_index(), {})

    def test_shortcuts_on_linux_use_relay_then_fallback_file(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            with mock.patch.object(home_kit, "home_relay_call", return_value={"noms": ["A", "B"]}) as relay:
                self.assertEqual(hr.home_shortcuts(), ["A", "B"])
                self.assertEqual(hr.home_shortcuts(), ["A", "B"])  # cached 60 s
            relay.assert_called_once_with({"type": "liste"}, 25)
            self.assertEqual(json.loads(hr.HOME_LIST_FILE.read_text(encoding="utf-8")), ["A", "B"])
            reset_state()
            with mock.patch.object(home_kit, "home_relay_call", return_value=None):
                self.assertEqual(hr.home_shortcuts(), ["A", "B"])
            hr.HOME_LIST_FILE.write_text("not json", encoding="utf-8")
            reset_state()
            with mock.patch.object(home_kit, "home_relay_call", return_value=None):
                self.assertEqual(hr.home_shortcuts(), [])

    def test_shortcuts_on_linux_hide_excluded_and_state_readers(self) -> None:
        write_config({"maison": {"dossier": "Maison", "exclus": ["Cachée"]}})
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps({"raccourcis": {"Lire lampe": {"genre": "etat", "accessoire": "lampe"}}}), encoding="utf-8"
        )
        raw = ["Allumer TV", "Cachée", "Lire lampe", "État Chambre", "E\u0301tat Salon", "Éteindre PC"]
        with mock.patch.object(sys, "platform", "linux"):
            with mock.patch.object(home_kit, "home_relay_call", return_value={"noms": raw}):
                self.assertEqual(hr.home_shortcuts(), ["Allumer TV", "Éteindre PC"])

    def test_shortcuts_on_a_mac_hide_excluded_and_state_readers(self) -> None:
        write_config({"maison": {"dossier": "Maison", "exclus": ["Cachée"]}})
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps({"raccourcis": {"Lire lampe": {"genre": "etat", "accessoire": "lampe"}}}), encoding="utf-8"
        )
        calls = []

        def fake_run(
            cmd: list[str],
            capture_output: bool = False,
            text: bool = False,
            timeout: float | None = None,
            **kwargs: object,
        ) -> subprocess.CompletedProcess[str]:
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="Allumer\nCachée\nLire lampe\n\n", stderr="")

        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(subprocess, "run", fake_run):
            self.assertEqual(hr.home_shortcuts(), ["Allumer"])
        self.assertEqual(calls, [["shortcuts", "list", "--folder-name", "Maison"]])
        self.assertEqual(hr.HOME_STATE["all"], ["Allumer", "Cachée", "Lire lampe"])

    def test_shortcuts_on_a_mac_fall_back_to_all_then_to_empty(self) -> None:
        outputs = [
            subprocess.CompletedProcess([], 1, stdout="", stderr="x"),
            subprocess.CompletedProcess([], 0, stdout="Seule\n", stderr=""),
        ]
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(subprocess, "run", side_effect=outputs),
        ):
            self.assertEqual(hr.home_shortcuts(), ["Seule"])
        reset_state()
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("shortcuts")),
        ):
            self.assertEqual(hr.home_shortcuts(), [])

    def test_read_accessory_state(self) -> None:
        tmp = api_fakes.SANDBOX / "accessory"
        tmp.mkdir(exist_ok=True)

        def runner(
            output: str | None, code: int = 0, stderr: str = ""
        ) -> Callable[..., subprocess.CompletedProcess[str]]:
            def fake_run(
                cmd: list[str],
                capture_output: bool = False,
                text: bool = False,
                timeout: float | None = None,
                **kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                if output is not None:
                    Path(cmd[cmd.index("--output-path") + 1]).write_text(output, encoding="utf-8")
                return subprocess.CompletedProcess(cmd, code, stdout="", stderr=stderr)

            return fake_run

        cases = [
            ("Oui", 0, "", {"etat": "on"}),
            ("faux", 0, "", {"etat": "off"}),
            ("0,0", 0, "", {"etat": "off"}),
            ("3.5", 0, "", {"etat": "on"}),
            ("Verrouillée", 0, "", {"etat": "on"}),
            ("de\u0301verrouille\u0301", 0, "", {"etat": "off"}),
            ("bof", 0, "", {"etat": None, "erreur": "sortie inattendue : bof"}),
            (None, 0, "", {"etat": None, "erreur": "sortie vide"}),
            (None, 1, "Error: pas trouvé\n", {"etat": None, "erreur": "pas trouvé"}),
        ]
        for output, code, stderr, expected in cases:
            with mock.patch.object(subprocess, "run", runner(output, code, stderr)):
                self.assertEqual(hr.read_accessory_state("Lire X", tmp), expected, output)
            (tmp / "Lire X.txt").unlink(missing_ok=True)
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("c", 30)):
            self.assertEqual(hr.read_accessory_state("Lire X", tmp), {"etat": None, "erreur": "pas de réponse en 30 s"})
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("x")):
            self.assertEqual(hr.read_accessory_state("Lire X", tmp), {"etat": None, "erreur": "FileNotFoundError"})
        with mock.patch.object(home_kit, "is_accessory_online", return_value=False):
            self.assertEqual(hr.read_accessory_state("Lire X", tmp, {"airplay": "a", "port": 1}), {"etat": "off"})

    def test_home_state_on_a_mac_reads_in_parallel_and_caches(self) -> None:
        write_config(
            {"maison": {"sans_lecture_etat": ["skip"], "sondes_reseau": {"tv": {"airplay": "tv", "port": 7000}}}}
        )
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps(
                {
                    "raccourcis": {
                        "Lire lampe": {"genre": "etat", "accessoire": "lampe"},
                        "Lire tv": {"genre": "etat", "accessoire": "tv"},
                        "Lire skip": {"genre": "etat", "accessoire": "skip"},
                        "Allumer": {"genre": "action"},
                    }
                }
            ),
            encoding="utf-8",
        )
        seen = []

        def fake_read(name: str, tmp_dir: str | Path, probe: dict[str, Any] | None = None) -> dict[str, Any]:
            seen.append((name, probe))
            return {"etat": "on"}

        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(home_kit, "home_shortcuts", return_value=["Lire lampe"]),
            mock.patch.object(home_kit, "read_accessory_state", fake_read),
        ):
            hr.HOME_STATE["all"] = ["Lire lampe", "Lire tv", "Lire skip", "Allumer"]
            state = hr.home_state()
            self.assertEqual(state["accessoires"], {"lampe": {"etat": "on"}, "tv": {"etat": "on"}})
            self.assertEqual(hr.home_state(), state)
            self.assertIs(hr.home_state(read_live=False), state)
        self.assertEqual(
            sorted(seen, key=str), sorted([("Lire lampe", None), ("Lire tv", {"airplay": "tv", "port": 7000})], key=str)
        )
        reset_state()
        self.assertIsNone(hr.home_state(read_live=False))

    def test_home_state_skips_sejour_when_in_sans_lecture_etat(self) -> None:
        write_config({"maison": {"sans_lecture_etat": ["Séjour"]}})
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps(
                {
                    "raccourcis": {
                        "État Séjour": {"genre": "etat", "accessoire": "Séjour"},
                        "État Lampe TV": {"genre": "etat", "accessoire": "Lampe TV"},
                    }
                }
            ),
            encoding="utf-8",
        )
        seen: list[str] = []

        def fake_read(name: str, tmp_dir: str | Path, probe: dict[str, Any] | None = None) -> dict[str, Any]:
            seen.append(name)
            return {"etat": "on"}

        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(home_kit, "home_shortcuts", return_value=[]),
            mock.patch.object(home_kit, "read_accessory_state", fake_read),
        ):
            hr.HOME_STATE["all"] = ["État Séjour", "État Lampe TV"]
            state = hr.home_state()
        self.assertIsNotNone(state)
        self.assertEqual(state["accessoires"], {"Lampe TV": {"etat": "on"}})
        self.assertEqual(seen, ["État Lampe TV"])

    def test_home_state_on_linux_uses_relay(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            with mock.patch.object(home_kit, "home_relay_call", return_value={"etat": {"accessoires": {}}}) as relay:
                self.assertEqual(hr.home_state(), {"accessoires": {}})
            relay.assert_called_once_with({"type": "etats"}, 45)
            reset_state()
            with mock.patch.object(home_kit, "home_relay_call", return_value=None):
                self.assertIsNone(hr.home_state())

    def test_the_accessories_of_the_last_reading_are_the_ones_the_house_reads(self) -> None:
        """An index may know more readers than the Mac reads: the page counts those that were read."""
        write_config({"maison": {"sans_lecture_etat": ["Séjour"]}})
        readers = {f"État {name}": {"genre": "etat", "accessoire": name} for name in ("Séjour", "Garage", "Lampe")}
        lamp = {"Allumer Lampe": {"genre": "accessoire", "accessoire": "Lampe"}}
        store_path("maison-index.json", ensure=True).write_text(
            json.dumps({"raccourcis": {**readers, **lamp}}), encoding="utf-8"
        )
        self.assertEqual(hr.home_read_accessories(), ["Garage", "Lampe"])
        answers = [{"etat": {"accessoires": {"Lampe": {"etat": None, "erreur": "x"}}}}, {"etat": None}, None]
        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(home_kit, "home_relay_call", side_effect=answers),
        ):
            for _answer in answers:
                reset_state()
                hr.home_state()
                self.assertEqual(hr.home_read_accessories(), ["Lampe"])
        home_kit.HOME_READ_FILE.write_text('{"a": 1}', encoding="utf-8")
        self.assertEqual(hr.home_read_accessories(), ["Garage", "Lampe"])

    def test_run_home_shortcut(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            with mock.patch.object(home_kit, "home_relay_call", return_value=None):
                self.assertEqual(
                    hr.run_home_shortcut("A", "", 10),
                    {"ok": False, "etapes": [], "erreur": "Mac en veille : passe par l'app Maison"},
                )
            with mock.patch.object(home_kit, "home_relay_call", return_value={"resultat": {"ok": True}}) as relay:
                self.assertEqual(hr.run_home_shortcut("A", "B", 5), {"ok": True})
            relay.assert_called_once_with({"type": "lancer", "nom": "A", "puis": "B", "delai": 5}, 80)
        ran = []

        def fake_run(
            cmd: list[str],
            capture_output: bool = False,
            text: bool = False,
            timeout: float | None = None,
            **kwargs: object,
        ) -> subprocess.CompletedProcess[str]:
            ran.append(cmd[-1])
            code = 1 if cmd[-1] == "Echec" else 0
            return subprocess.CompletedProcess(cmd, code, stdout="", stderr="oups\n" if code else "")

        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(home_kit, "home_shortcuts", return_value=["Allumer", "Eteindre", "Echec"]),
            mock.patch.object(subprocess, "run", fake_run),
            mock.patch.object(time, "sleep") as sleep,
        ):
            self.assertIsNone(hr.run_home_shortcut("Inconnu", "", 10))
            self.assertIsNone(hr.run_home_shortcut("Allumer", "Inconnu", 10))
            both = hr.run_home_shortcut("Allumer", "Eteindre", 7)
            self.assertEqual(
                both,
                {
                    "ok": True,
                    "delai": 7,
                    "etapes": [
                        {"nom": "Allumer", "ok": True, "erreur": ""},
                        {"nom": "Eteindre", "ok": True, "erreur": ""},
                    ],
                },
            )
            sleep.assert_called_once_with(7)
            failing = hr.run_home_shortcut("Echec", "Eteindre", 7)
            self.assertEqual(failing["etapes"], [{"nom": "Echec", "ok": False, "erreur": "oups"}])
            self.assertFalse(failing["ok"])
            single = hr.run_home_shortcut("Allumer", "", 7)
            self.assertEqual((single["ok"], single["delai"]), (True, None))
        self.assertEqual(ran, ["Allumer", "Eteindre", "Echec", "Allumer"])
        self.assertEqual(hr.HOME_STATE["t_state"], 0)
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(home_kit, "home_shortcuts", return_value=["Allumer"]),
            mock.patch.object(subprocess, "run", side_effect=OSError("x")),
        ):
            result = hr.run_home_shortcut("Allumer", "", 1)
        self.assertEqual(result["etapes"], [{"nom": "Allumer", "ok": False, "erreur": "OSError"}])

    def test_home_relay_without_a_live_mac_returns_none(self) -> None:
        relay_dir = api_fakes.SANDBOX / "relay-empty"
        relay_dir.mkdir(exist_ok=True)
        with mock.patch.object(home_kit, "HOME_RELAY_DIR", relay_dir):
            self.assertIsNone(hr.home_relay_call({"type": "liste"}, 1))
            (relay_dir / "seen").write_text("x", encoding="utf-8")
            os.utime(relay_dir / "seen", (0, 0))
            self.assertIsNone(hr.home_relay_call({"type": "liste"}, 1))
            os.utime(relay_dir / "seen")
            self.assertIsNone(hr.home_relay_call({"type": "liste"}, 0))
        self.assertEqual(list(relay_dir.glob("request-*")), [])


class TestTvWishes(SandboxCase):
    """TV wishes: calendar entries added and removed through AppleScript on a Mac and Google on Linux."""

    def test_helpers(self) -> None:
        """AppleScript escaping, the calendar name from the config and unreadable TV wishes."""
        self.assertEqual(hr.applescript_escape('a"b\\c'), 'a\\"b\\\\c')
        self.assertEqual(hr.read_tv_wishes(), [])
        self.assertEqual(hr.calendar_name(), "camille@example.org")
        write_config({"agenda": {"calendrier_ecriture": "Perso"}})
        self.assertEqual(hr.calendar_name(), "Perso")
        (CONFIG_DIR / "routine-config.json").write_text("[]", encoding="utf-8")
        self.assertEqual(hr.calendar_name(), "camille@example.org")
        hr.TV_WISHES_FILE.write_text("garbage", encoding="utf-8")
        self.assertEqual(hr.read_tv_wishes(), [])
        hr.TV_WISHES_FILE.unlink()

    def test_add_wish_on_a_mac_builds_the_calendar_script(self) -> None:
        write_config({"agenda": {"calendrier_ecriture": 'Mon "Agenda"'}})
        scripts = []
        body = {"titre": "PSG - OM", "date": "2026-11-30", "heure": "21:00", "sport": "Foot", "chaine": "Canal"}
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(
                home_tv_wishes, "run_calendar_applescript", side_effect=lambda s: scripts.append(s) or "UID-1"
            ),
        ):
            item = hr.add_tv_wish(body)
            again = hr.add_tv_wish(body)
        self.assertEqual(scripts, [EXPECTED_SCRIPT])
        self.assertEqual(again, item)
        self.assertEqual(
            {k: v for k, v in item.items() if k != "ajoute_le"},
            {
                "cle": "2026-11-30|21:00|PSG - OM",
                "titre": "PSG - OM",
                "sport": "Foot",
                "sous_titre": None,
                "chaine": "Canal",
                "date": "2026-11-30",
                "heure": "21:00",
                "fin": "23:00",
                "calendrier": 'Mon "Agenda"',
                "uid": "UID-1",
            },
        )
        self.assertEqual(json.loads(hr.TV_WISHES_FILE.read_text(encoding="utf-8")), [item])

    def test_add_wish_on_linux_calls_google_and_handles_midnight(self) -> None:
        calls = []

        def fake_google(
            calendar: str, path: str = "", method: str = "GET", body: dict[str, Any] | None = None, **params: Any
        ) -> dict[str, Any]:
            calls.append((calendar, path, method, body, params))
            return {"iCalUID": "G-1"}

        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(home_tv_wishes, "google_calendar_call", fake_google),
        ):
            item = hr.add_tv_wish(
                {"titre": "Match", "date": "2026-11-30", "heure": "23:00", "fin": "01:00", "cle": "k1"}
            )
        self.assertEqual((item["uid"], item["fin"], item["cle"]), ("G-1", "01:00", "k1"))
        calendar, path, method, body, params = calls[0]
        self.assertEqual((calendar, path, method, params), ("camille@example.org", "", "POST", {}))
        self.assertEqual(body["summary"], "📺 Match")
        self.assertEqual(body["start"], {"dateTime": "2026-11-30T23:00:00", "timeZone": "Europe/Paris"})
        self.assertEqual(body["end"], {"dateTime": "2026-12-01T01:00:00", "timeZone": "Europe/Paris"})
        self.assertEqual(body["description"], "\nAjouté depuis le Dashboard perso.")
        self.assertEqual(body["reminders"], {"useDefault": False, "overrides": [{"method": "popup", "minutes": 15}]})

    def test_add_wish_validation(self) -> None:
        for body in (
            {},
            {"titre": "x", "date": "30/11/2026", "heure": "21:00"},
            {"titre": "x", "date": "2026-11-30", "heure": "9h"},
        ):
            with self.assertRaises(ValueError) as caught:
                hr.add_tv_wish(body)
            self.assertEqual(str(caught.exception), "titre, date ou heure manquants")

    def test_remove_wish(self) -> None:
        hr.write_tv_wishes([{"cle": "a", "uid": "U1", "calendrier": 'C"1'}, {"cle": "b"}])
        scripts = []
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(
                home_tv_wishes, "run_calendar_applescript", side_effect=lambda s: scripts.append(s) or ""
            ),
        ):
            self.assertTrue(hr.remove_tv_wish("a"))
        self.assertEqual(
            scripts,
            [
                'tell application "Calendar" to tell (first calendar whose name is "C\\"1") '
                'to delete (first event whose uid is "U1")'
            ],
        )
        self.assertEqual([x["cle"] for x in hr.read_tv_wishes()], ["b"])
        self.assertFalse(hr.remove_tv_wish("zzz"))
        hr.write_tv_wishes([{"cle": "g", "uid": "U2", "calendrier": "Cal"}])
        google = []

        def fake_google(
            calendar: str, path: str = "", method: str = "GET", body: dict[str, Any] | None = None, **params: Any
        ) -> dict[str, Any]:
            google.append((calendar, path, method, params))
            return {"items": [{"id": "E1"}, {"id": "E2"}]}

        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(home_tv_wishes, "google_calendar_call", fake_google),
        ):
            self.assertTrue(hr.remove_tv_wish("g"))
        self.assertEqual(
            google,
            [("Cal", "", "GET", {"iCalUID": "U2"}), ("Cal", "/E1", "DELETE", {}), ("Cal", "/E2", "DELETE", {})],
        )
        hr.write_tv_wishes([{"cle": "h", "uid": "U3"}])
        with (
            mock.patch.object(sys, "platform", "darwin"),
            mock.patch.object(
                home_tv_wishes, "run_calendar_applescript", side_effect=RuntimeError("Calendrier injoignable")
            ),
        ):
            self.assertTrue(hr.remove_tv_wish("h"))  # the calendar failure is ignored, the wish is dropped
        self.assertEqual(hr.read_tv_wishes(), [])


EXPECTED_SCRIPT = (
    'tell application "Calendar"\n'
    '  set cal to first calendar whose name is "Mon \\"Agenda\\""\n'
    '  set ev to make new event at end of events of cal with properties {summary:"📺 PSG - OM", '
    'start date:(date "30/11/2026 21:00:00"), end date:(date "30/11/2026 23:00:00"), '
    'description:"Foot · Canal\nAjouté depuis le Dashboard perso."}\n'
    "  try\n"
    "    make new display alarm at end of display alarms of ev with properties {trigger interval:-15}\n"
    "  end try\n"
    "  return uid of ev\n"
    "end tell"
)

if __name__ == "__main__":
    unittest.main()
