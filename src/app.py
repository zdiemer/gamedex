"""FastAPI app: serves the normalized games data + the static browse UI, plus
lazy IGDB enrichment.

    GET  /api/data                 -> {meta, sheets:{games, completed, onOrder}} (gzipped)
    GET  /api/health               -> {status} (200 once first Dropbox load succeeds)
    POST /api/enrichment           -> {items, pending, stats} for a batch of matchKeys
    GET  /api/enrichment/detail    -> full IGDB detail for one matchKey
    GET  /api/enrichment/stats     -> enrichment progress
    GET  /api/enrichment/health    -> per-scraper health (scraper_health.py)
    GET  /api/catalogue?g=<gen>    -> every IGDB game worth ranking (see catalogue.py)
    GET  /                         -> static/index.html (+ /app.js, /style.css)

Enrichment is on-demand and host-cached (see enrich.py); it's disabled unless
IGDB credentials are configured.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import time
import threading
import zlib
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from component_catalog import catalogue_script
from pydantic import BaseModel

import accounts as accounts_mod
import assetcache as assetcache_mod
from dailygames import popular_daily_pool
import dexle as dexle_mod
import edits as edits_mod
import hilo as hilo_mod
import itad as itad_mod
import libraries as libraries_mod
import mailer as mailer_mod
import manualcover as manualcover_mod
import picross as picross_mod
import platformdb as platformdb_mod
import platform_sync as platform_sync_mod
import prefs as prefs_mod
import epic_user as epic_user_mod
import gog_user as gog_user_mod
import itch_user as itch_user_mod
import nintendo_user as nintendo_user_mod
import psn_user as psn_user_mod
import romm
import steam_user as steam_user_mod
import xbox_user as xbox_user_mod
import gamerankings as gr_mod
import og as og_mod
import screenscraper as screenscraper_mod
import shelf as shelf_mod
import translations as translations_mod
from throttle import Throttle

from arcadedb import ArcadeDbClient
from catalogue import Catalogue
from enrich import Enricher
from fallback import FallbackClient
from gameye import GameEyeClient
from gametdb import GameTdb
from pcgamingwiki import PcGamingWiki
from wikidata import Wikidata
from hltb import HltbClient
from ntfy import Ntfy
from manuals import ManualClient
from game_meta import GameMetaService
from igdb import IgdbClient
from metacritic import MetacriticClient
from poller import DataStore
from performance import PerformanceMiddleware
import recommend
from cooptimus import CooptimusClient
from guides import GuideClient
from khinsider import KhinsiderClient
from speedrun import SpeedrunClient
from steamx import SteamExtraClient
from thumby import ThumbyClient
from vgchartz import VgChartzClient
from vndb import VndbClient

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

DROPBOX_URL = os.environ.get("DROPBOX_XLSX_URL", "")
XLSX_FILENAME = os.environ.get("DROPBOX_XLSX_FILENAME", "Games Master List - Final.xlsx")
REFRESH_INTERVAL = int(os.environ.get("REFRESH_INTERVAL_SECONDS", "600"))
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

IGDB_CLIENT_ID = os.environ.get("IGDB_CLIENT_ID", "")
IGDB_CLIENT_SECRET = os.environ.get("IGDB_CLIENT_SECRET", "")
ENRICH_DB = os.environ.get("ENRICH_DB", "/data/enrichment.sqlite")
ENRICH_BACKFILL = os.environ.get("ENRICH_BACKFILL", "false").lower() in ("1", "true", "yes")
CATALOGUE_DB = os.environ.get("CATALOGUE_DB", "/data/catalogue.sqlite")
_on = lambda name, default="true": os.environ.get(name, default).lower() in ("1", "true", "yes")

# Probe every enrichment scraper and publish failures to ntfy (scraper_health.py).
# Runs without NTFY_URL too: the status still shows at /api/enrichment/health.
SCRAPER_HEALTH_ENABLED = _on("SCRAPER_HEALTH_ENABLED")
SCRAPER_PROBE_INTERVAL = int(os.environ.get("SCRAPER_PROBE_INTERVAL", "21600"))

# Translation Watch — see translations.py. Off by default: it is a new outbound crawl
# against two volunteer-run community sites, which should be a decision rather than a
# surprise on the next deploy. TRANSLATION_MATCH_BUDGET is the important knob — the IGDB
# rate limiter is shared with the enrichment workers and the catalogue crawl.
TRANSLATIONS_DB = os.environ.get("TRANSLATIONS_DB", "/data/translations.sqlite")
TRANSLATION_POLL_INTERVAL = int(os.environ.get("TRANSLATION_POLL_INTERVAL", "21600"))
TRANSLATION_SOURCES = os.environ.get("TRANSLATION_SOURCES", "rhdi,plaza")
TRANSLATION_DETAIL_BUDGET = int(os.environ.get("TRANSLATION_DETAIL_BUDGET", "400"))
TRANSLATION_MATCH_BUDGET = int(os.environ.get("TRANSLATION_MATCH_BUDGET", "60"))

# Accounts. The owner (admin) is seeded once from the environment (first boot
# only); everything after is the in-app change-password screen. COOKIE_SECURE is
# on by default (prod is HTTPS via Traefik) but can be flipped off for a plain-http
# local port-forward.
#
# Sign-ups need BOTH SIGNUP_ENABLED and a configured mailer (mailer.py): an account
# that can't receive its verification link can't be used, and one that can't get a
# reset link can't be recovered, so the flag alone never opens the door.
ACCOUNTS_DB = os.environ.get("ACCOUNTS_DB", "/data/accounts.sqlite")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "zachd")
ADMIN_INITIAL_PASSWORD = os.environ.get("ADMIN_INITIAL_PASSWORD", "")
SESSION_COOKIE = "gamedex_session"
SESSION_TTL_DAYS = 30
COOKIE_SECURE = _on("COOKIE_SECURE", "true")
SIGNUP_ENABLED = _on("SIGNUP_ENABLED", "false")
USERS_DIR = Path(os.environ.get("USERS_DIR", "/data/users"))
USER_LIBRARY_MAX_ROWS = int(os.environ.get("USER_LIBRARY_MAX_ROWS", "10000"))
MAILER = mailer_mod.Mailer.from_env()

# Enricher is optional — only when IGDB creds are present. HLTB (playtimes) and
# Metacritic (critic scores) are secondary sources, on unless disabled.
_igdb = IgdbClient(IGDB_CLIENT_ID, IGDB_CLIENT_SECRET)
_secondary = {}
if _on("HLTB_ENABLED"):
    _secondary["hltb"] = HltbClient()
if _on("METACRITIC_ENABLED"):
    _secondary["metacritic"] = MetacriticClient()
if _on("GAMEEYE_ENABLED"):
    _secondary["gameye"] = GameEyeClient()
# Gated sources (see _SOURCE_GATE in enrich.py): each is only asked about the
# games it can actually speak to.
if _on("ARCADEDB_ENABLED"):
    _secondary["arcadedb"] = ArcadeDbClient()      # MAME romset -> cabinet art
if _on("VNDB_ENABLED"):
    _secondary["vndb"] = VndbClient()              # visual novels / adventure
if _on("THUMBY_ENABLED"):
    _secondary["thumby"] = ThumbyClient()          # Thumby / Thumby Color
if _on("VGCHARTZ_ENABLED"):
    _secondary["vgchartz"] = VgChartzClient()      # sales figures
if _on("STEAMX_ENABLED"):
    # Keyed on the Steam appid IGDB gives us — an exact lookup, no fuzzy match.
    _secondary["steamx"] = SteamExtraClient()      # Deck + ProtonDB + SteamSpy + achievements
if _on("SPEEDRUN_ENABLED"):
    _secondary["speedrun"] = SpeedrunClient()      # world-record times
if _on("GUIDES_ENABLED"):
    _secondary["guides"] = GuideClient()           # StrategyWiki walkthroughs
if _on("COOPTIMUS_ENABLED"):
    # IGDB says "co-operative"; Co-Optimus says how many, on one sofa or online.
    _secondary["cooptimus"] = CooptimusClient()
if _on("MANUALS_ENABLED"):
    # The instruction booklet. The one thing that was in the box that nobody keeps and no
    # games API carries — the Internet Archive has ~7,500 of them scanned.
    _secondary["manuals"] = ManualClient()
if _on("GAMETDB_ENABLED"):
    # The printed face of the disc, which is its own artwork and nothing else has it.
    _secondary["gametdb"] = GameTdb(os.environ.get("GAMETDB_DIR", "/data/gametdb"))
if _on("PCGW_ENABLED"):
    # Will it actually run properly: ultrawide, 4K, HDR, ray tracing, D3D/Vulkan, 64-bit,
    # controller support. Joined on the Steam appid, so the match cannot be wrong — and the
    # whole dataset arrives in ~100 bulk calls, not one per game.
    _secondary["pcgw"] = PcGamingWiki(os.environ.get("PCGW_DIR", "/data/pcgamingwiki"))
if _on("WIKIDATA_ENABLED"):
    # The bridge: a MobyGames id, a Wikipedia article, the composer, the director. Joined on
    # the IGDB slug — also exact, also bulk, also free.
    _secondary["wikidata"] = Wikidata(os.environ.get("WIKIDATA_DIR", "/data/wikidata"))
if _on("KHINSIDER_ENABLED"):
    # The actual music: the game's soundtrack album, its tracklist, and — via the lazy
    # /api/khinsider/audio resolver — streamable mp3s the drawer plays.
    _secondary["khinsider"] = KhinsiderClient()
# Fallback metadata (IGN → Steam) for games IGDB doesn't match. GameSpot is
# off by default — its API is Cloudflare-blocked (see fallback.py).
_fallback = (
    FallbackClient(os.environ.get("GAMESPOT_API_KEY", ""), _on("GAMESPOT_ENABLED", "false"))
    if _on("FALLBACK_ENABLED") else None
)
enricher = (
    Enricher(_igdb, ENRICH_DB, backfill=ENRICH_BACKFILL, secondary=_secondary, fallback=_fallback)
    if _igdb.configured else None
)

# Per-game light meta (cover/trailer/date/platforms + completion time) by IGDB id, shared by
# the Wishlist and Recommend tabs — both list catalogue games that aren't in your library and
# need the same lookup (see game_meta.py). The HLTB fallback is optional.
_game_meta = GameMetaService(_igdb, _secondary.get("hltb"))

# The whole IGDB games table, mirrored on the PVC (see catalogue.py). Independent of the
# enricher: it asks "what games are there?", not "what is this row?". Off by default —
# it is 370k rows and ~800 requests a week against somebody else's rate limit, so it
# should be a decision rather than a surprise.
catalogue = (
    Catalogue(_igdb, CATALOGUE_DB) if _igdb.configured and _on("CATALOGUE_ENABLED", "false") else None
)

# Writes from the web (see edits.py): quick-log field edits and games added from
# IGDB search, staged on the PVC and overlaid onto the sheet on the way out. The
# workbook stays the source of truth; nothing here writes to Dropbox.
EDITS_DB = os.environ.get("EDITS_DB", "/data/edits.sqlite")
EDITS = edits_mod.Edits(EDITS_DB)


def _on_data_update(parsed):
    """Fresh workbook -> overlay the staged writes -> let the enricher index it.

    The order is load-bearing. The overlay runs FIRST so that reindex sees the
    final dataset: it stamps `_k` on the rows added from the web (which is what
    joins them to every provider) and copies cells the staged edits may have
    changed — `owned`, `format`, `condition`, `notes` — into the key meta the
    per-source gates read. Running it afterwards would leave an added game
    invisible to the enricher until the sheet itself caught up.
    """
    try:
        stats = EDITS.apply(parsed)
        if any(stats.values()):
            logging.getLogger("gamedex.edits").info(
                "overlay: %(added)d added, %(applied)d applied, %(retired)d retired,"
                " %(conflicts)d conflicted", stats)
    except Exception as exc:                   # a bad overlay must not cost us the sheet
        logging.getLogger("gamedex.edits").warning("overlay failed: %s", exc)
    if enricher:
        enricher.reindex(parsed)
        # A game added from the web gets the same fan-out a sheet row gets. Behind
        # the on-screen work (front=False) — it's a backfill, not a page load.
        enricher.request(EDITS.added_keys(), front=False)


store = DataStore(
    DROPBOX_URL, XLSX_FILENAME, REFRESH_INTERVAL,
    on_update=_on_data_update,
)

# Personal platform accounts (see platformdb.py / platform_sync.py): the admin
# links their Steam account in-app and a background thread mirrors the library,
# hours, achievements, screenshots, wishlist and reviews onto the PVC. The
# credentials live in the DB, not the environment — later providers (PSN)
# rotate tokens at runtime, which env secrets can't do.
PLATFORMS_DB = os.environ.get("PLATFORMS_DB", "/data/platforms.sqlite")
SHOTS_DIR = Path(os.environ.get("PLATFORM_SHOTS_DIR", "/data/platshots"))
PLATDB = platformdb_mod.PlatformDB(PLATFORMS_DB)
# IsThereAnyDeal (see itad.py): wishlist prices + all-time lows. Service-wide
# API key, like IGDB/GameSpot — off unless ITAD_API_KEY is set.
_itad = itad_mod.ItadClient(os.environ.get("ITAD_API_KEY", ""),
                            country=os.environ.get("ITAD_COUNTRY", "US"),
                            client_id=os.environ.get("ITAD_CLIENT_ID", ""))
PSYNC = platform_sync_mod.PlatformSync(
    PLATDB,
    providers={"steam": steam_user_mod.SteamUserClient(),
               "gog": gog_user_mod.GogUserClient(),
               "epic": epic_user_mod.EpicUserClient(),
               "itch": itch_user_mod.ItchUserClient(),
               "psn": psn_user_mod.PsnUserClient(),
               "xbox": xbox_user_mod.XboxUserClient(),
               "nintendo": nintendo_user_mod.NintendoUserClient()},
    enricher=enricher, catalogue=catalogue, store=store, shots_dir=SHOTS_DIR,
    interval=int(os.environ.get("PLATFORM_SYNC_INTERVAL", "21600")),
    ach_backfill=int(os.environ.get("ACH_BACKFILL_PER_SYNC", "150")),
    itad=(_itad if _itad.configured else None),
    itad_interval=int(os.environ.get("ITAD_REFRESH_INTERVAL", "3600")),
)
if enricher:
    # The appid of the copy I actually own beats IGDB's external_games guess —
    # this is what fixes the Fallout: New Vegas launch link and steamx lookups.
    enricher.appid_override = PLATDB.steam_appid_for_key


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.start()
    # Seed the one admin account on first boot only (bootstrap is a no-op once a
    # user exists). With no initial password the account never gets created, so
    # login can't succeed and every write stays closed — fails shut, like NAS_TOKEN.
    _purge_accounts()
    if ADMIN_INITIAL_PASSWORD:
        if ACCOUNTS.bootstrap(ADMIN_USERNAME, ADMIN_INITIAL_PASSWORD):
            logging.getLogger("gamedex").info("accounts: seeded admin %r", ADMIN_USERNAME)
    else:
        logging.getLogger("gamedex").warning(
            "accounts: ADMIN_INITIAL_PASSWORD unset; no admin seeded (login disabled)")
    # After the startup peak (xlsx parse + enrichment backfills), not during it.
    SHELF.warm(delay=90)
    # And the ScreenScraper boxes behind that again — it's a long, rate-limited crawl
    # against a daily quota, and nothing on the shelf is waiting for it.
    SHELF.warm_screenscraper(delay=300)
    # …and the cartridges and discs behind THAT. Two crawls, one rate limiter (it is the
    # client's, and it is thread-safe), so the pair still spends the quota politely.
    SHELF.warm_media(delay=420)
    if enricher:
        enricher.start()
        logging.getLogger("gamedex").info("IGDB enrichment enabled (backfill=%s)", ENRICH_BACKFILL)
        if SCRAPER_HEALTH_ENABLED:
            enricher.health.notifier = Ntfy()
            enricher.health.interval = SCRAPER_PROBE_INTERVAL
            enricher.health.start()
            logging.getLogger("gamedex").info(
                "scraper health checks enabled (every %ds, ntfy=%s)",
                SCRAPER_PROBE_INTERVAL, enricher.health.notifier.configured)
    if catalogue:
        catalogue.start()
        logging.getLogger("gamedex").info(
            "IGDB catalogue enabled (generation=%d)", catalogue.generation)
    if translations:
        translations.start()
        logging.getLogger("gamedex").info(
            "Translation Watch enabled (sources=%s, seeded=%s)",
            TRANSLATION_SOURCES, translations.seeded)
    PSYNC.start()
    # Open every account's library in the background, so their games keep enriching
    # while they're away, then sweep expired sessions and unverified sign-ups daily.
    threading.Thread(target=_accounts_housekeeping, name="accounts", daemon=True).start()
    logging.getLogger("gamedex").info(
        "accounts: sign-ups %s (flag=%s, mail=%s)", "OPEN" if signup_open() else "closed",
        SIGNUP_ENABLED, MAILER.configured)
    yield
    store.stop()
    if enricher:
        enricher.stop()
    if catalogue:
        catalogue.stop()
    if translations:
        translations.stop()
    PSYNC.stop()


def _purge_accounts():
    """Expired sessions and tokens, and sign-ups that never confirmed. A removed account's
    library folder goes with it."""
    for uid in ACCOUNTS.purge_expired():
        LIBS.delete(uid)
        logging.getLogger("gamedex.accounts").info("accounts: removed unverified account %s", uid)


_housekeeping_stop = threading.Event()


def _accounts_housekeeping():
    try:
        LIBS.warm(ACCOUNTS.user_ids())
    except Exception:
        logging.getLogger("gamedex.accounts").exception("accounts: library warm failed")
    while not _housekeeping_stop.wait(6 * 3600):
        try:
            _purge_accounts()
        except Exception:
            logging.getLogger("gamedex.accounts").exception("accounts: purge failed")


app = FastAPI(title="Ludaria", lifespan=lifespan)

# RomM: an exact (igdb_id, platform) -> rom id map, refreshed in the background.
# Only the mapping is ever served; the credentials stay here.
ROMM = romm.RommClient(
    base_url=os.getenv("ROMM_URL", ""),
    public_url=os.getenv("ROMM_PUBLIC_URL", ""),
    username=os.getenv("ROMM_USERNAME", ""),
    password=os.getenv("ROMM_PASSWORD", ""),
)
if ROMM.enabled:
    ROMM.start()


# Saved views + custom challenges, so they follow you between browsers. This is the
# OWNER's prefs file; every other account has its own (libraries.py).
PREFS = prefs_mod.Prefs(os.environ.get("PREFS_DB", "/data/prefs.sqlite"))

# Accounts + sessions + one-time tokens (see accounts.py). The owner is bootstrapped
# in lifespan; everyone else signs up.
ACCOUNTS = accounts_mod.Accounts(ACCOUNTS_DB)

_owner_cache: dict = {"id": None}


def _owner_id() -> int | None:
    """The owner's user id. Fixed once the owner exists, so it is read once."""
    if _owner_cache["id"] is None:
        _owner_cache["id"] = ACCOUNTS.owner_id()
    return _owner_cache["id"]


