"""End-to-end tests for sign-up, verification, recovery and per-user libraries.

Imports the real app against a throwaway /data, with no IGDB credentials (so no
enricher) and no Dropbox URL (so the owner's workbook is injected by hand). Mail
is captured, not sent. Run from the repo root:

    PYTHONPATH=src python tools/tests/accounts_signup.py
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="gamedex-accounts-")
for _name in ("ACCOUNTS_DB", "CATALOGUE_DB", "EDITS_DB", "ENRICH_DB", "PREFS_DB",
              "PLATFORMS_DB", "TRANSLATIONS_DB"):
    os.environ[_name] = f"{_TMP}/{_name.lower()}.sqlite"
for _name in ("COVERS_CACHE", "DEXLE_DIR", "GAMETDB_DIR", "HILO_DIR", "IMG_CACHE_DIR",
              "MANUAL_CACHE_DIR", "MANUAL_COVER_DIR", "PCGW_DIR", "PICROSS_DIR",
              "PLATFORM_SHOTS_DIR", "WIKIDATA_DIR", "USERS_DIR"):
    os.environ[_name] = f"{_TMP}/{_name.lower()}"
os.environ.update(NAS_INDEX=f"{_TMP}/nas.json", IGDB_CLIENT_ID="", IGDB_CLIENT_SECRET="",
                  DROPBOX_XLSX_URL="", COOKIE_SECURE="false", SIGNUP_ENABLED="false",
                  ROMM_URL="")

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from fastapi.testclient import TestClient  # noqa: E402

import app as app_mod  # noqa: E402
import parse as parse_mod  # noqa: E402

SENT = []


def _capture(self, to, subject, paragraphs, url, button):
    SENT.append({"to": to, "subject": subject, "url": url})


app_mod.mailer_mod.Mailer._send = _capture
# The owner's workbook, by hand: one game, so leaks into other libraries are visible.
_owner_data = parse_mod.empty_dataset()
_owner_data["games"]["rows"].append({"title": "Owner Only Game", "platform": "SNES",
                                     "_k": "owneronlygame|snes|"})
app_mod.store._data = _owner_data
app_mod.store._hash = "owner-hash"
app_mod.ACCOUNTS.bootstrap("zachd", "owner-password-1")
app_mod.NAS_PATH.write_text("{}")
app_mod._nas = {"generatedAt": 1, "unindexed": [], "games": {"owneronlygame|snes|": {}}}


def token_from(mail) -> str:
    return re.search(r"#\w+=(.+)$", mail["url"]).group(1)


def client() -> TestClient:
    return TestClient(app_mod.app, base_url="http://testserver")


def open_signups():
    app_mod.SIGNUP_ENABLED = True
    app_mod.MAILER._key = "k"
    app_mod.MAILER._sender = "noreply@example.test"
    app_mod.MAILER.base_url = "https://example.test"


def close_signups():
    app_mod.SIGNUP_ENABLED = False
    app_mod.MAILER._key = ""


def signup(c, name, email, pw="correct-horse-1"):
    SENT.clear()
    r = c.post("/api/signup", json={"username": name, "email": email, "password": pw})
    assert r.status_code == 200, r.text
    r = c.post("/api/verify", json={"token": token_from(SENT[-1])})
    assert r.status_code == 200, r.text
    return c


class SignupGate(unittest.TestCase):
    def test_closed_without_flag_or_mail(self):
        close_signups()
        c = client()
        self.assertFalse(c.get("/api/me").json()["signupOpen"])
        r = c.post("/api/signup", json={"username": "abc", "email": "a@b.co", "password": "x" * 10})
        self.assertEqual(r.status_code, 403)
        # The flag alone is not enough: no mail, no sign-ups.
        app_mod.SIGNUP_ENABLED = True
        self.assertFalse(c.get("/api/me").json()["signupOpen"])
        r = c.post("/api/password/forgot", json={"email": "a@b.co"})
        self.assertEqual(r.status_code, 503)
        close_signups()


class SignupFlow(unittest.TestCase):
    def setUp(self):
        open_signups()
        app_mod._SIGNUP_IP.reset("testclient")
        app_mod._SIGNUP_ALL.reset("*")

    def test_signup_verify_login(self):
        c = client()
        SENT.clear()
        r = c.post("/api/signup", json={"username": "Alice", "email": "Alice@Example.com",
                                        "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(SENT[-1]["to"], "alice@example.com")
        self.assertIn("https://example.test/#verify=", SENT[-1]["url"])
        # Unverified: the right password is refused, with a reason.
        r = c.post("/api/login", json={"username": "alice", "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["code"], "unverified")
        # Duplicate name and email.
        r = c.post("/api/signup", json={"username": "alice", "email": "x@example.com",
                                        "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/signup", json={"username": "alice2", "email": "alice@example.com",
                                        "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 400)
        tok = token_from(SENT[0])
        r = c.post("/api/verify", json={"token": tok})
        self.assertEqual(r.status_code, 200)
        me = c.get("/api/me").json()
        self.assertTrue(me["authenticated"])
        self.assertEqual(me["role"], "user")
        self.assertFalse(me["owner"])
        self.assertFalse(me["admin"])
        # A token works once.
        self.assertEqual(c.post("/api/verify", json={"token": tok}).status_code, 400)
        # Login by email works too.
        c2 = client()
        r = c2.post("/api/login", json={"username": "ALICE@example.com", "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 200)

    def test_validation(self):
        c = client()
        for body, why in [
            ({"username": "ab", "email": "v@example.com", "password": "correct-horse-1"}, "short name"),
            ({"username": "admin", "email": "v@example.com", "password": "correct-horse-1"}, "reserved"),
            ({"username": "valid", "email": "nope", "password": "correct-horse-1"}, "bad email"),
            ({"username": "valid", "email": "v@example.com", "password": "short"}, "short pw"),
        ]:
            self.assertEqual(c.post("/api/signup", json=body).status_code, 400, why)

    def test_mail_failure_rolls_back(self):
        c = client()
        real = app_mod.mailer_mod.Mailer._send

        def boom(*a, **k):
            raise app_mod.mailer_mod.MailError("down")
        app_mod.mailer_mod.Mailer._send = boom
        try:
            r = c.post("/api/signup", json={"username": "flaky", "email": "flaky@example.com",
                                            "password": "correct-horse-1"})
            self.assertEqual(r.status_code, 503)
        finally:
            app_mod.mailer_mod.Mailer._send = real
        # Nothing was left holding the name.
        r = c.post("/api/signup", json={"username": "flaky", "email": "flaky@example.com",
                                        "password": "correct-horse-1"})
        self.assertEqual(r.status_code, 200)

    def test_forgot_and_reset(self):
        c = signup(client(), "bob", "bob@example.com")
        other = client()
        SENT.clear()
        r = other.post("/api/password/forgot", json={"email": "bob@example.com"})
        self.assertEqual(r.status_code, 200)
        r = other.post("/api/password/forgot", json={"email": "nobody@example.com"})
        self.assertEqual(r.status_code, 200)            # same answer, no mail
        self.assertEqual(len(SENT), 1)
        tok = token_from(SENT[0])
        self.assertEqual(other.post("/api/password/reset",
                                    json={"token": tok, "password": "x"}).status_code, 400)
        r = other.post("/api/password/reset", json={"token": tok, "password": "new-password-22"})
        self.assertEqual(r.status_code, 200)
        # The old session is revoked; the new password works.
        self.assertFalse(c.get("/api/me").json()["authenticated"])
        r = client().post("/api/login", json={"username": "bob", "password": "new-password-22"})
        self.assertEqual(r.status_code, 200)

    def test_email_change(self):
        c = signup(client(), "carol", "carol@example.com")
        SENT.clear()
        r = c.post("/api/account/email", json={"password": "correct-horse-1",
                                               "email": "carol2@example.com"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(SENT[-1]["to"], "carol2@example.com")
        self.assertEqual(c.get("/api/me").json()["email"], "carol@example.com")
        r = client().post("/api/account/email/confirm", json={"token": token_from(SENT[-1])})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get("/api/me").json()["email"], "carol2@example.com")

    def test_login_throttle(self):
        c = client()
        codes = [c.post("/api/login", json={"username": "victim", "password": "nope"}).status_code
                 for _ in range(12)]
        self.assertEqual(codes[:10], [401] * 10)
        self.assertEqual(codes[-1], 429)


class Libraries(unittest.TestCase):
    def setUp(self):
        open_signups()
        app_mod._SIGNUP_IP.reset("testclient")
        app_mod._SIGNUP_ALL.reset("*")

    def sheet(self, c):
        r = c.get("/api/data")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Cookie", r.headers.get("vary", ""))
        return [g["title"] for g in r.json()["sheets"]["games"]["rows"]]

    def test_isolation(self):
        public = client()
        self.assertEqual(self.sheet(public), ["Owner Only Game"])
        dave = signup(client(), "dave", "dave@example.com")
        erin = signup(client(), "erin", "erin@example.com")
        self.assertEqual(self.sheet(dave), [])            # a new account starts empty
        r = dave.post("/api/games", json={"platform": "Nintendo Switch",
                                          "fields": {"title": "Dave's Game", "owned": True}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.sheet(dave), ["Dave's Game"])
        self.assertEqual(self.sheet(erin), [])
        self.assertEqual(self.sheet(public), ["Owner Only Game"])
        # Duplicate copy refused with the per-user wording.
        r = dave.post("/api/games", json={"platform": "Nintendo Switch",
                                          "fields": {"title": "Dave's Game"}})
        self.assertEqual(r.status_code, 409)
        self.assertIn("your library", r.json()["error"])
        # Quick-log edit on the added row.
        key = r.json()["matchKey"]
        r = dave.post("/api/edits", json={"key": key, "column": "rating", "value": 0.8})
        self.assertEqual(r.status_code, 200, r.text)
        row = dave.get("/api/data").json()["sheets"]["games"]["rows"][0]
        self.assertEqual(row["rating"], 0.8)
        # Erin cannot edit Dave's row: it isn't in her library.
        r = erin.post("/api/edits", json={"key": key, "column": "rating", "value": 0.1})
        self.assertEqual(r.status_code, 404)

    def test_prefs_isolated(self):
        fay = signup(client(), "fay", "fay@example.com")
        gus = signup(client(), "gus", "gus@example.com")
        self.assertEqual(fay.put("/api/prefs/theme", json=["dark"]).status_code, 200)
        self.assertEqual(fay.get("/api/prefs").json()["prefs"]["theme"], ["dark"])
        self.assertNotIn("theme", gus.get("/api/prefs").json()["prefs"])
        self.assertEqual(client().put("/api/prefs/theme", json=["dark"]).status_code, 401)
        owner = client()
        owner.post("/api/login", json={"username": "zachd", "password": "owner-password-1"})
        self.assertNotIn("theme", owner.get("/api/prefs").json()["prefs"])

    def test_csv_import(self):
        hal = signup(client(), "hal", "hal@example.com")
        csv = ("Name,Platform,Year,Owned,Rating\n"
               "Chrono Trigger,Super Nintendo Entertainment System,1995,yes,5\n"
               "Halo,Xbox,2001,no,80\n"
               "Mystery,Commodore 9000,1990,,\n"
               "Chrono Trigger,SNES,1995,,\n"
               ",PC,,,\n")
        r = hal.post("/api/library/csv", content=csv.encode())
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertEqual(out["added"], 2)
        self.assertEqual(out["duplicates"], 1)
        self.assertEqual(out["rejectedCount"], 2)
        rows = {g["title"]: g for g in hal.get("/api/data").json()["sheets"]["games"]["rows"]}
        self.assertEqual(rows["Chrono Trigger"]["platform"], "SNES")
        self.assertEqual(rows["Chrono Trigger"]["rating"], 1.0)
        self.assertEqual(rows["Halo"]["rating"], 0.8)
        r = hal.post("/api/library/csv", content=b"foo,bar\n1,2\n")
        self.assertEqual(r.status_code, 400)

    def test_workbook_import_rejects_garbage(self):
        ivy = signup(client(), "ivy", "ivy@example.com")
        r = ivy.post("/api/library/workbook", content=b"not a zip")
        self.assertEqual(r.status_code, 400)

    def test_workbook_import(self):
        import io
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Games"
        ws.append(["Title", "Platform", "Release Year", "Owned"])
        ws.append(["Imported Game", "PC", 2020, 1])
        buf = io.BytesIO()
        wb.save(buf)
        jo = signup(client(), "joy", "joy@example.com")
        r = jo.post("/api/library/workbook", content=buf.getvalue())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.sheet(jo), ["Imported Game"])
        self.assertEqual(jo.get("/api/me").json()["library"], "workbook")
        self.assertEqual(jo.delete("/api/library/workbook").status_code, 200)
        self.assertEqual(self.sheet(jo), [])

    def test_owner_private_reads_and_admin_writes(self):
        kim = signup(client(), "kim", "kim@example.com")
        self.assertEqual(kim.get("/api/nas").json()["games"], {})
        self.assertFalse(kim.get("/api/romm").json()["enabled"])
        self.assertFalse(kim.get("/api/mine/all").json()["enabled"])
        self.assertEqual(kim.post("/api/refresh").status_code, 403)
        self.assertEqual(kim.post("/api/enrichment/override", json={"key": "x"}).status_code, 403)
        self.assertEqual(kim.get("/api/platforms").status_code, 403)
        self.assertEqual(kim.get("/components.html?embedded=1").status_code, 401)
        owner = client()
        owner.post("/api/login", json={"username": "zachd", "password": "owner-password-1"})
        me = owner.get("/api/me").json()
        self.assertTrue(me["owner"] and me["admin"])
        self.assertIn("owneronlygame|snes|", owner.get("/api/nas").json()["games"])
        self.assertEqual(self.sheet(owner), ["Owner Only Game"])

    def test_delete_account(self):
        lee = signup(client(), "lee", "lee@example.com")
        lee.post("/api/games", json={"platform": "PC", "fields": {"title": "Gone Soon"}})
        uid = lee.get("/api/me").json()
        path = Path(os.environ["USERS_DIR"])
        before = {p.name for p in path.iterdir()}
        self.assertEqual(lee.post("/api/account/delete", json={"password": "wrong"}).status_code, 403)
        exp = lee.get("/api/account/export")
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(exp.json()["addedRows"][0]["fields"]["title"], "Gone Soon")
        self.assertEqual(lee.post("/api/account/delete",
                                  json={"password": "correct-horse-1"}).status_code, 200)
        self.assertEqual(len(before - {p.name for p in path.iterdir()}), 1)
        self.assertEqual(client().post("/api/login", json={"username": "lee",
                                                           "password": "correct-horse-1"}).status_code, 401)
        self.assertTrue(uid)

    def test_owner_cannot_delete(self):
        owner = client()
        owner.post("/api/login", json={"username": "zachd", "password": "owner-password-1"})
        r = owner.post("/api/account/delete", json={"password": "owner-password-1"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
