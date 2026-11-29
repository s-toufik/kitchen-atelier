from kitchen_atelier.application.port.outbound.ingredient_repository_port import (
    IngredientRepository,
)
from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.store_product import barcode_of


class GetIngredient:
    def __init__(
        self, repository: IngredientRepository, products: ProductRepository | None = None
    ) -> None:
        self._repository = repository
        self._products = products

    async def handle(self, ciqual_code: str) -> Food | None:
        barcode = barcode_of(ciqual_code)
        if barcode is None:
            return await self._repository.get(ciqual_code)
        return await self._products.get(barcode) if self._products is not None else None
