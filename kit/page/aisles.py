"""The aisle of a product, from the words of its name: what a receipt does not say."""

from __future__ import annotations

import re

AISLES = ("Frais", "Fruits et légumes", "Épicerie", "Boissons", "Maison", "Hygiène et soin", "Divers")
OTHER = AISLES[-1]
# Each word starts one of the product; the first aisle that knows one wins: « jus d'orange » is a drink.
_WORDS = (
    (
        "Maison",
        "lessive|linge|vaisselle|éponge|sacs? poubelle|papier toilette|essuie-tout|sopalin|nettoyant|javel|pastilles?"
        "|ampoule|piles?|aluminium|film alimentaire|papier cuisson|litière|croquettes",
    ),
    (
        "Hygiène et soin",
        "dentifrice|brosse|déodorant|shampo|après-shampo|gel douche|savon|rasoir|coton|mouchoir|crème (?:mains|visage)"
        "|couches?|serviettes? hygi|tampon|maquillage",
    ),
    (
        "Boissons",
        "eau|jus|soda|cola|limonade|sirop|thé|tisane|café|bière|vin|cidre|champagne|boisson|kéfir"
        "|lait d['’](?:avoine|amande)",
    ),
    (
        "Épicerie",
        "pâtes|spaghetti|coquillettes|riz|semoule|quinoa|lentilles|pois chiches|haricots (?:rouges|blancs)|farine|sucre"
        "|sel|poivre|épices?|huile|vinaigre|moutarde|mayonnaise|ketchup|sauce|conserve|thon|sardines|soupe|céréales|muesli"
        "|flocons|biscuit|gâteau|chocolat|confiture|miel|pâte à tartiner|compote|chips|noix|amandes?|cacahuètes?|pain"
        "|baguette|brioche|biscottes|levure|bouillon|olives|tortillas?|galettes?",
    ),
    (
        "Fruits et légumes",
        "pommes?|poires?|bananes?|oranges?|citrons?|clémentines?|kiwis?|raisins?|fraises?|framboises?|myrtilles?|pêches?"
        "|abricots?|melon|pastèque|mangue|ananas|avocats?|tomates?|salade|laitue|carottes?|concombre|courgettes?"
        "|aubergines?|poivrons?|oignons?|ail|échalotes?|poireaux?|chou|brocolis?|épinards|haricots verts|champignons?"
        "|potiron|courge|patates?|radis|betterave|herbes|persil|basilic|fruits?|légumes?",
    ),
    (
        "Frais",
        "lait|beurre|crème|yaourts?|fromage|emmental|comté|camembert|mozzarella|feta|parmesan|chèvre|skyr|œufs?|oeufs?"
        "|jambon|lardons|saucisse|saucisson|poulet|dinde|bœuf|boeuf|porc|veau|steak|viande|poisson|saumon|cabillaud"
        "|crevettes|tofu|houmous|pizza|quiche|raviolis|gnocchis|surgel|glace",
    ),
)
_PATTERNS = tuple((aisle, re.compile(rf"(?<![a-zà-ÿœ])(?:{words})(?![a-zà-ÿœ])")) for aisle, words in _WORDS)


def aisle_of(name: str) -> str:
    """Where a shop keeps it; « Divers » when no word says so."""
    plain = name.lower()
    return next((aisle for aisle, pattern in _PATTERNS if pattern.search(plain)), OTHER)
