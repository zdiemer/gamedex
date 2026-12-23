"""Lazy, host-cached enrichment across multiple sources: IGDB (covers + metadata,
primary, supports manual override) plus any number of secondary sources — HLTB
(playtimes) and Metacritic (critic scores). Each source is on-demand + optionally
backfilled, with its own rate-limited worker, queue, and SQLite table on the PVC.

matchKeys (normalized title | platform | year) are stamped onto every served row
as `_k`; sources resolve independently and are merged at read time.
"""

from __future__ import annotations

import json
import re
import logging
import sqlite3
import threading
import time
import urllib.parse
from collections import Counter, deque
from datetime import datetime, timezone

from match_validator import MatchValidator
from matchkey import SHEET_TITLE, match_key_for
from scraper_health import ScraperHealth
from wikidata import slug_from_igdb_url

log = logging.getLogger("gamedex.enrich")

_IGDB_LIGHT = ("igdbId", "cover", "coverUrl", "source", "rating", "year", "genres", "themes", "gameModes",
               "perspectives", "keywords", "engines", "ageRating",
               "developers", "publishers", "franchises", "criticRating", "criticCount",
               "userRating", "userRatingCount",
               "igdbReleaseDate", "igdbStatus",
               "name", "stores", "url", "confidence")
# `confidence` is MatchValidator.match_score, 0-15: title matched 5, title EXACT
# a further 5, then +1 each for platform, release date, publisher, developer and
# franchise. It has been recorded on every automatic match since day one and
# never shown to anyone — which is how a bad match stays invisible.
# igdbId/source let the UI tell IGDB matches from fallback (IGN/GameSpot/Steam)
# ones, and spot games with no metadata at all.
# `name` is what we matched you TO. Without it a low-confidence warning is just a
# number; with it, "Backbone -> Backbone: Prologue" tells you at a glance.
# `userRatingCount` / `criticCount` are not decoration: the prediction model shrinks an
# outside opinion toward the mean in proportion to how few people are behind it, so a
# score without its count is a score it has to take at face value. Two votes and two
# thousand looked identical from here until they were sent. See predict.js.
# `year` is IGDB's first_release_date, i.e. when the game ORIGINALLY came out, which is
# not what the sheet's Release Date says for a re-release: the sheet dates the copy you
# own (The Mysterious Murasame Castle on 3DS Virtual Console, 2014) and this dates the
# game (1986). RNG's era split needs the second one, and it is one small int per game.
# `igdbReleaseDate` / `igdbStatus` are the same date to the DAY plus IGDB's release status,
# and they ship library-wide because the Data health check that reads them ("marked Early
# Access, but IGDB says it shipped") runs over every row at once, client-side. A null status
# is IGDB for "it came out" — see _STATUS in igdb.py. Two short, massively repetitive fields:
# nulls and shared dates are exactly what the gzip on this endpoint eats for free.
_FACET_LIGHT = ("cover", "coverUrl", "genres", "themes", "gameModes", "userRating",
                "userRatingCount", "year", "igdbReleaseDate", "igdbStatus",
                "perspectives", "keywords", "engines", "ageRating",
                "developers", "publishers", "franchises", "criticRating", "criticCount",
                "igdbId", "source", "stores", "url", "confidence", "name")

# Fields the WHOLE-LIBRARY map doesn't ship. get_light (per key) still returns every one of
# them, so anything on screen has them a POST away — which is the whole point: these are read
# by surfaces that show a handful of games at a time, never by a facet, a sort, a stat or the
# model, so shipping 14,955 copies of them bought nothing.
#
# Two kinds, both established by grepping every reader in static/ rather than by intuition:
#
#   * Nine with NO reader in the codebase at all — vgcUrl, ostName/ostType/ostTracks,
#     wrSeconds, coopUrl, manualName, gtdbUrl, gtdbId. Several have comments upstairs
#     explaining the UI they were added for; that UI reads a different field (the ♫ marker
#     goes off ostUrl, not ostName). Left in the per-key tier rather than deleted outright,
#     so restoring one is a line in this set, not an archaeology exercise.
#   * The Shelf's booklet/disc fields (manualUrl, manualEmbed, manualPages, discArt) and
#     `stores`. `stores` alone is 1.9 MB of the 19.6 — the biggest single field in the map —
#     and its only reader is launchTarget(), which runs on the drawer, the hero and the
#     Pick card: three surfaces showing one game each.
#
# `owners` looks like it belongs here and does NOT: /api/hilo/daily reads it off this very
# map, server-side (app.py). It stays.
_BULK_DROP = frozenset({
    "vgcUrl", "ostName", "ostType", "ostTracks", "wrSeconds", "coopUrl", "manualName",
    "gtdbUrl", "gtdbId", "manualUrl", "manualEmbed", "manualPages", "discArt", "stores",
})

# Longest the whole-library light map (get_all_light) is served stale while a backfill is
# actively writing. Steady state (no writes) serves it forever off total_changes; this just
# caps how often the ~3s rebuild runs when total_changes is ticking every match.
_ALL_LIGHT_TTL = 20.0


# The relationship keys that mean "the same game in another form". A port, a remaster and a
# remake are the game again; DLC, expansions, episodes and bundles are PARTS of it or boxes
# around it, and folding those together would say you had played Borderlands because you
# finished one of its DLCs.
_VERSION_KEYS = ("ports", "remasters", "expandedGames", "remakes")


def _light_relations(rec):
    """Just enough of the graph for the grid: what KIND of entry this is, and
    the id of its parent — the grouped view folds ports into the game they're a
    port OF, which needs the id, not just the name.

    `versionParentId` rides along because IGDB splits "this is a version of that" across
    TWO fields and which one it uses is not predictable: the Definitive Edition of Divinity
    hangs off `parent_game`, the Divine Edition off `version_parent`. Recommendations reads
    both to work out that a game you own is an edition of a game it was about to offer you
    as a discovery — with only one of them it catches half the cases and looks broken for
    the other half. It was already stored; it was simply never sent.

    The case that proves it needs both: the sheet's "Grand Theft Auto V (PC)" matches IGDB
    239064 at full confidence — same title, same platform, same year — and 239064 is not
    the game, it is a BUNDLE of GTA V plus GTA Online. Its only link to plain Grand Theft
    Auto V (1020) is `version_parent`, it has no parent_game at all, and a bundle is not in
    the catalogue for the browser to look up from the other side. Without this field the
    library owns 239064, 1020 looks like a game nobody here has ever played, and the tab
    recommends him Grand Theft Auto V.

    `versions` is the same fact pointing DOWNWARD: the ids of the ports, remasters and
    expanded editions IGDB hangs off this game. A parent id alone only walks one way, and
    one hop — which is not enough to tell that two rows are the same game. The sheet's
    "Final Fantasy II (NES)" is IGDB 16474 and its "Final Fantasy II (PSP)" is 380633,
    whose parent is 145817, the WonderSwan remaster — a game that is on nobody's shelf and
    therefore in no light map. The two rows meet only in the MIDDLE: 16474 lists 145817
    among its remasters, 380633 names it as its parent, and joining those two edges is what
    makes the PSP copy and the NES copy one game (static/relations.js). Sent only when
    non-empty — 2.4k of 15k rows have any, and an empty list on the rest is 200KB of nothing.

    Remakes count as versions here, which is the one place this parts company with the
    grouped view below: a card you click has to stay two cards for Resident Evil 4 (2005) and
    (2023), but "have I played this already" answers yes for Persona 3 FES when you have
    beaten Reload, and for Super Mario 64 DS when you have beaten Super Mario 64. The cost of
    the call is a handful of remakes that really are new games (Black Mesa against Half-Life);
    the benefit is the ~70 rows that are honestly the same game twice.

    `contents` is the other half of the bundle question: the ids inside a compilation, from
    IGDB's reverse lookup (the forward `bundles` field on a member game is far sparser — Super
    Mario 64's record does not mention 3D All-Stars, but 3D All-Stars lists all three of its
    games). Only 339 rows have any, so it rides for ~10KB gzipped. Kept SEPARATE from
    `versions` on purpose, and used one-way: beating Pikmin 1+2 means you played Pikmin, but
    beating Pikmin does not mean you played the compilation."""
    rel = (rec or {}).get("relations") or {}
    if not rel:
        return None
    parent = rel.get("parent") or {}
    vparent = rel.get("versionParent") or {}
    out = {
        "type": rel.get("gameTypeLabel"),
        "versionParentId": vparent.get("id"),
        "parent": parent.get("name"),
        "parentId": parent.get("id"),
    }
    versions = sorted({x["id"] for k in _VERSION_KEYS for x in (rel.get(k) or [])
                       if isinstance(x, dict) and x.get("id")})
    if versions:
        out["versions"] = versions
    contents = sorted({x["id"] for x in (rel.get("bundleContents") or [])
                       if isinstance(x, dict) and x.get("id")})
    if contents:
        out["contents"] = contents
    return out


def _light_video(rec):
    """The first trailer id, for the hover-to-play preview on the grid.

    Derived rather than stored: `videos` has been in every enrichment record from
    the start, so pulling the id out here means the whole library gets previews
    with no re-enrichment at all.
    """
    vids = (rec or {}).get("videos") or []
    return vids[0].get("id") if vids and vids[0].get("id") else None


