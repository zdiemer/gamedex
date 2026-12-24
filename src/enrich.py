"""Lazy, host-cached enrichment across multiple sources: IGDB (covers + metadata,
primary, supports manual override) plus any number of secondary sources — HLTB
(playtimes) and Metacritic (critic scores). Each source is on-demand + optionally
backfilled, with its own rate-limited worker, queue, and SQLite table on the PVC.

matchKeys (normalized title | platform | year) are stamped onto every served row
as `_k`; sources resolve independently and are merged at read time.

This module keeps the queues, the workers and the value-history loop. SQLite persistence
is in enrich_store.py and the version-stamped backfills in enrich_backfills.py; Enricher
inherits both, and the stamps are re-exported here.
"""

from __future__ import annotations

import json
import re
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone

from enrich_backfills import (                               # noqa: F401 (re-exported)
    CART_PLATFORMS, CRITIC_VERSION, EXTRAS_VERSION, FRANCHISE_VERSION, GAMETDB_VERSION,
    MANUAL_COVERS_VERSION, MANUALS_FILES_VERSION, MATCH_QUERY_VERSION, PCGW_VERSION,
    RELATIONS_VERSION, RELEASE_REFRESH_DAYS, RELEASE_VERSION, STORES_VERSION,
    TITLE_RULE_VERSION, EnricherBackfills,
)
from enrich_store import EnricherStore, _now               # noqa: F401 (re-exported)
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

# Defaults only: app.py reads VALUE_RESCRAPE_DAYS / RELEASE_REFRESH_DAYS from the
# environment and passes them to Enricher, so importing this module reads no config.
VALUE_RESCRAPE_DAYS = 7


class Enricher(EnricherStore, EnricherBackfills):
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
        # Set by app.py to the Hardware store (#142): the value loop re-prices linked
        # consoles and accessories after the game scrape, and the snapshot records them.
        self.hardware = None
        self.pcprice = None        # pcprice.PcPriceClient, set by app.py (#149)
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

        self._open_store(db_path)
        # The whole-library light map (get_all_light) costs ~3s to build — it JSON-parses
        # every matched record — and it was rebuilt on EVERY request, holding the DB lock that
        # long (starving the page's fast per-page get_light) and holding a connection that long
        # (starving the cover image loads). Cache it, keyed on the connection's total_changes so
        # it's instant while nothing writes; and while a backfill IS writing (total_changes
        # ticks every match), serve the last build until it's _ALL_LIGHT_TTL seconds stale
        # rather than rebuilding on every request. The parse itself runs OUTSIDE the lock.
        #
        # And once it is stale, it is still SERVED: the rebuild runs behind the request, on its
        # own thread, and the next request gets the new map. Rebuilding inline made whichever
        # request came 20s after the last one pay the whole ~3s — every time, all through a
        # backfill — and the shelf, which asks for the map on every load, paid it most: right
        # after a deploy, with the startup jobs competing for the GIL, that was a minute. Only
        # the very first build blocks, because there is nothing yet to serve.
        self._all_light_lock = threading.Lock()
        self._light_thread = None
        self._all_light_cache = None
        self._all_light_ver = -1
        self._all_light_ts = 0.0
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
        """Record today's collection value: owned physical games in `total`, and
        Gameye-valued hardware beside it in `hardware` (never added into `total`)."""
        gate = _SOURCE_GATE["gameye"]
        with self._lock:
            owned = {k: m for k, m in self._key_meta.items() if gate(m)}
        if not owned:
            return
        hw_total, hw_priced = None, None
        if self.hardware is not None:
            try:
                hw_total, hw_priced = self.hardware.valued_total()
            except Exception as exc:              # the game figure still gets recorded
                log.warning("hardware value failed: %s", exc)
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
                "INSERT OR REPLACE INTO value_history(day,total,games,priced,hardware,hw_priced)"
                " VALUES(?,?,?,?,?,?)",
                (day, round(total, 2), len(owned), priced, hw_total, hw_priced),
            )
            self._db.commit()
        log.info("value snapshot %s: $%s across %d priced games, hardware $%s", day,
                 f"{total:,.2f}", priced, f"{hw_total or 0:,.2f}")

    def value_history(self):
        with self._db_lock:
            rows = self._db.execute(
                "SELECT day,total,games,priced,hardware,hw_priced FROM value_history ORDER BY day"
            ).fetchall()
        return [{"day": d, "total": t, "games": g, "priced": p, "hardware": h, "hardwarePriced": hp}
                for d, t, g, p, h, hp in rows]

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
                    # Hardware goes after the games have drained, through the same
                    # client and limiter, so it can never hold up a game's price.
                    if self.hardware is not None and "gameye" in self._secondary:
                        self.hardware.refresh_prices(self._secondary["gameye"], stop=self._stop)
                    # PC parts' eBay sold medians (#149): a separate keyless service, so
                    # it doesn't need Gameye, but rides the same weekly schedule.
                    if self.hardware is not None and self.pcprice is not None:
                        self.hardware.refresh_market(self.pcprice, stop=self._stop)
                    self._kv_set("gameye_scraped", datetime.now(timezone.utc).date().isoformat())
                self.snapshot_value()
            except Exception as exc:
                log.warning("value snapshot failed: %s", exc)
            if self._stop.wait(24 * 3600):
                return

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

    # -- saving results (and releasing the keys parked on them) ------------
    def _save_igdb(self, key, enrichment, score, manual=False):
        try:
            self._write_igdb(key, enrichment, score, manual)
        finally:
            # After the commit, outside the DB lock: a source parked on this key can run now.
            self._unpark(key)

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

    @property
    def normalize(self):
        return self._validator.normalize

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
        """The whole-library light map, stale-while-revalidate (see __init__)."""
        cache = self._all_light_cache
        if cache is None:
            # Full-map readers share the first build, even on concurrent misses.
            with self._all_light_lock:
                if self._all_light_cache is None:
                    self._build_all_light()
                return self._all_light_cache
        if self._light_stale() and self._all_light_lock.acquire(blocking=False):
            self._light_thread = threading.Thread(
                target=self._refresh_all_light, name="enrich-light-map", daemon=True)
            self._light_thread.start()
        return cache

    def _light_stale(self):
        with self._db_lock:
            ver = self._db.total_changes
        return (ver != self._all_light_ver
                and time.monotonic() - self._all_light_ts >= _ALL_LIGHT_TTL)

    def _refresh_all_light(self):
        """The background rebuild. Holds _all_light_lock (taken by the caller) throughout, so
        there is only ever one; a failure keeps the previous map and waits out a TTL before
        trying again, rather than retrying on every request."""
        try:
            self._build_all_light()
        except Exception:
            log.exception("enrich: rebuilding the light map failed; serving the previous one")
            self._all_light_ts = time.monotonic()
        finally:
            self._all_light_lock.release()

    def _build_all_light(self):
        now = time.monotonic()
        with self._db_lock:
            ver = self._db.total_changes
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
