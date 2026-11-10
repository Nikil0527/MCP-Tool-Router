"""live mcp client connection to a single upstream over stdio or http"""

from __future__ import annotations

import logging
import sys
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack

import anyio
from anyio.abc import TaskGroup

from mcp import ClientSession, types
from mcp.client.stdio import (
    StdioServerParameters,
    get_default_environment,
    stdio_client,
)
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from .config import ServerConfig

log = logging.getLogger("gateway")


def _resolve_command(command: str) -> str:
    # use the interpreter running the gateway so servers.yaml can just say python
    if command in ("python", "python3"):
        return sys.executable
    return command


class Upstream:
    """one upstream mcp server and its client session"""

    ping_interval = 15.0
    max_backoff = 30.0

    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self.session: ClientSession | None = None
        self.capabilities: types.ServerCapabilities | None = None
        self.alive = False
        self.on_reconnect: Callable[[], Awaitable[None]] | None = None
        self._stop = anyio.Event()
        self._wake = anyio.Event()
        self._done: anyio.Event | None = None

    @property
    def name(self) -> str:
        return self.config.name

    async def start(self, tg: TaskGroup) -> None:
        # own task since anyio ties cancel scopes to the task that opened them
        await tg.start(self._run)

    def mark_lost(self) -> None:
        self.alive = False
        self._wake.set()

    async def _run(self, *, task_status=anyio.TASK_STATUS_IGNORED) -> None:
        self._done = anyio.Event()
        started = False
        delay = 1.0
        try:
            while not self._stop.is_set():
                try:
                    async with AsyncExitStack() as stack:
                        await self._open(stack)
                        if started:
                            log.info("reconnected to upstream %r", self.name)
                            await self._reconnected()
                        else:
                            task_status.started()
                            started = True
                        delay = 1.0
                        await self._watch()
                except Exception as exc:
                    if not started:
                        raise
                    log.warning("upstream %r: %s", self.name, exc)
                finally:
                    self.session = None
                    self.alive = False
                if self._stop.is_set():
                    break
                log.info("retrying upstream %r in %.0fs", self.name, delay)
                with anyio.move_on_after(delay):
                    await self._stop.wait()
                delay = min(delay * 2, self.max_backoff)
        finally:
            self._done.set()

    async def _watch(self) -> None:
        # ping now and then so a dead upstream is noticed before someone calls it
        self._wake = anyio.Event()
        if self._stop.is_set():
            return
        while not self._wake.is_set():
            with anyio.move_on_after(self.ping_interval):
                await self._wake.wait()
            if self._wake.is_set():
                return
            try:
                await self.session.send_ping()
            except Exception:
                log.error("lost connection to upstream %r", self.name)
                return

    async def _reconnected(self) -> None:
        if self.on_reconnect is None:
            return
        try:
            await self.on_reconnect()
        except Exception:
            log.exception("refresh after reconnecting to %r failed", self.name)

    async def _open(self, stack: AsyncExitStack) -> None:
        if self.config.transport == "http":
            client = await stack.enter_async_context(
                create_mcp_http_client(headers=self.config.headers)
            )
            read, write = await stack.enter_async_context(
                streamable_http_client(self.config.url, http_client=client)
            )
        else:
            params = StdioServerParameters(
                command=_resolve_command(self.config.command),
                args=self.config.args,
                env={**get_default_environment(), **self.config.env},
            )
            read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        init = await session.initialize()
        self.capabilities = init.capabilities
        self.session = session
        self.alive = True

    async def aclose(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._done is not None:
            await self._done.wait()

    async def list_tools(self) -> list[types.Tool]:
        assert self.session is not None, "upstream not connected"
        result = await self.session.list_tools()
        return result.tools

    async def call_tool(
        self, name: str, arguments: dict | None
    ) -> types.CallToolResult:
        assert self.session is not None, "upstream not connected"
        return await self.session.call_tool(
            name, arguments, read_timeout_seconds=self.config.timeout
        )

    async def list_resources(self) -> list[types.Resource]:
        assert self.session is not None, "upstream not connected"
        result = await self.session.list_resources()
        return result.resources

    async def read_resource(self, uri: str) -> types.ReadResourceResult:
        assert self.session is not None, "upstream not connected"
        return await self.session.read_resource(uri)

    async def list_prompts(self) -> list[types.Prompt]:
        assert self.session is not None, "upstream not connected"
        result = await self.session.list_prompts()
        return result.prompts

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None
    ) -> types.GetPromptResult:
        assert self.session is not None, "upstream not connected"
        return await self.session.get_prompt(name, arguments)
