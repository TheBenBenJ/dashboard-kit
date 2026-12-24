"""The services of files: what each one lists, where a file opens, and how its refusals are explained."""

import json
import os
import tempfile
import unittest
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from kit.contract import Context, ProviderError
from kit.files import FILES_KEPT
from kit.shapes import File, FilesData
from tests.support import NOW, ZONE, KitTest, context, provider

DOCUMENT = "application/vnd.google-apps.document"


def places(data: FilesData) -> list[tuple[str, str]]:
    """The folder and the name of each file, in the order kept."""
    return [(file.folder, file.name) for file in data.files]


def authorised(**settings: str) -> Context:
    """A context whose access was granted."""
    return Context(settings, NOW, ZONE, access_token=lambda: "token", connection="c1", name="Mon Drive")


class GoogleDrive(KitTest):
    """`files-google`, once authorised."""

    module = provider("files-google")

    def answer(self, request: urllib.request.Request) -> str:
        address = urllib.request.unquote(request.full_url)
        if "/files/root" in address:
            return json.dumps({"id": "top"})
        if "mimeType+=+'application/vnd.google-apps.folder'" in address:
            folders = (("bills", "Factures", "top"), ("year", "2026", "bills"), ("theirs", "Projet", "unknown"))
            return json.dumps({"files": [{"id": i, "name": n, "parents": [p]} for i, n, p in folders]})
        self.assertIn("modifiedTime+desc", address)
        if "pageToken" in address:
            late = {"id": "3", "name": "Notes", "mimeType": DOCUMENT, "modifiedTime": "2026-12-01T08:00:00.000Z"}
            return json.dumps({"files": [{**late, "parents": ["top"], "starred": True}]})
        bill = {"id": "1", "name": "Eau.pdf", "mimeType": "application/pdf", "modifiedTime": "2026-12-24T08:00:00.000Z"}
        plan = {"id": "2", "name": "Plan", "mimeType": DOCUMENT, "modifiedTime": "2026-12-23T08:00:00.000Z"}
        link = {"webViewLink": "https://drive.google.com/file/d/1/view", "size": "2048"}
        files = [{**bill, **link, "parents": ["year"]}, {**plan, "parents": ["theirs"]}]
        return json.dumps({"files": files, "nextPageToken": "2"})

    def test_each_file_is_in_its_folder(self) -> None:
        fake = self.web(self.answer)
        data = self.module.collect(authorised())
        expected = [("Factures/2026", "Eau.pdf"), ("Partagés avec moi/Projet", "Plan"), ("", "Notes")]
        self.assertEqual((data.name, places(data), data.is_complete), ("Mon Drive", expected, True))
        bill, plan, notes = data.files
        self.assertEqual((bill.size, bill.link), (2048, "https://drive.google.com/file/d/1/view"))
        self.assertEqual((bill.product, plan.product, notes.starred), ("", "docs.google.com", True))
        self.assertEqual(fake.requests[0].get_header("Authorization"), "Bearer token")

    def test_a_folder_can_be_left_out(self) -> None:
        self.web(self.answer)
        self.assertEqual(
            places(self.module.collect(authorised(excluded="factures\npartagés avec moi"))), [("", "Notes")]
        )
        self.assertEqual(self.module.test(authorised()), "3\u00a0fichiers dans 2\u00a0dossiers.")

    def test_a_folder_that_contains_itself_does_not_hang(self) -> None:
        loop = {"files": [{"id": "a", "name": "A", "parents": ["b"]}, {"id": "b", "name": "B", "parents": ["a"]}]}
        item = {"id": "1", "name": "x", "mimeType": "t", "modifiedTime": "2026-12-24T08:00:00Z", "parents": ["a"]}

        def answer(request: urllib.request.Request) -> str:
            if "/root" in request.full_url:
                return '{"id": "top"}'
            return json.dumps(
                loop if "folder%27&" in request.full_url or "+%3D+%27" in request.full_url else {"files": [item]}
            )

        self.web(answer)
        self.assertEqual(self.module.collect(authorised()).files[0].folder, "Partagés avec moi/B/A")

    def test_the_forgotten_steps_are_named(self) -> None:
        self.web(lambda _: (403, '{"error": {"errors": [{"reason": "accessNotConfigured"}]}}'))
        with self.assertRaisesRegex(ProviderError, "activer « Google Drive API »"):
            self.module.collect(authorised())
        with self.assertRaisesRegex(ProviderError, "Autoriser"):
            self.module.collect(context())


