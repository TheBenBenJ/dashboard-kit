#!/usr/bin/env python3
"""Characterization test of collectors/trips.py (Google Maps location history received by mail), offline.

A fake IMAP mailbox, a fake Nominatim and a temp data folder replace the network; the clock is frozen. The printed
summary line (parsed by refresh.py), the exit codes, the sender filter, the mail memory, the written history and the
place-name cache are frozen here before the readability refactoring and must not change. (The store itself is
covered by tests/test_trips_store.py.)

python3 -I tests/test_collector_trips.py
"""

from __future__ import annotations

import atexit
import datetime
import email.message
import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
_DATA_DIR = tempfile.TemporaryDirectory(prefix="dashboard-trips-")
atexit.register(_DATA_DIR.cleanup)
DATA = Path(_DATA_DIR.name)
os.environ["DASHBOARD_DATA"] = str(DATA)
sys.path.insert(0, str(ROOT))
from collectors import trips  # noqa: E402
from core import trips_store  # noqa: E402

TODAY = datetime.date(2026, 11, 24)
EXPORT = {
    "semanticSegments": [
        {
            "startTime": "2026-11-02T08:00:00.000+01:00",
            "endTime": "2026-11-02T09:00:00.000+01:00",
            "visit": {
                "hierarchyLevel": 0,
                "topCandidate": {
                    "placeId": "H",
                    "semanticType": "HOME",
                    "placeLocation": {"latLng": "48.1100°, -1.6700°"},
                },
            },
        },
        {
            "startTime": "2026-11-02T10:00:00.000+01:00",
            "endTime": "2026-11-02T11:00:00.000+01:00",
            "visit": {
                "hierarchyLevel": 0,
                "topCandidate": {"placeId": "C", "placeLocation": {"latLng": "48.2000°, -1.6000°"}},
            },
        },
        {
            "startTime": "2026-11-02T09:00:00.000+01:00",
            "endTime": "2026-11-02T09:30:00.000+01:00",
            "activity": {
                "distanceMeters": "12000",
                "start": {"latLng": "48.11°, -1.67°"},
                "end": {"latLng": "48.20°, -1.60°"},
                "topCandidate": {"type": "IN_PASSENGER_VEHICLE"},
            },
        },
    ]
}
NOT_A_HISTORY = {"hello": "world"}


def frozen_datetime() -> types.SimpleNamespace:
    """Namespace whose `datetime` and `date` are frozen at the scenario's day."""

    class FakeDate(datetime.date):
        """`datetime.date` whose `today()` is the frozen test day."""

        @classmethod
        def today(cls) -> datetime.date:
            return TODAY

    class FakeDateTime(datetime.datetime):
        """`datetime.datetime` whose `now()` is the frozen test moment."""

        @classmethod
        def now(cls, tz: object = None) -> datetime.datetime:
            return datetime.datetime(2026, 11, 24, 10, 30)

    return types.SimpleNamespace(
        date=FakeDate, datetime=FakeDateTime, timedelta=datetime.timedelta, UTC=datetime.UTC, time=datetime.time
    )


def make_mail(sender: str, subject: str, attachments: list[tuple[str, bytes]]) -> bytes:
    """A mail with the given sender and subject carrying the attachments (name, bytes)."""
    message = email.message.EmailMessage()
    message["From"], message["Subject"] = sender, subject
    message.set_content("export")
    for name, payload in attachments:
        message.add_attachment(payload, maintype="application", subtype="octet-stream", filename=name)
    return message.as_bytes()


