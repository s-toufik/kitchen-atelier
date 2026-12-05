import gzip
import json
import logging
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from pycraftcore.application_configuration.enum.connector_type import ConnectorType
from pycraftcore.application_configuration.model import ApiConnector
from pycraftcore.authentication.model.auth_type import AuthType
from pycraftcore.authentication.model.no_auth import NoAuth

from kitchen_atelier.adapter.outbound.openfoodfacts.export_source import OpenFoodFactsExport


def _product(barcode: str, name: str, countries: list[str]) -> dict[str, Any]:
    # Mayonnaise-like labels, except the ketchup's.
    kcal, fat, carbs, protein = (105, 0.1, 24, 1.2) if name == "Ketchup" else (644, 70, 3, 0.8)
    return {
        "code": barcode,
        "product_name": name,
        "brands": "Heinz",
        "countries_tags": countries,
        "last_modified_t": 1795800000,
        "nutrition": {
            "aggregated_set": {
                "per": "100g",
                "nutrients": {
                    "energy-kcal": {"value": kcal, "unit": "kcal"},
                    "fat": {"value": fat, "unit": "g"},
                    "carbohydrates": {"value": carbs, "unit": "g"},
                    "proteins": {"value": protein, "unit": "g"},
                },
            }
        },
    }


def _jsonl_gz(*products: dict[str, Any]) -> bytes:
    return gzip.compress("".join(json.dumps(product) + "\n" for product in products).encode())


# Two gzip members one after the other, the second with a broken line, as a long export may be written.
FULL = _jsonl_gz(
    _product("1", "Mayonnaise", ["en:france"]),
    _product("2", "Mayonesa", ["en:spain"]),
    _product("3", "Ketchup", ["en:france", "en:belgium"]),
    # A nutrition table in a shape the mapper cannot read.
    {**_product("5", "Moutarde forte", ["en:france"]), "nutrition": ["per 100 g"]},
) + gzip.compress(
    b"not json\n" + (json.dumps(_product("4", "Moutarde", ["en:france"])) + "\n").encode()
)

# Products changed on 26-27 and 27-28 November.
DELTAS = {
    "openfoodfacts_products_1795675416_1795761630.json.gz": _jsonl_gz(
        _product("1", "Mayonnaise", ["en:france"])
    ),
    "openfoodfacts_products_1795761630_1795848505.json.gz": _jsonl_gz(
        _product("1", "Mayonnaise légère", ["en:france"]),
        _product("3", "Ketchup", ["en:belgium"]),
    ),
}
INDEX = "\n".join(reversed(DELTAS)) + "\n"


def _export() -> tuple[OpenFoodFactsExport, list[str]]:
    asked: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/data/")
        asked.append(path)
        if path == "openfoodfacts-products.jsonl.gz":
            return httpx.Response(200, content=FULL, request=request)
        if path == "delta/index.txt":
            return httpx.Response(200, text=INDEX, request=request)
        name = path.removeprefix("delta/")
        if name in DELTAS:
            return httpx.Response(200, content=DELTAS[name], request=request)
        return httpx.Response(404, request=request)

    connector = ApiConnector(
        name="openfoodfacts",
        type=ConnectorType.api,
        auth=NoAuth(type=AuthType.none),
        base_url="https://static.openfoodfacts.test/data",
        timeout=5,
        retry=0,
    )
    export = OpenFoodFactsExport(
        connector,
        logging.getLogger(__name__),
        user_agent="kitchen-atelier/0.4.0 (homelab)",
        transport=httpx.MockTransport(handle),
    )
    return export, asked


async def test_streams_the_full_export_keeping_the_products_sold_in_france() -> None:
    export, asked = _export()

    changes = [change async for change in export.everything()]

    assert asked == ["openfoodfacts-products.jsonl.gz"]
    assert [change.barcode for change in changes] == ["1", "3", "4"]
    assert all(change.product is not None for change in changes)


async def test_skips_a_product_it_cannot_read_and_says_which(
    caplog: pytest.LogCaptureFixture,
) -> None:
    export, _ = _export()

    with caplog.at_level(logging.WARNING):
        barcodes = [change.barcode async for change in export.everything()]

    assert barcodes == ["1", "3", "4"]
    assert "Skipped Open Food Facts product '5'" in caplog.text


async def test_reads_the_daily_changes_after_a_moment_kept_or_dropped() -> None:
    export, asked = _export()
    since = datetime.fromtimestamp(1795762000, UTC)

    changes = await export.changes_since(since)
    assert changes is not None
    read = [change async for change in changes]

    assert asked == [
        "delta/index.txt",
        "delta/openfoodfacts_products_1795761630_1795848505.json.gz",
    ]
    assert [(change.barcode, change.product is not None) for change in read] == [
        ("1", True),
        ("3", False),
    ]
    first = read[0].product
    assert first is not None
    assert first.food.identity.name == "Mayonnaise légère"


async def test_reads_every_daily_file_from_an_earlier_moment() -> None:
    export, _ = _export()

    changes = await export.changes_since(datetime.fromtimestamp(1795700000, UTC))
    assert changes is not None

    assert len([change async for change in changes]) == 3


async def test_has_no_daily_changes_reaching_back_before_the_oldest_file() -> None:
    export, _ = _export()

    assert await export.changes_since(datetime(2026, 1, 1, tzinfo=UTC)) is None


async def test_lists_the_daily_files_oldest_first() -> None:
    export, _ = _export()

    files = await export.delta_files()

    assert [file.start for file in files] == [1795675416, 1795761630]
