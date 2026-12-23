#!/usr/bin/env python3
"""One platform key (src/platforms.py), and the shelf's case table read through it.

Every per-platform table used to fold spellings its own way. src/shelf.py carried
"Super Nintendo Entertainment System" and "SNES" as two rows of FALLBACK_CASE and a
lowercased copy of the table for match keys. Now platform_key() is the only fold,
and FALLBACK_CASE has one row per sheet platform. This pins three things:

  1. platform_key() is the identity on every sheet platform, in any case, and an
     alias can never shadow one.
  2. case_mm() gives every input it can actually receive the same case as before
     (the table and lookup from before the change are frozen below). Those inputs are
     the sheet's platform names, as a row carries them and lowercased as a match key
     carries them. The live /api/data on 2026-12-23 had 164 distinct platform strings
     across Games, Completed and On Order, exactly the 164 ExcelPlatform values, so
     enumerating the enum covers the live library. The spellings that only now fold
     (they reached the generic DVD case before) are listed in NEWLY_FOLDED, so a
     change there is a visible decision.
  3. The match-key path in Shelf._ss_fetch picks the same case as before for every
     platform, and now reads "Xbox Series X|S" out of a key whole.

Run:  PYTHONPATH=src python3 tools/tests/platform_keys.py
      (CI runs it in the app image; its deps are stubbed only where missing.)
"""

import importlib.util
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for cand in (os.path.join(ROOT, "src"), "/app/src"):
    if os.path.isdir(cand):
        sys.path.insert(0, cand)
        break


def _stub(name, **attrs):
    """A stand-in ONLY if the real module isn't installed (the workspace pod)."""
    if name in sys.modules or importlib.util.find_spec(name) is not None:
        return
    sys.modules[name] = types.SimpleNamespace(**attrs)


class _Anything:
    def __getattr__(self, _):
        return lambda *a, **k: None


_stub("requests", Session=object, get=None, RequestException=Exception)
_stub("unidecode", unidecode=lambda s: s)
_stub("edit_distance", SequenceMatcher=object)
_stub("roman", fromRoman=lambda s: 0, InvalidRomanNumeralError=ValueError)
if importlib.util.find_spec("PIL") is None:
    pil = types.ModuleType("PIL")
    for sub in ("Image", "ImageFilter", "ImageOps"):
        setattr(pil, sub, _Anything())
        sys.modules["PIL." + sub] = getattr(pil, sub)
    sys.modules["PIL"] = pil

import shelf                                                  # noqa: E402
from constants import PLATFORM_NAMES                           # noqa: E402
from excel_game import ExcelPlatform                           # noqa: E402
from platforms import (PLATFORM_ALIASES, platform_key,         # noqa: E402
                       platform_of_match_key)

SHEET = [p.value for p in ExcelPlatform]

# ---- frozen: src/shelf.py's table and lookup before platform_key() ----------
OLD_FALLBACK_CASE = {
    "Super Nintendo Entertainment System": (191, 133, 33),
    "Nintendo Entertainment System": (127, 178, 25),
    "Nintendo 64": (190, 133, 33),
    "Sega Genesis": (133, 184, 28),
    "Nintendo GameCube": (125, 175, 15),
    "Sega Dreamcast": (140, 190, 15),
    "PlayStation": (142, 125, 10),
    "Sega Saturn": (142, 125, 10),
    "PlayStation 2": (135, 190, 14),
    "Nintendo Wii": (135, 190, 14),
    "Xbox": (135, 190, 14),
    "Xbox 360": (135, 190, 14),
    "Nintendo Wii U": (135, 190, 14),
    "PlayStation 3": (135, 171, 14),
    "PlayStation 4": (135, 171, 14),
    "PlayStation 5": (135, 171, 14),
    "Xbox One": (135, 171, 14),
    "Xbox Series X|S": (135, 171, 14),
    "Nintendo Switch": (105, 170, 11),
    "Nintendo Switch 2": (105, 170, 11),
    "Nintendo 3DS": (122, 137, 12),
    "New Nintendo 3DS": (122, 137, 12),
    "Nintendo DS": (125, 137, 12),
    "PlayStation Vita": (105, 137, 12),
    "PlayStation Portable": (105, 170, 14),
    "Nintendo Game Boy Advance": (125, 125, 20),
    "Nintendo Game Boy": (125, 125, 20),
    "Nintendo Game Boy Color": (125, 125, 20),
    "SNES": (191, 133, 33),
    "NES": (127, 178, 25),
    "Genesis": (133, 184, 28),
    "Game Boy": (125, 125, 20),
    "Game Boy Color": (125, 125, 20),
    "Game Boy Advance": (125, 125, 20),
    "GameCube": (125, 175, 15),
    "Wii": (135, 190, 14),
    "Wii U": (135, 190, 14),
    "Dreamcast": (140, 190, 15),
    "Saturn": (142, 125, 10),
    "PSP": (105, 170, 14),
    "PS Vita": (105, 137, 12),
    "3DO": (142, 125, 10),
}
OLD_DEFAULT = (135, 190, 14)
_OLD_LC = {k.lower(): v for k, v in OLD_FALLBACK_CASE.items()}


