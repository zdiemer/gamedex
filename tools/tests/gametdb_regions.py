#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/gametdb_regions.py

GameTDB files its art under language/region folders, and Japan is JA, not JP (PAL is EN,
not EU). tools/gametdb_covers.py once kept its own region table with JP, so every Japanese
pressing 404'd and was silently skipped while the server's table said JA. Both now come
from src/gametdb.py; this pins the folders and that the tool really uses them.
"""
import importlib.util
import pathlib
import unittest

import gametdb

TOOL = pathlib.Path(__file__).resolve().parent.parent / "gametdb_covers.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("gametdb_covers", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RegionFolderTest(unittest.TestCase):
    def test_folders_are_languages_not_countries(self):
        self.assertEqual(gametdb.ID_REGION_DIR["J"], "JA")
        self.assertEqual(gametdb.ID_REGION_DIR["P"], "EN")
        self.assertEqual(gametdb.ID_REGION_DIR["E"], "US")

    def test_xml_and_id_tables_agree(self):
        for xml_region, id_char in (("NTSC-U", "E"), ("NTSC-J", "J"), ("PAL", "P"), ("NTSC-K", "K")):
            self.assertEqual(gametdb._REGION_DIR[xml_region], gametdb.ID_REGION_DIR[id_char], xml_region)

    def test_server_builds_ja_urls_for_a_japanese_disc(self):
        tdb = object.__new__(gametdb.GameTdbClient)           # no dump download, no requests
        tdb._map = {gametdb.title_key("Super Mario Galaxy"): [{
            "id": "RMGJ01", "region": gametdb._REGION_DIR["NTSC-J"], "title": "Super Mario Galaxy",
            "year": 2007, "console": "wii", "path": "wii"}]}
        hit = tdb.match_meta({"platform": "Nintendo Wii", "title": "Super Mario Galaxy", "year": 2007})
        for kind, url in (("disc", hit["disc"]), ("cover", hit["cover"]), ("coverfullHQ", hit["coverFull"])):
            self.assertEqual(url, f"https://art.gametdb.com/wii/{kind}/JA/RMGJ01.png")

    def test_tool_uses_the_shared_tables_and_asks_for_ja(self):
        tool = load_tool()
        self.assertIs(tool.REGION_FOLDER, gametdb.ID_REGION_DIR)
        asked = []

        def exists(url):
            asked.append(url)
            return "/JA/" in url

        tool.exists = exists
        index = {gametdb.title_key("Super Mario Galaxy"): {"J": "RMGJ01", "E": "RMGE01"}}
        hit = tool.resolve({"platform": "Nintendo Wii", "title": "Super Mario Galaxy",
                            "releaseRegion": "Japan"}, index)
        self.assertEqual(asked[0], "https://art.gametdb.com/wii/coverfullHQ/JA/RMGJ01.png")
        self.assertEqual(hit["region"], "JA")
        self.assertEqual(hit["url"], asked[0])


if __name__ == "__main__":
    unittest.main()
