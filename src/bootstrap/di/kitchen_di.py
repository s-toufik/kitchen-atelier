from functools import cached_property

import httpx
from pycraftcore.application_configuration.model import ApiConnector, DatabaseOperation
from pycraftcore.oidc import JwksTokenVerifier
from pycraftcore.repository.adapter import PostgresRepositoryFactory, PostgresSettingsMapper
from pycraftcore.repository.port import AsyncTransactionalRepository

from bootstrap.constant import IDENTITY_TIMEOUT
from bootstrap.di.base_di import BaseDI
from kitchen_atelier.adapter.outbound.ingestion.http_ingredient_source import HttpIngredientSource
from kitchen_atelier.adapter.outbound.openfoodfacts.export_source import OpenFoodFactsExport
from src import APPLICATION_NAME, APPLICATION_VERSION

__all__ = ["KitchenDI"]

KITCHEN_OPERATION: str = "kitchen"
CIQUAL_CONNECTOR: str = "ciqual"
CIQUAL_FALLBACK_CONNECTOR: str = "ciqual_fallback"
OPEN_FOOD_FACTS_CONNECTOR: str = "openfoodfacts"


class KitchenDI(BaseDI):
    async def _postgres_repository(self) -> AsyncTransactionalRepository:
        operation: DatabaseOperation = self._configuration.operation.database(KITCHEN_OPERATION)
        factory = PostgresRepositoryFactory(PostgresSettingsMapper(operation)())
        self._register_repository(factory)
        return await factory.connect()

    @cached_property
    def _identity_http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=IDENTITY_TIMEOUT)

    @cached_property
    def _token_verifier(self) -> JwksTokenVerifier:
        return JwksTokenVerifier.of(self._server_parameters.resource_server, self._identity_http)

    async def _close_identity(self) -> None:
        client: httpx.AsyncClient | None = self.__dict__.pop("_identity_http", None)
        if client is not None:
            await client.aclose()

    @cached_property
    def _ingredient_source(self) -> HttpIngredientSource:
        connector: ApiConnector = self._configuration.connector.api(CIQUAL_CONNECTOR)
        fallback: ApiConnector = self._configuration.connector.api(CIQUAL_FALLBACK_CONNECTOR)
        return HttpIngredientSource(connector, self._logging, fallback_connector=fallback)

    @cached_property
    def _product_source(self) -> OpenFoodFactsExport:
        connector: ApiConnector = self._configuration.connector.api(OPEN_FOOD_FACTS_CONNECTOR)
        return OpenFoodFactsExport(
            connector,
            self._logging,
            user_agent=f"{APPLICATION_NAME}/{APPLICATION_VERSION} (homelab)",
            country=self._server_parameters.product_country,
        )
