from kitchen_atelier.application.port.outbound.ingredient_repository_port import (
    IngredientRepository,
)
from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_source import CATALOG_SOURCES, FoodSource
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search
from kitchen_atelier.domain.ingredient.store_product import MIN_SEARCH_LENGTH


class BrowseIngredients:
    def __init__(self, ingredients: IngredientRepository, products: ProductRepository) -> None:
        self._ingredients = ingredients
        self._products = products

    async def handle(
        self, query: str, sources: frozenset[FoodSource], limit: int = 50, offset: int = 0
    ) -> list[Food]:
        text = " ".join(normalize_search(query).split())
        catalog = sources & CATALOG_SOURCES
        found = await self._ingredients.find(text, catalog, limit, offset) if catalog else []
        if not self._reaches_stores(text, sources) or len(found) == limit:
            return found
        before = await self._ingredients.count(text, catalog) if catalog else 0
        stores = await self._products.search(text, limit - len(found), max(0, offset - before))
        return found + stores

    @staticmethod
    def _reaches_stores(text: str, sources: frozenset[FoodSource]) -> bool:
        searchable = not text or len(text) >= MIN_SEARCH_LENGTH
        return FoodSource.OPEN_FOOD_FACTS in sources and searchable
