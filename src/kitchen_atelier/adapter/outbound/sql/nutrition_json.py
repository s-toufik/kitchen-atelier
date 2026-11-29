"""A food's full nutrition as the JSON a `nutrition jsonb` column holds: decimals as strings, absent values as null."""

from dataclasses import asdict
from decimal import Decimal
from typing import Any

from kitchen_atelier.domain.ingredient.energy import Energy
from kitchen_atelier.domain.ingredient.fatty_acids import FattyAcids
from kitchen_atelier.domain.ingredient.macronutrients import Macronutrients
from kitchen_atelier.domain.ingredient.minerals import Minerals
from kitchen_atelier.domain.ingredient.nutritional_composition import NutritionalComposition
from kitchen_atelier.domain.ingredient.sugars import Sugars
from kitchen_atelier.domain.ingredient.vitamins import Vitamins


def nutrition_to_json(nutrition: NutritionalComposition) -> dict[str, Any]:
    return {
        "energy": _encode(asdict(nutrition.energy)),
        "macronutrients": _encode(asdict(nutrition.macronutrients)),
        "sugars": _encode(asdict(nutrition.sugars)),
        "fatty_acids": _encode(asdict(nutrition.fatty_acids)),
        "minerals": _encode(asdict(nutrition.minerals)),
        "vitamins": _encode(asdict(nutrition.vitamins)),
    }


def nutrition_from_json(data: dict[str, Any]) -> NutritionalComposition:
    return NutritionalComposition(
        energy=Energy(**_decode(data.get("energy") or {})),
        macronutrients=Macronutrients(**_decode(data.get("macronutrients") or {})),
        sugars=Sugars(**_decode(data.get("sugars") or {})),
        fatty_acids=FattyAcids(**_decode(data.get("fatty_acids") or {})),
        minerals=Minerals(**_decode(data.get("minerals") or {})),
        vitamins=Vitamins(**_decode(data.get("vitamins") or {})),
    )


def _encode(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: str(value) if isinstance(value, Decimal) else value for key, value in values.items()
    }


def _decode(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: Decimal(value) if isinstance(value, str) else value for key, value in values.items()
    }