class Dropbox(KitTest):
    """`files-dropbox`, once authorised."""

    module = provider("files-dropbox")

    def test_every_page_is_read_and_the_newest_comes_first(self) -> None:
        def answer(request: urllib.request.Request) -> str:
            asked = json.loads(request.data)
            if "cursor" in asked:
                self.assertEqual((asked["cursor"], request.full_url[-9:]), ("next", "/continue"))
                return json.dumps({"entries": [entry("b", "/À lire.txt", "2026-12-24T07:00:00Z")], "has_more": False})
            self.assertTrue(asked["recursive"])
            folder = {".tag": "folder", "name": "Papiers", "path_display": "/Papiers"}
            old = entry("a", "/Papiers/Été 2026/Bail & co.pdf", "2026-07-01T07:00:00Z")
            return json.dumps({"entries": [folder, old], "has_more": True, "cursor": "next"})

        def entry(ident: str, path: str, moment: str) -> dict[str, object]:
            name = path.rpartition("/")[2]
            return {
                ".tag": "file",
                "id": ident,
                "name": name,
                "path_display": path,
                "client_modified": moment,
                "size": 5,
            }

        self.web(answer)
        data = self.module.collect(authorised())
        self.assertEqual(places(data), [("", "À lire.txt"), ("Papiers/Été 2026", "Bail & co.pdf")])
        expected = "https://www.dropbox.com/home/Papiers/%C3%89t%C3%A9%202026?preview=Bail%20%26%20co.pdf"
        self.assertEqual(data.files[1].link, expected)

    def test_the_forgotten_permission_is_named(self) -> None:
        self.web(lambda _: (401, '{"error_summary": "missing_scope/..", "error": {".tag": "missing_scope"}}'))
        with self.assertRaisesRegex(ProviderError, "files.metadata.read"):
            self.module.collect(authorised())


def line(path: str, *, day: int = 1, folder: bool = False, more: str = "") -> str:
    """One line of a WebDAV answer."""
    kind = "<d:resourcetype><d:collection/></d:resourcetype>" if folder else "<d:resourcetype/>"
    facts = f"<d:getlastmodified>Tue, {day:02d} Dec 2026 08:00:00 GMT</d:getlastmodified>{kind}{more}"
    return f"<d:response><d:href>{path}</d:href><d:propstat><d:prop>{facts}</d:prop></d:propstat></d:response>"


def multistatus(*lines: str) -> str:
    """A WebDAV answer."""
    return f'<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">{"".join(lines)}</d:multistatus>'


