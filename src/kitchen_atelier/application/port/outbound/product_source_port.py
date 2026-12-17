from collections.abc import AsyncIterator
from datetime import datetime
from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.store_product import ProductChange


@runtime_checkable
class ProductSource(Protocol):
    def everything(self) -> AsyncIterator[ProductChange]: ...

    async def changes_since(self, since: datetime) -> AsyncIterator[ProductChange] | None: ...
