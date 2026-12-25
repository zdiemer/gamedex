"""One way to open the server's SQLite files, so they can all be backed up the same way.

Every store on the volume (accounts, edits, hardware, prefs, platforms, upc, enrichment,
translations, catalogue) opens its file through `open_db`. Two settings come with it:

  WAL journal mode. Litestream (the sidecar in templates/deployment.yaml) streams each
  database's write-ahead log to the replica volume, and it can only do that for a database
  in WAL mode. The mode is stored in the file itself, so setting it here also converts a
  database that was created in the old rollback-journal mode, the first time it is opened.

  A busy timeout. Litestream holds a read transaction open on every database and runs
  its own checkpoints, so a write can briefly find the file busy. Wait up to five
  seconds for it instead of failing with "database is locked".

An in-memory database (tests) reports journal mode "memory" and is otherwise unaffected.
"""

from __future__ import annotations

import sqlite3

BUSY_TIMEOUT_MS = 5000


def open_db(path, **kwargs) -> sqlite3.Connection:
    """sqlite3.connect for a store that shares its connection between threads.

    Callers still serialise access with their own lock, exactly as before; this only
    sets the journal mode and the busy timeout on the way in."""
    kwargs.setdefault("check_same_thread", False)
    kwargs.setdefault("timeout", BUSY_TIMEOUT_MS / 1000)
    db = sqlite3.connect(str(path), **kwargs)
    db.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    db.execute("PRAGMA journal_mode = WAL")
    return db
