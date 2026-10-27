"""live mcp client connection to a single upstream over stdio or http"""

from __future__ import annotations

import sys
from contextlib import AsyncExitStack

from mcp import ClientSession, types
from mcp.client.stdio import (
    StdioServerParameters,
    get_default_environment,
    stdio_client,
)
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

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
        self.capabilities: types.ServerCapabilities | None = None
        self.alive = False
        self._stack = AsyncExitStack()

    @property
    def name(self) -> str:
        return self.config.name

    async def connect(self) -> None:
        if self.config.transport == "http":
            read, write = await self._open_http()
        else:
            read, write = await self._open_stdio()
        session = await self._stack.enter_async_context(ClientSession(read, write))
        init = await session.initialize()
        self.capabilities = init.capabilities
        self.session = session
        self.alive = True

    async def _open_stdio(self):
        params = StdioServerParameters(
            command=_resolve_command(self.config.command),
            args=self.config.args,
            env={**get_default_environment(), **self.config.env},
        )
        return await self._stack.enter_async_context(stdio_client(params))

    async def _open_http(self):
        client = await self._stack.enter_async_context(
            create_mcp_http_client(headers=self.config.headers)
        )
        return await self._stack.enter_async_context(
            streamable_http_client(self.config.url, http_client=client)
        )

    async def aclose(self) -> None:
        await self._stack.aclose()
        self.session = None
        self.alive = False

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
