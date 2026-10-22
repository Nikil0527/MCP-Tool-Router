import os
import unittest
from unittest import mock

from gateway.auth import StaticTokenVerifier, load_tokens


class LoadTokensTests(unittest.TestCase):
    def test_named_and_bare(self):
        with mock.patch.dict(os.environ, {"GATEWAY_TOKENS": "backend:abc, xyz"}):
            tokens = load_tokens()
        self.assertEqual(tokens["abc"], "backend")
        self.assertTrue(tokens["xyz"].startswith("client-"))

    def test_unset_fails_closed(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_tokens()


class VerifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_valid_token(self):
        v = StaticTokenVerifier({"abc": "backend"})
        token = await v.verify_token("abc")
        self.assertEqual(token.client_id, "backend")

    async def test_invalid_token(self):
        v = StaticTokenVerifier({"abc": "backend"})
        self.assertIsNone(await v.verify_token("nope"))

    def test_needs_tokens(self):
        with self.assertRaises(ValueError):
            StaticTokenVerifier({})


if __name__ == "__main__":
    unittest.main()
