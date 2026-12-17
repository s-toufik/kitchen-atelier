from dataclasses import dataclass

from pycraftcore.application_configuration.model import AsgiServer
from pycraftcore.oidc import ResourceServerSettings


@dataclass(frozen=True, slots=True)
class ServerParameters:
    resource_server: ResourceServerSettings
    product_country: str

    def __post_init__(self) -> None:
        if not self.product_country:
            raise ValueError("product_country names the country whose store products are kept")

    @classmethod
    def of(cls, server: AsgiServer) -> ServerParameters:
        parameters = server.parameters
        return cls(
            resource_server=ResourceServerSettings.of(parameters["resource_server"]),
            product_country=str(parameters["product_country"] or "").strip(),
        )