def _light_shots(rec):
    """A few screenshot ids for the hover/tour preview to CROSS-FADE when a game has no
    trailer. Like _light_video, derived from data already in the record (screenshots are
    stored as image-id strings), so the whole library lights up with no re-enrichment.
    Capped small — this rides in the global light map, and four is plenty for a fade."""
    shots = (rec or {}).get("screenshots") or []
    return [str(s) for s in shots[:4] if s]
# Light fields each secondary source contributes to the cover/facet map.
# Sources keyed on the Steam appid, which lives in the IGDB *enrichment* record
# rather than the sheet — so their worker has to wait for IGDB to resolve first.
_NEEDS_APPID = {"steamx", "pcgw"}
# Keyed on the IGDB *slug* rather than the sheet's title, so like the appid sources these
# have to wait for IGDB to resolve before there is anything to look them up by. The payoff
# is that the join is exact: it cannot return the wrong game.
_NEEDS_SLUG = {"wikidata"}
# Sources that can't run for a game until IGDB has resolved it. While it hasn't, their
# worker PARKS the key instead of cycling it round the queue (see _loop / _unpark).
_WAITS_ON_IGDB = _NEEDS_APPID | _NEEDS_SLUG

_SECONDARY_LIGHT = {
    "hltb": lambda d: {"hltbMain": d.get("main"), "hltbBest": d.get("best"), "hltbUrl": d.get("url")},
    "metacritic": lambda d: {"metascore": d.get("metascore"), "metaUrl": d.get("url")},
    "gameye": lambda d: {"geLoose": d.get("priceLoose"), "geCib": d.get("priceCib"),
                         "geNew": d.get("priceNew"), "geUrl": d.get("url")},
    # Arcade art doubles as a cover for games IGDB has no box art for.
    "arcadedb": lambda d: {"adbCover": d.get("cabinet") or d.get("flyer") or d.get("titleScreen"),
                           "adbPlayers": d.get("playersDetail"), "adbOrientation": d.get("orientation"),
                           "adbUrl": d.get("url")},
    # `votes` was scraped and stored from the start and never served. VNDB's whole claim
    # is that its vote count dwarfs everyone else's on a visual novel — which is exactly
    # the fact the model needs to decide how much to believe the rating.
    "vndb": lambda d: {"vnRating": d.get("rating"), "vnHours": d.get("hours"),
                       "vnVotes": d.get("votes"),
                       "vnCover": d.get("cover"), "vnUrl": d.get("url")},
    # `boxart` has been scraped and stored for every matched game and never once used —
    # not even as a cover. It is a real box front, so it belongs in the cover chain for
    # the games IGDB has no art for.
    "vgchartz": lambda d: {"units": d.get("units"), "vgcUrl": d.get("url"),
                           "vgcCover": d.get("boxart")},
    # Enough to filter and sort on. "Can we play this together, and how" is a
    # question about numbers, not prose.
    "cooptimus": lambda d: {
        "coopLocal": d.get("localPlayers"), "coopOnline": d.get("onlinePlayers"),
        "coopSplit": d.get("splitscreen"), "coopCampaign": d.get("campaignCoop"),
        "coopDropIn": d.get("dropIn"), "coopUrl": d.get("url"),
    },
    "thumby": lambda d: {"thumbyUrl": d.get("url"), "thumbyCover": d.get("cover")},
    "steamx": lambda d: {"deck": d.get("deck"), "protonTier": d.get("protonTier"),
                         "steamReview": d.get("reviewScore"), "owners": d.get("owners")},
    "speedrun": lambda d: {"wrTime": d.get("wrTime"), "wrSeconds": d.get("wrSeconds")},
    "guides": lambda d: {"guideUrl": d.get("url")},
    # The booklet, and the disc's printed face. Both are for the Shelf: you open the box and
    # what was actually inside it is there.
    "manuals": lambda d: {"manualEmbed": d.get("embed"), "manualUrl": d.get("url"),
                          "manualName": d.get("name"), "manualPages": d.get("pages"),
                          "manualPdf": d.get("pdf")},
    # `cover` is the region-correct box front straight off GameTDB's CDN — for a Wii or
    # GameCube disc that IGDB never matched, it is the only real art we have, so it goes in
    # the light map that feeds the grid and the Shelf. The full printed wrap (`coverFull`)
    # is drawer-only: it rides on the detail record, because nothing on a grid needs it and
    # a light field with no reader is precisely the bug this release exists to fix.
    "gametdb": lambda d: {"discArt": d.get("disc"), "gtdbId": d.get("gameId"),
                          "gtdbUrl": d.get("url"), "gtdbCover": d.get("cover")},
    # Light because it's a facet: "which of my PC games actually support ultrawide" is a
    # filter, not a detail. Everything else PCGamingWiki knows stays in the drawer.
    "pcgw": lambda d: {"pcgwUltrawide": d.get("ultrawide")},
    # And the composer is a facet too — filtering a collection by who scored it is the kind
    # of thing you can only do once someone hands you the data. Nothing else here has it.
    "wikidata": lambda d: {"composers": d.get("composers") or None},
    # "Which of my games can I actually listen to" is a facet — a ♫ marker on the card and a
    # filter. The album name + track count is enough for that; the tracklist and the player
    # ride the detail record, since nothing on a grid plays audio.
    "khinsider": lambda d: {"ostName": d.get("name"), "ostType": d.get("type"),
                            "ostTracks": d.get("trackCount"), "ostUrl": d.get("url")},
}

# Not every source applies to every game. These gates keep the queues honest:
# an arcade scraper has nothing to say about a Switch game, and asking anyway
# would just burn rate limit and write thousands of no_match rows.

_SOURCE_GATE = {
    "gameye": lambda m: m.get("owned") and (m.get("format") or "").lower() == "physical",
    "arcadedb": lambda m: bool(m.get("mameRomset")),
    "thumby": lambda m: m.get("platform") in ("Thumby", "Thumby Color"),
    "vndb": lambda m: m.get("genre") in ("Visual Novel", "Adventure"),
    # Gated on platform, not on the appid: the appid isn't known until IGDB has
    # resolved, and gates run at queue time. The worker drops the ones that turn
    # out to have no appid.
    # The sheet's names (src/platforms.py): it says "Mac OS", and has no Linux platform.
    "steamx": lambda m: m.get("platform") in ("PC", "Mac OS"),
    # Co-Optimus only covers modern consoles and PC — searching an SNES game there
    # is a request that can only ever come back empty.
    "cooptimus": lambda m: m.get("platform") in _COOP_PLATFORMS,
    # A manual is a physical-media thing. A game bought on Steam in 2021 never had one, and
    # asking the Internet Archive about 14,000 of them would be 14,000 requests for nothing.
    "manuals": lambda m: m.get("platform") in _MANUAL_PLATFORMS,
    # GameTDB only scans discs, and only Nintendo's.
    "gametdb": lambda m: m.get("platform") in _GAMETDB_PLATFORMS,
    # PCGamingWiki documents PC games and joins on the Steam appid. Gated on platform, not
    # on the appid, for the same reason steamx is: the appid isn't known until IGDB has
    # resolved, and gates run at queue time.
    "pcgw": lambda m: m.get("platform") in _PCGW_PLATFORMS,
    # Wikidata is ungated — any game may have an item. The IGDB slug is the real gate, and
    # that is applied in the worker, once IGDB has resolved.
}
# Imported rather than restated, so the gate and the client can never disagree about which
# platforms a source speaks for.
from manuals import PLATFORMS as _MANUAL_PLATFORMS          # noqa: E402
from gametdb import PLATFORMS as _GAMETDB_PLATFORMS         # noqa: E402
from pcgamingwiki import PLATFORMS as _PCGW_PLATFORMS       # noqa: E402
from cooptimus import PLATFORMS as _COOP_SYSTEM_IDS          # noqa: E402
_COOP_PLATFORMS = frozenset(_COOP_SYSTEM_IDS)

