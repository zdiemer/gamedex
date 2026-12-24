#!/usr/bin/env python3
"""Run with the app dependencies: PYTHONPATH=src python tools/tests/cache_memory.py."""
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from enrich import Enricher


class LightCacheTest(unittest.TestCase):
    def setUp(self):
        self.e = Enricher(None, ":memory:", secondary={"hltb": None})
        self.e._db.executemany(
            "INSERT INTO enrichment(match_key,status,data) VALUES(?,'matched',?)",
            [(f"game-{i:04}", json.dumps({"cover": f"cover-{i}"})) for i in range(600)],
        )
        self.e._db.execute(
            "INSERT INTO hltb(match_key,status,data) VALUES('game-0000','matched',?)",
            (json.dumps({"main": 12}),),
        )
        self.e._db.commit()

    def tearDown(self):
        self.e._db.close()

    def test_concurrent_misses_build_once_across_pages(self):
        barrier = threading.Barrier(12)
        def read(_):
            barrier.wait()
            return self.e.get_all_light()
        with patch("enrich.json.loads", wraps=json.loads) as loads:
            with ThreadPoolExecutor(max_workers=12) as pool:
                results = list(pool.map(read, range(12)))
        self.assertEqual(loads.call_count, 601)
        self.assertTrue(all(r is results[0] for r in results))
        self.assertEqual(len(results[0]), 600)
        self.assertEqual(results[0]["game-0000"]["hltbMain"], 12)
        self.assertEqual(results[0]["game-0599"]["cover"], "cover-599")

    def test_refresh_and_failure_preserve_previous_snapshot(self):
        old = self.e.get_all_light()
        self.e._db.execute("UPDATE enrichment SET data=? WHERE match_key='game-0000'",
                           (json.dumps({"cover": "new-cover"}),))
        self.e._db.commit()
        self.e._all_light_ts = 0
        # Stale: served at once, rebuilt behind the request.
        self.assertIs(self.e.get_all_light(), old)
        self.e._light_thread.join(5)
        new = self.e.get_all_light()
        self.assertEqual(old["game-0000"]["cover"], "cover-0")
        self.assertEqual(new["game-0000"]["cover"], "new-cover")
        self.e._db.execute("UPDATE enrichment SET data='invalid' WHERE match_key='game-0000'")
        self.e._db.commit()
        self.e._all_light_ts = 0
        with self.assertLogs("gamedex.enrich", "ERROR"):
            self.assertIs(self.e.get_all_light(), new)
            self.e._light_thread.join(5)
        self.assertIs(self.e._all_light_cache, new)
        self.assertTrue(self.e._all_light_lock.acquire(blocking=False))
        self.e._all_light_lock.release()
        # …and a failed rebuild waits out a TTL rather than retrying on every request.
        before = self.e._light_thread
        self.e.get_all_light()
        self.assertIs(self.e._light_thread, before)

    def test_stale_read_never_waits_for_a_rebuild(self):
        old = self.e.get_all_light()
        self.e._db.execute("UPDATE enrichment SET data=? WHERE match_key='game-0001'",
                           (json.dumps({"cover": "x"}),))
        self.e._db.commit()
        self.e._all_light_ts = 0
        with self.e._all_light_lock:                # a rebuild already running elsewhere
            with patch.object(self.e, "_build_all_light",
                              side_effect=AssertionError("rebuilt inline")):
                self.assertIs(self.e.get_all_light(), old)


class CoverProjectionTest(unittest.TestCase):
    def test_matches_full_map_without_building_it(self):
        sources = ("arcadedb", "vndb", "vgchartz", "thumby", "gametdb", "hltb")
        e = Enricher(None, ":memory:", secondary=dict.fromkeys(sources))
        self.addCleanup(e._db.close)
        records = {
            "enrichment": [{"cover": "igdb", "coverUrl": "fallback"}, {}, {"cover": None}],
            "arcadedb": [{"cabinet": "cab", "flyer": "fly"}, {"cabinet": "", "flyer": "fly"}, {"titleScreen": "screen"}],
            "vndb": [{"cover": "vn"}, {}, {"cover": "secondary-only"}],
            "vgchartz": [{"boxart": "vgc"}],
            "thumby": [{"cover": "thumb"}],
            "gametdb": [{"cover": "gtdb"}],
            "hltb": [{"main": 100}],
        }
        for table, rows in records.items():
            for i, row in enumerate(rows):
                e._db.execute(f"INSERT INTO {table}(match_key,status,data) VALUES(?,'matched',?)",
                              (f"game-{i}", json.dumps(row)))
        e._db.execute("INSERT INTO enrichment(match_key,status,data) VALUES('unmatched','no_match',NULL)")
        full = e.get_all_light()
        expected = {k: {f: d[f] for f in e._COVER_LIGHT if d.get(f)} for k, d in full.items()}
        expected = {k: d for k, d in expected.items() if d}
        # A full-map rebuild in another request must not block artwork.
        with e._all_light_lock, patch.object(e, "get_all_light", side_effect=AssertionError("full map requested")):
            self.assertEqual(e.get_all_covers(), expected)
        e._db.execute("UPDATE enrichment SET data=? WHERE match_key='game-0'",
                      (json.dumps({"cover": "edited"}),))
        self.assertEqual(e.get_all_covers()["game-0"]["cover"], "edited")
        self.assertEqual(full["game-0"]["cover"], "igdb")


if __name__ == "__main__":
    unittest.main()
