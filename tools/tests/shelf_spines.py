#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/shelf_spines.py

The shelf row's `spineReal` (static/shelf.js draws the system's standard, titled spine
whenever it is false). Pins which boxes have a scanned spine: a full-wrap upload, a
ScreenScraper spine or box texture, a Cover Project wrap (also under a ScreenScraper box
that only has its front), and not a front-only upload, a front-only ScreenScraper box or
a game with only a cover.
"""
import pathlib
import sys
import tempfile
import types
import unittest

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

NA = "North America"
CASE = {"w": 135, "h": 190, "d": 14}
SS = {
    "ssspine|switch|2020": {"faces": {"front": "f", "spine": "s"}},
    "sstexture|switch|2020": {"faces": {"front": "f"}, "texture": "t"},
    "ssfront|switch|2020": {"faces": {"front": "f"}},
    "ssfrontwrap|switch|2020": {"faces": {"front": "f"}},
}
WRAPS = {"wrap|switch|2020": {"case": CASE}, "ssfrontwrap|switch|2020": {"case": CASE}}


class SpineRealTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        c = screenscraper.ScreenScraper(dev_id="d", dev_password="p", user="u", password="w", rate=1000)
        self.s = shelf.Shelf({"wraps": {f"{k}#{NA}": v for k, v in WRAPS.items()}}, pathlib.Path(self.tmp.name),
                             screenscraper={"games": {f"{k}#{NA}": v for k, v in SS.items()}}, ss_client=c)
        self.s._uploads.update({
            f"upwrap|switch|2020#{NA}": {"kind": "wrap", "case": CASE},
            f"upfront|switch|2020#{NA}": {"kind": "front", "case": CASE},
        })

    def tearDown(self):
        self.tmp.cleanup()

    def test_which_spines_are_scans(self):
        mks = ["upwrap", "upfront", "ssspine", "sstexture", "ssfront", "ssfrontwrap", "wrap", "cover"]
        games = [{"owned": True, "format": "Physical", "_k": f"{m}|switch|2020", "releaseRegion": NA,
                  "title": m, "platform": "Nintendo Switch"} for m in mks]
        rows = {r["t"]: r for r in self.s.rows(games, {"cover|switch|2020": {"cover": "co1"}})}
        self.assertEqual({t: (r["src"], r["spineReal"]) for t, r in rows.items()}, {
            "upwrap": ("upload", True), "upfront": ("upload", False),
            "ssspine": ("ss", True), "sstexture": ("ss", True), "ssfront": ("ss", False),
            "ssfrontwrap": ("ss", True), "wrap": ("wrap", True), "cover": ("cover", False),
        })


if __name__ == "__main__":
    unittest.main()
