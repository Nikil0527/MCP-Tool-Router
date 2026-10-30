"""second demo server with a couple of math and text tools"""

import anyio

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

NUMBERS = {
    "type": "object",
    "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
    "required": ["a", "b"],
}

TOOLS = [
    types.Tool(name="add", description="Add two numbers.", inputSchema=NUMBERS),
    types.Tool(name="multiply", description="Multiply two numbers.", inputSchema=NUMBERS),
    types.Tool(
        name="word_count",
        description="Count the words in some text.",
        inputSchema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    ),
]


def _text(payload) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=str(payload))])


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    args = params.arguments or {}
    if params.name == "add":
        return _text(args["a"] + args["b"])
    if params.name == "multiply":
        return _text(args["a"] * args["b"])
    if params.name == "word_count":
        return _text(len(args["text"].split()))
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=f"unknown tool {params.name!r}")],
        is_error=True,
    )


async def main() -> None:
    server = Server(name="calc", version="0.1.0", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    anyio.run(main)
