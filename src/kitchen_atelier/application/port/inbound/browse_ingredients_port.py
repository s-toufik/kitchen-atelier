from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_source import FoodSource


@runtime_checkable
class BrowseIngredientsPort(Protocol):
    async def handle(
        self, query: str, sources: frozenset[FoodSource], limit: int = 50, offset: int = 0
    ) -> list[Food]: ...
