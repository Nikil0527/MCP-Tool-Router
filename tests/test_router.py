import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from gateway.config import ServerConfig
from gateway.router import Router

NOTES = str(Path(__file__).resolve().parents[1] / "demo_servers" / "notes_server.py")


def notes(name, **kwargs):
    return ServerConfig(name=name, transport="stdio", command="python", args=[NOTES], **kwargs)


@asynccontextmanager
async def running(*configs):
    router = Router(list(configs))
    await router.connect()
    try:
        yield router
    finally:
        await router.aclose()


def text(result):
    return result.content[0].text


class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_upstream_keeps_names(self):
        async with running(notes("notes")) as r:
            names = [t.name for t in await r.list_tools()]
            self.assertEqual(names, ["list_notes", "get_note", "add_note"])
            self.assertIn("welcome", text(await r.call_tool("get_note", {"id": 1})))

    async def test_collisions_are_prefixed_and_isolated(self):
        async with running(notes("a"), notes("b")) as r:
            names = {t.name for t in await r.list_tools()}
            self.assertIn("a__get_note", names)
            self.assertIn("b__get_note", names)
            await r.call_tool("b__add_note", {"title": "x", "body": "y"})
            self.assertIn("3: x", text(await r.call_tool("b__list_notes", {})))
            self.assertNotIn("3: x", text(await r.call_tool("a__list_notes", {})))

    async def test_unknown_tool(self):
        async with running(notes("notes")) as r:
            self.assertTrue((await r.call_tool("nope", {})).is_error)

    async def test_cache(self):
        async with running(notes("notes", cache={"get_note": 30})) as r:
            first = await r.call_tool("get_note", {"id": 1})
            self.assertIs(first, await r.call_tool("get_note", {"id": 1}))
            self.assertIsNot(first, await r.call_tool("get_note", {"id": 2}))
            miss = await r.call_tool("get_note", {"id": 99})
            self.assertTrue(miss.is_error)
            self.assertIsNot(miss, await r.call_tool("get_note", {"id": 99}))

    async def test_prompts(self):
        async with running(notes("notes")) as r:
            self.assertEqual([p.name for p in await r.list_prompts()], ["summarize_note"])
            result = await r.get_prompt("summarize_note", {"id": "2"})
            self.assertIn("wire the gateway", result.messages[0].content.text)
            with self.assertRaises(ValueError):
                await r.get_prompt("nope", None)

    async def test_prompt_collisions_are_prefixed(self):
        async with running(notes("a"), notes("b")) as r:
            names = {p.name for p in await r.list_prompts()}
            self.assertEqual(names, {"a__summarize_note", "b__summarize_note"})

    async def test_resources(self):
        async with running(notes("notes")) as r:
            uris = [str(res.uri) for res in await r.list_resources()]
            self.assertEqual(uris, ["note://1", "note://2"])
            result = await r.read_resource("note://1")
            self.assertIn("lives on the notes upstream", result.contents[0].text)
            with self.assertRaises(ValueError):
                await r.read_resource("note://99")

    async def test_new_resource_found_without_relisting(self):
        async with running(notes("notes")) as r:
            await r.list_resources()
            await r.call_tool("add_note", {"title": "later", "body": "added after"})
            result = await r.read_resource("note://3")
            self.assertEqual(result.contents[0].text, "added after")

    async def test_duplicate_resource_uris(self):
        async with running(notes("a"), notes("b")) as r:
            with self.assertLogs("gateway", "WARNING"):
                uris = [str(res.uri) for res in await r.list_resources()]
            self.assertEqual(uris, ["note://1", "note://2"])

    async def test_skips_broken_upstream(self):
        broken = ServerConfig(name="bad", transport="stdio", command="no-such-binary-xyz")
        with self.assertLogs("gateway", "WARNING"):
            async with running(notes("good"), broken) as r:
                self.assertEqual(len(await r.list_tools()), 3)

    async def test_all_broken_fails(self):
        broken = ServerConfig(name="bad", transport="stdio", command="no-such-binary-xyz")
        with self.assertLogs("gateway", "WARNING"), self.assertRaises(RuntimeError):
            await Router([broken]).connect()


if __name__ == "__main__":
    unittest.main()
