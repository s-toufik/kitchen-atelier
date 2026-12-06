from kitchen_atelier.application.use_case.search_products import SearchProducts
from tests.support.fakes import FakeProductRepository, make_product


async def test_searches_store_products_with_the_query_tidied() -> None:
    repository = FakeProductRepository([make_product()])

    products = await SearchProducts(repository).handle("  Heinz   Mayonnaise ", 5)

    assert [product.identity.name for product in products] == ["Mayonnaise"]
    assert repository.queries == [("heinz mayonnaise", 5, 0)]


async def test_does_not_search_for_fewer_than_three_letters() -> None:
    repository = FakeProductRepository([make_product()])

    assert await SearchProducts(repository).handle("ma") == []
    assert repository.queries == []
