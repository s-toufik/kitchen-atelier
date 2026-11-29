import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from pycraftcore.repository.port import AsyncRepository

from kitchen_atelier.adapter.outbound.openfoodfacts.product_mapper import SOURCE, SOURCE_VERSION
from kitchen_atelier.adapter.outbound.sql.nutrition_json import (
    nutrition_from_json,
    nutrition_to_json,
)
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_classification import FoodClassification
from kitchen_atelier.domain.ingredient.food_identity import FoodIdentity
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search
from kitchen_atelier.domain.ingredient.store_product import (
    ProductChange,
    StoreProduct,
    product_code,
)

TABLE: str = "kitchen.products"
_COLUMNS: str = (
    "code, name, brand, search_text, quantity, serving_grams, "
    "kcal_per_100g, protein_per_100g, carb_per_100g, fat_per_100g, "
    "nutrition, popularity, modified_at, imported_at"
)
# Each column's type, in `_COLUMNS` order, for one array parameter per column.
_ARRAY_TYPES: tuple[str, ...] = (
    "text[]",
    "text[]",
    "text[]",
    "text[]",
    "text[]",
    "numeric[]",
    "numeric[]",
    "numeric[]",
    "numeric[]",
    "numeric[]",
    "jsonb[]",
    "integer[]",
    "timestamptz[]",
    "timestamptz[]",
)
_UPDATED: str = ", ".join(
    f"{column} = EXCLUDED.{column}" for column in _COLUMNS.split(", ") if column != "code"
)
_NO_CLASSIFICATION: FoodClassification = FoodClassification("", "", "", "", "", "")
# A search keeps to its first words: each one more is another pass over the trigram index.
_MAX_WORDS: int = 6


class SqlProductRepository:
    def __init__(self, repository: AsyncRepository) -> None:
        self._repository = repository

    async def search(self, query: str, limit: int) -> list[Food]:
        words = normalize_search(query).split()[:_MAX_WORDS]
        if not words:
            return []
        matches = " AND ".join("search_text LIKE %s" for _ in words)
        rows = await self._repository.execute(
            f"SELECT {_COLUMNS} FROM {TABLE} WHERE {matches} "
            "ORDER BY popularity DESC, name LIMIT %s",
            (*(f"%{_escape_like(word)}%" for word in words), limit),
        )
        return [_to_food(row) for row in rows]

    async def get(self, barcode: str) -> Food | None:
        rows = await self._repository.execute(
            f"SELECT {_COLUMNS} FROM {TABLE} WHERE code = %s", (barcode,)
        )
        return _to_food(rows[0]) if rows else None

    async def save_changes(self, changes: Sequence[ProductChange], imported_at: datetime) -> int:
        # The latest word on each product wins: an export can list one twice, and a statement may touch a row once.
        latest = {change.barcode: change for change in changes}
        kept = [change.product for change in latest.values() if change.product is not None]
        dropped = [change.barcode for change in latest.values() if change.product is None]
        if dropped:
            await self._repository.execute(
                f"WITH gone AS (DELETE FROM {TABLE} WHERE code = ANY(%s::text[]) RETURNING 1) "
                "SELECT count(*) AS n FROM gone",
                (dropped,),
            )
        if not kept:
            return 0
        columns = list(zip(*(_row(product, imported_at) for product in kept), strict=True))
        arrays = ", ".join(f"%s::{array_type}" for array_type in _ARRAY_TYPES)
        rows = await self._repository.execute(
            f"WITH saved AS (INSERT INTO {TABLE} ({_COLUMNS}) SELECT * FROM unnest({arrays}) "
            f"ON CONFLICT (code) DO UPDATE SET {_UPDATED} RETURNING 1) "
            "SELECT count(*) AS n FROM saved",
            tuple(list(column) for column in columns),
        )
        return int(rows[0]["n"]) if rows else 0

    async def latest_change(self) -> datetime | None:
        rows = await self._repository.execute(f"SELECT max(modified_at) AS latest FROM {TABLE}")
        return rows[0]["latest"] if rows else None

    async def remove_unseen_since(self, imported_at: datetime) -> int:
        rows = await self._repository.execute(
            f"WITH gone AS (DELETE FROM {TABLE} WHERE imported_at < %s RETURNING 1) "
            "SELECT count(*) AS n FROM gone",
            (imported_at,),
        )
        return int(rows[0]["n"]) if rows else 0


def _row(product: StoreProduct, imported_at: datetime) -> tuple[Any, ...]:
    food = product.food
    nutrition = food.nutrition
    brand = food.identity.brand
    return (
        product.barcode,
        food.identity.name,
        brand,
        " ".join(normalize_search(f"{brand or ''} {food.identity.name}").split()),
        product.quantity,
        food.serving_grams,
        nutrition.energy.regulation_1169_kcal,
        nutrition.macronutrients.protein_jones_g,
        nutrition.macronutrients.carbohydrates_g,
        nutrition.macronutrients.fat_g,
        json.dumps(nutrition_to_json(nutrition)),
        product.popularity,
        food.updated_at,
        imported_at,
    )


def _to_food(row: dict[str, Any]) -> Food:
    nutrition = row.get("nutrition") or {}
    return Food(
        identity=FoodIdentity(
            ciqual_code=product_code(row["code"]), name=row["name"], brand=row.get("brand")
        ),
        classification=_NO_CLASSIFICATION,
        nutrition=nutrition_from_json(
            json.loads(nutrition) if isinstance(nutrition, str) else nutrition
        ),
        source=SOURCE,
        source_version=SOURCE_VERSION,
        updated_at=row["modified_at"],
        serving_grams=row.get("serving_grams"),
    )


def _escape_like(word: str) -> str:
    return word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
