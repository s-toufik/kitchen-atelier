from dataclasses import replace
from decimal import Decimal

from kitchen_atelier.domain.ingredient.portion import Portion, portion_for, portion_of
from tests.support.fakes import make_ingredient


def test_weighs_a_piece_of_the_usual_vegetables() -> None:
    assert portion_for("Ail, cru").grams_per_piece == Decimal(5)
    assert portion_for("Oignon, cru").grams_per_piece == Decimal(110)
    assert portion_for("Échalote, crue").grams_per_piece == Decimal(25)
    assert portion_for("Oeuf, cru").grams_per_piece == Decimal(50)


def test_matches_whole_words_and_the_longest_name() -> None:
    assert portion_for("Poulet, aile, crue") == Portion()
    assert portion_for("Pomme de terre, sans peau, crue").grams_per_piece == Decimal(150)
    assert portion_for("Tomate cerise, crue").grams_per_piece == Decimal(15)
    assert portion_for("Oeufs frais").grams_per_piece == Decimal(50)


def test_gives_spoons_and_volumes_the_ingredients_density() -> None:
    assert portion_for("Farine de blé tendre ou froment T55 (pour pains)").density == Decimal(
        "0.62"
    )
    assert portion_for("Huile d'olive vierge extra").density == Decimal("0.92")
    assert portion_for("Sucre glace").density == Decimal("0.55")
    assert portion_for("Sel blanc alimentaire, iodé").density == Decimal("1.2")
    assert portion_for("Mayonnaise").density == Decimal("0.93")


def test_knows_nothing_of_an_unusual_food() -> None:
    assert portion_for("Bouillabaisse") == Portion()


def test_counts_a_store_products_serving_as_one_piece() -> None:
    yogurt = replace(
        make_ingredient("off:3033490004743", "Yaourt nature"), serving_grams=Decimal(125)
    )
    lemon = replace(make_ingredient("off:1", "Citron jaune"), serving_grams=Decimal(30))

    assert portion_of(yogurt).grams_per_piece == Decimal(125)
    assert portion_of(lemon).grams_per_piece == Decimal(100)
