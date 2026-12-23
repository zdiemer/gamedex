#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/coverproject_keys.py   (run from the repo root)

tools/coverproject_index.py turns the Internet Archive's list of Cover Project CDN objects
into data/coverproject.json. Its legacy-key pattern used to start matching at the CDN
HOSTNAME whenever the platform directory had an underscore in it, so super_nintendo,
nintendo_64, every playstation_* and sega_* and xbox_360 had no legacy keys at all (#108).
This pins the parse on real archived keys, with and without an underscore in the directory.
"""
import importlib.util
import json
import pathlib
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parent.parent
CDN = "https://coverproject.sfo2.cdn.digitaloceanspaces.com"


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool("coverproject_index")


def index_of(keys):
    """Build the index from a CDX response holding exactly these object keys."""
    rows = [["original"]] + [[f"{CDN}/{k}"] for k in keys]
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(rows, f)
        f.flush()
        return tool.build(pathlib.Path(f.name))["covers"]


# Real keys from the archive's CDX listing: (key, directory, slug, region).
LEGACY = [
    # Directories without an underscore: these always parsed.
    ("nes/nes_supermariobros.jpg", "nes", "supermariobros", ""),
    ("3do/3do_20thcenturyalmanac_au.jpg", "3do", "20thcenturyalmanac", "AU"),
    ("genesis/megadrive_alien3_eu.jpg", "genesis", "alien3", "EU"),
    ("dreamcast/dc_sonicadventure_2.jpg", "dreamcast", "sonicadventure", ""),
    # Directories with one: these were all lost.
    ("super_nintendo/snes_equinox.jpg", "super_nintendo", "equinox", ""),
    ("super_nintendo/snes_utopia_de.jpg", "super_nintendo", "utopia", "DE"),
    ("nintendo_64/n64_perfectdark_2_eu_thumb.jpg", "nintendo_64", "perfectdark", "EU"),
    ("playstation_1/ps_breathoffireiii_10.jpg", "playstation_1", "breathoffireiii", ""),
    ("playstation_2/ps2_finalfantasyx2_jp_thumb.jpg", "playstation_2", "finalfantasyx2", "JP"),
    ("playstation_3/PS3_callofdutyworldatwar_2.jpg", "playstation_3", "callofdutyworldatwar", ""),
    ("sega_cd/segacd_spiderman.jpg", "sega_cd", "spiderman", ""),
    ("sega_saturn/saturn_astal.jpg", "sega_saturn", "astal", ""),
    ("sega_master_system/sms_shinobi_br_thumb.jpg", "sega_master_system", "shinobi", "BR"),
    ("xbox_360/x360_spiderman3_3_eu_thumb.jpg", "xbox_360", "spiderman3", "EU"),
    ("nintendo_switch/switch_bindingofisaacafterbirthplus.jpg", "nintendo_switch",
     "bindingofisaacafterbirthplus", ""),
    ("atari_2600/a2600_spaceinvaders_3.jpg", "atari_2600", "spaceinvaders", ""),
    # Region labels that are not src/regions.py codes as spelled, or are left implicit.
    ("xbox_360/x360_fable2_gb_thumb.jpg", "xbox_360", "fable2", "GB"),
    ("game_gear/gg_bonkers_none.jpg", "game_gear", "bonkers", ""),
]


class LegacyKeyTest(unittest.TestCase):
    def test_the_pattern_reads_the_directory_not_the_host(self):
        for key, plat, _, _ in LEGACY:
            m = tool.LEGACY.search(f"{CDN}/{key}")
            self.assertIsNotNone(m, key)
            self.assertEqual(m.group(1), plat, key)
            self.assertNotIn("/", m.group(3), key)

    def test_real_keys_index_under_their_platform_and_slug(self):
        covers = index_of(k for k, _, _, _ in LEGACY)
        for key, plat, slug, region in LEGACY:
            full = f"{CDN}/{key}".replace("_thumb.", ".")
            self.assertIn({"url": full, "region": region}, covers.get(plat, {}).get(slug, []), key)

    def test_a_thumbnail_and_its_full_size_scan_are_one_candidate(self):
        covers = index_of(["playstation_2/ps2_finalfantasyx2_jp.jpg",
                           "playstation_2/ps2_finalfantasyx2_jp_thumb.jpg"])
        self.assertEqual(covers["playstation_2"]["finalfantasyx2"],
                         [{"url": f"{CDN}/playstation_2/ps2_finalfantasyx2_jp.jpg", "region": "JP"}])


class CurrentKeyTest(unittest.TestCase):
    def test_current_keys_still_parse_beside_legacy_ones(self):
        covers = index_of(["nintendo_switch/nintendo_switch.minecraft_US.16417709761199348971.jpg",
                           "playstation_2/playstation_2.okami_FR.16373137881089935178_thumb.jpg",
                           "playstation_2/ps2_okami.jpg"])
        self.assertEqual(covers["nintendo_switch"]["minecraft"][0]["region"], "US")
        # Best-first for a North American copy: the unlabelled legacy scan, then France.
        self.assertEqual([c["region"] for c in covers["playstation_2"]["okami"]], ["", "FR"])


class NotIndexedTest(unittest.TestCase):
    def test_labels_lone_backs_and_misfiled_keys_are_left_out(self):
        covers = index_of([
            "nintendo_64/label_n64_007goldeneye_eu.jpg",       # a cart label, word leading
            "nintendo_64/n64_papermario_label_thumb.jpg",
            "dreamcast/dc_18wheeler_rear.jpg",                  # the back insert alone
            "turbografx_16/tg16_youkaidouchuuki_back_jp.jpg",
            # A current key filed under another platform's directory: not this platform's,
            # and its opaque digits must not end up in a slug.
            "windows/xbox_360.grandtheftautov_.1635808277225502674.jpg",
            "super_nintendo/super_nintendo.1_empty2_US.16308142771912474297.jpg",
        ])
        self.assertEqual(covers, {})


if __name__ == "__main__":
    unittest.main()
