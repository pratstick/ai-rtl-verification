"""Replay cache: keeps the best real run per design and never upgrades a fail."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import demo_cache

RTL = "module m(input a, output y);\n  assign y = a;\nendmodule\n"


class DemoCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(demo_cache, "CACHE_DIR", Path(self.tmp.name))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_pass_replaces_fail_but_not_the_reverse(self):
        self.assertTrue(demo_cache.save(RTL, {"module_name": "m", "success": False}, "q:1.5b"))
        self.assertTrue(demo_cache.save(RTL, {"module_name": "m", "success": True}, "q:1.5b"))
        self.assertFalse(demo_cache.save(RTL, {"module_name": "m", "success": False}, "q:3b"))
        hit = demo_cache.load(RTL)
        self.assertTrue(hit["success"])
        self.assertEqual(hit["cached_model"], "q:1.5b")
        self.assertNotIn("cached", hit)

    def test_key_ignores_line_endings_and_trailing_space(self):
        self.assertEqual(demo_cache.rtl_key(RTL), demo_cache.rtl_key(RTL.replace("\n", "  \r\n")))

    def test_summary(self):
        demo_cache.save(RTL, {"module_name": "m", "success": True}, "q")
        self.assertEqual(demo_cache.summary()["m"]["success"], True)


if __name__ == "__main__":
    unittest.main()
