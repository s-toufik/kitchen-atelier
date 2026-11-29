from pydantic import BaseModel

from kitchen_atelier.domain.ingredient.food import Food
from kitchen_atelier.domain.ingredient.food_classification import FoodClassification
from kitchen_atelier.domain.ingredient.nutritional_composition import NutritionalComposition
from kitchen_atelier.domain.ingredient.portion import portion_of


class IngredientSchema(BaseModel):
    # The catalog code: a CIQUAL code, or "off:" and the barcode for a store product.
    ciqual_code: str
    name_fr: str
    scientific_name: str | None
    brand: str | None = None
    classification: FoodClassification
    kcal_per_100g: float
    protein_per_100g: float
    carb_per_100g: float
    fat_per_100g: float
    source: str
    source_version: str
    nutrition: NutritionalComposition
    # Usual weights for a recipe line: one piece in grams, grams per ml for spoons and volumes.
    grams_per_piece: float | None = None
    density: float | None = None

    @classmethod
    def from_domain(cls, food: Food) -> IngredientSchema:
        portion = portion_of(food)
        return cls(
            grams_per_piece=float(portion.grams_per_piece) if portion.grams_per_piece else None,
            density=float(portion.density) if portion.density else None,
            ciqual_code=food.identity.ciqual_code,
            name_fr=food.identity.name,
            scientific_name=food.identity.scientific_name,
            brand=food.identity.brand,
            classification=food.classification,
            kcal_per_100g=float(food.nutrition.energy.regulation_1169_kcal or 0),
            protein_per_100g=float(food.nutrition.macronutrients.protein_jones_g or 0),
            carb_per_100g=float(food.nutrition.macronutrients.carbohydrates_g or 0),
            fat_per_100g=float(food.nutrition.macronutrients.fat_g or 0),
            source=food.source,
            source_version=food.source_version,
            nutrition=food.nutrition,
        )


class IngredientListSchema(BaseModel):
    ingredients: list[IngredientSchema]

    @classmethod
    def from_domain(cls, foods: list[Food]) -> IngredientListSchema:
        return cls(ingredients=[IngredientSchema.from_domain(food) for food in foods])


class ProductListSchema(BaseModel):
    products: list[IngredientSchema]

    @classmethod
    def from_domain(cls, products: list[Food]) -> ProductListSchema:
        return cls(products=[IngredientSchema.from_domain(food) for food in products])
