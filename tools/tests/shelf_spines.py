#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/shelf_spines.py

The shelf row's `spineReal` (static/shelf.js draws the system's standard, titled spine
whenever it is false). Pins which boxes have a scanned spine: a full-wrap upload, a
ScreenScraper spine or box texture, a Cover Project wrap (also under a ScreenScraper box
that only has its front), and not a front-only upload, a front-only ScreenScraper box or
a game with only a cover.

And the printed spine each platform is taught from those real ones (spine_templates.py):
where the print ends on a spine with a body of its own and on one that is a single colour
throughout, that too few scans teach nothing, and that the shelf learns each platform
once, from what is on the volume, and serves it. That a platform with too few real spines
of its own borrows other boxes' (and only one with a box that would wear the template), and
that a borrowed stack cut in two ways is put in register before the median.

And the Evercade cartridge each Evercade row carries for its printed spine (evercade.py).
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

import random  # noqa: E402
import time  # noqa: E402

import evercade  # noqa: E402
import screenscraper  # noqa: E402
import shelf  # noqa: E402
import spine_templates  # noqa: E402

HAVE_PIL = hasattr(sys.modules["PIL"], "__file__")
if HAVE_PIL:
    from PIL import Image, ImageDraw  # noqa: E402


def banded(seed, body=None):
    """A synthetic 20 x 300 spine. With `body`, a single-colour spine (a Switch): a white
    logo in the top 6%, a white mark in the bottom 8%, a title wherever it lands between.
    Without, a printed blue band over the top 20% (with its logo) on a body of the game's
    own colour and art."""
    r = random.Random(seed)
    im = Image.new("RGB", (20, 300), body or tuple(r.randrange(256) for _ in range(3)))
    d = ImageDraw.Draw(im)
    if body:
        d.rectangle((5, 4, 14, 14), fill="white")
        d.rectangle((4, 280, 15, 292), fill="white")
        y = r.randrange(40, 160)
        d.rectangle((8, y, 11, y + r.randrange(60, 110)), fill="white")
    else:
        d.rectangle((0, 0, 19, 59), fill=(0, 60, 200))
        d.rectangle((6, 10, 13, 45), fill="white")
        for _ in range(40):                      # the game's art: noise all down the body
            x, y = r.randrange(20), r.randrange(62, 300)
            d.rectangle((x, y, x + 3, y + 8), fill=tuple(r.randrange(256) for _ in range(3)))
    return im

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


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class LearnTest(unittest.TestCase):
    def test_a_printed_band_over_a_body_of_its_own(self):
        im, meta = spine_templates.learn([banded(i) for i in range(16)])
        self.assertAlmostEqual(meta["top"], 0.2, delta=0.03)
        self.assertEqual(meta["bottom"], 0.0)
        self.assertIsNone(meta["body"])            # the body is the game's: tint it
        self.assertEqual(im.size[1] > im.size[0], True)

    def test_a_single_colour_spine_keeps_its_logo_and_mark(self):
        im, meta = spine_templates.learn([banded(i, body=(214, 37, 37)) for i in range(16)])
        self.assertEqual(meta["body"], "#D62525")
        self.assertEqual(meta["ink"], "#F5F5F8")  # white titles on red
        self.assertTrue(0.04 <= meta["top"] <= 0.1, meta)   # the logo, not the titles under it
        self.assertTrue(0.06 <= meta["bottom"] <= 0.12, meta)

    def test_scans_cut_two_ways_are_put_in_register(self):
        # A third of the scans kept 10% of bleed above the box (the Series X archive): the
        # logo sits lower on those. Registered, they move up by exactly that and the rest
        # stay put.
        def bled(i):
            im = Image.new("RGB", (20, 300), (40, 160, 40))
            im.paste(banded(i, body=(60, 60, 60)).crop((0, 0, 20, 270)), (0, 30))
            return im
        ims = [banded(i, body=(60, 60, 60)) for i in range(8)] + [bled(i) for i in range(8, 12)]
        coarse = [spine_templates._pixels(im, spine_templates._AW, spine_templates._AH) for im in ims]
        maps = spine_templates._register(coarse)
        self.assertEqual(maps[:8], [(1.0, 0.0)] * 8)
        for a, b in maps[8:]:
            self.assertAlmostEqual(b + a * spine_templates._REG_END / 2 - spine_templates._REG_END / 2,
                                   0.1, delta=0.02)
        im, meta = spine_templates.learn(ims, register=True)
        top = im.getpixel((20, int(0.11 * spine_templates.H)))      # where the bled ones' logo was
        self.assertTrue(all(abs(c - 60) <= 25 for c in top), top)   # body, not a ghost of the logo

    def test_too_few_or_nothing_in_common_teaches_nothing(self):
        self.assertIsNone(spine_templates.learn([banded(i) for i in range(spine_templates.MIN_SCANS - 1)]))
        noise = [Image.effect_noise((20, 300), 120).convert("RGB") for _ in range(12)]
        self.assertIsNone(spine_templates.learn(noise))
        sideways = [banded(i).rotate(90, expand=True) for i in range(12)]
        self.assertIsNone(spine_templates.learn(sideways))   # not a spine


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class ShelfTemplateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.keys = [f"g{i}|switch|2020" for i in range(12)]
        self.shelf()                 # first boot stamps the cut version (or it sweeps the cuts)
        for i, k in enumerate(self.keys):                     # cut wraps, already on the volume
            banded(i, body=(214, 37, 37)).save(self.dir / f"{k}#{NA}.spine.jpg")

    def tearDown(self):
        self.tmp.cleanup()

    def shelf(self):
        c = screenscraper.ScreenScraper(dev_id="d", dev_password="p", user="u", password="w", rate=1000)
        return shelf.Shelf({"wraps": {f"{k}#{NA}": {"case": CASE} for k in self.keys}}, self.dir,
                           screenscraper={"games": {}}, ss_client=c)

    def games(self, extra=0):
        ks = self.keys + [f"cover{i}|switch|2020" for i in range(extra)]
        return [{"owned": True, "format": "Physical", "_k": k, "releaseRegion": NA, "title": k,
                 "platform": "Nintendo Switch"} for k in ks]

    def wait(self, s):
        for _ in range(200):
            if s._tbusy.acquire(blocking=False):
                s._tbusy.release()
                return
            time.sleep(0.02)
        self.fail("template thread never finished")

    def test_learned_once_served_and_remembered(self):
        s = self.shelf()
        rows = s.rows(self.games(3), {})
        self.assertEqual(sum(r["spineReal"] for r in rows), 12)
        self.wait(s)
        t = s.spine_templates()["Nintendo Switch"]
        body = [int(t["body"][i:i + 2], 16) for i in (1, 3, 5)]          # through a JPEG
        self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(body, (214, 37, 37))), t["body"])
        self.assertTrue(t["v"].startswith(spine_templates.VERSION + "."))
        self.assertTrue(s.spine_template("Nintendo Switch").startswith(b"\xff\xd8"))   # a JPEG
        self.assertIsNone(s.spine_template("PlayStation 5"))

        # Asked again, it doesn't relearn; and a restart reads it back off the volume.
        before = (self.dir / "spine-templates").stat().st_mtime_ns
        s.rows(self.games(), {})
        self.wait(s)
        again = self.shelf()
        self.assertEqual(again.spine_templates(), s.spine_templates())
        self.assertFalse(again._stale("Nintendo Switch", 12))
        self.assertTrue(again._stale("Nintendo Switch", 20))         # a quarter more scans: relearn
        self.assertEqual((self.dir / "spine-templates").stat().st_mtime_ns, before)

    def test_too_few_real_spines_is_left_alone(self):
        for k in self.keys[5:]:
            (self.dir / f"{k}#{NA}.spine.jpg").unlink()
        s = self.shelf()
        s.rows(self.games()[:5], {})
        self.wait(s)
        self.assertEqual(s.spine_templates(), {})


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class BorrowTest(unittest.TestCase):
    """Two Series X boxes of your own, forty-four with no scanned spine, and nine wraps of
    other games to learn the printing from."""
    P = "Xbox Series X|S"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.own = [f"g{i}|xbox series x|s|2023" for i in range(2)]
        self.donors = [{"url": f"https://cdn.example/xbox_series_x/d{i}.jpg", "template": "bluray"}
                       for i in range(9)]
        self.shelf()
        for i, k in enumerate(self.own):
            banded(i, body=(74, 74, 73)).save(self.dir / f"{k}#{NA}.spine.jpg")
        self.lent = self.dir / "lent-fixtures"
        self.lent.mkdir()
        for i in range(9):
            banded(100 + i, body=(74, 74, 73)).save(self.lent / f"d{i}.jpg")
        self.fetched = []

    def tearDown(self):
        self.tmp.cleanup()

    def shelf(self, donors=True):
        c = screenscraper.ScreenScraper(dev_id="d", dev_password="p", user="u", password="w", rate=1000)
        s = shelf.Shelf({"wraps": {f"{k}#{NA}": {"case": CASE} for k in self.own},
                         "donors": {self.P: self.donors} if donors else {}}, self.dir,
                        screenscraper={"games": {}}, ss_client=c)

        def donor(d):                          # the CDN, without the network
            self.fetched.append(d["url"])
            return self.lent / d["url"].rsplit("/", 1)[-1]
        s._donor_spine = donor
        return s

    def games(self, bare=3):
        ks = self.own + [f"cover{i}|xbox series x|s|2023" for i in range(bare)]
        return [{"owned": True, "format": "Physical", "_k": k, "releaseRegion": NA, "title": k,
                 "platform": self.P} for k in ks]

    wait = ShelfTemplateTest.wait

    def test_a_thin_platform_borrows_and_learns(self):
        s = self.shelf()
        s.rows(self.games(), {})
        self.wait(s)
        t = s.spine_templates()[self.P]
        self.assertTrue(t["v"].endswith(".11.2"), t)              # 11 scans, 2 of them yours
        self.assertEqual(len(self.fetched), 9)
        self.assertEqual(s._tmeta[self.P]["lent"], 9)
        # Asked again it neither relearns nor fetches; nor after a restart.
        again = self.shelf()
        again.rows(self.games(), {})
        self.wait(again)
        self.assertEqual(len(self.fetched), 9)
        self.assertEqual(again.spine_templates(), s.spine_templates())

    def test_an_unreachable_cdn_is_asked_again(self):
        s = self.shelf()
        s._donor_spine = lambda d: None                           # every fetch failed
        s.rows(self.games(), {})
        self.wait(s)
        self.assertNotIn(self.P, s._tmeta)                        # not recorded as "none"
        s = self.shelf()
        s.rows(self.games(), {})
        self.wait(s)
        self.assertIn(self.P, s.spine_templates())

    def test_nothing_to_wear_it_or_enough_of_its_own_borrows_nothing(self):
        s = self.shelf()
        s.rows(self.games(bare=0), {})                            # every box is already a scan
        self.wait(s)
        self.assertEqual((self.fetched, s.spine_templates()), ([], {}))
        self.assertEqual(s._lend(self.P, spine_templates.MIN_SCANS), [])
        self.assertEqual(len(s._lend(self.P, 2)), 9)              # all there is, under LEND_TO
        self.assertEqual(len(s._lend(self.P, 7)), 9)
        self.assertEqual(self.shelf(donors=False)._lend(self.P, 2), [])


