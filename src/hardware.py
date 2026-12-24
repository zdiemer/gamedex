"""Consoles and accessories: the non-game collection (#142).

Site-only. Hardware lives in its own SQLite file on the PVC and never touches the
workbook: no sheet, no column, no edit-sync path. The owner adds items on the site;
everyone can see them, like the game collection.

An item is either linked to a Gameye record (a system, cat=1, or an accessory, cat=2)
or custom. A linked item is priced from Gameye by its condition and quantity, and its
prices are refreshed after the weekly game scrape (enrich.py's value loop), so they
share Gameye's one 500/hour budget without competing with game pricing. A custom item
carries a value the owner set by hand, with the date it was set, so a stale number shows.

Only Gameye-valued items count towards the hardware total and the value history.
Manual values are shown on their items and summed separately, labelled as manual, but
never added in: a number typed in once in 2026 is not a market value in 2029.

Linking an item later replaces its manual value; the manual history stays in the row
(`manual_log`), and unlinking brings the manual value back.

PC hardware (#143) sits in the same table: a part is an item of kind "part", with a part
kind (CPU, GPU, …), a make, free-form specs and the build it is installed in, or none
for a loose spare. Builds are their own small table; a build's value is the sum of its
parts' values, so it has no number of its own. Gameye doesn't cover PC parts, so every
part is valued by hand, and none of it is counted in the totals or the value history.
Moving a part between builds or out to spares is one write, logged on the part
(`build_log`), so its history goes where it goes.

A part can also be linked to a pcprice.watch model (#149, pcprice.py), which prices it
at the model's eBay sold median. That market value takes the place of its manual one
while there is one, but it is still a PC part's value: shown, summed per build, and
never counted, since a model's median is an estimate of this card's worth, not a price.

Built for one owner. Every read and write goes through this class, so the owner column
per-user libraries will need (#52) is one ALTER TABLE and a WHERE clause here.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone

from gameye import image_url

log = logging.getLogger("gamedex.hardware")

KINDS = ("console", "accessory", "part")
CONDITIONS = ("loose", "cib", "new")
# In the order a build lists them.
PART_KINDS = ("cpu", "gpu", "motherboard", "ram", "storage", "psu", "case", "cooling",
              "monitor", "peripheral", "other")
BUILD_TYPES = ("desktop", "laptop", "handheld", "server")

_now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
_today = lambda: datetime.now(timezone.utc).date().isoformat()

# Plain fields the editor sends, as (API name, column).
_FIELDS = (
    ("kind", "kind"), ("name", "name"), ("platform", "platform"), ("variant", "variant"),
    ("region", "region"), ("condition", "condition"), ("hasBox", "has_box"),
    ("hasManual", "has_manual"), ("quantity", "quantity"), ("paid", "paid"),
    ("bought", "bought"), ("notes", "notes"),
    ("make", "make"), ("specs", "specs"), ("partKind", "part_kind"),
)
# Added for PC parts (#143), migrated onto tables made before it.
_PART_COLUMNS = {"make": "TEXT", "specs": "TEXT", "part_kind": "TEXT",
                 "build_id": "INTEGER", "build_log": "TEXT",
                 # The pcprice.watch link (#149): the model id, the model as picked
                 # ({id, name, partType}), its latest prices and when they were fetched.
                 "pcw_id": "TEXT", "pcw": "TEXT", "pcw_prices": "TEXT", "pcw_at": "TEXT"}


def gameye_value(condition, has_box, has_manual, quantity, prices) -> float | None:
    """What an item is worth by Gameye's prices, or None when Gameye has no price for it.

    Mirrors the games' rule (enrich.snapshot_value): the price for the condition, falling
    back to loose. A loose item with its box or manual adds those parts' own prices,
    which is how Gameye prices them (its "boxed" price is loose plus box)."""
    if not prices:
        return None
    loose = prices.get("priceLoose")
    if condition == "new":
        each = prices.get("priceNew") or loose
    elif condition == "cib":
        each = prices.get("priceCib") or loose
    else:
        each = loose
        if each is not None:
            each += (prices.get("priceBox") or 0) if has_box else 0
            each += (prices.get("priceManual") or 0) if has_manual else 0
    if each is None:
        return None
    return round(each * max(1, int(quantity or 1)), 2)


def _split(parts: list[dict]) -> dict:
    """A set of valued PC parts' sum split by where the values came from."""
    market = [i for i in parts if i["valueSource"] == "market"]
    manual = [i for i in parts if i["valueSource"] == "manual"]
    return {"marketValue": round(sum(i["value"] for i in market), 2), "marketParts": len(market),
            "manualValue": round(sum(i["value"] for i in manual), 2), "manualParts": len(manual)}


