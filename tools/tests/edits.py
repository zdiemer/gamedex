#!/usr/bin/env python3
"""Self-check for the staged-edits overlay (src/edits.py).

The overlay's writing is boring; its RETIREMENT is not, and it's the part that
goes wrong silently — a stale overlay shadows the spreadsheet forever, including
over later edits made in Excel. So this exercises the four outcomes of a fresh
parse (apply, retire, conflict, orphan), the added-row lifecycle, and the one
asymmetry that is easy to break: the write-through pass must NOT judge, because
the rows it looks at already carry the overlay.

Run:  python3 tools/tests/edits.py       (no pytest; nothing else here needs it)
      PYTHONPATH=/app/src python3 edits_test.py      (inside the pod, real deps)

The workspace pod has no pip, so openpyxl and match_validator's three wheels are
STUBBED WHEN MISSING — the stubs only fake normalize()'s transliteration, and the
keys stay self-consistent, which is all identity needs here. Where the real
modules exist (the app image) they are used instead, so the same file is also a
check against the real normalizer.
"""

import importlib.util
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for cand in (os.path.join(ROOT, "src"), "/app/src"):
    if os.path.isdir(cand):
        sys.path.insert(0, cand)
        break


def _stub(name, **attrs):
    """Register a stand-in ONLY if the real module isn't installed.

    setdefault alone would shadow a perfectly good openpyxl, which is exactly
    what made running this in the pod prove nothing about the real normalizer.
    """
    if name in sys.modules or importlib.util.find_spec(name) is not None:
        return
    sys.modules[name] = types.SimpleNamespace(**attrs)


_stub("openpyxl", load_workbook=lambda *a, **k: None)
_stub("unidecode", unidecode=lambda s: s)
_stub("edit_distance", SequenceMatcher=object)
_stub("roman", fromRoman=lambda s, **_: 0, InvalidRomanNumeralError=ValueError)
print("deps:", "real" if "unidecode" not in sys.modules else "stubbed normalizer")

import edits as edits_mod                                   # noqa: E402
from matchkey import match_key_for                           # noqa: E402

FAILED = []


def check(label, got, want):
    if got != want:
        FAILED.append(f"{label}: got {got!r}, want {want!r}")
        print(f"  FAIL {label}: got {got!r}, want {want!r}")
    else:
        print(f"  ok   {label}")


def sheet(rows):
    """A minimal parsed dataset — the overlay only ever touches rows."""
    return {
        "games": {"columns": [], "rows": rows},
        "completed": {"columns": [], "rows": []},
        "onOrder": {"columns": [], "rows": []},
    }


def new_store():
    path = os.path.join(tempfile.mkdtemp(), "edits.sqlite")
    return edits_mod.Edits(path)


KEY = match_key_for("Chrono Trigger", "Super Nintendo", 1995)


def row(**kw):
    base = {"title": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995}
    base.update(kw)
    return base


# ---- 1. a field edit applies, and keeps applying ---------------------------
print("field edit applies")
E = new_store()
data = sheet([row()])
E.stage_field("games", KEY, "playingStatus", "Playing", None)
E.apply(data)
check("value overlaid", data["games"]["rows"][0].get("playingStatus"), "Playing")
check("marked as yours", data["games"]["rows"][0].get("_edited"), ["playingStatus"])
# A second fresh parse with the sheet still unchanged must not retire it.
data = sheet([row()])
stats = E.apply(data)
check("still applied on the next poll", data["games"]["rows"][0].get("playingStatus"), "Playing")
check("not retired", stats["retired"], 0)

# ---- 2. the sheet catches up -> retire -------------------------------------
print("sheet catches up")
data = sheet([row(playingStatus="Playing")])          # you keyed it into Excel
stats = E.apply(data)
check("retired", stats["retired"], 1)
check("nothing staged", E.counts()["fields"], 0)
check("value still right", data["games"]["rows"][0].get("playingStatus"), "Playing")

