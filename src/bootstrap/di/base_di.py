import asyncio
from functools import cached_property

from pycraftcore.application_configuration import ApplicationConfiguration
from pycraftcore.application_configuration.model import AsgiServer, TelemetryConnector
from pycraftcore.http.port import AsyncHttpFactory
from pycraftcore.logger import configure_logging
from pycraftcore.logger.adapter import StandardLogger
from pycraftcore.logger.port import Logger
from pycraftcore.repository.port import AsyncRepositoryFactory
from pycraftcore.telemetry.adapter import OpenTelemetryProvider
from pycraftcore.telemetry.port import TelemetryProvider

from bootstrap.configuration.application_configuration import SetApplicationConfiguration
from bootstrap.configuration.application_logger import create_logger
from bootstrap.configuration.server_parameters import ServerParameters
from bootstrap.configuration.settings import ProcessSettings
from bootstrap.constant import SERVER_NAME
from src import APPLICATION_NAME


class BaseDI:
    def __init__(self, settings: ProcessSettings) -> None:
        self._settings = settings
        self._clients: list[AsyncHttpFactory] = []
        self._repositories: list[AsyncRepositoryFactory] = []

    @cached_property
    def _configuration(self) -> ApplicationConfiguration:
        configuration = SetApplicationConfiguration(self._settings)()
        configure_logging(configuration.log)
        return configuration

    @cached_property
    def _server(self) -> AsgiServer:
        return self._configuration.server.asgi(SERVER_NAME)

    @cached_property
    def _server_parameters(self) -> ServerParameters:
        return ServerParameters.of(self._server)

    @cached_property
    def _logging(self) -> Logger:
        return create_logger(StandardLogger())

    @cached_property
    def _telemetry_provider(self) -> TelemetryProvider:
        connector: TelemetryConnector = self._configuration.connector.telemetry("open_telemetry")
        return OpenTelemetryProvider(
            service_name=APPLICATION_NAME,
            environment=self._configuration.env,
            otlp_endpoint=connector.endpoint,
        )

    def _register_client(self, client: AsyncHttpFactory) -> AsyncHttpFactory:
        self._clients.append(client)
        return client

    def _register_repository(self, repository: AsyncRepositoryFactory) -> AsyncRepositoryFactory:
        self._repositories.append(repository)
        return repository

    async def _start_factories(self) -> None:
        for client in self._clients:
            if hasattr(client, "start"):
                await client.start()

    async def _stop_factories(self) -> None:
        for client in self._clients:
            if hasattr(client, "close"):
                await client.close()
        for repository in self._repositories:
            await repository.disconnect()

    async def _shutdown_telemetry(self) -> None:
        provider = self.__dict__.pop("_telemetry_provider", None)
        if provider is not None:
            await asyncio.to_thread(provider.shutdown)
