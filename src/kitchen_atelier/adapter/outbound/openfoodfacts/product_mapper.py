"""An Open Food Facts product document, as each line of its JSON exports holds one, read as a store product."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from kitchen_atelier.domain.ingredient.energy import Energy
from kitchen_atelier.domain.ingredient.energy_check import energy_is_plausible
from kitchen_atelier.domain.ingredient.fatty_acids import FattyAcids
from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_classification import FoodClassification
from kitchen_atelier.domain.ingredient.food_identity import FoodIdentity
from kitchen_atelier.domain.ingredient.food_source import FoodSource
from kitchen_atelier.domain.ingredient.macronutrients import Macronutrients
from kitchen_atelier.domain.ingredient.minerals import Minerals
from kitchen_atelier.domain.ingredient.nutritional_composition import NutritionalComposition
from kitchen_atelier.domain.ingredient.store_product import (
    ProductChange,
    StoreProduct,
    product_code,
)
from kitchen_atelier.domain.ingredient.sugars import Sugars
from kitchen_atelier.domain.ingredient.vitamins import Vitamins

SOURCE: str = FoodSource.OPEN_FOOD_FACTS.value
SOURCE_VERSION: str = "Open Food Facts"

# Open Food Facts' own checks for a nutrition table that contradicts itself.
_ENERGY_ERRORS: frozenset[str] = frozenset(
    {
        "en:energy-value-in-kcal-does-not-match-value-computed-from-other-nutrients",
        "en:energy-value-in-kj-does-not-match-value-computed-from-other-nutrients",
        "en:energy-value-in-kcal-does-not-match-value-in-kj",
    }
)
_GRAMS_PER_UNIT: dict[str, Decimal] = {
    "g": Decimal(1),
    "kg": Decimal(1000),
    "mg": Decimal("0.001"),
    "µg": Decimal("0.000001"),
    "mcg": Decimal("0.000001"),
}
_KJ_PER_KCAL: Decimal = Decimal("4.184")
_CENT: Decimal = Decimal("0.01")
# No label reaches a million in any unit it uses (kJ, mg, µg); a larger number is a typing error, and one past
# 10^26 cannot even be rounded to the cent.
_LARGEST: Decimal = Decimal(1_000_000)
_LARGEST_COUNT: int = 2**31 - 1  # a Postgres integer
_NO_CLASSIFICATION: FoodClassification = FoodClassification("", "", "", "", "", "")
_MAX_NAME: int = 300
_MAX_TEXT: int = 100


def product_change(product: dict[str, Any], country_tag: str) -> ProductChange | None:
    """What a product means for the catalog: kept, or dropped; None when it has no barcode."""
    barcode = str(product.get("code") or product.get("_id") or "").strip()
    if not barcode.isdigit():
        return None
    return ProductChange(barcode, _store_product(product, barcode, country_tag))


def _store_product(product: dict[str, Any], barcode: str, country_tag: str) -> StoreProduct | None:
    if country_tag not in (product.get("countries_tags") or ()) or product.get("obsolete"):
        return None
    name = _text(product.get("product_name_fr") or product.get("product_name"), _MAX_NAME)
    if not name:
        return None

    values, units = _per_100g(product)
    kcal = values.get("energy-kcal")
    if kcal is None:
        kj = values.get("energy-kj")
        if kj is None and "energy" in values:
            kj = (
                values["energy"] * _KJ_PER_KCAL
                if units.get("energy") == "kcal"
                else values["energy"]
            )
        kcal = (kj / _KJ_PER_KCAL).quantize(_CENT) if kj is not None else None
    protein, carbohydrates, fat = (values.get(key) for key in ("proteins", "carbohydrates", "fat"))
    if kcal is None or protein is None or carbohydrates is None or fat is None:
        return None
    fiber, alcohol = values.get("fiber"), values.get("alcohol")
    if _ENERGY_ERRORS & set(product.get("data_quality_errors_tags") or ()):
        return None
    if not energy_is_plausible(kcal, protein, carbohydrates, fat, fiber=fiber, alcohol=alcohol):
        return None

    sodium_g = values.get("sodium")
    food = Food(
        identity=FoodIdentity(ciqual_code=product_code(barcode), name=name, brand=_brand(product)),
        classification=_NO_CLASSIFICATION,
        nutrition=NutritionalComposition(
            energy=Energy(regulation_1169_kj=values.get("energy-kj"), regulation_1169_kcal=kcal),
            macronutrients=Macronutrients(
                protein_jones_g=protein,
                carbohydrates_g=carbohydrates,
                fat_g=fat,
                dietary_fiber_g=fiber,
                alcohol_g=alcohol,
            ),
            sugars=Sugars(total_sugars_g=values.get("sugars")),
            fatty_acids=FattyAcids(saturated_g=values.get("saturated-fat")),
            minerals=Minerals(
                sodium_chloride_g=values.get("salt"),
                sodium_mg=(sodium_g * 1000).quantize(_CENT) if sodium_g is not None else None,
            ),
            vitamins=Vitamins(),
        ),
        source=SOURCE,
        source_version=SOURCE_VERSION,
        updated_at=_modified(product.get("last_modified_t")),
        serving_grams=_serving_grams(product),
    )
    quantity = _text(product.get("quantity"), _MAX_TEXT) or None
    return StoreProduct(
        food=food, quantity=quantity, popularity=_count(product.get("unique_scans_n"))
    )


def _per_100g(product: dict[str, Any]) -> tuple[dict[str, Decimal], dict[str, str]]:
    """Nutrient values per 100 g as sold, in grams (energy in its own unit), and the unit each came in.

    Exports now give them under `nutrition.aggregated_set`, each with its unit; older products keep `nutriments`,
    already in grams.
    """
    aggregated = (product.get("nutrition") or {}).get("aggregated_set") or {}
    if (
        aggregated.get("per") in ("100g", "100ml")
        and aggregated.get("preparation", "as_sold") == "as_sold"
    ):
        values: dict[str, Decimal] = {}
        units: dict[str, str] = {}
        for name, nutrient in (aggregated.get("nutrients") or {}).items():
            if not isinstance(nutrient, dict):
                continue
            value = _number(nutrient.get("value"))
            if value is None:
                continue
            unit = str(nutrient.get("unit") or "").strip()
            factor = _GRAMS_PER_UNIT.get(unit)
            values[name] = (
                (value * factor).quantize(_CENT) if factor is not None and factor != 1 else value
            )
            units[name] = unit
        if values:
            return values, units

    legacy: dict[str, Any] = product.get("nutriments") or {}
    values = {
        key.removesuffix("_100g"): number
        for key, raw in legacy.items()
        if key.endswith("_100g") and (number := _number(raw)) is not None
    }
    return values, {"energy": "kJ"}


def _brand(product: dict[str, Any]) -> str | None:
    brands = (_text(brand, _MAX_TEXT) for brand in str(product.get("brands") or "").split(","))
    return next((brand for brand in brands if brand), None)


def _text(value: Any, limit: int) -> str:
    """A text Postgres can store: without NUL characters, or halves of a broken character."""
    text = str(value or "").replace("\x00", "").encode("utf-8", "ignore").decode("utf-8")
    return text.strip()[:limit]


def _serving_grams(product: dict[str, Any]) -> Decimal | None:
    unit = str(product.get("serving_quantity_unit") or "g").strip().lower()
    serving = _number(product.get("serving_quantity"))
    return serving if serving and unit == "g" else None


def _count(value: Any) -> int:
    try:
        return min(max(0, int(value)), _LARGEST_COUNT)
    except TypeError, ValueError, OverflowError:
        return 0


def _number(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool) or value == "":
        return None
    try:
        number = Decimal(str(value).replace(",", "."))
    except InvalidOperation:
        return None
    if not number.is_finite() or not 0 <= number <= _LARGEST:
        return None
    return number.quantize(_CENT)


def _modified(timestamp: Any) -> datetime:
    try:
        return datetime.fromtimestamp(int(timestamp), UTC)
    except TypeError, ValueError, OverflowError, OSError:
        return datetime.now(UTC)