class FakeMailbox:
    """The IMAP calls of the collector, over mails given as (gmail id, raw bytes)."""

    def __init__(self, mails: list[tuple[int, bytes]]) -> None:
        self.mails = {str(index + 1): item for index, item in enumerate(mails)}
        self.selected: list[str] = []
        self.logged_out = False

    def select(self, box: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        """Record the mailbox selected."""
        self.selected.append(box)
        return "OK", [b""]

    def search(self, charset: object, *criteria: str) -> tuple[str, list[bytes]]:
        """Every canned mail id, whatever the criteria."""
        return "OK", [" ".join(self.mails).encode()]

    def fetch(self, index: bytes | str, spec: str) -> tuple[str, list[object]]:
        """The headers or the whole raw mail, with its Gmail message id."""
        gmail_id, raw = self.mails[index.decode() if isinstance(index, bytes) else index]
        if "HEADER.FIELDS" in spec:
            parsed = email.message_from_bytes(raw)
            header = f"From: {parsed['From']}\r\nSubject: {parsed['Subject']}\r\n\r\n".encode()
            return "OK", [
                (f"{index} (X-GM-MSGID {gmail_id} BODY[HEADER.FIELDS (FROM SUBJECT)] {{9}}".encode(), header),
                b")",
            ]
        return "OK", [(b"1 (BODY[] {9}", raw), b")"]

    def logout(self) -> None:
        self.logged_out = True


def clean_data() -> None:
    """Remove every file the previous scenario left in the data folder."""
    for stale in DATA.rglob("*"):
        if stale.is_file():
            stale.unlink()


def run_main(
    argv: list[str], *, mailbox: FakeMailbox | None = None, secret: object = None, geocoder: object = None
) -> dict:
    """Run trips.main() with the network faked; returns what it printed and its exit code."""
    secret = {"adresse": "me@example.org"} if secret is None else secret
    served: list[str] = []

    def fake_urlopen(request: object, timeout: float = 0) -> io.BytesIO:
        served.append(request.full_url)
        if isinstance(geocoder, Exception):
            raise geocoder
        body = geocoder or {"name": "Chez Marcel", "address": {"road": "rue X", "house_number": "3", "city": "Lyon"}}
        return type("R", (io.BytesIO,), {"__enter__": lambda self: self, "__exit__": lambda self, *a: None})(
            json.dumps(body).encode()
        )

    out = io.StringIO()
    fake_time = frozen_datetime()
    with (
        mock.patch.object(sys, "argv", ["trips.py", *argv]),
        mock.patch("core.gmail_imap.connect", return_value=mailbox),
        mock.patch("core.keychain_secrets.read_json_secret", return_value=secret),
        mock.patch.object(trips.urllib.request, "urlopen", fake_urlopen),
        mock.patch.object(trips.time, "sleep", lambda seconds: None),
        mock.patch.object(trips, "datetime", fake_time),
        mock.patch.object(trips_store, "datetime", fake_time),
        redirect_stdout(out),
    ):
        code = trips.main()
    return {"code": code, "stdout": out.getvalue(), "requests": served}


def stored(path: Path) -> dict:
    """A JSON store file, parsed."""
    return json.loads(path.read_text(encoding="utf-8"))


class TripsCollectorTest(unittest.TestCase):
    """Location history import by hand and from Gmail, with place naming."""

    def setUp(self) -> None:
        clean_data()

    def test_json_files_of_an_attachment_a_zip_and_junk(self) -> None:
        """JSON files are found in a bare attachment or inside a zip; junk and broken files are skipped."""
        payload = json.dumps({"a": 1}).encode()
        self.assertEqual(list(trips.json_files("Export.JSON", payload)), [("export.json", {"a": 1})])
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("folder/one.json", payload)
            bundle.writestr("readme.txt", b"x")
            bundle.writestr("two.json", b"{broken")
        self.assertEqual(list(trips.json_files("x.zip", archive.getvalue())), [("folder/one.json", {"a": 1})])
        self.assertEqual(list(trips.json_files("x.zip", b"PK-not-a-zip")), [])
        self.assertEqual(list(trips.json_files("x.json", b"{broken")), [])
        self.assertEqual(list(trips.json_files("x.png", payload)), [])

    def test_oversized_json_in_a_zip_is_skipped_with_a_line(self) -> None:
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("big.json", b"{}")
        out = io.StringIO()
        with mock.patch.object(trips, "MAX_UNZIPPED_BYTES", 1), redirect_stdout(out):
            self.assertEqual(list(trips.json_files("x.zip", archive.getvalue())), [])
        self.assertEqual(out.getvalue(), "  big.json : 0 Mo une fois décompressé, trop gros, laissé de côté\n")

    def test_decode_mime_header(self) -> None:
        self.assertEqual(trips.decode_header_text("=?utf-8?q?Caf=C3=A9?= ok"), "Café ok")
        self.assertEqual(trips.decode_header_text(None), "")

    def test_import_by_hand_writes_history_and_summary(self) -> None:
        export = DATA / "export.json"
        export.write_text(json.dumps(EXPORT), encoding="utf-8")
        result = run_main(["--fichier", str(export), "--sans-noms"])
        self.assertEqual(result["code"], 0)
        self.assertEqual(
            result["stdout"],
            "export.json : android : 2 visites, 1 trajets, 0 points, 1 jours (2026-11-02 → 2026-11-02)"
            "; 1 jours du 2026-11-02 au 2026-11-02, 0 lieu(x) nommé(s)\n",
        )
        history = stored(trips_store.HISTORY_FILE)
        self.assertEqual(len(history["visites"]), 2)
        self.assertEqual(history["imports"][0]["origine"], "fichier export.json")
        self.assertEqual(history["imports"][0]["quand"], "2026-11-24T10:30")
        self.assertEqual(stored(trips_store.SUMMARY_FILE)["n_jours"], 1)
        self.assertFalse(trips_store.PLACES_CACHE_FILE.exists())

    def test_a_file_without_location_history_reports_it(self) -> None:
        export = DATA / "other.json"
        export.write_text(json.dumps(NOT_A_HISTORY), encoding="utf-8")
        result = run_main(["--fichier", str(export)])
        self.assertEqual((result["code"], result["stdout"]), (0, "other.json : aucun historique de position\n"))

    def test_places_are_named_once_and_a_failure_is_not_saved(self) -> None:
        export = DATA / "export.json"
        export.write_text(json.dumps(EXPORT), encoding="utf-8")
        result = run_main(["--fichier", str(export)])
        self.assertTrue(result["stdout"].endswith("1 jours du 2026-11-02 au 2026-11-02, 1 lieu(x) nommé(s)\n"))
        self.assertEqual(len(result["requests"]), 1)
        self.assertIn(
            "nominatim.openstreetmap.org/reverse?lat=48.2&lon=-1.6&format=jsonv2&zoom=18", result["requests"][0]
        )
        cache = stored(trips_store.PLACES_CACHE_FILE)
        self.assertEqual(list(cache.values()), [{"nom": "Chez Marcel", "ville": "Lyon", "le": "2026-11-24"}])
        again = run_main(["--fichier", str(export)])
        self.assertEqual(again["requests"], [])
        clean_data()
        export.write_text(json.dumps(EXPORT), encoding="utf-8")
        failed = run_main(["--fichier", str(export)], geocoder=urllib.error.URLError("down"))
        self.assertIn("  nom de lieu : URLError <urlopen error down>\n", failed["stdout"])
        # Known quirk, frozen as is: the cache is only saved when a name was found, so a failure is retried next run.
        self.assertFalse(trips_store.PLACES_CACHE_FILE.exists())

    def test_gmail_import_keeps_only_authorized_senders_and_reads_a_mail_once(self) -> None:
        good = make_mail("Camille <me@example.org>", "Mon export", [("Timeline.json", json.dumps(EXPORT).encode())])
        stranger = make_mail("evil@example.com", "Forged", [("Timeline.json", json.dumps(EXPORT).encode())])
        empty = make_mail("camille.dupont@example.org", "Rien", [("data.json", json.dumps(NOT_A_HISTORY).encode())])
        mailbox = FakeMailbox([(111, good), (222, stranger), (333, empty)])
        result = run_main([], mailbox=mailbox)
        self.assertEqual(result["code"], 0)
        self.assertEqual(
            result["stdout"],
            "mail « Mon export » : android : 2 visites, 1 trajets, 0 points, 1 jours (2026-11-02 → 2026-11-02)"
            "; mail « Rien » : aucun historique de position dans les pièces jointes"
            "; 1 jours du 2026-11-02 au 2026-11-02, 1 lieu(x) nommé(s)\n",
        )
        self.assertEqual(mailbox.selected, ['"[Gmail]/Tous les messages"'])
        self.assertTrue(mailbox.logged_out)
        history = stored(trips_store.HISTORY_FILE)
        self.assertEqual(history["mails_vus"], ["111", "333"])
        self.assertEqual(history["imports"][0]["origine"], "mail du ?")
        self.assertEqual(stored(DATA / "stores" / "deplacements-releve.json")["le"], "2026-11-24T10:30")
        second = run_main([], mailbox=FakeMailbox([(111, good), (222, stranger), (333, empty)]))
        self.assertEqual(second["stdout"], "1 jours du 2026-11-02 au 2026-11-02, 0 lieu(x) nommé(s)\n")

    def test_gmail_not_configured_and_nothing_received(self) -> None:
        """Without Gmail settings, or without an export received, the collector says so and exits 0."""
        result = run_main([], mailbox=FakeMailbox([]), secret=False)
        self.assertEqual((result["code"], result["stdout"]), (0, "gmail non configuré\n"))
        clean_data()
        nothing = run_main([], mailbox=FakeMailbox([]))
        self.assertEqual((nothing["code"], nothing["stdout"]), (0, "aucun export Google Maps reçu\n"))


if __name__ == "__main__":
    unittest.main()
