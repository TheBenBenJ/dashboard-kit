"""Every provider follows the contract, and its guide says what to do in every case it offers."""

import itertools
import json
import unittest
from collections.abc import Iterator
from pathlib import Path

from kit.capabilities import BY_ID, CAPABILITIES
from kit.contract import FORBIDDEN_USES, Manifest, ManifestError, is_visible, load_manifest
from kit.registry import BUILT_IN, discover
from tests.support import KitTest

INSTALLS = ("native", "docker")
SUMMARY_LENGTH = 115  # characters


def situations(manifest: Manifest) -> Iterator[dict[str, str]]:
    """Every combination of the choices a person can make in the form, on both kinds of installation."""
    choices = {item.key: [option.value for option in item.options] for item in manifest.fields if item.type == "select"}
    choices |= {item.key: ["", "one"] for item in manifest.fields if item.type == "connection"}
    for values in itertools.product(INSTALLS, *choices.values()):
        yield dict(zip(("$install", *choices), values, strict=True))


class BuiltInManifests(unittest.TestCase):
    """The providers shipped with the dashboard."""

    providers = {ident: found.manifest for ident, found in discover().items()}

    def test_every_folder_is_a_valid_provider(self) -> None:
        folders = {path.parent.name for path in BUILT_IN.glob("*/provider.json")}
        self.assertEqual(set(self.providers), folders)

    def test_what_it_brings_is_read_whole_on_a_phone(self) -> None:
        """The line of a service holds three lines on a phone: the rest would be cut."""
        for ident, manifest in self.providers.items():
            with self.subTest(provider=ident):
                self.assertLessEqual(len(manifest.summary), SUMMARY_LENGTH)

    def test_every_capability_has_a_provider(self) -> None:
        self.assertEqual({item.capability for item in self.providers.values()}, set(BY_ID))

    def test_the_guide_gives_steps_whatever_is_chosen(self) -> None:
        for manifest in self.providers.values():
            for values in situations(manifest):
                steps = [step for step in manifest.guide.steps if is_visible(step.when, values)]
                with self.subTest(provider=manifest.id, values=values):
                    self.assertGreaterEqual(len(steps), 1)
                    self.assertRegex(steps[-1].text, "Importe" if manifest.records else "Tester|Autoriser")

    def test_conditions_name_real_choices(self) -> None:
        for manifest in self.providers.values():
            allowed = {
                item.key: {option.value for option in item.options} for item in manifest.fields if item.type == "select"
            }
            allowed |= {item.key: {""} for item in manifest.fields if item.type == "connection"}
            allowed["$install"] = set(INSTALLS)
            for part in (*manifest.fields, *manifest.guide.steps):
                for key, values in part.when.items():
                    with self.subTest(provider=manifest.id, key=key):
                        self.assertLessEqual(set(values), allowed[key])

    def test_the_rule_is_the_one_of_the_page(self) -> None:
        cases = json.loads((Path(__file__).parent / "visibility.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(is_visible(case["when"], case["values"]), case["visible"])

    def test_presets_and_defaults_are_consistent(self) -> None:
        for manifest in self.providers.values():
            keys = {item.key for item in manifest.fields}
            for item in manifest.fields:
                for option in item.options:
                    with self.subTest(provider=manifest.id, field=item.key, option=option.value):
                        self.assertLessEqual(set(option.fill), keys)
                if item.type == "select":
                    self.assertIn(item.default, [option.value for option in item.options])
                    chosen = next(option for option in item.options if option.value == item.default)
                    for key, value in chosen.fill.items():
                        filled = next(other for other in manifest.fields if other.key == key)
                        self.assertEqual(filled.default, value, f"{manifest.id}: the form opens on another preset")

    def test_links_are_secure_and_named(self) -> None:
        for manifest in self.providers.values():
            for step in manifest.guide.steps:
                if step.link:
                    with self.subTest(provider=manifest.id, link=step.link):
                        self.assertTrue(step.link.startswith("https://"))
                        self.assertTrue(step.link_label)

    def test_passwords_and_keys_are_secret(self) -> None:
        for manifest in self.providers.values():
            for item in manifest.fields:
                if item.key in ("password", "key", "client_secret", "token", "link", "topic"):
                    self.assertIn(item.key, manifest.secret_keys(), manifest.id)

    def test_a_forbidden_use_is_told_before_the_choice(self) -> None:
        """Checked in the terms of each service, on 24 December 2026."""
        forbidding = {item.id: set(item.forbids) for item in self.providers.values() if item.forbids}
        self.assertEqual(
            forbidding, dict.fromkeys(("health-strava", "music-deezer", "music-spotify"), set(FORBIDDEN_USES))
        )
        for ident in forbidding:
            self.assertIn("interdit de donner ses données à une IA", self.providers[ident].guide.limits[0])

    def test_a_part_made_of_records_says_what_each_one_is(self) -> None:
        """An AI chooses among them by these words, and the page draws a form of each."""
        for manifest in self.providers.values():
            for kind in manifest.records:
                with self.subTest(provider=manifest.id, kind=kind.id):
                    self.assertTrue(kind.about and kind.many and kind.fields[0].required)

    def test_private_capabilities_are_marked(self) -> None:
        self.assertEqual(
            {item.id for item in CAPABILITIES if item.private},
            {"mail", "bank", "wealth", "health", "treatment", "medical", "groceries", "files", "notes", "home", "car"},
        )


class Loading(KitTest):
    """What the core does with a folder that is not right."""

    def plugin(self, ident: str, manifest: dict[str, object], code: str) -> None:
        folder = self.folder / "plugins" / ident
        folder.mkdir()
        (folder / "provider.json").write_text(json.dumps(manifest), encoding="utf-8")
        (folder / "provider.py").write_text(code, encoding="utf-8")

    def manifest(self, ident: str, **changes: object) -> dict[str, object]:
        guide = {"duration": "1 minute", "cost": "Gratuit", "steps": [{"text": "Rien à faire."}]}
        return {
            "id": ident,
            "name": "Test",
            "capability": "news",
            "summary": "",
            "guide": guide,
            "fields": [],
            **changes,
        }

    CODE = "def test(context):\n    return 'ok'\n\n\ndef collect(context):\n    return None\n"

    def test_a_plugin_dropped_in_the_data_folder_is_found(self) -> None:
        self.plugin("my-news", self.manifest("my-news"), self.CODE)
        self.assertIn("my-news", discover(self.folder / "plugins"))

    def test_a_broken_plugin_does_not_hide_the_others(self) -> None:
        self.plugin("no-code", self.manifest("no-code"), "def test(")
        self.plugin("no-collect", self.manifest("no-collect"), "def test(context):\n    return ''\n")
        self.plugin("crash", self.manifest("crash"), "raise RuntimeError('at import')")
        self.plugin("good", self.manifest("good"), self.CODE)
        with self.assertLogs("kit.registry", "ERROR") as logs:
            found = discover(self.folder / "plugins")
        self.assertEqual(len(logs.output), 3)
        self.assertIn("good", found)
        self.assertNotIn("no-code", found)

    def test_a_manifest_must_follow_the_contract(self) -> None:
        wrong = (
            self.manifest("other-name"),
            self.manifest("bad", unknown=1),
            self.manifest("bad", fields=[{"key": "a", "label": "A", "type": "color"}]),
            self.manifest("bad", fields=[{"key": "a", "label": "A", "type": "select"}]),
            self.manifest("bad", forbids=["ads"]),
            self.manifest("bad", credit={"name": "Test", "link": "https://example.org", "logo": True}),
            {"id": "bad"},
        )
        folder = self.folder / "bad"
        folder.mkdir()
        for content in wrong:
            (folder / "provider.json").write_text(json.dumps(content), encoding="utf-8")
            with self.subTest(content=content), self.assertRaises(ManifestError):
                load_manifest(folder / "provider.json")


if __name__ == "__main__":
    unittest.main()