# Whose games a request sees (see libraries.py). The owner's library is the original
# workbook + overlay; every other account gets its own folder under USERS_DIR.
LIBS = libraries_mod.Libraries(
    USERS_DIR,
    libraries_mod.OwnerLibrary(store, EDITS, PREFS, enricher),
    _owner_id, enricher=enricher, max_rows=USER_LIBRARY_MAX_ROWS)

# Refusals for the endpoints a stranger can hammer (see throttle.py). Login is limited
# per client AND per account name, so neither a spray across accounts nor a focused
# guess at one gets far. Sign-ups also have a global ceiling, the last line if the
# client address can be forged.
_LOGIN_IP = Throttle(30, 15 * 60)
_LOGIN_ID = Throttle(10, 15 * 60)
_SIGNUP_IP = Throttle(5, 60 * 60)
_SIGNUP_ALL = Throttle(60, 60 * 60)
_MAIL_IP = Throttle(6, 60 * 60)
_MAIL_TO = Throttle(3, 60 * 60)
_SEARCH_USER = Throttle(40, 60)
_IMPORT_USER = Throttle(12, 60 * 60)
_RESEND_COOLDOWN = 60


def _client_ip(request: Request) -> str:
    """Best guess at the caller. Cloudflare's header first (the tunnel), then the hop
    Traefik appended to X-Forwarded-For. Both arrive via a proxy we run, but either can
    be forged on a path that skips it, which is why every limit has a second key."""
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else "?"


def _throttled(*checks) -> JSONResponse | None:
    """Run (Throttle, key) pairs; a 429 with Retry-After for the first that refuses."""
    for limiter, key in checks:
        wait = limiter.hit(key)
        if wait:
            return JSONResponse({"error": "too many attempts, try again later"},
                                status_code=429,
                                headers={"Retry-After": str(int(wait) + 1)})
    return None


def signup_open() -> bool:
    return SIGNUP_ENABLED and MAILER.configured


# ---------- auth ----------
def current_user(request: Request) -> dict | None:
    """Soft gate: the logged-in user, or None for the public. Never raises — a
    read handler uses it to decide whether to return real data or an empty shell."""
    return ACCOUNTS.resolve_session(request.cookies.get(SESSION_COOKIE))


def require_user(user: dict | None = Depends(current_user)) -> dict:
    """Hard gate for anything that touches the caller's OWN library: any signed-in,
    verified account."""
    if user is None:
        raise HTTPException(status_code=401, detail="authentication required")
    if not user["verified"]:
        raise HTTPException(status_code=403, detail="confirm your email first")
    return user


def require_admin(user: dict | None = Depends(current_user)) -> dict:
    """Hard gate for writes that change the site for everyone (a shared enrichment
    mapping, the shelf's box art, the Dropbox refresh) and the owner's private
    infrastructure (NAS, RomM, linked platform accounts)."""
    if user is None:
        raise HTTPException(status_code=401, detail="authentication required")
    if user["role"] != accounts_mod.ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="admin only")
    return user


def is_owner(user: dict | None) -> bool:
    """The owner's private reads (NAS paths, RomM links, platform history) are theirs
    alone. Before sign-ups, 'signed in' meant this; now it has to be asked."""
    return bool(user) and user["user_id"] == _owner_id()


def library_for(user: dict | None = Depends(current_user)):
    """Reads: your own library when signed in, the owner's showcase when not."""
    return LIBS.for_user(user)


def my_library(user: dict = Depends(require_user)):
    """Writes: always the caller's own library."""
    return LIBS.for_user(user)


def _set_session(response: Response, user_id: int) -> None:
    # Always a fresh token — no pre-auth token is ever elevated (fixation).
    token = ACCOUNTS.create_session(user_id, ttl_days=SESSION_TTL_DAYS)
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL_DAYS * 86400,
                        httponly=True, secure=COOKIE_SECURE, samesite="lax", path="/")


def _err(message: str, status: int = 400, **extra) -> JSONResponse:
    return JSONResponse({"error": message, **extra}, status_code=status)


class Login(BaseModel):
    username: str                 # a username or an email address
    password: str


@app.post("/api/login")
def api_login(body: Login, request: Request, response: Response):
    ident = (body.username or "").strip().lower()
    stop = _throttled((_LOGIN_IP, _client_ip(request)), (_LOGIN_ID, ident))
    if stop:
        return stop
    uid = ACCOUNTS.verify_password(body.username, body.password)
    if uid is None:
        return _err("invalid credentials", 401)
    user = ACCOUNTS.get_user(uid)
    if not user["verified"]:
        # The right password, so saying why is no leak. The client offers a resend.
        return _err("confirm your email first", 403, code="unverified")
    _LOGIN_ID.reset(ident)
    _set_session(response, uid)
    return {"authenticated": True, "username": user["username"]}


@app.post("/api/logout")
def api_logout(request: Request, response: Response):
    tok = request.cookies.get(SESSION_COOKIE)
    if tok:
        ACCOUNTS.revoke_session(tok)        # kill it server-side, not just the cookie
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def api_me(user: dict | None = Depends(current_user)):
    base = {"signupOpen": signup_open(), "mailEnabled": MAILER.configured}
    if user is None:
        return {"authenticated": False, "username": None, **base}
    lib = LIBS.for_user(user)
    return {"authenticated": True, "username": user["username"], "email": user["email"],
            "role": user["role"], "admin": user["role"] == accounts_mod.ROLE_ADMIN,
            "owner": is_owner(user), "verified": user["verified"],
            "library": lib.snapshot()["meta"]["library"]["kind"], **base}


# ---------- sign-up, verification, recovery ----------
class Signup(BaseModel):
    username: str
    email: str
    password: str


def _send_verification(uid: int) -> None:
    user = ACCOUNTS.get_user(uid)
    token = ACCOUNTS.issue_token(uid, accounts_mod.TOKEN_VERIFY)
    MAILER.send_verification(user["email"], user["username"], token)


@app.post("/api/signup")
def api_signup(body: Signup, request: Request):
    if not signup_open():
        return _err("sign-ups aren't open yet", 403, code="closed")
    stop = _throttled((_SIGNUP_IP, _client_ip(request)), (_SIGNUP_ALL, "*"))
    if stop:
        return stop
    try:
        uid = ACCOUNTS.create_user(body.username, body.email, body.password)
    except accounts_mod.AccountError as exc:
        return _err(str(exc))
    try:
        _send_verification(uid)
    except mailer_mod.MailError:
        # Roll back rather than leave an account nobody can verify, holding the name
        # and the address so the retry fails as "taken" (Talaria learnt this one).
        ACCOUNTS.delete_user(uid)
        return _err("couldn't send the confirmation email, please try again shortly", 503)
    return {"ok": True, "email": accounts_mod.normalize_email(body.email)}


class TokenBody(BaseModel):
    token: str


@app.post("/api/verify")
def api_verify(body: TokenBody, response: Response):
    hit = ACCOUNTS.consume_token(body.token, accounts_mod.TOKEN_VERIFY)
    if hit is None:
        return _err("that link has expired or was already used", 400, code="bad_token")
    uid, _ = hit
    ACCOUNTS.mark_verified(uid)
    _set_session(response, uid)            # following the link signs you in
    return {"ok": True, "username": ACCOUNTS.get_user(uid)["username"]}


@app.post("/api/verify/resend")
def api_verify_resend(body: Login, request: Request):
    """A fresh confirmation link. Takes the password, so this can't be used to point
    mail at an address you don't control."""
    if not MAILER.configured:
        return _err("email isn't set up yet", 503)
    ident = (body.username or "").strip().lower()
    stop = _throttled((_LOGIN_IP, _client_ip(request)), (_LOGIN_ID, ident))
    if stop:
        return stop
    uid = ACCOUNTS.verify_password(body.username, body.password)
    if uid is None:
        return _err("invalid credentials", 401)
    user = ACCOUNTS.get_user(uid)
    if user["verified"]:
        return {"ok": True, "verified": True}
    last = ACCOUNTS.last_token_at(uid, accounts_mod.TOKEN_VERIFY)
    if last and (time.time() - last.timestamp()) < _RESEND_COOLDOWN:
        return _err("a link was just sent, check your inbox", 429)
    try:
        _send_verification(uid)
    except mailer_mod.MailError:
        return _err("couldn't send the email, please try again shortly", 503)
    return {"ok": True}


