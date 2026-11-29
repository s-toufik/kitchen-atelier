from kitchen_atelier.application.use_case.get_ingredient import GetIngredient
from tests.support.fakes import (
    FakeIngredientRepository,
    FakeProductRepository,
    make_ingredient,
    make_product,
)


async def test_reads_a_ciqual_food_from_the_catalog() -> None:
    repository = FakeIngredientRepository()
    repository.by_code["20047"] = make_ingredient("20047", "Oignon, cru")

    food = await GetIngredient(repository, FakeProductRepository()).handle("20047")

    assert food is not None
    assert food.identity.name == "Oignon, cru"


async def test_reads_a_store_product_by_its_barcode() -> None:
    products = FakeProductRepository([make_product("5000157076397", "Mayonnaise")])

    food = await GetIngredient(FakeIngredientRepository(), products).handle("off:5000157076397")

    assert food is not None
    assert food.identity.name == "Mayonnaise"


async def test_finds_no_store_product_without_a_product_repository() -> None:
    assert await GetIngredient(FakeIngredientRepository()).handle("off:5000157076397") is None