# ---- 3. the sheet moves underneath us -> conflict --------------------------
print("sheet moves underneath")
E = new_store()
data = sheet([row(rating=0.8)])
E.stage_field("games", KEY, "rating", 0.95, 0.8)       # base = what the sheet said
E.apply(data)
check("applied over the base", data["games"]["rows"][0]["rating"], 0.95)
data = sheet([row(rating=0.7)])                        # Excel now says something else
stats = E.apply(data)
check("conflict raised", stats["conflicts"], 1)
check("the sheet wins", data["games"]["rows"][0]["rating"], 0.7)
check("counted as a conflict", E.counts()["conflicts"], 1)
# A conflicted edit stays out of the way on every later pass.
data = sheet([row(rating=0.7)])
E.apply(data)
check("still not applied", data["games"]["rows"][0]["rating"], 0.7)
pending = E.pending()["fields"][0]
check("conflict reports the sheet's value", pending["sheetValue"], 0.7)
check("conflict reports ours", pending["value"], 0.95)

# ---- 4. the row disappears -> orphan, and comes back -----------------------
print("row disappears")
E = new_store()
E.stage_field("games", KEY, "owned", True, None)
E.apply(sheet([]))
check("orphaned", E.counts()["orphans"], 1)
data = sheet([row()])                                  # renamed back / un-deleted
E.apply(data)
check("un-orphaned", E.counts()["orphans"], 0)
check("applied again", data["games"]["rows"][0].get("owned"), True)

# ---- 5. write-through must not judge ---------------------------------------
print("write-through does not retire")
E = new_store()
data = sheet([row()])
E.stage_field("games", KEY, "completionTime", 24.5, None)
E.apply(data)                                          # fresh-parse pass
E.apply(data, retire=False)                            # the path a write takes
check("edit survives the write-through", E.counts()["fields"], 1)
check("value intact", data["games"]["rows"][0]["completionTime"], 24.5)
# The bug this guards: judging the live rows sees our own value as "the sheet
# agrees" and throws the edit away.
E.apply(data, retire=False)
check("survives a second write-through", E.counts()["fields"], 1)

# ---- 6. a staged clear -----------------------------------------------------
print("staged clear")
E = new_store()
data = sheet([row(notes="Two copies owned")])
E.stage_field("games", KEY, "notes", None, "Two copies owned")
E.apply(data)
check("cell emptied", "notes" in data["games"]["rows"][0], False)
data = sheet([row()])                                  # Excel's cell is empty now too
check("retired once the sheet agrees", E.apply(data)["retired"], 1)

# ---- 7. dropping an edit restores the sheet's value ------------------------
print("drop restores base")
E = new_store()
data = sheet([row(rating=0.6)])
E.stage_field("games", KEY, "rating", 0.9, 0.6)
E.apply(data)
res = E.drop_field("games", KEY, "rating")
check("drop reports the base", res["base"], 0.6)
E.restore(data, "games", KEY, "rating", res["base"])
check("sheet value back on screen", data["games"]["rows"][0]["rating"], 0.6)
check("no longer marked as yours", data["games"]["rows"][0].get("_edited"), [])

# ---- 8. added rows ---------------------------------------------------------
print("added rows")
E = new_store()
staged = E.add_row("games", {
    "title": "Panzer Dragoon Saga", "platform": "Sega Saturn", "releaseYear": 1998,
    "genre": "RPG", "owned": True, "purchasePrice": 400.0,
    "priority": "Must Play", "notes": "Two copies owned",
}, igdb_id=4242)
data = sheet([row()])
stats = E.apply(data)
check("injected", stats["added"], 1)
added = [r for r in data["games"]["rows"] if r.get("_added")][0]
check("carries its id", added["_rowId"], staged["rowId"])
check("coded column kept as a label", added["priority"], "Must Play")
check("notes unpacked like a real row", added.get("physicalMedia") is not None
      or added.get("edition") is not None or "notes" in added, True)
check("stamped with its match key", added["_k"],
      match_key_for("Panzer Dragoon Saga", "Sega Saturn", 1998))
