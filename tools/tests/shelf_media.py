#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/shelf_media.py

The physical media's cut-outs (shelf.py _clean_cutout, Shelf.clean_media). ScreenScraper's
renders carry a haze of near-zero alpha over what should be empty canvas; the browser stacks
masked layers to give a medium thickness, so the haze compounded into a grey square round
every disc. Pins that the haze is floored to nothing, that the object is then trimmed to, that
a soft edge above the floor survives, and that the stored media are cleaned once, in place,
without rewriting the ones that were already clean.
"""
import pathlib
import tempfile
import unittest

from PIL import Image

import shelf


def hazy_disc(size=100, haze=4):
    """A 60px opaque square in a 100px canvas, the canvas hazed at `haze` alpha, with a
    soft ring (alpha 90) one pixel round the object."""
    im = Image.new("RGBA", (size, size), (200, 200, 200, haze))
    for x in range(19, 81):
        for y in range(19, 81):
            im.putpixel((x, y), (200, 200, 200, 90))
    for x in range(20, 80):
        for y in range(20, 80):
            im.putpixel((x, y), (180, 120, 40, 255))
    return im


class CleanCutoutTest(unittest.TestCase):
    def test_haze_floored_and_trimmed(self):
        out = shelf._clean_cutout(hazy_disc())
        self.assertEqual(out.size, (62, 62))                  # the object and its soft edge
        a = out.getchannel("A")
        self.assertEqual(a.getpixel((0, 0)), 90)              # soft edge kept
        self.assertEqual(a.getpixel((31, 31)), 255)
        self.assertFalse(any(a.histogram()[1:shelf.MEDIA_ALPHA_FLOOR + 1]))

    def test_haze_above_floor_is_object(self):
        out = shelf._clean_cutout(hazy_disc(haze=shelf.MEDIA_ALPHA_FLOOR + 1))
        self.assertEqual(out.size, (100, 100))

    def test_hazy(self):
        self.assertTrue(shelf._hazy(hazy_disc()))
        self.assertFalse(shelf._hazy(shelf._clean_cutout(hazy_disc())))
        self.assertFalse(shelf._hazy(Image.new("RGB", (10, 10))))


class CleanMediaTest(unittest.TestCase):
    def test_sweeps_once_in_place(self):
        with tempfile.TemporaryDirectory() as d:
            s = shelf.Shelf({}, pathlib.Path(d))
            sd = pathlib.Path(d) / "screenscraper"
            sd.mkdir(parents=True, exist_ok=True)
            hazy = sd / "a|disc|2003#NA.media.webp"
            clean = sd / "b|card|2017#NA.media.webp"
            hazy_disc().save(hazy, "WEBP", lossless=True)
            shelf._clean_cutout(hazy_disc()).save(clean, "WEBP", lossless=True)
            before = clean.stat().st_mtime_ns

            self.assertEqual(s.clean_media(), 1)
            with Image.open(hazy) as im:
                self.assertFalse(shelf._hazy(im))
                self.assertLess(im.size[0], 70)
            self.assertEqual(clean.stat().st_mtime_ns, before)   # untouched
            self.assertEqual((sd / ".media-clean").read_text(), shelf.MEDIA_CLEAN_VERSION)

            hazy_disc().save(hazy, "WEBP", lossless=True)        # stamped: not again
            self.assertEqual(s.clean_media(), 0)


if __name__ == "__main__":
    unittest.main()
