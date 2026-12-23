#!/usr/bin/env python3
"""python tools/tests/app_names.py

Every top-level name in src/app.py is bound once.

app.py is one long module of routes, helpers and service singletons. In 1.92.17 a new
helper `def _game_meta(...)` (the share-preview tags) quietly replaced the
GameMetaService singleton of the same name defined 2,000 lines earlier, so
/api/games/meta and /api/wishlist/match raised AttributeError for every request. Python
allows the rebinding and nothing else noticed. This reads app.py's syntax tree and fails
on any name bound twice at module level: def, class, assignment or import.
"""
import ast
import collections
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent.parent.parent
APP = (_HERE if (_HERE / "src" / "app.py").exists() else Path("/app")) / "src" / "app.py"


def _targets(t):
    if isinstance(t, ast.Name):
        yield t.id
    elif isinstance(t, (ast.Tuple, ast.List)):
        for e in t.elts:
            yield from _targets(e)


def top_level_bindings(source: str) -> dict:
    seen = collections.defaultdict(list)
    for n in ast.parse(source).body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            seen[n.name].append(n.lineno)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                for name in _targets(t):
                    seen[name].append(n.lineno)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            seen[n.target.id].append(n.lineno)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                seen[(a.asname or a.name).split(".")[0]].append(n.lineno)
    return seen


class AppNamesTest(unittest.TestCase):
    def test_each_name_bound_once(self):
        twice = {k: v for k, v in top_level_bindings(APP.read_text()).items() if len(v) > 1}
        self.assertEqual(twice, {}, "rebound at module level (lines): %s" % twice)

    def test_the_check_catches_a_shadowing_def(self):
        src = "x = Service()\n\ndef f():\n    return x.fetch()\n\ndef x(html):\n    return html\n"
        self.assertEqual(top_level_bindings(src)["x"], [1, 6])


if __name__ == "__main__":
    unittest.main()
