"""One library per account: whose games /api/data serves, and where their writes go.

Before sign-ups there was one collection: the owner's Dropbox workbook, with
staged edits and prefs overlaid on it. Every other account now gets the same
three layers, kept in its own folder on the PVC:

    /data/users/<id>/workbook.xlsx   optional; an imported copy of a workbook in the
                                     owner's format (see parse.py for the columns)
    /data/users/<id>/edits.sqlite    games added from IGDB or a CSV import, plus
                                     quick-log edits (edits.py, unchanged)
    /data/users/<id>/prefs.sqlite    views, streaks, swipes, Plan (prefs.py, unchanged)

A folder per user, not a user_id column, for three reasons. The modules that own
these tables stay exactly as they were, so the owner's path through them is the
one that has been running for months. Deleting an account is deleting a
directory. And one user's write lock is never anyone else's.

The owner's library is the original arrangement, wrapped and not moved. It
keeps the Dropbox poller and the legacy /data/edits.sqlite and
/data/prefs.sqlite paths. Signed-out visitors still see it as the showcase.

What is shared stays shared. Enrichment (IGDB, HLTB, prices, art) is a fact
about a game, not about who owns it, so it stays in one cache keyed by match
key. Each library registers its keys with the enricher as a tenant
(Enricher.reindex(tenant=...)), and a game two people own is fetched once. The
daily puzzles are drawn from the owner's library, so everyone plays the same
one, Wordle-style.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
import shutil
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import edits as edits_mod
import parse as parse_mod
import prefs as prefs_mod
from matchkey import SHEET_TITLE

log = logging.getLogger("gamedex.libraries")

MAX_WORKBOOK_BYTES = 15 * 1024 * 1024
MAX_CSV_BYTES = 5 * 1024 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class LibraryError(ValueError):
    """An import or write the user can fix; the message is safe to show them."""


class OwnerLibrary:
    """The instance owner's library: the Dropbox workbook plus the legacy overlay files."""

    is_owner = True
    key = "owner"

    def __init__(self, store, edits, prefs, enricher=None):
        self.store = store
        self.edits = edits
        self.prefs = prefs
        self._enricher = enricher

    @property
    def ready(self) -> bool:
        return self.store.ready

    def snapshot(self) -> dict:
        snap = self.store.snapshot()
        snap["meta"]["library"] = {"kind": "dropbox", "owner": True}
        return snap

    def data(self):
        return self.store.snapshot()["data"]

    def reindex(self):
        """A write moved a row's identity: re-register this library's keys. sweep=False,
        because a single row must not re-crawl the whole unmatched tail."""
        data = self.data()
        if self._enricher and data:
            self._enricher.reindex(data, sweep=False)