class Forgot(BaseModel):
    email: str


@app.post("/api/password/forgot")
def api_password_forgot(body: Forgot, request: Request):
    """Mail a reset link. Answers the same whether or not the address has an account."""
    if not MAILER.configured:
        return _err("email isn't set up yet, so passwords can't be reset", 503)
    email = accounts_mod.normalize_email(body.email)
    stop = _throttled((_MAIL_IP, _client_ip(request)), (_MAIL_TO, email))
    if stop:
        return stop
    user = ACCOUNTS.find_by_email(email)
    if user:
        last = ACCOUNTS.last_token_at(user["user_id"], accounts_mod.TOKEN_RESET)
        if not last or (time.time() - last.timestamp()) >= _RESEND_COOLDOWN:
            token = ACCOUNTS.issue_token(user["user_id"], accounts_mod.TOKEN_RESET)
            try:
                MAILER.send_reset(user["email"], user["username"], token)
            except mailer_mod.MailError:
                # Same answer either way: a failure here must not confirm the account.
                pass
    return {"ok": True}


class Reset(BaseModel):
    token: str
    password: str


@app.post("/api/password/reset")
def api_password_reset(body: Reset, response: Response):
    try:
        accounts_mod.check_password(body.password)
    except accounts_mod.AccountError as exc:
        return _err(str(exc))
    hit = ACCOUNTS.consume_token(body.token, accounts_mod.TOKEN_RESET)
    if hit is None:
        return _err("that link has expired or was already used", 400, code="bad_token")
    uid, _ = hit
    ACCOUNTS.set_password(uid, body.password)
    ACCOUNTS.mark_verified(uid)            # they just proved they hold the inbox
    ACCOUNTS.revoke_user_sessions(uid)     # whoever else was signed in, isn't
    _set_session(response, uid)
    return {"ok": True, "username": ACCOUNTS.get_user(uid)["username"]}


class PwChange(BaseModel):
    current_password: str
    new_password: str


@app.post("/api/account/password")
def api_change_password(body: PwChange, request: Request,
                        user: dict = Depends(require_user)):
    if ACCOUNTS.verify_password(user["username"], body.current_password) is None:
        raise HTTPException(status_code=403, detail="current password is wrong")
    try:
        ACCOUNTS.set_password(user["user_id"], body.new_password)
    except accounts_mod.AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Keep this session, drop every other — a password change locks out other devices.
    ACCOUNTS.revoke_user_sessions(user["user_id"], keep=request.cookies.get(SESSION_COOKIE))
    return {"ok": True}


class EmailChange(BaseModel):
    password: str
    email: str


@app.post("/api/account/email")
def api_change_email(body: EmailChange, request: Request, user: dict = Depends(require_user)):
    """Send a confirmation link to the NEW address; the old one stays until it's used."""
    if not MAILER.configured:
        return _err("email isn't set up yet", 503)
    stop = _throttled((_MAIL_IP, _client_ip(request)), (_MAIL_TO, f"u{user['user_id']}"))
    if stop:
        return stop
    if ACCOUNTS.verify_password(user["username"], body.password) is None:
        return _err("your password is wrong", 403)
    email = accounts_mod.normalize_email(body.email)
    try:
        accounts_mod.check_email(email)
    except accounts_mod.AccountError as exc:
        return _err(str(exc))
    other = ACCOUNTS.find_by_email(email)
    if other and other["user_id"] != user["user_id"]:
        return _err("an account with that email already exists")
    token = ACCOUNTS.issue_token(user["user_id"], accounts_mod.TOKEN_EMAIL, {"email": email})
    try:
        MAILER.send_email_change(email, user["username"], token)
    except mailer_mod.MailError:
        return _err("couldn't send the email, please try again shortly", 503)
    return {"ok": True, "email": email}


@app.post("/api/account/email/confirm")
def api_confirm_email(body: TokenBody):
    hit = ACCOUNTS.consume_token(body.token, accounts_mod.TOKEN_EMAIL)
    if hit is None or not (hit[1] or {}).get("email"):
        return _err("that link has expired or was already used", 400, code="bad_token")
    uid, payload = hit
    try:
        ACCOUNTS.set_email(uid, payload["email"])
    except accounts_mod.AccountError as exc:
        return _err(str(exc))
    return {"ok": True, "email": payload["email"]}


class DeleteAccount(BaseModel):
    password: str


@app.post("/api/account/delete")
def api_delete_account(body: DeleteAccount, response: Response,
                       user: dict = Depends(require_user)):
    """Delete the account and its whole library. Enrichment it caused stays: that cache
    is about games, not people."""
    if is_owner(user):
        return _err("the owner account can't be deleted from the web")
    if ACCOUNTS.verify_password(user["username"], body.password) is None:
        return _err("your password is wrong", 403)
    LIBS.delete(user["user_id"])
    ACCOUNTS.delete_user(user["user_id"])
    _invalidate_library_caches(f"u{user['user_id']}")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@app.get("/api/account/export")
def api_account_export(user: dict = Depends(require_user), lib=Depends(my_library)):
    """Everything this account holds, as one JSON download."""
    if lib.is_owner:
        body = {"addedRows": lib.edits.added_rows(), "pending": lib.edits.pending(),
                "prefs": lib.prefs.get_all()}
    else:
        body = lib.export()
    body["account"] = {k: user[k] for k in ("username", "email", "created_at")}
    return JSONResponse(body, headers={
        "Content-Disposition": f'attachment; filename="ludaria-{user["username"]}.json"',
        "Cache-Control": "private, no-store"})


# ---------- importing a library ----------
@app.post("/api/library/workbook")
async def api_library_workbook(request: Request, user: dict = Depends(require_user)):
    """Replace your library's base with a workbook in the owner's column layout. The raw
    .xlsx bytes are the body. Games you added from the web stay on top of it."""
    lib = LIBS.for_user(user)
    if lib.is_owner:
        return _err("the owner's library is the Dropbox workbook")
    stop = _throttled((_IMPORT_USER, user["user_id"]))
    if stop:
        return stop
    raw = await request.body()
    try:
        out = await run_in_threadpool(lib.import_workbook, raw)
    except libraries_mod.LibraryError as exc:
        return _err(str(exc))
    _invalidate_library_caches(lib.key)
    return {"ok": True, **out}


@app.delete("/api/library/workbook")
def api_library_workbook_delete(lib=Depends(my_library)):
    if lib.is_owner:
        return _err("the owner's library is the Dropbox workbook")
    removed = lib.remove_workbook()
    _invalidate_library_caches(lib.key)
    return {"ok": True, "removed": removed}


@app.post("/api/library/csv")
async def api_library_csv(request: Request, user: dict = Depends(require_user)):
    """Add games from a CSV (the raw text is the body). Title and Platform are required;
    see libraries.csv_rows for every column it understands."""
    lib = LIBS.for_user(user)
    if lib.is_owner:
        return _err("add to the owner's library through the workbook")
    stop = _throttled((_IMPORT_USER, user["user_id"]))
    if stop:
        return stop
    raw = await request.body()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        out = await run_in_threadpool(lib.import_csv, text)
    except libraries_mod.LibraryError as exc:
        return _err(str(exc))
    _invalidate_library_caches(lib.key)
    return {"ok": True, **out}


@app.get("/api/prefs")
def api_prefs_get(user: dict | None = Depends(current_user)):
    # Prefs (saved views, challenges, streaks) belong to the signed-in account. The
    # public gets nothing, so an anonymous browser keeps its local-only copy.
    # revs: each key's revision, for clients that write back with If-Match (extras.js).
    if not user or not user["verified"]:
        return {"prefs": {}, "revs": {}}
    prefs, revs = LIBS.for_user(user).prefs.get_all_with_revs()
    return {"prefs": prefs, "revs": revs}


@app.get("/api/prefs/{key}")
def api_pref_get(key: str, lib=Depends(my_library)):
    """One pref with its revision, for clients that sync an object and need to know which
    copy they last saw (events.js). Cheaper than /api/prefs, which ships every key."""
    try:
        value, rev = lib.prefs.get(key)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"value": value, "rev": rev}


@app.put("/api/prefs/{key}")
async def api_prefs_put(key: str, request: Request, user: dict = Depends(require_user)):
    # If-Match carries the rev the client last synced. Absent, the write is unconditional
    # (the array-shaped prefs in extras.js); present and stale, it is refused with 409 and
    # the server's current copy, which the client merges and sends again.
    prefs = LIBS.for_user(user).prefs
    expected = None
    tag = (request.headers.get("if-match") or "").strip()
    if tag:
        try:
            expected = int(tag.removeprefix("W/").strip('"'))
        except ValueError:
            return JSONResponse({"error": "If-Match must be a pref revision"}, status_code=400)
    try:
        value = await request.json()
    except Exception:
        return JSONResponse({"error": "body must be JSON"}, status_code=400)
    try:
        rev = prefs.put(key, value, expected_rev=expected)
    except prefs_mod.PrefConflict as c:
        return JSONResponse({"error": "conflict", "value": c.value, "rev": c.rev}, status_code=409)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"ok": True, "rev": rev}


# ---------- writes from the web (staged edits) ----------
# See edits.py. Every write lands in the CALLER's library (libraries.py), never in a
# workbook. For the owner the sheet stays the source of truth and these are an overlay
# retired once the spreadsheet catches up; for everyone else the overlay IS the
# library, apart from an optional imported workbook underneath it.

class FieldEdit(BaseModel):
    key: str                      # the row's match key
    column: str
    value: object = None          # null stages a cleared cell
    sheet: str = "games"


def _write_through(lib, data):
    """Re-overlay onto the live dataset so a write is visible before the next poll.

    retire=False: these rows already carry the overlay, so they cannot be used to
    judge whether the spreadsheet has caught up (see Edits.apply).
    """
    try:
        lib.edits.apply(data, retire=False)
    except Exception as exc:
        logging.getLogger("gamedex.edits").warning("write-through failed: %s", exc)


@app.get("/api/edits")
def api_edits_list(lib=Depends(my_library)):
    """Everything staged, for the reconciliation screen."""
    pending = lib.edits.pending()
    # Pending rows only persist the IGDB id and sheet cells. Resolve the canonical
    # website URL from the already-cached pinned match so the browser never has to
    # guess IGDB's slug from a title.
    if enricher and pending["added"]:
        keys = [a["matchKey"] for a in pending["added"] if a.get("matchKey")]
        items, _ = enricher.get_light(keys)
        for added in pending["added"]:
            url = (items.get(added.get("matchKey")) or {}).get("url")
            if url:
                added["igdbUrl"] = url
    return {"counts": lib.edits.counts(), **pending}


@app.post("/api/edits")
def api_edit_field(body: FieldEdit, lib=Depends(my_library)):
    """Stage one cell change — the quick-log verbs in the drawer.

    The pre-edit value is read off the live dataset here rather than trusted from
    the browser: it is what retirement and conflict detection are judged against,
    so a stale tab must not be able to set it.
    """
    data = lib.data()
    if not data:
        return JSONResponse({"error": "the sheet hasn't loaded yet"}, status_code=503)
    rows = edits_mod.find_rows(data, body.sheet, body.key)
    if not rows:
        return JSONResponse({"error": "no row with that match key"}, status_code=404)
    real = [r for r in rows if not r.get("_rowId")]
    try:
        if not real:
            # The row only exists in the overlay (added from the web, not yet in the
            # workbook) — change its staged cells in place instead of staging an edit
            # against a sheet row that isn't there.
            row_id = rows[0]["_rowId"]
            staged = lib.edits.update_added(row_id, {body.column: body.value})
            value = staged["fields"].get(body.column)
            # The injected row is rebuilt from its stored cells, not patched by the
            # overlay pass below — without this the change would only appear on the
            # next poll (and only in THIS browser meanwhile).
            lib.edits.rewrite_injected(data, row_id, staged["fields"])
        else:
            value = lib.edits.stage_field(body.sheet, body.key, body.column,
                                      body.value, real[0].get(body.column))
    except edits_mod.EditError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    _write_through(lib, data)
    _invalidate_library_caches(lib.key)
    # `rows` > 1 means two sheet rows share a match key, so the edit went to both.
    # Say so rather than letting it look like a single-row write.
    return {"ok": True, "value": value, "rows": max(len(real), 1),
            "counts": lib.edits.counts()}


@app.delete("/api/edits")
def api_edit_drop(key: str, column: str, sheet: str = "games",
                  lib=Depends(my_library)):
    """Discard a staged edit and put the spreadsheet's own value back on screen."""
    res = lib.edits.drop_field(sheet, key, column)
    data = lib.data()
    if data and res["dropped"] and res["state"] == "pending":
        lib.edits.restore(data, sheet, key, column, res["base"])
    _invalidate_library_caches(lib.key)
    return {"ok": True, **res, "counts": lib.edits.counts()}


class AddGame(BaseModel):
    platform: str
    igdbId: int | None = None
    fields: dict = {}
    sheet: str = "games"