_now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
# Defaults only: app.py reads VALUE_RESCRAPE_DAYS / RELEASE_REFRESH_DAYS from the
# environment and passes them to Enricher, so importing this module reads no config.
VALUE_RESCRAPE_DAYS = 7
# Bump when the shape or the source map of `stores` changes — the backfill
# rebuilds every record instead of skipping the ones that already have a value.
STORES_VERSION = "4"
RELATIONS_VERSION = "3"
FRANCHISE_VERSION = "1"    # bump to re-fetch franchises onto already-matched records
# v2 adds IGDB's PLAYER score (`rating`) alongside the critic aggregate. v1 wrote
# criticRating and skipped any record that had it, so the player score needs a bump to
# reach the 98.8% of the library where it is still null.
CRITIC_VERSION = "2"       # bump to re-fetch IGDB's critic + player scores onto matched records
EXTRAS_VERSION = "2"       # keywords / engines / age rating / perspectives
# Bump when igdb.py learns to reach titles its queries used to miss — the backfill
# re-asks IGDB about every game a fallback source had to answer for. v1 is the
# diacritic repair: IGDB's search endpoint does not index a name carrying one, so
# 65 titles on the sheet (nearly all macron romanisations) were answered by IGN.
MATCH_QUERY_VERSION = "1"
# Bump when MatchValidator stops accepting a title pair it used to: the purge drops
# cached secondary matches the current rule would refuse. v1 is the shared-edition
# rule — Metacritic had "Hades II - Nintendo Switch 2 Edition" scored as Zelda.
TITLE_RULE_VERSION = "1"
# Full first-release date + IGDB release status onto already-matched records. Bump to re-ask
# (a status MOVES: a game leaves early access, a storefront delists one), which is the whole
# point of the health check reading it.
RELEASE_VERSION = "1"
# How often the unfinished games (early access, alpha, beta…) get their status re-asked. See
# backfill_release: the steady-state pass is a couple of hundred ids, not the library.
RELEASE_REFRESH_DAYS = 7.0
# GameTDB is dump-backed, so a re-match is free — bump this and every disc picks up the
# new record shape (this bump adds the box front, `cover`).
GAMETDB_VERSION = "2"
# One metadata call per already-matched manual, to recover the page count and the PDF that
# _files() computed and threw away. v2: v1 counted loose image files and so reported "1
# page" for any scanned booklet (its pages live in a _jp2.zip; the one loose image is the
# Archive's thumbnail). The count now comes from scandata.xml, and v2 re-does every row.
MANUALS_FILES_VERSION = "2"
# Written when a manual-cover warm pass completes — observability only, never a
# skip: newly matched manuals must be picked up on every boot, and the per-item
# "done" marker is the cover file itself on the PVC (see backfill_manual_covers).
MANUAL_COVERS_VERSION = "1"
# The platforms whose shelf case is a cardboard sleeve, not a hinged shell — the
# `kind: "cart"` rows of MEDIA in static/media.js (keep the two in step). The
# shelf only draws a booklet in a hinged lid (opensBy() === "hinge"), so warming
# covers for these would download PDFs nobody's case will ever show.
CART_PLATFORMS = frozenset({
    "NES", "Nintendo Entertainment System", "SNES", "Super Nintendo",
    "Nintendo 64", "Game Boy", "Game Boy Color", "Game Boy Advance",
    "Sega Genesis", "Game Gear", "Virtual Boy", "Nintendo Virtual Boy",
    "Atari 2600", "Neo-Geo", "WonderSwan",
})
# Bump to discard PCGamingWiki rows written while its dump was still incomplete.
PCGW_VERSION = "2"


