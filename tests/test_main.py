import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("GATEWAY_TOKENS", "test:t")

from fastapi.testclient import TestClient

import gateway.main as m
from gateway.permissions import Permissions
from gateway.ratelimit import RateLimiter


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(m.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def call(self, fn, *args):
        return self.client.portal.call(fn, *args)

    def test_health(self):
        body = self.client.get("/health").json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["upstreams"], {"notes": True, "calc": True})

    def test_health_degraded(self):
        up = m._router._upstreams[1]
        up.alive = False
        try:
            body = self.client.get("/health").json()
        finally:
            up.alive = True
        self.assertEqual(body["status"], "degraded")
        self.assertFalse(body["upstreams"]["calc"])

    def test_mcp_needs_token(self):
        res = self.client.post("/mcp", json={}, follow_redirects=False)
        self.assertEqual(res.status_code, 401)

    def test_prompts_follow_permissions(self):
        perms = Permissions("*", {"limited": ["get_note"]})
        with mock.patch.object(m, "_perms", perms):
            with mock.patch.object(m, "caller", return_value="limited"):
                listed = self.call(m.on_list_prompts, None, None)
                self.assertEqual(listed.prompts, [])
                params = SimpleNamespace(name="summarize_note", arguments={"id": "1"})
                with self.assertRaises(ValueError):
                    self.call(m.on_get_prompt, None, params)
            with mock.patch.object(m, "caller", return_value="anyone"):
                listed = self.call(m.on_list_prompts, None, None)
                self.assertEqual([p.name for p in listed.prompts], ["summarize_note"])

    def test_prompts_and_resources_are_rate_limited(self):
        with mock.patch.object(m, "_limiter", RateLimiter(rate=0.001, burst=1)):
            with mock.patch.object(m, "caller", return_value="busy"):
                params = SimpleNamespace(name="summarize_note", arguments={"id": "1"})
                self.call(m.on_get_prompt, None, params)
                with self.assertRaises(ValueError):
                    self.call(m.on_get_prompt, None, params)
                with self.assertRaises(ValueError):
                    self.call(m.on_read_resource, None, SimpleNamespace(uri="note://1"))


if __name__ == "__main__":
    unittest.main()
