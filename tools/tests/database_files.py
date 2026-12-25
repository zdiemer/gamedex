#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/database_files.py

How the server opens its SQLite files (dbfile.open_db). Litestream can only replicate a
database in WAL mode, so every store must come up in WAL: a new file, and one created
years ago in the old rollback-journal mode, converted in place without losing a row.
Pins the busy timeout too, since Litestream's own checkpoints can briefly hold the file,
and that each real store goes through the helper rather than a bare sqlite3.connect.
"""
import pathlib
import re
import sqlite3
import tempfile
import threading
import unittest

import dbfile
from dbfile import BUSY_TIMEOUT_MS, open_db

# The server's source, wherever it is mounted (the repo locally, /app/src in CI).
SRC = pathlib.Path(dbfile.__file__).resolve().parent


class OpenDb(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.dir.name) / "x.sqlite"

    def tearDown(self):
        self.dir.cleanup()

    def test_a_new_database_is_wal(self):
        db = open_db(self.path)
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        db.close()

    def test_an_old_rollback_journal_database_is_converted_and_keeps_its_rows(self):
        old = sqlite3.connect(self.path)
        old.execute("CREATE TABLE t(v TEXT)")
        old.executemany("INSERT INTO t VALUES (?)", [("a",), ("b",)])
        old.commit()
        self.assertEqual(old.execute("PRAGMA journal_mode").fetchone()[0], "delete")
        old.close()

        db = open_db(self.path)
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual([r[0] for r in db.execute("SELECT v FROM t ORDER BY v")], ["a", "b"])
        db.close()
        # The mode lives in the file: a plain connection afterwards sees WAL too.
        plain = sqlite3.connect(self.path)
        self.assertEqual(plain.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        plain.close()

    def test_busy_timeout_is_set(self):
        db = open_db(self.path)
        self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], BUSY_TIMEOUT_MS)
        db.close()

    def test_the_connection_is_shareable_between_threads(self):
        db = open_db(self.path)
        db.execute("CREATE TABLE t(v)")
        err = []

        def write():
            try:
                db.execute("INSERT INTO t VALUES (1)")
                db.commit()
            except Exception as exc:          # pragma: no cover - the failure being pinned
                err.append(exc)

        th = threading.Thread(target=write)
        th.start()
        th.join()
        self.assertEqual(err, [])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM t").fetchone()[0], 1)
        db.close()

    def test_a_writer_waits_out_a_reader_holding_the_file(self):
        """Litestream keeps a read transaction open; a write must still land."""
        db = open_db(self.path)
        db.execute("CREATE TABLE t(v)")
        db.commit()
        reader = sqlite3.connect(self.path)
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM t").fetchone()
        db.execute("INSERT INTO t VALUES (1)")
        db.commit()
        reader.rollback()
        reader.close()
        self.assertEqual(db.execute("SELECT COUNT(*) FROM t").fetchone()[0], 1)
        db.close()

    def test_memory_databases_still_work(self):
        db = open_db(":memory:")
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "memory")
        db.close()


class EveryStoreUsesIt(unittest.TestCase):
    def test_no_bare_connect_in_the_server(self):
        """A store opened with a bare sqlite3.connect stays in rollback-journal mode and
        Litestream refuses it, so the backup silently skips that database."""
        bare = [p.name for p in SRC.glob("*.py")
                if p.name != "dbfile.py" and re.search(r"\bsqlite3\.connect\(", p.read_text())]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()
