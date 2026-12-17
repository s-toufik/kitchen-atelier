from dataclasses import dataclass

from kitchen_atelier.domain.ingredient.food import Food

PRODUCT_PREFIX: str = "off:"
MIN_SEARCH_LENGTH: int = 3


def product_code(barcode: str) -> str:
    return f"{PRODUCT_PREFIX}{barcode}"


def barcode_of(code: str) -> str | None:
    return code.removeprefix(PRODUCT_PREFIX) if code.startswith(PRODUCT_PREFIX) else None


@dataclass(frozen=True, slots=True)
class StoreProduct:
    food: Food
    quantity: str | None = None
    popularity: int = 0

    @property
    def barcode(self) -> str:
        return barcode_of(self.food.identity.ciqual_code) or self.food.identity.ciqual_code


@dataclass(frozen=True, slots=True)
class ProductChange:
    barcode: str
    product: StoreProduct | None
