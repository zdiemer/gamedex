"""Server-side prefs: saved views and custom challenges, kept off the browser.

These used to live in localStorage, which means they exist on exactly one browser
on one machine — a challenge you set up on the desktop is invisible on the phone,
and clearing site data throws away work.

A tiny key/value table on the same PVC the enrichment cache uses. No schema per
pref type: the client owns the shape, the server just stores the JSON. That way a
new kind of pref needs no backend change.

One table per account: the owner's lives at PREFS_DB, everyone else's in their own
library folder (libraries.py), so this module never needs to know whose it is. The
browser keeps a localStorage mirror so the app still works offline — it's a PWA —
and so a failed write is never a lost edit (chrome.js wipes it when a different
account signs in on the same device).
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone

log = logging.getLogger("gamedex.prefs")

# Anything not on this list is refused, so a stray key can't fill the disk.
# picross: the daily streak, so it follows you between devices.
# dismissed: IGDB ids you've told the Recommendations tab you're not interested in. A
#   recommender with no way to say "no" asks the same question forever, and the answer
#   belongs to you rather than to the browser you happened to say it in.
# swiped: IGDB ids acted on in the Swipe deck, both passes and wants, so neither returns.
# swipeSettings: a one-item list containing that deck's year/genre/platform/score filters.
# pickers: named filter trees from the Pick tab. A picker is minutes of ticking boxes,
#   which is too much work to keep on one browser.
# dexle: the daily guess-the-game's streak, same shape as picross's.
# dexleProgress: today's guesses and hints, synced across the admin's devices.
# hilo: the daily higher-or-lower's record (best run, days played).
# hiloProgress: today's live deck position, synced across the admin's devices.
# pins: RNG slots held by a game you're already playing, so the phone and the desktop
#   agree about which of the three lanes are still free to roll.
# spooktober: the seasonal event's October calendar, {year: {day: matchKey}}. Kept per year
#   rather than replaced, so last October is still there to look back at — the client prunes
#   to the last five, which is a few KB.
# events: every seasonal event after Spooktober, in one object keyed by event id
#   ({"v":1,"ev":{"doors":{…},"bracket":{…}}}). One key rather than eleven, because a pref
#   key is an allowlist entry here and eleven of them to hold eleven small objects is a
#   schema the server does not want to know about. The client owns the shape and merges
#   per event on load (events.js).
# picrossProgress: today's half-solved grid, so a puzzle started on the phone carries on on the
#   desktop the way Dexle and Hi-Lo already do. {date, cells, solved, game, guessedEarly, at}.
# birthday: the Pick tab's month and day, as a one-item list ["MM-DD"]. Personal, not a
#   property of whichever browser you typed it into.
# dexlePractice / hiloPractice: the endless-practice tallies ({played, won} / {played, best}).
#   Separate keys so the two games never read-modify-write one shared object.
# theme: the light/dark choice, ["light"] / ["dark"], or [] to follow the OS.
# plan: the Plan tab's three queues — [{track, key}] in play order, at most 300 entries.
#   The order is the only thing that page stores; completion and status are read off the
#   sheet. A queue is minutes of deciding, and it has to be the same on every device.
KEYS = {"views", "challenges", "picross", "dexle", "dexleProgress", "hilo",
        "hiloProgress", "dismissed", "swiped", "swipeSettings", "pickers", "pins",
        "spooktober", "events", "plan", "picrossProgress", "birthday", "dexlePractice", "hiloPractice", "theme"}
MAX_BYTES = 256 * 1024      # a pref is a small list of definitions, not a payload


class PrefConflict(Exception):
    """The caller's copy is behind the server's. Carries what the server holds now, so the
    client can merge it in and retry without a second round trip."""

    def __init__(self, value, rev: int):
        super().__init__("pref has moved on")
        self.value = value
        self.rev = rev


class Prefs:
    """Every row carries `rev`, bumped on each write. A client that sends the rev it last saw
    (PUT with If-Match) is refused with the current copy if somebody else wrote in between.
    That is what stops a tab left open on the desktop for a week from silently overwriting
    everything the phone did in the meantime: the whole-object writes this table takes are
    last-writer-wins otherwise. Writes without If-Match keep the old unconditional behaviour,
    because the small array-shaped prefs still use it."""

    def __init__(self, db_path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS prefs("
            " key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT)"
        )
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(prefs)")}
        if "rev" not in cols:
            self._db.execute("ALTER TABLE prefs ADD COLUMN rev INTEGER NOT NULL DEFAULT 0")
        self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def get_all(self) -> dict:
        return self.get_all_with_revs()[0]

    def get_all_with_revs(self) -> tuple[dict, dict]:
        """Every pref, and every pref's rev — so a client syncing several keys can do it in
        one request and still send If-Match on each write."""
        with self._lock:
            rows = self._db.execute("SELECT key, value, rev FROM prefs").fetchall()
        out, revs = {}, {}
        for k, v, rev in rows:
            try:
                out[k] = json.loads(v)
            except Exception:
                continue          # a corrupt row must not take the whole response down
            revs[k] = int(rev or 0)
        return out, revs

    def get(self, key: str) -> tuple[object, int]:
        """(value, rev) for one key. A key never written is (None, 0)."""
        if key not in KEYS:
            raise ValueError(f"unknown pref key: {key}")
        with self._lock:
            row = self._db.execute("SELECT value, rev FROM prefs WHERE key=?", (key,)).fetchone()
        if not row:
            return None, 0
        try:
            return json.loads(row[0]), int(row[1] or 0)
        except Exception:
            return None, int(row[1] or 0)

    def put(self, key: str, value, expected_rev: int | None = None) -> int:
        """Store a pref and return its new rev. With expected_rev, refuse (PrefConflict) unless
        the stored rev still matches — 0 meaning "I believe nothing is stored yet"."""
        if key not in KEYS:
            raise ValueError(f"unknown pref key: {key}")
        blob = json.dumps(value, separators=(",", ":"))
        if len(blob) > MAX_BYTES:
            raise ValueError("pref too large")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            row = self._db.execute("SELECT value, rev FROM prefs WHERE key=?", (key,)).fetchone()
            cur = int(row[1] or 0) if row else 0
            if expected_rev is not None and expected_rev != cur:
                try:
                    held = json.loads(row[0]) if row else None
                except Exception:
                    held = None
                raise PrefConflict(held, cur)
            rev = cur + 1
            self._db.execute(
                "INSERT INTO prefs(key, value, updated_at, rev) VALUES(?,?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
                " updated_at=excluded.updated_at, rev=excluded.rev",
                (key, blob, now, rev),
            )
            self._db.commit()
        log.info("prefs: saved %s rev %d (%d bytes)", key, rev, len(blob))
        return rev
