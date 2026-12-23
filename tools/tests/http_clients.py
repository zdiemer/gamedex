#!/usr/bin/env python3
"""Shared HTTP conventions for the source and platform clients.

PYTHONPATH=src python tools/tests/http_clients.py (app dependencies; CI runs it in
the image).

  * every client imports, and the seven platform-account clients subclass
    user_client.BaseUserClient without losing the engine-probed attributes they
    deliberately leave out;
  * the User-Agent strings come from constants (BOT_UA / BROWSER_UA); only
    nintendo_user keeps its own app UA;
  * every outgoing HTTP call carries a timeout.
"""
import ast
import importlib
import pathlib
import time
import unittest
from unittest import mock

import constants
import user_client
from user_client import BaseUserClient, DOWNLOAD_TIMEOUT

SRC = pathlib.Path(user_client.__file__).resolve().parent

BOT = ["assetcache", "gametdb", "hltb", "keitai", "manuals", "og", "pcgamingwiki", "rhdi",
       "romhackplaza", "shelf", "speedrun", "wikidata"]
BROWSER = ["arcadedb", "fallback", "gameye", "guides", "khinsider", "metacritic",
           "steam_user", "steamx", "vgchartz"]
PLATFORM = {"steam_user": "SteamUserClient", "psn_user": "PsnUserClient",
            "xbox_user": "XboxUserClient", "epic_user": "EpicUserClient",
            "gog_user": "GogUserClient", "itch_user": "ItchUserClient",
            "nintendo_user": "NintendoUserClient"}
# A module-level _UA is allowed only where it is the platform app's own protocol UA.
OWN_UA = {"nintendo_user"}

HTTP_MODULES = {"requests", "crequests", "curl_requests", "browser_requests"}
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "request"}
# Session objects the clients keep; a .get on one of these is a request, not a dict lookup.
SESSIONS = {"self._s", "self._session", "sess", "session"}


def sources():
    for p in sorted(SRC.glob("*.py")):
        yield p.stem, p.read_text(), ast.parse(p.read_text())


class ImportTest(unittest.TestCase):
    def test_every_client_imports(self):
        for name in sorted(set(BOT + BROWSER) | set(PLATFORM) | {"user_client", "romm",
                                                                 "poller", "ntfy", "igdb"}):
            with self.subTest(module=name):
                importlib.import_module(name)


class SharedConstantsTest(unittest.TestCase):
    def test_clients_use_the_shared_user_agents(self):
        for name in BOT:
            with self.subTest(module=name):
                self.assertIs(importlib.import_module(name).BOT_UA, constants.BOT_UA)
        for name in BROWSER:
            with self.subTest(module=name):
                self.assertIs(importlib.import_module(name).BROWSER_UA, constants.BROWSER_UA)

    def test_the_two_families_stay_distinct(self):
        self.assertNotIn("Mozilla", constants.BOT_UA)
        self.assertIn("gamedex", constants.BOT_UA)
        self.assertTrue(constants.BROWSER_UA.startswith("Mozilla/5.0"))

    def test_no_module_defines_its_own_user_agent(self):
        for name, _, tree in sources():
            if name == "constants":
                continue
            with self.subTest(module=name):
                own = [n.lineno for n in tree.body if isinstance(n, ast.Assign)
                       and any(getattr(t, "id", None) == "_UA" for t in n.targets)]
                if name in OWN_UA:
                    self.assertTrue(own, "documented exception no longer defines _UA")
                else:
                    self.assertFalse(own, f"module-level _UA at line(s) {own}")
                literals = [n.lineno for n in ast.walk(tree)
                            if isinstance(n, ast.Constant) and isinstance(n.value, str)
                            and (n.value.startswith("Mozilla/5.0")
                                 or n.value.startswith("gamedex/1.0"))]
                self.assertFalse(literals, f"inline User-Agent string at line(s) {literals}")

    def test_every_http_call_has_a_timeout(self):
        for name, _, tree in sources():
            for n in ast.walk(tree):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
                    continue
                base = ast.unparse(n.func.value)
                is_http = ((base in HTTP_MODULES and n.func.attr in HTTP_METHODS)
                           or (base in SESSIONS and n.func.attr in HTTP_METHODS)
                           or (base == "urllib.request" and n.func.attr == "urlopen"))
                if not is_http:
                    continue
                with self.subTest(call=f"{name}.py:{n.lineno}"):
                    self.assertIn("timeout", {k.arg for k in n.keywords},
                                  f"{base}.{n.func.attr} without timeout=")


