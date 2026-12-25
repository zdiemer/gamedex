"""The shelf: the physical games, as objects.

Everything here exists to answer one question — what does this game look like as a
box you could pick up? Four answers, in descending order of truth:

    upload a scan the owner supplied by hand. Always wins: it is us being corrected.
    ss     ScreenScraper's scans of the printed box, one image PER FACE — front,
           back and spine as separate photographs, region-tagged.
    wrap   a Cover Project scan of the real box, flattened: one image holding all
           three faces, which we slice.
    cover  no scan anywhere, but IGDB has the front. We make a spine from the art's
           dominant hue and a stand-in back.
    blank  nothing at all (a GP2X Wiz game). A plain case with the title on it.

Those tiers describe a GAME, but the faces are resolved one at a time — a game whose
only ScreenScraper media is the front still gets the Cover Project spine if it has
one, and a synthesised one if it doesn't. `face()` is that chain, in order.

The wrap scans are 3-6 MB and there are two thousand of them, so we do NOT fetch
them up front. `resolve_covers.py` and `resolve_screenscraper.py` have already
decided WHICH scan (and, for a wrap, which way up), offline; this module only
fetches when someone actually pulls that game off the shelf — or when the boot-time
warm pass gets there first — and keeps the pieces on disk forever after.
"""

from __future__ import annotations

import collections
import colorsys
import hashlib
import io
import json
import logging
import math
import re
import pathlib
import threading
import time

import requests
from PIL import Image, ImageFilter, ImageOps

import evercade
import spine_templates

from constants import BOT_UA
from platforms import platform_key, platform_of_match_key
from screenscraper import FACE_MEDIA, region_matches, region_prefs

log = logging.getLogger("gamedex.shelf")

_BLUR = ImageFilter.GaussianBlur(9)


def _hex(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

# Physical cases, in millimetres, for games with no scan to measure. Used only to
# give the fallback box a believable shape. Keyed by the sheet's platform name, one row
# per platform: other spellings fold in platform_key(), not here. A platform missing from
# this table silently gets a generic DVD case — which is how a fallback SNES box once
# came out portrait.
FALLBACK_CASE = {
    "SNES": (191, 133, 33),             # landscape (see TEMPLATE_ROT in tools/cp_wrap.py)
    "NES": (127, 178, 25),
    "Nintendo 64": (190, 133, 33),      # landscape, like the real box
    "Sega Genesis": (133, 184, 28),
    "Nintendo GameCube": (125, 175, 15),
    "Sega Dreamcast": (140, 190, 15),
    "PlayStation": (142, 125, 10),          # a real jewel case: landscape
    "Sega Saturn": (142, 125, 10),
    "3DO": (142, 125, 10),
    "PlayStation 2": (135, 190, 14),
    "Nintendo Wii": (135, 190, 14),
    "Xbox": (135, 190, 14),
    "Xbox 360": (135, 190, 14),
    "Nintendo Wii U": (135, 190, 14),
    "PlayStation 3": (135, 171, 14),
    "PlayStation 4": (135, 171, 14),
    "PlayStation 5": (135, 171, 14),
    "Xbox One": (135, 171, 14),
    "Xbox Series X|S": (135, 171, 14),
    "Nintendo Switch": (105, 170, 11),
    "Nintendo Switch 2": (105, 170, 11),
    "Nintendo 3DS": (122, 137, 12),
    "New Nintendo 3DS": (122, 137, 12),
    "Nintendo DS": (125, 137, 12),
    "PlayStation Vita": (105, 137, 12),
    "PlayStation Portable": (105, 170, 14),
    # A Game Boy box is SQUARE, and it was the one shape here that was simply invented:
    # 92x133 is a DVD case's proportions, so every Game Boy front was cropped by a third
    # to fit one. Their own art agrees — every box-2D for GB, GBC and GBA measures 1.000
    # (700x700, 400x400) and the spine strips measure d/h ≈ 0.14. A retail box protector
    # for these is sold as 125 x 125 x 23mm, so the depth sits between the two.
    "Game Boy": (125, 125, 20),
    "Game Boy Color": (125, 125, 20),
    "Game Boy Advance": (125, 125, 20),
}
DEFAULT_CASE = (135, 190, 14)


def case_mm(platform: str) -> tuple[int, int, int]:
    """This platform's real case, in millimetres, as (w, h, d).

    Takes any spelling platform_key() folds: the sheet's name, or the lowercased one a
    match key carries, so the box's shape can be looked up from a row or from its key.

    Read LIVE rather than out of a resolved manifest. data/screenscraper.json stores a
    `case` per game, but it is a copy of this table taken when the resolver ran — so a
    correction here (the Game Boy box is square, not a DVD case) would otherwise reach
    the fallback boxes and leave every ScreenScraper box wearing the old wrong shape
    until someone re-ran a tool that costs API quota."""
    return FALLBACK_CASE.get(platform_key(platform), DEFAULT_CASE)


FACES = ("front", "spine", "back")

# Bump when the CUTTING logic changes, so already-cached faces on the volume are
# thrown away and recut. Without this, a fix to how a box is sliced never reaches a
# box that was cut wrong the first time. (v3: on rotated templates the back turns the
# opposite way from the front, to cancel the 3D mirror on the back face.)
CUT_VERSION = "3"
# How many spines a platform with too few of its own is brought up to by borrowing (_lend).
LEND_TO = 16

# Bump when the UPLOAD slicing changes, to re-cut stored uploads from originals.
# (v2: honour EXIF orientation.)
UPLOAD_CUT_VERSION = "2"

# Bump when the ScreenScraper face BUILD changes, to re-fetch and rebuild them. Kept
# separate from CUT_VERSION so a change to how a Cover Project wrap is sliced doesn't
# throw away thousands of faces that cost an API quota to fetch. (v2: only the SPINE is
# ever turned — see _orient. A portrait regional printing was being laid on its side to
# look more like the platform's usual shape.) This costs a full re-crawl, which is the
# price of the stored faces being the pixels we serve: it resumes, it is polite, and the
# media next door are stamped separately so they are not thrown away with it.
SS_VERSION = "2"

# The physical medium — the cartridge, the game card, the printed disc — on its own
# version, for the same reason SS_VERSION is separate from CUT_VERSION: it is fetched
# by its own pass, and re-doing it must not throw away a box that cost quota to build.
MEDIA_VERSION = "1"

# Their cut-outs are not quite cut out: a third of them have a haze of near-zero alpha (1-12
# of 255) across what should be empty canvas. Invisible on its own — but the browser stacks a
# dozen or more masked layers to give a medium its thickness, the haze compounds through
# every one of them, and a disc came out of its case sitting in a grey square. It also kept
# the trim from finding the object, so a cartridge's side walls stood out past its edges.
# Anything at or below this is canvas, not object.
MEDIA_ALPHA_FLOOR = 12
# The stored media were cut before that; this cleans them where they lie, once (Shelf.
# clean_media), rather than re-fetching a thousand images against the daily quota.
MEDIA_CLEAN_VERSION = "1"

# How long a request for a MEDIUM will wait for one of the two fetch permits before
# giving up (see Shelf.media). Long enough to outlast a crawl's turn, short enough that
# a request thread is never really parked.
SS_DEMAND_WAIT = 8.0

# Cover Project's print templates, in millimetres: back | spine | front | height.
# Kept in step with tools/cp_wrap.py, which is what chose the template offline.
TEMPLATES = {
    "dvd":     (130, 14, 129, 183),
    "gc":      (124, 14, 124, 175),
    "snes":    (133, 33, 133, 191),
    "nes":     (127, 25, 127, 178),
    "genesis": (133, 28, 133, 184),
    "n64":     (133, 33, 133, 190),
    "switch":  (105, 11, 105, 170),
    "bluray":  (135, 14, 135, 171),
    "jewel":   (142, 10, 142, 125),
}


def _saturation(im: Image.Image) -> float:
    small = im.convert("RGB").resize((40, 40))
    return sum(colorsys.rgb_to_hls(r / 255, g / 255, b / 255)[2]
               for r, g, b in small.getdata()) / 1600


def _strip(im: Image.Image) -> Image.Image:
    """Land the scan as a horizontal back|spine|front strip.

    Some scans arrive portrait, and the direction to turn them is NOT constant: Super
    Metroid has the front at the top, Hades at the bottom. Turn both the same way and
    one comes out back-to-front. A front is art and a back is text and barcodes, so the
    saturated end is the front — and we want it on the right. This must stay identical
    to tools/resolve_covers.py, which measured the scan with the same rule.
    """
    if im.height <= im.width:
        return im
    cw = im.rotate(-90, expand=True)
    third = cw.width // 3
    left = _saturation(cw.crop((0, 0, third, cw.height)))
    right = _saturation(cw.crop((cw.width - third, 0, cw.width, cw.height)))
    return cw if right >= left else im.rotate(90, expand=True)


def _fetch_scan(url: str) -> Image.Image:
    """A full-resolution box wrap scan from a slow CDN, as a flat back|spine|front strip."""
    r = requests.get(url, timeout=120, headers={"User-Agent": BOT_UA})
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content))
    # These scans are 300-600 dpi. A 3366x2100 JPEG is 6 MB on the wire and TWENTY
    # ONE MEGABYTES decoded — and every crop and rotate copies it again. That OOM-
    # killed the pod at a 512Mi limit. draft() tells libjpeg to decode at a reduced
    # scale in the first place, which is free: we throw the detail away regardless,
    # since no face is ever shown above 600px.
    im.draft("RGB", (1700, 1700))
    return _strip(im.convert("RGB"))


def _spine_cols(im: Image.Image, template: str) -> tuple[int, int]:
    """Where the spine panel starts and ends across a flat wrap printed to `template`."""
    back_mm, spine_mm, front_mm, _ = TEMPLATES[template]
    total = back_mm + spine_mm + front_mm
    return round(im.width * back_mm / total), round(im.width * (back_mm + spine_mm) / total)


