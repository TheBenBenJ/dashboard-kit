"""The screen « Courses », from the products and the orders of the person."""

import unittest
from datetime import datetime, timedelta
from typing import Any

from kit.page.aisles import AISLES, aisle_of
from kit.page.groceries import Line, groceries_blocks, groceries_tiles
from kit.registry import discover

NOW = datetime(2026, 12, 25, 9, 0)


def product(name: str, **values: Any) -> dict[str, Any]:
    """A product the person wrote."""
    return {"id": f"p-{name}", "kind": "product", "values": {"name": name, **values}, "said": {}}


def order(days_ago: int, *lines: str, **values: Any) -> dict[str, Any]:
    """An order made some days ago."""
    day = f"{NOW.date() - timedelta(days_ago)}"
    said = {"store": "Marché du Port", "day": day, "products": "\n".join(lines), **values}
    return {"id": f"o-{day}", "kind": "order", "values": said, "said": {}}


def data(*records: dict[str, Any], **settings: Any) -> dict[str, Any]:
    """What the list holds."""
    return {"records": list(records), "about": "", "settings": settings}


HISTORY = ("fois", "dernier", "rythme_j")  # how often it was bought, when last, and its rhythm in days


class ReadingALine(unittest.TestCase):
    """One product as it is written in an order."""

    def test_a_line_gives_its_count_its_name_and_its_price(self) -> None:
        cases = {
            "2 x Lait demi-écrémé = 2,30": Line("Lait demi-écrémé", 2, 2.30),
            "- 1 × Pain : 1.90 €": Line("Pain", 1, 1.90),
            "Café moulu": Line("Café moulu"),
            "0,5 x Fromage = 6": Line("Fromage", 0.5, 6),
            "7 céréales": Line("7 céréales"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(Line.read(text), expected)
        self.assertIsNone(Line.read("  "))

    def test_the_aisle_comes_from_the_words_of_the_name(self) -> None:
        cases = {
            "Jus d'orange": "Boissons",
            "Compote de pommes": "Épicerie",
            "Pommes Golden": "Fruits et légumes",
            "Lait demi-écrémé": "Frais",
            "Papier toilette": "Maison",
            "Pièce détachée": "Divers",
            "Beurre de cacahuètes": "Épicerie",
        }
        self.assertEqual({name: aisle_of(name) for name in cases}, cases)

    def test_the_form_offers_the_same_aisles(self) -> None:
        kinds = {kind.id: kind for kind in discover()["groceries-list"].manifest.records}
        field = next(item for item in kinds["product"].fields if item.key == "aisle")
        self.assertEqual(tuple(option.value for option in field.options), AISLES)


class TheScreen(unittest.TestCase):
    """Its two cards."""

    def blocks(self, *records: dict[str, Any], **settings: Any) -> dict[str, dict[str, Any]]:
        """The cards by their type."""
        return {block["type"]: block for block in groceries_blocks(data(*records, **settings), NOW)}

    def items(self, *records: dict[str, Any], **settings: Any) -> dict[str, tuple[Any, ...]]:
        """The list: how many, whether it is ticked, and what is said of it."""
        items = self.blocks(*records, **settings)["liste"]["items"]
        return {item["nom"]: (item["qte"], item["du"], *(item[key] for key in HISTORY)) for item in items}

    def test_nothing_is_shown_before_a_first_record(self) -> None:
        self.assertEqual(groceries_blocks(data(), NOW), [])

    def test_a_list_alone_is_enough(self) -> None:
        self.assertEqual(
            self.items(product("Lait", qty=2), product("Riz", every=30)),
            {"Lait": (2, True, 0, None, None), "Riz": (1, True, 0, None, 30)},
        )
        self.assertNotIn("drive_carrefour", self.blocks(product("Lait")))

    def test_a_single_order_is_the_usual_one(self) -> None:
        self.assertEqual(set(self.items(order(3, "2 x Lait = 2,30", "Pain"))), {"Lait", "Pain"})

    def test_with_more_orders_a_product_must_come_back(self) -> None:
        items = self.items(order(15, "Lait", "Pain"), order(8, "3 x Lait", "Riz"), order(1, "2 x Lait", "Pain"))
        self.assertEqual(items, {"Lait": (2, True, 3, "24 déc.", 7), "Pain": (1, False, 2, "24 déc.", 14)})

    def test_what_is_no_longer_bought_leaves_the_list(self) -> None:
        orders = (order(160, "Lait"), order(150, "Lait"), order(8, "Pain"), order(1, "Pain"))
        self.assertEqual(set(self.items(*orders)), {"Pain"})

    def test_the_person_says_more_than_the_orders(self) -> None:
        items = self.items(order(3, "4 x Lait demi écrémé"), product("Lait demi écrémé", every=20, aisle="Divers"))
        self.assertEqual(items, {"Lait demi écrémé": (4, False, 1, "22 déc.", 20)})

    def test_the_next_order_follows_the_usual_gap(self) -> None:
        card = self.blocks(order(16, "Lait"), order(9, "Lait"), order(2, "Lait"))["drive_carrefour"]
        self.assertEqual((card["prochaine"]["date"], card["prochaine"]["rythme"]), ("2026-12-30", 7))
        late = self.blocks(order(40, "Lait"), order(30, "Lait"))["drive_carrefour"]
        self.assertEqual(late["prochaine"]["date"], "2027-01-04")

    def test_the_rhythm_the_person_gives_serves_until_two_orders_are_known(self) -> None:
        card = self.blocks(order(2, "Lait"), every=14)["drive_carrefour"]
        self.assertEqual((card["prochaine"]["date"], card["prochaine"]["rythme"]), ("2027-01-06", 14))

    def test_an_amount_that_is_not_said_is_the_sum_of_the_prices(self) -> None:
        last = self.blocks(order(2, "2 x Lait = 2,30", "Pain = 1,90"))["drive_carrefour"]["derniere"]
        self.assertEqual((last["montant"], last["estime"], last["articles"]), (4.2, True, 3))
        self.assertEqual(last["rayons"], [["Frais", [["Lait", 2, 1.15]]], ["Épicerie", [["Pain", 1, 1.9]]]])
        paid = self.blocks(order(2, "Lait", total=31.4))["drive_carrefour"]["derniere"]
        self.assertEqual((paid["montant"], paid["estime"], paid["magasin"]), (31.4, False, "Marché du Port"))

    def test_what_is_due_is_counted_by_aisle(self) -> None:
        again = self.blocks(product("Lait"), product("Riz", every=60), order(1, "Riz"))["drive_carrefour"]["racheter"]
        self.assertEqual(again, {"n": 1, "habituels": 2, "rayons": [["Frais", 1, 0], ["Épicerie", 0, 1]]})


class TheHomePage(unittest.TestCase):
    """What it says of the groceries."""

    def test_the_day_before_the_next_order_is_reminded(self) -> None:
        orders = (order(20, "Lait"), order(13, "Lait"), order(6, "Lait"))
        (tile,) = groceries_tiles(data(*orders), NOW)
        self.assertEqual((tile.title, tile.reason), ("1\u00a0produit à racheter", "Courses prévues samedi 26 décembre"))
        self.assertEqual(groceries_tiles(data(order(1, "Lait"), order(8, "Lait")), NOW), [])
        self.assertEqual(groceries_tiles(None, NOW), [])

    def test_the_summary_counts_what_to_buy(self) -> None:
        summary = groceries_blocks(data(order(6, "Lait", total=40)), NOW)[0]
        self.assertTrue(summary["masque_rubrique"])
        self.assertEqual(summary["titre"], "1\u00a0produit à racheter")
        self.assertEqual([point["valeur"] for point in summary["points"]], ["samedi 26 décembre", "40\u00a0€"])


if __name__ == "__main__":
    unittest.main()
