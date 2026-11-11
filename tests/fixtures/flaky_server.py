"""test upstream with a slow tool and tools that kill the process"""

import os
import threading

import anyio

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

EMPTY = {"type": "object", "properties": {}}
TOOLS = [
    types.Tool(name="ping", description="returns right away", inputSchema=EMPTY),
    types.Tool(name="slow", description="sleeps for two seconds", inputSchema=EMPTY),
    types.Tool(name="die", description="exits the process", inputSchema=EMPTY),
    types.Tool(name="die_soon", description="exits shortly after replying", inputSchema=EMPTY),
]


async def on_list_tools(ctx, params):
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params):
    if params.name == "die":
        os._exit(1)
    if params.name == "die_soon":
        threading.Timer(0.3, os._exit, args=(1,)).start()
    if params.name == "slow":
        await anyio.sleep(2)
    return types.CallToolResult(content=[types.TextContent(type="text", text=params.name)])


async def main():
    server = Server(name="flaky", version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    anyio.run(main)
