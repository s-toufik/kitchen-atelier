from functools import cached_property

from pycraftcore.application_configuration import ApplicationConfiguration
from pycraftcore.application_configuration.model import AsgiServer
from pycraftcore.jwt import TokenVerifier
from pycraftcore.logger.port import Logger
from pycraftcore.web.actuator import Actuator

from bootstrap.configuration.server_parameters import ServerParameters
from bootstrap.di.kitchen_di import KitchenDI
from kitchen_atelier.adapter.outbound.sql.ingredient_repository import SqlIngredientRepository
from kitchen_atelier.adapter.outbound.sql.product_repository import SqlProductRepository
from kitchen_atelier.adapter.outbound.sql.recipe_repository import SqlRecipeRepository
from kitchen_atelier.application.port.outbound.ingredient_repository_port import (
    IngredientRepository,
)
from kitchen_atelier.application.port.outbound.product_repository_port import ProductRepository
from kitchen_atelier.application.port.outbound.recipe_repository_port import RecipeRepository
from kitchen_atelier.application.use_case.browse_ingredients import BrowseIngredients
from kitchen_atelier.application.use_case.create_recipe import CreateRecipe
from kitchen_atelier.application.use_case.delete_recipe import DeleteRecipe
from kitchen_atelier.application.use_case.get_ingredient import GetIngredient
from kitchen_atelier.application.use_case.get_or_create_ingredient import GetOrCreateIngredient
from kitchen_atelier.application.use_case.get_recipe_version import GetRecipeVersion
from kitchen_atelier.application.use_case.list_recipe_versions import ListRecipeVersions
from kitchen_atelier.application.use_case.list_recipes import ListRecipes
from kitchen_atelier.application.use_case.refresh_ingredient_catalog import (
    RefreshIngredientCatalog,
)
from kitchen_atelier.application.use_case.refresh_product_catalog import RefreshProductCatalog
from kitchen_atelier.application.use_case.save_recipe_version import SaveRecipeVersion
from kitchen_atelier.application.use_case.search_products import SearchProducts
from src import (
    APPLICATION_AUTHORS_EMAIL,
    APPLICATION_DEPLOYMENT_ENVIRONMENT,
    APPLICATION_NAME,
    APPLICATION_VERSION,
)

NOT_BOOTED: str = "The kitchen container is not booted"


class KitchenContainer(KitchenDI):
    _ingredient_repository: IngredientRepository | None = None
    _product_repository: ProductRepository | None = None
    _recipe_repository: RecipeRepository | None = None
    _ready: bool = False

    @property
    def logging(self) -> Logger:
        return self._logging

    @property
    def application_configuration(self) -> ApplicationConfiguration:
        return self._configuration

    @property
    def server(self) -> AsgiServer:
        return self._server

    @property
    def server_parameters(self) -> ServerParameters:
        return self._server_parameters

    @property
    def token_verifier(self) -> TokenVerifier:
        return self._token_verifier

    @cached_property
    def create_recipe(self) -> CreateRecipe:
        return CreateRecipe(_booted(self._recipe_repository))

    @cached_property
    def save_recipe_version(self) -> SaveRecipeVersion:
        return SaveRecipeVersion(_booted(self._recipe_repository))

    @cached_property
    def get_recipe_version(self) -> GetRecipeVersion:
        return GetRecipeVersion(_booted(self._recipe_repository))

    @cached_property
    def list_recipe_versions(self) -> ListRecipeVersions:
        return ListRecipeVersions(_booted(self._recipe_repository))

    @cached_property
    def list_recipes(self) -> ListRecipes:
        return ListRecipes(_booted(self._recipe_repository))

    @cached_property
    def delete_recipe(self) -> DeleteRecipe:
        return DeleteRecipe(_booted(self._recipe_repository))

    @cached_property
    def browse_ingredients(self) -> BrowseIngredients:
        return BrowseIngredients(
            _booted(self._ingredient_repository), _booted(self._product_repository)
        )

    @cached_property
    def get_ingredient(self) -> GetIngredient:
        return GetIngredient(
            _booted(self._ingredient_repository), _booted(self._product_repository)
        )

    @cached_property
    def search_products(self) -> SearchProducts:
        return SearchProducts(_booted(self._product_repository))

    @cached_property
    def refresh_product_catalog(self) -> RefreshProductCatalog:
        return RefreshProductCatalog(
            self._product_source, _booted(self._product_repository), self._logging
        )

    @cached_property
    def get_or_create_ingredient(self) -> GetOrCreateIngredient:
        return GetOrCreateIngredient(_booted(self._ingredient_repository))

    @cached_property
    def refresh_ingredient_catalog(self) -> RefreshIngredientCatalog:
        return RefreshIngredientCatalog(
            self._ingredient_source, _booted(self._ingredient_repository), self._logging
        )

    @cached_property
    def actuator(self) -> Actuator:
        return Actuator(
            name=APPLICATION_NAME,
            version=APPLICATION_VERSION,
            environment=APPLICATION_DEPLOYMENT_ENVIRONMENT,
            authors=APPLICATION_AUTHORS_EMAIL,
            is_ready=lambda: self._ready,
        )

    async def boot(self) -> None:
        _ = self._telemetry_provider
        postgres = await self._postgres_repository()
        self._ingredient_repository = SqlIngredientRepository(postgres)
        self._product_repository = SqlProductRepository(postgres)
        self._recipe_repository = SqlRecipeRepository(postgres)
        await self._start_factories()
        self._ready = True
        self.logging.info("Kitchen Atelier container booted")

    async def stop(self) -> None:
        self._ready = False
        await self._stop_factories()
        await self._close_identity()
        await self._shutdown_telemetry()
        self.logging.info("Kitchen Atelier container shut down")


def _booted[T](value: T | None) -> T:
    if value is None:
        raise RuntimeError(NOT_BOOTED)
    return value
