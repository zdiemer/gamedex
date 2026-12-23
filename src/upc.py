"""Barcodes to games, for "do I already own this?" in a shop (#57).

A scanned UPC goes through three steps:

1. Learned: a barcode the owner has already pointed at a game answers straight away,
   with no network call. That table only grows from the owner's own corrections, so it
   is the source to trust first.
2. Product name: UPCitemdb's free trial endpoint turns the code into a retail title,
   such as "Super Mario 64 - Nintendo 64". It allows 100 lookups a day per IP and
   about six a minute, so every answer is kept for good in SQLite, including "they
   don't know it" (rechecked after 30 days). A refused call ("too fast", or the day's
   quota used up) is not stored, so it is asked again later.
3. Library match: the retail title is matched against the Games and On Order sheets
   with the same title folding as match keys (textnorm) and the sheet's platform
   spellings (platforms.py). The platform matters: owning Halo 2 on PC says nothing
   about the Xbox box in your hand.

Matching errs towards "not sure". A wrong "you own this" costs a game you meant to buy,
so `best` is only set when the title matches closely, the platform agrees, and no
other copy is close behind. Otherwise the candidates are shown and the owner picks one,
which then becomes a learned barcode.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import sqlite3
import threading
import time

import platforms
import textnorm

log = logging.getLogger("gamedex.upc")

TRIAL_URL = "https://api.upcitemdb.com/prod/trial/lookup"
UNKNOWN_TTL = 30 * 86400            # "they don't know it" is asked again after this


def normalize_code(raw) -> str | None:
    """The barcode as digits, or None if it isn't a valid UPC-A, EAN-13 or EAN-8.

    An EAN-13 that starts with 0 is the UPC-A with a leading zero (scanners report
    either), so it is folded to the 12-digit form and both spellings share one entry."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 13 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) not in (8, 12, 13):
        return None
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return digits if (10 - total % 10) % 10 == check else None


# ---- the retail title ---------------------------------------------------------------

# How shops and listings spell platforms that the sheet's own names and platforms.py's
# aliases don't already cover. Each must name exactly one sheet platform.
RETAIL_PLATFORMS = {
    "wii": "Nintendo Wii", "wii u": "Nintendo Wii U", "gamecube": "Nintendo GameCube",
    "switch": "Nintendo Switch", "switch 2": "Nintendo Switch 2",
    "ds": "Nintendo DS", "nintendo dsi": "Nintendo DS",
    "gba": "Game Boy Advance", "gbc": "Game Boy Color",
    "psp": "PlayStation Portable", "ps3": "PlayStation 3", "ps4": "PlayStation 4",
    "ps5": "PlayStation 5", "ps vita": "PlayStation Vita", "playstation one": "PlayStation",
    "xbox one": "Xbox One", "xbox series x": "Xbox Series X|S",
    "windows": "PC", "pc dvd": "PC", "pc cd-rom": "PC", "pc cd rom": "PC",
    "super nes": "SNES", "nintendo 64": "Nintendo 64",
}

# Listing furniture that is never part of a game's name. Deliberately short: "new",
# "edition" and "complete" are all in real titles.
_JUNK = re.compile(
    r"\b(?:brand new|factory sealed|sealed|video ?games?|game only|disc only|cartridge only|"
    r"cart only|tested|works|working|authentic|genuine|cleaned|battery|replica|reproduction|"
    r"repro|cib|complete in box|pre-?owned|used|ntsc|pal|us version|usa)\b", re.I)
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}")
_EDGE = re.compile(r"^[\s\-–—:,/|)\]}]+|[\s\-–—:,/|]+(?:for|on)?[\s\-–—:,/|]*$", re.I)


def _platform_spellings() -> dict:
    out = dict(platforms.PLATFORM_ALIASES)
    out.update({k: v for k, v in RETAIL_PLATFORMS.items() if platforms.platform_key(v) == v})
    out.update(platforms._CANONICAL)
    return out


_SPELLINGS = None


def find_platform(title: str):
    """(sheet platform, start, end) of the longest platform spelling in `title`, or
    (None, -1, -1). Longest wins, so "Game Boy Advance" beats "Game Boy" and "Xbox 360"
    beats "Xbox"."""
    global _SPELLINGS
    if _SPELLINGS is None:
        _SPELLINGS = sorted(_platform_spellings().items(), key=lambda kv: -len(kv[0]))
    low = title.lower()
    for spelling, name in _SPELLINGS:
        m = re.search(r"(?<![a-z0-9])" + re.escape(spelling) + r"(?![a-z0-9])", low)
        if m:
            return name, m.start(), m.end()
    return None, -1, -1


