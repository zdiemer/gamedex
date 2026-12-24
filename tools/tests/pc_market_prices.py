#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/pc_market_prices.py

Market prices for PC parts from pcprice.watch (#149, src/pcprice.py). Pins:

- the MCP answers parse, from captured fixtures: tracked models (bad ids refused), the
  used sold price in USD at the ECB rate (the 30-day median, or 90 days when 30 days
  has fewer than 5 sales, or nothing), the model page without tracking parameters and
  never another host, and an unknown model as an error;
- the client posts a JSON-RPC tools/call through its limiter, reads streamed answers,
  and fetches the exchange rate once for many prices;
- storage: a linked part is valued at the median times quantity, ahead of its manual
  value, which comes back on unlink or when the model has too few sales; tables from
  before #149 are migrated;
- the weekly refresh refetches the model list, keeps old prices on a failure, never
  writes over a re-link, and runs after the Gameye hardware pass;
- market-priced parts are split out in the PC figures but never reach the hardware
  total or the value snapshot;
- the API: models are owner-only and cached for a week, a link is checked against the
  part's kind and priced server-side, re-saving doesn't refetch, consoles never carry
  one, and an outage or a switched-off client says so.
"""
import json
from datetime import datetime, timedelta, timezone
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import hardware
import pcprice
import hardware_tracking as ht
from hardware_tracking import CPU, N64, FakeGameye, build, record

FIX = json.loads((Path(__file__).resolve().parent / "fixtures" / "pcprice.json").read_text())
RATE = 1.0695
OK = FIX["get_used_price_rtx3080_us"]["result"]["structuredContent"]
MODELS = json.loads(FIX["list_tracked_models"]["result"]["content"][0]["text"])["models"]
GPU = {"kind": "part", "partKind": "gpu", "make": "NVIDIA", "name": "GeForce RTX 3080", "quantity": 1}


def thin(d, sales30, sales90=None):
    """The fixture answer with fewer sales in its windows."""
    d = json.loads(json.dumps(d))
    d["used_30d"]["sales"] = sales30
    if sales90 is not None:
        d["used_90d"]["sales"] = sales90
    return d


class ParsingTest(unittest.TestCase):
    def test_models(self):
        got = [pcprice.model_record(m) for m in MODELS]
        self.assertEqual(len([m for m in got if m]), 13)
        self.assertIn({"id": "rtx3080", "name": "RTX 3080", "partType": "GPU"}, got)
        for bad in ({"id": "RTX 3080", "name": "x", "part_type": "GPU"}, {"id": "../x", "name": "x", "part_type": "GPU"},
                    {"id": "ok", "name": "", "part_type": "GPU"}, {"id": "ok", "name": "x"}, "rtx3080", None):
            self.assertIsNone(pcprice.model_record(bad), bad)

    def test_price_in_dollars_from_the_30_day_median(self):
        p = pcprice.price_record(OK, RATE)
        self.assertEqual((p["window"], p["sales"], p["market"]), (30, 230, "US"))
        self.assertEqual(p["medianEur"], 459.49)
        self.assertEqual(p["median"], round(459.49 * RATE, 2))
        self.assertEqual((p["p25"], p["p75"]), (round(427.43 * RATE, 2), round(502.7 * RATE, 2)))
        self.assertEqual((p["usdPerEur"], p["asOf"]), (RATE, OK["data_as_of"]))
        self.assertEqual(p["url"], "https://www.pcprice.watch/search/RTX3080/US/GPU")    # no utm_*

    def test_thin_months_fall_back_to_90_days_then_nothing(self):
        p = pcprice.price_record(thin(OK, 4), RATE)
        self.assertEqual((p["window"], p["medianEur"], p["sales"]), (90, 435.41, 483))
        self.assertEqual(pcprice.price_record(thin(OK, 5), RATE)["window"], 30)
        self.assertIsNone(pcprice.price_record(thin(OK, 0, 0), RATE))
        self.assertIsNone(pcprice.price_record({**OK, "used_30d": None, "used_90d": {"median_eur": None, "sales": 9}}, RATE))
        self.assertIsNone(pcprice.price_record(OK, None))

    def test_page_urls_stay_on_pcprice_watch(self):
        self.assertEqual(pcprice.page_url("https://www.pcprice.watch/search/X/US/GPU?utm_source=mcp#a"),
                         "https://www.pcprice.watch/search/X/US/GPU")
        for bad in ("http://www.pcprice.watch/x", "https://evil.example/x", "https://www.pcprice.watch.evil/x",
                    "javascript:alert(1)", None, 3):
            self.assertIsNone(pcprice.page_url(bad), bad)

    def test_ecb_rate(self):
        self.assertEqual(pcprice.parse_ecb(FIX["ecb_daily"]), RATE)
        self.assertIsNone(pcprice.parse_ecb("<Cube currency='JPY' rate='173.2'/>"))
        self.assertIsNone(pcprice.parse_ecb("<Cube currency='USD' rate='99'/>"))       # not a plausible rate


class FakeResp:
    def __init__(self, body, ctype="application/json"):
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.headers = {"content-type": ctype}

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self, answers):
        self.answers, self.posts, self.gets = list(answers), [], []

    def post(self, url, json=None, headers=None, timeout=None):
        self.posts.append((url, json, headers))
        return self.answers.pop(0)

    def get(self, url, headers=None, timeout=None):
        self.gets.append(url)
        return FakeResp(FIX["ecb_daily"], "text/xml")


class ClientTest(unittest.TestCase):
    def client(self, *answers):
        s = FakeSession(answers)
        c = pcprice.PcPriceClient(session=s)
        c._limiter = mock.Mock()
        return c, s

    def test_price_posts_a_tool_call_and_reuses_the_rate(self):
        ok = FIX["get_used_price_rtx3080_us"]
        c, s = self.client(FakeResp(ok), FakeResp(ok))
        self.assertEqual(c.price("rtx3080")["median"], round(459.49 * RATE, 2))
        c.price("rtx3080")
        url, body, headers = s.posts[0]
        self.assertEqual(url, pcprice.ENDPOINT)
        self.assertEqual((body["method"], body["params"]),
                         ("tools/call", {"name": "get_used_price", "arguments": {"model": "rtx3080", "country": "US"}}))
        self.assertIn("text/event-stream", headers["Accept"])
        self.assertEqual(len(s.gets), 1)                     # one ECB fetch for both
        self.assertEqual(c._limiter.wait.call_count, 2)

    def test_models_from_the_text_answer(self):
        c, _ = self.client(FakeResp(FIX["list_tracked_models"]))
        self.assertEqual(len(c.models()), 13)

    def test_streamed_answer(self):
        sse = "event: message\ndata: " + json.dumps(FIX["get_used_price_rtx3080_us"]) + "\n\n"
        c, _ = self.client(FakeResp(sse, "text/event-stream"))
        self.assertEqual(c.price("rtx3080")["window"], 30)

    def test_unknown_model_and_bad_ids(self):
        c, s = self.client(FakeResp(FIX["get_used_price_unknown"]))
        with self.assertRaisesRegex(pcprice.PcPriceError, "not a tracked model"):
            c.price("gtx1070")
        with self.assertRaises(pcprice.PcPriceError):
            c.price("../../admin")
        self.assertEqual(len(s.posts), 1)                    # the bad id never left


MODEL = {"id": "rtx3080", "name": "RTX 3080", "partType": "GPU"}


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.hw = hardware.Hardware(":memory:")

    def test_market_value_leads_and_manual_comes_back(self):
        prices = pcprice.price_record(OK, RATE)
        p = self.hw.create({**GPU, "quantity": 2}, manual_value=300, market={"model": MODEL, "prices": prices})
        self.assertEqual((p["valueSource"], p["value"]), ("market", round(prices["median"] * 2, 2)))
        self.assertEqual((p["market"], p["marketPrices"]["window"], p["manualValue"]), (MODEL, 30, 300.0))
        thin_ = self.hw.update(p["id"], {}, market={"model": MODEL, "prices": None})
        self.assertEqual((thin_["valueSource"], thin_["value"], thin_["market"]), ("manual", 600.0, MODEL))
        gone = self.hw.update(p["id"], {}, market=None)
        self.assertEqual((gone["valueSource"], gone["market"], gone["marketPrices"]), ("manual", None, None))
        kept = self.hw.update(p["id"], {"notes": "x"})                    # omitted: link untouched
        self.assertIsNone(kept["market"])

    def test_split_but_never_counted(self):
        self.hw.create(N64, link=record("systems", 2))
        before = self.hw.valued_total()
        rig = self.hw.create_build({"name": "Rig"})
        self.hw.create({**GPU, "buildId": rig["id"]}, market={"model": MODEL, "prices": pcprice.price_record(OK, RATE)})
        self.hw.create({**CPU, "buildId": rig["id"]}, manual_value=250)
        items = self.hw.items()
        t = self.hw.totals(items, self.hw.builds(items))
        self.assertEqual(self.hw.valued_total(), before)
        self.assertEqual((t["value"], t["valued"], t["manualItems"]), (before[0], 1, 0))
        m = round(459.49 * RATE, 2)
        self.assertEqual({k: t["pc"][k] for k in ("value", "marketValue", "marketParts", "manualValue", "manualParts")},
                         {"value": round(m + 250, 2), "marketValue": m, "marketParts": 1,
                          "manualValue": 250.0, "manualParts": 1})
        b = self.hw.builds()[0]
        self.assertEqual((b["value"], b["marketValue"], b["manualValue"]), (round(m + 250, 2), m, 250.0))

    def test_old_tables_are_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            path = f"{d}/hw.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE hardware(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,"
                       " name TEXT NOT NULL, platform TEXT, variant TEXT, region TEXT, condition TEXT NOT NULL"
                       " DEFAULT 'loose', has_box INTEGER NOT NULL DEFAULT 0, has_manual INTEGER NOT NULL DEFAULT 0,"
                       " quantity INTEGER NOT NULL DEFAULT 1, paid REAL, bought TEXT, notes TEXT, gameye_id INTEGER,"
                       " gameye TEXT, prices TEXT, priced_at TEXT, manual_value REAL, manual_at TEXT, manual_log TEXT,"
                       " created_at TEXT NOT NULL, updated_at TEXT NOT NULL, make TEXT, specs TEXT, part_kind TEXT,"
                       " build_id INTEGER, build_log TEXT)")
            db.execute("INSERT INTO hardware(kind,name,part_kind,manual_value,created_at,updated_at)"
                       " VALUES('part','Old GPU','gpu',99,'t','t')")
            db.commit()
            db.close()
            hw = hardware.Hardware(path)
            self.assertEqual([(i["name"], i["value"], i["market"]) for i in hw.items()], [("Old GPU", 99.0, None)])
            self.assertEqual(hw.market_models(), ([], True))

    def test_model_cache(self):
        models = [pcprice.model_record(m) for m in MODELS]
        self.assertEqual(self.hw.set_market_models(models), 13)
        got, stale = self.hw.market_models()
        self.assertEqual((len(got), stale), (13, False))
        self.assertEqual(self.hw.set_market_models([]), 0)           # an empty fetch keeps the list
        self.assertEqual(len(self.hw.market_models()[0]), 13)
        with mock.patch.object(hardware, "datetime", wraps=hardware.datetime) as dt:
            dt.now.return_value = datetime.now(timezone.utc) + timedelta(days=7)
            self.assertTrue(self.hw.market_models()[1])


class FakeMarket:
    def __init__(self):
        self.calls, self.down, self.answer = [], False, OK

    def models(self):
        self.calls.append("models")
        if self.down:
            raise OSError("down")
        return [pcprice.model_record(m) for m in MODELS]

    def price(self, mid):
        self.calls.append(mid)
        if self.down:
            raise OSError("down")
        if mid not in {m["id"] for m in MODELS}:
            raise pcprice.PcPriceError("not a tracked model")
        return pcprice.price_record(self.answer, RATE)


class RefreshTest(unittest.TestCase):
    def test_refresh(self):
        hw = hardware.Hardware(":memory:")
        a = hw.create(GPU, market={"model": MODEL, "prices": None})
        b = hw.create({**GPU, "name": "Second"}, market={"model": MODEL, "prices": pcprice.price_record(OK, RATE)})
        hw.create({**CPU}, manual_value=10)                                      # not linked: not asked
        fake = FakeMarket()
        self.assertEqual(hw.refresh_market(fake), 2)
        self.assertEqual(fake.calls, ["models", "rtx3080", "rtx3080"])
        self.assertEqual(len(hw.market_models()[0]), 13)
        self.assertEqual(hw.get(a["id"])["valueSource"], "market")
        fake.answer = thin(OK, 0, 0)                                             # nothing sold: price cleared
        hw.refresh_market(fake)
        self.assertIsNone(hw.get(b["id"])["marketPrices"])
        fake.answer, fake.down = OK, True                                        # outage: keep what we have
        hw.refresh_market(fake)
        hw.set_market_prices(b["id"], "rtx3080", pcprice.price_record(OK, RATE))
        fake.down = True
        self.assertEqual(hw.refresh_market(fake), 0)
        self.assertIsNotNone(hw.get(b["id"])["marketPrices"])
        self.assertEqual(len(hw.market_models()[0]), 13)
        # A re-link meanwhile is never overwritten by the old model's price.
        hw.update(b["id"], {}, market={"model": {"id": "rtx3070", "name": "RTX 3070", "partType": "GPU"}, "prices": None})
        self.assertFalse(hw.set_market_prices(b["id"], "rtx3080", pcprice.price_record(OK, RATE)))
        stop = threading.Event()
        stop.set()
        fake.down = False
        fake.calls.clear()
        self.assertEqual(hw.refresh_market(fake, stop=stop), 0)
        self.assertEqual(fake.calls, ["models"])

    def test_runs_after_the_gameye_hardware_pass(self):
        e = ht.SnapshotTest.make(self)
        order = []
        e.refresh_source = lambda src: 5
        e._drain = lambda src, timeout: True

        class Hw:
            def refresh_prices(self, client, stop=None):
                order.append("gameye")

            def refresh_market(self, client, stop=None):
                order.append(("market", client))

            def valued_total(self):
                return 0.0, 0
        e.hardware, e.pcprice = Hw(), "client"
        real = e.snapshot_value

        def snap():
            order.append("snapshot")
            real()
            e._stop.set()
        e.snapshot_value = snap
        t = threading.Thread(target=e._value_loop)
        t.start()
        t.join(10)
        self.assertEqual(order, ["gameye", ("market", "client"), "snapshot"])

    def test_snapshot_unchanged_by_market_parts(self):
        e = ht.SnapshotTest.make(self)
        hw = hardware.Hardware(":memory:")
        hw.create(N64, link=record("systems", 2))
        e.hardware = hw
        e.snapshot_value()
        before = e.value_history()[-1]
        hw.create({**GPU, "quantity": 3}, market={"model": MODEL, "prices": pcprice.price_record(OK, RATE)})
        e.snapshot_value()
        self.assertEqual(e.value_history()[-1], before)


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.m = FakeMarket()
        self.c, self.ns = build(FakeGameye(), market=self.m)

    def req(self, *a, **k):
        return self.c.request(*a, **k)

    def test_models_are_owner_only_and_cached(self):
        self.assertEqual(self.req("GET", "/api/hardware/market/models").status_code, 401)
        r = self.req("GET", "/api/hardware/market/models", owner=True).json()
        self.assertEqual(len(r["models"]), 13)
        self.assertEqual(r["kinds"]["gpu"], ["GPU", "AIGPU"])
        self.assertEqual((r["attribution"], r["site"]), (pcprice.ATTRIBUTION, pcprice.SITE))
        self.req("GET", "/api/hardware/market/models", owner=True)
        self.assertEqual(self.m.calls, ["models"])                     # served from the cache
        self.assertTrue(self.req("GET", "/api/hardware").json()["market"])

    def test_link_unlink_and_no_refetch(self):
        r = self.req("POST", "/api/hardware", {**GPU, "marketId": "rtx3080", "manualValue": 300}, owner=True)
        self.assertEqual(r.status_code, 200, r.json())
        item = r.json()["item"]
        self.assertEqual((item["valueSource"], item["market"]["id"]), ("market", "rtx3080"))
        self.assertEqual(r.json()["totals"]["value"], 0)                # never in the total
        self.assertEqual(r.json()["totals"]["pc"]["marketParts"], 1)
        self.assertEqual(self.m.calls, ["models", "rtx3080"])
        same = self.req("PUT", f"/api/hardware/{item['id']}", {**GPU, "marketId": "rtx3080", "notes": "FE"}, owner=True)
        self.assertEqual((same.json()["item"]["valueSource"], self.m.calls), ("market", ["models", "rtx3080"]))
        moved = self.req("PUT", f"/api/hardware/{item['id']}", {**GPU, "marketId": "rtx3070"}, owner=True).json()
        self.assertEqual((moved["item"]["market"]["id"], self.m.calls[-1]), ("rtx3070", "rtx3070"))
        off = self.req("PUT", f"/api/hardware/{item['id']}", {**GPU, "marketId": None, "manualValue": 300},
                       owner=True).json()["item"]
        self.assertEqual((off["market"], off["valueSource"], off["value"]), (None, "manual", 300.0))

    def test_checked_against_the_part(self):
        cases = [({**GPU, "marketId": "ryzen_7_5800x3d"}, 400), ({**GPU, "marketId": "nosuch"}, 404),
                 ({**GPU, "partKind": "storage", "marketId": "rtx3080"}, 400),
                 ({**GPU, "marketId": "RTX 3080"}, 422), ({**GPU, "partKind": "gpu", "marketId": "tesla_p40"}, 200)]
        for body, code in cases:
            self.assertEqual(self.req("POST", "/api/hardware", body, owner=True).status_code, code, body)
        console = self.req("POST", "/api/hardware", {**N64, "marketId": "rtx3080"}, owner=True).json()["item"]
        self.assertIsNone(console["market"])
        self.assertEqual(self.req("POST", "/api/hardware", {**GPU, "marketId": "rtx3080"}).status_code, 401)

    def test_outage_and_switched_off(self):
        linked = self.req("POST", "/api/hardware", {**GPU, "marketId": "rtx3080"}, owner=True).json()["item"]
        self.m.down = True
        self.assertEqual(self.req("POST", "/api/hardware", {**GPU, "marketId": "rtx3080"}, owner=True).status_code, 502)
        HW = self.ns["HARDWARE"]
        HW._db.execute("UPDATE pcprice_models SET fetched_at='2000-01-01T00:00:00+00:00'")
        r = self.req("GET", "/api/hardware/market/models", owner=True)          # stale, refetch fails:
        self.assertEqual((r.status_code, len(r.json()["models"])), (200, 13))    # the old list serves
        HW._db.execute("DELETE FROM pcprice_models")
        self.assertEqual(self.req("GET", "/api/hardware/market/models", owner=True).status_code, 502)
        HW.set_market_models([pcprice.model_record(m) for m in MODELS])
        self.ns["PCPRICE"] = None
        self.assertEqual(self.req("GET", "/api/hardware/market/models", owner=True).status_code, 503)
        self.assertFalse(self.req("GET", "/api/hardware").json()["market"])
        # Valuing by hand still works with the client off, and so does re-saving a linked
        # part, even once the model list is due a refetch; linking a new one says it's off.
        self.assertEqual(self.req("POST", "/api/hardware", {**GPU, "manualValue": 5}, owner=True).status_code, 200)
        HW._db.execute("UPDATE pcprice_models SET fetched_at='2000-01-01T00:00:00+00:00'")
        r = self.req("PUT", f"/api/hardware/{linked['id']}", {**GPU, "marketId": "rtx3080", "notes": "x"}, owner=True)
        self.assertEqual((r.status_code, r.json()["item"]["market"]["id"]), (200, "rtx3080"))
        self.assertEqual(self.req("PUT", f"/api/hardware/{linked['id']}", {**GPU, "marketId": "rtx3070"},
                                  owner=True).status_code, 503)


if __name__ == "__main__":
    unittest.main()