class EvercadeTest(unittest.TestCase):
    def test_cartridges_by_title(self):
        self.assertEqual(evercade.cart("Activision Collection 1"), {"line": "console", "n": 47})
        self.assertEqual(evercade.cart("The Doom Collection"), {"line": "computer", "n": 11})
        self.assertEqual(evercade.cart("Technos Arcade 1"), {"line": "arcade", "n": 1})   # Technōs
        self.assertEqual(evercade.cart("NeoGeo Arcade 2"), evercade.cart("Neo Geo Arcade 2"))
        self.assertEqual(evercade.cart("Metal Dragon / Life on Mars"), {"line": "console", "n": 42})
        self.assertIsNone(evercade.cart("Some Collection 99"))
        self.assertIsNone(evercade.cart(None))

    def test_only_evercade_rows_carry_one(self):
        with tempfile.TemporaryDirectory() as d:
            s = shelf.Shelf({}, pathlib.Path(d))
            rows = s.rows([{"owned": True, "format": "Physical", "_k": f"{t}|{p.lower()}|2021",
                            "releaseRegion": NA, "title": t, "platform": p}
                           for t, p in (("Rare Collection 1", "Evercade"), ("Rare Collection 1", "Nintendo Switch"),
                                        ("Unreleased Collection 9", "Evercade"))], {})
        self.assertEqual({(r["t"], r["p"]): r.get("cart") for r in rows}, {
            ("Rare Collection 1", "Evercade"): {"line": "console", "n": 48},
            ("Rare Collection 1", "Nintendo Switch"): None,
            ("Unreleased Collection 9", "Evercade"): None,
        })


if __name__ == "__main__":
    unittest.main()
