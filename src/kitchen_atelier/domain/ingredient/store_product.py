from dataclasses import dataclass

from kitchen_atelier.domain.ingredient.food import Food

# A store product shares the catalog's code space with CIQUAL foods: "off:" and its barcode.
PRODUCT_PREFIX: str = "off:"
MIN_SEARCH_LENGTH: int = 3


def product_code(barcode: str) -> str:
    return f"{PRODUCT_PREFIX}{barcode}"


def barcode_of(code: str) -> str | None:
    return code.removeprefix(PRODUCT_PREFIX) if code.startswith(PRODUCT_PREFIX) else None


@dataclass(frozen=True, slots=True)
class StoreProduct:
    """A branded product sold in stores, as its label states it; `food.updated_at` is its last change upstream."""

    food: Food
    quantity: str | None = None
    # How often it was scanned: the products most bought come first in a search.
    popularity: int = 0

    @property
    def barcode(self) -> str:
        return barcode_of(self.food.identity.ciqual_code) or self.food.identity.ciqual_code


@dataclass(frozen=True, slots=True)
class ProductChange:
    """One product as an export states it now: kept, or `product` None when it no longer belongs in the catalog
    (no longer sold here, label incomplete or contradictory, or withdrawn)."""

    barcode: str
    product: StoreProduct | None