class UserLibrary:
    """A signed-up account's library: an optional imported workbook plus the overlay."""

    is_owner = False

    def __init__(self, user_id: int, root: Path, enricher=None, max_rows: int = 10000):
        self.user_id = user_id
        self.key = f"u{user_id}"
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.edits = edits_mod.Edits(str(root / "edits.sqlite"), max_added=max_rows)
        self.prefs = prefs_mod.Prefs(str(root / "prefs.sqlite"))
        self._enricher = enricher
        self._lock = threading.Lock()
        self._data: dict | None = None
        self._hash: str | None = None
        self._updated: str | None = None
        self._kind = "empty"
        self.load()

    @property
    def workbook_path(self) -> Path:
        return self.root / "workbook.xlsx"

    @property
    def ready(self) -> bool:
        return self._data is not None

    def load(self) -> None:
        """(Re)build the served dataset: workbook (or nothing) -> overlay -> enricher."""
        wb = self.workbook_path
        if wb.is_file():
            raw = wb.read_bytes()
            try:
                parsed = parse_mod.parse_workbook(raw)
                digest, kind = hashlib.sha256(raw).hexdigest(), "workbook"
            except Exception as exc:          # a file that parsed on upload; be defensive
                log.warning("library %s: workbook unreadable (%s); serving empty", self.key, exc)
                parsed, digest, kind = parse_mod.empty_dataset(), "empty", "empty"
        else:
            parsed, digest, kind = parse_mod.empty_dataset(), "empty", "empty"
        try:
            self.edits.apply(parsed)
        except Exception as exc:
            log.warning("library %s: overlay failed: %s", self.key, exc)
        if self._enricher:
            self._enricher.reindex(parsed, sweep=False, tenant=self.key)
        with self._lock:
            self._data, self._hash, self._kind = parsed, digest, kind
            self._updated = _now()

    def snapshot(self) -> dict:
        with self._lock:
            data = self._data
            return {
                "data": data,
                "meta": {
                    "lastUpdated": self._updated,
                    "sourceHash": f"{self.key}:{self._hash}",
                    "refreshIntervalSeconds": None,
                    "counts": {k: len(v["rows"]) for k, v in (data or {}).items()},
                    "lastError": None,
                    "library": {"kind": self._kind, "owner": False},
                },
            }

    def data(self):
        with self._lock:
            return self._data

    def reindex(self):
        data = self.data()
        if self._enricher and data:
            self._enricher.reindex(data, sweep=False, tenant=self.key)

    # ---- imports ----------------------------------------------------------
    def import_workbook(self, raw: bytes) -> dict:
        """Replace this library's base with an uploaded workbook in the owner's format.
        Parsed before it is kept: a file that can't be read is refused, not stored."""
        if not raw:
            raise LibraryError("the file is empty")
        if len(raw) > MAX_WORKBOOK_BYTES:
            raise LibraryError("that workbook is larger than 15 MB")
        try:
            parsed = parse_mod.parse_workbook(raw)
        except Exception as exc:
            raise LibraryError("that isn't an .xlsx workbook this app can read") from exc
        counts = {k: len(v["rows"]) for k, v in parsed.items()}
        usable = sum(1 for r in parsed["games"]["rows"] if r.get("title") and r.get("platform"))
        if not usable:
            raise LibraryError(
                "no rows with a Title and a Platform on the first sheet. Use the CSV "
                "import for other spreadsheet layouts")
        if sum(counts.values()) > self.edits.max_added * 3:
            raise LibraryError("that workbook has more rows than a library can hold")
        tmp = self.workbook_path.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(self.workbook_path)
        self.load()
        return {"counts": counts}

    def remove_workbook(self) -> bool:
        if not self.workbook_path.exists():
            return False
        self.workbook_path.unlink()
        self.load()
        return True

    def import_csv(self, text: str) -> dict:
        """Add every usable line of a CSV as a library row. See csv_rows() for the columns
        it understands. Rows go through the same allowlist and coercion as the add form."""
        if len(text.encode("utf-8")) > MAX_CSV_BYTES:
            raise LibraryError("that CSV is larger than 5 MB")
        rows, rejected = csv_rows(text)
        if not rows and not rejected:
            raise LibraryError("no rows found in that CSV")
        data = self.data() or parse_mod.empty_dataset()
        existing = {r.get("_k") for r in data["games"]["rows"]}
        fresh, dupes = [], 0
        seen = set()
        for line, fields in rows:
            try:
                k = self.edits.key_for_fields("games", fields)
            except edits_mod.EditError as exc:
                rejected.append({"line": line, "reason": str(exc)})
                continue
            if k in existing or k in seen:
                dupes += 1
                continue
            seen.add(k)
            fresh.append((line, fields))
        staged, bad = self.edits.add_rows("games", [f for _, f in fresh])
        for i, reason in bad:
            rejected.append({"line": fresh[i][0], "reason": reason})
        self.load()
        if self._enricher:
            self._enricher.request(self.edits.added_keys(), front=False)
        rejected.sort(key=lambda r: r["line"])
        return {"added": len(staged), "duplicates": dupes,
                "rejected": rejected[:200], "rejectedCount": len(rejected)}

    def export(self) -> dict:
        return {"addedRows": self.edits.added_rows(), "pending": self.edits.pending(),
                "prefs": self.prefs.get_all(), "hasWorkbook": self.workbook_path.exists()}

    def close(self) -> None:
        self.edits.close()
        self.prefs.close()


# ---- CSV -----------------------------------------------------------------
# Header words -> sheet columns. Lower-cased and stripped of punctuation before lookup,
# so "Release Year", "release_year" and "Year" all land in the same place. Covers this
# app's own column names plus the obvious names other trackers export under.
_CSV_HEADERS = {
    "title": "title", "name": "title", "game": "title", "game title": "title",
    "platform": "platform", "system": "platform", "console": "platform",
    "platforms": "platform",
    "year": "releaseYear", "release year": "releaseYear",
    "release date": "releaseDate", "released": "releaseDate",
    "status": "playingStatus", "playing status": "playingStatus",
    "priority": "priority",
    "owned": "owned", "own": "owned",
    "completed": "completed", "beaten": "completed", "finished": "completed",
    "wishlisted": "wishlisted", "wishlist": "wishlisted",
    "format": "format", "condition": "condition",
    "rating": "rating", "score": "rating", "my rating": "rating",
    "hours": "completionTime", "hours played": "completionTime",
    "playtime": "completionTime", "completion time": "completionTime",
    "date purchased": "datePurchased", "purchased": "datePurchased",
    "purchase price": "purchasePrice", "price paid": "purchasePrice", "price": "purchasePrice",
    "date started": "dateStarted", "started": "dateStarted",
    "date completed": "dateCompleted", "date finished": "dateCompleted",
    "notes": "notes", "review": "notes",
    "genre": "genre", "developer": "developer", "publisher": "publisher",
    "franchise": "franchise", "region": "releaseRegion",
}
_TRUE = {"1", "y", "yes", "true", "x", "✓", "owned", "completed", "beaten"}
_FALSE = {"0", "n", "no", "false", ""}
_BOOL_COLS = {"owned", "completed", "wishlisted"}


