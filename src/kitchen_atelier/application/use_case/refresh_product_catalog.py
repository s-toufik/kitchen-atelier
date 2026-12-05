from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

from pycraftcore.logger.port import Logger

from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.application.port.outbound.product_source_port import ProductSource
from kitchen_atelier.domain.ingredient.store_product import ProductChange

BATCH_SIZE: int = 500
PROGRESS_EVERY: int = 100_000


class RefreshProductCatalog:
    def __init__(
        self,
        source: ProductSource,
        repository: ProductRepository,
        logger: Logger,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._repository = repository
        self._logger = logger
        self._clock = clock

    async def handle(self, *, full: bool = False) -> int:
        started = self._clock()
        since = None if full else await self._repository.latest_change()
        changes = await self._source.changes_since(since) if since is not None else None
        if changes is not None:
            saved = await self._save(changes, started)
            self._logger.info(f"Product catalog: {saved} products saved from the daily changes")
            return saved

        self._logger.info("Product catalog: importing every product from the full export")
        saved = await self._save(self._source.everything(), started)
        if saved == 0:
            self._logger.warning("The full export kept no product; the catalog is left as it was")
            return 0
        removed = await self._repository.remove_unseen_since(started)
        self._logger.info(
            f"Product catalog: {saved} products saved, {removed} no longer listed removed"
        )
        return saved

    async def _save(self, changes: AsyncIterator[ProductChange], imported_at: datetime) -> int:
        saved = 0
        batch: list[ProductChange] = []
        async for change in changes:
            batch.append(change)
            if len(batch) >= BATCH_SIZE:
                saved = await self._save_batch(batch, imported_at, saved)
                batch = []
        if batch:
            saved = await self._save_batch(batch, imported_at, saved)
        return saved

    async def _save_batch(
        self, batch: list[ProductChange], imported_at: datetime, saved_before: int
    ) -> int:
        saved = saved_before + await self._repository.save_changes(batch, imported_at)
        if saved // PROGRESS_EVERY > saved_before // PROGRESS_EVERY:
            self._logger.info(f"Product catalog: {saved} products saved so far")
        return saved
