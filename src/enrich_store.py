"""SQLite persistence for the Enricher: the connection and schema, row reads and writes,
the kv stamp table, and the bulk scans the light map and the recommender read through.

A mixin, not a class of its own: Enricher (enrich.py) inherits it, so every method is still
`enricher._get(...)` and the attributes it reads (`_db`, `_db_lock`, `_secondary`) live on the
one object. Nothing here touches the queues.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

from dbfile import open_db

_now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")


class EnricherStore:
    def _open_store(self, db_path):
        """Open the cache database and create or migrate its tables. Needs `_secondary` set."""
        self._db_lock = threading.Lock()
        self._db = open_db(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS enrichment(match_key TEXT PRIMARY KEY, igdb_id INTEGER,"
            " status TEXT, score INTEGER, data TEXT, updated_at TEXT, manual INTEGER DEFAULT 0)"
        )
        for src in self._secondary:
            self._db.execute(
                f"CREATE TABLE IF NOT EXISTS {src}(match_key TEXT PRIMARY KEY, status TEXT,"
                f" data TEXT, updated_at TEXT, manual INTEGER DEFAULT 0)"
            )
            if "manual" not in {r[1] for r in self._db.execute(f"PRAGMA table_info({src})")}:
                self._db.execute(f"ALTER TABLE {src} ADD COLUMN manual INTEGER DEFAULT 0")
        if "manual" not in {r[1] for r in self._db.execute("PRAGMA table_info(enrichment)")}:
            self._db.execute("ALTER TABLE enrichment ADD COLUMN manual INTEGER DEFAULT 0")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS value_history("
            " day TEXT PRIMARY KEY, total REAL, games INTEGER, priced INTEGER)"
        )
        # Hardware (#142) is its own figure beside `total`, so the game total stays
        # comparable with every row recorded before consoles were tracked.
        vh = {r[1] for r in self._db.execute("PRAGMA table_info(value_history)")}
        if "hardware" not in vh:
            self._db.execute("ALTER TABLE value_history ADD COLUMN hardware REAL")
        if "hw_priced" not in vh:
            self._db.execute("ALTER TABLE value_history ADD COLUMN hw_priced INTEGER")
        self._db.execute("CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)")
        self._db.commit()

    def identity_map(self) -> dict:
        """{match_key: {igdbId, status, source, name, manual}} for every key the matcher
        has decided — the joins the library database (library.py) promotes into game
        ids. One pass over the table, reading two fields out of each record rather
        than parsing the whole blob."""
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, status, manual, json_extract(data, '$.source'),"
                " json_extract(data, '$.name') FROM enrichment").fetchall()
        return {k: {"igdbId": gid, "status": status, "manual": bool(manual),
                    "source": source, "name": name}
                for k, gid, status, manual, source, name in rows}

    def _kv_get(self, k):
        with self._db_lock:
            row = self._db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def _kv_set(self, k, v):
        with self._db_lock:
            self._db.execute("INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)", (k, v))
            self._db.commit()

    def _table(self, src):
        return "enrichment" if src == "igdb" else src

    def _get(self, table, keys):
        if not keys:
            return {}
        out = {}
        with self._db_lock:
            qs = ",".join("?" * len(keys))
            rows = self._db.execute(
                f"SELECT match_key,status,data FROM {table} WHERE match_key IN ({qs})",
                keys).fetchall()
        for mk, status, data in rows:
            out[mk] = (status, json.loads(data) if data else None)
        return out

    def _status(self, table, key):
        with self._db_lock:
            row = self._db.execute(f"SELECT status FROM {table} WHERE match_key=?", (key,)).fetchone()
        return row[0] if row else None

    def _write_igdb(self, key, enrichment, score, manual):
        status = "matched" if enrichment else "no_match"
        with self._db_lock:
            if not manual:
                row = self._db.execute("SELECT manual FROM enrichment WHERE match_key=?", (key,)).fetchone()
                if row and row[0]:
                    return
            self._db.execute(
                "INSERT OR REPLACE INTO enrichment"
                "(match_key,igdb_id,status,score,data,updated_at,manual) VALUES(?,?,?,?,?,?,?)",
                (key, enrichment.get("igdbId") if enrichment else None, status, score,
                 json.dumps(enrichment) if enrichment else None, _now(), 1 if manual else 0),
            )
            self._db.commit()

    def _save_secondary(self, src, key, data, manual=False):
        with self._db_lock:
            if not manual:   # don't let an auto result clobber a manual override
                row = self._db.execute(f"SELECT manual FROM {src} WHERE match_key=?", (key,)).fetchone()
                if row and row[0]:
                    return
            self._db.execute(
                f"INSERT OR REPLACE INTO {src}(match_key,status,data,updated_at,manual) VALUES(?,?,?,?,?)",
                (key, "matched" if data else "no_match", json.dumps(data) if data else None,
                 _now(), 1 if manual else 0),
            )
            self._db.commit()

    def _manual(self, table, keys):
        """The subset of keys whose match was set by hand."""
        if not keys:
            return set()
        with self._db_lock:
            qs = ",".join("?" * len(keys))
            return {r[0] for r in self._db.execute(
                f"SELECT match_key FROM {table} WHERE manual=1 AND match_key IN ({qs})", keys)}

    def all_records(self):
        """{match_key: igdb record} for every matched game. Used by the recommender,
        which needs the `similar_games` list we've been storing all along."""
        out = {}
        for mk, data in self._light_rows("enrichment", "data"):
            if not data:
                continue
            try:
                out[mk] = json.loads(data)
            except (TypeError, ValueError):
                continue
        return out

    def resolved_no_match(self):
        """Keys we looked up and found nothing for — in NO source.

        The light map only carries MATCHED games, so the frontend cannot tell
        "still looking" from "looked, found nothing": both are simply absent. That
        is why an unmatchable game shimmered forever. Say so explicitly.

        A game counts as resolved only when the PRIMARY lookup has finished; the
        secondary sources can still be catching up without holding a cover hostage,
        since none of them provide one except as a fallback we would have stored.
        """
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key FROM enrichment WHERE status='no_match'"
            ).fetchall()
        return [r[0] for r in rows]

    def change_count(self):
        """The connection's total INSERT/UPDATE/DELETE count — a cheap monotonic version for
        cache invalidation (the /api/enrichment/all response cache keys on it, same as the
        light-map cache below)."""
        with self._db_lock:
            return self._db.total_changes

    def _light_rows(self, table, columns):
        # Keyset pages bound raw JSON memory and release the DB lock between
        # batches. Writes during the scan invalidate this version on the next
        # refresh; no single response needs a transaction spanning every table.
        last = None
        while True:
            where = " AND match_key > ?" if last is not None else ""
            with self._db_lock:
                rows = self._db.execute(
                    f"SELECT match_key,{columns} FROM {table} WHERE status='matched'"
                    f"{where} ORDER BY match_key LIMIT 256",
                    (last,) if last is not None else (),
                ).fetchall()
            if not rows:
                return
            last = rows[-1][0]
            yield from rows

    def get_secondary(self, src, key):
        if src not in self._secondary:
            return None
        entry = self._get(src, [key]).get(key)
        return entry[1] if (entry and entry[0] == "matched") else None