class WebDav(KitTest):
    """`files-webdav`."""

    module = provider("files-webdav")

    def settings(self, url: str) -> Context:
        account = {"url": url, "user": "alice", "password": " secret "}
        return Context(account, NOW, ZONE, connection="c1", name="Mon nuage")

    def test_nextcloud_is_asked_for_its_last_files(self) -> None:
        top = "/nuage/remote.php/dav/files/alice"
        facts = "<oc:fileid>42</oc:fileid><oc:favorite>1</oc:favorite><d:getcontentlength>10</d:getcontentlength>"
        lines = (line(f"{top}/Papiers/Bail%20sign%C3%A9.pdf", day=2, more=facts), line(f"{top}/.cache/x", day=3))
        fake = self.web(lambda _: multistatus(*lines))
        (file,) = self.module.collect(self.settings(f"https://cloud.example{top}/")).files
        self.assertEqual((file.folder, file.name, file.size, file.starred), ("Papiers", "Bail signé.pdf", 10, True))
        self.assertEqual(file.link, "https://cloud.example/nuage/index.php/f/42")
        (request,) = fake.requests
        self.assertEqual(request.get_method(), "SEARCH")
        self.assertEqual(request.full_url, "https://cloud.example/nuage/remote.php/dav/")
        self.assertIn("<d:href>/files/alice</d:href>", request.data.decode())
        self.assertIn(f"<d:nresults>{FILES_KEPT + 1}</d:nresults>", request.data.decode())

    def tree(self, request: urllib.request.Request) -> str | tuple[int, str]:
        """A server that only lists its folders, each with the folder itself first."""
        if request.get_method() != "PROPFIND":
            return 405, ""
        path = urllib.request.urlparse(request.full_url).path
        answers = {
            "/dav/": (line("/dav/", folder=True), line("/dav/Photos/", folder=True), line("/dav/liste.txt", day=5)),
            "/dav/Photos/": (line("/dav/Photos/", folder=True), line("/dav/Photos/%C3%A9t%C3%A9.jpg", day=8)),
        }
        return multistatus(*answers[path], line("/elsewhere/secret.txt"))

    def test_any_other_server_is_walked(self) -> None:
        self.web(self.tree)
        data = self.module.collect(self.settings("https://nas.example/dav"))
        self.assertEqual(places(data), [("Photos", "été.jpg"), ("", "liste.txt")])
        self.assertEqual(data.files[0].link, "/files/c1/Photos/%C3%A9t%C3%A9.jpg")
        self.assertEqual(
            self.module.test(self.settings("https://nas.example/dav/")),
            "L'accès fonctionne : 1\u00a0dossier et 1\u00a0fichier au premier niveau.",
        )

    def test_a_folder_closed_to_the_account_does_not_hide_the_others(self) -> None:
        self.web(lambda request: (403, "") if request.full_url.endswith("/Photos/") else self.tree(request))
        data = self.module.collect(self.settings("https://nas.example/dav"))
        self.assertEqual(places(data), [("", "liste.txt")])

    def test_a_file_without_a_page_is_brought_here(self) -> None:
        fake = self.web(lambda _: b"content")
        with self.module.download(self.settings("https://nas.example/dav"), "Photos/été.jpg").content as content:
            self.assertEqual(content.read(), b"content")
        self.assertEqual(fake.requests[0].full_url, "https://nas.example/dav/Photos/%C3%A9t%C3%A9.jpg")
        self.assertEqual(fake.requests[0].get_header("Authorization"), "Basic YWxpY2U6c2VjcmV0")

    def test_refusals_are_explained(self) -> None:
        self.web(lambda _: (401, ""))
        with self.assertRaisesRegex(ProviderError, "mot de passe d'application"):
            self.module.test(self.settings("https://nas.example/dav"))
        self.web(lambda _: "<html>")
        with self.assertRaisesRegex(ProviderError, "serveur WebDAV"):
            self.module.test(self.settings("https://nas.example/dav"))