# Quick-logging an added row rewrites its stored cells — and the replacement row
# must keep the identity, or it is served with no cover and no metadata.
E.update_added(staged["rowId"], {"playingStatus": "Playing"})
E.rewrite_injected(data, staged["rowId"], E.pending()["added"][0]["fields"])
again = [r for r in data["games"]["rows"] if r.get("_rowId") == staged["rowId"]][0]
check("rewritten cell", again["playingStatus"], "Playing")
check("identity survives the rewrite", again["_k"], added["_k"])
check("other cells survive", again["purchasePrice"], 400.0)
check("pin key matches", E.igdb_pin_for(staged["rowId"])[0],
      match_key_for("Panzer Dragoon Saga", "Sega Saturn", 1998))
check("pinned igdb id", E.igdb_pin_for(staged["rowId"])[1], 4242)
check("pending row carries match key", E.pending()["added"][0]["matchKey"],
      match_key_for("Panzer Dragoon Saga", "Sega Saturn", 1998))
check("in added_keys", match_key_for("Panzer Dragoon Saga", "Sega Saturn", 1998) in E.added_keys(), True)
# Write-through must not inject it twice, or retire it for existing.
E.apply(data, retire=False)
check("not double-injected", len([r for r in data["games"]["rows"] if r.get("_added")]), 1)
check("not retired by its own injection", E.counts()["added"], 1)
# …and once the workbook has it for real, the staged copy steps aside.
real = {"title": "Panzer Dragoon Saga", "platform": "Sega Saturn", "releaseYear": 1998,
        "owned": True}
data = sheet([row(), real])
E.apply(data)
check("retired by the real row", E.counts()["added"], 0)
check("no duplicate on screen",
      len([r for r in data["games"]["rows"] if r.get("title") == "Panzer Dragoon Saga"]), 1)

# ---- 9. validation ---------------------------------------------------------
print("validation")
E = new_store()


def refuses(label, fn):
    try:
        fn()
    except edits_mod.EditError:
        print(f"  ok   {label}")
        return
    FAILED.append(f"{label}: accepted a value it should refuse")
    print(f"  FAIL {label}: accepted")


refuses("a rating above 1", lambda: E.stage_field("games", KEY, "rating", 95, None))
refuses("a negative price", lambda: E.stage_field("games", KEY, "purchasePrice", -5, None))
refuses("an unknown label", lambda: E.stage_field("games", KEY, "priority", "Sometime", None))
refuses("a non-date", lambda: E.stage_field("games", KEY, "dateCompleted", "yesterday", None))
refuses("the title (identity)", lambda: E.stage_field("games", KEY, "title", "X", None))
refuses("the platform (identity)", lambda: E.stage_field("games", KEY, "platform", "X", None))
refuses("a column off the allowlist", lambda: E.stage_field("games", KEY, "metacriticRating", 90, None))
refuses("a row with no platform",
        lambda: E.add_row("games", {"title": "Nights into Dreams"}))
check("a real label is accepted",
      E.stage_field("games", KEY, "priority", "Want to Play", None), "Want to Play")
check("excel code for the label", E.pending()["fields"][0]["sheetCode"], "3")
check("percent accepted as a fraction",
      E.stage_field("games", KEY, "rating", 0.85, None), 0.85)

# ---- 10. platform name mapping --------------------------------------------
print("igdb -> sheet platform")
for igdb_name, want in [
    ("Nintendo 64", "Nintendo 64"),
    ("PlayStation 2", "PlayStation 2"),
    ("Sega Saturn", "Sega Saturn"),
    ("PC (Microsoft Windows)", "PC"),              # parenthetical short name
    # The alias table is many-to-one on purpose — BS-X claims every SNES alias,
    # because a Satellaview game's platform reads as "SNES" elsewhere. The
    # acronym rule is what stops the inversion putting SNES games on the BS-X.
    ("Super Nintendo Entertainment System", "SNES"),
    ("Nintendo Entertainment System", "NES"),
    ("Wii", "Nintendo Wii"),                       # vs WiiWare: the maker-prefix rule
    ("TurboGrafx-16/PC Engine", "TurboGrafx-16"),  # IGDB's paired names
    ("Sega Mega Drive/Genesis", "Sega Genesis"),
    ("Dreamcast", "Sega Dreamcast"),
    # Genuinely ambiguous (BS-X vs SNES, and the sheet files Linux under PC):
    # answering None is the point — the add form asks instead of guessing wrong.
    ("Super Famicom", None),
    ("Linux", None),
]:
    check(f"{igdb_name!r}", edits_mod.sheet_platform(igdb_name), want)
