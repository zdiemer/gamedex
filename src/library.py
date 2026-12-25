"""The library database: the collection as tables, keyed on IGDB, not spreadsheet rows.

Phase 3 of the rewrite (GitHub issue #49, epic #48). Today the Dropbox workbook is
the source of truth and this module runs in SHADOW: every poll imports the dataset
being served into library.sqlite, renders it back out, and records whether the
two agree (`parity`). Nothing reads the database for serving yet. Once parity has
stayed clean, the next release flips serving to the database and the workbook
becomes an import source whose changed cells are merged in.

Tables
------
  games         one row per game: `id` IS the IGDB id. Custom games (no IGDB
                entry: keitai, bootlegs, the no_match tail) get ids from
                CUSTOM_ID_BASE up, so the two ranges never collide. Universal
                metadata stays in the enrichment caches, which key on it.
  entries       your copies (the All Games sheet)
  playthroughs  your finished runs (Finished Games), each linked to the copy
  orders        On Order

The three personal tables share one shape:

  user_id   whose row it is. Every row is the owner's for now (OWNER_USER_ID);
            a column rather than a file per user, so there is one database to
            back up and nothing fans out across users.
  ident     the row's identity across imports (see _idents): the match key plus
            an ordinal for repeated rows, and the finish date for a playthrough.
            It is what keeps `id` stable while the workbook is still the source.
  game_id   the IGDB game, when the matcher (or a manual pin) confirmed one.
  cells     every column, exactly as served (JSON, so the sheet's 40-odd columns
            don't become 40 schema migrations, and so a render is exact).
  base      the cells as the spreadsheet last had them. `cells != base` is what
            "staged, not in the spreadsheet yet" means in table terms, and it is
            the merge base the flip needs: a cell changed in Excel since `base`
            is taken; one changed only here is kept; one changed in both is a
            conflict.
  staged    1 for a row that exists only here (added from the web).

JSON cells and integer keys keep the schema portable: nothing here needs more
than SQLite's json_extract, which Postgres has as ->>.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone

from dbfile import open_db

log = logging.getLogger("gamedex.library")

OWNER_USER_ID = 1
CUSTOM_ID_BASE = 1_000_000_000
PARITY_SAMPLE = 25           # mismatches kept in the report

# sheet -> (table, title column). The order is the render order.
TABLES = {"games": ("entries", "title"), "completed": ("playthroughs", "game"),
          "onOrder": ("orders", "title")}

_ROW_TABLE = """
CREATE TABLE IF NOT EXISTS {t}(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  ident TEXT NOT NULL,
  game_id INTEGER REFERENCES games(id),
  match_key TEXT,
  position INTEGER NOT NULL,
  cells TEXT NOT NULL,
  base TEXT,
  staged INTEGER NOT NULL DEFAULT 0,
  created_at TEXT, updated_at TEXT,
  {extra}
  UNIQUE(user_id, ident))
