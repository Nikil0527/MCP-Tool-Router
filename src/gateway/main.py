"""fastapi host that exposes the gateway mcp server over streamable http at /mcp"""

from __future__ import annotations

import contextlib

from fastapi import FastAPI
from starlette.types import Receive, Scope, Send

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from . import __version__
from .auth import StaticTokenVerifier, load_tokens, require_auth
from .config import load_config
from .router import Router

_router: Router | None = None


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    assert _router is not None, "gateway not started"
    tools = await _router.list_tools()
    return types.ListToolsResult(tools=tools)


async def on_call_tool(
    ctx, params: types.CallToolRequestParams
) -> types.CallToolResult:
    assert _router is not None, "gateway not started"
    return await _router.call_tool(params.name, params.arguments)


mcp_server = Server(
    name="mcp-tool-router",
    version=__version__,
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
)

session_manager = StreamableHTTPSessionManager(app=mcp_server, json_response=True)


async def handle_mcp(scope: Scope, receive: Receive, send: Send) -> None:
    await session_manager.handle_request(scope, receive, send)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    global _router
    router = Router(load_config())
    try:
        await router.connect()
    except Exception as exc:
        raise RuntimeError(f"failed to start upstreams: {exc}") from exc
    _router = router
    async with session_manager.run():
        yield
    await router.aclose()
    _router = None


app = FastAPI(title="mcp-tool-router", version=__version__, lifespan=lifespan)

_verifier = StaticTokenVerifier(load_tokens())
app.mount("/mcp", require_auth(handle_mcp, _verifier))
