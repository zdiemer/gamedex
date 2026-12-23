"""API errors speak one shape: {"detail": "..."}, the body FastAPI's HTTPException answers
with. The frontend reads it through one accessor (apiErrorMessage in static/core.js), so a
route that answers {"error": ...} instead is a message the UI silently drops.

Static, so it needs neither FastAPI nor a running app: it reads src/app.py's syntax tree.
    PYTHONPATH=src python3 tools/tests/api_errors.py
"""
import ast
import importlib.util
from pathlib import Path
import unittest


def app_source() -> tuple[str, str]:
    spec = importlib.util.find_spec("app")          # resolves the path without importing it
    if spec is None or not spec.origin:
        raise RuntimeError("run with PYTHONPATH pointing at src/")
    return spec.origin, Path(spec.origin).read_text()


def keys(node: ast.AST) -> set:
    if not isinstance(node, ast.Dict):
        return set()
    return {k.value for k in node.keys if isinstance(k, ast.Constant)}


class ApiErrorShapeTest(unittest.TestCase):
    def setUp(self):
        self.path, source = app_source()
        self.tree = ast.parse(source)

    def responses(self):
        """Every JSONResponse(...) call: (line, body dict node or None, status or None)."""
        for node in ast.walk(self.tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "JSONResponse"):
                continue
            kw = {k.arg: k.value for k in node.keywords}
            body = node.args[0] if node.args else kw.get("content")
            status = kw.get("status_code")
            yield node.lineno, body, status.value if isinstance(status, ast.Constant) else None

    def test_no_route_answers_with_an_error_key(self):
        bad = [line for line, body, _ in self.responses() if "error" in keys(body)]
        self.assertEqual(bad, [], f'{self.path}: raise HTTPException(detail=...) instead of '
                                  f'JSONResponse({{"error": ...}}) at lines {bad}')

    def test_error_statuses_carry_detail(self):
        # A JSONResponse is still right for an error that must carry more than the message
        # (a 409 with the server's copy); it says what went wrong under `detail` like the rest.
        # The 503 loading shells are states the UI renders, not errors, and say `status`.
        bad = [line for line, body, status in self.responses()
               if status and status >= 400 and isinstance(body, ast.Dict)
               and not ({"detail", "status"} & keys(body))]
        self.assertEqual(bad, [], f"{self.path}: error responses without `detail` at lines {bad}")

    def test_the_check_sees_the_responses_it_guards(self):
        self.assertTrue(any(status == 409 for _, _, status in self.responses()),
                        "the prefs conflict response is a JSONResponse this test should see")


if __name__ == "__main__":
    unittest.main()
