from decimal import Decimal

KCAL_PER_G_PROTEIN: Decimal = Decimal(4)
KCAL_PER_G_CARBOHYDRATE: Decimal = Decimal(4)
KCAL_PER_G_FAT: Decimal = Decimal(9)
KCAL_PER_G_FIBER: Decimal = Decimal(2)
KCAL_PER_G_ALCOHOL: Decimal = Decimal(7)


def energy_is_plausible(
    kcal: Decimal,
    protein: Decimal,
    carbohydrates: Decimal,
    fat: Decimal,
    *,
    fiber: Decimal | None = None,
    alcohol: Decimal | None = None,
    tolerance: Decimal = Decimal("0.12"),
    floor_kcal: Decimal = Decimal(15),
) -> bool:
    expected = (
        protein * KCAL_PER_G_PROTEIN
        + carbohydrates * KCAL_PER_G_CARBOHYDRATE
        + fat * KCAL_PER_G_FAT
        + (fiber or 0) * KCAL_PER_G_FIBER
        + (alcohol or 0) * KCAL_PER_G_ALCOHOL
    )
    return abs(kcal - expected) <= max(floor_kcal, tolerance * max(kcal, expected))
