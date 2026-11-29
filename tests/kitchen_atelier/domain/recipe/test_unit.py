from kitchen_atelier.domain.recipe.unit import Unit, to_grams


def test_gram_is_identity() -> None:
    assert to_grams(250, Unit.GRAM) == 250


def test_kilogram_converts_to_grams() -> None:
    assert to_grams(1.5, Unit.KILOGRAM) == 1500


def test_tablespoon_is_fifteen_grams() -> None:
    assert to_grams(2, Unit.TABLESPOON) == 30


def test_pinch_is_half_a_gram() -> None:
    assert to_grams(1, Unit.PINCH) == 0.5


def test_spoons_and_volumes_weigh_by_the_ingredients_density() -> None:
    assert to_grams(1, Unit.TABLESPOON, density=0.62) == 9.3
    assert to_grams(100, Unit.MILLILITER, density=0.92) == 92
    assert to_grams(1, Unit.TEASPOON, density=1.2) == 6


def test_a_piece_weighs_what_the_ingredient_says_or_fifty_grams() -> None:
    assert to_grams(2, Unit.PIECE, grams_per_piece=5) == 10
    assert to_grams(2, Unit.PIECE) == 100


def test_grams_ignore_the_ingredients_weights() -> None:
    assert to_grams(100, Unit.GRAM, grams_per_piece=5, density=0.5) == 100