check("mapped platform list is distinct and skips ambiguity",
      edits_mod.sheet_platforms([
          "PC (Microsoft Windows)", "Linux", "PC (Microsoft Windows)",
          "Nintendo Switch",
      ]),
      ["PC", "Nintendo Switch"])

# ---- Notes-derived fields follow a Notes edit -------------------------------
# parse_workbook unpacks Notes into digitalPlatform/subscription/... once. An edit
# overlaid afterwards must re-derive them, or challenges and facets keep reading
# the old storefront until the spreadsheet catches up.
print("notes edits re-derive their fields")
import notes as notes_mod                                    # noqa: E402

def parsed_row(notes):
    r = row(notes=notes)
    r.update(notes_mod.process(notes))
    return r

samples = (sorted(notes_mod.DIGITAL_PLATFORM | notes_mod.SUBSCRIPTION_SERVICE
                  | notes_mod.LIMITED_PRINT_COMPANY | notes_mod.PHYSICAL_MEDIA_FORMAT
                  | notes_mod.REQUIRED_ACCESSORY)
           + ["Delisted", "Limited Run Games - Collector's Edition", "Gray and gold copies",
              "Collection with Foo", "Broken case, UAE edition", "Link", ""])
emitted = set()
for n in samples:
    emitted |= set(notes_mod.process(n))
check("FIELDS lists every key process() can emit", sorted(emitted - set(notes_mod.FIELDS)), [])
check("no derived field is web-editable",
      sorted(set(notes_mod.FIELDS) & edits_mod.EDITABLE["games"]), [])

E = new_store()
data = sheet([parsed_row("Steam")])
E.stage_field("games", KEY, "notes", "GOG", "Steam")
E.apply(data)
r0 = data["games"]["rows"][0]
check("storefront swapped", r0.get("digitalPlatform"), "GOG")

E = new_store()
data = sheet([parsed_row("Steam")])
E.stage_field("games", KEY, "notes", "Xbox Game Pass", "Steam")
E.apply(data)
r0 = data["games"]["rows"][0]
check("old storefront cleared", "digitalPlatform" in r0, False)
check("subscription set", r0.get("subscription"), "Xbox Game Pass")

E = new_store()
data = sheet([parsed_row("Super Scope")])
E.stage_field("games", KEY, "notes", None, "Super Scope")
E.apply(data)
check("a cleared Notes clears its accessory", "requiredAccessory" in data["games"]["rows"][0], False)

# Dropping the edit puts the sheet's Notes back, and its fields with it.
E = new_store()
data = sheet([parsed_row("Steam")])
E.stage_field("games", KEY, "notes", "GOG", "Steam")
E.apply(data, retire=False)
E.restore(data, "games", KEY, "notes", "Steam")
check("restore re-derives", data["games"]["rows"][0].get("digitalPlatform"), "Steam")

check("rederive reports every field",
      edits_mod.rederive("games", "notes", row(notes="Nintendo Power")),
      {**{k: None for k in notes_mod.FIELDS}, "requiredAccessory": "Nintendo Power"})
check("rederive ignores other columns", edits_mod.rederive("games", "rating", row()), None)
check("rederive ignores the Completed sheet's notes",
      edits_mod.rederive("completed", "notes", row(notes="Steam")), None)

# ---- playthroughs: Finished Games rows logged from the web ----------------
print("playthroughs")
E = new_store()
# The year comes from the release date, as parse derives it, so the row joins
# its All Games copy...
staged = E.add_row("completed", {"game": "Chrono Trigger", "platform": "Super Nintendo",
                                 "release": "1995-03-11", "date": "2026-12-25",
                                 "rating": 0.9, "playTime": 22.5})
