import unittest

from wb_auto import load_extra_accounts


class AccountConfigTests(unittest.TestCase):
    def test_parses_named_accounts(self):
        self.assertEqual(load_extra_accounts('{"朋友": "token-1"}'), {"朋友": "token-1"})

    def test_empty_config_is_allowed(self):
        self.assertEqual(load_extra_accounts(""), {})

    def test_rejects_non_object(self):
        with self.assertRaises(ValueError):
            load_extra_accounts('["token"]')

    def test_rejects_empty_token(self):
        with self.assertRaises(ValueError):
            load_extra_accounts('{"朋友": ""}')


if __name__ == "__main__":
    unittest.main()
