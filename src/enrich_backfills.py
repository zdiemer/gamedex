"""The Enricher's version-stamped one-shot backfills, and the stamps that gate them.

Each backfill compares a `*_VERSION` constant with its row in the kv table and does its work
only when they differ, so bumping a constant is the whole migration. Enricher.start()
(enrich.py) launches them; this mixin only holds the bodies. They run on the Enricher itself
and read its queues, clients and store, so every method is still `enricher.backfill_*()`.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import urllib.parse
from collections import Counter

log = logging.getLogger("gamedex.enrich")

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


class EnricherBackfills:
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