@app.get("/api/igdb/search")
def api_igdb_search(q: str, user: dict = Depends(require_user)):
    """IGDB candidates for a title, each with the sheet cells it would fill in.

    This is the half of "add a game" that stops you typing metadata the internet
    already knows: pick the right entry and the release date, genre, franchise,
    publisher and developer arrive with it. `platforms` carries both names — IGDB's
    and the spreadsheet's own word for the same machine — because the sheet keeps
    one row per platform copy and IGDB keeps one entry per game.
    """
    if not _igdb.configured:
        return JSONResponse({"error": "IGDB is not configured"}, status_code=400)
    q = (q or "").strip()
    if len(q) < 2:
        return {"query": q, "results": []}
    # Every search spends the IGDB rate limit the enrichment workers live on.
    stop = _throttled((_SEARCH_USER, user["user_id"]))
    if stop:
        return stop
    try:
        candidates = _igdb.search_candidates(q)
    except Exception as exc:
        logging.getLogger("gamedex.edits").warning("igdb search %r failed: %s", q, exc)
        return JSONResponse({"error": "IGDB search failed"}, status_code=502)
    out = []
    for c in candidates[:15]:
        rec = _igdb.enrichment_from_result(c)
        out.append({
            "igdbId": rec.get("igdbId"),
            "name": rec.get("name"),
            "url": rec.get("url"),
            "cover": rec.get("cover"),
            "year": rec.get("year"),
            "status": rec.get("igdbStatus"),
            "summary": (rec.get("summary") or "")[:280],
            "platforms": [{"igdb": p, "sheet": edits_mod.sheet_platform(p)}
                          for p in sorted({x["name"] for x in c.get("platforms", [])
                                           if x.get("name")})],
            "fields": edits_mod.fields_from_igdb(rec),
        })
    return {"query": q, "results": out}


@app.post("/api/games")
def api_add_game(body: AddGame, user: dict = Depends(require_user)):
    """Add a game to the collection: IGDB supplies the metadata, you supply the
    columns only you know, and every other provider matches itself afterwards.

    The chosen IGDB record is PINNED as a manual override on the new row's match
    key, so the one thing a fuzzy matcher can get wrong — which game this is — is
    settled by hand once. Then the row is handed to the enricher like any other,
    and HLTB, Metacritic, prices, PCGamingWiki and the rest fan out from it.
    """
    lib = LIBS.for_user(user)
    data = lib.data()
    if not data:
        return JSONResponse({"error": "the sheet hasn't loaded yet"}, status_code=503)
    record = None
    if body.igdbId:
        if not _igdb.configured:
            return JSONResponse({"error": "IGDB is not configured"}, status_code=400)
        try:
            record = _igdb.detail_by_id(body.igdbId)
        except Exception as exc:
            logging.getLogger("gamedex.edits").warning("igdb %s failed: %s", body.igdbId, exc)
        if not record:
            return JSONResponse({"error": f"IGDB has no game {body.igdbId}"}, status_code=404)
    # Your fields win over IGDB's suggestions: you may have corrected the genre to
    # the word this spreadsheet has used for twenty years. Empty ones do NOT win —
    # the add form posts every column it offers, and a blank box means "no opinion",
    # not "erase what IGDB said".
    submitted = {k: v for k, v in (body.fields or {}).items()
                 if v is not None and not (isinstance(v, str) and not v.strip())}
    fields = {**edits_mod.fields_from_igdb(record or {}, body.platform),
              **submitted, "platform": body.platform}
    try:
        key = lib.edits.key_for_fields(body.sheet, fields)
    except edits_mod.EditError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    if not key:
        title_field = edits_mod.SHEET_TITLE.get(body.sheet, "title")
        return JSONResponse({"error": f"a new {body.sheet} row needs a {title_field}"},
                            status_code=400)
    # Refused rather than offered with a force flag: a match key IS the row identity
    # in phase 1, so a second row with the same title/platform/year could not be told
    # apart from the first — the overlay would retire it on the next poll for looking
    # like a row the sheet already has. A genuine second copy goes in the spreadsheet.
    clash = edits_mod.find_rows(data, body.sheet, key)
    if clash:
        return JSONResponse(
            {"error": ("that copy is already in the collection — add a second copy in "
                       "the spreadsheet, where the rows can be told apart") if lib.is_owner
                      else "that copy (same title, platform and year) is already in your library",
             "matchKey": key,
             "existing": {k: v for k, v in clash[0].items() if not k.startswith("_")}},
            status_code=409)
    try:
        staged = lib.edits.add_row(body.sheet, fields, body.igdbId)
    except edits_mod.EditError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    _write_through(lib, data)
    _invalidate_library_caches(lib.key)
    matched = False
    if enricher:
        # sweep=False: this is one new row, not a fresh workbook — the fallback's
        # no_match clear-out would re-crawl the whole unmatched tail.
        lib.reindex()                          # stamps `_k`, registers it in key_meta
        pin_key, _ = lib.edits.igdb_pin_for(staged["rowId"])
        # The pin is SHARED: enrichment is keyed by match key, not by account. The admin
        # may overwrite one; anyone else only fills a key nobody has matched yet, so a
        # user can't repoint a game in somebody else's library.
        may_pin = user["role"] == accounts_mod.ROLE_ADMIN or not enricher.is_matched(pin_key)
        if pin_key and record and may_pin:
            enricher.set_override(pin_key, record)   # the game YOU chose, pinned manual
            matched = True
        if pin_key:
            enricher.request([pin_key])        # …and every other provider from there
    return {"ok": True, "rowId": staged["rowId"], "matchKey": key,
            "fields": staged["fields"], "igdbPinned": matched, "counts": lib.edits.counts()}


@app.patch("/api/games/{row_id}")
def api_update_staged(row_id: str, body: dict, lib=Depends(my_library)):
    """Change the cells of a row that only exists in the overlay."""
    try:
        staged = lib.edits.update_added(row_id, body or {})
    except edits_mod.EditError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    data = lib.data()
    if data:
        # The injected row is already in the live dataset; rewrite its cells there
        # rather than waiting for a re-parse to rebuild it.
        lib.edits.rewrite_injected(data, row_id, staged["fields"])
        lib.reindex()                          # the title or platform may have moved
    _invalidate_library_caches(lib.key)
    return {"ok": True, **staged, "counts": lib.edits.counts()}


@app.delete("/api/games/{row_id}")
def api_delete_staged(row_id: str, lib=Depends(my_library)):
    """Discard a staged row. Only ever removes a row the web added — a real
    spreadsheet row cannot be deleted from here."""
    gone = lib.edits.delete_added(row_id)
    data = lib.data()
    if data and gone:
        lib.edits.remove_injected(data, row_id)
        lib.reindex()
    _invalidate_library_caches(lib.key)
    return {"ok": True, "deleted": gone, "counts": lib.edits.counts()}


# ---------- the NAS ----------
# Which games are actually in the ROM library. The answer is computed on the workstation by
# tools/nas_index.py (only it can see the CIFS mount) and posted here; we just hold it and hand it
# to the browser. Three states, and the third is the point: a platform whose receipt doesn't NAME
# its games (Wii U's title-ids, the 360's DLC-only dump) is "not indexed", never "not on the NAS" —
# see tools/nas_index.py.
NAS_PATH = Path(os.environ.get("NAS_INDEX", "/data/nas.json"))
NAS_TOKEN = os.environ.get("NAS_TOKEN", "")
_nas = {"generatedAt": 0, "unindexed": [], "games": {}}
if NAS_PATH.exists():
    try:
        _nas = json.loads(NAS_PATH.read_text())
        logging.getLogger("gamedex").info(
            "nas: %d games on the NAS, %d platforms not indexed",
            len(_nas.get("games", {})), len(_nas.get("unindexed", [])))
    except (OSError, ValueError):
        logging.getLogger("gamedex").warning("nas: %s unreadable; starting empty", NAS_PATH)


@app.get("/api/nas")
def api_nas(user: dict | None = Depends(current_user)):
    """{match_key: {system, file, size}} plus the platforms we refuse to answer for.
    Admin-only: it leaks NAS file paths and sizes, so the public gets the empty shape
    (which the frontend reads as "no index" — the section and facet just don't render)."""
    if not is_owner(user):
        return {"generatedAt": 0, "unindexed": [], "games": {}}
    return _nas


@app.post("/api/nas")
async def api_nas_put(request: Request):
    """Replace the index. Token-gated, unlike the art uploads — those add one game's cover and are
    trivially undone, whereas a bad POST here silently rewrites what the whole library knows about
    itself. With no NAS_TOKEN set the endpoint is closed, so forgetting to configure it fails shut
    rather than leaving a public write open."""
    if not NAS_TOKEN or request.headers.get("X-Nas-Token") != NAS_TOKEN:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"error": "body must be JSON"}, status_code=400)
    if not isinstance(body.get("games"), dict):
        return JSONResponse({"error": "games must be an object"}, status_code=400)

    global _nas
    _nas = {"generatedAt": int(body.get("generatedAt") or time.time()),
            "systems": body.get("systems") or [],
            "unindexed": body.get("unindexed") or [],
            "games": body["games"]}
    NAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = NAS_PATH.with_suffix(".tmp")           # atomic: a torn write here is a torn library
    tmp.write_text(json.dumps(_nas))
    tmp.replace(NAS_PATH)
    logging.getLogger("gamedex").info("nas: indexed %d games", len(_nas["games"]))
    return {"ok": True, "games": len(_nas["games"]), "unindexed": _nas["unindexed"]}


@app.get("/api/romm")
def api_romm(user: dict | None = Depends(current_user)):
    """{"<igdb_id>|<platform folder>": rom_id} — the frontend turns a hit into
    a Console Mode link on desktop, or the ROM page on mobile. Empty (not an
    error) when RomM is off. Admin-only: the public gets the "off" shape, so the
    Play buttons simply never appear for them."""
    if not is_owner(user) or not ROMM.enabled:
        return {"enabled": False, "roms": {}}
    return ROMM.snapshot()


# ---------- linked platform accounts ----------
_PROVIDERS = set(platformdb_mod.PROVIDERS)


def _check_provider(provider: str):
    if provider not in _PROVIDERS:
        raise HTTPException(status_code=404, detail="unknown provider")


def _profile_url(provider: str, creds: dict, name: str | None) -> str | None:
    """The public profile page for a linked account. Steam keys off the numeric
    id (a vanity name might not resolve); the console networks have no official
    public profile URL, so these point at the pages people actually use."""
    if provider == "steam" and creds.get("steamId"):
        return f"https://steamcommunity.com/profiles/{creds['steamId']}"
    if provider == "psn" and name:
        return f"https://psnprofiles.com/{name}"
    if provider == "xbox" and name:
        return f"https://www.xbox.com/play/user/{name}"
    if provider == "gog" and name:
        return f"https://www.gog.com/u/{name}"
    if provider == "itch" and name:
        return f"https://{name}.itch.io"
    return None


@app.get("/api/platforms")
def api_platforms(user: dict = Depends(require_admin)):
    """The admin's provider cards: link state, identity, last sync, counts.
    Admin-only — it names the account and how the last sync went."""
    linked = {a["provider"]: a for a in PLATDB.accounts()}
    out = {}
    for p in platformdb_mod.PROVIDERS:
        a = linked.get(p)
        if a is None:
            out[p] = {"linked": False, "supported": PSYNC.provider(p) is not None}
            continue
        out[p] = {"linked": True, "supported": PSYNC.provider(p) is not None,
                  "displayName": a["displayName"], "status": a["status"],
                  "error": a["error"], "linkedAt": a["linkedAt"],
                  "lastSync": a["lastSync"], "syncing": PSYNC.busy(p),
                  "profileUrl": _profile_url(p, a["credentials"], a["displayName"]),
                  "counts": PLATDB.counts(p)}
    return {"providers": out}


class PlatformLink(BaseModel):
    credentials: dict


@app.post("/api/platforms/{provider}/link")
def api_platform_link(provider: str, body: PlatformLink,
                      user: dict = Depends(require_admin)):
    _check_provider(provider)
    client = PSYNC.provider(provider)
    if client is None:
        raise HTTPException(status_code=400, detail="provider not supported yet")
    try:
        info = client.validate(body.credentials)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        # Log the real cause; hand the browser the class + message so a link
        # failure is diagnosable instead of a blank "could not reach the platform".
        logging.getLogger("gamedex").warning("%s link validate failed: %r", provider, e)
        raise HTTPException(status_code=502,
                            detail=f"{provider} auth error: {type(e).__name__}: {e}")
    PLATDB.link(provider, body.credentials, info.get("displayName"))
    PSYNC.kick()
    return {"ok": True, "displayName": info.get("displayName")}


@app.delete("/api/platforms/{provider}/link")
def api_platform_unlink(provider: str, purge: bool = False,
                        user: dict = Depends(require_admin)):
    _check_provider(provider)
    PLATDB.unlink(provider, purge=purge)
    return {"ok": True}


@app.post("/api/platforms/{provider}/sync")
def api_platform_sync(provider: str, user: dict = Depends(require_admin)):
    _check_provider(provider)
    if PLATDB.account(provider) is None:
        raise HTTPException(status_code=400, detail="not linked")
    PSYNC.kick()
    return {"ok": True, "syncing": True}


class PlatformMatch(BaseModel):
    appId: str
    key: str | None = None      # None/'' + remove=False clears back to auto
    remove: bool = False        # pin as "matches nothing"


@app.post("/api/platforms/{provider}/match")
def api_platform_match(provider: str, body: PlatformMatch,
                       user: dict = Depends(require_admin)):
    """Pin one platform app to one sheet row (or to nothing), like
    /api/enrichment/override does for metadata sources."""
    _check_provider(provider)
    if body.remove:
        PLATDB.set_override(provider, body.appId, "")
        PLATDB.replace_matches(provider, body.appId, [])
        return {"status": "removed"}
    if not body.key:
        PLATDB.clear_override(provider, body.appId)
        PSYNC.kick()
        return {"status": "cleared"}
    PLATDB.set_override(provider, body.appId, body.key)
    PLATDB.replace_matches(provider, body.appId, [(body.key, "manual", None)])
    return {"status": "matched", "key": body.key}


