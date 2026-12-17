from datetime import UTC, datetime

from pycraftcore.jwt import InvalidTokenException, TokenClaims

TOKEN: str = "test"
SIGNED_IN: dict[str, str] = {"Authorization": f"Bearer {TOKEN}"}
ROLE: str = "app:kitchen"


class AcceptingTokens:
    def __init__(self, roles: frozenset[str] = frozenset({ROLE})) -> None:
        self._roles = roles

    async def verify(self, token: str) -> TokenClaims:
        if token != TOKEN:
            raise InvalidTokenException("the token is not valid")
        return TokenClaims(
            subject="a1b2", issued_at=datetime.now(UTC), username="you", roles=self._roles
        )
