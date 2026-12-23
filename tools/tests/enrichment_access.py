#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/enrichment_access.py

POST /api/enrichment, red-team finding G2 (#123).

The route returns per-game detail for the games on screen, which the public app needs.
It also called enricher.request(), which moves those keys to the front of every source's
crawl and gives parked keys another go against the external APIs, for anyone. Pins:

- signed out: the detail comes back, but nothing is queued or reprioritised;
- signed in: queued at the front as before;
- at most 500 keys a call, each at most 300 characters (422 otherwise), so one request
  can't make the server walk an unbounded list;
- the enricher being off still answers {"enabled": false}.

The handler and its request model are lifted out of app.py with ast and mounted on a
small FastAPI app, so validation and the dependency run for real, without app startup.
Requests go straight through ASGI (no httpx in the image, so no TestClient).
"""
import ast
import asyncio
import json
import unittest
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field, StringConstraints

_HERE = Path(__file__).resolve().parent.parent.parent
ROOT = _HERE if (_HERE / "src" / "app.py").exists() else Path("/app")


class FakeEnricher:
    def __init__(self):
        self.requested = []

    def request(self, keys, front=True):
        self.requested.append((list(keys), front))

    def get_light(self, keys):
        return {k: {"cover": f"c-{k}"} for k in keys if k != "unknown"}, [k for k in keys if k == "slow"]

    def stats(self):
        return {"done": 1}


def build(enricher):
    tree = ast.parse((ROOT / "src" / "app.py").read_text())
    body = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ENRICH_BATCH_MAX" for t in node.targets):
            body.append(node)
        elif isinstance(node, ast.ClassDef) and node.name == "KeyBatch":
            body.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name == "enrichment_batch":
            node.decorator_list = []
            body.append(node)
    assert len(body) == 3, [getattr(n, "name", "ENRICH_BATCH_MAX") for n in body]

    def current_user(request: Request):
        return {"username": "owner"} if request.headers.get("x-test-user") else None

    ns = dict(BaseModel=BaseModel, Field=Field, StringConstraints=StringConstraints, Annotated=Annotated,
              Depends=Depends, current_user=current_user, enricher=enricher)
    exec(compile(ast.Module(body=body, type_ignores=[]), "app.py", "exec"), ns)
    app = FastAPI()
    app.post("/api/enrichment")(ns["enrichment_batch"])
    return Client(app), ns


class Response:
    def __init__(self, status_code, body):
        self.status_code, self._body = status_code, body

    def json(self):
        return json.loads(self._body)


class Client:
    """Just enough of a test client: one POST through the ASGI interface."""

    def __init__(self, app):
        self.app = app

    def post(self, path, json=None, headers=None):
        body = __import__("json").dumps(json).encode()
        hdrs = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        hdrs += [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
                 "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"",
                 "root_path": "", "headers": hdrs, "client": ("test", 1), "server": ("test", 80)}
        sent, out = [False], []

        async def receive():
            if sent[0]:
                return {"type": "http.disconnect"}
            sent[0] = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            out.append(message)

        asyncio.run(self.app(scope, receive, send))
        status = next(m["status"] for m in out if m["type"] == "http.response.start")
        return Response(status, b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body"))


class EnrichmentAccessTest(unittest.TestCase):
    def setUp(self):
        self.e = FakeEnricher()
        self.client, self.ns = build(self.e)

    def post(self, keys, owner=False):
        return self.client.post("/api/enrichment", json={"keys": keys},
                                headers={"x-test-user": "1"} if owner else {})

    def test_signed_out_reads_but_never_queues(self):
        r = self.post(["a", "slow", "unknown"])
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j["items"], {"a": {"cover": "c-a"}, "slow": {"cover": "c-slow"}})
        self.assertEqual(j["pending"], ["slow"])
        self.assertEqual(self.e.requested, [])

    def test_signed_in_queues_at_the_front(self):
        self.assertEqual(self.post(["a", "b"], owner=True).status_code, 200)
        self.assertEqual(self.e.requested, [(["a", "b"], True)])

    def test_batch_limits(self):
        self.assertEqual(self.ns["ENRICH_BATCH_MAX"], 500)
        self.assertEqual(self.post([f"k{i}" for i in range(500)]).status_code, 200)
        for keys in ([f"k{i}" for i in range(501)], ["x" * 301]):
            r = self.post(keys, owner=True)
            self.assertEqual(r.status_code, 422)
        self.assertEqual(self.e.requested, [], "a refused batch queues nothing")
        self.assertEqual(self.post(["x" * 300]).status_code, 200)
        self.assertEqual(self.client.post("/api/enrichment", json={"keys": [1, 2]}).status_code, 422)

    def test_enricher_off(self):
        client, _ = build(None)
        self.assertEqual(client.post("/api/enrichment", json={"keys": ["a"]}).json(),
                         {"enabled": False, "items": {}, "pending": []})


if __name__ == "__main__":
    unittest.main()
