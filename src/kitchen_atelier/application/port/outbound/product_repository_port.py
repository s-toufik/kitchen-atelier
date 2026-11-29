from collections.abc import Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.store_product import ProductChange


@runtime_checkable
class ProductRepository(Protocol):
    """The store products kept from Open Food Facts."""

    async def search(self, query: str, limit: int) -> list[Food]: ...

    async def get(self, barcode: str) -> Food | None: ...

    async def save_changes(
        self, changes: Sequence[ProductChange], imported_at: datetime
    ) -> int: ...

    async def latest_change(self) -> datetime | None: ...

    async def remove_unseen_since(self, imported_at: datetime) -> int: ...
