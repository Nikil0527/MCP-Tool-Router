"""bearer-token auth for the gateway mcp endpoint"""

from __future__ import annotations

import hmac
import os
from collections.abc import Awaitable, Callable

from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.types import Receive, Scope, Send

from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import (
    BearerAuthBackend,
    RequireAuthMiddleware,
)
from mcp.server.auth.provider import AccessToken, TokenVerifier

ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class StaticTokenVerifier(TokenVerifier):
    """checks a presented token against a fixed set of pre-shared tokens"""

    def __init__(self, tokens: dict[str, str]) -> None:
        if not tokens:
            raise ValueError("no tokens configured")
        self._tokens = tokens

    async def verify_token(self, token: str) -> AccessToken | None:
        caller = None
        for value, name in self._tokens.items():
            # no early return so a match can't be timed
            if hmac.compare_digest(token, value):
                caller = name
        if caller is None:
            return None
        return AccessToken(token=token, client_id=caller, scopes=[])


def load_tokens(env_var: str = "GATEWAY_TOKENS") -> dict[str, str]:
    raw = os.environ.get(env_var, "")
    tokens: dict[str, str] = {}
    for i, item in enumerate(part.strip() for part in raw.split(",")):
        if not item:
            continue
        if ":" in item:
            name, _, value = item.partition(":")
            name, value = name.strip(), value.strip()
        else:
            name, value = f"client-{i}", item
        if value:
            tokens[value] = name or f"client-{i}"
    if not tokens:
        raise RuntimeError(f"{env_var} is not set")
    return tokens


def require_auth(
    app: ASGIApp,
    verifier: TokenVerifier,
    required_scopes: list[str] | None = None,
) -> ASGIApp:
    guarded = RequireAuthMiddleware(app, required_scopes=required_scopes or [])
    return AuthenticationMiddleware(
        AuthContextMiddleware(guarded), backend=BearerAuthBackend(verifier)
    )