@app.get("/api/mine/all")
def api_mine_all(user: dict | None = Depends(current_user)):
    """The light per-game personal map, keyed by match key — playtime for the
    hero strip, achievement counts for the pills, the corrected Steam appid for
    the launch button. This is the account owner's own history (hours,
    achievements, ownership), so it's hidden from the public — an anonymous
    browser gets the disabled shell and shows none of it."""
    if not is_owner(user):
        return {"enabled": False, "items": {}}
    return {"enabled": bool(PLATDB.accounts()), "items": PLATDB.mine_light()}


@app.get("/api/mine/detail")
def api_mine_detail(key: str, user: dict | None = Depends(current_user)):
    """Everything personal about one game, per provider: the full achievement
    list, the screenshots, the review. Owner-only, like /api/mine/all."""
    if not is_owner(user):
        return {"enabled": False, "items": {}}
    out = {}
    for p in platformdb_mod.PROVIDERS:
        app_id = PLATDB.app_for_key(p, key)
        if app_id is None:
            continue
        shots = [{"id": s["id"], "takenAt": s["takenAt"], "caption": s["caption"],
                  "width": s["width"], "height": s["height"],
                  "url": f"/api/shot?provider={p}&id={s['id']}"}
                 for s in PLATDB.shots_for_app(p, app_id)
                 if s["filePath"] or s["sourceUrl"]]
        out[p] = {"appId": app_id,
                  "achievements": PLATDB.achievements_for(p, app_id),
                  "screenshots": shots,
                  "review": PLATDB.review_for(p, app_id)}
    return {"enabled": True, "items": out}


@app.get("/api/shot")
def api_shot(provider: str, id: str, user: dict | None = Depends(current_user)):
    """One personal screenshot, served from the PVC. The path comes off the DB
    row, never the query, so this can't be steered outside SHOTS_DIR. Owner-only —
    these are the account owner's own captures, so the public gets a 404."""
    if not is_owner(user):
        return JSONResponse({"error": "not found"}, status_code=404)
    row = PLATDB.shot_row(provider, id)
    if row is None:
        return JSONResponse({"error": "no such screenshot"}, status_code=404)
    if row["filePath"]:
        p = SHOTS_DIR / row["filePath"]
        if p.is_file():
            ext = p.suffix.lstrip(".").lower()
            mt = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                  "webp": "image/webp"}.get(ext, "image/jpeg")
            return Response(content=p.read_bytes(), media_type=mt,
                            headers={"Cache-Control": "public, max-age=31536000, immutable"})
    if row["sourceUrl"]:                      # not downloaded yet — don't 404 the drawer
        return RedirectResponse(row["sourceUrl"], status_code=302)
    return JSONResponse({"error": "not available"}, status_code=404)


def _games_meta(ids: str):
    """{igdb_id: {name, cover, video, year, release, platforms, …predict fields}} for
    catalogue-game cards — the IGDB light fields (trailer, date, platforms) plus the
    subset the taste model regresses on, and a completion time for the Estimated Time
    sort. Shared by the Wishlist and Recommend tabs (see game_meta.GameMetaService)."""
    if not enricher:
        return {"items": {}, "pending": []}
    want = [int(x) for x in ids.split(",") if x.strip().isdigit()]
    payload = _game_meta.fetch(want)
    # A recommendation can be accepted as a staged Games row, whose platform has
    # to use the workbook's vocabulary. The raw IGDB names stay in `platforms`
    # for display; this parallel list contains only mappings we can make without
    # guessing (Linux/Super Famicom, for example, deliberately remain unmapped).
    for meta in (payload.get("items") or {}).values():
        meta["sheetPlatforms"] = edits_mod.sheet_platforms(meta.get("platforms"))
    return payload


@app.get("/api/games/meta")
def api_games_meta(ids: str):
    return _games_meta(ids)


# Legacy path — the Wishlist and Recommend tabs both used to fetch through here before the
# service was generalised. Kept as an alias so an in-flight (cached) client still resolves.
@app.get("/api/wishlist/meta")
def api_wishlist_meta(ids: str):
    return _games_meta(ids)


class WishlistMatch(BaseModel):
    provider: str
    appId: str
    url: str | None = None       # an IGDB game URL to pin; empty/absent + remove clears
    remove: bool = False


@app.post("/api/wishlist/match")
def api_wishlist_match(body: WishlistMatch, user: dict = Depends(require_admin)):
    """Pin a wishlist item to an IGDB game by hand — the escape hatch for the
    ones auto-matching missed (or got wrong). A pasted IGDB URL resolves to the
    id; empty clears back to unmatched."""
    if not enricher:
        raise HTTPException(status_code=400, detail="enrichment disabled")
    if body.remove or not (body.url or "").strip():
        PLATDB.set_wishlist_match(body.provider, body.appId, None, None)
        return {"status": "cleared"}
    m = re.search(r"/games/([^/?#]+)", body.url)
    if not m:
        raise HTTPException(status_code=400, detail="not an IGDB game URL")
    rec = _igdb.fetch_by_slug(m.group(1))
    if not rec or not rec.get("id"):
        raise HTTPException(status_code=404, detail="no IGDB game at that URL")
    igdb_id = rec["id"]
    light = _igdb.games_light([igdb_id]).get(igdb_id) or {}
    _game_meta.prime(igdb_id, light)
    PLATDB.set_wishlist_match(body.provider, body.appId, None, igdb_id,
                              cover=light.get("cover"), name=rec.get("name"))
    return {"status": "matched", "igdbId": igdb_id, "name": rec.get("name")}


@app.get("/api/wishlist")
def api_wishlist(user: dict | None = Depends(current_user)):
    """Every platform wishlist entry, with whatever identity matching found:
    a match key (it's on the sheet), an IGDB id + cover (it's in the catalogue),
    or just the store's name. The sheet's own Wishlisted rows are merged
    client-side — the browser already has them. This is the account owner's own
    platform wishlist (Steam/PSN/…), so it's owner-only — the public gets the
    disabled shell and the merged sheet builds from its own Wishlisted rows."""
    if not is_owner(user):
        return {"enabled": False, "items": []}
    return {"enabled": bool(PLATDB.accounts()), "items": PLATDB.wishlist_all()}


# ---------- the shelf ----------

_resolved = {}
_rp = Path(os.environ.get("COVERS_RESOLVED", "/app/data/covers-resolved.json"))
if _rp.exists():
    import json as _json
    _resolved = _json.loads(_rp.read_text())
    logging.getLogger("gamedex").info(
        "shelf: %d real box wraps, %d spine colours",
        len(_resolved.get("wraps", {})), len(_resolved.get("hues", {})))

# ScreenScraper's per-face box scans. The matching was done offline by
# tools/resolve_screenscraper.py — this file only says WHICH media each game has, so
# the images themselves are fetched here, once each, and kept on the volume. Without
# credentials the manifest is inert: rows() will not claim art the server can't serve.
_ss = {}
_ssp = Path(os.environ.get("SCREENSCRAPER_DATA", "/app/data/screenscraper.json"))
SCREENSCRAPER = screenscraper_mod.ScreenScraper()
if _ssp.exists() and SCREENSCRAPER.enabled:
    import json as _json
    _ss = _json.loads(_ssp.read_text())
    logging.getLogger("gamedex").info(
        "shelf: %d screenscraper boxes", len(_ss.get("games", {})))
elif _ssp.exists():
    logging.getLogger("gamedex").info(
        "shelf: screenscraper manifest present but no developer key — ignoring it")
SHELF = shelf_mod.Shelf(_resolved, Path(os.environ.get("COVERS_CACHE", "/data/covers")),
                        screenscraper=_ss, ss_client=SCREENSCRAPER)

# Every third-party cover / screenshot / artwork <img> in the UI points at /api/img,
# and every Internet Archive PDF manual at /api/manual — both cache the bytes here on
# the PVC so the second time anyone opens one it comes off local disk instead of the
# source server. Two caches, one per policy: images (small cap, image/* only) and
# manuals (roomier cap, PDF only). Both are bounded + self-evicting.
IMG_CACHE = assetcache_mod.AssetCache(
    Path(os.environ.get("IMG_CACHE_DIR", "/data/imgcache")),
    allowed_types=assetcache_mod.IMAGE_TYPES,
    max_mb=int(os.environ.get("IMG_CACHE_MAX_MB", "500")),
    max_item_mb=20,
    enabled=_on("IMG_CACHE_ENABLED", "true"),
)
MANUAL_CACHE = assetcache_mod.AssetCache(
    Path(os.environ.get("MANUAL_CACHE_DIR", "/data/manualcache")),
    allowed_types=assetcache_mod.PDF_TYPES,
    max_mb=int(os.environ.get("MANUAL_CACHE_MAX_MB", "1024")),
    max_item_mb=int(os.environ.get("MANUAL_CACHE_MAX_ITEM_MB", "64")),
    enabled=_on("MANUAL_CACHE_ENABLED", "true"),
)
# Page 1 of each manual, as a JPEG for the box lid. Derived from MANUAL_CACHE's
# copy of the PDF but stored outside its LRU: evicting a 40 MB PDF must never
# take the 40 KB cover down with it.
MANUAL_COVERS = manualcover_mod.ManualCovers(
    Path(os.environ.get("MANUAL_COVER_DIR", "/data/manualcovers")), MANUAL_CACHE)
if enricher:
    # Same idiom as appid_override: the enricher pre-warms covers so pulling a
    # box off the shelf never waits on a cold archive.org download.
    enricher.manual_cover_warm = MANUAL_COVERS.warm

# Translation Watch. Constructed down here rather than up with the other singletons
# because it needs `enricher` AND `store` AND `catalogue`, and because a resolved game's
# fallback cover is served through IMG_CACHE, which only exists a few lines above.
translations = (
    translations_mod.TranslationWatch(
        _igdb, TRANSLATIONS_DB,
        store=store, enricher=enricher, catalogue=catalogue,
        sources=TRANSLATION_SOURCES,
        poll_interval=TRANSLATION_POLL_INTERVAL,
        detail_budget=TRANSLATION_DETAIL_BUDGET,
        match_budget=TRANSLATION_MATCH_BUDGET,
        include_nsfw=_on("TRANSLATIONS_NSFW", "false"),
    )
    if _igdb.configured and _on("TRANSLATIONS_ENABLED", "false") else None
)


