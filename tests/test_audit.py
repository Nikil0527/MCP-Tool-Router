import json
import os
import tempfile
import unittest

from gateway import audit


class AuditTests(unittest.TestCase):
    def tearDown(self):
        audit.setup()

    def test_entry_is_json(self):
        with self.assertLogs("gateway.audit") as logs:
            audit.record("reader", "get_note", True, 12.345)
        entry = json.loads(logs.records[0].getMessage())
        self.assertEqual(entry["caller"], "reader")
        self.assertEqual(entry["tool"], "get_note")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["ms"], 12.3)
        self.assertNotIn("reason", entry)

    def test_reason(self):
        with self.assertLogs("gateway.audit") as logs:
            audit.record("reader", "add_note", False, 0.0, "denied")
        self.assertEqual(json.loads(logs.records[0].getMessage())["reason"], "denied")

    def test_writes_to_file(self):
        path = os.path.join(tempfile.mkdtemp(), "audit.log")
        audit.setup(path)
        audit.record("a", "add", True, 1.0)
        audit.record("b", "add", False, 2.0)
        audit.setup()
        with open(path, encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]
        self.assertEqual([e["caller"] for e in lines], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