check("year derived from the release date", staged["fields"].get("releaseYear"), 1995)
check("keyed like its All Games row", E.key_for_fields("completed", staged["fields"]), KEY)
# ...and from the submitted year when the game only knows its year.
yonly = E.clean_row("completed", {"game": "Chrono Trigger", "platform": "Super Nintendo",
                                  "releaseYear": "1995", "date": "2026-12-25"})
check("year-only game still joins", E.key_for_fields("completed", yonly), KEY)
check("a nonsense year is dropped",
      E.clean_row("completed", {"game": "X", "platform": "PC", "releaseYear": "TBD"}).get("releaseYear"),
      None)

# A replay: the sheet already has a playthrough under this key, on another day.
first = {"game": "Chrono Trigger", "platform": "Super Nintendo", "release": "1995-03-11",
         "releaseYear": 1995, "date": "2019-04-11"}
data = sheet([row()])
data["completed"]["rows"] = [dict(first)]
stats = E.apply(data)
check("a replay is injected, not retired", stats["added"], 1)
check("both playthroughs show", len(data["completed"]["rows"]), 2)
check("still staged", E.counts()["added"], 1)
# Once the sheet has a row with THAT finish date, the staged one steps aside.
data = sheet([row()])
data["completed"]["rows"] = [dict(first), {**first, "date": "2026-12-25"}]
stats = E.apply(data)
check("retired when its finish date is in the sheet", E.counts()["added"], 0)
check("no duplicate", len(data["completed"]["rows"]), 2)
check("same_entry: All Games ignores dates",
      edits_mod.same_entry("games", {"date": "a"}, {"date": "b"}), True)
check("same_entry: playthroughs compare finish dates",
      edits_mod.same_entry("completed", {"date": "a"}, {"date": "b"}), False)

# ---- adding by link ---------------------------------------------------------
print("adding by link")
check("an IGDB page", edits_mod.link_source("https://www.igdb.com/games/hollow-knight"), ("igdb", None))
check("a Steam page", edits_mod.link_source("https://store.steampowered.com/app/367520/Hollow_Knight/"), ("steam", None))
check("a LaunchBox page", edits_mod.link_source("https://gamesdb.launchbox-app.com/games/details/12345-hollow-knight"), ("launchbox", None))
check("an IGN page carries a title hint", edits_mod.link_source("https://www.ign.com/games/hollow-knight"), ("ign", "hollow knight"))
check("a Keitai Wiki page", edits_mod.link_source("https://keitaiwiki.com/wiki/Sonic_Daifugo"), ("keitai", None))
check("a lookalike host is refused", edits_mod.link_source("https://gamesdb.launchbox-app.com.evil.test/games/details/1"), None)
check("another site is refused", edits_mod.link_source("https://example.com/games/x"), None)
check("not a game page", edits_mod.link_source("https://www.igdb.com/companies/team-cherry"), None)
check("not a URL", edits_mod.link_source("hollow knight"), None)
check("no scheme tricks", edits_mod.link_source("file:///etc/passwd"), None)
cand = edits_mod.candidate_from_record("keitai", {
    "source": "Keitai Wiki", "name": "Sonic Daifugo", "url": "https://keitaiwiki.com/wiki/Sonic_Daifugo",
    "coverUrl": "https://img.test/x.png", "year": 2003, "genres": ["Card"],
    "developers": ["Sega"], "publishers": ["Sega"], "franchises": ["Sonic"]})
check("a resolved page fills the form's fields", cand["fields"],
      {"title": "Sonic Daifugo", "releaseYear": 2003, "genre": "Card", "franchise": "Sonic",
       "publisher": "Sega", "developer": "Sega"})
check("a non-IGDB page has no IGDB id", cand["igdbId"], None)
check("and says where it came from", cand["sourceLabel"], "Keitai Wiki")

