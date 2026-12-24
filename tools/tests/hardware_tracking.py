#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/hardware_tracking.py

Consoles and accessories (#142, src/hardware.py). Pins:

- Gameye's system and accessory records parse into candidates (id, kind, platform, region,
  image, dollar prices) from both answer shapes, search and by id, using captured
  fixtures; image paths that aren't one are refused; a pasted link yields its id;
- search asks the right category, through the client's one limiter;
- storage round-trips: custom items with a dated manual value and its history, linking
  (which replaces the manual value), unlinking (which brings it back), delete;
- value: condition and quantity, box and manual on a loose item, and only Gameye-valued
  items in the total;
- the price refresh keeps old prices on a failure and never writes over a re-link;
- the daily snapshot records hardware beside the game total and leaves that total
  exactly as it was, including on a value_history table from before hardware existed;
- the value loop re-prices hardware only after the game scrape has drained;
- the API: anyone reads, only the owner writes or searches Gameye, links are fetched
  server-side, and validation holds;
- PC hardware (#143): builds and parts round-trip, a part moves between builds and
  spares with each move logged, a build is deleted either way (parts to spares, or
  with it), parts are never on Gameye and never in a total or the value snapshot, and
  tables from before PC parts are migrated.

The API block is cut out of app.py by its markers and run against a fresh FastAPI app,
with requests sent straight through ASGI (no httpx in the image, so no TestClient).
"""
import asyncio
import json
import os
import sqlite3
import tempfile
import sys
import threading
import types
import unittest
from pathlib import Path
from typing import Annotated
from unittest import mock

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

import gameye
import hardware
from enrich import Enricher

_HERE = Path(__file__).resolve().parent
FIX = json.loads((_HERE / "fixtures" / "gameye_hardware.json").read_text())
_ROOT = _HERE.parent.parent
APP_PY = _ROOT / "src" / "app.py" if (_ROOT / "src" / "app.py").exists() else Path("/app/src/app.py")
PLATFORMS = {p["id"]: p["name"] for p in FIX["platforms"]["platforms"]}


def record(section, i):
    return gameye.hardware_record(FIX[section]["records"][i], PLATFORMS)


class FakeResponse:
    def __init__(self, body, status=200):
        self._body, self.status_code = body, status

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class ParsingTest(unittest.TestCase):
    def test_system_record(self):
        c = record("systems", 2)
        self.assertEqual(c["id"], 82487)
        self.assertEqual(c["kind"], "console")
        self.assertEqual(c["title"], "Nintendo 64 System")
        self.assertEqual(c["platform"], "Nintendo 64")
        self.assertEqual(c["region"], "Japan")
        self.assertEqual(c["year"], 1996)
        self.assertEqual(c["url"], "https://www.gameye.app/encyclopedia/82487")
        self.assertTrue(c["image"].startswith("art_front/3/") and c["image"].endswith(".webp"))
        self.assertEqual(c["prices"], {"priceLoose": 85.38, "priceCib": 249.99, "priceNew": 675.0,
                                       "priceManual": 13.46, "priceBox": 100.0})

    def test_accessory_records(self):
        c = record("accessories", 0)
        self.assertEqual((c["kind"], c["region"], c["platform"]), ("accessory", "North America", "Nintendo 64"))
        self.assertIsNone(record("accessories", 1)["prices"]["priceManual"])     # 0 cents = no price
        grey = record("accessories", 2)
        self.assertIsNone(grey["prices"])                                       # Gameye has no price
        self.assertEqual(grey["note"], "Nintendo 64 Controller (Grey)")

    def test_item_answer_matches_the_search_hit(self):
        by_id = gameye.hardware_record(FIX["item"], PLATFORMS)
        hit = record("systems", 2)
        for k in ("id", "kind", "title", "platform", "region", "year", "image", "prices", "url"):
            self.assertEqual(by_id[k], hit[k], k)

    def test_games_and_strangers_are_not_hardware(self):
        game = dict(FIX["systems"]["records"][0], category_id=0)
        self.assertIsNone(gameye.hardware_record(game, PLATFORMS))
        self.assertIsNone(gameye.hardware_record({"category_id": 1}, PLATFORMS))

    def test_image_paths(self):
        self.assertEqual(gameye.image_url("art_front/3/a-b_c.webp"),
                         "https://dt.gameye.app/data/streaming/images/items/v1/thumbs/med/art_front/3/a-b_c.webp")
        for bad in ("../x.webp", "a/../b.webp", "/abs.webp", "a.svg", "a.webp?x=1", "", None, 5,
                    "https://evil/x.webp", "a//b.webp"):
            self.assertIsNone(gameye.image_url(bad), bad)
        rec = dict(FIX["systems"]["records"][0], image={"File": "../../etc/passwd.png"})
        self.assertIsNone(gameye.hardware_record(rec, PLATFORMS)["image"])

    def test_pasted_links(self):
        self.assertEqual(gameye.item_id_from_url("https://www.gameye.app/encyclopedia/82487/nintendo-64"), 82487)
        self.assertEqual(gameye.item_id_from_url("gameye.app/encyclopedia/90527"), 90527)
        self.assertIsNone(gameye.item_id_from_url("Nintendo 64"))
        self.assertIsNone(gameye.item_id_from_url("https://example.com/encyclopedia/5"))


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.c = gameye.GameEyeClient()
        self.c._platforms = PLATFORMS
        self.waits = 0
        orig = self.c._limiter.wait

        def counted():
            self.waits += 1
        self.c._limiter.wait = counted
        self.addCleanup(setattr, self.c._limiter, "wait", orig)

    def test_search_asks_the_kinds_category(self):
        calls = []

        def get(url, params=None, **kw):
            calls.append((url, params))
            return FakeResponse(FIX["accessories"])
        with mock.patch.object(gameye.requests, "get", get):
            out = self.c.search_hardware("Nintendo 64 Controller", "accessory")
        self.assertEqual(calls[0][1]["cat"], 2)
        self.assertEqual(calls[0][1]["title"], "Nintendo 64 Controller")
        self.assertEqual([c["id"] for c in out], [82925, 90527, 185330])
        self.assertEqual(self.waits, 1)
        with mock.patch.object(gameye.requests, "get", lambda url, params=None, **kw: (
                calls.append((url, params)), FakeResponse(FIX["systems"]))[1]):
            self.c.search_hardware("Nintendo 64", "console")
        self.assertEqual(calls[-1][1]["cat"], 1)

    def test_item_by_id(self):
        with mock.patch.object(gameye.requests, "get", lambda url, **kw: FakeResponse(FIX["item"])):
            self.assertEqual(self.c.hardware_item(82487)["title"], "Nintendo 64 System")
        with mock.patch.object(gameye.requests, "get", lambda url, **kw: FakeResponse(None, 404)):
            self.assertIsNone(self.c.hardware_item(1))
        game = dict(FIX["item"], category_id=0)
        with mock.patch.object(gameye.requests, "get", lambda url, **kw: FakeResponse(game)):
            self.assertIsNone(self.c.hardware_item(82487))


N64 = {"kind": "console", "name": "Nintendo 64", "platform": "Nintendo 64", "variant": "Charcoal",
       "region": "North America", "condition": "loose", "hasBox": False, "hasManual": False,
       "quantity": 1, "paid": 60.0, "bought": "2019-03-02", "notes": "Yellowed a little"}


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.hw = hardware.Hardware(":memory:")
        self.link = record("systems", 2)          # Loose 85.38, CIB 249.99, New 675, box 100, manual 13.46

    def test_custom_item_round_trip(self):
        with mock.patch.object(hardware, "_today", lambda: "2026-03-01"):
            item = self.hw.create(N64, manual_value=70)
        for k, v in N64.items():
            self.assertEqual(item[k], v, k)
        self.assertIsNone(item["gameye"])
        self.assertIsNone(item["image"])
        self.assertEqual((item["value"], item["valueSource"]), (70.0, "manual"))
        self.assertEqual(item["manualAt"], "2026-03-01")
        self.assertEqual(self.hw.get(item["id"]), item)
        self.assertEqual(self.hw.items(), [item])

        # Same value again: the date it was set doesn't move.
        with mock.patch.object(hardware, "_today", lambda: "2026-06-01"):
            again = self.hw.update(item["id"], {**N64, "notes": "Retr0brited"}, manual_value=70)
        self.assertEqual((again["manualAt"], again["notes"]), ("2026-03-01", "Retr0brited"))
        # A new value is dated, and the old one goes in the log.
        with mock.patch.object(hardware, "_today", lambda: "2026-07-01"):
            moved = self.hw.update(item["id"], N64, manual_value=90)
        self.assertEqual((moved["manualValue"], moved["manualAt"]), (90.0, "2026-07-01"))
        log = json.loads(self.hw._db.execute("SELECT manual_log FROM hardware").fetchone()[0])
        self.assertEqual(log, [{"value": 70.0, "at": "2026-03-01"}])

        self.assertTrue(self.hw.delete(item["id"]))
        self.assertFalse(self.hw.delete(item["id"]))
        self.assertIsNone(self.hw.get(item["id"]))
        self.assertIsNone(self.hw.update(item["id"], N64))

    def test_file_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "hw.sqlite")
            a = hardware.Hardware(path).create(N64, link=self.link)
            b = hardware.Hardware(path).get(a["id"])
        self.assertEqual(a, b)

    def test_linking_replaces_the_manual_value_and_unlinking_restores_it(self):
        item = self.hw.create(N64, manual_value=70)
        linked = self.hw.update(item["id"], N64, link=self.link)
        self.assertEqual((linked["value"], linked["valueSource"]), (85.38, "gameye"))
        self.assertEqual(linked["manualValue"], 70.0)                 # kept in the row
        self.assertEqual(linked["gameye"]["id"], 82487)
        self.assertEqual(linked["gameye"]["title"], "Nintendo 64 System")
        self.assertTrue(linked["image"].startswith("https://dt.gameye.app/"))
        self.assertIsNotNone(linked["pricedAt"])
        # Editing other fields without a link change keeps the link and its prices.
        kept = self.hw.update(item["id"], {**N64, "quantity": 2})
        self.assertEqual((kept["gameye"]["id"], kept["value"]), (82487, 170.76))
        unlinked = self.hw.update(item["id"], N64, link=None)
        self.assertEqual((unlinked["value"], unlinked["valueSource"]), (70.0, "manual"))
        self.assertIsNone(unlinked["prices"])

    def test_linked_but_unpriced_shows_the_manual_value(self):
        grey = record("accessories", 2)
        item = self.hw.create({**N64, "kind": "accessory"}, link=grey, manual_value=15)
        self.assertEqual((item["value"], item["valueSource"]), (15.0, "manual"))
        bare = self.hw.create({**N64, "kind": "accessory"}, link=grey)
        self.assertEqual((bare["value"], bare["valueSource"]), (None, None))

    def test_value_by_condition_and_quantity(self):
        p = self.link["prices"]
        v = hardware.gameye_value
        self.assertEqual(v("loose", False, False, 1, p), 85.38)
        self.assertEqual(v("loose", True, False, 1, p), 185.38)       # Gameye's own "boxed" price
        self.assertEqual(v("loose", True, True, 1, p), 198.84)
        self.assertEqual(v("cib", False, False, 1, p), 249.99)
        self.assertEqual(v("new", False, False, 2, p), 1350.0)
        self.assertEqual(v("cib", True, True, 1, {"priceLoose": 10.0}), 10.0)   # falls back to loose
        self.assertIsNone(v("loose", False, False, 1, {"priceCib": 10.0}))
        self.assertIsNone(v("loose", False, False, 1, None))
        # Complete in box means the box and manual are there, whatever the form said.
        item = self.hw.create({**N64, "condition": "cib", "hasBox": False}, link=self.link)
        self.assertTrue(item["hasBox"] and item["hasManual"])
        self.assertEqual(item["value"], 249.99)

    def test_totals_count_only_gameye_values(self):
        self.hw.create(N64, link=self.link)                                   # 85.38
        self.hw.create({**N64, "quantity": 3}, link=self.link)                # 256.14
        self.hw.create({**N64, "name": "Modded N64"}, manual_value=400)       # manual
        self.hw.create({**N64, "name": "Mystery pad", "kind": "accessory"})   # no value at all
        t = self.hw.totals(self.hw.items())
        self.assertEqual(t, {"value": 341.52, "valued": 2, "manualValue": 400.0, "manualItems": 1,
                             "items": 4, "units": 6,
                             "pc": {"builds": 0, "parts": 0, "spares": 0, "value": 0, "valued": 0,
                                     "marketValue": 0, "marketParts": 0, "manualValue": 0, "manualParts": 0}})
        self.assertEqual(self.hw.valued_total(), (341.52, 2))

    def test_refresh(self):
        a = self.hw.create(N64, link=self.link)
        b = self.hw.create(N64, link=record("accessories", 0))
        self.hw.create(N64, manual_value=5)                                   # custom: never looked up
        asked = []

        class Client:
            def hardware_item(self, gid):
                asked.append(gid)
                if gid == 82925:
                    raise RuntimeError("timeout")
                return {"prices": {"priceLoose": 99.0}}
        self.assertEqual(self.hw.refresh_prices(Client()), 1)
        self.assertEqual(asked, [82487, 82925])
        self.assertEqual(self.hw.get(a["id"])["value"], 99.0)
        self.assertEqual(self.hw.get(b["id"])["value"], 19.73)                # kept the last price
        # A scrape that lands after the item was re-linked must not overwrite the new link's price.
        self.hw.update(a["id"], N64, link=record("accessories", 0))
        self.assertFalse(self.hw.set_prices(a["id"], 82487, {"priceLoose": 1.0}))
        self.assertEqual(self.hw.get(a["id"])["value"], 19.73)
        stop = threading.Event()
        stop.set()
        self.assertEqual(self.hw.refresh_prices(Client(), stop=stop), 0)


class SnapshotTest(unittest.TestCase):
    def make(self, path=":memory:"):
        e = Enricher(None, path, secondary={"gameye": None})
        self.addCleanup(e._db.close)
        e._key_meta = {
            "a": {"owned": True, "format": "Physical", "condition": "CIB"},
            "b": {"owned": True, "format": "Physical", "condition": "Loose", "notes": "Two copies owned"},
            "c": {"owned": True, "format": "Digital"},
        }
        e._save_secondary("gameye", "a", {"priceLoose": 10.0, "priceCib": 30.0})
        e._save_secondary("gameye", "b", {"priceLoose": 12.5})
        return e

    def test_hardware_sits_beside_an_unchanged_game_total(self):
        e = self.make()
        e.snapshot_value()
        before = e.value_history()[-1]
        hw = hardware.Hardware(":memory:")
        hw.create(N64, link=record("systems", 2))
        hw.create({**N64, "name": "Modded"}, manual_value=1000)               # never counted
        e.hardware = hw
        e.snapshot_value()
        after = e.value_history()[-1]
        self.assertEqual(before["total"], 55.0)
        for k in ("day", "total", "games", "priced"):
            self.assertEqual(after[k], before[k], k)
        self.assertEqual((after["hardware"], after["hardwarePriced"]), (85.38, 1))
        self.assertEqual((before["hardware"], before["hardwarePriced"]), (None, None))

    def test_a_failing_hardware_store_still_records_the_games(self):
        e = self.make()

        class Broken:
            def valued_total(self):
                raise sqlite3.OperationalError("locked")
        e.hardware = Broken()
        e.snapshot_value()
        h = e.value_history()[-1]
        self.assertEqual((h["total"], h["hardware"]), (55.0, None))

    def test_old_value_history_is_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "enrich.sqlite")
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE value_history(day TEXT PRIMARY KEY, total REAL, games INTEGER, priced INTEGER)")
            db.execute("INSERT INTO value_history VALUES('2026-01-01', 1234.5, 10, 9)")
            db.commit()
            db.close()
            e = self.make(path)
            self.assertEqual(e.value_history()[0], {"day": "2026-01-01", "total": 1234.5, "games": 10,
                                                    "priced": 9, "hardware": None, "hardwarePriced": None})

    def test_hardware_is_repriced_after_the_game_scrape(self):
        e = self.make()
        order = []
        e.refresh_source = lambda src: order.append("games queued") or 5
        e._drain = lambda src, timeout: order.append("games drained") or True

        class Hw:
            def refresh_prices(self, client, stop=None):
                order.append("hardware")

            def valued_total(self):
                return 0.0, 0
        e.hardware = Hw()
        real = e.snapshot_value

        def snap():
            order.append("snapshot")
            real()
            e._stop.set()
        e.snapshot_value = snap
        t = threading.Thread(target=e._value_loop)
        t.start()
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertEqual(order, ["games queued", "games drained", "hardware", "snapshot"])


CPU = {"kind": "part", "partKind": "cpu", "make": "AMD", "name": "Ryzen 7 5800X3D",
       "specs": "8 cores, 96 MB L3", "quantity": 1, "paid": 330.0, "bought": "2022-05-01"}


class PcStorageTest(unittest.TestCase):
    def setUp(self):
        self.hw = hardware.Hardware(":memory:")

    def test_builds_and_parts_round_trip(self):
        rig = self.hw.create_build({"name": "Living room PC", "type": "desktop", "built": "2022-05-03",
                                    "notes": "Under the TV"})
        self.assertEqual({k: rig[k] for k in ("name", "type", "built", "notes", "parts", "value")},
                         {"name": "Living room PC", "type": "desktop", "built": "2022-05-03",
                          "notes": "Under the TV", "parts": 0, "value": 0})
        with mock.patch.object(hardware, "_today", lambda: "2026-01-10"):
            cpu = self.hw.create({**CPU, "buildId": rig["id"]}, manual_value=250)
        for k, v in CPU.items():
            self.assertEqual(cpu[k], v, k)
        self.assertEqual((cpu["buildId"], cpu["value"], cpu["valueSource"], cpu["manualAt"]),
                         (rig["id"], 250.0, "manual", "2026-01-10"))
        self.assertEqual(cpu["moves"], [])
        ram = self.hw.create({"kind": "part", "partKind": "ram", "make": "Corsair", "name": "Vengeance LPX",
                              "specs": "16 GB DDR4-3600", "quantity": 2, "buildId": rig["id"]}, manual_value=30)
        self.hw.create({"kind": "part", "partKind": "gpu", "name": "Mystery GPU", "buildId": rig["id"]})
        b = self.hw.get_build(rig["id"])
        self.assertEqual((b["parts"], b["valued"], b["value"]), (3, 2, 310.0))      # 250 + 2 x 30
        self.assertEqual(ram["value"], 60.0)
        renamed = self.hw.update_build(rig["id"], {"name": "Den PC", "type": "server"})
        self.assertEqual((renamed["name"], renamed["type"], renamed["built"]), ("Den PC", "server", None))
        self.assertIsNone(self.hw.update_build(999, {"name": "x"}))

    def test_moving_keeps_the_part_and_logs_where_it_went(self):
        a = self.hw.create_build({"name": "Old rig"})
        b = self.hw.create_build({"name": "New rig"})
        with mock.patch.object(hardware, "_today", lambda: "2026-01-10"):
            gpu = self.hw.create({"kind": "part", "partKind": "gpu", "name": "RTX 3080", "buildId": a["id"]},
                                 manual_value=400)
        with mock.patch.object(hardware, "_today", lambda: "2026-02-01"):
            moved = self.hw.move(gpu["id"], b["id"])
        with mock.patch.object(hardware, "_today", lambda: "2026-03-01"):
            spare = self.hw.move(gpu["id"], None)
        self.assertEqual((moved["buildId"], spare["buildId"]), (b["id"], None))
        self.assertEqual(spare["moves"], [
            {"from": {"id": a["id"], "name": "Old rig"}, "to": {"id": b["id"], "name": "New rig"}, "at": "2026-02-01"},
            {"from": {"id": b["id"], "name": "New rig"}, "to": None, "at": "2026-03-01"},
        ])
        # Same id, same value and its date: the part is the same row throughout.
        self.assertEqual((spare["id"], spare["value"], spare["manualAt"]), (gpu["id"], 400.0, "2026-01-10"))
        self.assertEqual(len(self.hw.move(gpu["id"], None)["moves"]), 2)            # no-op isn't logged
        # A full edit that changes the build is a move too.
        back = self.hw.update(gpu["id"], {"kind": "part", "partKind": "gpu", "name": "RTX 3080",
                                          "buildId": a["id"]})
        self.assertEqual((back["buildId"], len(back["moves"]), back["moves"][-1]["from"]), (a["id"], 3, None))
        self.assertIsNone(self.hw.move(999, None))

    def test_deleting_a_build_moves_its_parts_to_spares(self):
        rig = self.hw.create_build({"name": "Laptop", "type": "laptop"})
        other = self.hw.create_build({"name": "Keep me"})
        p1 = self.hw.create({**CPU, "buildId": rig["id"]})
        p2 = self.hw.create({**CPU, "name": "SSD", "partKind": "storage", "buildId": rig["id"]})
        keep = self.hw.create({**CPU, "buildId": other["id"]})
        self.assertTrue(self.hw.delete_build(rig["id"], "spare"))
        self.assertIsNone(self.hw.get_build(rig["id"]))
        for p in (p1, p2):
            got = self.hw.get(p["id"])
            self.assertIsNone(got["buildId"])
            self.assertEqual(got["moves"][-1]["from"], {"id": rig["id"], "name": "Laptop"})
        self.assertEqual(self.hw.get(keep["id"])["buildId"], other["id"])
        self.assertFalse(self.hw.delete_build(rig["id"], "spare"))

    def test_deleting_a_build_with_its_parts(self):
        rig = self.hw.create_build({"name": "Scrapped"})
        p = self.hw.create({**CPU, "buildId": rig["id"]})
        spare = self.hw.create(CPU)
        console = self.hw.create(N64)
        with self.assertRaises(ValueError):
            self.hw.delete_build(rig["id"], "keep")
        self.assertTrue(self.hw.delete_build(rig["id"], "delete"))
        self.assertIsNone(self.hw.get(p["id"]))
        self.assertEqual({i["id"] for i in self.hw.items()}, {spare["id"], console["id"]})

    def test_parts_are_never_in_a_total(self):
        self.hw.create(N64, link=record("systems", 2))                        # 85.38, counted
        self.hw.create({**N64, "name": "Modded"}, manual_value=100)           # manual console
        rig = self.hw.create_build({"name": "Rig"})
        self.hw.create({**CPU, "buildId": rig["id"]}, manual_value=250)
        self.hw.create({**CPU, "name": "Spare HDD", "partKind": "storage"}, manual_value=20)
        self.hw.create({**CPU, "name": "Unvalued fan", "partKind": "cooling"})
        items = self.hw.items()
        t = self.hw.totals(items, self.hw.builds(items))
        self.assertEqual((t["value"], t["valued"], t["manualValue"], t["manualItems"], t["items"]),
                         (85.38, 1, 100.0, 1, 2))
        self.assertEqual(t["pc"], {"builds": 1, "parts": 3, "spares": 2, "value": 270.0, "valued": 2,
                                   "marketValue": 0, "marketParts": 0, "manualValue": 270.0, "manualParts": 2})
        self.assertEqual(self.hw.valued_total(), (85.38, 1))

    def test_tables_from_before_pc_parts_are_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "hw.sqlite")
            db = sqlite3.connect(path)
            db.execute(
                "CREATE TABLE hardware(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,"
                " name TEXT NOT NULL, platform TEXT, variant TEXT, region TEXT,"
                " condition TEXT NOT NULL DEFAULT 'loose', has_box INTEGER NOT NULL DEFAULT 0,"
                " has_manual INTEGER NOT NULL DEFAULT 0, quantity INTEGER NOT NULL DEFAULT 1,"
                " paid REAL, bought TEXT, notes TEXT, gameye_id INTEGER, gameye TEXT, prices TEXT,"
                " priced_at TEXT, manual_value REAL, manual_at TEXT, manual_log TEXT,"
                " created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
            db.execute("INSERT INTO hardware(kind,name,created_at,updated_at) VALUES('console','N64','x','x')")
            db.commit()
            db.close()
            hw = hardware.Hardware(path)
            old = hw.items()[0]
            self.assertEqual((old["name"], old["partKind"], old["buildId"], old["moves"]), ("N64", None, None, []))
            rig = hw.create_build({"name": "Rig"})
            self.assertEqual(hw.create({**CPU, "buildId": rig["id"]})["buildId"], rig["id"])


class PcSnapshotTest(unittest.TestCase):
    make = SnapshotTest.make

    def test_pc_parts_leave_the_snapshot_unchanged(self):
        e = self.make()
        hw = hardware.Hardware(":memory:")
        hw.create(N64, link=record("systems", 2))
        e.hardware = hw
        e.snapshot_value()
        before = e.value_history()[-1]
        rig = hw.create_build({"name": "Rig"})
        hw.create({**CPU, "buildId": rig["id"]}, manual_value=2500)
        hw.create({**CPU, "name": "Spare"}, manual_value=900)
        e.snapshot_value()
        self.assertEqual(e.value_history()[-1], before)
        self.assertEqual((before["total"], before["hardware"]), (55.0, 85.38))


# ---- the API ---------------------------------------------------------------------

class FakeGameye:
    def __init__(self):
        self.searched, self.fetched = [], []

    def search_hardware(self, q, kind):
        self.searched.append((q, kind))
        section = "systems" if kind == "console" else "accessories"
        return [gameye.hardware_record(r, PLATFORMS) for r in FIX[section]["records"]]

    def hardware_item(self, gid):
        self.fetched.append(gid)
        for section in ("systems", "accessories"):
            for r in FIX[section]["records"]:
                if r["id"] == gid:
                    return gameye.hardware_record(r, PLATFORMS)
        return None


def build(client, market=None):
    """The app's hardware block on a fresh app: `client` is the Gameye fake, `market`
    the pcprice.watch one (None = turned off)."""
    src = APP_PY.read_text()
    start = src.index("# ---- consoles and accessories (#142)")
    end = src.index('@app.get("/api/uploads")', start)
    tmp = tempfile.mkdtemp()

    def current_user(request: Request):
        return {"username": "owner"} if request.headers.get("x-test-user") else None

    def require_admin(user=Depends(current_user)):
        if not user:
            raise HTTPException(status_code=401, detail="Sign in first.")
        return user
    app = FastAPI()
    # A real, registered module: pydantic resolves the model's (future-import) string
    # annotations through sys.modules[cls.__module__], as it does for app.py itself.
    mod = types.ModuleType("hardware_app_block")
    sys.modules[mod.__name__] = mod
    ns = mod.__dict__
    ns.update(app=app, os=os, hardware_mod=hardware, enricher=None, _secondary={"gameye": client},
              Annotated=Annotated, BaseModel=BaseModel, Field=Field, StringConstraints=StringConstraints,
              Depends=Depends, HTTPException=HTTPException, require_admin=require_admin,
              HARDWARE_CATEGORIES=gameye.HARDWARE_CATEGORIES, item_id_from_url=gameye.item_id_from_url,
              pcprice_mod=__import__("pcprice"), _on=lambda name, default="true": False,
              log=__import__("logging").getLogger("test"))
    with mock.patch.dict(os.environ, {"HARDWARE_DB": os.path.join(tmp, "hw.sqlite")}):
        # app.py's own future import, so annotations resolve the way they do in the app.
        exec(compile("from __future__ import annotations\n" + src[start:end], "app.py", "exec"), ns)
    ns["PCPRICE"] = market
    return Client(app), ns


class Response:
    def __init__(self, status_code, body):
        self.status_code, self._body = status_code, body

    def json(self):
        return json.loads(self._body)


class Client:
    """Just enough of a test client: one request through the ASGI interface."""

    def __init__(self, app):
        self.app = app

    def request(self, method, path, json=None, owner=False):
        path, _, query = path.partition("?")
        body = b"" if json is None else __import__("json").dumps(json).encode()
        hdrs = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        if owner:
            hdrs.append((b"x-test-user", b"1"))
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
                 "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": query.encode(),
                 "root_path": "", "headers": hdrs, "client": ("test", 1), "server": ("test", 80)}
        sent, out = [False], []

        async def receive():
            if sent[0]:
                return {"type": "http.disconnect"}
            sent[0] = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            out.append(message)

        asyncio.run(self.app(scope, receive, send))
        status = next(m["status"] for m in out if m["type"] == "http.response.start")
        return Response(status, b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body"))


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.ge = FakeGameye()
        self.c, self.ns = build(self.ge)

    def test_public_reads_owner_writes(self):
        self.assertEqual(self.c.request("GET", "/api/hardware").json(),
                         {"items": [], "builds": [], "gameye": True, "market": False,
                          "totals": {"value": 0, "valued": 0, "manualValue": 0, "manualItems": 0,
                                     "items": 0, "units": 0,
                                     "pc": {"builds": 0, "parts": 0, "spares": 0, "value": 0, "valued": 0,
                                     "marketValue": 0, "marketParts": 0, "manualValue": 0, "manualParts": 0}}})
        body = {**N64, "manualValue": 70}
        self.assertEqual(self.c.request("POST", "/api/hardware", body).status_code, 401)
        r = self.c.request("POST", "/api/hardware", body, owner=True)
        self.assertEqual(r.status_code, 200, r.json())
        item = r.json()["item"]
        self.assertEqual((item["value"], item["valueSource"]), (70.0, "manual"))
        self.assertEqual(len(self.c.request("GET", "/api/hardware").json()["items"]), 1)
        iid = item["id"]
        self.assertEqual(self.c.request("PUT", f"/api/hardware/{iid}", body).status_code, 401)
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/{iid}").status_code, 401)
        self.assertEqual(self.c.request("GET", "/api/hardware/gameye?q=Nintendo").status_code, 401)
        self.assertEqual(self.ge.searched, [])
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/{iid}", owner=True).json()["items"], [])
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/{iid}", owner=True).status_code, 404)
        self.assertEqual(self.c.request("PUT", f"/api/hardware/{iid}", body, owner=True).status_code, 404)

    def test_search_and_pasted_link(self):
        r = self.c.request("GET", "/api/hardware/gameye?q=Nintendo%2064&kind=accessory", owner=True)
        self.assertEqual([x["id"] for x in r.json()["results"]], [82925, 90527, 185330])
        self.assertEqual(self.ge.searched, [("Nintendo 64", "accessory")])
        url = "https%3A%2F%2Fwww.gameye.app%2Fencyclopedia%2F82487%2Fn64"
        r = self.c.request("GET", f"/api/hardware/gameye?q={url}&kind=accessory", owner=True)
        self.assertEqual([x["id"] for x in r.json()["results"]], [82487])      # whatever the kind
        r = self.c.request("GET", "/api/hardware/gameye?q=https://www.gameye.app/encyclopedia/5", owner=True)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.c.request("GET", "/api/hardware/gameye?q=N64&kind=game", owner=True).status_code, 400)
        self.assertEqual(self.c.request("GET", "/api/hardware/gameye?q=N", owner=True).status_code, 422)

    def test_links_are_fetched_server_side(self):
        r = self.c.request("POST", "/api/hardware", {**N64, "gameyeId": 82487,
                                                     "manualValue": 1}, owner=True).json()
        item = r["item"]
        self.assertEqual(self.ge.fetched, [82487])
        self.assertEqual((item["value"], item["valueSource"]), (85.38, "gameye"))
        self.assertEqual(r["totals"]["value"], 85.38)
        # Unchanged link: no new lookup, and an omitted manual value is kept.
        r = self.c.request("PUT", f"/api/hardware/{item['id']}", {**N64, "gameyeId": 82487}, owner=True).json()
        self.assertEqual(self.ge.fetched, [82487])
        self.assertEqual(r["item"]["manualValue"], 1.0)
        # Re-link, then unlink to custom with a new value.
        self.c.request("PUT", f"/api/hardware/{item['id']}", {**N64, "gameyeId": 82925}, owner=True)
        self.assertEqual(self.ge.fetched, [82487, 82925])
        r = self.c.request("PUT", f"/api/hardware/{item['id']}", {**N64, "manualValue": 50}, owner=True).json()
        self.assertEqual((r["item"]["gameye"], r["item"]["value"], r["totals"]["value"]), (None, 50.0, 0))
        bad = self.c.request("POST", "/api/hardware", {**N64, "gameyeId": 999}, owner=True)
        self.assertEqual(bad.status_code, 404)
        self.assertEqual(len(self.c.request("GET", "/api/hardware").json()["items"]), 1)

    def test_validation(self):
        for patch in ({"kind": "game"}, {"name": "  "}, {"condition": "mint"}, {"quantity": 0},
                      {"paid": -1}, {"bought": "March"}, {"manualValue": -5}, {"name": "x" * 201},
                      {"gameyeId": 0}):
            r = self.c.request("POST", "/api/hardware", {**N64, **patch}, owner=True)
            self.assertEqual(r.status_code, 422, patch)
        r = self.c.request("POST", "/api/hardware", {"kind": "accessory", "name": " Pad ", "variant": ""},
                           owner=True).json()["item"]
        self.assertEqual((r["name"], r["variant"], r["quantity"], r["condition"]), ("Pad", None, 1, "loose"))

    def test_pc_builds_and_parts(self):
        r = self.c.request("POST", "/api/hardware/builds", {"name": "Rig"})
        self.assertEqual(r.status_code, 401)
        r = self.c.request("POST", "/api/hardware/builds", {"name": " Rig ", "type": "desktop"}, owner=True).json()
        rig = r["build"]
        self.assertEqual((rig["name"], r["totals"]["pc"]["builds"]), ("Rig", 1))
        lap = self.c.request("POST", "/api/hardware/builds", {"name": "Laptop", "type": "laptop"}, owner=True).json()["build"]
        part = self.c.request("POST", "/api/hardware", {**CPU, "buildId": rig["id"], "manualValue": 250},
                              owner=True).json()
        cpu = part["item"]
        self.assertEqual((cpu["buildId"], cpu["value"]), (rig["id"], 250.0))
        self.assertEqual(part["totals"]["value"], 0)                          # never counted
        self.assertEqual(part["totals"]["pc"]["manualValue"], 250.0)
        self.assertEqual(self.ge.fetched, [])
        # Move: owner only, parts only, to a build that exists.
        path = f"/api/hardware/{cpu['id']}/move"
        self.assertEqual(self.c.request("POST", path, {"buildId": lap["id"]}).status_code, 401)
        self.assertEqual(self.c.request("POST", path, {"buildId": 999}, owner=True).status_code, 404)
        moved = self.c.request("POST", path, {"buildId": lap["id"]}, owner=True).json()
        self.assertEqual((moved["item"]["buildId"], [b["parts"] for b in moved["builds"]]), (lap["id"], [1, 0]))
        spare = self.c.request("POST", path, {"buildId": None}, owner=True).json()["item"]
        self.assertEqual((spare["buildId"], len(spare["moves"])), (None, 2))
        console = self.c.request("POST", "/api/hardware", N64, owner=True).json()["item"]
        self.assertEqual(self.c.request("POST", f"/api/hardware/{console['id']}/move", {"buildId": rig["id"]},
                                        owner=True).status_code, 400)
        # Rename, then delete one build each way.
        r = self.c.request("PUT", f"/api/hardware/builds/{rig['id']}", {"name": "Den PC"}, owner=True)
        self.assertEqual(r.json()["build"]["name"], "Den PC")
        self.assertEqual(self.c.request("PUT", "/api/hardware/builds/999", {"name": "x"}, owner=True).status_code, 404)
        self.c.request("POST", path, {"buildId": rig["id"]}, owner=True)
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/builds/{rig['id']}", owner=True).status_code, 422)
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/builds/{rig['id']}?parts=spare").status_code, 401)
        r = self.c.request("DELETE", f"/api/hardware/builds/{rig['id']}?parts=spare", owner=True).json()
        self.assertEqual(([b["name"] for b in r["builds"]], r["totals"]["pc"]["spares"]), (["Laptop"], 1))
        self.c.request("POST", path, {"buildId": lap["id"]}, owner=True)
        r = self.c.request("DELETE", f"/api/hardware/builds/{lap['id']}?parts=delete", owner=True).json()
        self.assertEqual((r["builds"], [i["kind"] for i in r["items"]]), ([], ["console"]))
        self.assertEqual(self.c.request("DELETE", f"/api/hardware/builds/{lap['id']}?parts=spare",
                                        owner=True).status_code, 404)

    def test_pc_validation(self):
        post = lambda body: self.c.request("POST", "/api/hardware", body, owner=True)
        self.assertEqual(post({**CPU, "gameyeId": 82487}).status_code, 400)
        self.assertEqual(self.ge.fetched, [])                                 # refused before any lookup
        self.assertEqual(post({**CPU, "partKind": None}).status_code, 400)
        self.assertEqual(post({**CPU, "partKind": "toaster"}).status_code, 422)
        self.assertEqual(post({**CPU, "buildId": 999}).status_code, 404)
        self.assertEqual(post({**CPU, "specs": "x" * 501}).status_code, 422)
        for bad in ({"name": ""}, {"name": "x", "type": "phone"}, {"name": "x", "built": "2020"}):
            self.assertEqual(self.c.request("POST", "/api/hardware/builds", bad, owner=True).status_code, 422, bad)
        # A console never carries part fields, whatever was sent.
        r = post({**N64, "partKind": "gpu", "make": "Nintendo", "specs": "x", "buildId": None}).json()["item"]
        self.assertEqual((r["partKind"], r["make"], r["specs"], r["buildId"]), (None, None, None, None))

    def test_gameye_off(self):
        c, _ = build(None)
        self.assertFalse(c.request("GET", "/api/hardware").json()["gameye"])
        self.assertEqual(c.request("GET", "/api/hardware/gameye?q=N64", owner=True).status_code, 503)
        self.assertEqual(c.request("POST", "/api/hardware", {**N64, "gameyeId": 1}, owner=True).status_code, 503)
        self.assertEqual(c.request("POST", "/api/hardware", {**N64, "manualValue": 3}, owner=True).status_code, 200)


if __name__ == "__main__":
    unittest.main()
