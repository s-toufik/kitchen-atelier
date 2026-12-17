from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pycraftcore.web.actuator import Actuator
from pycraftcore.web.schema import ApiSettings

from bootstrap.application.fastapi.fastapi_api import create_fastapi_api
from tests.support.identity import ROLE, SIGNED_IN, AcceptingTokens


class NoRecipes:
    async def handle(self) -> list:
        return []


class Unused:
    async def handle(self, *_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("not called in this test")


class QuietLogger:
    def __getattr__(self, _name: str):
        return lambda *_args, **_kwargs: None


@asynccontextmanager
async def nothing() -> AsyncIterator[None]:
    yield


def _client(verifier: AcceptingTokens, root_path: str = "") -> TestClient:
    unused = Unused()
    app = create_fastapi_api(
        ApiSettings(title="kitchen-atelier", root_path=root_path),
        lifespan=nothing,
        create_recipe=lambda: unused,
        save_recipe_version=lambda: unused,
        get_recipe_version=lambda: unused,
        list_recipe_versions=lambda: unused,
        list_recipes=lambda: NoRecipes(),
        delete_recipe=lambda: unused,
        browse_ingredients=lambda: unused,
        get_or_create_ingredient=lambda: unused,
        get_ingredient=lambda: unused,
        search_products=lambda: unused,
        actuator=Actuator("kitchen-atelier", "1.0.0", "test", "N/A", lambda: True),
        verifier=verifier,
        required_role=ROLE,
        logger=QuietLogger(),  # ty: ignore[invalid-argument-type]
    )
    return TestClient(app)


@pytest.fixture
def client() -> TestClient:
    with _client(AcceptingTokens(), root_path="/api/kitchen") as client:
        yield client


def test_the_api_needs_a_token_and_the_actuator_does_not(client: TestClient) -> None:
    anonymous = client.get("/v1/recipes")
    signed = client.get("/v1/recipes", headers=SIGNED_IN)
    proxied = client.get("/api/kitchen/v1/recipes", headers=SIGNED_IN)
    health = client.get("/actuator/health/liveness")

    assert (anonymous.status_code, signed.status_code, proxied.status_code) == (401, 200, 200)
    assert health.status_code == 200


def test_a_token_without_the_kitchen_role_is_refused() -> None:
    with _client(AcceptingTokens(frozenset({"app:other"}))) as client:
        refused = client.get("/v1/recipes", headers=SIGNED_IN)

    assert refused.status_code == 403
