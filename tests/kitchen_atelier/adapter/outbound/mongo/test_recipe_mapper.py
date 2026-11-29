from datetime import UTC, datetime

from kitchen_atelier.adapter.outbound.mongo.recipe_mapper import (
    version_from_document,
    version_to_document,
)
from kitchen_atelier.domain.recipe.ingredient_line import IngredientLine
from kitchen_atelier.domain.recipe.recipe_draft import RecipeDraft
from kitchen_atelier.domain.recipe.recipe_version import RecipeVersion
from kitchen_atelier.domain.recipe.unit import Unit


def _version(*lines: IngredientLine) -> RecipeVersion:
    draft = RecipeDraft(
        title="Vinaigrette",
        subtitle="",
        course="Sauce / Jus",
        portions=4,
        prep_time_minutes=5,
        cook_time_minutes=0,
        ingredients=lines,
        steps=(),
    )
    return RecipeVersion(
        recipe_id="r1", version_number=1, saved_at=datetime(2026, 11, 28, tzinfo=UTC), draft=draft
    )


def test_keeps_each_lines_own_weights() -> None:
    garlic = IngredientLine(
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
    oil = IngredientLine(
        name="Huile d'olive",
        quantity=3,
        unit=Unit.TABLESPOON,
        kcal_per_100g=900,
        protein_per_100g=0,
        carb_per_100g=0,
        fat_per_100g=100,
        density=0.92,
    )

    read_back = version_from_document(version_to_document(_version(garlic, oil)))

    assert read_back.draft.ingredients == (garlic, oil)
    assert read_back.draft.ingredients[0].grams == 10


def test_reads_a_line_saved_before_lines_had_weights() -> None:
    document = version_to_document(
        _version(
            IngredientLine(
                name="Oignon",
                quantity=1,
                unit=Unit.PIECE,
                kcal_per_100g=40,
                protein_per_100g=1.1,
                carb_per_100g=7.6,
                fat_per_100g=0.1,
            )
        )
    )
    for line in document["ingredients"]:
        del line["grams_per_piece"], line["density"]

    [onion] = version_from_document(document).draft.ingredients

    assert onion.grams_per_piece is None
    assert onion.grams == 50