def dominant_hue(im: Image.Image) -> str:
    """The spine colour for a game with no scanned spine.

    The MEAN colour of box art is brown. Always. A box is one or two strong colours
    over a lot of dark, and averaging that gives you mud. So take the modal HUE of
    the pixels that actually carry colour, weighted by how colourful they are, and
    throw away the greys and the blacks that would otherwise win on volume alone.
    """
    small = im.convert("RGB").resize((60, 80))
    votes: dict[int, float] = collections.defaultdict(float)
    for r, g, b in small.getdata():
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if s < 0.25 or l < 0.12 or l > 0.92:
            continue
        votes[round(h * 24)] += s
    if not votes:
        return "#6E6E78"
    top = max(votes, key=votes.get)
    r, g, b = colorsys.hls_to_rgb((top % 24) / 24, 0.42, 0.55)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def _orient(im: Image.Image, want_ar: float) -> Image.Image:
    """Stand a SPINE up, if it arrived lying down.

    ScreenScraper photographs each face separately, which was supposed to mean no
    rotation question — and for the front and back it does. The SPINE of a
    landscape-box platform is the exception, and it is not a rare one: a SNES or N64
    spine comes back as a WIDE horizontal strip (400x57) because that is how it sits on
    the flattened box, while the 3D case's left wall is 33mm x 133mm — tall and thin.
    Painted as-is it is a smear.

    Nothing is guessed here. The face's true aspect is known from the case dimensions
    we already hold, so the only question is which of two orientations is closer to it,
    measured in log-ratio so that "twice as wide" and "half as wide" are the same size
    of wrong. Clockwise, because the strip's LEFT edge is the top of the spine: it puts
    the title at the top, the way a box reads on a shelf.

    THE SPINE ONLY, and that is the whole of v2. Run on the front as well, this asks
    "is this picture closer to the shape of the platform's case, or to its transpose?"
    — and a box that was genuinely printed the other way round answers wrongly. The
    Super Famicom Chrono Trigger box is PORTRAIT where the SNES one is landscape, so
    its front (275x500) was being turned on its side to look more like the table's
    191x133. A front and a back arrive upright; there is nothing here for them to gain
    and a real regional printing to lose."""
    ar = im.width / max(im.height, 1)
    if want_ar <= 0 or ar <= 0:
        return im
    as_is = abs(math.log(ar / want_ar))
    turned = abs(math.log((1 / ar) / want_ar))
    return im.rotate(-90, expand=True) if turned < as_is - 0.35 else im


def _manual_info(entry: dict, key: str) -> dict:
    """Whose printing a ScreenScraper manual is: their region code, and whether it is the
    copy you own (the box key ends in your sheet region). A US copy can be holding the only
    booklet they had, a German one, and the reader should say so before you open it."""
    region = (entry.get("manual") or {}).get("region", "")
    return {"region": region, "own": region_matches(region, key.rsplit("#", 1)[-1])}


class _NoArt(Exception):
    """This medium exists but isn't art. Not a failure — an ordinary absence, so it
    unwinds the build for one face without logging as though something broke."""


def _placeholder(im: Image.Image) -> bool:
    """Is this a chroma-key placeholder rather than a photograph of a box?

    ScreenScraper answers "we have no back for this game" with an IMAGE — a slab of
    pure #00FF00, two colours in the whole file, HTTP 200, correct aspect ratio. It is
    indistinguishable from real art to everything except the pixels, and roughly a
    quarter of the backs sampled were one. Shipped unchecked, the shelf grows green
    rectangles for backs, which is worse than the blurred-front stand-in it already
    knows how to make.

    Pure chroma green is the test, not "flat": a real box back can be nearly a single
    colour, but no printed box is 30% #00FF00 — that is a key colour, and even the
    green consoles are nowhere near it (the Xbox brand green is #107C10)."""
    small = im.convert("RGB").resize((32, 32), Image.NEAREST)
    green = sum(1 for r, g, b in small.getdata() if g > 200 and r < 60 and b < 60)
    return green > 32 * 32 * 0.30


def _clean_cutout(im: Image.Image) -> Image.Image:
    """Floor a cut-out's stray near-transparent alpha to nothing (MEDIA_ALPHA_FLOOR), then
    trim to the object. A soft edge keeps its gradient above the floor."""
    a = im.getchannel("A").point(lambda v: 0 if v <= MEDIA_ALPHA_FLOOR else v)
    im = im.copy()
    im.putalpha(a)
    box = a.getbbox()
    return im.crop(box) if box else im


def _hazy(im: Image.Image) -> bool:
    """Whether a stored cut-out still carries the haze _clean_cutout removes."""
    if im.mode != "RGBA":
        return False
    return any(im.getchannel("A").histogram()[1:MEDIA_ALPHA_FLOOR + 1])


def _save_cutout(im: Image.Image, path: pathlib.Path) -> None:
    """Write one physical medium — a cartridge, a card, a disc — keeping its ALPHA.

    That is the whole point of storing it differently from a face: their `support`
    render is the object cut out on a transparent background, and the transparency is
    what lets the browser mask its own silhouette and extrude it into a solid. Flattened
    to JPEG it is a rectangle with a black surround, which is a coaster again.

    WebP rather than PNG, and that is not a small detail: these are photographic renders
    with a soft edge, so a lossless PNG of one runs 200-550 KB where the same picture is
    20-80 KB here. It is one image on demand either way, but the box interior should not
    cost half a megabyte on a phone."""
    long = max(im.size)
    if long > 600:
        s = 600 / long
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))),
                       Image.LANCZOS)
    tmp = path.with_suffix(".tmp")
    im.save(tmp, "WEBP", quality=86, method=4)
    tmp.replace(path)


def _decode(raw: bytes, cap: int, mode: str = "RGB") -> Image.Image:
    """Decode an image we didn't choose the size of.

    `maxwidth` is a REQUEST, not a guarantee — a source that ignores it hands back a
    600 dpi scan, and a 3366x2100 JPEG is 21 MB decoded before a single crop copies it
    again. That is what OOM-killed this pod at a 512Mi limit (see _cut). draft() makes
    libjpeg decode at a reduced scale in the first place, which is free: no face is
    ever shown above 600px, so the detail is thrown away regardless."""
    im = Image.open(io.BytesIO(raw))
    im.draft("RGB", (cap, cap))       # a no-op on PNG, which is what the media arrives as
    return im.convert(mode)


def _save(im: Image.Image, path: pathlib.Path, quality: int = 84) -> None:
    """Write one finished face. 600px on the long edge is more than a 250px case can
    show, and turns a 6 MB scan into ~40 KB. Written to a temp name and renamed, so a
    reader never catches a half-written JPEG."""
    long = max(im.size)
    if long > 600:
        s = 600 / long
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))),
                       Image.LANCZOS)
    tmp = path.with_suffix(".tmp")
    im.save(tmp, "JPEG", quality=quality, optimize=True)
    tmp.replace(path)


def _derive(front: Image.Image, ch: float, cd: float) -> dict[str, Image.Image]:
    """The two faces you can honestly make out of a front cover alone.

    The spine is the art's dominant hue at the case's real depth-to-height ratio, so
    it sits in a row of spines at the right width and the right colour. The back is
    the front blurred and darkened — not a lie about what the back says, just a
    surface that reads as "the other side of this box" at a glance."""
    spine = Image.new("RGB", (max(8, round(front.height * cd / max(ch, 1))), front.height),
                      _hex(dominant_hue(front)))
    return {"spine": spine, "back": front.filter(_BLUR).point(lambda p: int(p * 0.42))}


# Where a fallback front came from, in the order we'd rather have it. GameTDB first: for a
# Nintendo disc it is the actual printed box, region and all.
_FRONT_SOURCES = (
    ("gtdbCover", "GameTDB"), ("coverUrl", None), ("vnCover", "VNDB"),
    ("adbCover", "Arcade DB"), ("vgcCover", "VGChartz"),
)


def _front(e: dict) -> tuple[str, str]:
    """(url, source name) for a real box front when IGDB has no cover for the game.

    Mirrors coverSrc() in static/enrich.js, minus the IGDB image id (which the shelf already handles
    separately as `cover`). Every one of these URLs was being fetched and stored already —
    the shelf just never knew how to read anything but an IGDB id, so it drew a grey slab.
    """
    for field, label in _FRONT_SOURCES:
        url = e.get(field)
        if url:
            # coverUrl is whatever primary fallback matched (IGN/Steam/LaunchBox/…); the
            # record's own `source` is the honest name for it.
            return url, (label or e.get("source") or "fallback")
    return "", ""


def _front_url(e: dict) -> str:
    return _front(e)[0]


def _region_code(region: str | None) -> str:
    return (region or "").upper()


def _ss_label(region: str | None) -> str:
    return "ScreenScraper" + (f" · {_region_code(region)}" if region else "")


def _cp_label(region: str | None) -> str:
    return "The Cover Project" + (f" · {_region_code(region)}" if region else "")


def _media_id(ref: dict) -> str:
    """A printing's id in a URL: their media name ("box-2D-side(eu)") folded to safe text."""
    return re.sub(r"[^a-z0-9]+", "-", (ref.get("media") or "").lower()).strip("-")


def _release_region_of(key: str) -> str:
    return key.rsplit("#", 1)[1] if "#" in key else ""


