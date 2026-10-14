"""live mcp client connection to a single upstream over stdio"""

from __future__ import annotations

import sys
from contextlib import AsyncExitStack

from mcp import ClientSession, types
from mcp.client.stdio import (
    StdioServerParameters,
    get_default_environment,
    stdio_client,
)

from .config import ServerConfig


def _resolve_command(command: str) -> str:
    # use the interpreter running the gateway so servers.yaml can just say python
    if command in ("python", "python3"):
        return sys.executable
    return command


class Upstream:
    """one upstream mcp server and its client session"""

    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self.session: ClientSession | None = None
        self._stack = AsyncExitStack()

    @property
    def name(self) -> str:
        return self.config.name

    async def connect(self) -> None:
        params = StdioServerParameters(
            command=_resolve_command(self.config.command),
            args=self.config.args,
            env={**get_default_environment(), **self.config.env},
        )
        read, write = await self._stack.enter_async_context(stdio_client(params))
        session = await self._stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        self.session = session

    async def aclose(self) -> None:
        await self._stack.aclose()
        self.session = None

    async def list_tools(self) -> list[types.Tool]:
        assert self.session is not None, "upstream not connected"
        result = await self.session.list_tools()
        return result.tools

    async def call_tool(
        self, name: str, arguments: dict | None
    ) -> types.CallToolResult:
        assert self.session is not None, "upstream not connected"
        return await self.session.call_tool(name, arguments)
