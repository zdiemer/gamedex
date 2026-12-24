"""GameEye client (repurposed from zdiemer/GamesMaster GameyeClient).

Provides physical-collection market values by condition (Loose / CIB / New …)
for owned physical games. Only queried for games the sheet marks as owned +
physical (the enricher gates it), since it's rate limited to 500/hour. Prices
come back in cents; we return dollars. Matching reuses the ported validator.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

import requests

from constants import BROWSER_UA, HTTP_TIMEOUT
from excel_game import ExcelGame
from igdb import platform_from_str
from ratelimiter import RateLimiter
from match_validator import MatchValidator

log = logging.getLogger("gamedex.gameye")

_BASE = "https://www.gameye.app/api"


def _dollars(cents):
    return round(cents / 100, 2) if cents else None


def price_fields(price) -> dict:
    """Gameye's price block (cents) as the dollar fields games and hardware both store."""
    price = price or {}
    return {
        "priceLoose": _dollars(price.get("Loose")), "priceCib": _dollars(price.get("CIB")),
        "priceNew": _dollars(price.get("New")), "priceManual": _dollars(price.get("ManualPrice")),
        "priceBox": _dollars(price.get("BoxPrice")),
    }


# ---- hardware (#142) -------------------------------------------------------------
# Consoles and accessories are ordinary Gameye items under other categories: the same
# search endpoint and the same price block, just not cat=0. Only the owner picks a
# record (accessories share names across colour variants), so nothing here matches.
HARDWARE_CATEGORIES = {"console": 1, "accessory": 2}
_KIND_OF = {v: k for k, v in HARDWARE_CATEGORIES.items()}
IMAGE_BASE = "https://dt.gameye.app/data/streaming/images/items/v1/thumbs/med/"
# Gameye's country ids, as far as its own data shows them: the N64 System's records are
# dated to the Japanese (3), American (1) and European (15) launches. Others print as-is.
COUNTRIES = {1: "North America", 3: "Japan", 5: "Germany", 15: "Europe", 34: "World"}
_IMAGE_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*(?:/[A-Za-z0-9_][A-Za-z0-9_-]*)*\.(?:webp|jpe?g|png)")
_ITEM_URL = re.compile(r"gameye\.app/encyclopedia/(\d+)")


def image_url(file) -> str | None:
    """The thumbnail URL for a record's image path, or None for anything that isn't one."""
    if not isinstance(file, str) or not _IMAGE_FILE.fullmatch(file):
        return None
    return IMAGE_BASE + file


def item_id_from_url(text) -> int | None:
    """The encyclopedia id in a pasted Gameye link, or None."""
    m = _ITEM_URL.search(str(text or ""))
    return int(m.group(1)) if m else None


def hardware_record(rec, platforms=None) -> dict | None:
    """One Gameye record (a search hit or an /items answer) as a hardware candidate.

    None when it isn't a console or accessory. The two shapes differ in the id and the
    image (`id`/`image` in search, `item_id`/`images` by id); both are accepted."""
    kind = _KIND_OF.get(rec.get("category_id"))
    iid = rec.get("id") or rec.get("item_id")
    if not kind or not isinstance(iid, int):
        return None
    image = rec.get("image")
    if not image and isinstance(rec.get("images"), dict):
        groups = rec["images"]
        first = groups.get("0") or next((v for v in groups.values() if v), None)
        image = first[0] if first else None
    file = (image or {}).get("File")
    country = rec.get("country_id")
    year = None
    if rec.get("release_date"):
        year = datetime.fromtimestamp(rec["release_date"], tz=timezone.utc).year
    prices = price_fields(rec.get("price"))
    return {
        "id": iid, "kind": kind, "title": rec.get("title") or "",
        "platform": (platforms or {}).get(rec.get("platform_id")),
        "region": COUNTRIES.get(country, f"Region {country}" if country else None),
        "year": year,
        # Gameye's own one-liner, which is sometimes the only place a variant is named
        # ("Nintendo 64 Controller (Grey)" under a plain "Nintendo 64 Controller").
        "note": (rec.get("overview") or "").strip()[:200] or None,
        "url": f"https://www.gameye.app/encyclopedia/{iid}",
        "image": file if image_url(file) else None,
        "prices": prices if any(v is not None for v in prices.values()) else None,
    }


