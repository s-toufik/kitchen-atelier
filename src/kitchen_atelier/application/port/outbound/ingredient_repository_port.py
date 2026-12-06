from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_source import FoodSource


@runtime_checkable
class IngredientRepository(Protocol):
    async def find(
        self, text: str, sources: frozenset[FoodSource], limit: int, offset: int
    ) -> list[Food]: ...

    async def count(self, text: str, sources: frozenset[FoodSource]) -> int: ...

    async def get(self, ciqual_code: str) -> Food | None: ...

    async def get_by_name(self, name_search: str) -> Food | None: ...

    async def upsert_many(self, foods: Iterable[Food]) -> int: ...
