from enum import StrEnum


class Unit(StrEnum):
    GRAM = "g"
    KILOGRAM = "kg"
    MILLILITER = "ml"
    CENTILITER = "cl"
    LITER = "L"
    TABLESPOON = "càs"
    TEASPOON = "càc"
    PINCH = "pincée"
    PIECE = "pièce"


# Without an ingredient's own weights, a millilitre weighs a gram and a piece 50 g.
DEFAULT_DENSITY: float = 1.0
DEFAULT_GRAMS_PER_PIECE: float = 50.0
PINCH_GRAMS: float = 0.5

_GRAMS: dict[Unit, float] = {Unit.GRAM: 1.0, Unit.KILOGRAM: 1000.0}
_MILLILITERS: dict[Unit, float] = {
    Unit.MILLILITER: 1.0,
    Unit.CENTILITER: 10.0,
    Unit.LITER: 1000.0,
    Unit.TABLESPOON: 15.0,
    Unit.TEASPOON: 5.0,
}


def to_grams(
    quantity: float,
    unit: Unit,
    *,
    grams_per_piece: float | None = None,
    density: float | None = None,
) -> float:
    """The weight of a quantity: volumes and spoons by the ingredient's density (g/ml), pieces by its weight."""
    if unit in _GRAMS:
        return quantity * _GRAMS[unit]
    if unit is Unit.PINCH:
        return quantity * PINCH_GRAMS
    if unit is Unit.PIECE:
        return quantity * (grams_per_piece or DEFAULT_GRAMS_PER_PIECE)
    return quantity * _MILLILITERS[unit] * (density or DEFAULT_DENSITY)