class Shelf:
    def __init__(self, resolved: dict, cache_dir: pathlib.Path,
                 screenscraper: dict | None = None, ss_client=None):
        self._wraps = resolved.get("wraps", {})
        self._hues = resolved.get("hues", {})
        # Wraps of games you don't own, per platform, for a platform with too few real
        # spines of its own to learn its printed one from. See _lend() and
        # tools/resolve_covers.py donors().
        self._donors = resolved.get("donors", {})
        self._dir = cache_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        # User uploads live in their OWN directory, so a CUT_VERSION cache-clear (which
        # only sweeps self._dir) never touches art someone chose by hand. They also take
        # priority over everything: a manual upload is the user correcting us.
        self._udir = cache_dir / "uploads"
        self._udir.mkdir(parents=True, exist_ok=True)
        self._umanifest = self._udir / "manifest.json"
        self._uploads = self._load_uploads()
        # One face at a time, chosen in the drawer's art slots (see set_pick).
        self._pmanifest = self._udir / "picks.json"
        self._picks = self._load_picks()
        # ScreenScraper faces get their own directory for the same reason, plus one of
        # their own: every file in it cost a request against a daily quota, so it must
        # survive a change to how Cover Project wraps are cut.
        # No credentials means no way to fetch any of it, and a row that CLAIMS real art
        # the server can't serve is worse than one that doesn't: the shelf would paint a
        # wall of black rectangles where the spines should be. Checked once, on `enabled`
        # rather than `usable()` — a quota spent halfway through the day must not retire
        # the thousands of faces already sitting on the volume.
        self._ssc = ss_client
        self._ss = (screenscraper or {}).get("games", {}) if (ss_client and ss_client.enabled) else {}
        # On-demand fetching is BOUNDED. /api/shelf/face runs in the request threadpool,
        # the shelf asks for every visible spine at once, and the client is rate-limited
        # to about one request a second — so an unbounded "fetch it when asked" parks
        # dozens of request threads in a queue and the whole app stops answering. Two at
        # a time, and anything past that is simply left to the warm pass, which will get
        # there on its own.
        self._ss_demand = threading.BoundedSemaphore(2)
        self._sdir = cache_dir / "screenscraper"
        self._sdir.mkdir(parents=True, exist_ok=True)
        # What each platform's spine looks like, learned from the real ones (see
        # spine_templates.py). Its own directory: it is derived from every other one, and
        # a sweep of the wrap cuts should not take it along.
        self._tdir = cache_dir / "spine-templates"
        self._tdir.mkdir(parents=True, exist_ok=True)
        self._tmeta: dict[str, dict] = {}
        for f in self._tdir.glob("*.json"):
            try:
                m = json.loads(f.read_text())
                self._tmeta[m["p"]] = m
            except Exception:
                pass
        self._tbusy = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self._invalidate_stale_cache()
        self._recut_uploads_if_stale()
        self._invalidate_stale_ss()
        self._invalidate_stale_media()
        # Games whose ScreenScraper art turned out to be unusable once fetched (their
        # "no image" placeholder, or a front that failed to decode). Loaded from the
        # volume so the knowledge survives a restart, and added to as the warm crawl
        # discovers more. rows() consults it, so this costs one set lookup per game
        # rather than a filesystem stat. AFTER _invalidate_stale_ss, which may have
        # just swept the markers along with everything else.
        #
        # Built from the KEYS, not from the filenames: safe-naming replaces '/' with
        # '_' and keys contain underscores of their own, so the mapping does not invert.
        self._ss_nofront = {k for k in self._ss
                            if (self._sdir / f"{k.replace('/', '_')}.nofront").exists()}

    def _recut_uploads_if_stale(self) -> None:
        """When the upload SLICING changes, re-cut every upload from its stored original
        so already-broken art fixes itself on deploy. (v2: honour EXIF orientation — a
        3DS wrap uploaded from a phone was sliced sideways into thin strips.)"""
        stamp = self._udir / ".upload-cut-version"
        if stamp.exists() and stamp.read_text().strip() == UPLOAD_CUT_VERSION:
            return
        n = 0
        for key, meta in list(self._uploads.items()):
            orig = self._udir / f"{key.replace('/', '_')}.orig"
            if not orig.exists():
                continue
            try:
                self.set_cover(key, orig.read_bytes(), kind=meta.get("kind", "wrap"),
                               platform="", rotate=meta.get("rotate", 0),
                               x1=meta.get("x1"), x2=meta.get("x2"), case=meta.get("case"),
                               face_rot=meta.get("faceRot", 0))
                n += 1
            except Exception as e:
                log.warning("re-cut upload %s: %s", key, e)
        stamp.write_text(UPLOAD_CUT_VERSION)
        if n:
            log.info("shelf: re-cut %d uploads (v%s)", n, UPLOAD_CUT_VERSION)

    def _load_uploads(self) -> dict:
        try:
            return json.loads(self._umanifest.read_text())
        except Exception:
            return {}

    def _save_uploads(self) -> None:
        tmp = self._umanifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._uploads))
        tmp.replace(self._umanifest)

    def _invalidate_stale_cache(self) -> None:
        """Drop the whole cut cache when the cutting logic changed, so a box that was
        sliced wrong the first time gets a fresh, correct cut instead of the old one."""
        stamp = self._dir / ".cut-version"
        if stamp.exists() and stamp.read_text().strip() == CUT_VERSION:
            return
        n = 0
        for f in self._dir.glob("*.jpg"):
            f.unlink(missing_ok=True)
            n += 1
        stamp.write_text(CUT_VERSION)
        if n:
            log.info("shelf: cut logic changed (v%s) — cleared %d cached faces", CUT_VERSION, n)

    def _restamp(self, stamp: pathlib.Path, version: str, markers: list[str], what: str,
                 skip: tuple[str, ...] = ()) -> None:
        """Order a ScreenScraper rebuild WITHOUT emptying the shelf first.

        The wrap cache above deletes its files, and can: they are re-cut from a CDN in
        seconds. These cost quota — thousands of rate-limited requests, an hour or more
        of crawling — and deleting them means every box on the shelf falls back to an
        IGDB cover until the crawl catches up, which is a worse shelf than the one the
        rebuild is fixing. So a rebuild only drops the `.done` STAMPS. The warm crawl
        then walks every game again and each face is overwritten in place, so nothing is
        ever missing: you keep the old picture right up until the new one lands.

        (The one thing this cannot fix is a file the new build would no longer write at
        all — a face that used to be synthesised and now isn't. Nothing has needed that;
        if something ever does, it wants a deliberate sweep of its own, not this.)"""
        if stamp.exists() and stamp.read_text().strip() == version:
            return
        n = 0
        for pat in markers:
            for f in self._sdir.glob(pat):
                if any(f.name.endswith(s) for s in skip):
                    continue
                f.unlink(missing_ok=True)
                n += 1
        stamp.write_text(version)
        if n:
            log.info("shelf: %s build changed (v%s) — %d games queued for a refresh",
                     what, version, n)

    def _invalidate_stale_ss(self) -> None:
        """The faces, on their own version. Only a change to how they are BUILT should
        bump SS_VERSION, never a change elsewhere in the cutting. `.nofront` goes too: a
        game we wrote off as having no usable front deserves to be asked again."""
        # `.media.done` is excluded by name: it is a separate fetch on a separate version,
        # and sweeping it here would re-spend quota on cartridges already sitting there.
        self._restamp(self._sdir / ".ss-version", SS_VERSION,
                      ["*.done", "*.nofront"], "screenscraper", skip=(".media.done",))

    def _invalidate_stale_media(self) -> None:
        """And the same for the cartridges and discs, on MEDIA_VERSION — so a change to
        how a medium is trimmed or stored re-fetches the media without touching a single
        box face."""
        self._restamp(self._sdir / ".media-version", MEDIA_VERSION,
                      ["*.media.done"], "screenscraper media")

    # ---------- what's on the shelf ----------

    def rows(self, games, enrichment) -> list[dict]:
        """The physical games, in the order a real shelf holds them: grouped by platform,
        alphabetical within each — which is how you'd actually find one."""
        out = []
        for g in games:
            if not g.get("owned"):
                continue
            if (g.get("format") or "").strip().lower() not in ("physical", "both"):
                continue                      # a digital game is not an object
            mk = g.get("_k")
            if not mk:
                continue                      # no match key: nothing to hang art off
            # The BOX is keyed by game AND region: title|platform|year collapses a US and
            # a Japanese copy into one entry, and owning Chrono Trigger on both SNES and
            # Super Famicom then put two Super Famicom boxes on the shelf.
            key = f"{mk}#{(g.get('releaseRegion') or '').strip()}"
            up = self._uploads.get(key)
            ss = self._ss.get(key)
            w = self._wraps.get(key)
            e = enrichment.get(mk) or {}
            picks = self.picks(key)
            if up:                            # a manual upload wins over everything
                case, src = up["case"], "upload"
            # A front is the whole claim: without one there is nothing to show and
            # nothing to derive the other faces from, so the game keeps whatever tier it
            # had. resolve_screenscraper.py never writes an entry like that, but rows()
            # is what decides whether the browser asks for faces, and it costs one
            # condition to not take the tool's word for it.
            elif (ss and key not in self._ss_nofront
                  and ((ss.get("faces") or {}).get("front") or ss.get("texture"))):
                # ScreenScraper photographs the faces separately, so unlike a wrap it
                # tells us nothing about the box's SHAPE. This is the STARTING shape —
                # the platform's real case — and the browser then fits the box to the
                # front art it actually receives (see shFitCase), which is the only
                # thing that knows how that particular printing was proportioned.
                mm = case_mm(g.get("platform"))
                case = {"w": mm[0], "h": mm[1], "d": mm[2]}
                src = "ss"
            elif w:
                case, src = w["case"], "wrap"
            else:
                mm = case_mm(g.get("platform"))
                case = {"w": mm[0], "h": mm[1], "d": mm[2]}
                src = "cover" if (e.get("cover") or _front_url(e)) else "blank"
            out.append({
                "k": key,                     # the box (per region)
                "mk": mk,                     # the game, for the detail card
                "t": g.get("title"),
                # The sheet's name for the platform, which every per-platform table in the
                # shelf UI (spines, media, the cover editor) is keyed by. See platforms.py.
                "p": platform_key(g.get("platform")),
                "series": g.get("franchise") or "",
                "year": g.get("releaseYear"),
                "done": bool(g.get("completed")),
                "case": case,
                "src": src,
                "region": (up or ss or w or {}).get("region") or "",
                "cover": e.get("cover"),      # IGDB image id, for the fallback front
                # …and a whole URL when IGDB has no art but another source does. A Wii disc
                # IGDB never matched still has a real, region-correct box front on GameTDB's
                # CDN — showing a grey slab instead of it was a choice we were making by
                # accident, because the shelf only ever understood an IGDB image id.
                "coverUrl": _front(e)[0],
                "coverFrom": "IGDB" if e.get("cover") else _front(e)[1],
                "hue": self._hues.get(key, "#6E6E78"),   # the spine when we have no scan
                "uv": self._uv(key),          # upload + picks version, for cache-busting the faces
                # Is the back a real photograph, or the front blurred? A wrap always
                # carries one; ScreenScraper carries one only when someone scanned it,
                # or when a full box texture came with the game.
                "backReal": (picks["back"]["from"] != "synth") if "back" in picks else bool(
                    up.get("back_is_real") if up else
                    (w or (ss and ("back" in ss.get("faces", {}) or ss.get("texture"))))),
                # Is the SPINE a real scan, or a strip of colour made up from the front?
                # A front-only upload and a ScreenScraper box with only its front scanned
                # get a hue spine, which on a shelf of two thousand is a slab with no title
                # on it; the browser draws the system's standard spine instead. Mirrors
                # face()'s order: the upload, then ScreenScraper's own scan or texture,
                # then the Cover Project wrap's panel.
                "spineReal": (picks["spine"]["from"] != "synth") if "spine" in picks else bool(
                    (up.get("kind") == "wrap") if up else
                    (src == "ss" and ("spine" in (ss.get("faces") or {}) or ss.get("texture") or w))
                    or src == "wrap"),
                # Faces chosen one at a time in the drawer's art slots: {face: source}. Any at
                # all means /api/shelf/face answers for this box, whatever its tier.
                "picks": {f: p["from"] for f, p in picks.items()},
                # Where the box art came from, for the card's badge. Only meaningful for
                # the real-art tiers; the fallback front reports itself via coverFrom.
                "artFrom": "ScreenScraper" if src == "ss" else "",
                # False when the box we found is a different printing from the one you
                # own — they had no US Sonic 2, so you are looking at the PAL box. Still
                # a real box, still worth showing, but the card should not imply it's
                # yours. Only ScreenScraper knows this; a wrap is region-matched by
                # resolve_covers.py before it is ever written.
                "regionOff": bool(src == "ss" and not ss.get("regionMatch", True)),
                # Is there a scan of the thing INSIDE the box — the cartridge, the game
                # card, the printed disc? Read off the manifest, not off the disk: the
                # image is fetched on demand behind /api/shelf/media, exactly like a
                # face, so this says "ask for it" rather than "it is already here".
                # Independent of `src`: a game wearing your own uploaded box art still
                # has ScreenScraper's cartridge sitting inside it.
                "media": bool(ss and ss.get("support")),
                # A ScreenScraper scan of the instruction booklet, and whose printing it is
                # ("us", "de"…): the reader falls back to it where the Internet Archive has no
                # manual, and says so when it is not your region's. Fetched on demand behind
                # /api/shelf/manual, like the medium.
                "ssManual": _manual_info(ss, key) if ss and ss.get("manual") else None,
                # the upload's own settings, so "Change art" can reopen and re-adjust it
                "upload": up and {"kind": up.get("kind"), "rotate": up.get("rotate", 0),
                                  "faceRot": up.get("faceRot", 0),
                                  "x1": up.get("x1"), "x2": up.get("x2"),
                                  "d": up.get("case", {}).get("d")},
            })
            # An Evercade box's spine is printed in its line's colour with its cartridge
            # number on it, and nothing scans it; the browser prints it from this.
            if out[-1]["p"] == "Evercade" and (c := evercade.cart(out[-1]["t"])):
                out[-1]["cart"] = c
        # Teach the shelf what each platform's printed spine looks like, from the boxes
        # whose spine is a real scan. In the background, and only where it's stale.
        real: dict[str, list[str]] = collections.defaultdict(list)
        bare: set[str] = set()                  # platforms with a box waiting for a template
        for r in out:
            if r["p"]:
                # every platform, even one with none of its own: it may borrow (_lend)
                ks = real[r["p"]]
                if r["spineReal"]:
                    ks.append(r["k"])
                else:
                    bare.add(r["p"])
        self._learn_spines(real, bare)
        # Sort titles the way a person alphabetises a shelf: ignore a leading article.
        def alpha(t):
            t = (t or "").lower()
            for a in ("the ", "a ", "an "):
                if t.startswith(a):
                    return t[len(a):]
            return t
        out.sort(key=lambda r: (r["p"] or "", alpha(r["t"])))
        return out

    # ---------- what a platform's printed spine looks like ----------

    @staticmethod
    def _tname(platform: str) -> str:
        # Platform names carry "|" and "/" ("Xbox Series X|S"); name the files by a hash.
        return hashlib.sha1(platform.encode()).hexdigest()[:16]

    def _real_spine_file(self, key: str) -> pathlib.Path | None:
        """The real spine scan of one box if it is already on the volume, in face()'s
        order. Never fetches: learning a template must not spend ScreenScraper's quota."""
        safe = key.replace("/", "_")
        up = self._uploads.get(key)
        for path in ((self._udir / f"{safe}.spine.jpg") if up and up.get("kind") == "wrap" else None,
                     (self._sdir / f"{safe}.spine.jpg") if key in self._ss else None,
                     (self._dir / f"{safe}.spine.jpg") if key in self._wraps else None):
            if path is not None and path.exists():
                return path
        return None

    def _lend(self, platform: str, own: int, bare: bool = True) -> list[dict]:
        """The donor wraps a platform borrows: none once its own real spines can teach it
        (MIN_SCANS), and otherwise enough to bring it to LEND_TO. Only that thin case: a
        platform that already learns from your boxes keeps a spine made of your boxes, and
        some archives print a platform differently from the box you own (Cover Project
        prints PS1 games onto DVD keepcases; your PS1 spines are jewel cases). And only
        when some box of yours would wear the template (`bare`): every Xbox and PS2 box on
        the shelf is already a real scan, and a template for them is downloads for nothing."""
        if own >= spine_templates.MIN_SCANS or not bare:
            return []
        return self._donors.get(platform, [])[:max(0, LEND_TO - own)]

    def _stale(self, platform: str, count: int, lent: int = 0) -> bool:
        m = self._tmeta.get(platform)
        if not m or m.get("v") != spine_templates.VERSION:
            return True
        if m.get("lent", 0) != lent:                 # borrowing more, fewer, or no longer
            return True
        # Relearn once a platform has gained a quarter more real spines than it was taught.
        return count >= max(m.get("seen", 0) * 1.25, m.get("seen", 0) + 5)

    def _learn_spines(self, real: dict[str, list[str]], bare: set[str] | None = None) -> None:
        todo = {}
        for p, ks in real.items():
            lend = self._lend(p, len(ks), bare is None or p in bare)
            if len(ks) + len(lend) >= spine_templates.MIN_SCANS and self._stale(p, len(ks), len(lend)):
                todo[p] = (ks, lend)
        if not todo or not self._tbusy.acquire(blocking=False):
            return

        def run():
            try:
                for p, (keys, lend) in sorted(todo.items()):
                    files = [f for f in map(self._real_spine_file, keys) if f][:spine_templates.MAX_SCANS * 2]
                    lent = [f for f in map(self._donor_spine, lend) if f]
                    files += lent
                    ims = []
                    for f in files:
                        try:
                            im = Image.open(f)
                            im.load()
                            ims.append(im)
                        except Exception:
                            continue
                    try:
                        got = spine_templates.learn(ims, register=bool(lend))
                    except Exception as e:
                        log.warning("spine template %s: %s", p, e)
                        continue
                    if not got and len(lent) < len(lend):
                        # The CDN didn't answer: that is not "no common printing". Leave it
                        # unlearned, and the next load asks again (what was cut is kept).
                        log.warning("shelf: spine template %s: %d of %d borrowed scans unreachable",
                                    p, len(lend) - len(lent), len(lend))
                        continue
                    name = self._tname(p)
                    meta = {"p": p, "v": spine_templates.VERSION, "seen": len(keys), "lent": len(lend)}
                    if got:
                        im, learned = got
                        _save(im, self._tdir / f"{name}.jpg", 90)
                        meta.update(learned)
                    else:
                        meta["none"] = True             # no common printing: don't retry each load
                    tmp = self._tdir / f"{name}.json.tmp"
                    tmp.write_text(json.dumps(meta))
                    tmp.replace(self._tdir / f"{name}.json")
                    self._tmeta[p] = meta
                    log.info("shelf: spine template %s from %d scans%s%s", p, len(ims),
                             f" ({len(lend)} borrowed)" if lend else "",
                             "" if got else " (no common printing)")
            finally:
                self._tbusy.release()

        threading.Thread(target=run, name="shelf-spines", daemon=True).start()

    def _donor_spine(self, d: dict) -> pathlib.Path | None:
        """A donor wrap's spine, cut once and kept; the scan itself is thrown away."""
        f = self._tdir / "lent" / f"{hashlib.sha1(d['url'].encode()).hexdigest()[:16]}.jpg"
        if f.exists():
            return f
        try:
            im = _fetch_scan(d["url"])
            x1, x2 = _spine_cols(im, d["template"])
            f.parent.mkdir(exist_ok=True)
            _save(im.crop((x1, 0, x2, im.height)), f, 88)
            return f
        except Exception as e:
            log.warning("shelf: donor spine %s: %s", d.get("url"), e)
            return None

    def spine_templates(self) -> dict[str, dict]:
        """Every learned template, for the shelf payload: where its printed bands end and
        what its body is. `v` changes whenever it is relearned, for the image's URL."""
        out = {}
        for p, m in self._tmeta.items():
            if m.get("none") or "top" not in m:
                continue
            out[p] = {"v": f'{m["v"]}.{m.get("n", 0)}.{m.get("seen", 0)}',
                      **{k: m[k] for k in ("top", "bottom", "body", "base", "ink")}}
        return out

    def spine_template(self, platform: str) -> bytes | None:
        m = self._tmeta.get(platform)
        if not m or m.get("none"):
            return None
        f = self._tdir / f"{self._tname(platform)}.jpg"
        return f.read_bytes() if f.exists() else None

    # ---------- the faces ----------

    def warm(self, delay: float = 0) -> None:
        """Cut every wrap we haven't cut yet, in the background, at boot.

        The shelf asks for 165 spines the moment it opens. Cutting them lazily means
        165 cold requests, each of which downloads a 3-6 MB scan first — so the shelf
        paints black rectangles and fills in over the next several minutes. Do it once,
        up front, and every visit afterwards is served off the volume."""
        todo = [k for k in self._wraps
                if not (self._dir / f"{k.replace('/', '_')}.spine.jpg").exists()]
        if not todo:
            log.info("shelf: all %d wraps already cut", len(self._wraps))
            return

        def run():
            if delay:
                time.sleep(delay)              # let the parse + backfills finish first
            # Strictly serial. This runs in the background and nobody is waiting on it,
            # so there is nothing to buy with concurrency except peak memory — and peak
            # memory is exactly what killed the pod. It is also politer to their CDN.
            for n, k in enumerate(todo, 1):
                self.face(k, "spine")          # _cut writes all three faces at once
                if n % 25 == 0:
                    log.info("shelf: cut %d/%d wraps", n, len(todo))
            log.info("shelf: %d wraps cut and cached", len(todo))

        threading.Thread(target=run, name="shelf-warm", daemon=True).start()

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def face(self, key: str, face: str) -> bytes | None:
        """One face of one box, best available source first. Fetched and cut the first
        time it's asked for, then read off disk forever. Two people pulling the same
        game at once cut it once.

        The chain is per FACE, not per game, and the order is the order of truth:

            1. the owner's own upload          — us being corrected
            2. a ScreenScraper photograph      — that face, actually scanned
            3. the Cover Project wrap's panel  — that face, cut out of a flat scan
            4. a face synthesised from the front (hue spine, blurred back)

        3 sits above 4 deliberately: a game whose only ScreenScraper media is the box
        front still has a REAL spine if Cover Project scanned its wrap, and a real
        spine beats a coloured rectangle every time."""
        if face not in FACES:
            return None
        safe = key.replace("/", "_")
        # A face picked by hand in the art slots beats everything, a whole-box upload too:
        # it is the most specific correction there is.
        picked = self._udir / f"{safe}.{face}.pick.jpg"
        if key in self._picks and picked.exists():
            return picked.read_bytes()
        # A manual upload overrides everything auto-resolved, so it's checked first — except
        # the spine and back a FRONT-only upload made up from its front, once a different
        # front has been picked: those would be the old front's colour.
        up_entry = self._uploads.get(key)
        if up_entry and not (face != "front" and up_entry.get("kind") == "front"
                             and "front" in self.picks(key)):
            up = self._udir / f"{safe}.{face}.jpg"
            if up.exists():
                return up.read_bytes()

        gen = None
        if key in self._ss:
            # The file we already have wins over rebuilding it. During a refresh (see
            # _restamp) every stamp is gone but every face is still there, and asking the
            # API again to re-learn what is sitting on the disk would park this request
            # thread behind a rate limiter for a picture it could have served instantly.
            # The warm crawl is what refreshes these; a request only ever fills a gap.
            real = self._sdir / f"{safe}.{face}.jpg"
            if real.exists():
                return real.read_bytes()
            self._ss_build(key, safe)
            if real.exists():
                return real.read_bytes()
            gen = self._sdir / f"{safe}.{face}.gen.jpg"

        if key in self._wraps:
            path = self._dir / f"{safe}.{face}.jpg"
            if not path.exists():
                with self._lock(key):
                    if not path.exists():      # someone else may have done it while we waited
                        try:
                            self._cut(key, safe)
                        except Exception as e:
                            log.warning("wrap %s: %s", key, e)
            if path.exists():
                return path.read_bytes()

        # Made up from a picked front, which beats one made up from the front it replaced.
        pgen = self._udir / f"{safe}.{face}.pickgen.jpg"
        if pgen.exists() and "front" in self.picks(key):
            return pgen.read_bytes()
        return gen.read_bytes() if gen and gen.exists() else None

    # ---------- ScreenScraper faces ----------

    def _ss_build(self, key: str, safe: str, blocking: bool = False, wait: float = 0) -> None:
        """Fetch this game's ScreenScraper faces once, then never again.

        Guarded by a `.done` stamp rather than by "does the file exist", because the
        common case is a game with a front and NOTHING else: without a stamp, every
        request for its back would hit their API again to rediscover that there isn't
        one. A quota failure deliberately leaves the stamp unwritten, so tomorrow's
        boot picks the game back up where this one gave out.

        `blocking` is the warm pass, which is alone and in no hurry. A request handler
        calls this without it and gives up rather than queue: the face it wanted comes
        back on the next page load, once the warm pass has been past."""
        done = self._sdir / f"{safe}.done"
        if done.exists() or not (self._ssc and self._ssc.usable()):
            return
        got = (self._ss_demand.acquire(timeout=wait) if wait
               else self._ss_demand.acquire(blocking=blocking))
        if not got:
            return
        try:
            with self._lock(key):
                if done.exists():
                    return
                try:
                    self._ss_fetch(key, safe)
                except Exception as e:
                    # QuotaExceeded lands here too, and must NOT stamp: the game has not
                    # been resolved, it has been postponed.
                    log.warning("screenscraper %s: %s", key, e)
                    return
                done.write_text("1")
        finally:
            self._ss_demand.release()

    def _ss_fetch(self, key: str, safe: str) -> None:
        entry = self._ss[key]
        # The case comes from the live table, via the platform spelled inside the match
        # key ("<title>|<platform>|<year>#<region>"), and only falls back to the copy the
        # resolver stored. Same reason as rows(): a corrected shape has to reach a box
        # whose manifest entry was written months ago.
        plat = platform_of_match_key(key)
        stored = entry.get("case") or {}
        mm = (case_mm(plat) if platform_key(plat) in FALLBACK_CASE else
              (stored.get("w") or DEFAULT_CASE[0], stored.get("h") or DEFAULT_CASE[1],
               stored.get("d") or DEFAULT_CASE[2]))
        cw, ch, cd = float(mm[0]), float(mm[1]), float(mm[2])

        got: dict[str, Image.Image] = {}
        for name in FACES:
            ref = (entry.get("faces") or {}).get(name)
            if not ref:
                continue
            raw = self._ssc.fetch(ref, max_px=900)
            if raw:
                try:
                    im = _decode(raw, 1000)
                    if _placeholder(im):
                        continue           # their "no image" image; let the chain fill it
                    got[name] = _orient(im, cd / max(ch, 1)) if name == "spine" else im
                except Exception as e:
                    log.warning("screenscraper %s %s: %s", key, name, e)

        # A full box TEXTURE is the same thing a Cover Project scan is: back|spine|front
        # flattened into one image. It only gets fetched when a face is still missing,
        # and it only fills the missing ones — a photograph of a face beats a slice of a
        # texture, which may have been trimmed or padded to make a 3D box render.
        if entry.get("texture") and any(n not in got for n in FACES):
            raw = self._ssc.fetch(entry["texture"], max_px=1800)
            if raw:
                try:
                    im = _strip(_decode(raw, 1800))
                    if _placeholder(im):
                        # Expected, and common — a placeholder texture is just this game
                        # not having one. Raising here logged it at WARNING, which turned
                        # an ordinary miss into hundreds of lines of alarm during the warm
                        # crawl and buried the failures that do matter.
                        raise _NoArt
                    total = 2 * cw + cd
                    x1 = round(im.width * cw / total)
                    x2 = round(im.width * (cw + cd) / total)
                    panels = {"back": im.crop((0, 0, x1, im.height)),
                              "spine": im.crop((x1, 0, x2, im.height)),
                              "front": im.crop((x2, 0, im.width, im.height))}
                    for name, panel in panels.items():
                        got.setdefault(name, panel)
                except _NoArt:
                    pass
                except Exception as e:
                    log.warning("screenscraper %s texture: %s", key, e)

        if "front" not in got:
            # Without a front there is nothing to build a box out of and nothing to
            # derive the others from. Remember it, so rows() stops offering this game
            # as one with real art — otherwise the shelf asks for a front that will
            # never come and paints a broken image where the box should be. Measured at
            # 0 of 48, but the cost of being wrong is visible and the fix is a set.
            (self._sdir / f"{safe}.nofront").write_text("1")
            self._ss_nofront.add(key)
            return
        for name, im in got.items():
            _save(im, self._sdir / f"{safe}.{name}.jpg", 84)
        # `.gen` marks a face we made up. face() reaches for it only after the Cover
        # Project wrap has had its turn, so a real panel always wins over a fake one.
        for name, im in _derive(got["front"], ch, cd).items():
            if name not in got:
                _save(im, self._sdir / f"{safe}.{name}.gen.jpg", 82)

    # ---------- what is inside the box ----------

    def media(self, key: str) -> bytes | None:
        """The physical medium of one game — the cartridge, the game card, the printed
        disc — as ScreenScraper rendered it: the whole object, cut out, on transparency.

        Same contract as face(): fetched on first ask, then read off the volume forever,
        and a 404 until the warm pass has been past. Kept apart from the box faces on
        purpose — a game can have a cartridge scan and no box art, or the reverse, and
        neither absence should cost the other a fetch.

        This one WAITS for its turn, unlike a face. A face request is one of dozens the
        shelf fires at once, so giving up instantly is the only way it can behave; a
        medium is one image, asked for because someone just opened one box, and while
        the two warm crawls are running they hold both fetch permits nearly all the
        time — so "give up instantly" means "the cartridge you asked for never arrives
        until the crawl happens to reach it, an hour from now". A permit frees every
        second or two, so a short wait almost always gets one."""
        if key not in self._ss:
            return None
        safe = key.replace("/", "_")
        path = self._sdir / f"{safe}.media.webp"
        if not path.exists():
            self._ss_media_build(key, safe, wait=SS_DEMAND_WAIT)
        return path.read_bytes() if path.exists() else None

    # ---------- the manual ----------

    def manual_keys(self, mk: str) -> list[dict]:
        """Every box of this game with a ScreenScraper manual: [{key, region}], for the
        drawer, which knows the game but not which box. Usually one; a game owned in two
        regions can have two."""
        prefix = mk + "#"
        return [{"key": k, **_manual_info(e, k)}
                for k, e in self._ss.items() if k.startswith(prefix) and e.get("manual")]

    def manual(self, key: str) -> bytes | None:
        """The instruction booklet ScreenScraper has for this box, as a PDF.

        Same contract as media(): fetched the first time someone opens it, then read off the
        volume forever, waiting a moment for a fetch permit rather than giving up. There is no
        warm crawl. A booklet is megabytes rather than kilobytes and is opened one at a time,
        so fetching all of them up front would spend the day's quota on manuals nobody reads."""
        entry = self._ss.get(key) or {}
        if not entry.get("manual"):
            return None
        safe = key.replace("/", "_")
        path = self._sdir / f"{safe}.manual.pdf"
        if not path.exists():
            self._ss_manual_build(key, safe, wait=SS_DEMAND_WAIT)
        return path.read_bytes() if path.exists() else None

    def _ss_manual_build(self, key: str, safe: str, wait: float = 0) -> None:
        """Fetch one booklet, once. Stamped on its own `.manual.done`, so a manual their
        server can't produce is asked about exactly once; a spent quota is not stamped, so
        it is tried again tomorrow."""
        ref = (self._ss.get(key) or {}).get("manual")
        done = self._sdir / f"{safe}.manual.done"
        if not ref or done.exists() or not (self._ssc and self._ssc.usable()):
            return
        if not self._ss_demand.acquire(timeout=wait):
            return
        try:
            with self._lock(key + "\x00manual"):
                if done.exists():
                    return
                try:
                    pdf = self._ssc.fetch_pdf(ref)
                except Exception as e:
                    # QuotaExceeded included: postponed, not resolved, so no stamp.
                    log.warning("screenscraper manual %s: %s", key, e)
                    return
                if pdf:
                    self._sdir.mkdir(parents=True, exist_ok=True)
                    tmp = self._sdir / f"{safe}.manual.pdf.part"
                    tmp.write_bytes(pdf)
                    tmp.replace(self._sdir / f"{safe}.manual.pdf")
                done.write_text("1")
        finally:
            self._ss_demand.release()

    def _ss_media_build(self, key: str, safe: str, blocking: bool = False,
                        wait: float = 0) -> None:
        """Fetch this game's medium once, then never again. Stamped like the faces, on
        its own `.media.done`, so a game with no usable support image is asked about
        exactly once rather than on every request for it.

        Its own lock name, too: a request waiting on the medium must not queue behind
        the same game's box build (three faces plus a texture), which is a much longer
        job than the one it came for."""
        entry = self._ss.get(key) or {}
        ref = entry.get("support")
        done = self._sdir / f"{safe}.media.done"
        if not ref or done.exists() or not (self._ssc and self._ssc.usable()):
            return
        got = (self._ss_demand.acquire(timeout=wait) if wait
               else self._ss_demand.acquire(blocking=blocking))
        if not got:
            return
        try:
            with self._lock(key + "\x00media"):
                if done.exists():
                    return
                try:
                    raw = self._ssc.fetch(ref, max_px=700)
                    if raw:
                        im = _decode(raw, 800, "RGBA")
                        # Their "no image" answer is an image (see _placeholder), and it
                        # arrives here too — a slab of chroma green where a cartridge
                        # should be. Judged on the flattened pixels, since the check is
                        # about colour and the alpha is what we are keeping.
                        if _placeholder(im.convert("RGB")):
                            raise _NoArt
                        # Trim the transparent margin. The object is what we extrude, and
                        # a canvas with 40px of nothing down one side extrudes that empty
                        # strip too — the medium ends up floating off-centre in its box.
                        # Cleaned of its alpha haze first, or there is no margin to find.
                        _save_cutout(_clean_cutout(im), self._sdir / f"{safe}.media.webp")
                except _NoArt:
                    pass
                except Exception as e:
                    # QuotaExceeded included: postponed, not resolved, so no stamp.
                    log.warning("screenscraper media %s: %s", key, e)
                    return
                done.write_text("1")
        finally:
            self._ss_demand.release()

    def clean_media(self) -> int:
        """Clean the alpha haze out of every stored medium cut before MEDIA_ALPHA_FLOOR,
        in place and once (stamped `.media-clean`). Local work only — no fetch, no quota —
        and only the hazy files are rewritten. Each one is swapped in atomically and under
        that game's media lock, so a request mid-sweep gets the old file or the new one."""
        stamp = self._sdir / ".media-clean"
        if not self._sdir.is_dir() or (stamp.exists()
                                        and stamp.read_text().strip() == MEDIA_CLEAN_VERSION):
            return 0
        n = 0
        keys = {k.replace("/", "_"): k for k in self._ss}   # the lock is on the real key
        for f in sorted(self._sdir.glob("*.media.webp")):
            safe = f.name[: -len(".media.webp")]
            key = keys.get(safe, safe)
            try:
                with self._lock(key + "\x00media"):
                    with Image.open(f) as im:
                        if not _hazy(im):
                            continue
                        im = _clean_cutout(im.convert("RGBA"))
                    _save_cutout(im, f)
                    n += 1
            except Exception as e:
                log.warning("shelf: cleaning medium %s: %s", f.name, e)
        stamp.write_text(MEDIA_CLEAN_VERSION)
        if n:
            log.info("shelf: cleaned the alpha haze off %d stored media", n)
        return n

    def warm_media(self, delay: float = 0) -> None:
        """Fetch every cartridge and disc we haven't got yet, in the background.

        A second crawl in the shape of warm_screenscraper's, and separate from it for
        the same reason `.media.done` is separate from `.done`: this one is additive —
        it was switched on long after the boxes were cached — so folding it in would
        have meant re-fetching thousands of faces we already hold to reach the media
        sitting next to them."""
        # The stored ones first, on their own thread: local, quick, and wanted whether or not
        # there is any quota (or a ScreenScraper account) to fetch new ones with.
        threading.Thread(target=self.clean_media, name="shelf-clean-media", daemon=True).start()
        if not (self._ssc and self._ssc.enabled):
            return
        todo = [k for k, e in self._ss.items()
                if e.get("support")
                and not (self._sdir / f"{k.replace('/', '_')}.media.done").exists()]
        if not todo:
            log.info("shelf: all %d screenscraper media already fetched",
                     sum(1 for e in self._ss.values() if e.get("support")))
            return

        def run():
            if delay:
                time.sleep(delay)
            for n, k in enumerate(todo, 1):
                if not self._ssc.usable():
                    log.info("shelf: screenscraper quota spent — media stopped at %d/%d, "
                             "resuming on the next boot", n, len(todo))
                    return
                self._ss_media_build(k, k.replace("/", "_"), blocking=True)
                if n % 50 == 0:
                    log.info("shelf: fetched %d/%d screenscraper media", n, len(todo))
            log.info("shelf: %d screenscraper media fetched and cached", len(todo))

        threading.Thread(target=run, name="shelf-warm-media", daemon=True).start()

    def warm_screenscraper(self, delay: float = 0) -> None:
        """Fetch every ScreenScraper box we haven't fetched yet, in the background.

        This is not the same shape of problem as warming the wraps. There are ~175
        wraps and they come off a CDN with no quota; there are thousands of these and
        every one costs requests against a daily ceiling. So it runs strictly serially
        behind the client's rate limiter, stops the moment the quota says stop, and is
        resumable by construction — the `.done` stamps mean the next boot starts where
        this one stopped rather than at the beginning.

        It has to happen eventually, though, and it may as well be now: the shelf shows
        a SPINE for every game with real art, so the first person to scroll the shelf
        would otherwise trigger a thousand cold fetches at once."""
        if not (self._ssc and self._ssc.enabled):
            return
        todo = [k for k in self._ss if not (self._sdir / f"{k.replace('/', '_')}.done").exists()]
        if not todo:
            log.info("shelf: all %d screenscraper boxes already fetched", len(self._ss))
            return

        def run():
            if delay:
                time.sleep(delay)
            for n, k in enumerate(todo, 1):
                if not self._ssc.usable():
                    log.info("shelf: screenscraper quota spent — stopped at %d/%d, "
                             "resuming on the next boot", n, len(todo))
                    return
                self._ss_build(k, k.replace("/", "_"), blocking=True)
                if n % 50 == 0:
                    log.info("shelf: fetched %d/%d screenscraper boxes", n, len(todo))
            log.info("shelf: %d screenscraper boxes fetched and cached", len(todo))

        threading.Thread(target=run, name="shelf-warm-ss", daemon=True).start()

    # ---------- manual uploads ----------

    def upload_front(self, mk: str) -> bytes | None:
        """The front of the owner's own upload for a match key (any region, the same one
        uploaded_covers picks), or None. The per-game share card (og.py) draws it."""
        for key in [*self._uploads, *(k for k in self._picks if "front" in self.picks(k))]:
            if key.rsplit("#", 1)[0] == mk:
                return self.face(key, "front")
        return None

    def uploaded_covers(self) -> dict:
        """{matchKey: {"url": front-face URL, "v": version}} for every manual upload —
        so the grid and drawer can show hand-supplied art as the game's cover, not just
        the shelf. Keyed by match key alone (region dropped); first region wins."""
        from urllib.parse import quote
        out = {}
        # A front picked in the art slots is the game's cover the same way an upload is,
        # and comes first: it is the newer, more specific choice.
        fronts = [k for k in self._picks if "front" in self.picks(k)]
        for key in [*fronts, *self._uploads]:
            mk = key.rsplit("#", 1)[0]
            if mk in out:
                continue
            v = self._uv(key) or 1
            # Key in the QUERY string (see api_shelf_face) — a slash in the platform
            # would break a path segment. quote_via keeps it encoded for the value.
            out[mk] = {"url": f"/api/shelf/face?key={quote(key, safe='')}&face=front&v={v}",
                       "v": v}
        return out

    def set_cover(self, key: str, data: bytes, kind: str, platform: str,
                  rotate: int = 0, x1: float | None = None, x2: float | None = None,
                  case: dict | None = None, face_rot: int = 0,
                  crop: dict | None = None) -> dict:
        """Store a user-supplied cover for one game, as three cached faces.

        The shape of the box comes from the IMAGE and the user, not a per-platform table
        (which got a Game Boy box a Blu-ray shape). The editor derives everything and
        passes it in:
          case   — the box's real proportions {w,h,d} in mm; the FRONT face aspect is the
                   uploaded image's own aspect, so nothing is squashed to a template.
          x1,x2  — for a wrap, the spine boundaries as FRACTIONS of width (0..1), which
                   the user drags to line up with their scan. Back is [0,x1], spine
                   [x1,x2], front [x2,1].

        `rotate` (0/90/180/270) is applied to the WHOLE image first, so the user can
        straighten a sideways scan — which is why uploads never need the per-face
        rotation the Cover Project scans do."""
        if kind not in ("wrap", "front"):
            raise ValueError("kind must be 'wrap' or 'front'")
        im = Image.open(io.BytesIO(data))
        # Honour EXIF orientation. A phone photo (or a re-saved scan) can carry an
        # orientation flag that the browser applies automatically — so the editor showed
        # it upright and the guides were placed on that — but PIL does NOT apply it by
        # default, so the server was slicing the raw sideways pixels into thin strips
        # (the "3DS box wrapped vertically" bug). Bake the orientation in, then the
        # server and the editor agree.
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max(im.size) > 2400:                            # sanity cap before any work
            s = 2400 / max(im.size)
            im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        if rotate % 360:
            im = im.rotate(-(rotate % 360), expand=True)   # clockwise, to match the UI

        # Front-only crop, in fractions of the ROTATED image — the editor drags it against
        # what it is showing, which is the post-rotation picture. Cropping here (before the
        # faces are built) means the spine colour is sampled from the art you kept, not from
        # the scanner margin you threw away.
        if kind == "front" and crop:
            cx1 = max(0.0, min(1.0, float(crop.get("x1", 0.0))))
            cy1 = max(0.0, min(1.0, float(crop.get("y1", 0.0))))
            cx2 = max(0.0, min(1.0, float(crop.get("x2", 1.0))))
            cy2 = max(0.0, min(1.0, float(crop.get("y2", 1.0))))
            l, r = sorted((cx1, cx2))
            t, b = sorted((cy1, cy2))
            box = (round(im.width * l), round(im.height * t),
                   round(im.width * r), round(im.height * b))
            if box[2] - box[0] >= 8 and box[3] - box[1] >= 8:   # ignore a degenerate drag
                im = im.crop(box)

        # The case dims: the editor's numbers if given, else a platform fallback so the
        # older callers and the API without a case still work.
        if case and all(k in case for k in ("w", "h", "d")):
            cw, ch, cd = float(case["w"]), float(case["h"]), float(case["d"])
        else:
            mm = case_mm(platform)
            cw, ch, cd = float(mm[0]), float(mm[1]), float(mm[2])

        if kind == "wrap":
            if x1 is None or x2 is None:              # fall back to a DVD-ish split
                x1, x2 = 130 / 273, 144 / 273
            c1, c2 = sorted((max(0.0, min(1.0, x1)), max(0.0, min(1.0, x2))))
            p1, p2 = round(im.width * c1), round(im.width * c2)
            faces = {
                "back": im.crop((0, 0, p1, im.height)),
                "spine": im.crop((p1, 0, p2, im.height)),
                "front": im.crop((p2, 0, im.width, im.height)),
            }
            # SNES/N64 art is a LANDSCAPE strip whose panels are lying on their side, so
            # the faces need the same per-face turn the Cover Project cut does (_cut):
            #   front — rot90, to stand it up.
            #   back  — rot270. The 3D back face is mirrored (rotateY(180)), and a 90°
            #           turn lands on a mirror differently than a 0° one, so the same
            #           rot90 that fixes the front leaves the back upside-down.
            #   spine — 0. It is already thin-and-tall, the shape the spine face wants;
            #           turning it makes a wide sliver that gets stretched across it.
            if face_rot % 360:
                fr = face_rot % 360
                turn = {"front": fr, "back": (fr + 180) % 360, "spine": 0}
                faces = {n: (p.rotate(turn[n], expand=True) if turn[n] else p)
                         for n, p in faces.items()}
        else:
            faces = {"front": im, **_derive(im, ch, cd)}

        safe = key.replace("/", "_")
        for name, piece in faces.items():
            _save(piece, self._udir / f"{safe}.{name}.jpg", 84)

        # Keep the ORIGINAL upload so "Change art" can reopen it and re-adjust — otherwise
        # we'd only have the sliced faces and couldn't re-drag the spine.
        (self._udir / f"{safe}.orig").write_bytes(data)

        # A monotonic version so the browser refetches after a re-upload — the face URL
        # gets ?v=<n>, which changes even though the path is the same (faces are cached
        # immutably otherwise).
        prev = self._uploads.get(key, {}).get("v", 0)
        entry = {"kind": kind, "region": "user",
                 "back_is_real": kind == "wrap", "v": prev + 1,
                 "rotate": rotate % 360, "faceRot": face_rot % 360,
                 "x1": round(float(x1), 4) if x1 is not None else None,
                 "x2": round(float(x2), 4) if x2 is not None else None,
                 # Keep the crop so reopening re-draws the rectangle over the untouched
                 # original, which is what makes it adjustable rather than destructive.
                 "crop": ({k: round(float(crop[k]), 4) for k in ("x1", "y1", "x2", "y2")}
                          if kind == "front" and crop else None),
                 "case": {"w": round(cw, 1), "h": round(ch, 1), "d": round(cd, 1)}}
        with self._guard:
            self._uploads[key] = entry
            self._save_uploads()
        return entry

    def remove_cover(self, key: str) -> bool:
        """Drop a manual upload, reverting the game to its auto-resolved cover."""
        with self._guard:
            if key not in self._uploads:
                return False
            del self._uploads[key]
            self._save_uploads()
        safe = key.replace("/", "_")
        for name in FACES:
            (self._udir / f"{safe}.{name}.jpg").unlink(missing_ok=True)
        (self._udir / f"{safe}.orig").unlink(missing_ok=True)
        return True

    def original(self, key: str) -> tuple[bytes, str] | None:
        """The raw image the user uploaded, so the editor can reopen and re-adjust it."""
        if key not in self._uploads:
            return None
        p = self._udir / f"{key.replace('/', '_')}.orig"
        if not p.exists():
            return None
        data = p.read_bytes()
        ct = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else \
             "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
        return data, ct

    # ---------- art slots: one face at a time, chosen by hand ----------
    #
    # A whole-box upload (set_cover) replaces all three faces at once. A PICK replaces one:
    # this spine from that printing, the front from IGDB, the back left as it was. Picks sit
    # above everything in face(), because each one is a person saying "not that, this", and
    # they live beside the uploads in the uploads directory so no cache sweep can touch them.
    #
    # picks.json: {box key: {"v": n, "faces": {face: {"from", "label"}}}}. `v` only ever goes
    # up, and it survives the last pick being removed: it is the cache-buster in every face
    # URL, and a counter that restarted would hand the browser an old picture it has cached
    # forever under the same address.

    def _load_picks(self) -> dict:
        try:
            return json.loads(self._pmanifest.read_text())
        except Exception:
            return {}

    def _save_picks(self) -> None:
        tmp = self._pmanifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._picks))
        tmp.replace(self._pmanifest)

    def picks(self, key: str) -> dict:
        """{face: {"from", "label"}} for this box: what was chosen by hand."""
        return dict((self._picks.get(key) or {}).get("faces") or {})

    def _uv(self, key: str) -> str | None:
        """The faces' cache-buster: the upload's version and the picks' version together,
        so either changing gives every face of the box a new address."""
        up = (self._uploads.get(key) or {}).get("v")
        pv = (self._picks.get(key) or {}).get("v")
        if not up and not pv:
            return None
        return f"{up or 0}.{pv or 0}" if pv else up

    def _case_for(self, key: str, platform: str = "") -> tuple[float, float, float]:
        up = self._uploads.get(key)
        if up and up.get("case"):
            c = up["case"]
            return float(c["w"]), float(c["h"]), float(c["d"])
        mm = case_mm(platform or platform_of_match_key(key))
        return float(mm[0]), float(mm[1]), float(mm[2])

    def _spine_real(self, key: str) -> bool:
        """face()'s spine chain, asked without fetching: is there a real spine to show,
        or does the shelf draw the platform's standard one?"""
        pick = self.picks(key).get("spine")
        if pick:
            return pick["from"] != "synth"
        up = self._uploads.get(key)
        if up:
            return up.get("kind") == "wrap"
        ss = self._ss.get(key) if key not in self._ss_nofront else None
        if ss and ("spine" in (ss.get("faces") or {}) or ss.get("texture")):
            return True
        return key in self._wraps

    def _now(self, key: str, face: str, cover: dict | None) -> dict:
        """What this face shows right now and where it came from, for the art slots.
        Mirrors face()'s chain without fetching anything."""
        pick = self.picks(key).get(face)
        if pick:
            return {"from": pick["from"], "label": pick.get("label") or "Your pick", "picked": True}
        up = self._uploads.get(key)
        if up and not (face != "front" and up.get("kind") == "front" and "front" in self.picks(key)):
            if up.get("kind") == "wrap":
                return {"from": "upload", "label": "Your full-box upload"}
            if face == "front":
                return {"from": "upload", "label": "Your upload"}
        if face == "spine" and not self._spine_real(key):
            return {"from": "synth", "label": "Standard spine"}
        ss = self._ss.get(key) if key not in self._ss_nofront else None
        if ss:
            ref = (ss.get("faces") or {}).get(face)
            if ref:
                return {"from": "ss", "label": _ss_label(ref.get("region") or ss.get("region"))}
            if ss.get("texture"):
                return {"from": "ss", "label": "ScreenScraper wrap"}
        w = self._wraps.get(key)
        if w:
            return {"from": "wrap", "label": _cp_label(w.get("region"))}
        if face == "front":
            return ({"from": "cover", "label": cover["label"]} if cover
                    else {"from": "none", "label": "No art"})
        return {"from": "synth", "label": "Blurred front" if face == "back" else "Standard spine"}

    def art(self, key: str, platform: str = "", cover: dict | None = None) -> dict:
        """Everything the art slots show for one box: each face's current source, the
        sources it could have instead, and the whole-box scan underneath them.

        `cover` is the game's own front from enrichment ({"url", "label"}), which the app
        knows and the shelf doesn't. Option images are served by option_image(), so the
        browser never needs to know which cache a candidate is sitting in."""
        from urllib.parse import quote
        k = quote(key, safe="")
        uv = self._uv(key)
        ss = self._ss.get(key) if key not in self._ss_nofront else None
        w = self._wraps.get(key)
        has_front = self.face(key, "front") is not None if (ss or w or key in self._uploads
                                                            or "front" in self.picks(key)) else False
        opt = lambda face, src: f"api/shelf/art/option?key={k}&face={face}&src={src}"
        faces = {}
        for face in FACES:
            options = []
            if ss and (((ss.get("faces") or {}).get(face)) or ss.get("texture")):
                ref = (ss.get("faces") or {}).get(face)
                options.append({"from": "ss", "label": "ScreenScraper",
                                "hint": (_region_code(ref.get("region")) + " printing") if ref
                                else "cut from their wrap", "img": opt(face, "ss")})
            if w:
                options.append({"from": "wrap", "label": "The Cover Project",
                                "hint": f"{_region_code(w.get('region'))} wrap", "img": opt(face, "wrap")})
            if face == "front" and cover:
                options.append({"from": "cover", "label": cover["label"], "hint": "the game's cover",
                                "img": cover["url"]})
            if face == "spine":
                options.append({"from": "synth", "label": "Standard spine",
                                "hint": "the platform's printed style, with the title", "img": None})
            if face == "back" and has_front:
                options.append({"from": "synth", "label": "Blurred front",
                                "hint": "a stand-in made from the front", "img": opt(face, "synth")})
            now = self._now(key, face, cover)
            url = f"api/shelf/face?key={k}&face={face}" + (f"&v={uv}" if uv else "")
            if now["from"] == "cover" and not now.get("picked"):
                img = cover["url"]
            elif now["from"] == "none" or (face == "spine" and not self._spine_real(key)):
                img = None
            elif face == "back" and now["from"] == "synth" and not has_front:
                img = cover["url"] if cover else None     # the shelf blurs the cover itself
            else:
                img = url
            faces[face] = {
                "now": now,
                "img": img,
                # A stand-in back drawn from the plain cover: the slot blurs it, as the shelf does.
                # (One made from a face file arrives blurred already.)
                "blur": face == "back" and now["from"] == "synth" and not has_front,
                "options": options,
                # Other printings of this face can be listed from ScreenScraper — only for a
                # box they already matched, since the lookup is by their game id.
                "printings": bool(ss and ss.get("jeuid") and self._ssc and self._ssc.enabled),
            }
        up = self._uploads.get(key)
        if up:
            scan = {"from": "upload", "label": "Your upload" if up.get("kind") == "front"
                    else "Your full-box upload"}
        elif ss and ss.get("texture"):
            scan = {"from": "ss", "label": "ScreenScraper wrap"}
        elif w:
            scan = {"from": "wrap", "label": _cp_label(w.get("region"))}
        else:
            scan = {"from": "none", "label": "None"}
        scan["upload"] = up and {"kind": up.get("kind"), "rotate": up.get("rotate", 0),
                                 "faceRot": up.get("faceRot", 0), "x1": up.get("x1"),
                                 "x2": up.get("x2"), "d": up.get("case", {}).get("d"),
                                 "crop": up.get("crop")}
        c = self._case_for(key, platform)
        return {"key": key, "v": uv, "faces": faces, "scan": scan,
                "case": {"w": c[0], "h": c[1], "d": c[2]}}

    def option_image(self, key: str, face: str, src: str) -> bytes | None:
        """One candidate's picture, for the picker: the ScreenScraper face, the Cover Project
        panel, a blurred stand-in, or another printing (`printing:<id>`). Fetched or cut on
        first ask exactly as face() would, so looking at a candidate costs what showing it on
        the shelf would have."""
        if face not in FACES:
            return None
        safe = key.replace("/", "_")
        if src == "ss" and key in self._ss:
            real = self._sdir / f"{safe}.{face}.jpg"
            if not real.exists():
                self._ss_build(key, safe, wait=SS_DEMAND_WAIT)
            return real.read_bytes() if real.exists() else None
        if src == "wrap" and key in self._wraps:
            path = self._dir / f"{safe}.{face}.jpg"
            if not path.exists():
                with self._lock(key):
                    if not path.exists():
                        try:
                            self._cut(key, safe)
                        except Exception as e:
                            log.warning("wrap %s: %s", key, e)
            return path.read_bytes() if path.exists() else None
        if src == "synth" and face == "back":
            front = self._front_image(key)
            if front is None:
                return None
            _, ch, cd = self._case_for(key)
            buf = io.BytesIO()
            _derive(front, ch, cd)["back"].save(buf, "JPEG", quality=80)
            return buf.getvalue()
        if src.startswith("printing:"):
            return self._printing_image(key, face, src.split(":", 1)[1])
        return None

    def _front_image(self, key: str) -> Image.Image | None:
        raw = self.face(key, "front")
        if not raw:
            return None
        try:
            return _decode(raw, 1000)
        except Exception:
            return None

    def printings(self, key: str, face: str) -> list[dict] | None:
        """Every printing ScreenScraper has of this face: [{id, region, label}], best region
        first. One API call per box, ever: the list is kept beside the faces. None when the
        box has no ScreenScraper match to look up."""
        ss = self._ss.get(key)
        if face not in FACES or not ss or not ss.get("jeuid") or not self._ssc:
            return None
        safe = key.replace("/", "_")
        path = self._sdir / f"{safe}.printings.json"
        try:
            found = json.loads(path.read_text())
        except Exception:
            found = None
        if found is None:
            jeu = self._ssc.game_by_id(ss.get("systemeid"), ss["jeuid"])   # QuotaExceeded propagates
            if jeu is None:
                return []
            found = []
            for f, kinds in FACE_MEDIA.items():
                for m in jeu.get("medias") or []:
                    if (m.get("type") or "") in kinds:
                        ref = self._ssc.media_ref(m)
                        if ref:
                            found.append({"face": f, "region": (m.get("region") or "").lower(),
                                          "ref": ref})
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(found))
            tmp.replace(path)
        mine = (ss.get("faces") or {}).get(face, {}).get("media")
        order = list(region_prefs(_release_region_of(key)))
        rank = lambda r: order.index(r) if r in order else len(order)
        out = [{"id": _media_id(p["ref"]), "region": p["region"],
                "label": _ss_label(p["region"]), "current": p["ref"].get("media") == mine}
               for p in found if p["face"] == face]
        out.sort(key=lambda p: rank(p["region"]))
        return out

    def _printing_ref(self, key: str, face: str, pid: str) -> dict | None:
        path = self._sdir / f"{key.replace('/', '_')}.printings.json"
        try:
            found = json.loads(path.read_text())
        except Exception:
            return None
        return next((p["ref"] for p in found if p["face"] == face and _media_id(p["ref"]) == pid), None)

    def _printing_image(self, key: str, face: str, pid: str) -> bytes | None:
        """One other printing's face, fetched once and kept: a ScreenScraper request, so it
        queues for the same two fetch permits the shelf's faces use."""
        ref = self._printing_ref(key, face, pid)
        if not ref or not self._ssc:
            return None
        path = self._sdir / f"{key.replace('/', '_')}.alt.{face}.{pid}.jpg"
        if path.exists():
            return path.read_bytes()
        if not self._ssc.usable() or not self._ss_demand.acquire(timeout=SS_DEMAND_WAIT):
            return None
        try:
            raw = self._ssc.fetch(ref, max_px=900)
        except Exception as e:
            log.warning("screenscraper printing %s %s: %s", key, pid, e)
            return None
        finally:
            self._ss_demand.release()
        if not raw:
            return None
        try:
            im = _decode(raw, 1000)
            if _placeholder(im):
                return None
            if face == "spine":
                _, ch, cd = self._case_for(key)
                im = _orient(im, cd / max(ch, 1))
            _save(im, path, 84)
        except Exception as e:
            log.warning("screenscraper printing %s %s: %s", key, pid, e)
            return None
        return path.read_bytes()

    def set_pick(self, key: str, face: str, src: str, data: bytes | None = None,
                 label: str = "", platform: str = "") -> dict:
        """Make one face of one box come from `src`, replacing whatever the chain chose.

            upload            the image in `data`, which the person just chose
            cover             the game's own front, fetched by the app into `data`
            ss / wrap         ScreenScraper's face, or the Cover Project panel
            printing:<id>     another printing of this face on ScreenScraper
            synth             the stand-in: the platform's standard spine, or the blurred front

        The chosen picture is copied into the uploads directory, so the pick keeps working
        however the caches it came from are later rebuilt."""
        if face not in FACES:
            raise ValueError("face must be front, spine or back")
        if src not in ("upload", "cover", "ss", "wrap", "synth") and not src.startswith("printing:"):
            raise ValueError("unknown source")
        if src == "synth" and face == "front":
            raise ValueError("the front can't be made up")
        safe = key.replace("/", "_")
        _, ch, cd = self._case_for(key, platform)
        path = self._udir / f"{safe}.{face}.pick.jpg"
        im = None
        if src in ("upload", "cover"):
            if not data:
                raise ValueError("no image")
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
            if max(im.size) > 2400:
                s = 2400 / max(im.size)
                im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
            if face == "spine":
                im = _orient(im, cd / max(ch, 1))
        elif src == "synth":
            if face == "back":
                im = self._front_image(key)
                if im is None:
                    raise ValueError("there is no front to make a back from")
                im = _derive(im, ch, cd)["back"]
        else:
            raw = self.option_image(key, face, src)
            if not raw:
                raise LookupError("that picture isn't available yet — try again in a minute")
            im = _decode(raw, 1000)
        if im is not None:
            _save(im, path, 86)
        else:
            path.unlink(missing_ok=True)
        with self._guard:
            entry = self._picks.setdefault(key, {"v": 0, "faces": {}})
            entry["v"] = entry.get("v", 0) + 1
            entry.setdefault("faces", {})[face] = {"from": src.split(":", 1)[0],
                                                   "label": self._pick_label(key, face, src, label)}
            self._save_picks()
        if face == "front":
            self._front_changed(key, safe, ch, cd)
        return entry

    def _pick_label(self, key: str, face: str, src: str, label: str) -> str:
        if src == "upload":
            return "Your upload"
        if src == "cover":
            return label or "The game's cover"
        if src == "synth":
            return "Standard spine" if face == "spine" else "Blurred front"
        if src == "wrap":
            return _cp_label((self._wraps.get(key) or {}).get("region"))
        if src == "ss":
            ss = self._ss.get(key) or {}
            return _ss_label(((ss.get("faces") or {}).get(face) or {}).get("region") or ss.get("region"))
        pid = src.split(":", 1)[1]
        ref = self._printing_ref(key, face, pid) or {}
        return _ss_label(ref.get("region"))

    def clear_pick(self, key: str, face: str) -> bool:
        """Put one face back on automatic."""
        with self._guard:
            entry = self._picks.get(key)
            if not entry or face not in (entry.get("faces") or {}):
                return False
            del entry["faces"][face]
            entry["v"] = entry.get("v", 0) + 1
            self._save_picks()
        safe = key.replace("/", "_")
        (self._udir / f"{safe}.{face}.pick.jpg").unlink(missing_ok=True)
        if face == "front":
            _, ch, cd = self._case_for(key)
            self._front_changed(key, safe, ch, cd)
        return True

    def _front_changed(self, key: str, safe: str, ch: float, cd: float) -> None:
        """A new front invalidates everything made from the old one: the stand-in spine
        and back face() falls back to, and a back picked as "the blurred front"."""
        picked = "front" in self.picks(key)
        front = self._front_image(key) if picked or self.picks(key).get("back", {}).get("from") == "synth" else None
        for name in ("spine", "back"):
            gen = self._udir / f"{safe}.{name}.pickgen.jpg"
            if picked and front is not None:
                _save(_derive(front, ch, cd)[name], gen, 82)
            else:
                gen.unlink(missing_ok=True)
        if self.picks(key).get("back", {}).get("from") == "synth" and front is not None:
            _save(_derive(front, ch, cd)["back"], self._udir / f"{safe}.back.pick.jpg", 86)

    def _cut(self, key: str, safe: str) -> None:
        w = self._wraps[key]
        # We cache OUR OWN slices and never hotlink their CDN. One fetch per game, ever.
        im = _fetch_scan(w["url"])
        x1, x2 = _spine_cols(im, w["template"])
        cuts = {
            "back": im.crop((0, 0, x1, im.height)),
            "spine": im.crop((x1, 0, x2, im.height)),
            "front": im.crop((x2, 0, im.width, im.height)),
        }
        # On a rotated-scan platform (SNES, N64) the ART inside each panel is on its
        # side, and the three faces do NOT fix the same way:
        #   spine — already thin-and-tall, the shape the spine face wants. Rotating it
        #     turns it into a wide sliver that gets stretched across the spine.
        #   front — turn it upright: rot90.
        #   back  — turn it the OTHER way: rot270. The back sits on a face that is
        #     mirrored in 3D (rotateY(180)), and a 90-degree turn lands on a mirror
        #     differently than a 0-degree one — so the same rot90 that fixes the front
        #     leaves the back upside-down. The opposite turn cancels the mirror.
        #   (A normal box's back is rot0 and needs no help; its mirror is correct.)
        rot = {"front": w["rot"], "back": (w["rot"] + 180) % 360, "spine": 0} if w["rot"] else {}
        for name, piece in cuts.items():
            if rot.get(name):
                piece = piece.rotate(rot[name], expand=True)
            _save(piece, self._dir / f"{safe}.{name}.jpg", 82)