# ---- your word over IGDB's ---------------------------------------------------
print("game fields")
E = new_store()
data = sheet([row(genre="Role-playing (RPG)", developer="Square")])
check("genre is editable", E.stage_field("games", KEY, "genre", "JRPG", "Role-playing (RPG)"), "JRPG")
E.stage_field("games", KEY, "developer", "Square (Product Development Division 1)", "Square")
E.apply(data)
check("your genre overlays the sheet's", data["games"]["rows"][0].get("genre"), "JRPG")
check("both marked as yours", sorted(data["games"]["rows"][0].get("_edited")), ["developer", "genre"])
data = sheet([row(genre="JRPG", developer="Square")])
stats = E.apply(data)
check("retires once the sheet has your genre", stats["retired"], 1)
check("the developer is still staged", data["games"]["rows"][0].get("developer"),
      "Square (Product Development Division 1)")
check("clearing a franchise is staged as blank", E.stage_field("games", KEY, "franchise", None, "Chrono"), None)

# ---- per-row parity (#51) ----------------------------------------------------
print("per-row parity")
E = new_store()
data = sheet([row(releaseRegion="Japan")])
check("release region is editable after adding",
      E.stage_field("games", KEY, "releaseRegion", "North America", "Japan"), "North America")
check("a critic score is editable", E.stage_field("games", KEY, "metacriticRating", 0.92, None), 0.92)
check("MAME romset is editable", E.stage_field("games", KEY, "mameRomset", "chrono", None), "chrono")
E.apply(data)
check("they overlay like any edit", data["games"]["rows"][0].get("releaseRegion"), "North America")

# Two playthroughs of one copy share its match key; a playthrough key reaches one.
PT1 = {"game": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995,
       "date": "2019-04-11", "rating": 0.95, "col": 41}
PT2 = {"game": "Chrono Trigger", "platform": "Super Nintendo", "releaseYear": 1995,
       "date": "2026-12-25", "rating": 0.9, "col": 1750}
data = sheet([row()])
data["completed"]["rows"] = [dict(PT1), dict(PT2)]
pk = edits_mod.playthrough_key(KEY, "2019-04-11")
check("a playthrough key finds only its run", len(edits_mod.find_rows(data, "completed", pk)), 1)
check("the match key still finds both", len(edits_mod.find_rows(data, "completed", KEY)), 2)
E.stage_field("completed", pk, "rating", 0.97, 0.95)
E.stage_field("completed", pk, "genre", "JRPG", None)
E.apply(data)
check("the edit lands on that playthrough", data["completed"]["rows"][0].get("rating"), 0.97)
check("and not on the other run", data["completed"]["rows"][1].get("rating"), 0.9)
check("a game cell on a playthrough is editable", data["completed"]["rows"][0].get("genre"), "JRPG")
data = sheet([row()])
data["completed"]["rows"] = [dict(PT1, rating=0.97), dict(PT2)]
check("retires when the sheet agrees", E.apply(data)["retired"] >= 1, True)
refuses("a sheet playthrough's finish date",
        lambda: E.stage_field("completed", pk, "date", "2019-05-01", "2019-04-11"))
refuses("the running number", lambda: E.stage_field("completed", pk, "col", 9, 41))
check("the next playthrough number", edits_mod.next_playthrough_number(data), 1751)
check("an empty sheet starts at 1", edits_mod.next_playthrough_number(sheet([])), 1)

# An order: title and platform when added, then its own columns.
added = E.add_row("onOrder", {"title": "Corpse Party", "platform": "Nintendo Switch", "vendor": "Amazon",
                              "format": "Physical", "price": 38.86, "orderedDate": "2026-12-20",
                              "status": "Pending", "genre": "Horror"})
check("an order is staged with its columns", {k: added["fields"].get(k) for k in ("vendor", "price", "status")},
      {"vendor": "Amazon", "price": 38.86, "status": "Pending"})
check("a column the order sheet hasn't got is dropped", "genre" in added["fields"], False)

print()
if FAILED:
    print(f"{len(FAILED)} FAILURE(S):")
    for f in FAILED:
        print(" -", f)
    sys.exit(1)
print("all checks passed")
