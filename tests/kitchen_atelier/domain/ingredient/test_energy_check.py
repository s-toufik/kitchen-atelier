from decimal import Decimal

from kitchen_atelier.domain.ingredient.energy_check import energy_is_plausible


def test_accepts_a_label_whose_energy_matches_its_macronutrients() -> None:
    assert energy_is_plausible(Decimal(641), Decimal("0.8"), Decimal(3), Decimal(70))


def test_rejects_a_label_that_contradicts_itself() -> None:
    assert not energy_is_plausible(Decimal(500), Decimal("0.8"), Decimal(3), Decimal(70))
    assert not energy_is_plausible(Decimal(644), Decimal("0.8"), Decimal(30), Decimal(70))


def test_counts_fiber_and_alcohol() -> None:
    assert energy_is_plausible(Decimal(85), Decimal(0), Decimal(3), Decimal(0), alcohol=Decimal(10))
    assert energy_is_plausible(Decimal(250), Decimal(10), Decimal(40), Decimal(2), fiber=Decimal(8))


def test_allows_small_absolute_gaps_on_light_products() -> None:
    assert energy_is_plausible(Decimal(1), Decimal(0), Decimal(0), Decimal(0))
