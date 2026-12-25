"""library.py (issue #49): the shadow import, its render, and the parity check.

    PYTHONPATH=src python3 tools/tests/library_db.py
"""

import copy
import json
import os
import sys
import tempfile

import library as library_mod
from matchkey import match_key_for

FAILED = []


def check(label, got, want):
    if got != want:
        FAILED.append(f"{label}: got {got!r}, want {want!r}")
        print(f"  FAIL {label}: got {got!r}, want {want!r}")
    else:
        print(f"  ok   {label}")


def workbook():
    """The workbook as parse.py hands it over: no `_k` yet."""
    cols = lambda *keys: [{"key": k, "label": k.title(), "type": "text"} for k in keys]
    return {
        "games": {"columns": cols("title", "platform", "releaseYear", "rating", "notes"), "rows": [
            {"title": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995, "rating": 0.95,
             "notes": "Cart only"},
            # The same game twice on one platform: two copies, one match key.
            {"title": "Tetris", "platform": "Game Boy", "releaseYear": 1989, "rating": 0.8, "notes": None},
            {"title": "Tetris", "platform": "Game Boy", "releaseYear": 1989, "rating": 0.7, "notes": "Boxed"},
            {"title": "Sonic Daifugo", "platform": "DoJa", "releaseYear": 2003, "rating": None, "notes": None},
        ]},
        "completed": {"columns": cols("game", "platform", "date", "rating", "col"), "rows": [
            {"game": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995, "date": "2019-04-11",
             "rating": 0.95, "col": 41},
            {"game": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995, "date": "2024-02-02",
             "rating": 0.9, "col": 1500},
        ]},
        "onOrder": {"columns": cols("title", "platform", "vendor", "price"), "rows": [
            {"title": "Corpse Party", "platform": "Nintendo Switch", "vendor": "Amazon", "price": 38.86},
        ]},
    }


def serve(wb, edit=None, added=None):
    """What the app serves: the workbook with the overlay applied and `_k` stamped."""
    served = copy.deepcopy(wb)
    if edit:
        sheet, pos, col, val = edit
        served[sheet]["rows"][pos][col] = val
        served[sheet]["rows"][pos]["_edited"] = [col]
    if added:
        served["games"]["rows"].append(dict(added, _rowId="add:1", _added=True))
    for sheet, title in (("games", "title"), ("completed", "game"), ("onOrder", "title")):
        for r in served[sheet]["rows"]:
            r["_k"] = match_key_for(r[title], r.get("platform"), r.get("releaseYear"))
    return served


CT = match_key_for("Chrono Trigger", "Super Nintendo", 1995)
IDS = {CT: {"igdbId": 1252, "status": "matched", "name": "Chrono Trigger", "source": None},
       match_key_for("Tetris", "Game Boy", 1989): {"igdbId": 2836, "status": "matched", "name": "Tetris"},
       match_key_for("Sonic Daifugo", "DoJa", 2003): {"igdbId": None, "status": "matched", "source": "Keitai Wiki"}}

lib = library_mod.Library(os.path.join(tempfile.mkdtemp(), "library.sqlite"))
db = lib._db

print("a clean import renders back exactly")
wb = workbook()
served = serve(wb)
rep = lib.sync(served, wb, IDS)
check("parity ok", rep["ok"], True)
check("every row checked", rep["checked"], 7)
check("inserted every row", rep["sync"]["inserted"], 7)
check("render strips only runtime markers",
      lib.render()["games"]["rows"][0], {k: v for k, v in served["games"]["rows"][0].items() if k != "_k"})
check("columns survive", lib.render()["games"]["columns"], wb["games"]["columns"])
check("two IGDB games", db.execute("SELECT id, name FROM games ORDER BY id").fetchall(),
      [(1252, "Chrono Trigger"), (2836, "Tetris")])
