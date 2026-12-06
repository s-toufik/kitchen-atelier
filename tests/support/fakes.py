from collections.abc import AsyncIterator, Iterable, Sequence
from datetime import UTC, datetime
from decimal import Decimal

from kitchen_atelier.domain.ingredient.energy import Energy
from kitchen_atelier.domain.ingredient.fatty_acids import FattyAcids
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_classification import FoodClassification
from kitchen_atelier.domain.ingredient.food_identity import FoodIdentity
from kitchen_atelier.domain.ingredient.food_source import FoodSource
from kitchen_atelier.domain.ingredient.macronutrients import Macronutrients
from kitchen_atelier.domain.ingredient.minerals import Minerals
from kitchen_atelier.domain.ingredient.normalize_search import normalize_search
from kitchen_atelier.domain.ingredient.nutritional_composition import NutritionalComposition
from kitchen_atelier.domain.ingredient.store_product import ProductChange, StoreProduct
from kitchen_atelier.domain.ingredient.sugars import Sugars
from kitchen_atelier.domain.ingredient.vitamins import Vitamins
from kitchen_atelier.domain.recipe.recipe import Recipe
from kitchen_atelier.domain.recipe.recipe_version import RecipeVersion

_NO_CLASSIFICATION = FoodClassification("", "", "", "", "", "")


def make_ingredient(
    ciqual_code: str = "1",
    name_fr: str = "Riz",
    *,
    kcal_per_100g: float = 130,
    protein_per_100g: float = 2.7,
    carb_per_100g: float = 28.0,
    fat_per_100g: float = 0.3,
    source: str = "ciqual",
    updated_at: datetime | None = None,
) -> Food:
    return Food(
        identity=FoodIdentity(ciqual_code=ciqual_code, name=name_fr),
        classification=_NO_CLASSIFICATION,
        nutrition=NutritionalComposition(
            energy=Energy(regulation_1169_kcal=Decimal(str(kcal_per_100g))),
            macronutrients=Macronutrients(
                protein_jones_g=Decimal(str(protein_per_100g)),
                carbohydrates_g=Decimal(str(carb_per_100g)),
                fat_g=Decimal(str(fat_per_100g)),
            ),
            sugars=Sugars(),
            fatty_acids=FattyAcids(),
            minerals=Minerals(),
            vitamins=Vitamins(),
        ),
        source=source,
        source_version="Ciqual 2020" if source == "ciqual" else "",
        updated_at=updated_at or datetime.now(UTC),
    )


class FakeRecipeRepository:
    def __init__(self) -> None:
        self.recipes: dict[str, Recipe] = {}
        self.versions: dict[tuple[str, int], RecipeVersion] = {}

    async def get(self, recipe_id: str) -> Recipe | None:
        return self.recipes.get(recipe_id)

    async def list_recipes(self) -> list[Recipe]:
        return list(self.recipes.values())

    async def get_version(self, recipe_id: str, version_number: int) -> RecipeVersion | None:
        return self.versions.get((recipe_id, version_number))

    async def list_versions(self, recipe_id: str) -> list[RecipeVersion]:
        return [
            version
            for (recipe_id_key, _), version in self.versions.items()
            if recipe_id_key == recipe_id
        ]

    async def save(self, recipe: Recipe, version: RecipeVersion) -> None:
        self.versions[(version.recipe_id, version.version_number)] = version
        self.recipes[recipe.id] = recipe

    async def delete(self, recipe_id: str) -> None:
        self.versions = {
            key: version for key, version in self.versions.items() if key[0] != recipe_id
        }
        self.recipes.pop(recipe_id, None)


class FakeIngredientRepository:
    def __init__(self) -> None:
        self.by_code: dict[str, Food] = {}

    async def find(
        self, text: str, sources: frozenset[FoodSource], limit: int, offset: int
    ) -> list[Food]:
        return self._matching(text, sources)[offset : offset + limit]

    async def count(self, text: str, sources: frozenset[FoodSource]) -> int:
        return len(self._matching(text, sources))

    def _matching(self, text: str, sources: frozenset[FoodSource]) -> list[Food]:
        return sorted(
            (
                food
                for food in self.by_code.values()
                if text in normalize_search(food.identity.name) and food.source in sources
            ),
            key=lambda food: food.identity.name,
        )

    async def get(self, ciqual_code: str) -> Food | None:
        return self.by_code.get(ciqual_code)

    async def get_by_name(self, name_search: str) -> Food | None:
        for food in self.by_code.values():
            if normalize_search(food.identity.name) == name_search:
                return food
        return None

    async def upsert_many(self, foods: Iterable[Food]) -> int:
        changed = 0
        for food in foods:
            existing = self.by_code.get(food.identity.ciqual_code)
            if existing is None or existing != food:
                changed += 1
            self.by_code[food.identity.ciqual_code] = food
        return changed


class FakeIngredientSource:
    def __init__(self, foods: list[Food]) -> None:
        self._foods = foods

    async def fetch_all(self) -> list[Food]:
        return self._foods


def make_product(
    barcode: str = "5000157076397", name: str = "Mayonnaise", **macros: float
) -> StoreProduct:
    food = make_ingredient(f"off:{barcode}", name, source="openfoodfacts", **macros)
    return StoreProduct(food=food)


class FakeProductRepository:
    def __init__(self, products: list[StoreProduct] | None = None) -> None:
        self.saved: dict[str, tuple[StoreProduct, datetime]] = {
            product.barcode: (product, datetime(2026, 1, 1, tzinfo=UTC))
            for product in products or []
        }
        self.queries: list[tuple[str, int, int]] = []
        self.batches: list[int] = []

    async def search(self, query: str, limit: int, offset: int = 0) -> list[Food]:
        self.queries.append((query, limit, offset))
        return [product.food for product, _ in self.saved.values()][offset : offset + limit]

    async def get(self, barcode: str) -> Food | None:
        entry = self.saved.get(barcode)
        return entry[0].food if entry else None

    async def save_changes(self, changes: Sequence[ProductChange], imported_at: datetime) -> int:
        self.batches.append(len(changes))
        kept = 0
        for change in changes:
            if change.product is None:
                self.saved.pop(change.barcode, None)
            else:
                self.saved[change.barcode] = (change.product, imported_at)
                kept += 1
        return kept

    async def latest_change(self) -> datetime | None:
        return max((product.food.updated_at for product, _ in self.saved.values()), default=None)

    async def remove_unseen_since(self, imported_at: datetime) -> int:
        unseen = [barcode for barcode, (_, seen) in self.saved.items() if seen < imported_at]
        for barcode in unseen:
            del self.saved[barcode]
        return len(unseen)


class FakeProductSource:
    """Open Food Facts' exports: every product, and the daily changes reaching back to `oldest`."""

    def __init__(
        self,
        everything: list[ProductChange],
        daily: list[ProductChange] | None = None,
        oldest: datetime | None = None,
    ) -> None:
        self._everything = everything
        self._daily = daily or []
        self._oldest = oldest
        self.read_everything = False
        self.asked_since: datetime | None = None

    async def everything(self) -> AsyncIterator[ProductChange]:
        self.read_everything = True
        for change in self._everything:
            yield change

    async def changes_since(self, since: datetime) -> AsyncIterator[ProductChange] | None:
        self.asked_since = since
        if self._oldest is None or since < self._oldest:
            return None
        return _iterate(self._daily)


async def _iterate(changes: list[ProductChange]) -> AsyncIterator[ProductChange]:
    for change in changes:
        yield change
