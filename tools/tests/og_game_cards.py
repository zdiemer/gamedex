#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/og_game_cards.py

A shared game link's preview (#56). /?game=<matchkey>&gs=<sheet> used to unfurl as the
site card. Now index_html() rewrites the preview tags for that game and points og:image
at /og/game.jpg, a card drawn for that game. This pins:

- which row a link means (the hinted sheet first, like findRowByKey in static/app.js);
- what the tags say, escaped, and that the shell is otherwise untouched;
- that an unknown game, or no game, leaves the site card alone;
- that the image URL changes when the card would (so unfurlers refetch);
- what the card says per sheet, and that it never carries notes or prices;
- that the card renders 1200x630 with a cover, without one, for pixel art and for a
  title too long for three lines.

The route functions are lifted out of app.py with ast (as startup_responses.py does),
so app startup and its background workers never run.
"""
import ast
import hashlib
import html as html_lib
import io
import re
import threading
import unittest
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urlsplit

from PIL import Image

import og

# A checkout (tools/tests/..) locally; the image's /app in CI, where only the tests are mounted.
_HERE = Path(__file__).resolve().parent.parent.parent
ROOT = _HERE if (_HERE / "src" / "app.py").exists() else Path("/app")
INDEX = (ROOT / "static" / "index.html").read_bytes()

ROWS = {
    "games": [
        {"_k": "halo|xbox|2001", "title": "Halo: Combat Evolved", "platform": "Xbox", "releaseYear": 2001,
         "developer": "Bungie", "owned": True, "completed": True, "rating": 0.8,
         "notes": "SECRET NOTE", "purchasePrice": 1234.5},
        {"_k": "evil|pc|2020", "title": 'Quote "this" <b>&</b>', "platform": "PC", "releaseYear": 2020,
         "owned": False, "completed": False},
    ],
    "completed": [
        {"_k": "halo|xbox|2001", "game": "Halo: Combat Evolved", "platform": "Xbox", "releaseYear": 2001,
         "developer": "Bungie", "rating": 0.9, "date": "2024-05-01", "notes": "SECRET NOTE"},
    ],
    "onOrder": [
        {"_k": "soon|switch 2|2026", "title": "Soon", "platform": "Nintendo Switch 2",
         "estimatedRelease": "2026-03-01", "price": 69.99},
    ],
}


def load_routes(snap, uploads=None, light=None):
    source = (ROOT / "src" / "app.py").read_text()
    tree = ast.parse(source)
    names = ("_og_row", "_og_card", "_site_url", "_set_meta", "_preview_tags", "og_game_jpg")
    found = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            node.decorator_list = []
            found[node.name] = node
        elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "_OG_SHEETS" for t in node.targets):
            found["_OG_SHEETS"] = node
    assert set(found) == set(names) | {"_OG_SHEETS"}, sorted(found)
    rendered = []

    class HTTPException(Exception):
        def __init__(self, status_code, detail=None):
            self.status_code = status_code

    def Response(content, media_type, headers=None):
        return SimpleNamespace(body=content, media_type=media_type, headers=headers or {})

    def render(facts, cover, host):
        rendered.append((facts, cover, host))
        return b"JPEG"

    ns = dict(
        re=re, hashlib=hashlib, html_lib=html_lib, quote=quote, urlsplit=urlsplit,
        OrderedDict=OrderedDict, threading=threading, Response=Response, HTTPException=HTTPException,
        STATIC_DIR=ROOT / "static", IMG_CACHE=None, log=SimpleNamespace(exception=lambda *a: None),
        og_png=lambda: "site card",
        store=SimpleNamespace(snapshot=lambda: snap),
        SHELF=SimpleNamespace(uploaded_covers=lambda: uploads or {},
                              upload_front=lambda mk: b"UPLOADED"),
        enricher=SimpleNamespace(get_light=lambda keys: ({k: (light or {}).get(k) for k in keys if (light or {}).get(k)}, [])),
        og_mod=SimpleNamespace(game_facts=og.game_facts, game_cover_url=og.game_cover_url,
                               render_game_og=render, _cover_bytes=lambda url, cache: b"COVER:" + url.encode()),
        _game_og_cache=OrderedDict(), _GAME_OG_KEEP=64, _game_og_lock=threading.Lock(),
    )
    order = [found["_OG_SHEETS"]] + [found[n] for n in names]
    exec(compile(ast.Module(body=order, type_ignores=[]), "app.py", "exec"), ns)
    ns["rendered"] = rendered
    return ns


def meta(html: bytes, attr: str, name: str) -> str:
    m = re.search(rb'<meta ' + attr.encode() + rb'="' + re.escape(name.encode()) + rb'" content="([^"]*)"', html)
    return html_lib.unescape(m.group(1).decode()) if m else None


SNAP = {"data": {s: {"rows": r} for s, r in ROWS.items()}}
LIGHT = {"halo|xbox|2001": {"cover": "co1abc"}}


class GameMetaTest(unittest.TestCase):
    def setUp(self):
        self.ns = load_routes(SNAP, light=LIGHT)
        self.site = meta(INDEX, "property", "og:url")

    def tags(self, mk, gs=None):
        return self.ns["_preview_tags"](INDEX, mk, gs, SNAP)

    def test_the_link_names_the_game(self):
        out = self.tags("halo|xbox|2001")
        self.assertEqual(meta(out, "property", "og:title"), "Halo: Combat Evolved")
        self.assertEqual(meta(out, "name", "twitter:title"), "Halo: Combat Evolved")
        desc = meta(out, "property", "og:description")
        self.assertTrue(desc.startswith("Xbox · 2001 · Bungie. Completed · rated 80/100. One of 2 games"), desc)
        self.assertEqual(meta(out, "name", "description"), desc)
        self.assertEqual(meta(out, "property", "og:url"), f"{self.site}?game=halo%7Cxbox%7C2001")
        img = meta(out, "property", "og:image")
        self.assertTrue(img.startswith(f"{self.site}og/game.jpg?k=halo%7Cxbox%7C2001&gs=games&v="), img)
        self.assertEqual(meta(out, "name", "twitter:image"), img)
        self.assertEqual(meta(out, "name", "twitter:card"), "summary_large_image")
        self.assertNotIn(b"SECRET", out)
        self.assertNotIn(b"1234", out)

    def test_only_the_preview_tags_change(self):
        out = self.tags("halo|xbox|2001")
        strip = lambda h: re.sub(rb'<meta (?:name|property)="[^"]+" content="[^"]*" />', b"", h)
        self.assertEqual(strip(out), strip(INDEX))

    def test_the_sheet_hint_picks_the_row(self):
        out = self.tags("halo|xbox|2001", "completed")
        self.assertIn("Completed in 2024 · rated 90/100", meta(out, "property", "og:description"))
        self.assertEqual(meta(out, "property", "og:url"), f"{self.site}?game=halo%7Cxbox%7C2001&gs=completed")
        out = self.tags("soon|switch 2|2026")                     # no hint: found on its own sheet
        self.assertIn("Nintendo Switch 2 · 2026-03-01. On order.", meta(out, "property", "og:description"))
        self.assertNotIn(b"69.99", out)

    def test_escaped(self):
        out = self.tags("evil|pc|2020")
        self.assertEqual(meta(out, "property", "og:title"), 'Quote "this" <b>&</b>')
        self.assertNotIn(b"<b>&</b>", out)
        self.assertEqual(out.count(b"<meta"), INDEX.count(b"<meta"))

    def test_unknown_game_keeps_the_site_card(self):
        self.assertEqual(self.tags("nope|nes|1985"), INDEX)

    def test_the_image_url_changes_with_the_card(self):
        before = meta(self.tags("halo|xbox|2001"), "property", "og:image")
        changed = load_routes(SNAP, light={"halo|xbox|2001": {"cover": "co9zzz"}})
        after = meta(changed["_preview_tags"](INDEX, "halo|xbox|2001", None, SNAP), "property", "og:image")
        self.assertNotEqual(before, after)
        uploaded = load_routes(SNAP, uploads={"halo|xbox|2001": {"url": "x", "v": 3}}, light=LIGHT)
        self.assertNotEqual(meta(uploaded["_preview_tags"](INDEX, "halo|xbox|2001", None, SNAP), "property", "og:image"), before)


class GameCardRouteTest(unittest.TestCase):
    def test_drawn_once_from_the_right_cover(self):
        ns = load_routes(SNAP, light=LIGHT)
        r = ns["og_game_jpg"]("halo|xbox|2001")
        self.assertEqual((r.body, r.media_type), (b"JPEG", "image/jpeg"))
        ns["og_game_jpg"]("halo|xbox|2001")
        self.assertEqual(len(ns["rendered"]), 1)
        facts, cover, host = ns["rendered"][0]
        self.assertEqual(cover, b"COVER:https://images.igdb.com/igdb/image/upload/t_720p/co1abc.jpg")
        self.assertEqual(host, urlsplit(meta(INDEX, "property", "og:url")).netloc)

    def test_the_owners_upload_wins(self):
        ns = load_routes(SNAP, uploads={"halo|xbox|2001": {"url": "x", "v": 1}}, light=LIGHT)
        ns["og_game_jpg"]("halo|xbox|2001")
        self.assertEqual(ns["rendered"][0][1], b"UPLOADED")

    def test_unknown_game_is_a_404(self):
        ns = load_routes(SNAP)
        with self.assertRaises(Exception) as cm:
            ns["og_game_jpg"]("nope|nes|1985")
        self.assertEqual(cm.exception.status_code, 404)


class GameCardTest(unittest.TestCase):
    def test_what_each_sheet_says(self):
        g, c, o = ROWS["games"], ROWS["completed"], ROWS["onOrder"]
        self.assertEqual(og.game_facts(g[0], "games")["status"], "Completed · rated 80/100")
        self.assertEqual(og.game_facts(c[0], "completed"),
                         {"title": "Halo: Combat Evolved", "line": "Xbox · 2001", "by": "Bungie",
                          "status": "Completed in 2024 · rated 90/100"})
        self.assertEqual(og.game_facts(o[0], "onOrder")["status"], "On order")
        self.assertEqual(og.game_facts({**g[1], "owned": True}, "games")["status"], "In the collection")
        self.assertEqual(og.game_facts(g[1], "games")["status"], "On the list")
        self.assertEqual(og.game_facts({"_k": "x", "estimatedRelease": "N/A", "platform": "PS5"}, "onOrder")["line"], "PS5")

    def test_cover_order(self):
        self.assertIsNone(og.game_cover_url(None))
        self.assertEqual(og.game_cover_url({"coverUrl": "https://a/b.jpg", "cover": "x"}), "https://a/b.jpg")
        self.assertEqual(og.game_cover_url({"vgcCover": "https://v/c.jpg", "gtdbCover": "https://g/c.jpg"}), "https://g/c.jpg")

    def render(self, title, cover):
        out = og.render_game_og({"title": title, "line": "SNES · 1993", "by": "Nintendo", "status": "On the list"},
                                cover, "example.org")
        img = Image.open(io.BytesIO(out))
        self.assertEqual((img.format, img.size), ("JPEG", (1200, 630)))
        self.assertLess(len(out), 400_000)
        return img

    def test_renders(self):
        def png(w, h, colour):
            b = io.BytesIO()
            Image.new("RGB", (w, h), colour).save(b, format="PNG")
            return b.getvalue()
        self.render("Short", png(264, 374, (200, 30, 30)))
        self.render("Pixel art", png(64, 64, (30, 200, 30)))
        self.render("Landscape header art", png(460, 215, (30, 30, 200)))
        self.render("No cover at all", None)
        self.render("Not an image", b"<html>nope</html>")
        self.render(" ".join(["Supercalifragilistic"] * 30), None)
        self.render("A" * 300, png(264, 374, (0, 0, 0)))          # one word wider than the card


if __name__ == "__main__":
    unittest.main()
