"""demo mcp server exposing a few note tools over stdio"""

import anyio

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

# notes live in memory so they reset on each launch
NOTES: dict[int, dict[str, str]] = {
    1: {"title": "welcome", "body": "this note lives on the notes upstream"},
    2: {"title": "todo", "body": "wire the gateway to this server"},
}
_next_id = 3


def _text(payload: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=payload)])


def _error(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)], is_error=True
    )


TOOLS = [
    types.Tool(
        name="list_notes",
        description="List all notes as id and title pairs.",
        inputSchema={"type": "object", "properties": {}, "required": []},
    ),
    types.Tool(
        name="get_note",
        description="Get a single note by its integer id.",
        inputSchema={
            "type": "object",
            "properties": {"id": {"type": "integer"}},
            "required": ["id"],
        },
    ),
    types.Tool(
        name="add_note",
        description="Create a note with a title and body. Returns the new id.",
        inputSchema={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["title", "body"],
        },
    ),
]


PROMPTS = [
    types.Prompt(
        name="summarize_note",
        description="Ask for a short summary of one note.",
        arguments=[types.PromptArgument(name="id", description="note id", required=True)],
    ),
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_list_resources(ctx, params) -> types.ListResourcesResult:
    return types.ListResourcesResult(
        resources=[
            types.Resource(name=n["title"], uri=f"note://{nid}", mime_type="text/plain")
            for nid, n in sorted(NOTES.items())
        ]
    )


async def on_read_resource(
    ctx, params: types.ReadResourceRequestParams
) -> types.ReadResourceResult:
    uri = str(params.uri)
    note = NOTES.get(int(uri.removeprefix("note://"))) if uri.startswith("note://") else None
    if note is None:
        raise ValueError(f"no resource {uri!r}")
    return types.ReadResourceResult(
        contents=[
            types.TextResourceContents(uri=uri, mime_type="text/plain", text=note["body"])
        ]
    )


async def on_list_prompts(ctx, params) -> types.ListPromptsResult:
    return types.ListPromptsResult(prompts=PROMPTS)


async def on_get_prompt(ctx, params: types.GetPromptRequestParams) -> types.GetPromptResult:
    if params.name != "summarize_note":
        raise ValueError(f"unknown prompt {params.name!r}")
    note = NOTES.get(int((params.arguments or {}).get("id", 0)))
    if note is None:
        raise ValueError("no such note")
    text = f"Summarize this note in one sentence.\n\n{note['title']}\n\n{note['body']}"
    return types.GetPromptResult(
        messages=[
            types.PromptMessage(role="user", content=types.TextContent(type="text", text=text))
        ]
    )


async def on_call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    global _next_id
    name = params.name
    args = params.arguments or {}

    if name == "list_notes":
        lines = [f"{nid}: {n['title']}" for nid, n in sorted(NOTES.items())]
        return _text("\n".join(lines) if lines else "(no notes)")

    if name == "get_note":
        note = NOTES.get(args.get("id"))
        if note is None:
            return _error(f"no note with id {args.get('id')!r}")
        return _text(f"{note['title']}\n\n{note['body']}")

    if name == "add_note":
        nid = _next_id
        _next_id += 1
        NOTES[nid] = {"title": args["title"], "body": args["body"]}
        return _text(f"created note {nid}")

    return _error(f"unknown tool {name!r}")


def build_server() -> Server:
    return Server(
        name="notes",
        version="0.1.0",
        on_list_tools=on_list_tools,
        on_call_tool=on_call_tool,
        on_list_resources=on_list_resources,
        on_read_resource=on_read_resource,
        on_list_prompts=on_list_prompts,
        on_get_prompt=on_get_prompt,
    )


async def main() -> None:
    server = build_server()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    anyio.run(main)
