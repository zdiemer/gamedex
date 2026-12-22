"""/api/gamerankings caches its join per parsed workbook (no app startup needed).

python tools/tests/gamerankings_cache.py   (needs starlette; CI runs it in the app image)

The join ran ~15k rows through four regexes on every page load (~190ms of CPU). It is a pure
function of the parsed workbook, which the poller replaces (never mutates) on each parse.
"""
import ast
import gzip
import hashlib
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from starlette.responses import Response


class GameRankingsCacheTest(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path('src/app.py').read_text())
        wanted = ('_gamerankings_body', 'api_gamerankings')
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
        self.assertEqual(sorted(f.name for f in functions), sorted(wanted))
        for node in functions:
            node.decorator_list = []
            for arg in node.args.args:
                arg.annotation = None
            node.returns = None
        self.joins = 0
        test = self

        class GR:
            enabled = True

            @staticmethod
            def for_rows(rows):
                test.joins += 1
                return {r['_k']: {'score': 80, 'n': 3, 'url': 'u'} for r in rows if r.get('_k')}

        self.data = {'games': {'rows': [{'_k': 'a'}, {'_k': 'b'}]}, 'completed': {'rows': [{'_k': 'c'}]}}
        self.store = SimpleNamespace(snapshot=lambda: {'data': self.data})
        self.ns = dict(gzip=gzip, json=json, hashlib=hashlib, threading=threading, Response=Response,
                       GR=GR, store=self.store, _gr_cache={}, _gr_lock=threading.Lock())
        exec(compile(ast.Module(body=functions, type_ignores=[]), 'app.py', 'exec'), self.ns)

    def get(self, etag=None):
        return self.ns['api_gamerankings'](SimpleNamespace(headers={'if-none-match': etag} if etag else {}))

    def test_joins_once_per_workbook(self):
        first = self.get()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers['content-encoding'], 'gzip')
        self.assertEqual(set(json.loads(gzip.decompress(first.body))), {'a', 'b', 'c'})
        for _ in range(5):
            self.assertEqual(self.get().body, first.body)
        self.assertEqual(self.joins, 1, 'repeat requests reuse the join')

    def test_revalidation_is_a_bodiless_304(self):
        etag = self.get().headers['etag']
        again = self.get(etag)
        self.assertEqual(again.status_code, 304)
        self.assertEqual(again.body, b'')
        self.assertEqual(again.headers['cache-control'], 'no-cache')
        self.assertEqual(self.joins, 1)

    def test_a_new_parse_rejoins(self):
        etag = self.get().headers['etag']
        self.data = {'games': {'rows': [{'_k': 'a'}, {'_k': 'd'}]}}       # the poller's new dict
        changed = self.get(etag)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.joins, 2)
        self.assertNotEqual(changed.headers['etag'], etag)
        self.assertEqual(set(json.loads(gzip.decompress(changed.body))), {'a', 'd'})
        self.assertEqual(len(self.ns['_gr_cache']), 1, 'only the current snapshot is held')

    def test_not_loaded_or_disabled(self):
        self.data = None
        self.assertEqual(self.get(), {})
        self.data = {'games': {'rows': []}}
        self.ns['GR'].enabled = False
        self.assertEqual(self.get(), {})


if __name__ == '__main__':
    unittest.main()