class BaseUserClientTest(unittest.TestCase):
    def clients(self):
        for mod, cls in PLATFORM.items():
            yield mod, getattr(importlib.import_module(mod), cls)()

    def test_platform_clients_subclass_the_base(self):
        for mod, client in self.clients():
            with self.subTest(client=mod):
                self.assertIsInstance(client, BaseUserClient)
                self.assertTrue(client.name)
                for stage in ("validate", "fetch_library", "fetch_achievements",
                              "fetch_screenshots", "fetch_wishlist", "fetch_reviews",
                              "download"):
                    self.assertTrue(callable(getattr(client, stage)), stage)

    def test_engine_defaults_still_apply_where_a_client_sets_none(self):
        # platform_sync reads these with getattr()/hasattr() and its own defaults,
        # so the base must not supply them.
        for attr in ("ach_per_sync", "hot_drain", "account_name"):
            self.assertFalse(hasattr(BaseUserClient, attr), attr)
        steam = importlib.import_module("steam_user").SteamUserClient()
        psn = importlib.import_module("psn_user").PsnUserClient()
        for client in (steam, psn):
            self.assertFalse(hasattr(client, "ach_per_sync"))
            self.assertFalse(hasattr(client, "hot_drain"))
        self.assertFalse(hasattr(steam, "account_name"))
        xbox = importlib.import_module("xbox_user").XboxUserClient()
        self.assertEqual((xbox.ach_per_sync, xbox.hot_drain), (50, True))

    def test_default_stages_are_empty(self):
        itch = importlib.import_module("itch_user").ItchUserClient()
        self.assertIsNone(itch.fetch_achievements({}, "1"))
        self.assertEqual(itch.fetch_screenshots({}, "c"), ([], "c"))
        self.assertEqual(itch.fetch_wishlist({}), [])
        self.assertEqual(itch.fetch_reviews({}), [])

    def test_download_user_agents(self):
        nintendo = importlib.import_module("nintendo_user")
        expected = {"steam_user": constants.BROWSER_UA, "nintendo_user": nintendo._UA}
        for mod, client in self.clients():
            client._limiter = mock.Mock()
            reply = mock.Mock(content=b"img")
            with self.subTest(client=mod), \
                    mock.patch.object(user_client.requests, "get", return_value=reply) as get:
                self.assertEqual(client.download("https://cdn.example/x.jpg"), b"img")
                args, kw = get.call_args
                self.assertEqual(args, ("https://cdn.example/x.jpg",))
                self.assertEqual(kw["timeout"], DOWNLOAD_TIMEOUT)
                ua = expected.get(mod)
                self.assertEqual(kw["headers"], {"User-Agent": ua} if ua else None)
                client._limiter.wait.assert_called_once_with()

    def test_request_json_checks_before_raising(self):
        xbox = importlib.import_module("xbox_user").XboxUserClient()
        xbox._limiter = mock.Mock()
        throttled = mock.Mock(status_code=429)
        with mock.patch.object(user_client.requests, "request", return_value=throttled) as req:
            with self.assertRaisesRegex(RuntimeError, "rate limit"):
                xbox._get({"apiKey": "k"}, "/api/v2/account")
        self.assertEqual(req.call_args.kwargs["timeout"], constants.HTTP_TIMEOUT)
        self.assertEqual(req.call_args.kwargs["headers"]["x-authorization"], "k")
        throttled.raise_for_status.assert_not_called()

        ok = mock.Mock(status_code=200)
        ok.json.return_value = {"content": {"x": 1}, "code": 200}
        with mock.patch.object(user_client.requests, "request", return_value=ok):
            self.assertEqual(xbox._get({"apiKey": "k"}, "/api/v2/account"), {"x": 1})

    def test_token_cache(self):
        now = time.time()
        live = {"accessToken": "a", "accessExpires": now + 600}
        self.assertEqual(BaseUserClient._cached_token(live), "a")
        self.assertIsNone(BaseUserClient._cached_token({"accessToken": "a",
                                                        "accessExpires": now + 30}))
        self.assertIsNone(BaseUserClient._cached_token({}))
        moon = {"_moonToken": "m", "_moonExp": now + 600}
        self.assertEqual(BaseUserClient._cached_token(moon, "_moonToken", "_moonExp"), "m")

        creds = {"refreshToken": "old"}
        BaseUserClient._store_token(creds, {"access_token": "new", "expires_in": 100})
        self.assertEqual((creds["accessToken"], creds["refreshToken"]), ("new", "old"))
        self.assertAlmostEqual(creds["accessExpires"], time.time() + 100, delta=5)
        BaseUserClient._store_token(creds, {"access_token": "n2", "refresh_token": "r2"})
        self.assertEqual(creds["refreshToken"], "r2")
        self.assertAlmostEqual(creds["accessExpires"], time.time() + 3600, delta=5)


if __name__ == "__main__":
    unittest.main()
