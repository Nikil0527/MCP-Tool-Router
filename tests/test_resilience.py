import time
import unittest
from pathlib import Path
from unittest import mock

import anyio

from gateway.config import ServerConfig
from gateway.upstreams import Upstream

from .test_router import notes, running

FLAKY = str(Path(__file__).resolve().parent / "fixtures" / "flaky_server.py")


def flaky(timeout=5.0):
    return ServerConfig(name="flaky", transport="stdio", command="python", args=[FLAKY], timeout=timeout)


async def wait_for(check, limit=10.0):
    with anyio.fail_after(limit):
        while not check():
            await anyio.sleep(0.05)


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

    async def test_reconnects_after_dying(self):
        async with running(flaky()) as r:
            with self.assertLogs("gateway", "INFO") as logs:
                await r.call_tool("die", {})
                await wait_for(lambda: r.status()["flaky"])
            self.assertTrue(any("reconnected" in line for line in logs.output))
            result = await r.call_tool("ping", {})
            self.assertFalse(result.is_error)

    async def test_tools_stay_listed_while_down(self):
        async with running(flaky()) as r:
            with self.assertLogs("gateway", "ERROR"):
                await r.call_tool("die", {})
            names = [t.name for t in await r.list_tools()]
            self.assertIn("ping", names)

    async def test_ping_notices_dead_upstream(self):
        with mock.patch.object(Upstream, "ping_interval", 0.2):
            async with running(flaky()) as r:
                with self.assertLogs("gateway", "INFO"):
                    result = await r.call_tool("die_soon", {})
                    self.assertFalse(result.is_error)
                    await wait_for(lambda: not r.status()["flaky"])
                    await wait_for(lambda: r.status()["flaky"])

    async def test_close_while_reconnecting(self):
        start = time.perf_counter()
        async with running(flaky()) as r:
            with self.assertLogs("gateway", "ERROR"):
                await r.call_tool("die", {})
        self.assertLess(time.perf_counter() - start, 3)


if __name__ == "__main__":
    unittest.main()
