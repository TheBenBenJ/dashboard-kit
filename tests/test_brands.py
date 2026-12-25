"""The squares of the settings: every service has its brand, and a plugin that names none has its own."""

import re
import unittest
from collections import Counter

from kit.brands import BRANDS, BY_ID, brand_of, ordered, ways
from kit.capabilities import BY_ID as CAPABILITIES
from kit.connections import Draft
from kit.contract import Guide, Manifest
from kit.dashboard import Dashboard, Install
from kit.registry import discover
from tests.support import KitTest

PLUGIN = Manifest("news-mine", "Mes nouvelles", "news", "", (), Guide("", "", ()))


class Brands(unittest.TestCase):
    """The table and the manifests say the same."""

    def setUp(self) -> None:
        self.manifests = [provider.manifest for provider in discover().values()]
        self.ways = [way for manifest in self.manifests for way in ways(manifest)]

    def test_every_brand_that_is_named_is_in_the_table_and_every_line_of_the_table_serves(self) -> None:
        named = {manifest.brand for manifest in self.manifests}
        for manifest in self.manifests:
            preset = manifest.preset()
            named |= {option.brand for option in preset.options} if preset else set()
        self.assertEqual(named - {""}, set(BY_ID))
        self.assertEqual(max(Counter(brand.id for brand in BRANDS).values()), 1)

    def test_a_form_that_offers_brands_says_the_one_of_each_choice(self) -> None:
        for manifest in self.manifests:
            preset = manifest.preset()
            if preset and not manifest.brand:
                with self.subTest(provider=manifest.id):
                    self.assertEqual([option.value for option in preset.options if not option.brand], [])

    def test_an_account_names_forms_that_ask_for_the_same_things(self) -> None:
        fields = {manifest.id: {item.key for item in manifest.fields} for manifest in self.manifests}
        for brand in BRANDS:
            for provider in brand.account.providers if brand.account else ():
                with self.subTest(brand=brand.id, provider=provider):
                    self.assertLessEqual(set(brand.account.keys if brand.account else ()), fields[provider])
                    self.assertIn(provider, {way.provider for way in self.ways if way.brand == brand})

    def test_a_logo_is_asked_by_the_name_of_a_site(self) -> None:
        for brand in BRANDS:
            with self.subTest(brand=brand.id):
                self.assertRegex(brand.domain, re.compile(r"^([a-z0-9-]+(\.[a-z0-9-]+)+)?$"))

    def test_icloud_brings_four_things(self) -> None:
        groups = {brand.id: [way.capability for way in group] for brand, group in ordered(self.ways)}
        self.assertEqual(set(groups["icloud"]), {"mail", "calendar", "files", "notes"})
        self.assertLessEqual({way.capability for way in self.ways}, set(CAPABILITIES))

    def test_a_plugin_without_a_brand_is_one_and_comes_last(self) -> None:
        self.assertEqual(brand_of(PLUGIN, {}).name, "Mes nouvelles")
        ranked = [brand.id for brand, _ in ordered([*ways(PLUGIN), *self.ways])]
        self.assertGreater(ranked.index("news-mine"), ranked.index(BRANDS[-1].id))


class Squares(KitTest):
    """What the page receives."""

    def test_a_service_knows_its_brand_and_offers_its_access(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        access = {"service": "icloud", "user": "alice@example.org", "password": "abcd efgh"}
        saved = dashboard.connections.save(Draft("mail-imap", settings=access))
        state = dashboard.state()
        self.assertEqual([item["brand"] for item in state["connections"]], ["icloud"])
        icloud = next(item for item in state["brands"] if item["id"] == "icloud")
        likes = {way["provider"]: way["like"] for way in icloud["ways"]}
        self.assertEqual(likes["calendar-caldav"], saved.id)
        self.assertEqual((likes["mail-imap"], likes["files-folder"]), ("", ""))
        self.assertNotIn("home", {way["capability"] for item in state["brands"] for way in item["ways"]})


if __name__ == "__main__":
    unittest.main()
