"""fastapi host that exposes the gateway mcp server over streamable http at /mcp"""

from __future__ import annotations

import contextlib
import time

from fastapi import FastAPI
from starlette.types import Receive, Scope, Send

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from . import __version__
from .audit import caller, record
from .auth import StaticTokenVerifier, load_tokens, require_auth
from .config import load_config
from .permissions import load_permissions
from .ratelimit import load_rate_limiter
from .router import Router

_router: Router | None = None
_perms = load_permissions()
_limiter = load_rate_limiter()


def _error(text: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], is_error=True
    )


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    assert _router is not None, "gateway not started"
    who = caller()
    tools = [t for t in await _router.list_tools() if _perms.allowed(who, t.name)]
    return types.ListToolsResult(tools=tools)


async def on_call_tool(
    ctx, params: types.CallToolRequestParams
) -> types.CallToolResult:
    assert _router is not None, "gateway not started"
    who = caller()
    if not _perms.allowed(who, params.name):
        record(who, params.name, False, 0.0, "denied")
        return _error(f"not permitted: {params.name}")
    if not _limiter.allow(who):
        record(who, params.name, False, 0.0, "rate_limited")
        return _error("rate limit exceeded")
    start = time.perf_counter()
    result = await _router.call_tool(params.name, params.arguments)
    record(who, params.name, not result.is_error, (time.perf_counter() - start) * 1000)
    return result


async def on_list_resources(ctx, params) -> types.ListResourcesResult:
    assert _router is not None, "gateway not started"
    return types.ListResourcesResult(resources=await _router.list_resources())


async def on_read_resource(
    ctx, params: types.ReadResourceRequestParams
) -> types.ReadResourceResult:
    assert _router is not None, "gateway not started"
    if not _limiter.allow(caller()):
        raise ValueError("rate limit exceeded")
    return await _router.read_resource(str(params.uri))


async def on_list_prompts(ctx, params) -> types.ListPromptsResult:
    assert _router is not None, "gateway not started"
    who = caller()
    prompts = [p for p in await _router.list_prompts() if _perms.allowed(who, p.name)]
    return types.ListPromptsResult(prompts=prompts)


async def on_get_prompt(
    ctx, params: types.GetPromptRequestParams
) -> types.GetPromptResult:
    assert _router is not None, "gateway not started"
    who = caller()
    if not _perms.allowed(who, params.name):
        raise ValueError(f"not permitted: {params.name}")
    if not _limiter.allow(who):
        raise ValueError("rate limit exceeded")
    return await _router.get_prompt(params.name, params.arguments)


mcp_server = Server(
    name="mcp-tool-router",
    version=__version__,
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
    on_list_resources=on_list_resources,
    on_read_resource=on_read_resource,
    on_list_prompts=on_list_prompts,
    on_get_prompt=on_get_prompt,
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


@app.get("/health")
async def health():
    ups = _router.status() if _router else {}
    ok = bool(ups) and all(ups.values())
    return {"status": "ok" if ok else "degraded", "upstreams": ups}

_verifier = StaticTokenVerifier(load_tokens())
# a route instead of a mount so /mcp doesn't redirect to /mcp/
app.add_route("/mcp", require_auth(handle_mcp, _verifier), include_in_schema=False)
