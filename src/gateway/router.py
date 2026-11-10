"""routes tool calls across the configured upstreams"""

from __future__ import annotations

import json
import logging
from collections import Counter
from contextlib import AsyncExitStack

import anyio
from mcp import types
from mcp.shared.exceptions import MCPError
from mcp.types import CONNECTION_CLOSED, REQUEST_TIMEOUT

from .cache import TTLCache
from .config import ServerConfig
from .upstreams import Upstream

log = logging.getLogger("gateway")


def _error(text: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], is_error=True
    )


def _expose(found):
    counts = Counter(item.name for _, item in found)
    items, routes = [], {}
    for up, item in found:
        # only prefix when the same name comes from more than one upstream
        name = item.name if counts[item.name] == 1 else f"{up.name}__{item.name}"
        routes[name] = (up, item.name)
        items.append(item.model_copy(update={"name": name}))
    return items, routes


class Router:
    def __init__(self, configs: list[ServerConfig]) -> None:
        self._upstreams = [Upstream(c) for c in configs]
        self._live: list[Upstream] = []
        self._tools: list[types.Tool] = []
        self._routes: dict[str, tuple[Upstream, str]] = {}
        self._prompts: list[types.Prompt] = []
        self._prompt_routes: dict[str, tuple[Upstream, str]] = {}
        self._resource_routes: dict[str, Upstream] = {}
        self._found_tools: list[tuple[Upstream, types.Tool]] = []
        self._found_prompts: list[tuple[Upstream, types.Prompt]] = []
        self._cache = TTLCache()
        self._stack: AsyncExitStack | None = None

    async def connect(self) -> None:
        self._stack = AsyncExitStack()
        tg = await self._stack.enter_async_context(anyio.create_task_group())
        for up in self._upstreams:
            try:
                await up.start(tg)
            except Exception as exc:
                log.warning("skipping upstream %r: %s", up.name, exc)
                continue
            up.on_reconnect = self._index
            self._live.append(up)
        try:
            if not self._live:
                raise RuntimeError("no upstreams could be started")
            await self._index()
        except BaseException:
            await self.aclose()
            raise

    def _lost(self, up: Upstream) -> types.CallToolResult:
        if up.alive:
            log.error("lost connection to upstream %r", up.name)
            up.mark_lost()
        return _error(f"upstream {up.name!r} is unavailable")

    def status(self) -> dict[str, bool]:
        return {up.name: up.alive for up in self._upstreams}

    async def aclose(self) -> None:
        for up in reversed(self._upstreams):
            await up.aclose()
        self._live = []
        if self._stack is not None:
            await self._stack.aclose()
            self._stack = None

    async def _index(self) -> None:
        tools, prompts = [], []
        for up in self._live:
            if not up.alive:
                # keep its old entries so calls get "unavailable" instead of "unknown"
                tools += [(u, t) for u, t in self._found_tools if u is up]
                prompts += [(u, p) for u, p in self._found_prompts if u is up]
                continue
            for tool in await up.list_tools():
                tools.append((up, tool))
            if up.capabilities and up.capabilities.prompts:
                for prompt in await up.list_prompts():
                    prompts.append((up, prompt))
        self._found_tools, self._found_prompts = tools, prompts
        self._tools, self._routes = _expose(tools)
        self._prompts, self._prompt_routes = _expose(prompts)

    async def list_tools(self) -> list[types.Tool]:
        return self._tools

    async def list_prompts(self) -> list[types.Prompt]:
        return self._prompts

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None
    ) -> types.GetPromptResult:
        route = self._prompt_routes.get(name)
        if route is None:
            raise ValueError(f"unknown prompt {name!r}")
        up, original = route
        return await up.get_prompt(original, arguments)

    async def list_resources(self) -> list[types.Resource]:
        resources = []
        routes: dict[str, Upstream] = {}
        for up in self._live:
            if not up.alive or not (up.capabilities and up.capabilities.resources):
                continue
            try:
                found = await up.list_resources()
            except MCPError as exc:
                if exc.code != CONNECTION_CLOSED:
                    raise
                self._lost(up)
                continue
            for res in found:
                uri = str(res.uri)
                if uri in routes:
                    log.warning("resource %s from %r hidden by %r", uri, up.name, routes[uri].name)
                    continue
                routes[uri] = up
                resources.append(res)
        self._resource_routes = routes
        return resources

    async def read_resource(self, uri: str) -> types.ReadResourceResult:
        up = self._resource_routes.get(uri)
        if up is None:
            # resources can appear after startup, so refresh before giving up
            await self.list_resources()
            up = self._resource_routes.get(uri)
        if up is None:
            raise ValueError(f"unknown resource {uri!r}")
        return await up.read_resource(uri)

    async def call_tool(
        self, name: str, arguments: dict | None
    ) -> types.CallToolResult:
        route = self._routes.get(name)
        if route is None:
            return _error(f"unknown tool {name!r}")
        up, original = route

        ttl = up.config.cache.get(original)
        key = (up.name, original, json.dumps(arguments or {}, sort_keys=True, default=str))
        if ttl:
            cached = self._cache.get(key)
            if cached is not None:
                return cached

        if not up.alive:
            return _error(f"upstream {up.name!r} is unavailable")
        try:
            result = await up.call_tool(original, arguments)
        except MCPError as exc:
            if exc.code == CONNECTION_CLOSED:
                return self._lost(up)
            if exc.code != REQUEST_TIMEOUT:
                raise
            log.warning("upstream %r timed out on %s", up.name, original)
            return _error(f"upstream {up.name!r} timed out")

        if ttl and not result.is_error:
            self._cache.set(key, result, ttl)
        return result
