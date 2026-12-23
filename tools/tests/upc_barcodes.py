#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/upc_barcodes.py

"Do I own this?" by barcode (#57, src/upc.py). Pins:

- which codes are barcodes (check digit, EAN-13 folded onto UPC-A);
- how a retail title becomes a game's name and platform;
- the matcher's caution: a confident answer needs the same platform, a close title and
  no close rival, and a sequel is never "the same game with extra words";
- UPCitemdb answers cached for good, "unknown" cached for 30 days, and refusals (too
  fast, quota) never cached, with no calls while they last;
- taught barcodes answer without a lookup, can be forgotten, and only count while the
  game is still in the library.
"""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import upc

LIB = {
    "games": {"rows": [
        {"_k": "supermario64|nintendo 64|1996", "title": "Super Mario 64", "platform": "Nintendo 64", "owned": True},
        {"_k": "drmario64|nintendo 64|2001", "title": "Dr. Mario 64", "platform": "Nintendo 64", "owned": True},
        {"_k": "halo|xbox|2001", "title": "Halo: Combat Evolved", "platform": "Xbox", "owned": True},
        {"_k": "halo2|pc|2007", "title": "Halo 2", "platform": "PC", "owned": True},
        {"_k": "pokemonred|game boy|1998", "title": "Pokémon Red", "platform": "Game Boy", "owned": True},
        {"_k": "okami|playstation 2|2006", "title": "Okami", "platform": "PlayStation 2", "owned": False},
        {"_k": "okamihd|playstation 4|2017", "title": "Okami HD", "platform": "PlayStation 4", "owned": True},
        {"_k": "zeldabotw|nintendo switch|2017", "title": "The Legend of Zelda: Breath of the Wild",
         "platform": "Nintendo Switch", "owned": True},
        {"_k": "zeldabotw|nintendo wii u|2017", "title": "The Legend of Zelda: Breath of the Wild",
         "platform": "Nintendo Wii U", "owned": True},
    ]},
    "onOrder": {"rows": [
        {"_k": "kirby|nintendo switch 2|2026", "title": "Kirby Air Riders", "platform": "Nintendo Switch 2"},
    ]},
}


class CodeTest(unittest.TestCase):
    def test_check_digits(self):
        self.assertEqual(upc.normalize_code("045496870010"), "045496870010")
        self.assertEqual(upc.normalize_code("0045496870010"), "045496870010")   # the EAN-13 spelling
        self.assertEqual(upc.normalize_code(" 0 45496 87001 0 "), "045496870010")
        self.assertEqual(upc.normalize_code("4006381333931"), "4006381333931")  # a real EAN-13
        self.assertEqual(upc.normalize_code("96385074"), "96385074")            # a real EAN-8
        for bad in ("045496870011", "12345", "", None, "abc", "0454968700100"):
            self.assertIsNone(upc.normalize_code(bad), bad)


class TitleTest(unittest.TestCase):
    def test_clean(self):
        cases = {
            "Super Mario 64 - Nintendo 64": ("Super Mario 64", "Nintendo 64"),
            "Pokemon Red Version For Nintendo Game Boy Cleaned & Battery Replica": ("Pokemon Red Version", "Game Boy"),
            "Halo 3: ODST (Xbox 360)": ("Halo 3: ODST", "Xbox 360"),
            "Halo 3: ODST [Xbox 360] (Renewed)": ("Halo 3: ODST", "Xbox 360"),
            "Nintendo Switch Super Mario Odyssey": ("Super Mario Odyssey", "Nintendo Switch"),
            "(PS2) Okami": ("Okami", "PlayStation 2"),
            "Okami HD - PlayStation 4 Brand New Factory Sealed": ("Okami HD", "PlayStation 4"),
            "New Super Mario Bros. Wii": ("New Super Mario Bros.", "Nintendo Wii"),
            "Mystery Game": ("Mystery Game", None),
        }
        for raw, want in cases.items():
            self.assertEqual(upc.clean_title(raw), want, raw)

    def test_longest_platform_wins(self):
        self.assertEqual(upc.find_platform("Golden Sun - Game Boy Advance")[0], "Game Boy Advance")
        self.assertEqual(upc.find_platform("Kirby Air Riders - Nintendo Switch 2")[0], "Nintendo Switch 2")
        self.assertEqual(upc.find_platform("Halo 3 Xbox 360")[0], "Xbox 360")


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.lib = upc.Library(LIB)

    def match(self, raw):
        return self.lib.match(*upc.clean_title(raw))

    def test_confident(self):
        for raw, k in (("Super Mario 64 - Nintendo 64", "supermario64|nintendo 64|1996"),
                       ("(PS2) Okami", "okami|playstation 2|2006"),
                       ("The Legend of Zelda: Breath of the Wild - Nintendo Switch", "zeldabotw|nintendo switch|2017"),
                       ("Kirby Air Riders - Nintendo Switch 2", "kirby|nintendo switch 2|2026")):
            cands, best = self.match(raw)
            self.assertEqual(best, k, raw)
            self.assertEqual(cands[0]["k"], k)

    def test_other_platform_is_not_this_box(self):
        cands, best = self.match("Halo 2 - Xbox")
        self.assertIsNone(best)                                  # you own it on PC, not on Xbox
        self.assertEqual(cands[0]["k"], "halo2|pc|2007")
        self.assertFalse(cands[0]["samePlatform"])

    def test_a_sequel_is_not_the_original(self):
        cands, best = self.match("Halo 2 Xbox")
        self.assertNotEqual(best, "halo|xbox|2001")
        self.assertNotIn("halo|xbox|2001", [c["k"] for c in cands if c["score"] >= 0.9])
        self.assertEqual(upc._score("halo2", "halo"), upc._score("halo2", "halo"))   # deterministic
        self.assertLess(upc._score("halo2", "halo"), 0.9)
        self.assertLess(upc._score("okamihd", "okami"), 0.9)

    def test_noisy_titles_are_offered_not_claimed(self):
        cands, best = self.match("Pokemon Red Version For Nintendo Game Boy Cleaned & Battery Replica")
        self.assertIsNone(best)
        self.assertEqual(cands[0]["k"], "pokemonred|game boy|1998")

    def test_no_platform_needs_an_exact_title(self):
        self.assertEqual(self.lib.match("Super Mario 64", None)[1], "supermario64|nintendo 64|1996")
        self.assertIsNone(self.lib.match("Super Mario 6", None)[1])
        # Two copies with the same title and no platform to choose between: not sure.
        self.assertIsNone(self.lib.match("The Legend of Zelda: Breath of the Wild", None)[1])

    def test_nothing_close(self):
        self.assertEqual(self.match("Completely Unrelated Thing - PlayStation 5"), ([], None))


class FakeResp:
    def __init__(self, body, status=200, headers=None):
        self._body, self.status_code, self.headers = body, status, headers or {}

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    def __init__(self, *resps):
        self.resps, self.calls = list(resps), []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append(params["upc"])
        r = self.resps.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


OK = {"code": "OK", "total": 1, "items": [{"title": "Super Mario 64 - Nintendo 64", "brand": "Nintendo"}]}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "upc.sqlite"
        self.t = [1_000_000.0]

    def tearDown(self):
        self.tmp.cleanup()

    def store(self, *resps):
        s = FakeSession(*resps)
        return upc.Barcodes(self.path, session=s, now=lambda: self.t[0]), s

    def test_a_found_product_is_asked_once_ever(self):
        b, s = self.store(FakeResp(OK))
        self.assertEqual(b.product("045496870010"), ("ok", {"title": "Super Mario 64 - Nintendo 64", "brand": "Nintendo"}))
        self.t[0] += 10 * 365 * 86400
        self.assertEqual(b.product("045496870010")[0], "ok")
        self.assertEqual(s.calls, ["045496870010"])
        b2, s2 = self.store()                                    # and across restarts
        self.assertEqual(b2.product("045496870010")[0], "ok")
        self.assertEqual(s2.calls, [])

    def test_unknown_is_rechecked_after_a_month(self):
        b, s = self.store(FakeResp({"code": "OK", "total": 0, "items": []}), FakeResp(OK))
        self.assertEqual(b.product("045496870010"), ("unknown", None))
        self.t[0] += 29 * 86400
        self.assertEqual(b.product("045496870010"), ("unknown", None))
        self.t[0] += 2 * 86400
        self.assertEqual(b.product("045496870010")[0], "ok")
        self.assertEqual(len(s.calls), 2)

    def test_invalid_upc_is_unknown(self):
        b, _ = self.store(FakeResp({"code": "INVALID_UPC"}, 400))
        self.assertEqual(b.product("045496870010"), ("unknown", None))

    def test_too_fast_waits_a_minute_and_is_not_cached(self):
        b, s = self.store(FakeResp({"code": "TOO_FAST"}, 429), FakeResp(OK))
        self.assertEqual(b.product("045496870010"), ("busy", None))
        self.assertEqual(b.product("045496590420"), ("busy", None))   # no call while blocked
        self.assertEqual(len(s.calls), 1)
        self.t[0] += 61
        self.assertEqual(b.product("045496870010")[0], "ok")

    def test_quota_waits_for_the_reset(self):
        reset = self.t[0] + 5 * 3600
        b, s = self.store(FakeResp({"code": "EXCEED_LIMIT"}, 429, {"X-RateLimit-Reset": str(reset)}), FakeResp(OK))
        self.assertEqual(b.product("045496870010"), ("quota", None))
        self.t[0] += 3600
        self.assertEqual(b.product("045496870010"), ("quota", None))
        self.assertEqual(len(s.calls), 1)
        self.t[0] = reset + 1
        self.assertEqual(b.product("045496870010")[0], "ok")

    def test_unreachable_is_an_error_and_not_cached(self):
        b, s = self.store(OSError("down"), FakeResp(ValueError("not json")), FakeResp(OK))
        self.assertEqual(b.product("045496870010"), ("error", None))
        self.assertEqual(b.product("045496870010"), ("error", None))
        self.assertEqual(b.product("045496870010")[0], "ok")

    def test_answer(self):
        lib = upc.Library(LIB)
        b, s = self.store(FakeResp(OK))
        a = upc.answer("045496870010", b, lib)
        self.assertEqual((a["status"], a["best"], a["learned"], a["query"], a["platform"]),
                         ("ok", "supermario64|nintendo 64|1996", None, "Super Mario 64", "Nintendo 64"))

    def test_taught_barcodes(self):
        lib = upc.Library(LIB)
        b, s = self.store(FakeResp({"code": "OK", "total": 1, "items": [
            {"title": "Pokemon Red Version For Nintendo Game Boy Cleaned & Battery Replica"}]}))
        a = upc.answer("045496730734", b, lib)
        self.assertIsNone(a["best"])
        b.learn("045496730734", "pokemonred|game boy|1998")
        a = upc.answer("045496730734", b, lib)
        self.assertEqual((a["best"], a["learned"]), ("pokemonred|game boy|1998", "pokemonred|game boy|1998"))
        self.assertEqual(len(s.calls), 1)                         # the product came from the cache
        # A taught barcode with nothing cached still answers, without a lookup.
        b.learn("012345678905", "okami|playstation 2|2006")
        a = upc.answer("012345678905", b, lib)
        self.assertEqual((a["best"], a["status"], a["product"]), ("okami|playstation 2|2006", "ok", None))
        self.assertEqual(len(s.calls), 1)
        # A game that left the library no longer answers for its barcode.
        gone = upc.Library({"games": {"rows": LIB["games"]["rows"][:3]}})
        s.resps.append(FakeResp(OK))
        self.assertIsNone(upc.answer("012345678905", b, gone)["learned"])
        # Forgetting.
        b.learn("045496730734", None)
        self.assertIsNone(upc.answer("045496730734", b, lib)["learned"])

    def test_schema(self):
        self.store()
        tables = {r[0] for r in sqlite3.connect(self.path).execute("SELECT name FROM sqlite_master")}
        self.assertLessEqual({"lookups", "learned"}, tables)


if __name__ == "__main__":
    unittest.main()
