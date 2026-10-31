import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from gateway.config import load_config


def write(servers):
    path = Path(tempfile.mkdtemp()) / "servers.yaml"
    path.write_text(yaml.safe_dump({"servers": servers}), encoding="utf-8")
    return path


class LoadConfigTests(unittest.TestCase):
    def test_stdio_defaults(self):
        (s,) = load_config(write([{"name": "notes", "command": "python"}]))
        self.assertEqual(s.transport, "stdio")
        self.assertEqual(s.args, [])
        self.assertEqual(s.cache, {})

    def test_http_upstream(self):
        (s,) = load_config(write([{"name": "r", "transport": "http", "url": "http://h/mcp"}]))
        self.assertEqual(s.url, "http://h/mcp")
        self.assertEqual(s.command, "")

    def test_stdio_needs_command(self):
        with self.assertRaises(ValueError):
            load_config(write([{"name": "x"}]))

    def test_http_needs_url(self):
        with self.assertRaises(ValueError):
            load_config(write([{"name": "x", "transport": "http"}]))

    def test_unknown_transport(self):
        with self.assertRaises(ValueError):
            load_config(write([{"name": "x", "transport": "ws", "url": "ws://h"}]))

    def test_duplicate_names(self):
        with self.assertRaises(ValueError):
            load_config(write([
                {"name": "x", "command": "a"},
                {"name": "x", "command": "b"},
            ]))

    def test_no_servers(self):
        with self.assertRaises(ValueError):
            load_config(write([]))

    def test_headers_expand_env(self):
        with mock.patch.dict(os.environ, {"REMOTE_TOKEN": "abc"}):
            (s,) = load_config(write([{
                "name": "r",
                "transport": "http",
                "url": "http://h/mcp",
                "headers": {"Authorization": "Bearer ${REMOTE_TOKEN}"},
            }]))
        self.assertEqual(s.headers["Authorization"], "Bearer abc")

    def test_unset_env_var(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                load_config(write([{
                    "name": "r",
                    "transport": "http",
                    "url": "http://h/mcp",
                    "headers": {"Authorization": "Bearer ${REMOTE_TOKEN}"},
                }]))

    def test_bad_timeout(self):
        with self.assertRaises(ValueError):
            load_config(write([{"name": "x", "command": "a", "timeout": 0}]))

    def test_cache_ttls(self):
        (s,) = load_config(write([{"name": "x", "command": "a", "cache": {"get_note": 30}}]))
        self.assertEqual(s.cache, {"get_note": 30.0})


if __name__ == "__main__":
    unittest.main()
