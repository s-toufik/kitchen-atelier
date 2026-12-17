from typing import Any

from psycopg.types.json import Jsonb
from pycraftcore.repository.port import AsyncRepository, AsyncTransactionalRepository

from kitchen_atelier.adapter.outbound.sql.recipe_json import (
    lines_from_json,
    lines_to_json,
    sensory_from_json,
    sensory_to_json,
    steps_from_json,
    steps_to_json,
)
from kitchen_atelier.domain.recipe.recipe import Recipe
from kitchen_atelier.domain.recipe.recipe_draft import RecipeDraft
from kitchen_atelier.domain.recipe.recipe_version import RecipeVersion

RECIPES: str = "kitchen.recipes"
VERSIONS: str = "kitchen.recipe_versions"
_RECIPE_COLUMNS: str = "id, title, course, current_version_number, created_at, updated_at"
_VERSION_COLUMNS: str = (
    "recipe_id, version_number, saved_at, title, subtitle, course, portions, "
    "prep_time_minutes, cook_time_minutes, ingredients, steps, sensory, notes"
)


class SqlRecipeRepository:
    def __init__(self, repository: AsyncTransactionalRepository) -> None:
        self._repository = repository

    async def get(self, recipe_id: str) -> Recipe | None:
        rows = await self._repository.execute(
            f"SELECT {_RECIPE_COLUMNS} FROM {RECIPES} WHERE id = %s", (recipe_id,)
        )
        return _to_recipe(rows[0]) if rows else None

    async def list_recipes(self) -> list[Recipe]:
        rows = await self._repository.execute(
            f"SELECT {_RECIPE_COLUMNS} FROM {RECIPES} ORDER BY created_at, id"
        )
        return [_to_recipe(row) for row in rows]

    async def get_version(self, recipe_id: str, version_number: int) -> RecipeVersion | None:
        rows = await self._repository.execute(
            f"SELECT {_VERSION_COLUMNS} FROM {VERSIONS} "
            "WHERE recipe_id = %s AND version_number = %s",
            (recipe_id, version_number),
        )
        return _to_version(rows[0]) if rows else None

    async def list_versions(self, recipe_id: str) -> list[RecipeVersion]:
        rows = await self._repository.execute(
            f"SELECT {_VERSION_COLUMNS} FROM {VERSIONS} "
            "WHERE recipe_id = %s ORDER BY version_number",
            (recipe_id,),
        )
        return [_to_version(row) for row in rows]

    async def save(self, recipe: Recipe, version: RecipeVersion) -> None:
        async with self._repository.transaction() as transaction:
            await _save_recipe(transaction, recipe)
            await _save_version(transaction, version)

    async def delete(self, recipe_id: str) -> None:
        await self._repository.execute(f"DELETE FROM {RECIPES} WHERE id = %s", (recipe_id,))


async def _save_recipe(transaction: AsyncRepository, recipe: Recipe) -> None:
    await transaction.execute(
        f"INSERT INTO {RECIPES} ({_RECIPE_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, course = EXCLUDED.course, "
        "current_version_number = EXCLUDED.current_version_number, "
        "updated_at = EXCLUDED.updated_at",
        (
            recipe.id,
            recipe.title,
            recipe.course,
            recipe.current_version_number,
            recipe.created_at,
            recipe.updated_at,
        ),
    )


async def _save_version(transaction: AsyncRepository, version: RecipeVersion) -> None:
    draft = version.draft
    await transaction.execute(
        f"INSERT INTO {VERSIONS} ({_VERSION_COLUMNS}) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            version.recipe_id,
            version.version_number,
            version.saved_at,
            draft.title,
            draft.subtitle,
            draft.course,
            draft.portions,
            draft.prep_time_minutes,
            draft.cook_time_minutes,
            Jsonb(lines_to_json(draft.ingredients)),
            Jsonb(steps_to_json(draft.steps)),
            Jsonb(sensory_to_json(draft.sensory)),
            draft.notes,
        ),
    )


def _to_recipe(row: dict[str, Any]) -> Recipe:
    return Recipe(
        id=row["id"],
        title=row["title"],
        course=row["course"],
        current_version_number=row["current_version_number"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _to_version(row: dict[str, Any]) -> RecipeVersion:
    return RecipeVersion(
        recipe_id=row["recipe_id"],
        version_number=row["version_number"],
        saved_at=row["saved_at"],
        draft=RecipeDraft(
            title=row["title"],
            subtitle=row["subtitle"],
            course=row["course"],
            portions=row["portions"],
            prep_time_minutes=row["prep_time_minutes"],
            cook_time_minutes=row["cook_time_minutes"],
            ingredients=lines_from_json(row["ingredients"]),
            steps=steps_from_json(row["steps"]),
            sensory=sensory_from_json(row["sensory"]),
            notes=row["notes"],
        ),
    )
