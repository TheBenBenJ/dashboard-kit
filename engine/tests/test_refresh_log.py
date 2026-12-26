#!/usr/bin/env python3
"""Replays core/refresh_log.py in a temporary folder with made-up scripts.

Neither the real journal nor any collector is touched.

python3 -I tests/test_refresh_log.py
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_SANDBOX_DIR = tempfile.TemporaryDirectory(prefix="journal-")
atexit.register(_SANDBOX_DIR.cleanup)
SANDBOX = Path(_SANDBOX_DIR.name)
shutil.copy(REPO / "core/refresh_log.py", SANDBOX / "refresh_log.py")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(SANDBOX))
import refresh_log as journal  # noqa: E402

journal.ROOT = SANDBOX
journal.JOURNAL_PATH = SANDBOX / "actualisations.log"

SCRIPTS = {
    "bon.py": 'print("ligne 1"); print("bon : 3 choses")',
    "rate.py": 'import sys; print("avant"); sys.stderr.write("Traceback\\nKeyError: cle\\n"); sys.exit(1)',
    "long.py": "import time; time.sleep(30)",
    "muet.py": "pass",
    "dit_env.py": "import os; print(os.environ.get('JOURNAL_PASSAGE', 'absent'))",
}
CHILD_PRELUDE = (
    f"import sys, time; from pathlib import Path; "
    f"sys.path.insert(0, {str(REPO)!r}); sys.path.insert(0, {str(SANDBOX)!r}); "
    f"import refresh_log as J; "
    f"J.ROOT = Path({str(SANDBOX)!r}); J.JOURNAL_PATH = J.ROOT / 'actualisations.log'; "
)


def setUpModule() -> None:
    """Write the fake refresh scripts into the sandbox."""
    for name, body in SCRIPTS.items():
        (SANDBOX / name).write_text(body)


def tearDownModule() -> None:
    """Remove the sandbox."""
    shutil.rmtree(SANDBOX, ignore_errors=True)


def steps_of(run: dict) -> dict:
    """The steps of a run, keyed by step name."""
    return {step["s"]: step for step in run["etapes"]}


class JournalCase(unittest.TestCase):
    """Starts every test with no refresh journal."""

    def setUp(self) -> None:
        journal.JOURNAL_PATH.unlink(missing_ok=True)


class RunTests(JournalCase):
    """Runs logged with their scripts and steps."""

    def test_a_run_logs_its_scripts_and_its_steps_in_plan_order(self) -> None:
        run = journal.RefreshRun("auto", ["bon.py", "saute.py", "rate.py", "long.py"])
        result = run.run_script("bon.py", 10)
        self.assertTrue(result.ok and result.summary == "bon : 3 choses", "the last line of output is the summary")
        result = run.run_script("rate.py", 10)
        self.assertTrue(not result.ok and "KeyError" in result.error, "a failure gives its stderr")
        started = time.time()
        result = run.run_script("long.py", 1)
        self.assertTrue(
            not result.ok and time.time() - started < 5 and "rien rendu" in result.error, "no exception on timeout"
        )
        run.run_script("muet.py", 10)
        run.close()
        answer = journal.read_runs()
        latest, steps = answer["passages"][0], steps_of(answer["passages"][0])
        self.assertEqual(latest["etat"], "echec", "a failed step fails the run")
        self.assertEqual((steps["bon.py"]["etat"], steps["bon.py"]["resume"]), ("ok", "bon : 3 choses"))
        self.assertEqual(
            (steps["rate.py"]["etat"], steps["rate.py"]["erreur"]), ("echec", "KeyError: cle"), "last stderr line only"
        )
        self.assertTrue(steps["long.py"]["etat"] == "echec" and "rien rendu en 1 s" in steps["long.py"]["erreur"])
        self.assertEqual(steps["saute.py"]["etat"], "sautee", "a planned step that never ran is skipped")
        self.assertEqual(steps["muet.py"]["etat"], "ok", "a step outside the plan still appears")
        self.assertEqual(
            journal.read_runs(answer["version"]), {"version": answer["version"]}, "nothing moved: version only"
        )

    def test_newest_first_and_skipped_steps_say_when_they_last_ran(self) -> None:
        first = journal.RefreshRun("auto", ["bon.py", "saute.py"])
        first.run_script("bon.py", 5)
        first.close()
        time.sleep(0.01)
        second = journal.RefreshRun("demande", ["bon.py", "rate.py"])
        second.run_script("rate.py", 5)
        second.close()
        answer = journal.read_runs()
        self.assertEqual([run["origine"] for run in answer["passages"]], ["demande", "auto"])
        self.assertTrue(steps_of(answer["passages"][0])["bon.py"]["depuis"])
        self.assertTrue(journal.read_runs(None, 1)["total"] == 2 and len(journal.read_runs(None, 1)["passages"]) == 1)

    def test_a_script_started_by_a_run_knows_it(self) -> None:
        run = journal.RefreshRun("auto", ["dit_env.py"])
        self.assertEqual(run.run_script("dit_env.py", 5).summary, run.run_id)
        run.close()
        before = journal.read_runs()["total"]
        os.environ[journal.RUN_ENV_VAR] = "x"
        try:
            journal.outside_run("build_site.py", lambda: None)
        finally:
            del os.environ[journal.RUN_ENV_VAR]
        self.assertEqual(journal.read_runs()["total"], before, "started by a run: no second run")


class LiveTests(JournalCase):
    """A live run seen as interrupted, then as too silent."""

    def test_live_then_interrupted_then_too_silent(self) -> None:
        code = (
            CHILD_PRELUDE + "p = J.RefreshRun('auto', ['bon.py', 'a.py', 'b.py']); p.run_script('bon.py', 5); "
            "J.log_event(e='debut', p=p.run_id, s='a.py'); print('ready', flush=True); time.sleep(60)"
        )
        child = subprocess.Popen([sys.executable, "-c", code], cwd=SANDBOX, stdout=subprocess.PIPE, text=True)
        child.stdout.readline()
        answer = journal.read_runs()
        states = {step: s["etat"] for step, s in steps_of(answer["passages"][0]).items()}
        self.assertEqual(answer["passages"][0]["etat"], "en_cours")
        self.assertEqual(states, {"bon.py": "ok", "a.py": "en_cours", "b.py": "attente"}, "done, running, to come")
        version = answer["version"]
        child.kill()
        child.wait()
        child.stdout.close()
        answer = journal.read_runs(version)
        self.assertIn("passages", answer, "a dead process changes the version at once")
        self.assertEqual(answer["passages"][0]["etat"], "interrompu")
        self.assertEqual(steps_of(answer["passages"][0])["a.py"]["etat"], "interrompue")
        journal.log_event(e="passage", p="vieux", origine="auto", plan=["x.py"], pid=os.getpid())
        lines = journal.JOURNAL_PATH.read_text().splitlines()
        event = json.loads(lines[-1])
        event["t"] = time.time() - journal.MAX_SILENCE_SECONDS - 60
        lines[-1] = json.dumps(event)
        journal.JOURNAL_PATH.write_text("\n".join(lines) + "\n")
        old = [run for run in journal.read_runs(None, 100)["passages"] if run["id"] == "vieux"][0]
        self.assertEqual(
            old["etat"], "interrompu", "too long a silence: no longer believed alive, even with a live pid"
        )


class EdgeCaseTests(JournalCase):
    """Refusals, cut lines, lone scripts, concurrent writers, unwritable journals and incidents."""

    def test_a_refusal_is_logged_and_a_cut_line_is_ignored(self) -> None:
        journal.log_refusal("demande", "Un passage était déjà en cours")
        with open(journal.JOURNAL_PATH, "a") as handle:
            handle.write('{"t": 12\n')
        latest = journal.read_runs()["passages"][0]
        self.assertTrue(latest["etat"] == "refus" and latest["raison"])

    def test_a_script_outside_a_run_logs_itself(self) -> None:
        self.assertEqual(journal.outside_run("build_site.py", lambda: 7), 7, "the script runs and returns its result")
        latest = journal.read_runs()["passages"][0]
        self.assertTrue(latest["origine"] == "Routine ou session Claude" and latest["etat"] == "ok")

    def test_a_refusal_exit_is_logged_as_a_failure_and_raised_again(self) -> None:
        def refuse() -> None:
            sys.exit("Refus : marqueur absent")

        with self.assertRaises(SystemExit):
            journal.outside_run("build_site.py", refuse)
        latest = journal.read_runs()["passages"][0]
        self.assertTrue(latest["etat"] == "echec" and latest["etapes"][0]["erreur"] == "Refus : marqueur absent")

    def test_six_processes_and_the_pruning_at_once_lose_no_line(self) -> None:
        old = {"t": time.time() - 4 * 24 * 3600, "e": "passage", "p": "ancien", "origine": "auto"}
        journal.JOURNAL_PATH.write_text(json.dumps(old) + "\n")
        code = CHILD_PRELUDE + "\nfor i in range(300): J.log_event(e='debut', p='x' + sys.argv[1], s='y.py')"
        children = [subprocess.Popen([sys.executable, "-c", code, str(k)], cwd=SANDBOX) for k in range(6)]
        for _ in range(20):
            journal.prune()
            time.sleep(0.01)
        for child in children:
            child.wait()
        events = [json.loads(row) for row in journal.JOURNAL_PATH.read_text().splitlines()]
        self.assertEqual(sum(1 for event in events if str(event["p"]).startswith("x")), 1800, "no line lost or mixed")
        self.assertFalse(any(event["p"] == "ancien" for event in events), "older than 3 days: pruned")

    def test_no_journal_gives_an_empty_answer_and_an_unwritable_one_does_not_stop_scripts(self) -> None:
        answer = journal.read_runs()
        self.assertTrue(answer["passages"] == [] and answer["version"])
        journal.JOURNAL_PATH.mkdir()
        try:
            with self.assertLogs("refresh_log", level="WARNING"):
                run = journal.RefreshRun("auto", [])
                self.assertTrue(run.run_script("bon.py", 5).ok, "the script still runs")
        finally:
            journal.JOURNAL_PATH.rmdir()

    def test_record_incidents_deduplicates_prunes_and_tolerates_unwritable_target(self) -> None:
        incidents_file = SANDBOX / "data" / "logs" / "incidents.json"
        incidents_file.parent.mkdir(parents=True, exist_ok=True)
        incidents_file.write_text(
            json.dumps(
                [
                    {"date": "2026-09-01", "vu_a": "2026-09-01T08:00", "rubrique": "foot", "texte": "Old"},
                    {"date": "2026-11-20", "vu_a": "2026-11-20T08:00", "rubrique": "foot", "texte": "Recent"},
                ]
            ),
            encoding="utf-8",
        )
        added = journal.record_incidents(
            [("taches", "First error"), ("taches", "First error"), ("agenda", "Second error")],
            day_iso="2026-11-24",
            incidents_path=incidents_file,
        )
        self.assertEqual(added, ["taches", "agenda"])
        saved = json.loads(incidents_file.read_text(encoding="utf-8"))
        self.assertEqual([entry["texte"] for entry in saved], ["Recent", "First error", "Second error"])

        # Same day + category + text is deduplicated.
        self.assertFalse(
            journal.record_incident("taches", "First error", day_iso="2026-11-24", incidents_path=incidents_file)
        )

        # Unwritable path (a directory instead of a file) warns and returns False/[] without raising.
        blocked_path = SANDBOX / "blocked_incidents_dir"
        blocked_path.mkdir(exist_ok=True)
        with self.assertLogs("refresh_log", level="WARNING"):
            self.assertEqual(
                journal.record_incidents([("taches", "Err")], day_iso="2026-11-24", incidents_path=blocked_path), []
            )
            self.assertFalse(
                journal.record_incident("taches", "Err", day_iso="2026-11-24", incidents_path=blocked_path)
            )


if __name__ == "__main__":
    unittest.main()