def clean_title(raw: str) -> tuple[str, str | None]:
    """(the game's name as a shop wrote it, sheet platform or None).

    "Super Mario 64 - Nintendo 64" -> ("Super Mario 64", "Nintendo 64"). The platform and
    anything after it go, when it comes after the name; a platform first ("Nintendo
    Switch Super Mario Odyssey") is cut out of the front instead."""
    s = raw or ""
    platform, a, b = find_platform(s)
    if platform:
        # "(Xbox 360)" counts as after the name: the open bracket isn't part of it.
        s = s[:a] if a > 0 and s[:a].strip(" -–—:,/|([{") else s[b:]
    s = _BRACKETS.sub(" ", s)
    s = re.sub(r"[(\[{]\s*$", "", s)
    s = _JUNK.sub(" ", s)
    s = re.sub(r"\s+", " ", s)
    prev = None
    while prev != s:
        prev, s = s, _EDGE.sub("", s).strip()
    s = re.sub(r"\s+(?:for|on)$", "", s, flags=re.I).strip()
    return s, platform


# ---- matching against the library ------------------------------------------------------

MATCH_SHEETS = ("games", "onOrder")


def _title_of(row: dict) -> str:
    return str(row.get("title") or row.get("game") or "")


def _score(q: str, t: str) -> float:
    """How well a library title key `t` explains the scanned title key `q`, 0..1."""
    if not q or not t:
        return 0.0
    if q == t:
        return 1.0
    sm = difflib.SequenceMatcher(None, q, t, autojunk=False)
    if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
        best = 0.0
    else:
        best = sm.ratio()
    # A library title wholly inside the scanned one ("supermario64" in a listing that
    # kept the maker's name). Never across a number: "halo" inside "halo2" is a
    # different game.
    i = q.find(t)
    if len(t) >= 4 and i >= 0:
        after = q[i + len(t):i + len(t) + 1]
        before = q[i - 1:i] if i else ""
        if not (after.isdigit() or (t[-1].isdigit() and after.isdigit()) or before.isdigit()):
            best = max(best, 0.6 + 0.35 * len(t) / len(q))
    return best


class Library:
    """The Games and On Order rows, keyed once per snapshot for matching."""

    def __init__(self, data: dict):
        self.rows = []
        seen = set()
        for sheet in MATCH_SHEETS:
            for r in (data.get(sheet) or {}).get("rows") or []:
                k = r.get("_k")
                if not k or (k, sheet) in seen:
                    continue
                seen.add((k, sheet))
                self.rows.append((textnorm.match_key(_title_of(r)), platforms.platform_key(r.get("platform")),
                                  k, sheet, r))

    def has(self, k: str) -> bool:
        return any(row[2] == k for row in self.rows)

    def match(self, title: str, platform: str | None, limit: int = 6) -> tuple[list, str | None]:
        """(candidates best first, the match key to call it, or None if not sure)."""
        q = textnorm.match_key(title)
        scored = {}
        for key, plat, k, sheet, r in self.rows:
            s = _score(q, key)
            if s < 0.55:
                continue
            same = bool(platform) and plat == platform
            rank = s + (0.08 if same else (-0.12 if platform else 0))
            prev = scored.get(k)
            if prev is None or rank > prev["rank"]:
                scored[k] = {"k": k, "sheet": sheet, "title": _title_of(r), "platform": r.get("platform") or "",
                             "score": round(s, 3), "samePlatform": same, "rank": rank}
        cands = sorted(scored.values(), key=lambda c: (-c["rank"], c["title"]))[:limit]
        best = None
        if cands:
            top = cands[0]
            rival = next((c for c in cands[1:] if c["samePlatform"] == top["samePlatform"]), None)
            clear = rival is None or top["score"] - rival["score"] >= 0.05
            if clear and ((top["samePlatform"] and top["score"] >= 0.9)
                          or (not platform and top["score"] >= 0.97)):
                best = top["k"]
        for c in cands:
            c.pop("rank")
        return cands, best


# ---- the store ---------------------------------------------------------------------------

