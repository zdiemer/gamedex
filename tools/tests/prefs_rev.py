"""Pref revisions: a conditional write based on an old revision is refused with the
server's current copy, so a stale tab cannot overwrite another device's work."""
import os
import sqlite3
import tempfile
import unittest

import prefs as prefs_mod


class PrefRevisionTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "prefs.sqlite")
        self.p = prefs_mod.Prefs(self.path)

    def tearDown(self):
        self.dir.cleanup()

    def test_revisions_count_up_and_unconditional_writes_still_work(self):
        self.assertEqual(self.p.get("events"), (None, 0))
        self.assertEqual(self.p.put("events", {"a": 1}), 1)
        self.assertEqual(self.p.put("events", {"a": 2}), 2)      # no If-Match: old behaviour
        self.assertEqual(self.p.get("events"), ({"a": 2}, 2))
        self.assertEqual(self.p.get_all()["events"], {"a": 2})
        self.p.put("plan", [])
        self.assertEqual(self.p.get_all_with_revs(), ({"events": {"a": 2}, "plan": []}, {"events": 2, "plan": 1}))

    def test_stale_write_is_refused_with_current_copy(self):
        self.assertEqual(self.p.put("events", {"from": "phone"}, expected_rev=0), 1)
        with self.assertRaises(prefs_mod.PrefConflict) as c:
            self.p.put("events", {"from": "desktop"}, expected_rev=0)
        self.assertEqual((c.exception.value, c.exception.rev), ({"from": "phone"}, 1))
        self.assertEqual(self.p.put("events", {"from": "merged"}, expected_rev=1), 2)
        self.assertEqual(self.p.get("events"), ({"from": "merged"}, 2))

    def test_existing_table_gains_rev_column(self):
        self.p._db.close()
        os.remove(self.path)
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE prefs(key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT)")
        db.execute("INSERT INTO prefs VALUES('events', '{\"old\":true}', NULL)")
        db.commit()
        db.close()
        p = prefs_mod.Prefs(self.path)
        self.assertEqual(p.get("events"), ({"old": True}, 0))
        self.assertEqual(p.put("events", {"new": True}, expected_rev=0), 1)

    def test_new_keys_are_allowed_and_unknown_refused(self):
        for k in ("picrossProgress", "birthday", "dexlePractice", "hiloPractice", "theme", "subplatform"):
            self.p.put(k, [] if k in ("birthday", "theme", "subplatform") else {})
        with self.assertRaises(ValueError):
            self.p.put("nope", {})
        with self.assertRaises(ValueError):
            self.p.get("nope")


if __name__ == "__main__":
    unittest.main()
