import unittest
from unittest.mock import patch

import wb_auto


class ReadOnlyTests(unittest.TestCase):
    @patch("wb_auto.post")
    def test_status_only_calls_status_endpoint(self, post):
        post.return_value = (200, {"code": 0, "data": {"today_checked_in": False}})
        ok, result = wb_auto.query_checkin({}, "https://example.test")
        self.assertTrue(ok)
        self.assertEqual(result["result"], "NOT_CHECKED")
        self.assertEqual(post.call_count, 1)
        self.assertTrue(post.call_args.args[0].endswith("checkin-activity-status"))

    @patch("wb_auto.get")
    def test_travel_only_reads_status(self, get):
        get.return_value = (200, {"code": 0, "data": {"state": "idle"}})
        result = wb_auto.query_buddy({}, "https://example.test")
        self.assertEqual(result["result"], "IDLE")
        self.assertEqual(get.call_count, 1)
        self.assertTrue(get.call_args.args[0].endswith("travel/status"))


if __name__ == "__main__":
    unittest.main()