def _served_from_cache(cache, u: str, media_type: str):
    """Shared handler: serve `u` from the PVC cache, else 302 to the original.

    On any miss we can't satisfy (caching off, source down, wrong type) we redirect
    to the source so the asset still loads — the cache is an optimisation, never a
    gate. We only ever redirect to a URL we'd have been willing to fetch ourselves,
    so this is not an open redirect."""
    hit = cache.get(u)
    if hit is None:
        if cache.ok_url(u):
            return RedirectResponse(u, status_code=302)
        return JSONResponse({"error": "bad url"}, status_code=400)
    data, ct = hit
    return Response(content=data, media_type=ct or media_type,
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/img")
def api_img(u: str):
    """Cache a third-party image on the PVC and serve it locally. The UI points every
    cover / screenshot / artwork <img> here instead of at the source CDN, so a repeat
    view clears as fast as the disk rather than waiting on a cross-origin round-trip."""
    return _served_from_cache(IMG_CACHE, u, "image/jpeg")


@app.get("/api/manual")
def api_manual(u: str):
    """Cache an Internet Archive PDF manual on the PVC and serve it locally. The drawer's
    manual reader points here so opening a booklet a second time is instant and works
    offline, instead of booting the Archive's BookReader over the network every time."""
    return _served_from_cache(MANUAL_CACHE, u, "application/pdf")


@app.get("/api/manual/cover")
def api_manual_cover(u: str):
    """The manual's front cover as a JPEG, for the inside of the shelf box's lid.

    Rendered from page 1 of the cached PDF on first request, then read off the
    PVC forever. Unlike /api/manual there is no 302 fallback on a miss — there is
    no origin image to redirect to; 404 is the contract and the shelf simply
    doesn't draw the booklet."""
    img = MANUAL_COVERS.get(u)
    if img is None:
        return JSONResponse({"error": "no cover"}, status_code=404)
    return Response(content=img, media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


# GameRankings: a frozen archive baked into the image, joined on (title, platform).
GR = gr_mod.GameRankings()


@app.get("/api/shelf")
def api_shelf(lib=Depends(library_for)):
    """The games you can physically pick up. Digital games are not objects and do not
    go on a shelf. The rows are the caller's; the box art is shared."""
    if not lib.ready:
        return JSONResponse(status_code=503, content={"status": "loading", "games": []})
    snap = lib.snapshot()
    enr = enricher.get_all_light() if enricher else {}
    rows = SHELF.rows(snap["data"]["games"]["rows"], enr)
    return {"games": rows, "wraps": sum(1 for r in rows if r["src"] == "wrap")}


@app.get("/api/shelf/face")
def api_shelf_face(key: str, face: str):
    """One face of one box, cut out of the real scan.

    Key is a QUERY param, not a path segment: a match key can contain '/' (platforms
    like 'Commodore Plus/4', 'OS/2', 'TI-99/4A'), and an encoded slash in a path is
    decoded by the proxy and re-splits the route — turning uploads into a 405 and box
    faces into 404s. In the query string it survives intact.

    Cut on first request and cached on disk from then on — we never hotlink their CDN,
    and a 6 MB scan is fetched exactly once in the lifetime of the volume."""
    img = SHELF.face(key, face)
    if img is None:
        return JSONResponse({"error": "no wrap"}, status_code=404)
    return Response(content=img, media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/shelf/media")
def api_shelf_media(key: str):
    """What is INSIDE that box — the cartridge, the game card, the printed disc.

    ScreenScraper's `support` render, cut out on transparency, which is what lets the
    browser stand it up as an object rather than paste it on a slab — so this one is
    WebP with an alpha channel, not the JPEG the faces are. Same key-in-the-query rule
    as the faces, same fetch-once-then-serve-off-the-volume contract, and the same
    honest 404 while the warm pass is still working its way there."""
    img = SHELF.media(key)
    if img is None:
        return JSONResponse({"error": "no media"}, status_code=404)
    return Response(content=img, media_type="image/webp",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


def _platform_for(key: str) -> str | None:
    """The platform of the game a box key belongs to. Key is '<matchkey>#<region>'.

    Searches EVERY sheet, because a game can live in any of them and box art must attach
    all the same. A game you've only beaten (an emulated one, say) has a row in Completed
    but not in Games; a game you've only ordered has a row in On Order and nowhere else —
    and that is exactly when you most want to give it a cover, since it has no metadata yet.
    Miss a sheet here and the upload 404s with the useless 'unknown game'."""
    mk = key.rsplit("#", 1)[0]
    data = store.snapshot()["data"]
    for sheet in ("games", "completed", "onOrder"):
        for r in data.get(sheet, {}).get("rows", []):
            if r.get("_k") == mk:
                return r.get("platform")
    return None


MAX_UPLOAD = 12 * 1024 * 1024


@app.post("/api/shelf/cover")
async def api_shelf_upload(request: Request, key: str, kind: str = "wrap", rotate: int = 0,
                          x1: float | None = None, x2: float | None = None,
                          w: float | None = None, h: float | None = None, d: float | None = None,
                          face_rot: int = 0,
                          cx1: float | None = None, cy1: float | None = None,
                          cx2: float | None = None, cy2: float | None = None,
                          user: dict = Depends(require_admin)):
    """Store a hand-supplied cover for one game — the image bytes are the raw POST body.

    The editor derives the box's proportions from the image (front aspect) and the user's
    dragged spine guides, and passes them here — w/h/d are the case dims in mm, x1/x2 the
    spine boundaries as fractions. This is the manual override: whatever you upload beats
    what we auto-resolved, which is how you fix a wrong match or a wrong box shape."""
    plat = _platform_for(key)
    if plat is None:
        return JSONResponse({"error": "unknown game"}, status_code=404)
    body = await request.body()
    if not body:
        return JSONResponse({"error": "empty body"}, status_code=400)
    if len(body) > MAX_UPLOAD:
        return JSONResponse({"error": "image too large (max 12 MB)"}, status_code=413)
    case = {"w": w, "h": h, "d": d} if None not in (w, h, d) else None
    # Front-only crop, as fractions of the rotated image. Absent → the whole image, which
    # is what every upload before this did.
    crop = ({"x1": cx1, "y1": cy1, "x2": cx2, "y2": cy2}
            if None not in (cx1, cy1, cx2, cy2) else None)
    try:
        entry = SHELF.set_cover(key, body, kind=kind, platform=plat, rotate=int(rotate),
                                x1=x1, x2=x2, case=case, face_rot=int(face_rot), crop=crop)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"ok": True, "src": "upload", "case": entry["case"], "v": entry["v"]}


@app.get("/api/gamerankings")
def api_gamerankings(lib=Depends(library_for)):
    """{matchKey: {score, n, url}} — the frozen GameRankings archive, joined to the sheet
    on (title, platform). A fallback critic score for games Metacritic never rated."""
    if not GR.enabled:
        return {}
    data = lib.data() or {}
    rows = list(data.get("games", {}).get("rows", [])) + list(data.get("completed", {}).get("rows", []))
    return GR.for_rows(rows)


# ---- the daily Picross ----------------------------------------------------
PICROSS = picross_mod.Picross(os.environ.get("PICROSS_DIR", "/data/picross"))


def _picross_candidates() -> list[dict]:
    """Games worth waking up to. A cover you'd RECOGNISE, so: something I own or finished,
    with real box art — a 15x15 silhouette of a game I've never heard of is just a shape."""
    if not enricher:
        return []
    data = store.snapshot()["data"]
    light = enricher.get_all_light()          # {matchKey: {cover, ...}}
    out = []
    for r in data.get("games", {}).get("rows", []):
        if not (r.get("owned") or r.get("completed")):
            continue
        cover = (light.get(r.get("_k")) or {}).get("cover")
        if not cover:
            continue
        out.append({"key": r["_k"], "title": r.get("title"), "platform": r.get("platform"),
                    "year": r.get("releaseYear"), "cover": cover})
    return out


def _today() -> str:
    """The daily games' date. Midnight in DAILY_TZ, not UTC: a UTC rollover lands in the
    late afternoon on the west coast, mid-session for whoever is playing."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(os.environ.get("DAILY_TZ") or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).strftime("%Y-%m-%d")


@app.get("/api/picross/daily")
def api_picross_daily():
    """The clues, and nothing that spoils it — the solution stays on the server."""
    puz = PICROSS.daily(_today(), _picross_candidates)
    if not puz:
        return {"ok": False, "reason": "no puzzle today"}
    return {"ok": True, **picross_mod.Picross.public(puz)}


class PicrossSolve(BaseModel):
    grid: list[list[int]]
    date: str | None = None


def _picross_round(date: str | None):
    """The puzzle a request is about. The board on screen carries its own date: a grid
    loaded before UTC midnight and finished after it is still yesterday's puzzle, and
    checking it against today's answer rejects a correct solve. A past date is only ever
    read from the cache, never generated, and a future one falls back to today."""
    today = _today()
    if date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) and date < today:
        return PICROSS.cached(date)
    return PICROSS.daily(today, _picross_candidates)


@app.post("/api/picross/solve")
def api_picross_solve(body: PicrossSolve):
    """Marking your own homework is no fun, so the answer never left the building. Send the
    grid; if it's right, you get the game you just drew."""
    puz = _picross_round(body.date)
    if not puz:
        return {"ok": False}
    solved = body.grid == puz["grid"]
    return {"ok": True, "solved": solved, "game": puz["game"] if solved else None}


class PicrossGuess(BaseModel):
    title: str
    date: str | None = None


@app.post("/api/picross/guess")
def api_picross_guess(body: PicrossGuess):
    """Name it before you finish it. Compared on the normalised title, so punctuation and
    case don't decide whether you were right."""
    puz = _picross_round(body.date)
    if not puz:
        return {"ok": False}
    norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
    correct = norm(body.title) == norm(puz["game"]["title"])
    return {"ok": True, "correct": correct, "game": puz["game"] if correct else None}


# ---- Dexle: the daily guess-the-game --------------------------------------
DEXLE = dexle_mod.Dexle(os.environ.get("DEXLE_DIR", "/data/dexle"))


def _popular_daily_rows() -> list[tuple[dict, dict]]:
    """Upper-quartile games by IGDB community rating count, with platform copies intact."""
    if not enricher:
        return []
    data = store.snapshot()["data"] or {}
    pool, _cutoff = popular_daily_pool(
        data.get("games", {}).get("rows", []), enricher.get_all_light()
    )
    return pool


def _dexle_candidates() -> list[dict]:
    """Popular owned or finished games with real box art and hint facts."""
    out = []
    for r, le in _popular_daily_rows():
        out.append({"key": r["_k"], "title": r.get("title"), "platform": r.get("platform"),
                    "year": r.get("releaseYear"), "cover": le["cover"],
                    "genre": r.get("genre"), "developer": r.get("developer"),
                    "franchise": r.get("franchise")})
    return out


def _dexle_guess_candidates() -> list[dict]:
    """Every owned or finished game can still be guessed and earn a proximity hint."""
    data = store.snapshot()["data"] or {}
    return [
        {"key": r["_k"], "title": r.get("title"), "platform": r.get("platform"),
         "year": r.get("releaseYear"), "genre": r.get("genre"),
         "developer": r.get("developer"), "franchise": r.get("franchise")}
        for r in data.get("games", {}).get("rows", [])
        if r.get("owned") or r.get("completed")
    ]


def _dexle_get_detail(k):
    return enricher.get_detail(k)[1] if enricher else None


def _dexle_get_ost(k):
    return enricher.get_secondary("khinsider", k) if enricher else None


def _dexle_daily() -> dict | None:
    return DEXLE.daily(_today(), _dexle_candidates, _dexle_get_detail, _dexle_get_ost)


def _dexle_round(seed: str, mode: str | None) -> dict | None:
    return DEXLE.round(seed, mode or "any", _dexle_candidates, _dexle_get_detail, _dexle_get_ost)


@app.get("/api/dexle/daily")
def api_dexle_daily():
    """The day's clue, and nothing that spoils it — the answer stays on the server."""
    puz = _dexle_daily()
    if not puz:
        return {"ok": False, "reason": "no puzzle today"}
    return {"ok": True, **dexle_mod.Dexle.public(puz)}


@app.get("/api/dexle/round")
def api_dexle_round(seed: str, mode: str | None = None):
    """A practice round — same engine as the daily, seeded by the client, no streak.
    The seed comes back in `date`; the client echoes it on every guess."""
    puz = _dexle_round(seed, mode)
    if not puz:
        return {"ok": False, "reason": "no round for that seed"}
    return {"ok": True, **dexle_mod.Dexle.public(puz)}


class DexleGuess(BaseModel):
    title: str | None = None      # None: a deliberate skip, burning the guess for the hint
    n: int = 0                    # which guess this is (0-based)
    seed: str | None = None       # present on practice-round guesses
    mode: str | None = None       # the practice round's requested mode ("any" included)


@app.post("/api/dexle/guess")
def api_dexle_guess(body: DexleGuess):
    """Judge one guess. A wrong one earns the next metadata hint and, when the guessed
    game shares something with the answer, a warmer/colder nudge. The answer itself only
    comes back when the round is over — won, or out of guesses."""
    puz = _dexle_round(body.seed, body.mode) if body.seed else _dexle_daily()
    if not puz:
        return {"ok": False}
    n = max(0, min(int(body.n), dexle_mod.MAX_GUESSES - 1))
    norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
    correct = body.title is not None and norm(body.title) in set(puz["accept"])
    done = correct or n + 1 >= dexle_mod.MAX_GUESSES
    out = {"ok": True, "correct": correct, "done": done}
    if done:
        out["answer"] = puz["answer"]
    if not correct:
        if not done and n < len(puz["hints"]):
            out["hint"] = puz["hints"][n]
        if body.title:
            out["near"] = dexle_mod.Dexle.near(body.title, puz, _dexle_guess_candidates())
    return out


@app.get("/api/dexle/track")
def api_dexle_track(seed: str | None = None, mode: str | None = None):
    """The round's soundtrack clip, by indirection: the KHInsider song path has the
    album name in it, so the browser only ever sees this URL."""
    puz = _dexle_round(seed, mode) if seed else _dexle_daily()
    if not puz or not puz.get("song"):
        raise HTTPException(status_code=404, detail="no track today")
    return khinsider_audio(puz["song"])


# ---- Hi-Lo: the daily higher-or-lower --------------------------------------
HILO = hilo_mod.Hilo(os.environ.get("HILO_DIR", "/data/hilo"))


def _owners_mid(s) -> int | None:
    """SteamSpy's owners is a range string ('1,000,000 .. 2,000,000'); play the midpoint."""
    try:
        lo, hi = (int(p.strip().replace(",", "")) for p in str(s).split(".."))
        return (lo + hi) // 2
    except Exception:
        return None


def _hilo_candidates() -> list[dict]:
    """Popular owned games, each carrying whichever of the five numbers it has."""
    out = []
    for r, le in _popular_daily_rows():
        hltb = le.get("hltbBest") or le.get("hltbMain")
        out.append({"key": r["_k"], "title": r.get("title"), "platform": r.get("platform"),
                    "year": r.get("releaseYear"), "cover": le["cover"],
                    "metascore": le.get("metascore"),
                    "hltb": round(float(hltb), 1) if hltb else None,
                    "units": le.get("units") or None,
                    "owners": _owners_mid(le.get("owners")) if le.get("owners") else None})
    return out


def _hilo_daily() -> dict | None:
    return HILO.daily(_today(), _hilo_candidates)


@app.get("/api/hilo/daily")
def api_hilo_daily():
    """The first pair of today's deck: the open card with its number, the challenger
    without. Every later value arrives one guess at a time."""
    deck = _hilo_daily()
    if not deck:
        return {"ok": False, "reason": "no deck today"}
    return {"ok": True, **hilo_mod.Hilo.public(deck)}


@app.get("/api/hilo/round")
def api_hilo_round(seed: str, dim: str | None = None):
    """A practice deck: client seed, chosen (or any) dimension, memory only."""
    deck = HILO.round(seed, dim or "any", _hilo_candidates)
    if not deck:
        return {"ok": False, "reason": "no round for that seed"}
    return {"ok": True, **hilo_mod.Hilo.public(deck)}


class HiloGuess(BaseModel):
    n: int                        # which pair (0-based: challenger items[n+1] vs items[n])
    dir: str                      # "higher" | "lower"
    seed: str | None = None       # present on practice-deck guesses
    dim: str | None = None        # the practice deck's requested dimension ("any" included)


@app.post("/api/hilo/guess")
def api_hilo_guess(body: HiloGuess):
    """The verdict for one call, revealing exactly one number either way."""
    if body.dir not in ("higher", "lower"):
        return {"ok": False}
    deck = HILO.round(body.seed, body.dim or "any", _hilo_candidates) if body.seed else _hilo_daily()
    if not deck:
        return {"ok": False}
    return hilo_mod.Hilo.judge(deck, int(body.n), body.dir)


@app.get("/api/uploads")
def api_uploads():
    """{matchKey: {url, v}} for every hand-uploaded cover, so the grid and drawer can
    show it as the game's art — including games that never matched IGDB."""
    return SHELF.uploaded_covers()


@app.delete("/api/shelf/cover")
def api_shelf_upload_delete(key: str, user: dict = Depends(require_admin)):
    """Drop a manual upload, reverting to the auto-resolved cover."""
    return {"ok": SHELF.remove_cover(key)}


@app.get("/api/shelf/original")
def api_shelf_original(key: str):
    """The raw image the user uploaded — so the editor can reopen and re-adjust it."""
    got = SHELF.original(key)
    if got is None:
        return JSONResponse({"error": "no upload"}, status_code=404)
    data, ct = got
    return Response(content=data, media_type=ct,
                    headers={"Cache-Control": "no-store"})


# Level 6, not the default 9: 2-3x faster to compress for ~1-2% more bytes, which is the
# right trade for bodies built per request. The two hand-rolled byte caches above already
# chose 6 for the same reason.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
app.add_middleware(PerformanceMiddleware,
                   slow_ms=float(os.environ.get("GAMEDEX_SLOW_REQUEST_MS", "1000")))


@app.get("/api/health")
def health():
    if store.ready:
        return {"status": "ok"}
    snap = store.snapshot()
    return JSONResponse(
        status_code=503,
        content={"status": "loading", "lastError": snap["meta"]["lastError"]},
    )


# Rows change with the workbook or staged edits; metadata changes during backfills.
# Cache the compressed row prefix and a copyable compressor state. Finish a copy
# with current metadata, producing one standard gzip stream without recompressing rows.
# One cache per library, bounded: the owner's is the big one (~8 MB of JSON), and an
# account that hasn't asked lately can rebuild its own on the next request.
_DATA_TTL = 20.0
_DATA_CACHE_MAX = 32
_data_caches: "OrderedDict[str, dict]" = OrderedDict()
_data_response_lock = threading.Lock()


def _data_cache_for(key: str) -> dict:
    c = _data_caches.get(key)
    if c is None:
        c = {"ver": None, "rows_key": None, "ts": 0.0, "body": None, "etag": None,
             "rows": {"key": None, "body": None, "compressor": None}}
        _data_caches[key] = c
        while len(_data_caches) > _DATA_CACHE_MAX:
            _data_caches.popitem(last=False)
    else:
        _data_caches.move_to_end(key)
    return c


def _invalidate_library_caches(key: str) -> None:
    """Forget a library's memoized responses after a write that the cache keys can't see
    (an import replaces the base; an account deletion removes it)."""
    with _data_response_lock:
        _data_caches.pop(key, None)
    _recs.pop(key, None)


@app.get("/api/data")
def data(request: Request, user: dict | None = Depends(current_user)):
    lib = LIBS.for_user(user)
    with _data_response_lock:
        snap = lib.snapshot()
        if not lib.ready:
            return JSONResponse(
                status_code=503,
                content={"status": "loading", "meta": snap["meta"], "sheets": {}},
                headers={"Cache-Control": "private, no-cache", "Vary": "Cookie"},
            )
        ver = (
            snap["meta"].get("sourceHash"),
            enricher.change_count() if enricher else 0,
            catalogue.generation if catalogue else None,
        )
        # A staged write changes the rows without touching the workbook, so it gets its
        # own leg of the key — and it bypasses the TTL rather than riding it. The TTL is
        # there to stop a running backfill re-serialising 8 MB per request; an edit you
        # just made is not a statistic, and waiting 20s to see it is a bug.
        edver = lib.edits.version()
        rows_key = (ver[0], edver, id(snap["data"]))
        now = time.monotonic()
        c = _data_cache_for(lib.key)
        rc = c["rows"]
        if (c["body"] is not None and c["rows_key"] == rows_key
                and (c["ver"] == ver or now - c["ts"] < _DATA_TTL)):
            body, etag = c["body"], c["etag"]
        else:
            meta = dict(snap["meta"])
            meta["enrichment"] = enricher.stats() if enricher else {"enabled": False}
            # The catalogue's generation rides along here so the client can ask for
            # /api/catalogue?g=<generation> — a URL it can cache for a day (see api_catalogue).
            # It cannot learn the generation from the catalogue endpoint itself without
            # defeating the point of the cache key.
            meta["catalogue"] = catalogue.stats() if catalogue else {"enabled": False}
            # Rides along so the nav badge knows its unseen-alert count without a second
            # request — same reasoning as the catalogue generation above. The alerts are
            # the owner's (see api_translations), so nobody else gets a badge for them.
            tstats = translations.stats() if translations else {"enabled": False}
            if translations and not lib.is_owner:
                tstats = dict(tstats, alerts=0, unseen=0)
            meta["translations"] = tstats
            # How much of what you're looking at hasn't been keyed into the spreadsheet
            # yet — the badge on the pending-edits screen, and the public's "0".
            meta["edits"] = lib.edits.counts()
            if rc["key"] != rows_key:
                rows_json = json.dumps(snap["data"], separators=(",", ":"), ensure_ascii=False,
                                       allow_nan=False, default=str).encode("utf-8")
                compressor = zlib.compressobj(level=6, wbits=31)
                rows_body = compressor.compress(b'{"sheets":' + rows_json)
                rc.update(key=rows_key, body=rows_body, compressor=compressor)
            meta_json = json.dumps(meta, separators=(",", ":"), ensure_ascii=False,
                                   allow_nan=False, default=str).encode("utf-8")
            compressor = rc["compressor"].copy()
            body = (rc["body"]
                    + compressor.compress(b',"meta":' + meta_json + b'}') + compressor.flush())
            etag = '"d-%s"' % hashlib.sha256(body).hexdigest()
            c.update(ver=ver, rows_key=rows_key, ts=now, body=body, etag=etag)
        # The body depends on who is asking, so no shared cache may keep it, and a browser
        # must not answer one account's request with another's copy.
        headers = {"ETag": etag, "Cache-Control": "private, no-cache", "Vary": "Cookie"}
        # A repeat visit re-downloaded all 1.2 MB of this for want of five lines. The sheet
        # changes when the spreadsheet does — minutes to days apart — so the common case is a
        # 304 and no body at all.
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        # Pre-gzipped: declare it so the gzip middleware leaves it alone and the browser inflates
        # it transparently (every browser sends Accept-Encoding: gzip).
        return Response(content=body, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Content-Length": str(len(body)),
                                 **headers})


class KeyBatch(BaseModel):
    keys: list[str]


@app.post("/api/enrichment")
def enrichment_batch(batch: KeyBatch):
    if not enricher:
        return {"enabled": False, "items": {}, "pending": []}
    enricher.request(batch.keys)               # queue the on-screen ones first
    items, pending = enricher.get_light(batch.keys)
    return {"enabled": True, "items": items, "pending": pending, "stats": enricher.stats()}


# Whole-library map: cached, and cached ALREADY GZIPPED. Building the dict is cheap now
# (Enricher caches it), but serialising ~18 MB of JSON and gzipping it cost ~2s on EVERY
# request, holding a worker thread and a connection that long. Cache the finished gzip bytes,
# keyed on the same change-count + TTL the light map uses, so a steady library serves them
# instantly and a live backfill re-serialises at most once every 20s.
_enrich_all_cache: dict = {"ver": None, "ts": 0.0, "body": None, "etag": None}
_ENRICH_ALL_TTL = 20.0
_enrich_response_lock = threading.Lock()


@app.get("/api/enrichment/all")
def enrichment_all(request: Request):
    if not enricher:
        return {"enabled": False, "items": {}}
    with _enrich_response_lock:
        now = time.monotonic()
        ver = enricher.change_count()
        c = _enrich_all_cache
        if c["body"] is not None and (c["ver"] == ver or now - c["ts"] < _ENRICH_ALL_TTL):
            body, etag = c["body"], c["etag"]
        else:
            payload = {
                "enabled": True,
                "items": enricher.get_all_light(),
                # Games we looked up and found nothing for. Without this the UI cannot
                # distinguish "still resolving" from "resolved, no metadata", and shows a
                # loading skeleton forever on anything unmatchable.
                "noMatch": enricher.resolved_no_match(),
                "stats": enricher.stats(),
            }
            body = gzip.compress(json.dumps(payload, separators=(",", ":")).encode("utf-8"), 6, mtime=0)
            # Content-based, so process restarts cannot reuse a version for different data.
            etag = '"e-%s"' % hashlib.sha256(body).hexdigest()
            c.update(ver=ver, ts=now, body=body, etag=etag)
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-cache"})
        # Pre-gzipped: declare it so the gzip middleware leaves it alone and the browser inflates
        # it transparently (every browser sends Accept-Encoding: gzip).
        return Response(content=body, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Content-Length": str(len(body)),
                                 "ETag": etag, "Cache-Control": "no-cache"})


# Covers alone, pre-gzipped like its big sibling. Fetched from the document head (index.html)
# rather than from boot code, so it is in flight before the 41 shell scripts have even been
# parsed and is usually in hand before /api/data finishes. The whole-library map still comes,
# later and unhurried, for the facets and the model.
_covers_response_lock = threading.Lock()
_covers_cache: dict = {"ver": None, "ts": 0.0, "body": None, "etag": None}


@app.get("/api/covers")
def covers(request: Request):
    if not enricher:
        return {"enabled": False, "items": {}}
    with _covers_response_lock:
        now = time.monotonic()
        ver = enricher.change_count()
        c = _covers_cache
        if c["body"] is not None and (c["ver"] == ver or now - c["ts"] < _ENRICH_ALL_TTL):
            body, etag = c["body"], c["etag"]
        else:
            payload = {"enabled": True, "items": enricher.get_all_covers(),
                       "noMatch": enricher.resolved_no_match()}
            body = gzip.compress(json.dumps(payload, separators=(",", ":")).encode("utf-8"), 6)
            etag = '"c-%s"' % ver
            c.update(ver=ver, ts=now, body=body, etag=etag)
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-cache"})
        return Response(content=body, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Content-Length": str(len(body)),
                                 "ETag": etag, "Cache-Control": "no-cache"})


