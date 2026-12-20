"""Offline tests for the two X reads, independent of the LangGraph runtime."""
import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


def load(**env):
    with patch.dict(os.environ, env, clear=True):
        return runpy.run_path(str(Path(__file__).with_name("fetcher.py")))


class TwitterReads(unittest.TestCase):
    def test_batch_does_not_pay_again_for_a_repeated_cursor(self):
        fetch = load(X_READ_ORIGIN="https://read.example/", X_READ_KEY="fresh",
                     TWITTERAPI_IO_KEY="legacy")
        session = Mock()
        response = session.get.return_value
        response.status_code = 200
        response.json.side_effect = [
            {"tweets": [{"id": n}], "has_next_page": True, "next_cursor": "a+/="}
            for n in ("1", "2")
        ]
        with patch("time.sleep"):
            rows = fetch["_search_batch"](["alice"], 123, session)
        self.assertEqual(rows, [{"id": "1"}, {"id": "2"}])
        self.assertEqual(session.get.call_count, 2)
        args, kwargs = session.get.call_args
        self.assertEqual(args[0], "https://read.example/twitter/tweet/advanced_search")
        self.assertEqual(kwargs["headers"]["X-API-Key"], "fresh")
        self.assertEqual(kwargs["params"]["cursor"], "a+/=")
        self.assertFalse(kwargs["allow_redirects"])

    @patch("requests.Session")
    def test_single_account_uses_the_same_origin(self, factory):
        fetch = load(X_READ_ORIGIN="https://read.example", X_READ_KEY="fresh")
        get = factory.return_value.get
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"data": {"tweets": [{"id": "1"}]}}
        self.assertEqual(fetch["_fetch_raw_tweets"]("alice"), [{"id": "1"}])
        args, kwargs = get.call_args
        self.assertEqual(args[0], "https://read.example/twitter/user/last_tweets")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["headers"]["X-API-Key"], "fresh")

    def test_no_cross_host_key_fallback(self):
        for origin, key in [("https://read.example", ""), ("", "fresh"),
                            ("http://read.example", "fresh")]:
            fetch = load(X_READ_ORIGIN=origin, X_READ_KEY=key, TWITTERAPI_IO_KEY="legacy")
            session = Mock()
            self.assertEqual(fetch["_search_batch"](["alice"], 123, session), [])
            session.get.assert_not_called()

    def test_legacy_410_is_terminal(self):
        fetch = load(TWITTERAPI_IO_KEY="legacy")
        session = Mock()
        session.get.return_value.status_code = 410
        self.assertEqual(fetch["_search_batch"](["alice"], 123, session), [])
        session.get.assert_called_once()
        self.assertEqual(session.get.call_args.args[0],
                         "https://api.twitterapi.io/twitter/tweet/advanced_search")


if __name__ == "__main__":
    unittest.main()
