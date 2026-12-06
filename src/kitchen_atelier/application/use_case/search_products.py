from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search
from kitchen_atelier.domain.ingredient.store_product import MIN_SEARCH_LENGTH


class SearchProducts:
    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    async def handle(self, query: str, limit: int = 8) -> list[Food]:
        cleaned = " ".join(normalize_search(query).split())
        if len(cleaned) < MIN_SEARCH_LENGTH:
            return []
        return await self._repository.search(cleaned, limit)
