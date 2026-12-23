#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/cover_regions.py   (run from the repo root, tools/ readable)

src/regions.py is the one region-preference table for covers (#70). Before it there were
four that contradicted each other: resolve_covers.py ranked an unlabelled Cover Project
scan second-best, coverproject_index.py ranked it dead last, GameTDB was US-first for every
copy and its tool kept a third order. This pins the order for representative copies, and
that each consumer really ranks through it rather than through a table of its own.
"""
import importlib.util
import pathlib
import sys
import types
import unittest

import gametdb
import regions

TOOLS = pathlib.Path(__file__).resolve().parent.parent


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def best_first(labels, sheet_region):
    return sorted(labels, key=lambda r: regions.rank(r, sheet_region))


class CanonicalOrderTest(unittest.TestCase):
    def test_north_american_copy(self):
        self.assertEqual(
            best_first(["JP", "", "KR", "BR", "AU", "GB", "CA", "XX", "US", "AS"], "North America"),
            ["US", "CA", "", "GB", "AU", "BR", "JP", "AS", "KR", "XX"])

    def test_blank_and_unknown_sheet_regions_are_north_american(self):
        labels = ["JP", "", "EU", "US", "AU"]
        for sheet in ("", None, "Atlantis"):
            self.assertEqual(best_first(labels, sheet), best_first(labels, "North America"), sheet)

    def test_european_copy(self):
        self.assertEqual(best_first(["US", "JP", "DE", "", "AU", "GB", "EU"], "Europe"),
                         ["GB", "EU", "DE", "", "AU", "US", "JP"])
        # A single European country shops from the European shelf.
        self.assertEqual(regions.rank("EU", "Germany"), regions.rank("EU", "Europe"))

    def test_japanese_and_asian_copies(self):
        self.assertEqual(best_first(["EU", "US", "AS", "", "JP"], "Japan"), ["JP", "", "AS", "US", "EU"])
        self.assertEqual(best_first(["EU", "US", "KR", "JP", "", "TW"], "Asia"),
                         ["TW", "", "JP", "KR", "US", "EU"])
        self.assertEqual(best_first(["US", "JP", "AS", "KR"], "Korea"), ["KR", "AS", "JP", "US"])

    def test_aliases_tie_so_the_source_order_survives(self):
        self.assertEqual(regions.rank("US"), regions.rank("NA"))
        self.assertEqual(regions.rank("GB", "Europe"), regions.rank("UK", "Europe"))
        self.assertEqual(regions.rank("us"), regions.rank("US"))            # case-blind

    def test_unlabelled_sits_between_own_market_and_every_foreign_one(self):
        for sheet in regions.FALLBACK:
            mine = [t for t, (m, _) in regions.TERRITORY.items() if m == sheet]
            foreign = [t for t, (m, _) in regions.TERRITORY.items() if m != sheet]
            for t in mine:
                self.assertLess(regions.rank(t, sheet), regions.rank("", sheet), (sheet, t))
            for t in foreign + ["XX"]:
                self.assertGreater(regions.rank(t, sheet), regions.rank("", sheet), (sheet, t))

    def test_admissible_is_own_market_or_unlabelled(self):
        self.assertTrue(regions.admissible("US", "North America"))
        self.assertTrue(regions.admissible("CA", "North America"))
        self.assertTrue(regions.admissible("", "Japan"))
        self.assertTrue(regions.admissible("GB", "Europe"))
        self.assertFalse(regions.admissible("JP", "North America"))
        self.assertFalse(regions.admissible("US", "Asia"))
        self.assertFalse(regions.admissible("XX", "North America"))

    def test_every_table_is_complete(self):
        markets = set(regions.FALLBACK)
        for m, order in regions.FALLBACK.items():
            self.assertEqual(sorted(order), sorted(markets - {m}), m)
        for t, (m, _) in regions.TERRITORY.items():
            self.assertIn(m, markets, t)
        for sheet, m in regions.SHEET_MARKET.items():
            self.assertIn(m, markets, sheet)
        for folder, t in gametdb.FOLDER_REGION.items():
            self.assertIn(t, regions.TERRITORY, folder)
        for char, folder in gametdb.ID_REGION_DIR.items():
            self.assertIn(folder, gametdb.FOLDER_REGION, char)


class GameTdbServerTest(unittest.TestCase):
    """src/gametdb.py is the one that runs in the app: which disc the drawer shows."""

    def client(self):
        tdb = object.__new__(gametdb.GameTdbClient)          # no dump download, no requests
        tdb._map = {gametdb.title_key("Super Mario Galaxy"): [
            {"id": gid, "region": folder, "title": "Super Mario Galaxy", "year": year,
             "console": "wii", "path": "wii"}
            for gid, folder, year in (("RMGJ01", "JA", 2007), ("RMGP01", "EN", 2007),
                                      ("RMGE01", "US", 2007), ("RMGK01", "KO", 2008))]}
        return tdb

    def pick(self, release_region, year=2007):
        meta = {"platform": "Nintendo Wii", "title": "Super Mario Galaxy", "year": year}
        if release_region is not None:
            meta["releaseRegion"] = release_region
        return self.client().match_meta(meta)["gameId"]

    def test_the_copy_gets_its_own_pressing(self):
        self.assertEqual(self.pick("North America"), "RMGE01")
        self.assertEqual(self.pick(None), "RMGE01")
        self.assertEqual(self.pick("Europe"), "RMGP01")
        self.assertEqual(self.pick("Japan"), "RMGJ01")
        self.assertEqual(self.pick("Asia"), "RMGJ01")       # no Taiwanese pressing: Japan next

    def test_an_agreeing_year_still_beats_the_region(self):
        self.assertEqual(self.pick("North America", year=2008), "RMGK01")


class ToolsRankThroughRegionsTest(unittest.TestCase):
    def test_gametdb_covers_tries_the_copys_own_pressing_first(self):
        tool = load_tool("gametdb_covers")
        self.assertFalse(hasattr(tool, "REGION_PREF"))
        index = {gametdb.title_key("Super Mario Galaxy"): {"J": "RMGJ01", "E": "RMGE01", "P": "RMGP01"}}
        for sheet, first in (("North America", "US/RMGE01"), ("Europe", "EN/RMGP01"),
                             ("Japan", "JA/RMGJ01"), ("Korea", "JA/RMGJ01"), ("", "US/RMGE01")):
            asked = []
            tool.exists = lambda url: asked.append(url) or False
            tool.resolve({"platform": "Nintendo Wii", "title": "Super Mario Galaxy",
                          "releaseRegion": sheet}, index)
            self.assertTrue(asked[0].endswith(f"/coverfullHQ/{first}.png"), (sheet, asked))
            self.assertEqual(len(asked), 3)              # foreign pressings remain a fallback

    def test_coverproject_index_stores_lists_in_canonical_order(self):
        tool = load_tool("coverproject_index")
        self.assertFalse(hasattr(tool, "REGION_RANK"))
        cdn = "https://coverproject.sfo2.cdn.digitaloceanspaces.com"
        rows = [["original"]] + [[f"{cdn}/{u}"] for u in (
            "nes/nes.supermariobros_JP.1.jpg",
            "nes/nes_supermariobros.jpg",                 # legacy key: no region label
            "nes/nes.supermariobros_EU.2.jpg",
            "nes/nes.supermariobros_US.3.jpg")]
        import json
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(rows, f)
            f.flush()
            idx = tool.build(pathlib.Path(f.name))
        got = [c["region"] for c in idx["covers"]["nes"]["supermariobros"]]
        self.assertEqual(got, ["US", "", "EU", "JP"])

    def test_resolve_covers_refuses_foreign_boxes_and_ranks_the_rest(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed (the image has it)")
        if "requests" not in sys.modules:
            try:
                import requests  # noqa: F401
            except ImportError:                          # shelf imports it; resolve() never calls it
                sys.modules["requests"] = types.ModuleType("requests")
        sys.path.insert(0, str(TOOLS))
        tool = load_tool("resolve_covers")
        self.assertFalse(hasattr(tool, "REGION_RANK"))
        cands = [{"url": f"https://cdn/x_{r or 'none'}.jpg", "region": r}
                 for r in ("JP", "", "CA", "EU", "GB", "US", "DE")]
        idx = {"super_nintendo": {"supermarioworld": cands}}

        def asked_for(sheet):
            asked = []
            tool.get = lambda url, timeout=60: asked.append(url) or None
            tool.resolve({"platform": "SNES", "title": "Super Mario World", "releaseRegion": sheet},
                         idx, [0.0])
            # Each candidate is tried as a thumbnail, then full size: keep the full-size asks.
            return [u.rsplit("_", 1)[-1].split(".")[0] for u in asked if "_thumb" not in u]

        self.assertEqual(asked_for("North America"), ["US", "CA", "none"])
        self.assertEqual(asked_for("Europe"), ["EU", "GB", "DE", "none"])
        self.assertEqual(asked_for("Japan"), ["JP", "none"])
        self.assertEqual(asked_for("Asia"), ["none"])


if __name__ == "__main__":
    unittest.main()
