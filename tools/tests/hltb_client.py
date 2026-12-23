"""HLTB client: honest User-Agent, and a clear error when HLTB sends non-JSON."""
import json
import unittest
from unittest import mock

import requests

import hltb
from constants import BOT_UA
from scraper_health import describe

CHALLENGE = """<!doctype html><html lang="en"><head>
<link href="/_fs-ch-1T1wmsGaOgGaSxcX/assets/styles.css" rel="stylesheet" />
<title>Client Challenge</title></head><body><noscript>
JavaScript is disabled in your browser.</noscript></body></html>"""

HOLLOW_KNIGHT = {
    "game_id": 26286, "game_name": "Hollow Knight", "game_alias": "",
    "profile_platform": "PC", "release_world": 2017,
    "comp_main": 97151, "comp_plus": 149902, "comp_100": 236390, "comp_all": 150700,
}


def reply(body, status=200, ctype="application/json; charset=utf-8"):
    r = requests.Response()
    r.status_code = status
    r.headers["Content-Type"] = ctype
    r._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    r.encoding = "utf-8"
    return r


class HltbClientTest(unittest.TestCase):
    def setUp(self):
        self.c = hltb.HltbClient()
        self.c._limiter.wait = lambda: None
        self.sent = []

    def patch(self, init, search=None):
        def get(url, headers=None, **_):
            self.sent.append(("init", headers))
            return init

        def post(url, data=None, headers=None, **_):
            self.sent.append(("search", headers))
            return search

        self.addCleanup(mock.patch.stopall)
        mock.patch.object(hltb.requests, "get", get).start()
        mock.patch.object(hltb.requests, "post", post).start()

    def test_user_agent_names_this_client(self):
        # Fastly challenges a script that claims to be a browser.
        ua = self.c._base_headers()["User-Agent"]
        self.assertNotIn("Mozilla", ua)
        self.assertIn("gamedex", ua)
        self.assertEqual(ua, BOT_UA)

    def test_init_and_search_send_the_same_user_agent(self):
        # The init token encodes the UA, so the search must reuse it.
        self.patch(reply({"token": "t"}), reply({"data": [HOLLOW_KNIGHT]}))
        got = self.c.match("Hollow Knight", "PC", 2017)
        self.assertEqual(got["name"], "Hollow Knight")
        self.assertEqual(got["main"], 26.99)
        (_, init_h), (_, search_h) = self.sent
        self.assertEqual(init_h["User-Agent"], BOT_UA)
        self.assertEqual(search_h["User-Agent"], BOT_UA)
        self.assertEqual(search_h["x-auth-token"], "t")

    def test_challenge_page_on_init_names_status_type_and_title(self):
        self.patch(reply(CHALLENGE, ctype="text/html; charset=utf-8"))
        with self.assertRaises(hltb.HltbUnexpectedResponse) as cm:
            self.c.match("Peak", "PC", 2025)
        msg = describe(cm.exception)
        self.assertTrue(msg.startswith("HltbUnexpectedResponse: HLTB init returned non-JSON"), msg)
        self.assertIn("HTTP 200 text/html", msg)
        self.assertIn("'Client Challenge'", msg)

    def test_non_json_search_shows_first_bytes(self):
        self.patch(reply({"token": "t"}), reply("upstream connect error", ctype="text/plain"))
        with self.assertRaises(hltb.HltbUnexpectedResponse) as cm:
            self.c.match("Peak", "PC", 2025)
        msg = str(cm.exception)
        self.assertIn("HLTB search returned non-JSON: HTTP 200 text/plain", msg)
        self.assertIn("'upstream connect error'", msg)


if __name__ == "__main__":
    unittest.main()