"""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _cells(row: dict) -> dict:
    """A row's columns: everything but the underscore-prefixed runtime markers
    (`_k`, `_rowId`, `_edited`…), which the app derives rather than stores."""
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _dump(d) -> str | None:
    return None if d is None else json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def _idents(sheet: str, rows: list) -> list:
    """A stable identity per row, in order.

    The match key alone repeats (two copies on one platform, a game finished twice),
    so each repeat takes the next ordinal; a playthrough's key also carries its finish
    date, so a new run of a game doesn't renumber the older ones. A row added from the
    web is its own staged id until the workbook has it.
    """
    seen, out = {}, []
    for r in rows:
        if r.get("_rowId"):
            out.append(f"add:{r['_rowId']}")
            continue
        base = r.get("_k") or ""
        if sheet == "completed":
            base = f"{base}@{r.get('date') or ''}"
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.append(f"{base}#{n}")
    return out


class Library:
    def __init__(self, path: str):
        self._path = path
        self._lock = threading.Lock()
        # Autocommit, with explicit BEGIN/COMMIT around a sync: one import is one
        # transaction, so a reader (or a crash) never sees half a workbook.
        self._db = open_db(path, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, kind TEXT NOT NULL,"
            " name TEXT, created_at TEXT, updated_at TEXT)")
        self._db.execute(_ROW_TABLE.format(t="entries", extra=""))
        self._db.execute(_ROW_TABLE.format(t="playthroughs", extra="entry_id INTEGER REFERENCES entries(id),"))
        self._db.execute(_ROW_TABLE.format(t="orders", extra=""))
        for t in ("entries", "playthroughs", "orders"):
            self._db.execute(f"CREATE INDEX IF NOT EXISTS {t}_game ON {t}(game_id)")
            self._db.execute(f"CREATE INDEX IF NOT EXISTS {t}_key ON {t}(user_id, match_key)")
        self._db.execute("CREATE TABLE IF NOT EXISTS sheet_columns(sheet TEXT PRIMARY KEY, spec TEXT NOT NULL)")
        self._db.execute("CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)")
        self._db.commit()

    # -- import ---------------------------------------------------------------
    def sync(self, served: dict, sheet_only: dict, identities: dict | None = None,
             user_id: int = OWNER_USER_ID) -> dict:
        """Mirror a dataset into the tables, then check the mirror renders it back.

        `served` is the dataset the app is serving (the workbook with the staged edits
        overlaid and `_k` stamped); it becomes `cells`. `sheet_only` is the same
        workbook before the overlay; it becomes `base`. `identities` is the enricher's
        {match_key: {igdbId, status, source, name}} (Enricher.identity_map).

        Rows are matched to their existing ids by `ident`, written only when they
        changed, and deleted when the workbook dropped them — the workbook is still
        the truth.
        """
        ids = identities or {}
        now = _now()
        stats = {"inserted": 0, "updated": 0, "deleted": 0, "unchanged": 0}
        with self._lock:
            db = self._db
            try:
                db.execute("BEGIN")
                games = {}
                for sheet, (table, _title) in TABLES.items():
                    rows = ((served or {}).get(sheet) or {}).get("rows") or []
                    db.execute("INSERT INTO sheet_columns(sheet, spec) VALUES(?,?)"
                               " ON CONFLICT(sheet) DO UPDATE SET spec=excluded.spec",
                               (sheet, _dump(((served or {}).get(sheet) or {}).get("columns") or [])))
                    bases = self._bases(sheet, sheet_only)
                    want = {}
                    for pos, (ident, r) in enumerate(zip(_idents(sheet, rows), rows)):
                        key = r.get("_k")
                        hit = ids.get(key) or {}
                        gid = hit.get("igdbId") if hit.get("status") == "matched" else None
                        if gid:
                            games.setdefault(int(gid), hit.get("name"))
                        staged = 1 if r.get("_rowId") else 0
                        want[ident] = (int(gid) if gid else None, key, pos, _dump(_cells(r)),
                                       None if staged else _dump(bases.get(ident)), staged)
                    have = {row[0]: row[1:] for row in db.execute(
                        f"SELECT ident, game_id, match_key, position, cells, base, staged FROM {table}"
                        " WHERE user_id=?", (user_id,))}
                    for ident, vals in want.items():
                        if ident not in have:
                            db.execute(
                                f"INSERT INTO {table}(user_id, ident, game_id, match_key, position, cells,"
                                " base, staged, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (user_id, ident, *vals, now, now))
                            stats["inserted"] += 1
                        elif tuple(have[ident]) != vals:
                            db.execute(
                                f"UPDATE {table} SET game_id=?, match_key=?, position=?, cells=?, base=?,"
                                " staged=?, updated_at=? WHERE user_id=? AND ident=?",
                                (*vals, now, user_id, ident))
                            stats["updated"] += 1
                        else:
                            stats["unchanged"] += 1
                    gone = [i for i in have if i not in want]
                    for i in gone:
                        db.execute(f"DELETE FROM {table} WHERE user_id=? AND ident=?", (user_id, i))
                    stats["deleted"] += len(gone)
                # A playthrough belongs to the copy it was finished on: same match key.
                db.execute(
                    "UPDATE playthroughs SET entry_id=(SELECT MIN(e.id) FROM entries e"
                    " WHERE e.user_id=playthroughs.user_id AND e.match_key=playthroughs.match_key)"
                    " WHERE user_id=?", (user_id,))
                for gid, name in games.items():
                    db.execute("INSERT INTO games(id, kind, name, created_at, updated_at)"
                               " VALUES(?, 'igdb', ?, ?, ?) ON CONFLICT(id) DO UPDATE SET"
                               " name=COALESCE(excluded.name, games.name), updated_at=excluded.updated_at",
                               (gid, name, now, now))
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise
        report = self.parity(served, user_id)
        report.update({"at": now, "sync": stats, "links": self.links(ids, served)})
        self._kv_set("last_sync", _dump(report))
        return report

    @staticmethod
    def _bases(sheet: str, sheet_only: dict) -> dict:
        """{ident: cells} for the workbook as it is, before the overlay. The workbook's
        rows have no `_k` yet (the overlay runs before the enricher stamps it), so the
        key is computed the same way the enricher computes it."""
        from matchkey import match_key_for
        title = TABLES[sheet][1]
        rows = []
        for r in ((sheet_only or {}).get(sheet) or {}).get("rows") or []:
            r = dict(r)
            if not r.get("_k") and r.get(title):
                r["_k"] = match_key_for(r[title], r.get("platform"), r.get("releaseYear"))
            rows.append(r)
        return {i: _cells(r) for i, r in zip(_idents(sheet, rows), rows)}

    # -- render ---------------------------------------------------------------
    def render(self, user_id: int = OWNER_USER_ID) -> dict:
        """The dataset as the app serves it, built from the tables alone:
        {sheet: {columns, rows}} with each row's cells in sheet order."""
        out = {}
        with self._lock:
            specs = dict(self._db.execute("SELECT sheet, spec FROM sheet_columns"))
            for sheet, (table, _title) in TABLES.items():
                rows = [json.loads(c) for (c,) in self._db.execute(
                    f"SELECT cells FROM {table} WHERE user_id=? ORDER BY position", (user_id,))]
                out[sheet] = {"columns": json.loads(specs.get(sheet) or "[]"), "rows": rows}
        return out

    def parity(self, served: dict, user_id: int = OWNER_USER_ID) -> dict:
        """Does the database render exactly the dataset being served? The rows are
        compared column by column, without the runtime markers (`_k`, `_edited`…)."""
        mine = self.render(user_id)
        mismatches, checked = [], 0
        for sheet in TABLES:
            want = ((served or {}).get(sheet) or {})
            got = mine.get(sheet) or {}
            if (want.get("columns") or []) != (got.get("columns") or []):
                mismatches.append({"sheet": sheet, "what": "columns"})
            wrows, grows = want.get("rows") or [], got.get("rows") or []
            if len(wrows) != len(grows):
                mismatches.append({"sheet": sheet, "what": "count", "served": len(wrows), "library": len(grows)})
            for pos, (w, g) in enumerate(zip(wrows, grows)):
                checked += 1
                wc = _cells(w)
                if wc != g:
                    cols = sorted(k for k in set(wc) | set(g) if wc.get(k) != g.get(k))
                    mismatches.append({"sheet": sheet, "what": "row", "position": pos,
                                       "title": wc.get(TABLES[sheet][1]), "columns": cols})
        return {"ok": not mismatches, "checked": checked, "mismatchCount": len(mismatches),
                "mismatches": mismatches[:PARITY_SAMPLE]}

    # -- reporting --------------------------------------------------------------
    @staticmethod
    def links(identities: dict, served: dict) -> dict:
        """How much of the collection already hangs off an IGDB id, and what the rest
        is: the triage list for custom games."""
        out = {"igdb": 0, "fallback": 0, "noMatch": 0, "unresolved": 0}
        seen = set()
        for r in ((served or {}).get("games") or {}).get("rows") or []:
            k = r.get("_k")
            if not k or k in seen:
                continue
            seen.add(k)
            hit = (identities or {}).get(k) or {}
            if hit.get("status") == "matched" and hit.get("igdbId"):
                out["igdb"] += 1
            elif hit.get("status") == "matched":
                out["fallback"] += 1          # IGN / Steam / LaunchBox / Keitai Wiki: a custom game
            elif hit.get("status") == "no_match":
                out["noMatch"] += 1
            else:
                out["unresolved"] += 1
        out["copies"] = len(seen)
        return out

    def status(self) -> dict:
        with self._lock:
            counts = {t: self._db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("games", "entries", "playthroughs", "orders")}
            pending = {t: self._db.execute(
                f"SELECT COUNT(*) FROM {t} WHERE staged=1 OR base IS NULL OR cells<>base").fetchone()[0]
                for t in ("entries", "playthroughs", "orders")}
            orphan_runs = self._db.execute(
                "SELECT COUNT(*) FROM playthroughs WHERE entry_id IS NULL").fetchone()[0]
        last = self._kv_get("last_sync")
        return {"counts": counts, "differFromSheet": pending, "playthroughsWithoutCopy": orphan_runs,
                "lastSync": json.loads(last) if last else None}

    def _kv_get(self, k):
        with self._lock:
            row = self._db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def _kv_set(self, k, v):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO kv(k, v) VALUES(?,?)", (k, v))
            self._db.commit()


__all__ = ["Library", "OWNER_USER_ID", "CUSTOM_ID_BASE"]
