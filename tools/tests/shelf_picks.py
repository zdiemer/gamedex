#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/shelf_picks.py

The art slots (shelf.py set_pick / clear_pick / art / printings): one face of one box chosen
by hand. Pins that a pick beats every other source in face(), a whole-box upload included;
that a picked front re-derives the stand-in spine and back and becomes the game's cover;
that every change gives the faces a new address, even after the last pick is removed; that
the shelf row reports picks so a cover-only box starts asking for faces; and that another
ScreenScraper printing is looked up once and fetched by its own ref.
"""
import io
import json
import pathlib
import tempfile
import unittest

from PIL import Image

import shelf

KEY = "chronotrigger|super nintendo|1995#North America"
MK = KEY.rsplit("#", 1)[0]


def png(color, size=(200, 280)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def color_of(raw):
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB").getpixel((im.width // 2, im.height // 2))


def near(a, b, tol=12):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class FakeSS:
    """ScreenScraper without the network: each media name has a colour."""
    enabled = True

    def __init__(self):
        self.calls = []

    def usable(self):
        return True

    def fetch(self, ref, max_px=800):
        self.calls.append(ref["media"])
        return png({"box-2D(us)": (200, 0, 0), "box-2D-back(us)": (0, 200, 0),
                    "box-2D-side(us)": (0, 0, 200), "box-2D(jp)": (200, 200, 0),
                    "box-2D-side(jp)": (0, 200, 200)}.get(ref["media"], (90, 90, 90)),
                   (40, 280) if "side" in ref["media"] else (200, 280))

    def game_by_id(self, systeme_id, game_id):
        self.calls.append(f"jeuInfos:{game_id}")
        mk = lambda t, r: {"type": t, "region": r,
                           "url": f"https://x/api2/mediaJeu.php?systemeid=4&jeuid=9&media={t}({r})"}
        return {"medias": [mk("box-2D", "us"), mk("box-2D", "jp"), mk("box-2D-side", "us"),
                           mk("box-2D-side", "jp"), mk("box-2D-back", "us"), mk("wheel", "us")]}

    def media_ref(self, media):
        from screenscraper import ScreenScraper
        return ScreenScraper.media_ref(self, media)


def ss_manifest():
    ref = lambda m: {"media": m, "format": "png", "systemeid": "4", "jeuid": "9",
                     "region": m.split("(")[1][:-1]}
    return {"games": {KEY: {"jeuid": "9", "systemeid": 4, "region": "us", "regionMatch": True,
                            "faces": {"front": ref("box-2D(us)"), "back": ref("box-2D-back(us)"),
                                      "spine": ref("box-2D-side(us)")}}}}


class PicksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.ss = FakeSS()
        self.s = shelf.Shelf({}, self.dir, screenscraper=ss_manifest(), ss_client=self.ss)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pick_beats_every_source(self):
        self.assertTrue(near(color_of(self.s.face(KEY, "front")), (200, 0, 0)))
        # A whole-box upload: front blue.
        self.s.set_cover(KEY, png((0, 0, 255)), kind="front", platform="SNES")
        self.assertTrue(near(color_of(self.s.face(KEY, "front")), (0, 0, 255)))
        # A picked front beats it.
        self.s.set_pick(KEY, "front", "upload", png((255, 255, 255)))
        self.assertTrue(near(color_of(self.s.face(KEY, "front")), (255, 255, 255)))
        self.assertEqual(self.s.picks(KEY)["front"], {"from": "upload", "label": "Your upload"})
        # Back on automatic: the upload again.
        self.assertTrue(self.s.clear_pick(KEY, "front"))
        self.assertTrue(near(color_of(self.s.face(KEY, "front")), (0, 0, 255)))
        self.assertFalse(self.s.clear_pick(KEY, "front"))

    def test_picked_front_rederives_stand_ins(self):
        # A front-only upload made its own spine and back; a picked front must replace them.
        self.s = shelf.Shelf({}, self.dir)
        self.s.set_cover(KEY, png((0, 0, 255)), kind="front", platform="SNES")
        self.s.set_pick(KEY, "front", "upload", png((230, 30, 30)))
        spine = color_of(self.s.face(KEY, "spine"))
        self.assertGreater(spine[0], spine[2], spine)              # the new front's red, not the upload's blue
        self.s.set_pick(KEY, "back", "synth")
        back = color_of(self.s.face(KEY, "back"))
        self.assertGreater(back[0], back[2], back)                 # blurred, darkened red
        self.s.set_pick(KEY, "front", "upload", png((10, 10, 10)))
        self.assertLess(sum(color_of(self.s.face(KEY, "back"))), 60)   # re-made from the new front

    def test_versions_only_go_up(self):
        self.assertIsNone(self.s._uv(KEY))
        self.s.set_pick(KEY, "spine", "synth")
        v1 = self.s._uv(KEY)
        self.s.clear_pick(KEY, "spine")
        v2 = self.s._uv(KEY)
        self.assertNotEqual(v1, v2)
        self.assertIsNotNone(v2)                 # the counter outlives the last pick
        self.assertEqual(json.loads((self.dir / "uploads" / "picks.json").read_text())[KEY]["faces"], {})
        # …and survives a restart.
        again = shelf.Shelf({}, self.dir, screenscraper=ss_manifest(), ss_client=self.ss)
        self.assertEqual(again._uv(KEY), v2)

    def test_rows_report_picks(self):
        game = {"title": "Chrono Trigger", "platform": "SNES", "owned": True, "format": "Physical",
                "_k": MK, "releaseRegion": "North America"}
        plain = shelf.Shelf({}, self.dir)
        row = plain.rows([game], {MK: {"cover": "abc"}})[0]
        self.assertEqual((row["src"], row["picks"], row["spineReal"]), ("cover", {}, False))
        plain.set_pick(KEY, "front", "upload", png((1, 2, 3)))
        plain.set_pick(KEY, "spine", "upload", png((4, 5, 6), (30, 280)))
        row = plain.rows([game], {MK: {"cover": "abc"}})[0]
        self.assertEqual(row["picks"], {"front": "upload", "spine": "upload"})
        self.assertTrue(row["spineReal"])
        self.assertTrue(row["uv"])
        # A picked front is the game's cover everywhere.
        self.assertIn(MK, plain.uploaded_covers())
        self.assertIsNotNone(plain.upload_front(MK))
        plain.set_pick(KEY, "spine", "synth")
        self.assertFalse(plain.rows([game], {})[0]["spineReal"])

    def test_art_describes_slots(self):
        art = self.s.art(KEY, "SNES", {"url": "api/img?u=x", "label": "IGDB"})
        front = art["faces"]["front"]
        self.assertEqual(front["now"], {"from": "ss", "label": "ScreenScraper · US"})
        self.assertEqual([o["from"] for o in front["options"]], ["ss", "cover"])
        self.assertTrue(front["printings"])
        self.assertEqual([o["from"] for o in art["faces"]["spine"]["options"]], ["ss", "synth"])
        self.assertEqual([o["from"] for o in art["faces"]["back"]["options"]], ["ss", "synth"])
        self.assertEqual(art["scan"]["from"], "none")
        # Picking the game's cover for the front.
        self.s.set_pick(KEY, "front", "cover", png((9, 9, 9)), label="IGDB")
        self.assertEqual(self.s.art(KEY, "SNES")["faces"]["front"]["now"],
                         {"from": "cover", "label": "IGDB", "picked": True})

    def test_other_printings(self):
        got = self.s.printings(KEY, "front")
        self.assertEqual([(p["region"], p["current"]) for p in got], [("us", True), ("jp", False)])
        self.s.printings(KEY, "spine")
        self.assertEqual(self.ss.calls.count("jeuInfos:9"), 1)       # looked up once per box
        jp = next(p for p in self.s.printings(KEY, "spine") if p["region"] == "jp")
        self.s.set_pick(KEY, "spine", "printing:" + jp["id"])
        self.assertTrue(near(color_of(self.s.face(KEY, "spine")), (0, 200, 200)))
        self.assertEqual(self.s.picks(KEY)["spine"], {"from": "printing", "label": "ScreenScraper · JP"})
        # Fetched once, then kept.
        n = self.ss.calls.count("box-2D-side(jp)")
        self.s.option_image(KEY, "spine", "printing:" + jp["id"])
        self.assertEqual(self.ss.calls.count("box-2D-side(jp)"), n)

    def test_refusals(self):
        with self.assertRaises(ValueError):
            self.s.set_pick(KEY, "front", "synth")
        with self.assertRaises(ValueError):
            self.s.set_pick(KEY, "lid", "upload", png((0, 0, 0)))
        with self.assertRaises(ValueError):
            self.s.set_pick(KEY, "front", "elsewhere")
        with self.assertRaises(LookupError):
            self.s.set_pick(KEY, "front", "wrap")          # no Cover Project wrap for this box
        self.assertIsNone(self.s.printings("nothing|here|1990#", "front"))


if __name__ == "__main__":
    unittest.main()
