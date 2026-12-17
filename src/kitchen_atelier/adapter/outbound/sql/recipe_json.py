from typing import Any

from kitchen_atelier.domain.recipe.ingredient_line import IngredientLine
from kitchen_atelier.domain.recipe.recipe_draft import Sensory, Step
from kitchen_atelier.domain.recipe.unit import Unit


def lines_to_json(lines: tuple[IngredientLine, ...]) -> list[dict[str, Any]]:
    return [
        {
            "name": line.name,
            "quantity": line.quantity,
            "unit": line.unit.value,
            "kcal_per_100g": line.kcal_per_100g,
            "protein_per_100g": line.protein_per_100g,
            "carb_per_100g": line.carb_per_100g,
            "fat_per_100g": line.fat_per_100g,
            "ingredient_ref_id": line.ingredient_ref_id,
            "grams_per_piece": line.grams_per_piece,
            "density": line.density,
        }
        for line in lines
    ]


def lines_from_json(values: list[dict[str, Any]]) -> tuple[IngredientLine, ...]:
    return tuple(
        IngredientLine(
            name=value["name"],
            quantity=value["quantity"],
            unit=Unit(value["unit"]),
            kcal_per_100g=value["kcal_per_100g"],
            protein_per_100g=value["protein_per_100g"],
            carb_per_100g=value["carb_per_100g"],
            fat_per_100g=value["fat_per_100g"],
            ingredient_ref_id=value.get("ingredient_ref_id"),
            grams_per_piece=value.get("grams_per_piece"),
            density=value.get("density"),
        )
        for value in values
    )


def steps_to_json(steps: tuple[Step, ...]) -> list[dict[str, Any]]:
    return [{"text": step.text, "tags": list(step.tags)} for step in steps]


def steps_from_json(values: list[dict[str, Any]]) -> tuple[Step, ...]:
    return tuple(Step(text=value["text"], tags=tuple(value["tags"])) for value in values)


def sensory_to_json(sensory: Sensory) -> dict[str, str]:
    return {
        "seasoning": sensory.seasoning,
        "acidity": sensory.acidity,
        "texture": sensory.texture,
    }


def sensory_from_json(value: dict[str, str]) -> Sensory:
    return Sensory(**value)
