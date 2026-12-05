from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from kitchen_atelier.adapter.outbound.openfoodfacts.product_mapper import product_change


def _nutrient(value: float, unit: str = "g") -> dict[str, Any]:
    return {"value": value, "unit": unit, "source": "packaging", "source_per": "100g"}


# A product as the exports now give it: nutrition per 100 g under `nutrition.aggregated_set`, each value with its unit.
HEINZ: dict[str, Any] = {
    "_id": "8715700116648",
    "code": "8715700116648",
    "product_name": "Heinz mayonnaise",
    "product_name_fr": "Mayonnaise",
    "brands": "Heinz,Kraft Heinz",
    "quantity": "540g",
    "serving_quantity": 15,
    "countries_tags": ["en:france", "en:germany"],
    "unique_scans_n": 120,
    "last_modified_t": 1795800000,
    "nutrition": {
        "aggregated_set": {
            "per": "100g",
            "preparation": "as_sold",
            "nutrients": {
                "energy-kcal": _nutrient(644, "kcal"),
                "energy-kj": _nutrient(2650, "kJ"),
                "fat": _nutrient(70),
                "saturated-fat": _nutrient(5.4),
                "carbohydrates": _nutrient(3),
                "sugars": _nutrient(1.6),
                "proteins": _nutrient(800, "mg"),
                "salt": _nutrient(1),
                "sodium": _nutrient(0.4),
            },
        }
    },
}


def test_keeps_a_product_sold_in_france_with_its_label() -> None:
    change = product_change(HEINZ, "en:france")

    assert change is not None
    assert change.barcode == "8715700116648"
    product = change.product
    assert product is not None
    assert product.quantity == "540g"
    assert product.popularity == 120
    food = product.food
    assert food.identity.ciqual_code == "off:8715700116648"
    assert food.identity.name == "Mayonnaise"
    assert food.identity.brand == "Heinz"
    assert food.serving_grams == Decimal(15)
    assert food.updated_at == datetime.fromtimestamp(1795800000, UTC)
    assert food.nutrition.energy.regulation_1169_kcal == Decimal(644)
    assert food.nutrition.macronutrients.fat_g == Decimal(70)
    assert food.nutrition.macronutrients.protein_jones_g == Decimal("0.80")
    assert food.nutrition.minerals.sodium_mg == Decimal("400.00")


def test_reads_the_older_nutriments_of_products_not_yet_moved() -> None:
    older = {key: value for key, value in HEINZ.items() if key != "nutrition"}
    older["nutriments"] = {
        "energy_100g": 2650,
        "fat_100g": 70,
        "carbohydrates_100g": 3,
        "proteins_100g": 0.8,
    }

    change = product_change(older, "en:france")

    assert change is not None and change.product is not None
    assert change.product.food.nutrition.energy.regulation_1169_kcal == Decimal("633.37")


def test_drops_a_product_not_sold_in_the_country() -> None:
    change = product_change({**HEINZ, "countries_tags": ["en:germany"]}, "en:france")

    assert change is not None
    assert change.barcode == "8715700116648"
    assert change.product is None


def test_drops_a_withdrawn_unnamed_or_incomplete_product() -> None:
    nutrients = HEINZ["nutrition"]["aggregated_set"]["nutrients"]
    without_fat = {key: value for key, value in nutrients.items() if key != "fat"}
    incomplete = {
        **HEINZ,
        "nutrition": {"aggregated_set": {"per": "100g", "nutrients": without_fat}},
    }

    for product in (
        {**HEINZ, "obsolete": "on"},
        {**HEINZ, "product_name": "", "product_name_fr": ""},
        incomplete,
    ):
        change = product_change(product, "en:france")
        assert change is not None and change.product is None


def test_drops_a_label_that_contradicts_itself() -> None:
    nutrients = {
        **HEINZ["nutrition"]["aggregated_set"]["nutrients"],
        "carbohydrates": _nutrient(30),
    }
    wrong = {**HEINZ, "nutrition": {"aggregated_set": {"per": "100g", "nutrients": nutrients}}}
    flagged = {
        **HEINZ,
        "data_quality_errors_tags": [
            "en:energy-value-in-kcal-does-not-match-value-computed-from-other-nutrients"
        ],
    }

    for product in (wrong, flagged):
        change = product_change(product, "en:france")
        assert change is not None and change.product is None


def _with_nutrients(changed: dict[str, Any]) -> dict[str, Any]:
    nutrients = {**HEINZ["nutrition"]["aggregated_set"]["nutrients"], **changed}
    return {**HEINZ, "nutrition": {"aggregated_set": {"per": "100g", "nutrients": nutrients}}}


def test_reads_an_impossible_number_as_missing() -> None:
    # A label typed wrong can say 1e+30: more digits than a decimal rounds to the cent.
    kept = product_change(_with_nutrients({"sugars": _nutrient(1e30)}), "en:france")
    dropped = product_change(_with_nutrients({"fat": _nutrient(1e30)}), "en:france")

    assert kept is not None and kept.product is not None
    assert kept.product.food.nutrition.sugars.total_sugars_g is None
    assert dropped is not None and dropped.product is None


def test_keeps_only_texts_and_counts_postgres_can_store() -> None:
    product = {
        **HEINZ,
        "product_name_fr": "Mayon\x00naise \ud83d",
        "brands": "\x00Heinz",
        "unique_scans_n": 10**12,
    }

    change = product_change(product, "en:france")

    assert change is not None and change.product is not None
    assert change.product.food.identity.name == "Mayonnaise"
    assert change.product.food.identity.brand == "Heinz"
    assert change.product.popularity == 2**31 - 1


def test_ignores_a_line_without_a_barcode() -> None:
    assert product_change({**HEINZ, "code": "", "_id": "not-a-barcode"}, "en:france") is None
