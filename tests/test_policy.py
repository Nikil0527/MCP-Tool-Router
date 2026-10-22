import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gateway.cache import TTLCache
from gateway.permissions import Permissions, load_permissions
from gateway.ratelimit import RateLimiter


class PermissionsTests(unittest.TestCase):
    def test_wildcard(self):
        self.assertTrue(Permissions(["*"], {}).allowed("anyone", "add_note"))

    def test_caller_list(self):
        p = Permissions(None, {"reader": ["get_note"]})
        self.assertTrue(p.allowed("reader", "get_note"))
        self.assertFalse(p.allowed("reader", "add_note"))

    def test_unlisted_caller_without_default(self):
        self.assertFalse(Permissions(None, {"reader": ["*"]}).allowed("ghost", "get_note"))

    def test_missing_file_allows_all(self):
        p = load_permissions(Path(tempfile.mkdtemp()) / "missing.yaml")
        self.assertTrue(p.allowed("anyone", "anything"))

    def test_load_file(self):
        path = Path(tempfile.mkdtemp()) / "permissions.yaml"
        path.write_text("default: '*'\ncallers:\n  reader: [list_notes]\n", encoding="utf-8")
        p = load_permissions(path)
        self.assertTrue(p.allowed("backend", "add_note"))
        self.assertFalse(p.allowed("reader", "add_note"))


class RateLimiterTests(unittest.TestCase):
    def test_burst_then_refill(self):
        with mock.patch("gateway.ratelimit.time.monotonic", return_value=100.0) as clock:
            r = RateLimiter(rate=1, burst=2)
            self.assertEqual([r.allow("a") for _ in range(3)], [True, True, False])
            clock.return_value = 101.0
            self.assertTrue(r.allow("a"))

    def test_callers_are_separate(self):
        r = RateLimiter(rate=0, burst=1)
        self.assertTrue(r.allow("a"))
        self.assertFalse(r.allow("a"))
        self.assertTrue(r.allow("b"))


class CacheTests(unittest.TestCase):
    def test_expiry(self):
        with mock.patch("gateway.cache.time.monotonic", return_value=0.0) as clock:
            c = TTLCache()
            c.set("k", "v", ttl=10)
            self.assertEqual(c.get("k"), "v")
            clock.return_value = 10.0
            self.assertIsNone(c.get("k"))

    def test_missing_key(self):
        self.assertIsNone(TTLCache().get("nope"))


if __name__ == "__main__":
    unittest.main()
