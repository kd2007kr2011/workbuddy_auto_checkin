import unittest

from telegram.commands import resolve_command
from telegram.security import is_authorized, parse_allowed_ids
from telegram.webhook import parse_update


class CommandTests(unittest.TestCase):
    def test_bot_suffix_and_mapping(self):
        self.assertEqual(resolve_command("/run@my_bot extra")["task"], "full")
        self.assertEqual(resolve_command("/status")["task"], "status")

    def test_allow_list(self):
        ids = parse_allowed_ids("12, 34")
        self.assertTrue(is_authorized(12, 99, ids))
        self.assertFalse(is_authorized(13, 99, ids))

    def test_update_rejects_unknown_user(self):
        update = {"message": {"from": {"id": 1}, "chat": {"id": 2}, "text": "/run"}}
        self.assertFalse(parse_update(update, "3")["authorized"])


if __name__ == "__main__":
    unittest.main()
