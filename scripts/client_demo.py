"""small mcp client that tries out the gateway over http"""

from __future__ import annotations

import os

import anyio
import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = "http://localhost:8000/mcp"
TOKEN = os.environ.get("GATEWAY_TOKEN", "")


def _render(result) -> str:
    parts = []
    for block in result.content:
        parts.append(getattr(block, "text", repr(block)))
    return "\n".join(parts)


async def main() -> None:
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    async with httpx2.AsyncClient(headers=headers) as http_client:
        async with streamable_http_client(URL, http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                tools = await session.list_tools()
                print("tools:", [t.name for t in tools.tools])

                listed = await session.call_tool("list_notes", {})
                print("\nlist_notes ->")
                print(_render(listed))

                got = await session.call_tool("get_note", {"id": 1})
                print("\nget_note(1) ->")
                print(_render(got))

                added = await session.call_tool(
                    "add_note", {"title": "from client", "body": "hello via gateway"}
                )
                print("\nadd_note ->")
                print(_render(added))

                total = await session.call_tool("add", {"a": 2, "b": 40})
                print("\nadd(2, 40) ->", _render(total))

                prompts = await session.list_prompts()
                print("\nprompts:", [p.name for p in prompts.prompts])
                if prompts.prompts:
                    got = await session.get_prompt("summarize_note", {"id": "1"})
                    print(got.messages[0].content.text)


if __name__ == "__main__":
    anyio.run(main)
