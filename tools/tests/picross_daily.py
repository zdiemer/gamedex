#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/picross_daily.py

The daily Picross rules live in src/picross.py (#89): which games are in the pool, which
day's puzzle a request is about, and how a solve or a guess is judged. app.py only wires
them to the library and to the routes. These pin those rules without the network.
"""
import sys
import tempfile
import types
import unittest

# The pod running this locally may lack the image's deps; picross only needs them to fetch
# and threshold covers, which these tests never do.
for name in ("requests", "PIL"):
    try:
        __import__(name)
    except ImportError:
        mod = types.ModuleType(name)
        if name == "requests":
            mod.Session = object
        else:
            mod.Image = mod.ImageOps = types.SimpleNamespace(Image=object)
            sys.modules["PIL.Image"] = mod.Image
            sys.modules["PIL.ImageOps"] = mod.ImageOps
        sys.modules[name] = mod

import picross  # noqa: E402


def row(k, title, owned=False, completed=False):
    return {"_k": k, "title": title, "platform": "SNES", "releaseYear": 1994,
            "owned": owned, "completed": completed}


class CandidatesTest(unittest.TestCase):
    def test_owned_or_finished_with_a_cover(self):
        rows = [row("a", "Owned", owned=True), row("b", "Finished", completed=True),
                row("c", "Wishlist"), row("d", "No cover", owned=True)]
        light = {"a": {"cover": "co1"}, "b": {"cover": "co2"}, "c": {"cover": "co3"}, "d": {}}
        self.assertEqual(picross.candidates(rows, light), [
            {"key": "a", "title": "Owned", "platform": "SNES", "year": 1994, "cover": "co1"},
            {"key": "b", "title": "Finished", "platform": "SNES", "year": 1994, "cover": "co2"},
        ])

    def test_unenriched_rows_are_skipped(self):
        self.assertEqual(picross.candidates([row("x", "X", owned=True)], {}), [])


class RoundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = picross.Picross(self.tmp.name)
        self.built = []
        self.p.daily = lambda date, candidates: self.built.append(date) or {"date": date}
        self.p.cached = lambda date: {"date": date, "cached": True}

    def tearDown(self):
        self.tmp.cleanup()

    def test_past_date_is_read_from_cache_never_built(self):
        self.assertEqual(self.p.round_for("2026-12-22", "2026-12-23", list),
                         {"date": "2026-12-22", "cached": True})
        self.assertEqual(self.built, [])

    def test_today_future_missing_and_malformed_fall_back_to_today(self):
        for date in ("2026-12-23", "2026-12-24", None, "", "yesterday", "2026-12-2"):
            self.assertEqual(self.p.round_for(date, "2026-12-23", list), {"date": "2026-12-23"})
        self.assertEqual(self.built, ["2026-12-23"] * 6)


class JudgingTest(unittest.TestCase):
    PUZ = {"grid": [[1, 0], [0, 1]], "game": {"title": "Chrono Trigger: The Game!"}}

    def test_solve_must_match_the_grid(self):
        self.assertTrue(picross.Picross.solved(self.PUZ, [[1, 0], [0, 1]]))
        self.assertFalse(picross.Picross.solved(self.PUZ, [[1, 0], [0, 0]]))

    def test_guess_ignores_case_and_punctuation(self):
        self.assertTrue(picross.Picross.guessed(self.PUZ, "chrono trigger the game"))
        self.assertFalse(picross.Picross.guessed(self.PUZ, "Chrono Cross"))


if __name__ == "__main__":
    unittest.main()
