from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from kitchen_atelier.adapter.outbound.sql.recipe_json import lines_to_json
from kitchen_atelier.adapter.outbound.sql.recipe_repository import SqlRecipeRepository
from kitchen_atelier.domain.recipe.ingredient_line import IngredientLine
from kitchen_atelier.domain.recipe.recipe import Recipe
from kitchen_atelier.domain.recipe.recipe_draft import RecipeDraft, Sensory, Step
from kitchen_atelier.domain.recipe.recipe_version import RecipeVersion
from kitchen_atelier.domain.recipe.unit import Unit
from tests.support.recording_database import RecordingTransactionalDatabase

SAVED_AT = datetime(2026, 11, 28, tzinfo=UTC)
GARLIC = IngredientLine(
    name="Ail, cru",
    quantity=2,
    unit=Unit.PIECE,
    kcal_per_100g=131,
    protein_per_100g=5.8,
    carb_per_100g=21.2,
    fat_per_100g=0.5,
    ingredient_ref_id="11000",
    grams_per_piece=5,
)
OIL = IngredientLine(
    name="Huile d'olive",
    quantity=3,
    unit=Unit.TABLESPOON,
    kcal_per_100g=900,
    protein_per_100g=0,
    carb_per_100g=0,
    fat_per_100g=100,
    density=0.92,
)
DRAFT = RecipeDraft(
    title="Vinaigrette",
    subtitle="",
    course="Sauce / Jus",
    portions=4,
    prep_time_minutes=5,
    cook_time_minutes=0,
    ingredients=(GARLIC, OIL),
    steps=(Step("Whisk", ("mix",)),),
    sensory=Sensory(seasoning="Bold"),
    notes="Keeps a week",
)
VERSION = RecipeVersion(recipe_id="r1", version_number=1, saved_at=SAVED_AT, draft=DRAFT)
RECIPE = Recipe.start("r1", VERSION, SAVED_AT)


def _version_row() -> dict:
    return {
        "recipe_id": "r1",
        "version_number": 1,
        "saved_at": SAVED_AT,
        "title": "Vinaigrette",
        "subtitle": "",
        "course": "Sauce / Jus",
        "portions": 4,
        "prep_time_minutes": 5,
        "cook_time_minutes": 0,
        "ingredients": lines_to_json(DRAFT.ingredients),
        "steps": [{"text": "Whisk", "tags": ["mix"]}],
        "sensory": {"seasoning": "Bold", "acidity": "Balanced", "texture": "Spot-On"},
        "notes": "Keeps a week",
    }


async def test_a_recipe_and_its_version_are_saved_in_one_transaction() -> None:
    database = RecordingTransactionalDatabase()

    await SqlRecipeRepository(database).save(RECIPE, VERSION)

    [(recipe_sql, recipe_values), (version_sql, version_values)] = database.statements
    assert database.transactions == 1
    assert recipe_sql.startswith("INSERT INTO kitchen.recipes")
    assert "ON CONFLICT (id) DO UPDATE" in recipe_sql
    assert recipe_values == ("r1", "Vinaigrette", "Sauce / Jus", 1, SAVED_AT, SAVED_AT)
    assert version_sql.startswith("INSERT INTO kitchen.recipe_versions")
    assert "ON CONFLICT" not in version_sql
    assert isinstance(version_values[9], Jsonb)
    assert version_values[9].obj == lines_to_json(DRAFT.ingredients)


async def test_a_saved_version_reads_back_with_each_lines_own_weights() -> None:
    database = RecordingTransactionalDatabase([_version_row()])

    read_back = await SqlRecipeRepository(database).get_version("r1", 1)

    assert read_back == VERSION
    assert read_back is not None and read_back.draft.ingredients[0].grams == 10


async def test_optional_line_weights_left_out_of_the_json_stay_unset() -> None:
    row = _version_row()
    for line in row["ingredients"]:
        del line["grams_per_piece"], line["density"], line["ingredient_ref_id"]
    database = RecordingTransactionalDatabase([row])

    read_back = await SqlRecipeRepository(database).get_version("r1", 1)

    assert read_back is not None
    assert {line.grams_per_piece for line in read_back.draft.ingredients} == {None}


async def test_recipes_list_oldest_first_and_a_missing_one_is_none() -> None:
    row = {
        "id": "r1",
        "title": "Vinaigrette",
        "course": "Sauce / Jus",
        "current_version_number": 1,
        "created_at": SAVED_AT,
        "updated_at": SAVED_AT,
    }
    database = RecordingTransactionalDatabase([row], [])
    repository = SqlRecipeRepository(database)

    assert await repository.list_recipes() == [RECIPE]
    assert await repository.get("missing") is None
    assert "ORDER BY created_at, id" in database.statements[0][0]


async def test_deleting_a_recipe_deletes_it_and_the_database_drops_its_versions() -> None:
    database = RecordingTransactionalDatabase()

    await SqlRecipeRepository(database).delete("r1")

    assert database.statements == [("DELETE FROM kitchen.recipes WHERE id = %s", ("r1",))]
