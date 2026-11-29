import asyncio
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
from pycraftcore.application_configuration.model import ApiConnector
from pycraftcore.file_handler.adapter.handler import Handler
from pycraftcore.logger.port import Logger

from kitchen_atelier.adapter.outbound.ingestion.ciqual_row_mapper import (
    CiqualRowMapper,
    source_version_of,
)
from kitchen_atelier.adapter.outbound.ingestion.ciqual_xml import ciqual_xml_rows
from kitchen_atelier.domain.ingredient.food import Food

# A dataset URL with this placeholder names the XML edition: one file per table (const, alim, alim_grp, compo).
XML_TABLE: str = "{table}"

_SUPPORTED_EXTENSIONS: tuple[str, ...] = ("csv", "xlsx", "xls", "parquet")
_TEXT_EXTENSIONS: tuple[str, ...] = ("csv",)
_TEXT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "cp1252")

_CONTENT_TYPE_EXTENSIONS: dict[str, str] = {
    "text/csv": "csv",
    "application/csv": "csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel": "xls",
    "application/x-parquet": "parquet",
    "application/vnd.apache.parquet": "parquet",
}
_MAGIC_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"PAR1", "parquet"),
    (b"PK\x03\x04", "xlsx"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "xls"),
)
_DEFAULT_EXTENSION: str = "csv"


class IngestionFormatError(Exception):
    pass


class HttpIngredientSource:
    def __init__(
        self,
        connector: ApiConnector,
        logger: Logger,
        *,
        fallback_connector: ApiConnector | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._connector = connector
        self._fallback_connector = fallback_connector
        self._logger = logger
        self._transport = transport

    async def fetch_all(self) -> list[Food]:
        if not self._connector.base_url.strip():
            self._logger.warning("Ingredient dataset URL is not configured; skipping fetch")
            return []

        try:
            return await self._fetch_from(self._connector)
        except Exception as error:
            if self._fallback_connector is None or not self._fallback_connector.base_url.strip():
                raise
            self._logger.warning(
                f"Primary ingredient dataset unavailable ({error}); trying the fallback"
            )
            return await self._fetch_from(self._fallback_connector)

    async def _fetch_from(self, connector: ApiConnector) -> list[Food]:
        if XML_TABLE in connector.base_url:
            return await self._fetch_xml(connector)
        async with httpx.AsyncClient(
            timeout=connector.timeout,
            follow_redirects=True,
            transport=self._transport,
        ) as client:
            response = await client.get(connector.base_url)
            response.raise_for_status()

        extension = detect_extension(
            str(response.url), response.headers.get("content-type"), response.content
        )
        content = response.content
        if extension in _TEXT_EXTENSIONS:
            content = _decode_to_utf8(content)

        fetched_at = datetime.now(UTC)
        with tempfile.NamedTemporaryFile(suffix=f".{extension}") as temp_file:
            temp_file.write(content)
            temp_file.flush()
            rows = Handler(temp_file.name).read()

        if not isinstance(rows, list):
            raise IngestionFormatError(
                f"expected a list of rows from a .{extension} dataset, got {type(rows).__name__}"
            )
        if not rows:
            return []

        mapper = CiqualRowMapper(rows[0].keys(), source_version_of(connector.base_url))
        ingredients: list[Food] = []
        for row in rows:
            ingredient = mapper.map_row(row, fetched_at)
            if ingredient is not None:
                ingredients.append(ingredient)
        return ingredients

    async def _fetch_xml(self, connector: ApiConnector) -> list[Food]:
        def table(name: str) -> str:
            return connector.base_url.replace(XML_TABLE, name)

        fetched_at = datetime.now(UTC)
        async with httpx.AsyncClient(
            timeout=connector.timeout,
            follow_redirects=True,
            transport=self._transport,
        ) as client:
            const = await _download(client, table("const"))
            alim = await _download(client, table("alim"))
            groups = await _download_if_there(client, table("alim_grp"))
            # The values file runs to tens of megabytes: it goes to disk, then is read as a stream.
            with tempfile.TemporaryFile() as compo:
                async with client.stream("GET", table("compo")) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes():
                        compo.write(chunk)
                compo.seek(0)
                header, rows = await asyncio.to_thread(ciqual_xml_rows, const, alim, compo, groups)

        mapper = CiqualRowMapper(header, source_version_of(connector.base_url))
        return [food for row in rows if (food := mapper.map_row(row, fetched_at)) is not None]


async def _download(client: httpx.AsyncClient, url: str) -> bytes:
    response = await client.get(url)
    response.raise_for_status()
    return response.content


async def _download_if_there(client: httpx.AsyncClient, url: str) -> bytes | None:
    response = await client.get(url)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


def detect_extension(url: str, content_type: str | None, content: bytes) -> str:
    suffix = Path(urlparse(url).path).suffix.lstrip(".").lower()
    if suffix in _SUPPORTED_EXTENSIONS:
        return suffix

    mapped = _CONTENT_TYPE_EXTENSIONS.get((content_type or "").split(";")[0].strip().lower())
    if mapped is not None:
        return mapped

    for signature, extension in _MAGIC_SIGNATURES:
        if content.startswith(signature):
            return extension

    return _DEFAULT_EXTENSION


def _decode_to_utf8(content: bytes) -> bytes:
    for encoding in _TEXT_ENCODINGS:
        try:
            return content.decode(encoding).encode("utf-8")
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace").encode("utf-8")