check("copies hang off their game", db.execute(
    "SELECT ident, game_id FROM entries ORDER BY position").fetchall(),
      [(f"{CT}#0", 1252), (f"{match_key_for('Tetris', 'Game Boy', 1989)}#0", 2836),
       (f"{match_key_for('Tetris', 'Game Boy', 1989)}#1", 2836),
       (f"{match_key_for('Sonic Daifugo', 'DoJa', 2003)}#0", None)])
check("a playthrough knows its copy", db.execute(
    "SELECT COUNT(*) FROM playthroughs p JOIN entries e ON e.id=p.entry_id WHERE e.game_id=1252").fetchone()[0], 2)
check("each run has its own identity", [i for (i,) in db.execute("SELECT ident FROM playthroughs ORDER BY position")],
      [f"{CT}@2019-04-11#0", f"{CT}@2024-02-02#0"])
check("links: igdb / fallback", {k: rep["links"][k] for k in ("igdb", "fallback", "copies")},
      {"igdb": 2, "fallback": 1, "copies": 3})
check("nothing differs from the sheet", lib.status()["differFromSheet"], {"entries": 0, "playthroughs": 0, "orders": 0})

print("re-import keeps ids, writes only what changed")
ids_before = db.execute("SELECT ident, id FROM entries").fetchall()
rep = lib.sync(serve(wb), wb, IDS)
check("nothing rewritten", rep["sync"], {"inserted": 0, "updated": 0, "deleted": 0, "unchanged": 7})
check("ids are stable", db.execute("SELECT ident, id FROM entries").fetchall(), ids_before)

print("a staged edit and an added game")
added = {"title": "Wall World 2", "platform": "PC", "releaseYear": 2025, "rating": None, "notes": None}
served = serve(wb, edit=("games", 0, "rating", 0.97), added=added)
rep = lib.sync(served, wb, IDS)
check("still renders exactly", rep["ok"], True)
check("one updated, one inserted", (rep["sync"]["updated"], rep["sync"]["inserted"]), (1, 1))
cells, base = db.execute(f"SELECT cells, base FROM entries WHERE ident='{CT}#0'").fetchone()
check("cells carry the edit", json.loads(cells)["rating"], 0.97)
check("base keeps the sheet's value", json.loads(base)["rating"], 0.95)
check("the added game is staged with no base",
      db.execute("SELECT staged, base FROM entries WHERE ident='add:add:1'").fetchone(), (1, None))
check("status counts both as differing", lib.status()["differFromSheet"]["entries"], 2)

print("the workbook drops a row")
wb2 = workbook()
del wb2["games"]["rows"][2]                      # the boxed Tetris is gone
rep = lib.sync(serve(wb2), wb2, IDS)
check("deleted", rep["sync"]["deleted"] >= 1, True)
check("renders the shorter sheet", rep["ok"], True)
check("the first Tetris kept its id", db.execute(
    f"SELECT id FROM entries WHERE ident='{match_key_for('Tetris', 'Game Boy', 1989)}#0'").fetchone()[0],
      dict(ids_before)[f"{match_key_for('Tetris', 'Game Boy', 1989)}#0"])

print("parity catches a database that disagrees")
db.execute(f"UPDATE entries SET cells=json_set(cells, '$.notes', 'tampered') WHERE ident='{CT}#0'")
bad = lib.parity(serve(wb2))
check("not ok", bad["ok"], False)
check("names the row and column", (bad["mismatches"][0]["title"], bad["mismatches"][0]["columns"]),
      ("Chrono Trigger", ["notes"]))
short = serve(wb2)
short["onOrder"]["rows"].append({"title": "Extra", "platform": "PC"})
check("a count mismatch is reported", any(m["what"] == "count" for m in lib.parity(short)["mismatches"]), True)

print("status survives a restart")
st = lib.status()
check("last sync recorded", st["lastSync"]["ok"], True)
check("games counted", st["counts"]["games"], 2)

print()
if FAILED:
    print(f"{len(FAILED)} check(s) failed")
    sys.exit(1)
print("all checks passed")
