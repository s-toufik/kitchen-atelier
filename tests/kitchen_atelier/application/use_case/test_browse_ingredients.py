from kitchen_atelier.application.use_case.browse_ingredients import BrowseIngredients
from kitchen_atelier.domain.ingredient.food_source import CATALOG_SOURCES, FoodSource
from tests.support.fakes import (
    FakeIngredientRepository,
    FakeProductRepository,
    make_ingredient,
    make_product,
)

EVERY_SOURCE = frozenset(FoodSource)


async def _browse(
    query: str,
    sources: frozenset[FoodSource],
    limit: int = 50,
    offset: int = 0,
    *,
    products: FakeProductRepository | None = None,
) -> list[str]:
    ingredients = FakeIngredientRepository()
    await ingredients.upsert_many(
        [
            make_ingredient("1", "Oignon, cru"),
            make_ingredient("2", "Ail, cru"),
            make_ingredient("custom-1", "Pâte à crêpes", source="custom"),
        ]
    )
    browse = BrowseIngredients(ingredients, products or FakeProductRepository())
    return [food.identity.name for food in await browse.handle(query, sources, limit, offset)]


def _stores() -> FakeProductRepository:
    return FakeProductRepository(
        [make_product(str(code), f"Produit {code}") for code in range(1, 5)]
    )


async def test_pages_through_the_catalog_by_name() -> None:
    assert await _browse("", CATALOG_SOURCES, 2) == ["Ail, cru", "Oignon, cru"]
    assert await _browse("", CATALOG_SOURCES, 2, 2) == ["Pâte à crêpes"]


async def test_keeps_to_the_picked_source() -> None:
    assert await _browse("", frozenset({FoodSource.CUSTOM})) == ["Pâte à crêpes"]


async def test_tidies_the_query_before_matching() -> None:
    assert await _browse("  OIGNON  ", CATALOG_SOURCES) == ["Oignon, cru"]


async def test_continues_into_store_products_once_the_catalog_runs_out() -> None:
    stores = _stores()

    pages = [await _browse("", EVERY_SOURCE, 2, offset, products=stores) for offset in (0, 2, 4)]

    assert pages == [
        ["Ail, cru", "Oignon, cru"],
        ["Pâte à crêpes", "Produit 1"],
        ["Produit 2", "Produit 3"],
    ]
    assert stores.queries == [("", 1, 0), ("", 2, 1)]


async def test_browses_store_products_alone_without_a_query() -> None:
    stores = _stores()

    names = await _browse("", frozenset({FoodSource.OPEN_FOOD_FACTS}), 2, 2, products=stores)

    assert names == ["Produit 3", "Produit 4"]
    assert stores.queries == [("", 2, 2)]


async def test_leaves_the_stores_alone_for_fewer_than_three_letters() -> None:
    stores = _stores()

    assert await _browse("ai", EVERY_SOURCE, products=stores) == ["Ail, cru"]
    assert stores.queries == []
