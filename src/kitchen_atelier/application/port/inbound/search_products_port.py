from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.food import Food


@runtime_checkable
class SearchProductsPort(Protocol):
    async def handle(self, query: str, limit: int = 8) -> list[Food]: ...
