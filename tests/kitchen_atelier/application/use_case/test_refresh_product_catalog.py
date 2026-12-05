import logging
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from kitchen_atelier.application.use_case import refresh_product_catalog
from kitchen_atelier.application.use_case.refresh_product_catalog import RefreshProductCatalog
from kitchen_atelier.domain.ingredient.store_product import ProductChange, StoreProduct
from tests.support.fakes import FakeProductRepository, FakeProductSource, make_product

NOW = datetime(2026, 11, 28, 5, 30, tzinfo=UTC)
TWO_WEEKS_AGO = datetime(2026, 11, 14, tzinfo=UTC)


def _product(barcode: str, name: str = "Mayonnaise", changed: datetime = NOW) -> StoreProduct:
    product = make_product(barcode, name)
    return replace(product, food=replace(product.food, updated_at=changed))


def _kept(barcode: str, name: str = "Mayonnaise") -> ProductChange:
    return ProductChange(barcode, _product(barcode, name))


def _refresh(source: FakeProductSource, repository: FakeProductRepository) -> RefreshProductCatalog:
    return RefreshProductCatalog(source, repository, logging.getLogger(__name__), clock=lambda: NOW)


async def test_imports_the_full_export_into_an_empty_catalog() -> None:
    source = FakeProductSource(everything=[_kept("1"), _kept("2")])
    repository = FakeProductRepository()

    saved = await _refresh(source, repository).handle()

    assert saved == 2
    assert source.read_everything
    assert sorted(repository.saved) == ["1", "2"]


async def test_applies_the_daily_changes_since_the_latest_product() -> None:
    latest = datetime(2026, 11, 27, 6, tzinfo=UTC)
    repository = FakeProductRepository()
    repository.saved["1"] = (_product("1", changed=latest), latest)
    repository.saved["2"] = (_product("2", changed=latest), latest)
    source = FakeProductSource(
        everything=[],
        daily=[_kept("1", "Mayonnaise légère"), ProductChange("2", None), _kept("3")],
        oldest=TWO_WEEKS_AGO,
    )

    saved = await _refresh(source, repository).handle()

    assert saved == 2
    assert source.asked_since == latest
    assert not source.read_everything
    assert sorted(repository.saved) == ["1", "3"]
    assert repository.saved["1"][0].food.identity.name == "Mayonnaise légère"


async def test_falls_back_to_the_full_export_when_the_daily_changes_do_not_reach_back() -> None:
    long_ago = datetime(2026, 9, 1, tzinfo=UTC)
    repository = FakeProductRepository()
    repository.saved["old"] = (_product("old", changed=long_ago), long_ago)
    source = FakeProductSource(everything=[_kept("1")], oldest=TWO_WEEKS_AGO)

    await _refresh(source, repository).handle()

    assert source.read_everything
    assert sorted(repository.saved) == ["1"]


async def test_reads_everything_when_asked() -> None:
    repository = FakeProductRepository([make_product("1")])
    source = FakeProductSource(
        everything=[_kept("1"), _kept("2")], oldest=datetime(2020, 1, 1, tzinfo=UTC)
    )

    await _refresh(source, repository).handle(full=True)

    assert source.read_everything
    assert source.asked_since is None


async def test_keeps_the_catalog_when_the_full_export_brings_nothing() -> None:
    repository = FakeProductRepository([make_product("1")])

    saved = await _refresh(FakeProductSource(everything=[]), repository).handle(full=True)

    assert saved == 0
    assert list(repository.saved) == ["1"]


async def test_saves_in_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(refresh_product_catalog, "BATCH_SIZE", 2)
    repository = FakeProductRepository()

    await _refresh(
        FakeProductSource(everything=[_kept(str(n)) for n in range(5)]), repository
    ).handle()

    assert repository.batches == [2, 2, 1]


async def test_logs_its_progress_during_a_long_import(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(refresh_product_catalog, "BATCH_SIZE", 2)
    monkeypatch.setattr(refresh_product_catalog, "PROGRESS_EVERY", 4)
    caplog.set_level(logging.INFO)

    await _refresh(
        FakeProductSource(everything=[_kept(str(n)) for n in range(9)]), FakeProductRepository()
    ).handle()

    progress = [r.getMessage() for r in caplog.records if "so far" in r.getMessage()]
    assert progress == [
        "Product catalog: 4 products saved so far",
        "Product catalog: 8 products saved so far",
    ]
