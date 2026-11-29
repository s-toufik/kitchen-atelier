from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FoodIdentity:
    ciqual_code: str
    name: str
    scientific_name: str | None = None
    # A store product's brand, e.g. "Heinz"; a CIQUAL food has none.
    brand: str | None = None
