import time
import unittest
from pathlib import Path

from gateway.config import ServerConfig

from .test_router import notes, running

FLAKY = str(Path(__file__).resolve().parent / "fixtures" / "flaky_server.py")


def flaky(timeout=5.0):
    return ServerConfig(name="flaky", transport="stdio", command="python", args=[FLAKY], timeout=timeout)


class ResilienceTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_call_times_out(self):
        async with running(flaky(timeout=0.5)) as r:
            start = time.perf_counter()
            with self.assertLogs("gateway", "WARNING"):
                result = await r.call_tool("slow", {})
            self.assertTrue(result.is_error)
            self.assertIn("timed out", result.content[0].text)
            self.assertLess(time.perf_counter() - start, 1.5)

    async def test_upstream_usable_after_timeout(self):
        async with running(flaky(timeout=0.5)) as r:
            with self.assertLogs("gateway", "WARNING"):
                await r.call_tool("slow", {})
            result = await r.call_tool("ping", {})
            self.assertFalse(result.is_error)

    async def test_dead_upstream_is_marked_down(self):
        async with running(flaky()) as r:
            with self.assertLogs("gateway", "ERROR"):
                result = await r.call_tool("die", {})
            self.assertIn("unavailable", result.content[0].text)
            result = await r.call_tool("ping", {})
            self.assertTrue(result.is_error)
            self.assertIn("unavailable", result.content[0].text)

    async def test_other_upstreams_survive(self):
        async with running(flaky(), notes("notes")) as r:
            with self.assertLogs("gateway", "ERROR"):
                await r.call_tool("die", {})
            result = await r.call_tool("get_note", {"id": 1})
            self.assertFalse(result.is_error)
            uris = [str(res.uri) for res in await r.list_resources()]
            self.assertEqual(uris, ["note://1", "note://2"])


if __name__ == "__main__":
    unittest.main()