class Hardware:
    def __init__(self, db_path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS hardware("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " kind TEXT NOT NULL, name TEXT NOT NULL, platform TEXT, variant TEXT, region TEXT,"
            " condition TEXT NOT NULL DEFAULT 'loose', has_box INTEGER NOT NULL DEFAULT 0,"
            " has_manual INTEGER NOT NULL DEFAULT 0, quantity INTEGER NOT NULL DEFAULT 1,"
            " paid REAL, bought TEXT, notes TEXT,"
            # The Gameye link: null for a custom item. `gameye` is the record as it was
            # picked (title, url, image, platform, region, year); `prices` the latest scrape.
            " gameye_id INTEGER, gameye TEXT, prices TEXT, priced_at TEXT,"
            # The hand-set value, when it was set, and every earlier one.
            " manual_value REAL, manual_at TEXT, manual_log TEXT,"
            " created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        have = {r[1] for r in self._db.execute("PRAGMA table_info(hardware)")}
        for col, kind in _PART_COLUMNS.items():
            if col not in have:
                self._db.execute(f"ALTER TABLE hardware ADD COLUMN {col} {kind}")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS hardware_builds("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
            " type TEXT NOT NULL DEFAULT 'desktop', built TEXT, notes TEXT,"
            " created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        # pcprice.watch's tracked models, for the part editor's picker (#149).
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS pcprice_models("
            " id TEXT PRIMARY KEY, name TEXT NOT NULL, part_type TEXT NOT NULL, fetched_at TEXT NOT NULL)"
        )
        self._db.commit()

    # -- reads -------------------------------------------------------------------
    def _item(self, r: sqlite3.Row) -> dict:
        link = json.loads(r["gameye"]) if r["gameye"] else None
        prices = json.loads(r["prices"]) if r["prices"] else None
        qty = max(1, r["quantity"] or 1)
        value, source = None, None
        if r["gameye_id"] is not None:
            value = gameye_value(r["condition"], r["has_box"], r["has_manual"], r["quantity"], prices)
            source = "gameye" if value is not None else None
        model = json.loads(r["pcw"]) if r["pcw_id"] and r["pcw"] else None
        market = json.loads(r["pcw_prices"]) if r["pcw_id"] and r["pcw_prices"] else None
        if value is None and market and market.get("median") is not None:
            # A pcprice.watch median (#149): a PC part's market estimate, never counted.
            value, source = round(market["median"] * qty, 2), "market"
        manual = r["manual_value"]
        if value is not None:
            pass
        elif manual is not None:
            # A custom item, or a linked one Gameye hasn't priced: still worth showing,
            # still labelled as the owner's own number, still never added in.
            source, value = "manual", round(manual * qty, 2)
        return {
            "id": r["id"], "kind": r["kind"], "name": r["name"], "platform": r["platform"],
            "variant": r["variant"], "region": r["region"], "condition": r["condition"],
            "hasBox": bool(r["has_box"]), "hasManual": bool(r["has_manual"]),
            "quantity": r["quantity"], "paid": r["paid"], "bought": r["bought"], "notes": r["notes"],
            "partKind": r["part_kind"], "make": r["make"], "specs": r["specs"], "buildId": r["build_id"],
            "moves": json.loads(r["build_log"]) if r["build_log"] else [],
            "gameye": link, "image": image_url((link or {}).get("image")),
            "prices": prices, "pricedAt": r["priced_at"],
            "market": model, "marketPrices": market, "marketAt": r["pcw_at"],
            "manualValue": manual, "manualAt": r["manual_at"],
            "value": value, "valueSource": source,
            "createdAt": r["created_at"], "updatedAt": r["updated_at"],
        }

    def items(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM hardware ORDER BY platform COLLATE NOCASE, kind, name COLLATE NOCASE, id"
            ).fetchall()
        return [self._item(r) for r in rows]

    def get(self, item_id: int) -> dict | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM hardware WHERE id=?", (item_id,)).fetchone()
        return self._item(r) if r else None

    @staticmethod
    def totals(items: list[dict], builds: list[dict] | None = None) -> dict:
        """The hardware figure (Gameye-valued items only), the manual one beside it, and
        PC hardware's own estimate (eBay sold medians plus values set by hand), which is
        counted in neither."""
        kit = [i for i in items if i["kind"] != "part"]
        parts = [i for i in items if i["kind"] == "part"]
        priced = [i for i in kit if i["valueSource"] == "gameye"]
        manual = [i for i in kit if i["valueSource"] == "manual"]
        valued_parts = [i for i in parts if i["value"] is not None]
        return {
            "value": round(sum(i["value"] for i in priced), 2),
            "valued": len(priced),
            "manualValue": round(sum(i["value"] for i in manual), 2),
            "manualItems": len(manual),
            "items": len(kit),
            "units": sum(i["quantity"] for i in kit),
            "pc": {
                "builds": len(builds or []),
                "parts": len(parts),
                "spares": sum(1 for i in parts if i["buildId"] is None),
                "value": round(sum(i["value"] for i in valued_parts), 2),
                "valued": len(valued_parts),
                **_split(valued_parts),
            },
        }

    def valued_total(self) -> tuple[float, int]:
        """(total, items priced) for the daily value snapshot."""
        t = self.totals(self.items())
        return t["value"], t["valued"]

    def linked(self) -> list[tuple[int, int]]:
        """(item id, Gameye id) for every linked item, for the price refresh."""
        with self._lock:
            return [tuple(r) for r in self._db.execute(
                "SELECT id, gameye_id FROM hardware WHERE gameye_id IS NOT NULL ORDER BY id")]

    # -- writes ------------------------------------------------------------------
    def _manual_cols(self, current: sqlite3.Row | None, value) -> dict:
        """The manual-value columns after setting `value`: dated when it changes, with
        the value it replaces appended to the log."""
        old = current["manual_value"] if current else None
        if value is not None:
            value = round(float(value), 2)
        if current and value == old:
            return {}
        log_ = json.loads(current["manual_log"]) if current and current["manual_log"] else []
        if old is not None:
            log_.append({"value": old, "at": current["manual_at"]})
        return {"manual_value": value, "manual_at": _today() if value is not None else None,
                "manual_log": json.dumps(log_) if log_ else None}

    def _link_cols(self, link: dict | None) -> dict:
        if link is None:
            return {"gameye_id": None, "gameye": None, "prices": None, "priced_at": None}
        keep = {k: link.get(k) for k in ("id", "title", "url", "image", "platform", "region", "year", "kind")}
        return {"gameye_id": link["id"], "gameye": json.dumps(keep),
                "prices": json.dumps(link["prices"]) if link.get("prices") else None,
                "priced_at": _now()}

    @staticmethod
    def _plain_cols(fields: dict) -> dict:
        out = {}
        for api, col in _FIELDS:
            if api in fields:
                v = fields[api]
                out[col] = int(bool(v)) if col in ("has_box", "has_manual") else v
        if out.get("condition") in ("cib", "new"):
            out["has_box"] = out["has_manual"] = 1         # complete means both are there
        return out

    @staticmethod
    def _market_cols(market: dict | None) -> dict:
        """The pcprice.watch columns for `market` = {"model": model_record, "prices":
        price_record or None}, or None to unlink."""
        if market is None:
            return {"pcw_id": None, "pcw": None, "pcw_prices": None, "pcw_at": None}
        m = market["model"]
        return {"pcw_id": m["id"], "pcw": json.dumps({k: m.get(k) for k in ("id", "name", "partType")}),
                "pcw_prices": json.dumps(market["prices"]) if market.get("prices") else None,
                "pcw_at": _now()}

    def create(self, fields: dict, link: dict | None = None, manual_value=None, market=None) -> dict:
        cols = {**self._plain_cols(fields), **self._link_cols(link),
                **self._manual_cols(None, manual_value), **self._market_cols(market)}
        if fields.get("buildId") is not None:
            cols["build_id"] = fields["buildId"]
        cols["created_at"] = cols["updated_at"] = _now()
        names = ",".join(cols)
        with self._lock:
            cur = self._db.execute(
                f"INSERT INTO hardware({names}) VALUES({','.join('?' * len(cols))})", list(cols.values()))
            self._db.commit()
            item_id = cur.lastrowid
        return self.get(item_id)

    _UNCHANGED = object()

    def update(self, item_id: int, fields: dict, link=_UNCHANGED, manual_value=_UNCHANGED,
               market=_UNCHANGED) -> dict | None:
        """Change an item. `link` is a fresh Gameye record, None to unlink, or omitted to
        keep the current link (and its prices) as they are; `market` the same for a PC
        part's pcprice.watch model."""
        with self._lock:
            current = self._db.execute("SELECT * FROM hardware WHERE id=?", (item_id,)).fetchone()
            if not current:
                return None
            cols = self._plain_cols(fields)
            if link is not self._UNCHANGED:
                cols.update(self._link_cols(link))
            if manual_value is not self._UNCHANGED:
                cols.update(self._manual_cols(current, manual_value))
            if market is not self._UNCHANGED:
                cols.update(self._market_cols(market))
            if "buildId" in fields:
                cols.update(self._move_cols(current, fields["buildId"]))
            cols["updated_at"] = _now()
            sets = ",".join(f"{c}=?" for c in cols)
            self._db.execute(f"UPDATE hardware SET {sets} WHERE id=?", [*cols.values(), item_id])
            self._db.commit()
        return self.get(item_id)

    # -- PC builds (#143) ---------------------------------------------------------
    def _build_ref(self, build_id):
        """{id, name} for a move log entry, or None for spares. Caller holds the lock."""
        if build_id is None:
            return None
        r = self._db.execute("SELECT name FROM hardware_builds WHERE id=?", (build_id,)).fetchone()
        return {"id": build_id, "name": r[0] if r else None}

    def _move_cols(self, current: sqlite3.Row, build_id) -> dict:
        """The columns for installing a part in `build_id` (None = spares), logging the
        move with both builds' names as they were, so it reads right after a rename or
        a deleted build. Caller holds the lock."""
        if current["build_id"] == build_id:
            return {}
        log_ = json.loads(current["build_log"]) if current["build_log"] else []
        log_.append({"from": self._build_ref(current["build_id"]), "to": self._build_ref(build_id),
                     "at": _today()})
        return {"build_id": build_id, "build_log": json.dumps(log_)}

    def has_build(self, build_id: int) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM hardware_builds WHERE id=?", (build_id,)).fetchone() is not None

    def builds(self, items: list[dict] | None = None) -> list[dict]:
        """Every build with its parts' estimate: the sum, and how much of it is market."""
        items = self.items() if items is None else items
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM hardware_builds ORDER BY name COLLATE NOCASE, id").fetchall()
        out = []
        for r in rows:
            parts = [i for i in items if i["kind"] == "part" and i["buildId"] == r["id"]]
            valued = [i for i in parts if i["value"] is not None]
            out.append({
                "id": r["id"], "name": r["name"], "type": r["type"], "built": r["built"],
                "notes": r["notes"], "parts": len(parts), "valued": len(valued),
                "value": round(sum(i["value"] for i in valued), 2), **_split(valued),
                "createdAt": r["created_at"], "updatedAt": r["updated_at"],
            })
        return out

    def get_build(self, build_id: int) -> dict | None:
        return next((b for b in self.builds() if b["id"] == build_id), None)

    def create_build(self, fields: dict) -> dict:
        now = _now()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO hardware_builds(name,type,built,notes,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                (fields["name"], fields.get("type") or "desktop", fields.get("built"), fields.get("notes"), now, now))
            self._db.commit()
            build_id = cur.lastrowid
        return self.get_build(build_id)

    def update_build(self, build_id: int, fields: dict) -> dict | None:
        with self._lock:
            n = self._db.execute(
                "UPDATE hardware_builds SET name=?, type=?, built=?, notes=?, updated_at=? WHERE id=?",
                (fields["name"], fields.get("type") or "desktop", fields.get("built"), fields.get("notes"),
                 _now(), build_id)).rowcount
            self._db.commit()
        return self.get_build(build_id) if n else None

    def delete_build(self, build_id: int, parts: str) -> bool:
        """Remove a build. Its parts go to spares (`parts="spare"`, each move logged)
        or are deleted with it (`parts="delete"`)."""
        if parts not in ("spare", "delete"):
            raise ValueError("parts is 'spare' or 'delete'")
        with self._lock:
            if not self._db.execute("SELECT 1 FROM hardware_builds WHERE id=?", (build_id,)).fetchone():
                return False
            rows = self._db.execute("SELECT * FROM hardware WHERE build_id=?", (build_id,)).fetchall()
            if parts == "delete":
                self._db.execute("DELETE FROM hardware WHERE build_id=?", (build_id,))
            else:
                now = _now()
                for r in rows:
                    cols = self._move_cols(r, None)
                    self._db.execute("UPDATE hardware SET build_id=?, build_log=?, updated_at=? WHERE id=?",
                                     (None, cols["build_log"], now, r["id"]))
            self._db.execute("DELETE FROM hardware_builds WHERE id=?", (build_id,))
            self._db.commit()
        return True

    def move(self, item_id: int, build_id) -> dict | None:
        """Install a part in a build, or (None) take it out to spares."""
        with self._lock:
            current = self._db.execute("SELECT * FROM hardware WHERE id=?", (item_id,)).fetchone()
            if not current:
                return None
            cols = self._move_cols(current, build_id)
            if cols:
                cols["updated_at"] = _now()
                sets = ",".join(f"{c}=?" for c in cols)
                self._db.execute(f"UPDATE hardware SET {sets} WHERE id=?", [*cols.values(), item_id])
                self._db.commit()
        return self.get(item_id)

    def delete(self, item_id: int) -> bool:
        with self._lock:
            n = self._db.execute("DELETE FROM hardware WHERE id=?", (item_id,)).rowcount
            self._db.commit()
        return n > 0

    def set_prices(self, item_id: int, gameye_id: int, prices: dict | None) -> bool:
        """Store a fresh scrape, unless the item was re-linked or unlinked meanwhile."""
        with self._lock:
            n = self._db.execute(
                "UPDATE hardware SET prices=?, priced_at=? WHERE id=? AND gameye_id=?",
                (json.dumps(prices) if prices else None, _now(), item_id, gameye_id)).rowcount
            self._db.commit()
        return n > 0

    def refresh_prices(self, client, stop=None) -> int:
        """Re-price every linked item from Gameye. One request each, through the client's
        own limiter; a failed lookup keeps the last prices. Returns how many were updated."""
        n = 0
        for item_id, gid in self.linked():
            if stop is not None and stop.is_set():
                break
            try:
                rec = client.hardware_item(gid)
            except Exception as exc:              # keep the old price; try again next week
                log.warning("hardware %s: gameye %s lookup failed: %s", item_id, gid, exc)
                continue
            if rec is None:
                log.warning("hardware %s: gameye %s is gone or no longer hardware", item_id, gid)
                continue
            if self.set_prices(item_id, gid, rec.get("prices")):
                n += 1
        log.info("hardware: re-priced %d linked items", n)
        return n

    # -- pcprice.watch market prices (#149) -----------------------------------------
    def market_models(self, max_age_days: int = 7) -> tuple[list[dict], bool]:
        """The cached tracked models, and whether the list is due a refetch (never
        fetched, or fetched `max_age_days` or more ago)."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, name, part_type, fetched_at FROM pcprice_models ORDER BY part_type, name").fetchall()
        at = min((r[3] for r in rows), default=None)
        stale = at is None or (datetime.now(timezone.utc) - datetime.fromisoformat(at)).days >= max_age_days
        return [{"id": r[0], "name": r[1], "partType": r[2]} for r in rows], stale

    def set_market_models(self, models: list[dict]) -> int:
        """Replace the cached list, unless the fetch came back empty."""
        if not models:
            return 0
        now = _now()
        with self._lock:
            self._db.execute("DELETE FROM pcprice_models")
            self._db.executemany("INSERT OR REPLACE INTO pcprice_models VALUES(?,?,?,?)",
                                 [(m["id"], m["name"], m["partType"], now) for m in models])
            self._db.commit()
        return len(models)

    def market_linked(self) -> list[tuple[int, str]]:
        """(item id, model id) for every part linked to pcprice.watch."""
        with self._lock:
            return [tuple(r) for r in self._db.execute(
                "SELECT id, pcw_id FROM hardware WHERE pcw_id IS NOT NULL AND kind='part' ORDER BY id")]

    def set_market_prices(self, item_id: int, model_id: str, prices: dict | None) -> bool:
        """Store fresh prices, unless the part was re-linked or unlinked meanwhile. A
        model with too few sales this week (None) clears its old price rather than
        keeping a stale one; the part shows its manual value until it sells again."""
        with self._lock:
            n = self._db.execute(
                "UPDATE hardware SET pcw_prices=?, pcw_at=? WHERE id=? AND pcw_id=?",
                (json.dumps(prices) if prices else None, _now(), item_id, model_id)).rowcount
            self._db.commit()
        return n > 0

    def refresh_market(self, client, stop=None) -> int:
        """Refresh the model list, then re-price every linked part, one request each
        through the client's limiter. A failed lookup keeps the last prices. Returns
        how many parts were updated."""
        try:
            self.set_market_models(client.models())
        except Exception as exc:
            log.warning("pcprice: model list failed: %s", exc)
        n = 0
        for item_id, mid in self.market_linked():
            if stop is not None and stop.is_set():
                break
            try:
                prices = client.price(mid)
            except Exception as exc:              # keep the old price; try again next week
                log.warning("hardware %s: pcprice %s lookup failed: %s", item_id, mid, exc)
                continue
            if self.set_market_prices(item_id, mid, prices):
                n += 1
        log.info("hardware: re-priced %d parts from pcprice.watch", n)
        return n