def _header(h: str) -> str | None:
    folded = "".join(c if c.isalnum() else " " for c in (h or "").lower()).split()
    return _CSV_HEADERS.get(" ".join(folded))


def _rating(value: str):
    """A rating as the sheet's 0..1 fraction. Accepts 0..1, 0..5 stars, 0..10 and 0..100."""
    try:
        v = float(value.strip().rstrip("%"))
    except ValueError:
        return value
    for scale in (1, 5, 10, 100):
        if v <= scale:
            return round(v / scale, 4)
    return value


def csv_rows(text: str) -> tuple[list[tuple[int, dict]], list[dict]]:
    """Parse CSV text into ([(line, fields)], rejected). Only `title` and `platform` are
    required; the platform must map to one of the sheet's platform names."""
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        headers = next(reader)
    except StopIteration:
        return [], []
    cols = [_header(h) for h in headers]
    if "title" not in cols or "platform" not in cols:
        raise LibraryError("the CSV needs a Title (or Name) column and a Platform column")
    rows, rejected = [], []
    for line, raw in enumerate(reader, start=2):
        if not any((c or "").strip() for c in raw):
            continue
        fields = {}
        for col, value in zip(cols, raw):
            value = (value or "").strip()
            if not col or not value or col in fields:
                continue
            if col in _BOOL_COLS:
                low = value.lower()
                fields[col] = True if low in _TRUE else (False if low in _FALSE else value)
            elif col == "rating":
                fields[col] = _rating(value)
            elif col == "platform":
                # "PC, Mac": one row per copy, so the first platform listed wins.
                first = value.split(",")[0].split(";")[0].strip()
                mapped = edits_mod.sheet_platform(first)
                if not mapped:
                    rejected.append({"line": line, "reason": f"unknown platform {first!r}"})
                    fields = None
                    break
                fields[col] = mapped
            else:
                fields[col] = value
        if fields is None:
            continue
        if not fields.get("title") or not fields.get("platform"):
            rejected.append({"line": line, "reason": "missing title or platform"})
            continue
        rows.append((line, fields))
    return rows, rejected


class Libraries:
    """Opens libraries on demand and keeps the recently used ones open."""

    def __init__(self, root: Path, owner: OwnerLibrary, owner_id_fn, enricher=None,
                 max_open: int = 128, max_rows: int = 10000):
        self.root = root
        self.owner = owner
        self._owner_id = owner_id_fn
        self._enricher = enricher
        self._max_open = max_open
        self._max_rows = max_rows
        self._open: OrderedDict[int, UserLibrary] = OrderedDict()
        self._lock = threading.Lock()

    def path_for(self, user_id: int) -> Path:
        return self.root / str(int(user_id))

    def for_user(self, user: dict | None):
        """The library a request should read and write. Signed out, and the owner, get
        the owner's; everyone else gets their own."""
        if user is None or user["user_id"] == self._owner_id():
            return self.owner
        return self.get(user["user_id"])

    def get(self, user_id: int) -> UserLibrary:
        with self._lock:
            lib = self._open.get(user_id)
            if lib is not None:
                self._open.move_to_end(user_id)
                return lib
            lib = UserLibrary(user_id, self.path_for(user_id), self._enricher, self._max_rows)
            self._open[user_id] = lib
            while len(self._open) > self._max_open:
                _, old = self._open.popitem(last=False)
                old.close()
            return lib

    def delete(self, user_id: int) -> None:
        """Close and remove a user's library from disk (account deletion)."""
        with self._lock:
            lib = self._open.pop(user_id, None)
        if lib is not None:
            lib.close()
        if self._enricher:
            self._enricher.drop_tenant(f"u{int(user_id)}")
        path = self.path_for(user_id)
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)

    def warm(self, user_ids) -> None:
        """Register every existing library's keys with the enricher at boot, so a user's
        games keep enriching in the background whether or not they are online."""
        owner = self._owner_id()
        for uid in user_ids:
            if uid == owner or not self.path_for(uid).exists():
                continue
            try:
                self.get(uid)
            except Exception as exc:
                log.warning("library u%s failed to open: %s", uid, exc)
