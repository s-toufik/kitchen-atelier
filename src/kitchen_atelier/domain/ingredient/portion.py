import re
from dataclasses import dataclass
from decimal import Decimal

from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search


@dataclass(frozen=True, slots=True)
class Portion:
    """How much a piece weighs, and grams per millilitre for spoons and volumes; None where unknown."""

    grams_per_piece: Decimal | None = None
    density: Decimal | None = None


# Usual weights in a French kitchen, keyed by the words a food's name starts with (CIQUAL or label).
# Pieces: the edible part of a medium one. Densities follow spoon weights: 1 càs of flour ≈ 9 g, so 0.62.
_PIECES: dict[str, int] = {
    "oeuf": 50,
    "jaune d'oeuf": 18,
    "blanc d'oeuf": 32,
    "oignon": 110,
    "echalote": 25,
    "ail": 5,
    "gousse d'ail": 5,
    "citron": 100,
    "citron vert": 60,
    "orange": 150,
    "clementine": 60,
    "pomme de terre": 150,
    "pomme": 150,
    "poire": 160,
    "banane": 110,
    "tomate": 120,
    "tomate cerise": 15,
    "carotte": 100,
    "courgette": 200,
    "aubergine": 250,
    "poivron": 150,
    "concombre": 300,
    "avocat": 150,
    "poireau": 150,
    "navet": 120,
    "champignon de paris": 20,
    "kiwi": 75,
    "peche": 150,
    "abricot": 45,
    "fraise": 15,
    "datte": 8,
    "figue": 50,
    "gousse de vanille": 3,
    "feuille de gelatine": 2,
}
_DENSITIES: dict[str, str] = {
    "huile": "0.92",
    "beurre": "0.95",
    "miel": "1.4",
    "sirop": "1.3",
    "confiture": "1.35",
    "farine": "0.62",
    "maizena": "0.6",
    "amidon de mais": "0.6",
    "sucre": "0.85",
    "sucre glace": "0.55",
    "cassonade": "0.85",
    "sel": "1.2",
    "cacao": "0.5",
    "riz": "0.85",
    "levure chimique": "0.9",
    "levure de boulanger": "0.6",
    "poivre": "0.5",
    "cannelle": "0.5",
    "paprika": "0.45",
    "mayonnaise": "0.93",
    "ketchup": "1.13",
    "sauce soja": "1.07",
    "lait": "1.03",
    "poudre d'amande": "0.45",
    "amande en poudre": "0.45",
    "noix de coco rapee": "0.35",
    "flocons d'avoine": "0.4",
    "parmesan rape": "0.4",
    "fromage rape": "0.4",
    "chapelure": "0.45",
}


def _first_match[V](head: str, table: dict[str, V]) -> V | None:
    # The longest name first, so "pomme de terre" wins over "pomme"; "ail" never matches "aile".
    for keyword in sorted(table, key=len, reverse=True):
        if re.match(rf"{re.escape(keyword)}[sx]?(?![a-z])", head):
            return table[keyword]
    return None


def portion_for(name: str) -> Portion:
    head = normalize_search(name).split(",", 1)[0].strip()
    piece = _first_match(head, _PIECES)
    density = _first_match(head, _DENSITIES)
    return Portion(
        grams_per_piece=Decimal(piece) if piece is not None else None,
        density=Decimal(density) if density is not None else None,
    )


def portion_of(food: Food) -> Portion:
    """A food's usual weights: from its name, and for a store product its serving as one piece."""
    usual = portion_for(food.identity.name)
    return Portion(
        grams_per_piece=usual.grams_per_piece or food.serving_grams,
        density=usual.density,
    )
