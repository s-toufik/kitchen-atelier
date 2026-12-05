"""Open Food Facts' JSON exports: the full one (every product, refreshed nightly) and the daily changes.

Both are gzipped JSON lines, one product document per line, read as a stream: the full export runs to more than
13 GB, so it is never held whole, on disk or in memory.
"""

import json
import re
import zlib
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime

import httpx
from pycraftcore.application_configuration.model import ApiConnector
from pycraftcore.logger.port import Logger

from kitchen_atelier.adapter.outbound.openfoodfacts.product_mapper import product_change
from kitchen_atelier.domain.ingredient.store_product import ProductChange

FULL_EXPORT: str = "openfoodfacts-products.jsonl.gz"
DELTA_INDEX: str = "delta/index.txt"
_DELTA_FILE = re.compile(r"openfoodfacts_products_(\d+)_(\d+)\.json\.gz")


@dataclass(frozen=True, slots=True, order=True)
class DeltaFile:
    """The products changed between two moments, in Unix seconds."""

    start: int
    end: int
    name: str


class OpenFoodFactsExport:
    def __init__(
        self,
        connector: ApiConnector,
        logger: Logger,
        *,
        user_agent: str,
        country: str = "france",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._connector = connector
        self._logger = logger
        self._user_agent = user_agent
        self._country_tag = f"en:{country}"
        # Most of the export is sold elsewhere: lines without the country's tag are skipped unparsed.
        self._country_marker = json.dumps(self._country_tag).encode()
        self._transport = transport

    async def everything(self) -> AsyncIterator[ProductChange]:
        async for line in self._lines(FULL_EXPORT):
            if self._country_marker not in line:
                continue
            change = self._read(line)
            if change is not None and change.product is not None:
                yield change

    async def changes_since(self, since: datetime) -> AsyncIterator[ProductChange] | None:
        files = await self.delta_files()
        if not files or files[0].start > since.timestamp():
            return None
        return self._changes([file for file in files if file.end > since.timestamp()])

    async def delta_files(self) -> list[DeltaFile]:
        async with self._client() as client:
            response = await client.get(DELTA_INDEX)
            response.raise_for_status()
        files = [
            DeltaFile(int(match[1]), int(match[2]), match[0])
            for line in response.text.splitlines()
            if (match := _DELTA_FILE.fullmatch(line.strip()))
        ]
        return sorted(files)

    async def _changes(self, files: list[DeltaFile]) -> AsyncIterator[ProductChange]:
        for file in files:
            self._logger.info(f"Reading the Open Food Facts changes in {file.name}")
            async for line in self._lines(f"delta/{file.name}"):
                change = self._read(line)
                if change is not None:
                    yield change

    def _read(self, line: bytes) -> ProductChange | None:
        try:
            product = json.loads(line)
        except ValueError:
            return None
        if not isinstance(product, dict):
            return None
        try:
            return product_change(product, self._country_tag)
        except Exception as error:  # one malformed product among millions must not end the import
            self._logger.warning(
                f"Skipped Open Food Facts product {product.get('code')!r}: {error!r}"
            )
            return None

    async def _lines(self, path: str) -> AsyncIterator[bytes]:
        gunzip: _Gunzip | None = None
        pending = b""
        async with self._client() as client, client.stream("GET", path) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                if gunzip is None:
                    # The files are gzipped; a server that compressed them in transit has already unpacked them.
                    gunzip = _Gunzip(enabled=chunk[:2] == _GZIP_MAGIC)
                pending += gunzip.feed(chunk)
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    if line.strip():
                        yield line
        if gunzip is not None:
            pending += gunzip.flush()
        if pending.strip():
            yield pending

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._connector.base_url.rstrip("/") + "/",
            timeout=self._connector.timeout,
            headers={"User-Agent": self._user_agent},
            follow_redirects=True,
            transport=self._transport,
        )


_GZIP_MAGIC: bytes = b"\x1f\x8b"


class _Gunzip:
    """Unpacks gzip as it arrives, member after member, or passes the bytes through when they are not gzip."""

    def __init__(self, *, enabled: bool) -> None:
        self._decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS) if enabled else None

    def feed(self, chunk: bytes) -> bytes:
        if self._decompressor is None:
            return chunk
        data = self._decompressor.decompress(chunk)
        # A gzip file may hold several members one after another: each starts afresh.
        while self._decompressor.eof and self._decompressor.unused_data:
            rest = self._decompressor.unused_data
            self._decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
            data += self._decompressor.decompress(rest)
        return data

    def flush(self) -> bytes:
        return self._decompressor.flush() if self._decompressor is not None else b""
