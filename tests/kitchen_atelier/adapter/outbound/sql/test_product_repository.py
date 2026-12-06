import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from kitchen_atelier.adapter.outbound.sql.product_repository import SqlProductRepository
from kitchen_atelier.domain.ingredient.store_product import ProductChange
from tests.support.fakes import make_product
from tests.support.recording_database import RecordingDatabase

IMPORTED = datetime(2026, 11, 28, 5, 30, tzinfo=UTC)


def _row(barcode: str, name: str, brand: str | None) -> dict[str, Any]:
    return {
        "code": barcode,
        "name": name,
        "brand": brand,
        "search_text": "",
        "quantity": "540g",
        "serving_grams": Decimal(15),
        "kcal_per_100g": Decimal(644),
        "protein_per_100g": Decimal("0.8"),
        "carb_per_100g": Decimal(3),
        "fat_per_100g": Decimal(70),
        "nutrition": {"energy": {"regulation_1169_kcal": "644"}, "macronutrients": {"fat_g": "70"}},
        "popularity": 120,
        "modified_at": IMPORTED,
        "imported_at": IMPORTED,
    }


async def test_searches_every_word_in_brand_and_name_most_scanned_first() -> None:
    database = RecordingDatabase([_row("8715700116648", "Mayonnaise", "Heinz")])

    [food] = await SqlProductRepository(database).search("Heinz MAYO 100%", 8, 16)

    query, parameters = database.statements[0]
    assert query.count("search_text LIKE %s") == 3
    assert "ORDER BY popularity DESC, name LIMIT %s OFFSET %s" in query
    assert parameters == ("%heinz%", "%mayo%", "%100\\%%", 8, 16)
    assert food.identity.ciqual_code == "off:8715700116648"
    assert food.identity.brand == "Heinz"
    assert food.serving_grams == Decimal(15)
    assert food.nutrition.energy.regulation_1169_kcal == Decimal(644)
    assert food.source == "openfoodfacts"


async def test_browses_every_product_most_scanned_first_without_a_query() -> None:
    database = RecordingDatabase([_row("8715700116648", "Mayonnaise", "Heinz")])

    [food] = await SqlProductRepository(database).search("", 50, 100)

    query, parameters = database.statements[0]
    assert "WHERE" not in query
    assert query.endswith("FROM kitchen.products ORDER BY popularity DESC, name LIMIT %s OFFSET %s")
    assert parameters == (50, 100)
    assert food.identity.name == "Mayonnaise"


async def test_saves_kept_products_in_one_statement_and_drops_the_others() -> None:
    database = RecordingDatabase([], [{"n": 2}])
    changes = [
        ProductChange("1", make_product("1", "Mayonnaise")),
        ProductChange("2", None),
        ProductChange("3", make_product("3", "Ketchup")),
        ProductChange("1", make_product("1", "Mayonnaise légère")),
    ]

    saved = await SqlProductRepository(database).save_changes(changes, IMPORTED)

    assert saved == 2
    (delete, deleted), (insert, columns) = database.statements
    assert delete.startswith("WITH gone AS (DELETE FROM kitchen.products WHERE code = ANY")
    assert deleted == (["2"],)
    assert "unnest(" in insert and "ON CONFLICT (code) DO UPDATE" in insert
    codes, names, _brands, search_texts = columns[:4]
    assert codes == ["1", "3"]
    assert names == ["Mayonnaise légère", "Ketchup"]
    assert search_texts == ["mayonnaise legere", "ketchup"]
    assert json.loads(columns[10][0])["energy"]["regulation_1169_kcal"] == "130"
    assert columns[13] == [IMPORTED, IMPORTED]


async def test_finds_the_latest_change_and_removes_what_an_import_did_not_see() -> None:
    database = RecordingDatabase([{"latest": IMPORTED}], [{"n": 4}])
    repository = SqlProductRepository(database)

    assert await repository.latest_change() == IMPORTED
    assert await repository.remove_unseen_since(IMPORTED) == 4
    assert database.statements[1][1] == (IMPORTED,)
