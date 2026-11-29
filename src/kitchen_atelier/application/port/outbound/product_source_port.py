from collections.abc import AsyncIterator
from datetime import datetime
from typing import Protocol, runtime_checkable

from kitchen_atelier.domain.ingredient.store_product import ProductChange


@runtime_checkable
class ProductSource(Protocol):
    """Open Food Facts' exports: every product at once, or the daily changes."""

    def everything(self) -> AsyncIterator[ProductChange]:
        """Every product the catalog keeps, from the full export."""
        ...

    async def changes_since(self, since: datetime) -> AsyncIterator[ProductChange] | None:
        """Each product changed after `since`, kept or not; None when the daily changes no longer reach back
        that far, and only the full export can bring the catalog up to date."""
        ...