# Full IGDB detail for a bare IGDB id (a wishlisted game we don't own has no
# match-key record). A pure function of the crawl, so cache it; the map is small
# — only games whose wishlist drawer someone actually opened.
_igdb_detail_cache: dict = {}


@app.get("/api/enrichment/detail")
def enrichment_detail(key: str, igdb: int | None = None):
    if not enricher:
        return {"enabled": False, "status": "disabled", "detail": None}
    status, detail = enricher.get_detail(key)
    # No owned record, but the caller knows the IGDB id (a matched wishlist item)
    # — fetch the full detail by id so the drawer gets a summary, screenshots and
    # tags instead of just a cover.
    if detail is None and igdb:
        if igdb not in _igdb_detail_cache:
            try:
                _igdb_detail_cache[igdb] = _igdb.detail_by_id(igdb)
            except Exception:
                _igdb_detail_cache[igdb] = None
        detail = _igdb_detail_cache[igdb]
        if detail:
            status = "matched"
    return {"enabled": True, "status": status, "detail": detail,
            "hltb": enricher.get_secondary("hltb", key),
            "metacritic": enricher.get_secondary("metacritic", key),
            "gameye": enricher.get_secondary("gameye", key),
            "arcadedb": enricher.get_secondary("arcadedb", key),
            "vndb": enricher.get_secondary("vndb", key),
            "vgchartz": enricher.get_secondary("vgchartz", key),
            "thumby": enricher.get_secondary("thumby", key),
            "steamx": enricher.get_secondary("steamx", key),
            "speedrun": enricher.get_secondary("speedrun", key),
            "guides": enricher.get_secondary("guides", key),
            "cooptimus": enricher.get_secondary("cooptimus", key),
            # Both of these were being scraped, stored and then never sent anywhere: the
            # drawer simply never asked for them. Everything past the three light fields
            # each (the booklet's page count, the PDF, the HQ box wrap) was unreachable.
            "manuals": enricher.get_secondary("manuals", key),
            "gametdb": enricher.get_secondary("gametdb", key),
            "pcgw": enricher.get_secondary("pcgw", key),
            "wikidata": enricher.get_secondary("wikidata", key),
            "khinsider": enricher.get_secondary("khinsider", key)}


# The drawer's soundtrack player. Two lazy hops KHInsider forces on us, each cached process-
# wide so a second play is instant: an album's full tracklist (only fetched when you open a
# release that isn't the matched one), and a track's real CDN mp3 URL (the album page lists
# song pages, not audio files, so the direct url is one page deep — resolved only for tracks
# actually played). The audio itself the browser streams straight off the CDN, which serves
# range requests with no Referer check, so we redirect rather than proxy the bytes.
_khi_album_cache: dict = {}
_khi_audio_cache: dict = {}


@app.get("/api/khinsider/album")
def khinsider_album(slug: str):
    khi = _secondary.get("khinsider")
    if not khi:
        return JSONResponse(status_code=404, content={"error": "khinsider disabled"})
    if slug not in _khi_album_cache:
        try:
            _khi_album_cache[slug] = khi.album(slug)
        except Exception:
            _khi_album_cache[slug] = None
    rec = _khi_album_cache[slug]
    if not rec:
        return JSONResponse(status_code=404, content={"error": "no such album"})
    return rec


@app.get("/api/khinsider/audio")
def khinsider_audio(song: str):
    khi = _secondary.get("khinsider")
    if not khi:
        raise HTTPException(status_code=404, detail="khinsider disabled")
    if song not in _khi_audio_cache:
        try:
            _khi_audio_cache[song] = khi.resolve_audio(song)
        except Exception:
            _khi_audio_cache[song] = None
    url = _khi_audio_cache[song]
    if not url:
        raise HTTPException(status_code=404, detail="track unavailable")
    return RedirectResponse(url, status_code=302)