class GameEyeClient:
    def __init__(self):
        self._v = MatchValidator()
        self._limiter = RateLimiter(500 / 3600)     # 500/hour
        self._platforms = None

    @property
    def configured(self):
        return True

    def _platform_map(self):
        if self._platforms is None:
            self._limiter.wait()
            d = requests.get(f"{_BASE}/platforms", headers={"User-Agent": BROWSER_UA}, timeout=HTTP_TIMEOUT).json()
            self._platforms = {p["id"]: p["name"] for p in d.get("platforms", [])}
        return self._platforms

    def _search(self, title):
        self._limiter.wait()
        r = requests.get(f"{_BASE}/deep_search",
                         params={"offset": 0, "limit": 30, "title": title, "order": 0, "asc": 1, "cat": 0},
                         headers={"User-Agent": BROWSER_UA}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        return r.json().get("records") or []

    def override_from_url(self, title, url) -> dict | None:
        """Manual mapping: fetch a GameEye item directly by its encyclopedia id."""
        m = re.search(r"/encyclopedia/(\d+)", url)
        if not m:
            return None
        iid = m.group(1)
        self._limiter.wait()
        it = requests.get(f"{_BASE}/items/{iid}", headers={"User-Agent": BROWSER_UA}, timeout=HTTP_TIMEOUT).json()
        price = it.get("price") or {}
        if not (price.get("Loose") or price.get("CIB") or price.get("New")):
            return None
        return {"source": "gameye", "name": it.get("title"),
                "url": f"https://www.gameye.app/encyclopedia/{iid}", **price_fields(price)}

    def match(self, title, platform=None, year=None) -> dict | None:
        game = ExcelGame(title=title, platform=platform_from_str(platform), release_year=year)
        pmap = self._platform_map()
        for rec in self._search(title):
            if rec.get("release_type") != 0:        # standard releases only
                continue
            price = rec.get("price") or {}
            if not any(price.values()):
                continue
            pname = pmap.get(rec.get("platform_id"))
            years = []
            if rec.get("release_date"):
                years = [datetime.fromtimestamp(rec["release_date"], tz=timezone.utc).year]
            info = self._v.validate(game, rec["title"], [pname] if pname else [], years)
            if info.likely_match or (info.matched and not pname):
                return {"source": "gameye", "name": rec["title"],
                        "url": f"https://www.gameye.app/encyclopedia/{rec['id']}", **price_fields(price)}
        return None

    # Hardware calls go through the same limiter as game pricing: one 500/hour budget.
    def search_hardware(self, title, kind) -> list[dict]:
        """Console or accessory records for a title, each with its image and prices."""
        cat = HARDWARE_CATEGORIES[kind]
        pmap = self._platform_map()
        self._limiter.wait()
        r = requests.get(f"{_BASE}/deep_search",
                         params={"offset": 0, "limit": 30, "title": title, "order": 0, "asc": 1, "cat": cat},
                         headers={"User-Agent": BROWSER_UA}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        out = [hardware_record(rec, pmap) for rec in r.json().get("records") or []]
        return [c for c in out if c]

    def hardware_item(self, iid: int) -> dict | None:
        """One record by encyclopedia id, or None if it isn't a console or accessory."""
        pmap = self._platform_map()
        self._limiter.wait()
        r = requests.get(f"{_BASE}/items/{int(iid)}", headers={"User-Agent": BROWSER_UA}, timeout=HTTP_TIMEOUT)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        it = r.json()
        if not isinstance(it, dict) or it.get("error"):
            return None
        return hardware_record(it, pmap)