class Enricher:
    def __init__(self, igdb_client, db_path: str, backfill: bool = False,
                 secondary: dict = None, fallback=None,
                 value_rescrape_days: int = VALUE_RESCRAPE_DAYS,
                 release_refresh_days: float = RELEASE_REFRESH_DAYS):
        self._igdb = igdb_client
        self._value_rescrape_days = value_rescrape_days
        self._release_refresh_days = release_refresh_days
        self._secondary = dict(secondary or {})     # name -> client
        self._fallback = fallback                   # tried when IGDB misses
        self._backfill = backfill
        self._validator = MatchValidator()
        self._key_meta: dict = {}
        self._rematch_started = False
        # Set by app.py to platformdb.steam_appid_for_key: the appid of the copy
        # the admin actually OWNS, which beats whatever IGDB's external_games
        # guessed (IGDB links Fallout: New Vegas to an appid I don't have).
        self.appid_override = None
        # Set by app.py to ManualCovers.warm: pre-renders each manual's front
        # cover for the shelf's box lid before anyone pulls the box.
        self.manual_cover_warm = None
        self._sources = ["igdb"] + list(self._secondary)

        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._stop = threading.Event()
        self._q = {s: deque() for s in self._sources}
        self._queued = {s: set() for s in self._sources}
        # Keys a source is waiting on IGDB for. Still in _queued (so stats and _drain count
        # them as pending), just not in _q: they go back in when _save_igdb records the game
        # (_unpark) or someone asks for the key again (request).
        self._parked = {s: set() for s in self._sources if s in _WAITS_ON_IGDB}
        self._workers = {}

        self._db_lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        # The whole-library light map (get_all_light) costs ~3s to build — it JSON-parses
        # every matched record — and it was rebuilt on EVERY request, holding the DB lock that
        # long (starving the page's fast per-page get_light) and holding a connection that long
        # (starving the cover image loads). Cache it, keyed on the connection's total_changes so
        # it's instant while nothing writes; and while a backfill IS writing (total_changes
        # ticks every match), serve the last build until it's _ALL_LIGHT_TTL seconds stale
        # rather than rebuilding on every request. The parse itself runs OUTSIDE the lock.
        self._all_light_lock = threading.Lock()
        self._all_light_cache = None
        self._all_light_ver = -1
        self._all_light_ts = 0.0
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
        self._db.execute("CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)")
        self._db.commit()
        # Workers report every lookup to it; app.py gives it a notifier and starts it.
        self.health = ScraperHealth(self)

    # -- collection value over time -----------------------------------------
    # Re-scrape prices every N days (the snapshot itself is daily and free).
    # GameEye only ever tells us today's price, so a trend has to be recorded as
    # it happens. One row per day; the first won't be interesting, the hundredth
    # will be.
    _COND_KEY = {"complete": "priceCib", "cib": "priceCib", "loose": "priceLoose", "new": "priceNew"}

    @staticmethod
    def _copies(notes):
        """"Two copies owned" -> 2. Mirrors quantityFromNotes() in the UI."""
        if not notes:
            return 1
        m = re.search(r"(\d+)\s+cop(?:y|ies)", str(notes), re.I)
        if m:
            return int(m.group(1))
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                 "six": 6, "seven": 7, "eight": 8}
        m = re.search(r"\b(one|two|three|four|five|six|seven|eight)\s+cop(?:y|ies)", str(notes), re.I)
        return words.get(m.group(1).lower(), 1) if m else 1

    def snapshot_value(self):
        """Record today's total collection value (owned physical games)."""
        gate = _SOURCE_GATE["gameye"]
        with self._lock:
            owned = {k: m for k, m in self._key_meta.items() if gate(m)}
        if not owned:
            return
        prices = self._get("gameye", list(owned))
        total, priced = 0.0, 0
        for key, meta in owned.items():
            entry = prices.get(key)
            if not entry or entry[0] != "matched" or not entry[1]:
                continue
            field = self._COND_KEY.get(str(meta.get("condition") or "").lower(), "priceLoose")
            price = entry[1].get(field) or entry[1].get("priceLoose")
            if price is None:
                continue
            total += price * self._copies(meta.get("notes"))
            priced += 1
        day = datetime.now(timezone.utc).date().isoformat()
        with self._db_lock:
            self._db.execute(
                "INSERT OR REPLACE INTO value_history(day,total,games,priced) VALUES(?,?,?,?)",
                (day, round(total, 2), len(owned), priced),
            )
            self._db.commit()
        log.info("value snapshot %s: $%s across %d priced games", day, f"{total:,.2f}", priced)

    def value_history(self):
        with self._db_lock:
            rows = self._db.execute(
                "SELECT day,total,games,priced FROM value_history ORDER BY day"
            ).fetchall()
        return [{"day": d, "total": t, "games": g, "priced": p} for d, t, g, p in rows]

    def _kv_get(self, k):
        with self._db_lock:
            row = self._db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def _kv_set(self, k, v):
        with self._db_lock:
            self._db.execute("INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)", (k, v))
            self._db.commit()

    def _days_since_scrape(self):
        last = self._kv_get("gameye_scraped")
        if not last:
            return 10 ** 6                      # never scraped: do it now
        try:
            then = datetime.fromisoformat(last).date()
        except ValueError:
            return 10 ** 6
        return (datetime.now(timezone.utc).date() - then).days

    def refresh_source(self, src):
        """Re-scrape every game a source applies to, ignoring cached results.

        request() deliberately skips keys that already resolved — that's what
        stops the backfill re-doing work. For prices we want the opposite: a
        cached price is a stale price. Manual overrides are still protected, by
        the manual=1 guard in _save_secondary.
        """
        if src not in self._secondary:
            return 0
        gate = _SOURCE_GATE.get(src)
        with self._cv:
            n = 0
            for key, meta in self._key_meta.items():
                if gate and not gate(meta):
                    continue
                if key in self._queued[src]:
                    continue
                self._q[src].append(key)
                self._queued[src].add(key)
                n += 1
            self._cv.notify_all()
        log.info("%s: re-queued %d games for a fresh scrape", src, n)
        return n

    def _drain(self, src, timeout):
        """Block until a source's queue empties (or we run out of patience)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if not self._queued[src]:
                    return True
            if self._stop.wait(30):
                return False
        return False

    def _value_loop(self):
        """Snapshot once a day.

        Waits for the first reindex: start() runs before the poller has fetched
        the spreadsheet, so at boot there are no keys to price and an eager
        snapshot would record nothing and then sleep for 24 hours.
        """
        while not self._stop.is_set():
            with self._lock:
                ready = bool(self._key_meta)
            if not ready:
                if self._stop.wait(20):
                    return
                continue
            try:
                # Prices are re-scraped weekly: GameEye allows 500/hr and there
                # are ~2k owned physical games, so a full pass is ~4h — fine
                # weekly, wasteful daily, and market values don't move that fast.
                # The snapshot itself runs daily regardless, so buying or selling
                # something shows up the next day even between scrapes.
                #
                # The "last scraped" date lives in the DB, not in memory: this
                # process restarts on every deploy, and an in-memory counter
                # would kick off a 4-hour scrape each time.
                if self._days_since_scrape() >= self._value_rescrape_days:
                    if self.refresh_source("gameye"):
                        self._drain("gameye", timeout=8 * 3600)
                    self._kv_set("gameye_scraped", datetime.now(timezone.utc).date().isoformat())
                self.snapshot_value()
            except Exception as exc:
                log.warning("value snapshot failed: %s", exc)
            if self._stop.wait(24 * 3600):
                return

    def _table(self, src):
        return "enrichment" if src == "igdb" else src

    def appid_for(self, key):
        """The Steam appid for a key: the one the admin's linked library says
        they own when it differs, else the one on the IGDB record."""
        if self.appid_override is not None:
            owned = self.appid_override(key)
            if owned:
                return str(owned)
        row = self._get("enrichment", [key]).get(key)
        if not row or row[0] != "matched" or not row[1]:
            return None
        st = (row[1].get("stores") or {}).get("steam")
        if not st:
            return None
        return st.get("id") if isinstance(st, dict) else str(st)

    def slug_for(self, key):
        """The IGDB slug from a key's primary metadata record.

        Wikidata files games under the slug (`chrono-trigger`), not the numeric id, and the
        slug is already sitting in every IGDB record's `url`. A record that came from a
        FALLBACK source (IGN, Steam, LaunchBox…) has a url too, but not an igdb.com one —
        slug_from_igdb_url returns None for those, which is correct: Wikidata can't be
        joined to them.
        """
        row = self._get("enrichment", [key]).get(key)
        if not row or row[0] != "matched" or not row[1]:
            return None
        return slug_from_igdb_url(row[1].get("url"))

    # -- keys / index -------------------------------------------------------
    def key_for(self, title, platform, year) -> str:
        return match_key_for(title, platform, year)

    def reindex(self, parsed: dict, sweep: bool = True):
        """Rebuild the key index from a dataset, stamping `_k` on every row.

        `sweep=False` skips the fallback's no_match clear-out below. A staged write
        (edits.py) reindexes to register ONE new row, and it must not also throw
        away every unmatched game's cached verdict — that is a whole-library
        re-crawl as a side effect of adding a game.
        """
        key_meta = {}
        for sheet, title_field in SHEET_TITLE.items():
            for r in parsed.get(sheet, {}).get("rows", []):
                title = r.get(title_field)
                if not title:
                    continue
                k = self.key_for(title, r.get("platform"), r.get("releaseYear"))
                r["_k"] = k
                if k not in key_meta:
                    key_meta[k] = {
                        "title": title, "platform": r.get("platform"), "year": r.get("releaseYear"),
                        # Which regional pressing GameTDB hands back (regions.rank). The key
                        # drops the region, so like every field here the first row's wins.
                        "releaseRegion": r.get("releaseRegion"),
                        "developer": r.get("developer"), "publisher": r.get("publisher"),
                        "franchise": r.get("franchise"),
                        # For the per-source gates in _SOURCE_GATE, and for
                        # ArcadeDB, which looks up by romset rather than title.
                        "owned": bool(r.get("owned")), "format": r.get("format"),
                        "mameRomset": r.get("mameRomset"), "genre": r.get("genre"),
                        # For the daily value snapshot: price depends on the
                        # copy's condition, and the notes say how many you own.
                        "condition": r.get("condition"), "notes": r.get("notes"),
                    }
        with self._lock:
            self._key_meta = key_meta
        # Give previously-unmatched games a shot at the fallback sources by clearing their
        # no_match rows so the backfill reprocesses them — but NEVER the manual ones. A
        # "Remove" pins a game as no_match with manual=1 precisely to say "stop matching
        # this"; sweeping it up here deleted that decision on every restart and rescan, and
        # auto-matching cheerfully put the wrong game back (Playdate's "Platformer" kept
        # re-matching a PC game called "The Platformer").
        if self._fallback and sweep:
            with self._db_lock:
                self._db.execute(
                    "DELETE FROM enrichment WHERE status='no_match'"
                    " AND (manual IS NULL OR manual = 0)")
                self._db.commit()
        # Before request(), which skips any key that already has a row: a purged
        # match has to be gone by then to be asked again.
        self.purge_refused_matches()
        if self._backfill:
            self.request(list(key_meta.keys()), front=False)
        # Not in start(): a re-match needs each row's TITLE, and the key index is
        # the only place that survives — a match key is normalised past recovery.
        self._start_rematch()
        log.info("enrich: indexed %d match keys (backfill=%s, sources=%s)",
                 len(key_meta), self._backfill, self._sources)

    # -- db helpers ---------------------------------------------------------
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

    def _save_igdb(self, key, enrichment, score, manual=False):
        try:
            self._write_igdb(key, enrichment, score, manual)
        finally:
            # After the commit, outside the DB lock: a source parked on this key can run now.
            self._unpark(key)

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

    def _unpark(self, key):
        """IGDB has an answer for `key`: hand it back to every source that parked it."""
        with self._cv:
            moved = False
            for src, parked in self._parked.items():
                if key in parked:
                    parked.discard(key)
                    if key in self._queued[src]:      # an override may have settled it meanwhile
                        self._q[src].appendleft(key)  # it has waited its turn already
                        moved = True
            if moved:
                self._cv.notify_all()

    def _park(self, src, key):
        """Set `key` aside until IGDB resolves it, instead of re-queueing it to spin.

        The re-check closes the race with _save_igdb: if IGDB commits between our status read
        and the park, its _unpark ran too early to see the key — so look again once parked.
        Either the commit is visible to the re-check, or its _unpark comes after the park."""
        with self._lock:
            self._parked[src].add(key)
        if self._status("enrichment", key) is not None:
            self._unpark(key)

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

    # -- manual override (IGDB) --------------------------------------------
    def set_override(self, key, enrichment):
        enrichment = dict(enrichment)
        enrichment["manual"] = True
        # Attach the relationship graph NOW rather than at the next boot's
        # backfill_relations pass: the grouped ("combine") view walks a port up to
        # its parent via `relations`, so a manual map to a port id that ships
        # without them sits outside its own game's group until the pod restarts.
        gid = enrichment.get("igdbId")
        if gid and not enrichment.get("relations"):
            try:
                rel = self._igdb.relations_for([gid]).get(int(gid))
                if rel:
                    enrichment["relations"] = rel
            except Exception as exc:
                log.debug("override: relations fetch failed for %s: %s", key, exc)
        self._save_igdb(key, enrichment, enrichment.get("confidence") or 0, manual=True)
        with self._lock:
            self._queued["igdb"].discard(key)

    def clear_override(self, key):
        with self._db_lock:
            self._db.execute("DELETE FROM enrichment WHERE match_key=?", (key,))
            self._db.commit()
        self.request([key])

    def meta_for(self, key):
        return self._key_meta.get(key)

    def keys_meta(self) -> dict:
        """A snapshot of {match_key: meta} for every sheet row — the sync
        engine matches the linked platform libraries against this."""
        with self._lock:
            return dict(self._key_meta)

    def requeue_appid_sources(self, keys):
        """Drop and re-request the appid-keyed sources (steamx, pcgw) for keys
        whose owned appid differs from IGDB's guess — their rows were fetched
        under the wrong id. Manual pins stay, as everywhere."""
        todo = [k for k in keys if k in self._key_meta]
        if not todo:
            return
        with self._db_lock:
            qs = ",".join("?" * len(todo))
            for src in _NEEDS_APPID & set(self._secondary):
                self._db.execute(
                    f"DELETE FROM {src} WHERE match_key IN ({qs})"
                    " AND (manual IS NULL OR manual=0)", todo)
            self._db.commit()
        self.request(todo, front=False)

    def set_source_override(self, source, key, record):
        """Pin any source (igdb or a secondary) to a manually chosen record."""
        if source == "igdb":
            self.set_override(key, record)
        elif source in self._secondary:
            rec = dict(record)
            rec["manual"] = True
            self._save_secondary(source, key, rec, manual=True)
            with self._lock:
                self._queued[source].discard(key)

    def remove_source(self, source, key):
        """Pin a source as 'no match' (manual), so auto-matching won't re-fill it.
        Different from clear_source_override, which hands the key back to auto."""
        if source == "igdb":
            self._save_igdb(key, None, 0, manual=True)
        elif source in self._secondary:
            self._save_secondary(source, key, None, manual=True)
        else:
            return
        with self._lock:
            self._queued[source].discard(key)

    def clear_source_override(self, source, key):
        if source == "igdb":
            self.clear_override(key)
        elif source in self._secondary:
            with self._db_lock:
                self._db.execute(f"DELETE FROM {source} WHERE match_key=?", (key,))
                self._db.commit()
            self.request([key])

    # -- request / read -----------------------------------------------------
    def request(self, keys, front=True):
        # A library refresh can contain 15k keys across 17 sources. Do bounded
        # bulk reads outside the queue lock, not one DB lookup per key/source
        # while blocking workers, stats, and interactive requests for the whole run.
        keys = list(dict.fromkeys(keys))
        for offset in range(0, len(keys), 256):
            batch = keys[offset:offset + 256]
            resolved = {}
            qs = ",".join("?" * len(batch))
            for src in self._sources:
                with self._db_lock:
                    resolved[src] = {r[0] for r in self._db.execute(
                        f"SELECT match_key FROM {self._table(src)} "
                        f"WHERE match_key IN ({qs}) AND status IS NOT NULL AND status != ''",
                        batch).fetchall()}
            with self._cv:
                for k in batch:
                    meta = self._key_meta.get(k)
                    if meta is None:
                        continue
                    for src in self._sources:
                        gate = _SOURCE_GATE.get(src)
                        if (gate and not gate(meta)) or k in resolved[src]:
                            continue
                        q = self._q[src]
                        parked = self._parked.get(src)
                        if parked and k in parked:
                            # Asked again — give it another look: requeue_appid_sources
                            # asks after the owned appid changed, and appid_for reads that
                            # override before IGDB, so the key may be runnable now.
                            parked.discard(k)
                            (q.appendleft if front else q.append)(k)
                            continue
                        if k in self._queued[src]:
                            if front:
                                try:
                                    q.remove(k)
                                except ValueError:
                                    pass
                                q.appendleft(k)
                            continue
                        (q.appendleft if front else q.append)(k)
                        self._queued[src].add(k)
                self._cv.notify_all()

    def _secondary_light(self, key):
        out = {}
        for src, extract in _SECONDARY_LIGHT.items():
            if src not in self._secondary:
                continue
            entry = self._get(src, [key]).get(key)
            if entry and entry[0] == "matched":
                out.update(extract(entry[1]))
        return out

    def _manual(self, table, keys):
        """The subset of keys whose match was set by hand."""
        if not keys:
            return set()
        with self._db_lock:
            qs = ",".join("?" * len(keys))
            return {r[0] for r in self._db.execute(
                f"SELECT match_key FROM {table} WHERE manual=1 AND match_key IN ({qs})", keys)}

    def get_light(self, keys):
        igdb = self._get("enrichment", keys)
        manual = self._manual("enrichment", keys)
        sec = {src: self._get(src, keys) for src in self._secondary}
        items, pending = {}, []
        for k in keys:
            e = igdb.get(k)
            base = {f: e[1].get(f) for f in _IGDB_LIGHT} if e and e[0] == "matched" else {}
            if e and e[0] == "matched":
                vid = _light_video(e[1])
                base["video"] = vid
                base["rel"] = _light_relations(e[1])
                if not vid:                                   # only trailer-less games carry shots
                    shots = _light_shots(e[1])
                    if shots:
                        base["shots"] = shots
                if k in manual:
                    base["manualMatch"] = True
            for src, extract in _SECONDARY_LIGHT.items():
                entry = sec.get(src, {}).get(k)
                if entry and entry[0] == "matched":
                    base.update(extract(entry[1]))
            if base:
                items[k] = base
            if e is None or any(sec[src].get(k) is None for src in self._secondary):
                pending.append(k)
        return items, pending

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

    @property
    def normalize(self):
        return self._validator.normalize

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

    # The cover chain and nothing else — the exact fields coverSrc() walks, in the order it
    # walks them (static/enrich.js). Everything else in the light map is for facets, sorts,
    # stats and the model, none of which any pixel is waiting on.
    _COVER_LIGHT = ("cover", "coverUrl", "vgcCover", "adbCover", "gtdbCover",
                    "thumbyCover", "vnCover")

    def get_all_covers(self):
        """Build artwork independently of the full metadata map.

        Only the primary and five artwork sources are needed. Project primary art in
        SQLite so large descriptions, relations and screenshots never enter Python.
        Keep the same secondary extractors as get_all_light for fallback semantics.
        The HTTP response cache owns freshness and coalesces concurrent cover builds.
        """
        out = {}
        for mk, cover, url in self._light_rows(
                "enrichment", "json_extract(data, '$.cover'), json_extract(data, '$.coverUrl')"):
            c = {k: v for k, v in (("cover", cover), ("coverUrl", url)) if v}
            if c:
                out[mk] = c
        for src in ("arcadedb", "vndb", "vgchartz", "thumby", "gametdb"):
            if src not in self._secondary:
                continue
            extract = _SECONDARY_LIGHT[src]
            for mk, data in self._light_rows(src, "data"):
                if data:
                    c = {k: v for k, v in extract(json.loads(data)).items()
                         if k in self._COVER_LIGHT and v}
                    if c:
                        out.setdefault(mk, {}).update(c)
        return out

    def get_all_light(self):
        # Full-map readers share this build, even on concurrent misses.
        with self._all_light_lock:
            return self._build_all_light()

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

    def _build_all_light(self):
        now = time.monotonic()
        with self._db_lock:
            ver = self._db.total_changes
            cache = self._all_light_cache
            if cache is not None and (self._all_light_ver == ver
                                      or now - self._all_light_ts < _ALL_LIGHT_TTL):
                return cache
        bulk_facets = [f for f in _FACET_LIGHT if f not in _BULK_DROP]
        out = {}
        for mk, data, manual in self._light_rows("enrichment", "data,manual"):
            if data:
                d = json.loads(data)
                out[mk] = {f: d.get(f) for f in bulk_facets}
                vid = _light_video(d)
                out[mk]["video"] = vid
                out[mk]["rel"] = _light_relations(d)
                if not vid:                               # only trailer-less games carry shots
                    shots = _light_shots(d)
                    if shots:
                        out[mk]["shots"] = shots
                if manual:
                    out[mk]["manualMatch"] = True
        for src, extract in _SECONDARY_LIGHT.items():
            if src not in self._secondary:
                continue
            for mk, data in self._light_rows(src, "data"):
                if data:
                    out.setdefault(mk, {}).update(
                        {k: v for k, v in extract(json.loads(data)).items()
                         if k not in _BULK_DROP})
        self._all_light_ver = ver
        self._all_light_ts = now
        self._all_light_cache = out
        return out

    def get_detail(self, key):
        e = self._get("enrichment", [key]).get(key)
        if e:
            return e[0], (e[1] if e[0] == "matched" else None)
        self.request([key])
        return "pending", None

    def get_secondary(self, src, key):
        if src not in self._secondary:
            return None
        entry = self._get(src, [key]).get(key)
        return entry[1] if (entry and entry[0] == "matched") else None

    def stats(self):
        with self._db_lock:
            im = self._db.execute("SELECT COUNT(*) FROM enrichment WHERE status='matched'").fetchone()[0]
            ir = self._db.execute("SELECT COUNT(*) FROM enrichment").fetchone()[0]
            sec = {}
            for src in self._secondary:
                m = self._db.execute(f"SELECT COUNT(*) FROM {src} WHERE status='matched'").fetchone()[0]
                r = self._db.execute(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
                sec[src] = {"matched": m, "resolved": r}
        with self._lock:
            total = len(self._key_meta)
            iq = len(self._queued["igdb"])
            for src in self._secondary:
                sec[src]["queued"] = len(self._queued[src])
                # A gated source is only ever asked about the games it applies to,
                # so measure it against THAT total — otherwise ArcadeDB (584 of
                # 14.9k games) would sit at 4% forever and never read as complete.
                gate = _SOURCE_GATE.get(src)
                sec[src]["total"] = (
                    sum(1 for m in self._key_meta.values() if gate(m)) if gate else total
                )
        complete = ir >= total and all(
            sec[s]["resolved"] >= sec[s]["total"] for s in self._secondary)
        return {"total": total, "resolved": ir, "matched": im, "queued": iq,
                "sources": sec, "backfill": self._backfill, "complete": complete}

    @property
    def ready(self):
        return bool(self._key_meta)

    # -- workers ------------------------------------------------------------
    def fetch(self, src, meta, appid=None, slug=None):
        """Ask one source about one game, the way its worker does, without saving.

        The worker and the scraper health probe (scraper_health.py) share this, so a
        probe exercises the same request a real lookup would.
        """
        if src == "igdb":
            enrichment, _score = self._igdb.match(
                meta["title"], meta["platform"], meta["year"],
                meta.get("developer"), meta.get("publisher"), meta.get("franchise"))
            return enrichment
        client = self._secondary[src]
        if src in _NEEDS_APPID:
            return client.match_meta({**meta, "steamAppId": appid})
        if src in _NEEDS_SLUG:
            return client.match_meta({**meta, "igdbSlug": slug})
        # ArcadeDB keys on the MAME romset and Thumby/VNDB on
        # platform/genre — a bare (title, platform, year) isn't enough.
        if hasattr(client, "match_meta"):
            return client.match_meta(meta)
        return client.match(meta["title"], meta["platform"], meta["year"])

    def probe_keys(self, src, limit=3):
        """Keys this source matched before, still on the sheet: canaries for a probe.

        Manual overrides are skipped (a probe would not reproduce them), and the
        appid/slug a keyed source needs is resolved here.
        """
        table = self._table(src)
        with self._db_lock:
            rows = self._db.execute(
                f"SELECT match_key FROM {table} WHERE status='matched' AND COALESCE(manual,0)=0 "
                "ORDER BY RANDOM() LIMIT ?", (limit * 8,)).fetchall()
        out = []
        for (key,) in rows:
            meta = self._key_meta.get(key)
            if not meta:
                continue
            extra = {}
            if src == "igdb":
                # A fallback source (IGN, Steam…) answered for some keys; IGDB itself
                # never matched those, so they cannot show whether IGDB still works.
                if not self.slug_for(key):
                    continue
            elif src in _NEEDS_APPID:
                extra["appid"] = self.appid_for(key)
                if not extra["appid"]:
                    continue
            elif src in _NEEDS_SLUG:
                extra["slug"] = self.slug_for(key)
                if not extra["slug"]:
                    continue
            out.append((key, meta, extra))
            if len(out) >= limit:
                break
        return out

    def _loop(self, src):
        while not self._stop.is_set():
            client = self._secondary.get(src)
            # A dump-backed source (PCGamingWiki, Wikidata, GameTDB) fetches its dataset in the
            # background at boot. Asking it anything before that lands would get None back and
            # be written down as a permanent no_match — a source that is merely still loading
            # would end up with an empty table forever. Wait, without touching the queue: this
            # used to pop a key, put it back and sleep, twice a second, until the dump arrived.
            if client is not None and not getattr(client, "ready", True):
                self._stop.wait(1.0)
                continue
            with self._cv:
                while not self._q[src] and not self._stop.is_set():
                    self._cv.wait(timeout=1.0)
                if self._stop.is_set():
                    return
                key = self._q[src].popleft()
                meta = self._key_meta.get(key)
            if not meta:
                with self._lock:
                    self._queued[src].discard(key)
                continue
            requeued = False
            try:
                if src == "igdb":
                    enrichment, score = self._igdb.match(
                        meta["title"], meta["platform"], meta["year"],
                        meta["developer"], meta["publisher"], meta["franchise"])
                    if enrichment is None and self._fallback:   # IGDB miss → fallbacks
                        fb = self._fallback.match(meta["title"], meta["platform"], meta["year"])
                        if fb:
                            enrichment, score = fb, fb.get("confidence") or 0
                    self._save_igdb(key, enrichment, score)
                elif src in _NEEDS_APPID:
                    appid = self.appid_for(key)
                    if appid is None:
                        if self._status("enrichment", key) is None:
                            # IGDB hasn't got to this game yet. Park it until it
                            # does, rather than recording a no_match we'd never
                            # revisit — or cycling it round the queue, which cost
                            # two DB reads under the shared lock 20 times a second.
                            self._park(src, key)
                            requeued = True
                            continue
                        # IGDB resolved and there's no Steam id — nothing to ask.
                        self._save_secondary(src, key, None)
                        continue
                    self._save_secondary(src, key, self.fetch(src, meta, appid=appid))
                elif src in _NEEDS_SLUG:
                    slug = self.slug_for(key)
                    if slug is None:
                        if self._status("enrichment", key) is None:
                            self._park(src, key)        # IGDB hasn't got here yet
                            requeued = True
                            continue
                        # IGDB resolved to nothing (or to a fallback source, which has no
                        # slug), so there is no key to look this up by. Nothing to ask.
                        self._save_secondary(src, key, None)
                        continue
                    self._save_secondary(src, key, self.fetch(src, meta, slug=slug))
                else:
                    self._save_secondary(src, key, self.fetch(src, meta))
                self.health.record_success(src)
            except Exception as exc:
                log.warning("%s enrich failed for %r: %s", src, meta["title"], exc)
                self.health.record_error(src, exc)
                time.sleep(1.0)
            finally:
                if not requeued:
                    with self._lock:
                        self._queued[src].discard(key)

    def backfill_stores(self):
        """One-off: add `stores` to records matched before we asked IGDB for them.

        Cheap — fetch-by-id batches 500 games per call, so the whole library is
        ~30 requests rather than 14.5k searches. Steam-sourced fallback records
        get theirs parsed straight out of the stored URL, no network at all.
        """
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, data FROM enrichment WHERE status='matched' AND data IS NOT NULL"
            ).fetchall()

        stale = self._kv_get("stores_version") != STORES_VERSION
        need, steam_fixed = {}, 0
        for key, igdb_id, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            if rec.get("stores") and not stale:
                continue
            m = re.search(r"/app/(\d+)", rec.get("url") or "")
            if (rec.get("source") == "Steam") and m:
                rec["stores"] = {"steam": {"id": m.group(1),
                                           "url": f"https://store.steampowered.com/app/{m.group(1)}/"}}
                with self._db_lock:
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?",
                                     (json.dumps(rec), key))
                steam_fixed += 1
            elif igdb_id:
                need.setdefault(int(igdb_id), []).append(key)
        if steam_fixed:
            with self._db_lock:
                self._db.commit()

        if not need or not self._igdb.configured:
            log.info("stores backfill: %d from Steam URLs, nothing to fetch", steam_fixed)
            return
        log.info("stores backfill: fetching storefront ids for %d games", len(need))
        found = 0
        try:
            stores = self._igdb.stores_for(list(need))
        except Exception as exc:
            log.warning("stores backfill failed: %s", exc)
            return
        with self._db_lock:
            for gid, st in stores.items():
                # Every row sharing this IGDB id — the same game on PS5 and PC is
                # two rows and both want the appid.
                for key in need.get(gid, []):
                    row = self._db.execute("SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                    if not row or not row[0]:
                        continue
                    rec = json.loads(row[0])
                    rec["stores"] = st
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?", (json.dumps(rec), key))
                    found += 1
            self._db.commit()
        self._kv_set("stores_version", STORES_VERSION)
        log.info("stores backfill: %d games got storefront ids (+%d from Steam URLs)", found, steam_fixed)

    def backfill_relations(self):
        """Add IGDB's relationship graph (parent/dlcs/remakes/ports/…) to matched
        records. Fetch-by-id, 500 per request — the whole library in ~30 calls."""
        if not self._igdb.configured:
            return
        stale = self._kv_get("relations_version") != RELATIONS_VERSION
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, data FROM enrichment"
                " WHERE status='matched' AND igdb_id IS NOT NULL AND data IS NOT NULL"
            ).fetchall()
        need = {}
        for key, igdb_id, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            if rec.get("relations") and not stale:
                continue
            need.setdefault(int(igdb_id), []).append(key)
        if not need:
            return
        log.info("relations backfill: fetching the graph for %d games", len(need))
        found = 0
        try:
            rels = self._igdb.relations_for(list(need))
        except Exception as exc:
            log.warning("relations backfill failed: %s", exc)
            return
        with self._db_lock:
            for gid, rel in rels.items():
                for key in need.get(gid, []):
                    row = self._db.execute("SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                    if not row or not row[0]:
                        continue
                    rec = json.loads(row[0])
                    rec["relations"] = rel
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?", (json.dumps(rec), key))
                    found += 1
            self._db.commit()
        self._kv_set("relations_version", RELATIONS_VERSION)
        log.info("relations backfill: %d games linked", found)

    def backfill_franchises(self):
        """Franchises are fetched at match time but weren't always stored. Backfill them
        onto matched records by id, 500 per request — a few calls for the whole library."""
        if not self._igdb.configured:
            return
        stale = self._kv_get("franchise_version") != FRANCHISE_VERSION
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, data FROM enrichment"
                " WHERE status='matched' AND igdb_id IS NOT NULL AND data IS NOT NULL"
            ).fetchall()
        need = {}
        for key, igdb_id, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            if rec.get("franchises") is not None and not stale:
                continue
            need.setdefault(int(igdb_id), []).append(key)
        if not need:
            self._kv_set("franchise_version", FRANCHISE_VERSION)
            return
        log.info("franchise backfill: fetching franchises for %d games", len(need))
        try:
            frans = self._igdb.franchises_for(list(need))
        except Exception as exc:
            log.warning("franchise backfill failed: %s", exc)
            return
        found = 0
        with self._db_lock:
            for gid, names in frans.items():
                for key in need.get(gid, []):
                    row = self._db.execute("SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                    if not row or not row[0]:
                        continue
                    rec = json.loads(row[0])
                    rec["franchises"] = names          # [] is a valid answer: "none"
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?", (json.dumps(rec), key))
                    found += 1
            # ids IGDB returned nothing for still get an explicit [] so we don't re-ask.
            for gid, keys in need.items():
                if gid in frans:
                    continue
                for key in keys:
                    row = self._db.execute("SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                    if not row or not row[0]:
                        continue
                    rec = json.loads(row[0])
                    rec.setdefault("franchises", [])
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?", (json.dumps(rec), key))
            self._db.commit()
        self._kv_set("franchise_version", FRANCHISE_VERSION)
        log.info("franchise backfill: %d records updated", found)

    def backfill_extras(self):
        """Keywords, engines, age rating and perspectives onto already-matched records.

        Perspectives were being FETCHED and stored all along and simply never sent to the
        browser; the other three are new fields. Rather than re-match 14,000 games, fetch
        them by igdb id, 500 to a request — a couple of dozen calls for the whole library."""
        if not self._igdb.configured:
            return
        stale = self._kv_get("extras_version") != EXTRAS_VERSION
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, data FROM enrichment"
                " WHERE status='matched' AND igdb_id IS NOT NULL AND data IS NOT NULL"
            ).fetchall()
        need = {}
        for key, igdb_id, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            if rec.get("keywords") is not None and not stale:
                continue
            need.setdefault(int(igdb_id), []).append(key)
        if not need:
            self._kv_set("extras_version", EXTRAS_VERSION)
            return
        log.info("extras backfill: fetching keywords/engines/ratings for %d games", len(need))
        stats = {"found": 0}

        def write(batch, asked):
            """Commit each chunk as it lands. 13,854 games is a long walk, and holding the
            lot in memory to write at the end means one 429 near the finish throws away
            everything — which is exactly what happened the first time."""
            with self._db_lock:
                for gid in asked:
                    got = batch.get(gid)
                    for key in need.get(gid, []):
                        row = self._db.execute(
                            "SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                        if not row or not row[0]:
                            continue
                        rec = json.loads(row[0])
                        if got:
                            rec.update(got)
                            stats["found"] += 1
                        else:
                            # IGDB knows nothing: write empties so we never ask again.
                            rec.setdefault("keywords", [])
                            rec.setdefault("engines", [])
                            rec.setdefault("perspectives", [])
                            rec.setdefault("ageRating", None)
                        self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?",
                                         (json.dumps(rec), key))
                self._db.commit()

        try:
            self._igdb.extras_for(list(need), on_chunk=write)
        except Exception as exc:
            log.warning("extras backfill stopped early: %s (progress is saved)", exc)
            return
        self._kv_set("extras_version", EXTRAS_VERSION)
        log.info("extras backfill: %d records updated", stats["found"])

    def backfill_critic(self):
        """IGDB's two outside opinions — aggregated_rating (the EXTERNAL CRITIC score) and
        rating (what IGDB's own PLAYERS think). We always asked for both and stored neither,
        so every older record is missing them. The critic score is the best fallback for a
        game Metacritic never covered.

        v2 adds the player score, which had been quietly null on 98.8% of the library: the
        field was in the record shape, in the light map and read by the prediction model,
        but only games matched after it was added ever got one. IGDB has a player score for
        61% of this library, and for the games that are NOT on the sheet it is the only
        player score there is — GameFAQs lives in a spreadsheet column a catalogue game
        hasn't got. Worth 0.45 points of prediction error on those. See predict.js."""
        if not self._igdb.configured:
            return
        stale = self._kv_get("critic_version") != CRITIC_VERSION
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, igdb_id, data FROM enrichment"
                " WHERE status='matched' AND igdb_id IS NOT NULL AND data IS NOT NULL"
            ).fetchall()
        need = {}
        for key, igdb_id, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            # Both keys, so a record written by v1 (critic only) is still picked up here.
            if "criticRating" in rec and "userRating" in rec and not stale:
                continue
            need.setdefault(int(igdb_id), []).append(key)
        if not need:
            self._kv_set("critic_version", CRITIC_VERSION)
            return
        log.info("critic backfill: fetching IGDB critic + player scores for %d games", len(need))
        try:
            got = self._igdb.critic_for(list(need))
        except Exception as exc:
            log.warning("critic backfill failed: %s", exc)
            return
        found = players = 0
        with self._db_lock:
            for gid, keys in need.items():
                vals = got.get(gid) or {}
                for key in keys:
                    row = self._db.execute("SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                    if not row or not row[0]:
                        continue
                    rec = json.loads(row[0])
                    # None is a valid answer here — it means "nobody scored this" — so write
                    # it rather than skipping, or the next pass re-fetches it forever.
                    rec["criticRating"] = vals.get("criticRating")
                    rec["criticCount"] = vals.get("criticCount")
                    rec["userRating"] = vals.get("userRating")
                    rec["userRatingCount"] = vals.get("userRatingCount")
                    self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?", (json.dumps(rec), key))
                    if vals.get("criticRating") is not None:
                        found += 1
                    if vals.get("userRating") is not None:
                        players += 1
            self._db.commit()
        self._kv_set("critic_version", CRITIC_VERSION)
        log.info("critic backfill: %d games got a critic score, %d got a player score",
                 found, players)

    def backfill_release(self):
        """IGDB's full first-release date and release STATUS onto already-matched records.

        Unlike every other pass here, this one is not a one-off: a release status is the rare
        IGDB field that MOVES after we've stored it — a game leaves early access, a storefront
        delists one. So it runs forever, and the two halves cost very different amounts:

          * the first sweep asks for every matched record that has no status key yet (or all
            of them after a RELEASE_VERSION bump) — 500 flat ids a request, ~30 calls;
          * every RELEASE_REFRESH_DAYS after that it re-asks ONLY the records whose stored
            status is non-null, i.e. the games IGDB itself says are unfinished (early access,
            alpha, beta, cancelled, rumored). That is a few hundred ids, one or two calls, and
            it is the only set whose status can still flip to Released. A null status needs no
            refresh: it already means released, and a future release DATE becomes past without
            anyone re-fetching it, because the health check compares it to today in the
            browser.
        """
        if not self._igdb.configured:
            return
        first = True
        while not self._stop.is_set():
            stale = first and self._kv_get("release_version") != RELEASE_VERSION
            with self._db_lock:
                rows = self._db.execute(
                    "SELECT match_key, igdb_id, data FROM enrichment"
                    " WHERE status='matched' AND igdb_id IS NOT NULL AND data IS NOT NULL"
                ).fetchall()
            need = {}
            for key, igdb_id, raw in rows:
                try:
                    rec = json.loads(raw)
                except Exception:
                    continue
                # Missing the field entirely, or version-bumped, or stored as unfinished —
                # that last one is the recurring refresh set.
                if not stale and "igdbStatus" in rec and rec.get("igdbStatus") is None:
                    continue
                need.setdefault(int(igdb_id), []).append(key)
            if need:
                log.info("release backfill: fetching status + release date for %d games", len(need))
                stats = {"n": 0}

                def write(batch, asked):
                    """Commit per chunk, so a 429 two thirds in keeps what already landed."""
                    with self._db_lock:
                        for gid in asked:
                            got = batch.get(gid)
                            for key in need.get(gid, []):
                                row = self._db.execute(
                                    "SELECT data FROM enrichment WHERE match_key=?", (key,)).fetchone()
                                if not row or not row[0]:
                                    continue
                                rec = json.loads(row[0])
                                # Both keys are written even when IGDB knows nothing, because
                                # a present-and-null status is the answer "it's released" and
                                # is what takes this record out of the refresh set.
                                rec["igdbReleaseDate"] = (got or {}).get("igdbReleaseDate")
                                rec["igdbStatus"] = (got or {}).get("igdbStatus")
                                self._db.execute("UPDATE enrichment SET data=? WHERE match_key=?",
                                                 (json.dumps(rec), key))
                                stats["n"] += 1
                        self._db.commit()

                try:
                    self._igdb.status_for(list(need), on_chunk=write)
                except Exception as exc:
                    log.warning("release backfill stopped early: %s (progress is saved)", exc)
                else:
                    self._kv_set("release_version", RELEASE_VERSION)
                    log.info("release backfill: %d records updated", stats["n"])
            first = False
            if self._stop.wait(self._release_refresh_days * 86400):
                return

    def _await_reindex(self) -> bool:
        """True once the first spreadsheet poll has landed. start() runs before it, so a
        backfill that reads _key_meta has nothing to work with at boot."""
        while not self._stop.is_set():
            with self._lock:
                if self._key_meta:
                    return True
            if self._stop.wait(20):
                return False
        return False

    def reset_pcgw(self):
        """Throw away PCGamingWiki rows resolved against an INCOMPLETE dump.

        1.29.0 shipped with the dump abandoning itself on a 429 a third of the way through,
        and `ready` returning true for a partial map — so every PC game the walk hadn't
        reached yet was resolved to `no_match`, and a no_match is written once and never
        revisited. Those rows are not findings; they're an artefact of a truncated fetch.
        Delete them (never a hand-pinned one) and let them be asked again properly.
        """
        if "pcgw" not in self._secondary:
            return
        if self._kv_get("pcgw_version") == PCGW_VERSION:
            return
        with self._db_lock:
            n = self._db.execute(
                "DELETE FROM pcgw WHERE COALESCE(manual,0)=0").rowcount
            self._db.commit()
        self._kv_set("pcgw_version", PCGW_VERSION)
        log.info("pcgw: cleared %d rows resolved against a partial dump", n)

    def purge_refused_matches(self):
        """Drop cached secondary matches that the current title rule would refuse.

        A match is written once and never re-judged, so tightening MatchValidator
        protects only the games matched after it. This finds the rest by the one
        pairing the tightening removed — two titles sharing nothing but an edition
        ("Raiden V: Director's Cut" filed under Ghost of Tsushima) — and deletes
        them so the next request() asks the source again. IGDB's own table is left
        out: it matched on alternative names the cache does not keep, so the stored
        name alone cannot convict it ("Galaxy Fräulein Yuna" is rightly "Ginga
        Ojousama Densetsu Yuna"). Hand-pinned rows are never touched.
        """
        if not self._key_meta or self._kv_get("title_rule_version") == TITLE_RULE_VERSION:
            return
        purged = Counter()
        with self._db_lock:
            for src in self._secondary:
                try:
                    rows = self._db.execute(
                        f"SELECT match_key, data FROM {src}"
                        " WHERE status='matched' AND data IS NOT NULL AND COALESCE(manual,0)=0"
                    ).fetchall()
                except sqlite3.Error:
                    continue            # a source whose table has another shape
                doomed = []
                for key, raw in rows:
                    title = (self._key_meta.get(key) or {}).get("title")
                    try:
                        rec = json.loads(raw)
                    except ValueError:
                        continue
                    name = (rec.get("name") or rec.get("title")) if isinstance(rec, dict) else None
                    if title and isinstance(name, str) and \
                            self._validator.shares_only_an_edition(title, name):
                        doomed.append((key,))
                if doomed:
                    self._db.executemany(f"DELETE FROM {src} WHERE match_key=?", doomed)
                    purged[src] = len(doomed)
            self._db.commit()
        self._kv_set("title_rule_version", TITLE_RULE_VERSION)
        log.info("title rule: purged %d cached matches it now refuses %s",
                 sum(purged.values()), dict(purged))

    def _start_rematch(self):
        """Launch backfill_matches() once per process, after reindex() has the titles."""
        if not self._igdb or not self._igdb.configured:
            return
        if self._kv_get("match_query_version") == MATCH_QUERY_VERSION:
            return
        with self._lock:
            if self._rematch_started:
                return                  # reindex() runs on every library refresh
            self._rematch_started = True
        threading.Thread(target=self.backfill_matches, name="match-rematch", daemon=True).start()

    def backfill_matches(self):
        """Re-ask IGDB about the games a fallback source had to answer for.

        A miss is written down once and never revisited, which is right while the
        matcher is unchanged and wrong the moment it learns to reach titles it used
        to miss. Bumping MATCH_QUERY_VERSION re-opens those verdicts.

        Only the non-ASCII titles: they are what the current bump is about, and it
        keeps the pass to a couple of hundred requests instead of re-crawling the
        several hundred games that are genuinely not in IGDB. A row that still does
        not match is LEFT ALONE — overwriting a working IGN record with a fresh
        no_match would lose the cover and genres the fallback is there to supply.
        """
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key FROM enrichment"
                " WHERE COALESCE(manual,0)=0 AND (status='no_match' OR igdb_id IS NULL)"
            ).fetchall()
        todo = []
        for (key,) in rows:
            meta = self._key_meta.get(key)
            title = (meta or {}).get("title")
            if title and not title.isascii():
                todo.append((key, meta))
        if not todo:
            self._kv_set("match_query_version", MATCH_QUERY_VERSION)
            log.info("match backfill: nothing left for IGDB to reconsider")
            return

        log.info("match backfill: re-asking IGDB about %d unmatched titles", len(todo))
        found = 0
        for key, meta in todo:
            if self._stop.is_set():
                return                  # resumable: the stamp is only written on a full pass
            try:
                enrichment, score = self._igdb.match(
                    meta["title"], platform=meta.get("platform"),
                    release_year=meta.get("year"), developer=meta.get("developer"),
                    publisher=meta.get("publisher"), franchise=meta.get("franchise"))
            except Exception as exc:
                log.debug("match backfill: %s failed: %s", meta["title"], exc)
                continue
            if not enrichment:
                continue
            self._save_igdb(key, enrichment, score)
            found += 1
            log.info("match backfill: %s -> %s", meta["title"], enrichment.get("name"))
        self._kv_set("match_query_version", MATCH_QUERY_VERSION)
        log.info("match backfill: %d of %d now match IGDB", found, len(todo))

    def backfill_gametdb(self):
        """Re-match GameTDB when the record shape changes.

        This is the one source where a full re-match is free: it is served from a cached
        dump on the PVC, so a "scrape" is a dict lookup and there is no rate limit to
        respect. Bumping GAMETDB_VERSION is therefore the whole migration — which is how
        the box front reaches records that were matched before it existed.
        """
        if "gametdb" not in self._secondary:
            return
        if self._kv_get("gametdb_version") == GAMETDB_VERSION:
            return
        if not self._await_reindex():
            return
        n = self.refresh_source("gametdb")
        self._kv_set("gametdb_version", GAMETDB_VERSION)
        log.info("gametdb: re-queued %d discs for the new record shape", n)

    def backfill_manual_files(self):
        """Fill in the page count and the PDF for manuals matched before we recorded them.

        Deliberately NOT a refresh_source(): that would re-run the Archive.org *search* for
        every retro game, and we already know each item's identifier. One metadata call per
        manual we already hold is the cheap half of the same job.
        """
        client = self._secondary.get("manuals")
        if not client or self._kv_get("manuals_files_version") == MANUALS_FILES_VERSION:
            return
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, data FROM manuals WHERE status='matched' AND data IS NOT NULL"
            ).fetchall()

        # An earlier pass counted the Archive's own __ia_thumb.jpg and so wrote "1 page"
        # onto real booklets. Re-deriving all of them takes hours (this top-up shares a
        # rate limiter with the matcher), and until then the drawer would keep showing a
        # number we KNOW is false — so strip the bad ones first, in one local pass that
        # touches no network.
        #
        # Keyed on pages==1, the bug's own signature, and NOT on the version marker: that
        # marker is only written when the whole pass completes, so a run interrupted by a
        # deploy leaves it unset. Keying on the version would also mean re-stripping the
        # good counts on every restart, and a pass this slow would then never converge.
        # A genuinely 1-page manual is not a thing; if one exists we simply recount it.
        # One pass: strip the bad counts and build the work-list from the SAME decoded
        # record, so the two can never disagree about what still needs doing. Anything left
        # with no page count is, by definition, what this backfill has to go and fetch —
        # which also makes it resumable: the pass takes hours and a deploy in the middle of
        # it must not start again from zero.
        cleared, need = 0, []
        with self._db_lock:
            for key, raw in rows:
                try:
                    rec = json.loads(raw)
                except Exception:
                    continue
                if rec.get("pages") == 1:
                    rec.pop("pages", None)
                    self._db.execute(
                        "UPDATE manuals SET data=? WHERE match_key=? AND COALESCE(manual,0)=0",
                        (json.dumps(rec), key))
                    cleared += 1
                if rec.get("identifier") and rec.get("pages") is None:
                    need.append((key, rec))
            self._db.commit()
        if cleared:
            log.info("manuals: cleared %d bogus 1-page counts; recounting properly", cleared)
        if not need:
            self._kv_set("manuals_files_version", MANUALS_FILES_VERSION)
            return
        log.info("manuals: topping up page counts for %d booklets", len(need))
        done = 0
        for key, rec in need:
            if self._stop.is_set():
                return                      # resumable: the version is only set on success
            try:
                info = client._files(rec["identifier"])
            except Exception as exc:
                log.debug("manuals: top-up failed for %s: %s", rec["identifier"], exc)
                continue
            pdf = info.get("pdf")
            rec["pages"] = info.get("pages")
            rec["pdf"] = (f"https://archive.org/download/{rec['identifier']}/"
                          f"{urllib.parse.quote(pdf)}") if pdf else None
            with self._db_lock:
                # manual=1 is a hand-pinned mapping; never overwrite one from a backfill.
                self._db.execute(
                    "UPDATE manuals SET data=? WHERE match_key=? AND COALESCE(manual,0)=0",
                    (json.dumps(rec), key))
                self._db.commit()
            done += 1
            if done % 100 == 0:
                log.info("manuals: %d/%d topped up", done, len(need))
        self._kv_set("manuals_files_version", MANUALS_FILES_VERSION)
        log.info("manuals: %d booklets now carry a page count", done)

    def backfill_manual_covers(self):
        """Pre-render each manual's front cover so the shelf's lid never loads cold.

        Deliberately NOT gated on its kv marker, unlike the other backfills: those
        converge and are done forever, but manuals keep getting matched, and each
        new one needs its cover. The per-item "done" marker is the cover file (or
        failure marker) on the PVC — warm() is a stat call on a hit — so running
        the whole pass on every boot is cheap, resumable, and self-healing. The
        version is written on completion for observability only, never to skip.
        """
        if not self.manual_cover_warm or "manuals" not in self._secondary:
            return
        if not self._await_reindex():           # platforms come from _key_meta
            return
        self._stop.wait(120)                    # let the startup peak pass first
        if self._stop.is_set():
            return
        with self._db_lock:
            rows = self._db.execute(
                "SELECT match_key, data FROM manuals WHERE status='matched' AND data IS NOT NULL"
            ).fetchall()
        todo = []
        for key, raw in rows:
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            plat = (self._key_meta.get(key) or {}).get("platform")
            # Cardboard sleeves have no lid to hold a booklet against.
            if rec.get("pdf") and plat not in CART_PLATFORMS:
                todo.append(rec["pdf"])
        warmed = 0
        for n, url in enumerate(todo, 1):
            if self._stop.is_set():
                return                          # resumable: the disk files ARE the progress
            try:
                cold = self.manual_cover_warm(url)
            except Exception as exc:
                log.debug("manual covers: warm failed for %s: %s", url, exc)
                continue
            if cold:
                warmed += 1
                if warmed % 25 == 0:
                    log.info("manual covers: %d rendered (%d/%d checked)", warmed, n, len(todo))
                self._stop.wait(2.0)            # politeness to archive.org, only on cold work
        self._kv_set("manual_covers_version", MANUAL_COVERS_VERSION)
        log.info("manual covers: pass complete — %d of %d rendered this boot", warmed, len(todo))

    def start(self):
        # Synchronously, and BEFORE anything is queued: reindex() calls request(), which
        # skips any key that already has a status. Clear the bad rows first or they'd be
        # skipped as "already resolved" and the reset would do nothing.
        self.reset_pcgw()
        for src in self._sources:
            t = threading.Thread(target=self._loop, args=(src,), name=f"enricher-{src}", daemon=True)
            self._workers[src] = t
            t.start()
        threading.Thread(target=self.backfill_gametdb, name="gametdb-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_manual_files, name="manuals-files", daemon=True).start()
        threading.Thread(target=self.backfill_manual_covers, name="manual-covers", daemon=True).start()
        threading.Thread(target=self.backfill_stores, name="stores-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_relations, name="relations-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_franchises, name="franchise-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_critic, name="critic-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_extras, name="extras-backfill", daemon=True).start()
        threading.Thread(target=self.backfill_release, name="release-backfill", daemon=True).start()
        if "gameye" in self._secondary:
            threading.Thread(target=self._value_loop, name="value-history", daemon=True).start()

    def stop(self):
        self._stop.set()
        with self._cv:
            self._cv.notify_all()
