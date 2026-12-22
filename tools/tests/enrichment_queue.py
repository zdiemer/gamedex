"""Bounded queue scheduling and database lock ownership regressions."""
import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from enrich import Enricher


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.e = Enricher(None, ':memory:', secondary={'hltb': None})
        self.addCleanup(self.e._db.close)
        self.e._key_meta = {f'k{i}': {} for i in range(600)}

    def test_bulk_query_budget_and_resolved_results(self):
        self.e._db.executemany(
            "INSERT INTO enrichment(match_key,status) VALUES(?,'no_match')",
            [(f'k{i}',) for i in range(300)])
        statements = []
        self.e._db.set_trace_callback(statements.append)
        self.e.request(list(self.e._key_meta), front=False)
        selects = [s for s in statements if s.startswith('SELECT')]
        self.assertEqual(len(selects), 6)  # three pages, two sources, not 1200 queries
        self.assertEqual(len(self.e._q['igdb']), 300)
        self.assertEqual(len(self.e._q['hltb']), 600)
        self.e.request(['k599', 'k599'])
        self.assertEqual(self.e._q['igdb'][0], 'k599')
        self.assertEqual(len(self.e._q['igdb']), 300)

    def test_queue_lock_available_while_db_is_busy(self):
        waiting = threading.Event()
        original = self.e._db_lock
        class ObservedLock:
            def __enter__(self):
                waiting.set()
                original.acquire()
            def __exit__(self, *args):
                original.release()
        self.e._db_lock = ObservedLock()
        with ThreadPoolExecutor(max_workers=1) as pool:
            original.acquire()
            future = pool.submit(self.e.request, ['k1'])
            try:
                self.assertTrue(waiting.wait(2))
                acquired = self.e._lock.acquire(timeout=1)
                if acquired:
                    self.e._lock.release()
                self.assertTrue(acquired, 'queue lock held while waiting for SQLite')
            finally:
                original.release()
            future.result(timeout=2)

    def test_json_decode_does_not_hold_database_lock(self):
        self.e._db.execute("INSERT INTO enrichment(match_key,status,data) VALUES('k1','matched',?)",
                           (json.dumps({'cover': 'x'}),))
        original = json.loads
        def decode(data):
            acquired = self.e._db_lock.acquire(blocking=False)
            self.assertTrue(acquired)
            if acquired:
                self.e._db_lock.release()
            return original(data)
        with patch('enrich.json.loads', side_effect=decode):
            self.assertEqual(self.e._get('enrichment', ['k1'])['k1'][1]['cover'], 'x')
            self.assertEqual(self.e.all_records()['k1']['cover'], 'x')


class ParkingTest(unittest.TestCase):
    """steamx/pcgw/wikidata can't run for a game until IGDB has resolved it. They used to
    put such a key back on the queue and sleep 50ms — two DB reads under the shared lock,
    20 times a second, for hours on a freshly imported library. Now they park it."""

    def setUp(self):
        self.e = Enricher(None, ':memory:', secondary={'steamx': None})
        self.addCleanup(self.e._db.close)
        self.e._key_meta = {'k1': {'title': 'Game', 'platform': 'PC', 'year': 2020}}
        self.reads = 0
        status = self.e._status

        def counted(table, key):
            if table == 'enrichment':
                self.reads += 1
            return status(table, key)
        self.e._status = counted
        self.addCleanup(self.e._stop.set)

    def run_worker(self, src):
        t = threading.Thread(target=self.e._loop, args=(src,), daemon=True)
        t.start()
        self.addCleanup(lambda: (self.e._stop.set(), t.join(3)))   # stop first, then join
        return t

    def wait_for(self, cond, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return False

    def test_blocked_key_parks_instead_of_spinning(self):
        self.e.request(['k1'], front=False)
        self.run_worker('steamx')
        self.assertTrue(self.wait_for(lambda: 'k1' in self.e._parked['steamx']))
        time.sleep(0.1)                       # let _park's own re-check read land
        reads = self.reads
        time.sleep(0.5)                       # the old loop did ~10 more reads in this time
        self.assertEqual(self.reads, reads, 'a parked key must not be re-probed')
        self.assertNotIn('k1', self.e._q['steamx'])
        self.assertIn('k1', self.e._queued['steamx'], 'still pending for stats and _drain')

    def test_igdb_result_releases_the_key(self):
        self.e.request(['k1'], front=False)
        self.run_worker('steamx')
        self.assertTrue(self.wait_for(lambda: 'k1' in self.e._parked['steamx']))
        self.e._save_igdb('k1', None, 0)       # IGDB: no match, so no appid to ask with
        self.assertTrue(self.wait_for(lambda: 'k1' not in self.e._queued['steamx']))
        self.assertEqual(self.e._status('steamx', 'k1'), 'no_match')
        self.assertFalse(self.e._parked['steamx'])

    def test_request_gives_a_parked_key_another_look(self):
        with self.e._lock:
            self.e._queued['steamx'].add('k1')
            self.e._parked['steamx'].add('k1')
        self.e.request(['k1'])
        self.assertNotIn('k1', self.e._parked['steamx'])
        self.assertEqual(self.e._q['steamx'][0], 'k1')
        self.assertEqual(list(self.e._q['steamx']).count('k1'), 1)

    def test_park_rechecks_after_a_racing_igdb_commit(self):
        # IGDB commits after the worker read "unresolved" but before it parked: its
        # _unpark found nothing to release, so _park must notice by itself.
        with self.e._lock:
            self.e._queued['steamx'].add('k1')
        self.e._write_igdb('k1', None, 0, False)
        self.e._park('steamx', 'k1')
        self.assertNotIn('k1', self.e._parked['steamx'])
        self.assertEqual(self.e._q['steamx'][0], 'k1')

    def test_unpark_skips_a_key_an_override_settled(self):
        with self.e._lock:
            self.e._parked['steamx'].add('k1')       # parked, but no longer in _queued
        self.e._save_igdb('k1', None, 0)
        self.assertNotIn('k1', self.e._q['steamx'])

    def test_source_still_loading_leaves_the_queue_alone(self):
        class Loading:
            ready = False
        e = Enricher(None, ':memory:', secondary={'hltb': Loading()})
        self.addCleanup(e._db.close)
        e._key_meta = {'k1': {'title': 'Game'}, 'k2': {'title': 'Other'}}
        e.request(['k1', 'k2'], front=False)
        pops = []
        q = e._q['hltb']

        class Watched(type(q)):
            def popleft(self):
                pops.append(1)
                return super().popleft()
        e._q['hltb'] = Watched(q)
        t = threading.Thread(target=e._loop, args=('hltb',), daemon=True)
        t.start()
        time.sleep(0.4)
        e._stop.set()
        t.join(3)
        self.assertEqual(pops, [], 'nothing is popped while the dump is still loading')
        self.assertEqual(list(e._q['hltb']), ['k1', 'k2'])


if __name__ == '__main__':
    unittest.main()