def old_case_mm(platform):
    if platform in OLD_FALLBACK_CASE:
        return OLD_FALLBACK_CASE[platform]
    return _OLD_LC.get((platform or "").strip().lower(), OLD_DEFAULT)


def old_ss_plat(key):
    return key.rsplit("#", 1)[0].split("|")[1] if "|" in key else ""


# Spellings that got the generic case before and now get their platform's. All of them
# are spellings the OTHER feature tables used to accept (the spine table, the media
# table, constants.PLATFORM_NAMES); none is a sheet name, so no row or match key spells
# a platform this way.
# ("ps2" folds too, but the PS2 case IS the default, so its answer doesn't move.)
NEWLY_FOLDED = {
    "super nintendo", "switch", "switch 2", "n64", "3ds", "ds", "nds", "playstation 1",
    "ps1", "psx", "ps one", "ps3", "ps4", "ps5", "vita", "xbox series x",
    "xbox series s", "xbox series", "mega drive", "sega mega drive",
}


def every_input():
    """Every platform spelling we can enumerate: the sheet's (as cells and as match keys
    spell them), constants.PLATFORM_NAMES' aliases, and every key any table used."""
    out = set()
    for v in SHEET:
        out |= {v, v.lower(), v.upper(), f"  {v} "}
    for aliases in PLATFORM_NAMES.values():
        out |= set(aliases)
    out |= set(OLD_FALLBACK_CASE) | set(PLATFORM_ALIASES)
    out |= {"", None, "Not A Platform"}
    return out


class PlatformKey(unittest.TestCase):
    def test_identity_on_sheet_names(self):
        for v in SHEET:
            for spelling in (v, v.lower(), v.upper(), f" {v}  "):
                self.assertEqual(platform_key(spelling), v, spelling)

    def test_aliases_name_one_sheet_platform(self):
        folds = {v.lower() for v in SHEET}
        for alias, target in PLATFORM_ALIASES.items():
            self.assertEqual(alias, alias.lower().strip(), alias)
            self.assertIn(target, SHEET, alias)
            self.assertNotIn(alias, folds, f"{alias!r} shadows a sheet platform")
            self.assertEqual(platform_key(alias.title()), target, alias)

    def test_unknown_passes_through(self):
        self.assertEqual(platform_key("  Not A Platform "), "Not A Platform")
        self.assertIsNone(platform_key(None))
        self.assertEqual(platform_key(""), "")

    def test_case_table_is_keyed_by_sheet_names(self):
        for k in shelf.FALLBACK_CASE:
            self.assertIn(k, SHEET, k)


class CaseUnchanged(unittest.TestCase):
    def test_every_input(self):
        changed = {}
        inputs = every_input()
        for p in inputs:
            old, new = old_case_mm(p), shelf.case_mm(p)
            if old != new:
                changed[p] = (old, new)
                # Only the listed spellings may move, only off the default, and only
                # onto the case of the platform they name.
                self.assertIn(p, NEWLY_FOLDED, f"{p!r}: {old} -> {new}")
                self.assertEqual(old, OLD_DEFAULT, p)
                self.assertEqual(new, shelf.FALLBACK_CASE[platform_key(p)], p)
        self.assertEqual(set(changed), NEWLY_FOLDED)
        print(f"\n  case_mm: {len(inputs)} spellings, {len(changed)} newly folded, "
              f"0 changed on the {len(SHEET)} sheet platforms")

    def test_sheet_platforms_and_match_keys_exactly(self):
        for v in SHEET:
            self.assertEqual(shelf.case_mm(v), old_case_mm(v), v)
            self.assertEqual(shelf.case_mm(v.lower()), old_case_mm(v.lower()), v)

    def test_match_key_path(self):
        from matchkey import match_key_for
        for v in SHEET:
            key = match_key_for("Chrono Trigger", v, 1995) + "#Japan"
            plat = platform_of_match_key(key)
            self.assertEqual(platform_key(plat), v, key)
            old_plat = old_ss_plat(key)
            old_known = old_plat.lower() in _OLD_LC
            new_known = platform_key(plat) in shelf.FALLBACK_CASE
            if v == "Xbox Series X|S":
                # The old split stopped at the "|" inside the name; the fix reads it
                # whole. data/screenscraper.json has no Xbox Series box (ScreenScraper
                # has no system id for it), so nothing on the live shelf moves.
                self.assertEqual(old_plat, "xbox series x")
                self.assertFalse(old_known)
                self.assertTrue(new_known)
                continue
            self.assertEqual(plat, old_plat, key)
            self.assertEqual(new_known, old_known, key)
            if new_known:
                self.assertEqual(shelf.case_mm(plat), old_case_mm(old_plat), key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