@app.get("/api/enrichment/stats")
def enrichment_stats():
    if not enricher:
        return {"enabled": False}
    return {"enabled": True, **enricher.stats()}


@app.get("/api/enrichment/health")
def enrichment_health():
    """Per-scraper status from the health checker (scraper_health.py)."""
    if not enricher:
        return {"enabled": False}
    return {"enabled": SCRAPER_HEALTH_ENABLED, "sources": enricher.health.snapshot()}


class Override(BaseModel):
    key: str
    url: str | None = None
    source: str = "igdb"
    remove: bool = False      # pin as "no match" instead of re-auto-matching


# IGN/GameSpot/Steam supply the *primary* metadata record, so mapping them
# writes to the same slot as IGDB.
_PRIMARY_FALLBACKS = ("ign", "steam", "gamespot", "launchbox", "keitai")


@app.post("/api/enrichment/override")
def enrichment_override(body: Override, user: dict = Depends(require_admin)):
    if not enricher:
        return JSONResponse(status_code=400, content={"error": "enrichment disabled"})
    src = body.source or "igdb"
    # A primary-metadata source (igdb or a fallback) occupies the igdb slot.
    slot = "igdb" if (src == "igdb" or src in _PRIMARY_FALLBACKS) else src

    if body.remove:                                   # pin as no match, don't re-match
        enricher.remove_source(slot, body.key)
        return {"status": "removed", "source": src}

    if src == "igdb":
        client = _igdb
    elif src in _PRIMARY_FALLBACKS:
        client = _fallback.client_for(src) if _fallback else None
    else:
        client = _secondary.get(src)
    if client is None or not hasattr(client, "override_from_url"):
        return JSONResponse(status_code=400, content={"error": f"source '{src}' can't be mapped"})

    if not body.url or not body.url.strip():          # clear → back to auto
        enricher.clear_source_override(slot, body.key)
        return {"status": "cleared", "source": src}
    meta = enricher.meta_for(body.key) or {}
    record = client.override_from_url(meta.get("title", ""), body.url)
    if not record:
        return JSONResponse(status_code=404, content={"error": "no match found for that URL"})
    enricher.set_source_override(slot, body.key, record)
    return {"status": "matched", "source": src, "record": record}


# Cached per library against its source hash and edit version: the answer only changes
# when the library does (or when enrichment fills in more similar-games lists, which the
# count catches, or when a new crawl brings in games the catalogue arm could vote for).
# Bounded, because every account has one.
_recs: dict = {}
_RECS_MAX = 64


@app.get("/api/recommendations")
def recommendations(lib=Depends(library_for)):
    """"Because you liked …" — see recommend.py. Two lists: `items` are games already in
    the backlog, `catalogue` are games that aren't on the sheet at all."""
    if not enricher or not lib.ready:
        return {"enabled": False, "items": []}
    snap = lib.snapshot()
    src_hash = (snap["meta"].get("sourceHash"), lib.edits.version())
    matched = enricher.stats().get("matched", 0)
    gen = catalogue.generation if catalogue else 0
    hit = _recs.get(lib.key)
    if hit and hit["hash"] == src_hash and hit["matched"] == matched and hit["gen"] == gen:
        return {"enabled": True, **hit["data"]}
    data = recommend.build(
        snap["data"].get("games", {}).get("rows", []),
        enricher.all_records(),
        enricher.normalize,
        catalogue=(catalogue.names() if catalogue and gen else None),
    )
    _recs.pop(lib.key, None)
    while len(_recs) >= _RECS_MAX:
        _recs.pop(next(iter(_recs)))
    _recs[lib.key] = {"hash": src_hash, "matched": matched, "gen": gen, "data": data}
    return {"enabled": True, **data}


# ---- Translation Watch ------------------------------------------------------
# Memoized like /api/recommendations: the payload only moves when a poll lands, the
# spreadsheet changes, or the sheet cross-reference is re-derived.
_tw_cache = {"hash": None, "polled": None, "data": None}


@app.get("/api/translations")
def api_translations(user: dict | None = Depends(current_user)):
    """Newly English-translated games. `alerts` are the ones the owner already owns: the
    watcher cross-references the owner's workbook, so other accounts get the feed alone."""
    if not translations:
        return {"enabled": False, "items": [], "alerts": []}
    if user is not None and not is_owner(user):
        # The owner's alerts are releases too; fold them into the feed, minus the link
        # to the owner's row.
        full = api_translations(None)
        moved = [{k: v for k, v in a.items() if k != "game"} for a in full.get("alerts", [])]
        counts = dict(full.get("counts") or {}, alerts=0, unseen=0)
        return {**full, "alerts": [], "items": moved + list(full.get("items", [])),
                "counts": counts}
    src_hash = store.snapshot()["meta"].get("sourceHash") if store.ready else None
    polled = translations._kv_int("polled_at", 0)
    if _tw_cache["data"] and _tw_cache["hash"] == src_hash and _tw_cache["polled"] == polled:
        return _tw_cache["data"]
    data = translations.payload()
    _tw_cache.update({"hash": src_hash, "polled": polled, "data": data})
    return data


@app.post("/api/translations/poll")
def api_translations_poll(user: dict = Depends(require_admin)):
    """Wake the watcher now instead of waiting out the poll interval."""
    if not translations:
        return JSONResponse(status_code=404, content={"error": "translations disabled"})
    translations.kick()
    return {"ok": True}


@app.post("/api/translations/seen")
def api_translations_seen(user: dict = Depends(require_admin)):
    """Clear the unseen-alert badge."""
    if not translations:
        return JSONResponse(status_code=404, content={"error": "translations disabled"})
    translations.mark_seen()
    _tw_cache["data"] = None
    return {"ok": True}


# Serialize and compress once per crawl generation, including concurrent cold requests.
_cat_payload = {"gen": None, "body": None}
_cat_response_lock = threading.Lock()


@app.get("/api/catalogue")
def api_catalogue(response: Response):
    """Every IGDB game worth ranking — and nothing about your spreadsheet.

    Deliberately sheet-unaware. The in-sheet/not-in-sheet join happens in the browser
    against the live enrichment map, for two reasons. It is the only copy that is never
    stale: enrichment lands asynchronously for minutes after boot, and a manual override
    can move a row from one IGDB id to another without changing any count this endpoint
    could cache against. And filtering here would be one-way — a game we excluded could
    never come BACK into the pool client-side, because it was never sent.

    The reward for that ignorance is that this response is a pure function of the crawl:
    identical for everyone all day, so ?g=<generation> makes it immutable and the service
    worker can keep it. It costs ~30% more rows than a filtered payload and buys a
    once-a-day download instead of a once-a-session one.

    `g` is a CACHE KEY, not a selector: it is ignored here, and the current generation is
    always what you get. There is no serving an old one — the client reads the generation
    off /api/data's meta.catalogue and asks for that URL, and the body says which
    generation it actually is regardless. A stale `g` therefore costs a wasted cache
    entry, never wrong data.
    """
    if not catalogue:
        return {"enabled": False, "games": []}
    with _cat_response_lock:
        gen = catalogue.generation
        if not gen:
            # Mid-first-crawl. Not an error — say so, and don't cache the emptiness.
            response.headers["Cache-Control"] = "no-store"
            return {"enabled": True, "ready": False, "games": []}
        if _cat_payload["gen"] != gen:
            _cat_payload.update(
                {"gen": gen, "body": gzip.compress(
                    json.dumps(catalogue.payload(), separators=(",", ":")).encode("utf-8"), 6, mtime=0)})
        return Response(
            content=_cat_payload["body"],
            media_type="application/json",
            # Immutable per generation: the URL carries it, so a new crawl is a new URL.
            headers={"Cache-Control": "public, max-age=86400, immutable",
                     "Content-Encoding": "gzip", "Content-Length": str(len(_cat_payload["body"]))},
        )


@app.get("/api/value-history")
def value_history(user: dict | None = Depends(current_user)):
    """Daily snapshots of the owner's collection value (see enrich.snapshot_value). Other
    accounts' libraries have no history yet, so they get the disabled shape."""
    if not enricher or (user is not None and not is_owner(user)):
        return {"enabled": False, "history": []}
    return {"enabled": True, "history": enricher.value_history()}


@app.post("/api/refresh")
def refresh(user: dict = Depends(require_admin)):
    """Eagerly re-check Dropbox now (instead of waiting for the poll interval)."""
    try:
        changed = store.refresh_once()
    except Exception as exc:
        return JSONResponse(status_code=502, content={"error": str(exc)})
    meta = dict(store.snapshot()["meta"])
    meta["enrichment"] = enricher.stats() if enricher else {"enabled": False}
    return {"changed": changed, "meta": meta}


# ---- the shell + social card, served with live numbers ---------------------
# index.html's meta description bakes in "14,752 games catalogued, 1,707
# beaten" — stats, and stats drift. Crawlers are the only readers of those
# strings (the SPA never displays them), and crawlers fetch "/" — so serve the
# shell through a route that substitutes the live counts, and leave the
# checked-in numbers as the fallback for a not-yet-ready store. App users are
# unaffected either way: the service worker precaches its own copy.
_index_cache = {"key": None, "html": None}


@app.get("/")
@app.get("/index.html")
def index_html():
    raw = (STATIC_DIR / "index.html").read_bytes()
    snap = store.snapshot()
    counts = (snap.get("meta") or {}).get("counts") or {}
    g, c = counts.get("games"), counts.get("completed")
    if g and c:
        key = (g, c)
        if _index_cache["key"] != key:
            html = re.sub(rb"[\d,]+ games cataloged",
                          f"{g:,} games cataloged".encode(), raw)
            html = re.sub(rb"[\d,]+ completed", f"{c:,} completed".encode(), html)
            _index_cache.update(key=key, html=html)
        raw = _index_cache["html"]
    return Response(content=raw, media_type="text/html",
                    headers={"Cache-Control": "no-cache"})


# The social card itself, drawn live (src/og.py): same URL the meta tags have
# always pointed at, so nothing else changes — this route simply outranks the
# static file below. Rendered at most once per day per sheet revision; any
# failure serves the checked-in card, which is a stale answer but never a
# broken unfurl.
_og_cache = {"key": None, "png": None}


@app.get("/og.png")
def og_png():
    try:
        snap = store.snapshot()
        key = (snap["meta"].get("sourceHash"), time.strftime("%Y-%m-%d"))
        if _og_cache["key"] != key:
            light = enricher.get_all_light() if enricher else {}
            _og_cache.update(key=key, png=og_mod.render_og(snap, light, IMG_CACHE))
        return Response(content=_og_cache["png"], media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})
    except Exception:
        logging.getLogger("gamedex").exception("og: render failed, serving the static card")
        return Response(content=(STATIC_DIR / "og.png").read_bytes(),
                        media_type="image/png",
                        headers={"Cache-Control": "no-cache"})


class RevalidatingStatic(StaticFiles):
    """The shell, served with `Cache-Control: no-cache`.

    Starlette's StaticFiles sends ETag + Last-Modified but no Cache-Control,
    which leaves any CDN in front of us free to invent a TTL. Cloudflare does
    exactly that on *.diemer.codes: it treats .js/.css as cacheable static and
    holds them at the edge for 4h by default. A deploy was therefore invisible
    there for hours — /api/* stayed fresh (never edge-cached) while app.js did
    not, which looks exactly like a half-applied release and is not something
    incognito or the service worker can clear, because the staleness lives at
    the edge rather than on the device.

    `no-cache` does not mean "don't store" — it means "revalidate before every
    reuse". Paired with the ETag above, that costs one 304 and makes a deploy
    land immediately on every host. The service worker, not the edge, is what
    makes this app fast offline, so letting Cloudflare hold the shell buys
    nothing. sw.js especially must never be edge-stale: it is the one file that
    bootstraps every future update.

    Long-lived assets keep their own immutable headers set at the /api/img and
    /api/manual handlers, which are unaffected by this.
    """

    async def get_response(self, path, scope):
        # Gate inside the static handler, after StaticFiles normalizes the path:
        # encoded/alternate URLs must not bypass authentication. Never cache the
        # gallery (including its script), even after a successful admin request.
        gallery = path in {"components.html", "components-gallery.js",
                           "components-gallery.css", "components-catalog.js"}
        viewer = current_user(Request(scope)) if gallery else None
        if gallery and (viewer is None or viewer["role"] != accounts_mod.ROLE_ADMIN):
            return JSONResponse({"detail": "authentication required"}, status_code=401,
                                headers={"Cache-Control": "private, no-store", "Vary": "Cookie"})
        if path == "components.html" and Request(scope).query_params.get("embedded") != "1":
            return RedirectResponse("/?tab=components", status_code=307,
                                    headers={"Cache-Control": "private, no-store", "Vary": "Cookie"})
        if path == "components-catalog.js":
            if scope["method"] not in {"GET", "HEAD"}:
                return await super().get_response(path, scope)
            script = await run_in_threadpool(catalogue_script, Path(self.directory))
            return Response(content="" if scope["method"] == "HEAD" else script,
                            media_type="application/javascript",
                            headers={"Cache-Control": "private, no-store", "Vary": "Cookie",
                                     "Content-Length": str(len(script.encode("utf-8")))})
        response = await super().get_response(path, scope)
        if gallery:
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["Vary"] = "Cookie"
        response.headers.setdefault("Cache-Control", "no-cache")
        return response


# Static UI last so /api/* wins. html=True serves index.html at "/".
app.mount("/", RevalidatingStatic(directory=str(STATIC_DIR), html=True), name="static")
