"""routes tool calls across the configured upstreams"""

from __future__ import annotations

import json
import logging
from collections import Counter

from mcp import types

from .cache import TTLCache
from .config import ServerConfig
from .upstreams import Upstream

log = logging.getLogger("gateway")


class Router:
    def __init__(self, configs: list[ServerConfig]) -> None:
        self._upstreams = [Upstream(c) for c in configs]
        self._live: list[Upstream] = []
        self._tools: list[types.Tool] = []
        self._routes: dict[str, tuple[Upstream, str]] = {}
        self._cache = TTLCache()

    async def connect(self) -> None:
        for up in self._upstreams:
            try:
                await up.connect()
            except Exception as exc:
                log.warning("skipping upstream %r: %s", up.name, exc)
                await up.aclose()
                continue
            self._live.append(up)
        if not self._live:
            raise RuntimeError("no upstreams could be started")
        try:
            await self._index()
        except Exception:
            await self.aclose()
            raise

    async def aclose(self) -> None:
        for up in reversed(self._upstreams):
            await up.aclose()
        self._live = []

    async def _index(self) -> None:
        found: list[tuple[Upstream, types.Tool]] = []
        for up in self._live:
            for tool in await up.list_tools():
                found.append((up, tool))

        counts = Counter(tool.name for _, tool in found)
        self._tools = []
        self._routes = {}
        for up, tool in found:
            # only prefix when the same name comes from more than one upstream
            name = tool.name if counts[tool.name] == 1 else f"{up.name}__{tool.name}"
            self._routes[name] = (up, tool.name)
            self._tools.append(tool.model_copy(update={"name": name}))

    async def list_tools(self) -> list[types.Tool]:
        return self._tools

    async def call_tool(
        self, name: str, arguments: dict | None
    ) -> types.CallToolResult:
        route = self._routes.get(name)
        if route is None:
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=f"unknown tool {name!r}")],
                is_error=True,
            )
        up, original = route

        ttl = up.config.cache.get(original)
        if not ttl:
            return await up.call_tool(original, arguments)

        key = (up.name, original, json.dumps(arguments or {}, sort_keys=True, default=str))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        result = await up.call_tool(original, arguments)
        if not result.is_error:
            self._cache.set(key, result, ttl)
        return result
