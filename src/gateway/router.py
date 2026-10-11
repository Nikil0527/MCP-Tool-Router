"""routes tool calls across the configured upstreams"""

from __future__ import annotations

from collections import Counter

from mcp import types

from .config import ServerConfig
from .upstreams import Upstream


class Router:
    def __init__(self, configs: list[ServerConfig]) -> None:
        self._upstreams = [Upstream(c) for c in configs]
        self._tools: list[types.Tool] = []
        self._routes: dict[str, tuple[Upstream, str]] = {}

    async def connect(self) -> None:
        try:
            for up in self._upstreams:
                await up.connect()
            await self._index()
        except Exception:
            await self.aclose()
            raise

    async def aclose(self) -> None:
        for up in reversed(self._upstreams):
            await up.aclose()

    async def _index(self) -> None:
        found: list[tuple[Upstream, types.Tool]] = []
        for up in self._upstreams:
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
        return await up.call_tool(original, arguments)
