"""Offline tests for bot.py (no network: requests is mocked).
Run:  python -m unittest discover -s tests   (or: python tests/test_bot.py)"""

import contextlib
import io
import os
import sys
import unittest
from unittest import mock

FAKE_TOKEN = "123456:FAKE-SECRET-TOKEN"
os.environ["TELEGRAM_BOT_TOKEN"] = FAKE_TOKEN   # set before import; load_env() uses setdefault
os.environ.setdefault("ALLOWED_USER_IDS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402
import requests  # noqa: E402


class TokenNotLogged(unittest.TestCase):
    def test_failed_request_does_not_print_or_return_token(self):
        # the same text requests raises when api.telegram.org is unreachable
        err = requests.exceptions.ConnectionError(
            f"HTTPSConnectionPool(host='api.telegram.org', port=443): Max retries exceeded "
            f"with url: /bot{FAKE_TOKEN}/getUpdates (Caused by NameResolutionError(...))")
        out = io.StringIO()
        with mock.patch.object(bot, "TOKEN", FAKE_TOKEN), \
                mock.patch.object(bot.requests, "post", side_effect=err), \
                contextlib.redirect_stdout(out):
            res = bot.tg("getUpdates", timeout=50)
        self.assertFalse(res["ok"])
        self.assertNotIn(FAKE_TOKEN, out.getvalue())
        self.assertNotIn(FAKE_TOKEN, res["error"])
        self.assertIn("getUpdates", out.getvalue())   # still useful for debugging


if __name__ == "__main__":
    unittest.main()