class Barcodes:
    """Product names from UPCitemdb, cached for good, and the barcodes the owner taught."""

    def __init__(self, path, session=None, now=time.time):
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS lookups (code TEXT PRIMARY KEY, found INTEGER NOT NULL,"
                         " title TEXT, brand TEXT, raw TEXT, at REAL NOT NULL)")
        self._db.execute("CREATE TABLE IF NOT EXISTS learned (code TEXT PRIMARY KEY, mk TEXT NOT NULL,"
                         " at REAL NOT NULL)")
        self._db.commit()
        self._lock = threading.Lock()
        self._session = session
        self._now = now
        self._blocked_until = 0.0
        self._blocked_why = ""

    def _http(self):
        if self._session is None:
            import requests
            self._session = requests.Session()
        return self._session

    # learned ------------------------------------------------------------------------
    def learned(self, code: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT mk FROM learned WHERE code=?", (code,)).fetchone()
        return row[0] if row else None

    def learn(self, code: str, mk: str | None) -> None:
        with self._lock:
            if mk:
                self._db.execute("INSERT OR REPLACE INTO learned (code, mk, at) VALUES (?,?,?)",
                                 (code, mk, self._now()))
            else:
                self._db.execute("DELETE FROM learned WHERE code=?", (code,))
            self._db.commit()

    # product names ------------------------------------------------------------------
    def cached(self, code: str):
        with self._lock:
            row = self._db.execute("SELECT found, title, brand, at FROM lookups WHERE code=?", (code,)).fetchone()
        if not row:
            return None
        found, title, brand, at = row
        if found:
            return "ok", {"title": title, "brand": brand or ""}
        if self._now() - at < UNKNOWN_TTL:
            return "unknown", None
        return None

    def _store(self, code, found, title=None, brand=None, raw=None):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO lookups (code, found, title, brand, raw, at)"
                             " VALUES (?,?,?,?,?,?)", (code, int(found), title, brand, raw, self._now()))
            self._db.commit()

    def product(self, code: str):
        """(status, {"title", "brand"} or None). Status: ok, unknown (they have no such
        product), busy (asked too fast; try in a minute), quota (today's 100 are spent),
        error (couldn't reach them)."""
        hit = self.cached(code)
        if hit:
            return hit
        if self._now() < self._blocked_until:
            return self._blocked_why, None
        try:
            r = self._http().get(TRIAL_URL, params={"upc": code}, timeout=10,
                                 headers={"Accept": "application/json"})
            body = r.json()
        except Exception as e:
            log.warning("upcitemdb %s: %s", code, e)
            return "error", None
        status = str(body.get("code") or "")
        if status == "OK":
            items = body.get("items") or []
            title = next((str(i.get("title") or "").strip() for i in items if i.get("title")), "")
            if not title:
                self._store(code, False, raw=json.dumps(body)[:4000])
                return "unknown", None
            brand = str(items[0].get("brand") or "").strip()
            self._store(code, True, title, brand, json.dumps(items[0])[:4000])
            return "ok", {"title": title, "brand": brand}
        if status == "INVALID_UPC":
            self._store(code, False)
            return "unknown", None
        if status == "TOO_FAST":
            self._blocked_until, self._blocked_why = self._now() + 60, "busy"
            return "busy", None
        if status == "EXCEED_LIMIT":
            reset = r.headers.get("X-RateLimit-Reset") if hasattr(r, "headers") else None
            try:
                until = float(reset)
            except (TypeError, ValueError):
                until = self._now() + 3600
            self._blocked_until, self._blocked_why = max(until, self._now() + 60), "quota"
            return "quota", None
        log.warning("upcitemdb %s: %s %s", code, getattr(r, "status_code", "?"), status or body)
        return "error", None


def answer(code: str, barcodes: Barcodes, library: Library) -> dict:
    """Everything the scan dialog shows for one barcode."""
    out = {"code": code, "learned": None, "status": None, "product": None, "query": "",
           "platform": None, "candidates": [], "best": None}
    mk = barcodes.learned(code)
    if mk and library.has(mk):
        out["learned"] = out["best"] = mk
        hit = barcodes.cached(code)
        out["status"], out["product"] = hit if hit else ("ok", None)
    else:
        out["status"], out["product"] = barcodes.product(code)
    if out["product"]:
        out["query"], out["platform"] = clean_title(out["product"]["title"])
        out["candidates"], best = library.match(out["query"], out["platform"])
        if not out["best"]:
            out["best"] = best
    return out
