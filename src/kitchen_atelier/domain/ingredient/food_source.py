from enum import StrEnum


class FoodSource(StrEnum):
    CIQUAL = "ciqual"
    CUSTOM = "custom"
    OPEN_FOOD_FACTS = "openfoodfacts"


CATALOG_SOURCES: frozenset[FoodSource] = frozenset({FoodSource.CIQUAL, FoodSource.CUSTOM})