class Folder(KitTest):
    """`files-folder`."""

    module = provider("files-folder")

    def setUp(self) -> None:
        super().setUp()
        self.home = Path(tempfile.mkdtemp(dir=self.folder)).resolve()
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, path: str, day: int = 1) -> Path:
        """A file of the person, changed on this day of December."""
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(path, encoding="utf-8")
        moment = datetime(2026, 12, day, 8, tzinfo=UTC).timestamp()
        os.utime(file, (moment, moment))
        return file

    def chosen(self, path: str = "~", **settings: str) -> Context:
        return Context({"service": "folder", "path": path, **settings}, NOW, ZONE, connection="c1", name="Mes papiers")

    def test_the_files_of_the_person_only(self) -> None:
        self.write("Papiers/2026/Bail.pdf", 3)
        self.write("liste.txt", 9)
        for path in (".ssh/key", "Papiers/.DS_Store", "Projet/node_modules/a.js", "Outil.app/Contents/Info.plist"):
            self.write(path)
        (self.home / "Papiers" / "link.txt").symlink_to("/etc/hostname")
        data = self.module.collect(self.chosen())
        self.assertEqual(places(data), [("", "liste.txt"), ("Papiers/2026", "Bail.pdf")])
        self.assertEqual(
            data.files[1],
            File(
                "Papiers/2026/Bail.pdf",
                "Bail.pdf",
                "2026-12-03T08:00:00+00:00",
                "Papiers/2026",
                21,
                "/files/c1/Papiers/2026/Bail.pdf",
            ),
        )
        self.assertEqual(self.module.test(self.chosen()), "2\u00a0fichiers dans 1\u00a0dossier.")

    def test_only_the_last_files_are_kept(self) -> None:
        for day in range(1, 6):
            self.write(f"{day}.txt", day)
        with mock.patch("kit.files.FILES_KEPT", 2):
            data = self.module.collect(self.chosen())
            self.assertEqual(self.module.test(self.chosen()), "Les 2\u00a0fichiers les plus récents.")
        self.assertEqual(([file.name for file in data.files], data.is_complete), (["5.txt", "4.txt"], False))

    def test_icloud_drive_is_found_on_a_mac(self) -> None:
        icloud = Context({"service": "icloud"}, NOW, ZONE, connection="c1", name="iCloud Drive")
        self.assertIsNone(self.module.available(icloud))
        with self.assertRaisesRegex(ProviderError, "n'est pas sur la machine"):
            self.module.collect(icloud)
        drive = "Library/Mobile Documents/com~apple~CloudDocs"
        self.write(f"{drive}/Papiers/Bail.pdf", 3)
        self.write(f"{drive}/.Facture.pdf.icloud", 2)
        self.write("Desktop/capture.png", 4)
        (self.home / drive / "Desktop").symlink_to(self.home / "Desktop")
        self.assertEqual(self.module.available(icloud).key, str(self.home / drive))
        data = self.module.collect(icloud)
        self.assertEqual(places(data), [("Desktop", "capture.png"), ("Papiers", "Bail.pdf"), ("", "Facture.pdf")])
        with self.module.download(icloud, "Desktop/capture.png").content as content:
            self.assertEqual(content.read(), b"Desktop/capture.png")
        with self.assertRaisesRegex(ProviderError, "dans le nuage"):
            self.module.download(icloud, data.files[2].id)

    def test_a_file_from_elsewhere_is_never_given(self) -> None:
        self.write("Papiers/a.txt")
        self.write("secret.txt")
        (self.home / "Papiers" / "link.txt").symlink_to(self.home / "secret.txt")
        reasons = {"../secret.txt": "pas dans le dossier", "link.txt": "pas dans le dossier", "absent.txt": "supprimé"}
        for ident, reason in reasons.items():
            with self.subTest(ident=ident), self.assertRaisesRegex(ProviderError, reason):
                self.module.download(self.chosen("~/Papiers"), ident)

    def test_a_folder_that_cannot_be_read_is_explained(self) -> None:
        with self.assertRaisesRegex(ProviderError, "n'existe pas"):
            self.module.collect(self.chosen("~/absent"))
        with mock.patch("os.scandir", side_effect=PermissionError):
            with mock.patch("sys.platform", "linux"), self.assertRaisesRegex(ProviderError, "pas le droit"):
                self.module.collect(self.chosen())
            with mock.patch("sys.platform", "darwin"), self.assertRaisesRegex(ProviderError, "Accès complet au disque"):
                self.module.collect(self.chosen())


if __name__ == "__main__":
    unittest.main()
