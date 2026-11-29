import os
from functools import cached_property

from pycraftcore.application_configuration.model import ApiConnector, DatabaseOperation
from pycraftcore.repository.adapter import (
    MongoRepositoryFactory,
    MongoSettingsMapper,
    PostgresEngineBuilder,
    PostgresSettingsMapper,
    SqlAlchemyRepositoryFactory,
)
from pycraftcore.repository.port import AsyncRepository
from pymongo import MongoClient

from bootstrap.di.base_di import BaseDI
from kitchen_atelier.adapter.outbound.ingestion.http_ingredient_source import HttpIngredientSource
from kitchen_atelier.adapter.outbound.mongo.recipe_repository import MongoRecipeRepository
from kitchen_atelier.adapter.outbound.openfoodfacts.export_source import OpenFoodFactsExport
from src import APPLICATION_NAME, APPLICATION_VERSION

__all__ = ["KitchenDI"]

INGREDIENTS_OPERATION: str = "ingredients"
RECIPES_OPERATION: str = "recipes"
CIQUAL_CONNECTOR: str = "ciqual"
CIQUAL_FALLBACK_CONNECTOR: str = "ciqual_fallback"
OPEN_FOOD_FACTS_CONNECTOR: str = "openfoodfacts"
# Store products kept are those sold in this country (Open Food Facts' country tag, e.g. "en:france").
OPEN_FOOD_FACTS_COUNTRY_ENV: str = "OPEN_FOOD_FACTS_COUNTRY"
DEFAULT_PRODUCT_COUNTRY: str = "france"

RECIPES_COLLECTION_ROLE: str = "recipes"
VERSIONS_COLLECTION_ROLE: str = "versions"


class KitchenDI(BaseDI):
    async def _postgres_repository(self) -> AsyncRepository:
        """The `homelab` database's connection, shared by the ingredient catalog and the store products."""
        operation: DatabaseOperation = self._configuration.operation.database(INGREDIENTS_OPERATION)
        factory = SqlAlchemyRepositoryFactory(
            PostgresEngineBuilder(PostgresSettingsMapper(operation)())
        )
        self._register_repository(factory)
        return await factory.connect()

    async def _mongo_recipe_repository(self) -> MongoRecipeRepository:
        operation: DatabaseOperation = self._configuration.operation.database(RECIPES_OPERATION)
        factory = MongoRepositoryFactory(MongoSettingsMapper(operation)())
        self._register_repository(factory)
        client: MongoClient = await factory.connection()
        repository = MongoRecipeRepository(
            client,
            operation.database,
            operation.collection(RECIPES_COLLECTION_ROLE),
            operation.collection(VERSIONS_COLLECTION_ROLE),
        )
        await repository.ensure_indexes()
        return repository

    @cached_property
    def _ingredient_source(self) -> HttpIngredientSource:
        connector: ApiConnector = self._configuration.connector.api(CIQUAL_CONNECTOR)
        fallback: ApiConnector = self._configuration.connector.api(CIQUAL_FALLBACK_CONNECTOR)
        return HttpIngredientSource(connector, self._logging, fallback_connector=fallback)

    @cached_property
    def _product_source(self) -> OpenFoodFactsExport:
        connector: ApiConnector = self._configuration.connector.api(OPEN_FOOD_FACTS_CONNECTOR)
        # Open Food Facts asks every app to name itself; no personal contact goes with it.
        user_agent = f"{APPLICATION_NAME}/{APPLICATION_VERSION} (homelab)"
        country = os.getenv(OPEN_FOOD_FACTS_COUNTRY_ENV, "").strip() or DEFAULT_PRODUCT_COUNTRY
        return OpenFoodFactsExport(connector, self._logging, user_agent=user_agent, country=country)
