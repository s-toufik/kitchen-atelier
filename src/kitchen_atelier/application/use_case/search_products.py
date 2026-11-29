from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search

# Shorter queries match most of the catalog and cannot use its trigram index.
MIN_QUERY_LENGTH: int = 3


class SearchProducts:
    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    async def handle(self, query: str, limit: int = 8) -> list[Food]:
        cleaned = " ".join(normalize_search(query).split())
        if len(cleaned) < MIN_QUERY_LENGTH:
            return []
        return await self._repository.search(cleaned, limit)
