"""The dashboard from the command line, for the agent that installs it with the person (docs/agent-setup.md).

Every answer is JSON. Two things never come out, because an agent sends what it reads to its model: a secret, and what
the services contain. A secret is not taken in clear either: the person types it in the page, or gives its file.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from kit.auth import Auth
from kit.connections import Connection, Draft
from kit.contract import Field, Manifest, ProviderError
from kit.dashboard import Dashboard, Install
from kit.detection import search_machine
from kit.engine import is_installed
from kit.http import Request, send
from kit.moving import Former, Packed, Source, move_in, pack
from kit.registry import SENT
from kit.store import Store, StoreError, default_folder

FROM_FILE = "@"
NO_PROGRAM = "ce kit n'a pas le programme du Dashboard (dossier engine/)"
ANSWER_SECONDS = 2
JsonObject = dict[str, Any]


class Commands:
    """Each method answers one subcommand."""

    def __init__(self, store: Store, install: Install) -> None:
        self._store = store
        self._install = install
        self._dashboard = Dashboard(store, install)
        self._dashboard.has_program = is_installed()
        self._connections = self._dashboard.connections

    # ---- what there is ----

    def state(self, _: argparse.Namespace) -> JsonObject:
        """Where the installation stands."""
        page, auth = self._dashboard.state(), Auth(self._store)
        kept = ("id", "name", "reads", "schedule", "ai", "notify")
        # The code only opens a dashboard without a password: the person needs it, and it dies with their choice.
        opening = f"#code={auth.setup_code}" if auth.setup_code else ""
        return {
            "address": self._install.address + opening,
            "running": self._is_running(),
            "password_chosen": auth.claimed(),
            "installed_with": self._install.kind,
            "preferences": page["preferences"],
            "capabilities": [self._capability(item.id, item.question) for item in self._dashboard.capabilities()],
            "routines": [{key: routine[key] for key in kept} for routine in page["routines"]],
            "chores": [self._chore(item, page["installed"]) for item in page["chores"]],
        }

    @staticmethod
    def _chore(chore: JsonObject, installed: list[JsonObject]) -> JsonObject:
        """A routine that acts: what it depends on, and those already at work."""
        kept = ("id", "name", "schedule", "links", "settings", "notify", "error")
        return {
            **{key: chore[key] for key in ("id", "name", "summary", "effects")},
            "needs": [
                {key: need[key] for key in ("key", "label", "optional", "providers", "choices")}
                for need in chore["needs"]
            ],
            "settings": {field["key"]: field["label"] for field in chore["fields"]},
            "installed": [{key: item[key] for key in kept} for item in installed if item["chore"] == chore["id"]],
        }

    def _is_running(self) -> bool:
        try:
            send(Request(f"{self._install.own_address}api/session", timeout=ANSWER_SECONDS))
        except ProviderError:
            return False
        return True

    def _capability(self, ident: str, question: str) -> JsonObject:
        waiting = [item for item in self._dashboard.prepared() if item["capability"] == ident]
        return {
            "id": ident,
            "question": question,
            "connections": [self._connection(item) for item in self._connections.of_capability(ident)],
            "to_complete_by_the_person": [
                {key: item[key] for key in ("name", "provider", "missing")} for item in waiting
            ],
        }

    def _connection(self, connection: Connection) -> JsonObject:
        passes = self._dashboard.collector.public(connection)
        waits = "" if self._connections.authorised(connection) else "« Autoriser » in the page"
        if self._connections.feed(connection) == SENT and not passes["collected"]:
            waits = "its first sending, set on the phone with the last steps of its guide"
        return {
            "id": connection.id,
            "name": connection.name,
            "provider": connection.provider,
            "state": passes["error"] or (f"waits for {waits}" if waits else "ok"),
        }

    def providers(self, options: argparse.Namespace) -> JsonObject:
        """What can be plugged in: a line each, or the whole form and guide of those asked."""
        known = {item.id for item in self._dashboard.capabilities()}
        manifests = [
            item.manifest for item in self._connections.providers.values() if item.manifest.capability in known
        ]
        if not options.which:
            return {"providers": [self._summary(manifest) for manifest in manifests]}
        asked = [item for item in manifests if options.which in (item.id, item.capability)]
        if not asked:
            raise ProviderError(f"« {options.which} » n'est ni un service ni un domaine")
        return {"providers": [{**self._summary(item), **self._details(item)} for item in asked]}

    def _summary(self, manifest: Manifest) -> JsonObject:
        return {
            "id": manifest.id,
            "capability": manifest.capability,
            "name": manifest.name,
            "summary": manifest.summary,
            "cost": manifest.guide.cost,
            "forbidden_by_its_terms": list(manifest.forbids),
        }

    def _details(self, manifest: Manifest) -> JsonObject:
        hidden = manifest.secret_keys()
        fields = [{**item.to_dict(), "secret": item.key in hidden} for item in manifest.fields]
        guide = manifest.guide.to_dict()
        for step in guide["steps"]:
            step["copy"] = self._dashboard.to_copy(step["copy"])
        details = {"fields": fields, "guide": guide, "authorised_in_the_page": manifest.oauth is not None}
        lean: JsonObject = _lean(details)
        return lean

    def search(self, _: argparse.Namespace) -> JsonObject:
        """What this machine has that could fill the dashboard."""
        return {"leads": [candidate.to_dict() for candidate in search_machine(self._connections, Path.home())]}

    # ---- what changes ----

    def _draft(self, options: argparse.Namespace) -> Draft:
        """The service or the lead asked, with the settings of the command line on top."""
        found = Draft(options.service)
        if options.service not in self._connections.providers:
            candidates = search_machine(self._connections, Path.home())
            lead = next((item for item in candidates if item.id == options.service), None)
            if lead is None:
                raise ProviderError(f"« {options.service} » n'est ni un service ni une piste de `search`")
            found = lead.draft
        fields = {item.key: item for item in self._connections.provider(found.provider).manifest.fields}
        given = dict(_setting(fields, text) for text in options.settings)
        return Draft(found.provider, name=options.name or found.name, settings={**found.settings, **given})

    def test(self, options: argparse.Namespace) -> JsonObject:
        """Try a service without keeping anything."""
        return {"answer": self._dashboard.test(self._draft(options))}

    def plug(self, options: argparse.Namespace) -> JsonObject:
        """Test a service, then keep it. One whose access is granted on its site is kept, and waits for the person."""
        draft = self._draft(options)
        if self._connections.provider(draft.provider).manifest.oauth:
            ident = self._dashboard.save(draft)
            return {"id": ident, "next": "the person presses « Autoriser » in the page"}
        answer = self._dashboard.test(draft)
        return {"id": self._dashboard.save(draft), "answer": answer}

    def prepare(self, options: argparse.Namespace) -> JsonObject:
        """Leave a form begun in the page, for the person to complete."""
        saved = self._connections.prepare(self._draft(options), options.note)
        waiting = next(item for item in self._dashboard.prepared() if item["id"] == saved.id)
        return {"id": saved.id, "name": saved.name, "the_person_gives": waiting["missing"]}

    def routine(self, options: argparse.Namespace) -> JsonObject:
        """Add a routine, or change the one whose id is given."""
        return {"id": self._dashboard.save_routine(_json(options.json))}

    def chore(self, options: argparse.Namespace) -> JsonObject:
        """Say what a routine that acts would do, or install it (change it, when its id is given)."""
        asked = _json(options.json)
        if options.attempt:
            return {"would_do": self._dashboard.try_chore(asked)}
        return {"id": self._dashboard.save_chore(asked)}

    def preferences(self, options: argparse.Namespace) -> JsonObject:
        """Change the name, the time zone, the tabs, the logos, the home page."""
        self._dashboard.save_preferences(_json(options.json))
        return {"preferences": self._dashboard.state()["preferences"]}

    def bring(self, options: argparse.Namespace) -> JsonObject:
        """Take over a dashboard that ran by itself: its data, settings, secrets and pictures. Only counts come out."""
        if not is_installed():
            raise ProviderError(NO_PROGRAM)
        if self._is_running():
            raise ProviderError("arrête d'abord le Dashboard : il écrirait pendant la copie")
        copied = move_in(_source(options), self._store.folder / "engine", datetime.now(self._connections.zone()))
        self._dashboard.save_preferences({"ready": True, "paused": options.rehearse})
        return {"copied": copied, "next": "start the dashboard: the page is built from these data"}

    def pack(self, options: argparse.Namespace) -> JsonObject:
        """Write a dashboard that ran by itself in one file, for `bring`; its secrets only when asked for."""
        if not is_installed():
            raise ProviderError(NO_PROGRAM)
        former = Former.of(options.folder, options.data, options.home)
        packed = pack(former if options.secrets else replace(former, home=None), options.file)
        return {"packed": packed, "file": str(options.file), "bytes": options.file.stat().st_size}

    def rhythm(self, options: argparse.Namespace) -> JsonObject:
        """Choose when a connection is read."""
        self._dashboard.plan([options.connection], _json(options.json))
        connection = self._connections.get(options.connection)
        return {"schedule": self._connections.schedule(connection).to_dict()}


def _source(options: argparse.Namespace) -> Source:
    """The folder or the file a dashboard is brought from; a rehearsal leaves its secrets."""
    if options.folder.is_file():
        if options.data or options.home:
            raise ProviderError("un Dashboard empaqueté contient déjà tout : sans --data ni --home")
        return Packed(options.folder, has_secrets=not options.rehearse)
    former = Former.of(options.folder, options.data, options.home)
    return replace(former, home=None) if options.rehearse else former


def _lean(value: Any) -> Any:
    """Without what is empty: a small model reads this too."""
    if isinstance(value, dict):
        return {key: _lean(item) for key, item in value.items() if item not in ("", [], {})}
    return [_lean(item) for item in value] if isinstance(value, list) else value


def _setting(fields: dict[str, Field], text: str) -> tuple[str, Any]:
    """« key=value », where « @path » stands for the content of a file."""
    key, _, value = text.partition("=")
    if key not in fields:
        raise ProviderError(f"le champ « {key} » n'existe pas ici ; ceux du service : {', '.join(fields)}")
    is_hidden = fields[key].type in ("secret", "file")
    if is_hidden and value and not value.startswith(FROM_FILE):
        raise ProviderError(
            f"« {key} » est un secret : il se saisit dans la page (`prepare`), ou vient d'un fichier ({key}=@chemin)"
        )
    if value.startswith(FROM_FILE):
        value = _content(Path(value.removeprefix(FROM_FILE)).expanduser())
    return key, [part.strip() for part in value.split(",") if part.strip()] if fields[key].type == "checks" else value


def _content(path: Path) -> str:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise ProviderError(f"le fichier {path} est illisible") from error
    try:
        return content.decode("utf-8").strip()
    except UnicodeDecodeError:
        return content.decode("cp1252", "replace").strip()


def _json(text: str) -> JsonObject:
    try:
        content = json.loads(text)
    except ValueError as error:
        raise ProviderError(f"ce n'est pas du JSON : {error}") from error
    if not isinstance(content, dict):
        raise ProviderError("il faut un objet JSON : {…}")
    return content


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="configure.py", description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True, metavar="ACTION")
    actions.add_parser("state", help="where the installation stands: address, connections, routines")
    actions.add_parser(
        "search", help="what this machine has that could fill the dashboard, as leads to plug or prepare"
    )
    providers = actions.add_parser("providers", help="what can be plugged in; the form and the steps of the one named")
    providers.add_argument("which", nargs="?", default="", help="a capability (mail, music…) or a provider")
    for name, text in (
        ("test", "try a service, keep nothing"),
        ("plug", "test a service, then keep it"),
        ("prepare", "leave a form begun in the page, for what only the person can give"),
    ):
        action = actions.add_parser(name, help=text)
        action.add_argument("service", help="a provider, or the id of a lead")
        action.add_argument("settings", nargs="*", metavar="KEY=VALUE", help="KEY=@PATH reads a file, unseen")
        action.add_argument("--name", default="", help="how the person will recognise it")
        action.add_argument("--note", default="", help="(prepare) what to tell the person, one sentence")
    for name, text in (("routine", "add or change a routine"), ("preferences", "change the page")):
        actions.add_parser(name, help=text).add_argument("json")
    chore = actions.add_parser("chore", help="install or change a routine that acts")
    chore.add_argument("json")
    chore.add_argument("--try", dest="attempt", action="store_true", help="only say what it would do")
    bring = actions.add_parser("bring", help="take over the data and the settings of a dashboard that ran by itself")
    bring.add_argument("folder", type=Path, help="its folder (config/, assets/ and data/), or the file `pack` wrote")
    packing = actions.add_parser("pack", help="write the data and the settings of a dashboard in one file, for `bring`")
    packing.add_argument("folder", type=Path, help="its folder: config/, assets/ and data/")
    packing.add_argument("file", type=Path, help="the file to write (.tar.gz)")
    packing.add_argument("--secrets", action="store_true", help="with its passwords and keys: keep that file safe")
    for moving in (bring, packing):
        moving.add_argument("--data", type=Path, help="its data, when they are elsewhere")
        moving.add_argument("--home", type=Path, help="the home folder of its account, where its secrets are")
    rehearsal = "a copy to compare, while the former one goes on: no secret, and nothing is read by itself"
    bring.add_argument("--rehearse", action="store_true", help=rehearsal)
    rhythm = actions.add_parser("rhythm", help="when a connection is read")
    rhythm.add_argument("connection")
    rhythm.add_argument("json")
    return parser


def main(arguments: list[str]) -> int:
    """Run one subcommand; a failure is JSON too, with the status 1."""
    options = _parser().parse_args(arguments)
    logging.basicConfig(level=logging.CRITICAL)
    try:
        action: Callable[[argparse.Namespace], JsonObject] = getattr(
            Commands(Store(default_folder()), Install.from_environment()), options.action
        )
        answer, status = action(options), 0
    except (ProviderError, StoreError, OSError) as error:
        answer, status = {"error": str(error)}, 1
    sys.stdout.write(json.dumps(answer, ensure_ascii=False, indent=1) + "\n")
    return status
