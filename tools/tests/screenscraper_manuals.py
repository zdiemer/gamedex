#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/screenscraper_manuals.py

ScreenScraper's manuals, the manual reader's second source behind the Internet Archive (#40).
Pins the three pieces that decide whether a booklet reaches the reader:

- ScreenScraper.fetch_pdf: only a real PDF counts. Their "not found" is a 200 with a text
  body, and fetch() (the image path) would also have thrown a real PDF away.
- Shelf.manual: fetched once, then read off the volume; a manual they can't produce is
  stamped so it's asked about exactly once; a spent quota is NOT stamped, so it's retried.
- Which printing it is: Shelf.manual_keys and the shelf row say whose booklet it is and
  whether it is the copy you own, so the reader can say "German printing".
"""
import pathlib
import sys
import tempfile
import types
import unittest

# The pod running this locally may lack the image's deps. Nothing here decodes an image or
# opens a socket, so empty stand-ins are enough to import the modules.
for name in ("requests", "PIL"):
    try:
        __import__(name)
    except ImportError:
        mod = types.ModuleType(name)
        if name == "requests":
            mod.Session = lambda: None
        else:
            for sub in ("Image", "ImageFilter", "ImageOps"):
                setattr(mod, sub, types.ModuleType(f"PIL.{sub}"))
                sys.modules[f"PIL.{sub}"] = getattr(mod, sub)
        sys.modules[name] = mod

import screenscraper  # noqa: E402
import shelf  # noqa: E402

PDF = b"%PDF-1.4\n% a booklet\n"
REF = {"media": "manuel(us)", "format": "pdf", "systemeid": "4", "jeuid": "1",
       "region": "us", "endpoint": "mediaManuelJeu.php"}


class Resp:
    def __init__(self, status, content):
        self.status_code, self.content = status, content


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.urls = list(responses), []

    def get(self, url, timeout=None):
        self.urls.append(url)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def client(*responses):
    c = screenscraper.ScreenScraper(dev_id="d", dev_password="p", user="u", password="w", rate=1000)
    c._session = FakeSession(*responses)
    return c


class FetchPdfTest(unittest.TestCase):
    def test_a_pdf_comes_back(self):
        c = client(Resp(200, PDF))
        self.assertEqual(c.fetch_pdf(REF), PDF)
        url = c._session.urls[0]
        self.assertIn("/mediaManuelJeu.php?", url)      # the manual endpoint, not mediaJeu.php
        self.assertNotIn("maxwidth", url)              # a booklet is not resized

    def test_their_not_found_is_not_a_manual(self):
        self.assertIsNone(client(Resp(200, b"NOMEDIA")).fetch_pdf(REF))
        self.assertIsNone(client(Resp(404, PDF)).fetch_pdf(REF))
        self.assertIsNone(client(Resp(200, PDF + b"x" * 100)).fetch_pdf(REF, max_bytes=50))

    def test_quota(self):
        c = client(Resp(429, b""))
        with self.assertRaises(screenscraper.QuotaExceeded):
            c.fetch_pdf(REF)
        self.assertTrue(c.quota_spent)
        self.assertIsNone(c.fetch_pdf(REF))           # and nothing more is asked today
        self.assertEqual(len(c._session.urls), 1)


def manifest():
    return {"games": {
        "zelda|n64|1998#North America": {"faces": {}, "manual": dict(REF)},
        "zelda|n64|1998#Europe": {"faces": {}, "manual": {**REF, "region": "eu"}},
        "fe|3ds|2016#North America": {"faces": {}, "manual": {**REF, "region": "de"}},
        "nomanual|snes|1993#North America": {"faces": {}},
    }}


class ShelfManualTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def shelf(self, *responses):
        c = client(*responses)
        return shelf.Shelf({}, self.dir, screenscraper=manifest(), ss_client=c), c

    def test_fetched_once_then_off_the_volume(self):
        s, c = self.shelf(Resp(200, PDF))
        key = "zelda|n64|1998#North America"
        self.assertEqual(s.manual(key), PDF)
        self.assertEqual(s.manual(key), PDF)
        self.assertEqual(len(c._session.urls), 1)
        self.assertTrue((self.dir / "screenscraper" / f"{key}.manual.pdf").exists())

    def test_a_manual_they_cannot_produce_is_asked_about_once(self):
        s, c = self.shelf(Resp(200, b"NOMEDIA"))
        key = "fe|3ds|2016#North America"
        self.assertIsNone(s.manual(key))
        self.assertIsNone(s.manual(key))
        self.assertEqual(len(c._session.urls), 1)

    def test_a_spent_quota_is_retried_later(self):
        s, c = self.shelf(Resp(429, b""))
        key = "zelda|n64|1998#North America"
        self.assertIsNone(s.manual(key))
        self.assertFalse((self.dir / "screenscraper" / f"{key}.manual.done").exists())
        c.quota_spent = False                          # the next day
        c._session.responses.append(Resp(200, PDF))
        self.assertEqual(s.manual(key), PDF)

    def test_no_manual_no_fetch(self):
        s, c = self.shelf()
        self.assertIsNone(s.manual("nomanual|snes|1993#North America"))
        self.assertIsNone(s.manual("unknown#North America"))
        self.assertEqual(c._session.urls, [])

    def test_whose_printing(self):
        s, _ = self.shelf()
        self.assertEqual(sorted((x["key"], x["region"], x["own"]) for x in s.manual_keys("zelda|n64|1998")), [
            ("zelda|n64|1998#Europe", "eu", True),
            ("zelda|n64|1998#North America", "us", True),
        ])
        self.assertEqual(s.manual_keys("fe|3ds|2016"),
                         [{"key": "fe|3ds|2016#North America", "region": "de", "own": False}])
        self.assertEqual(s.manual_keys("nomanual|snes|1993"), [])
        self.assertEqual(s.manual_keys("zelda|n64"), [])     # a prefix of a key is not the game


    def test_the_shelf_row_says_so(self):
        s, _ = self.shelf()
        games = [{"owned": True, "format": "Physical", "_k": k, "releaseRegion": r,
                  "title": "T", "platform": "Nintendo 3DS"}
                 for k, r in (("fe|3ds|2016", "North America"), ("nomanual|snes|1993", "North America"))]
        rows = {r["k"]: r for r in s.rows(games, {})}
        self.assertEqual(rows["fe|3ds|2016#North America"]["ssManual"], {"region": "de", "own": False})
        self.assertIsNone(rows["nomanual|snes|1993#North America"]["ssManual"])


if __name__ == "__main__":
    unittest.main()
