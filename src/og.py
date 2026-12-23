"""The /og.png social card, drawn live.

The checked-in static/og.png froze the library at whatever the counts were the
day it was exported — "14,752 games catalogued" is a stat, and stats drift.
This renders the same 1200x630 card from the live snapshot instead: the
wordmark and counts on the left, the most recent completions' covers as a
full-bleed collage on the right. Covers come through the same PVC-backed
image cache the UI's /api/img proxy uses, so a card render never hits IGDB
twice for the same art.

Fonts: Pillow cannot read woff2, so the repo carries TTF twins of the two
shell fonts (static/fonts/*.ttf) converted from the same OFL sources.
"""
from __future__ import annotations

import io
import logging
import urllib.request

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from constants import BOT_UA

log = logging.getLogger("gamedex.og")

W, H = 1200, 630

# The shell's dark-theme palette (:root in static/style.css), so the card and
# the app it unfurls into read as one thing.
BG = (10, 12, 17)          # --bg
TEXT = (233, 237, 244)     # --text
MUTED = (138, 148, 166)    # --muted
DIM = (91, 101, 122)       # --dim
ACCENT = (124, 92, 255)    # --accent

_FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"

# Collage geometry: the right half is a 3x2 grid of covers bled to the edges.
_COLLAGE_X = 600
_GAP = 4
_COLS, _ROWS = 3, 2
_TILE_W = (W - _COLLAGE_X - (_COLS - 1) * _GAP) // _COLS
_TILE_H = (H - (_ROWS - 1) * _GAP) // _ROWS


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONT_DIR / name), size)


def _cover_url(light_entry: dict | None) -> str | None:
    """The same preference order as the UI's coverSrc (static/enrich.js):
    a full URL where the source gave one, else the IGDB image id."""
    if not light_entry:
        return None
    u = light_entry.get("coverUrl")
    if u and u.startswith("http"):
        return u
    cid = light_entry.get("cover")
    if cid:
        return f"https://images.igdb.com/igdb/image/upload/t_cover_big/{cid}.jpg"
    return None


def _cover_bytes(url: str, cache) -> bytes | None:
    hit = cache.get(url) if cache else None
    if hit:
        return hit[0]
    # Cache off (local dev without a writable dir) — fetch directly; the card
    # is rendered at most once a day, so an uncached miss costs nothing.
    try:
        req = urllib.request.Request(url, headers={"User-Agent": BOT_UA})
        # Short: this runs while a share-card request waits, and a missing cover
        # only drops one tile.
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()
    except Exception:
        return None


def _collage_tiles(completed: list[dict], light: dict, cache) -> list[Image.Image]:
    """Covers of the most recently finished games, newest first, skipping any
    that won't resolve or fetch — a card with four covers beats no card."""
    recent = sorted((r for r in completed if r.get("date")),
                    key=lambda r: str(r.get("date")), reverse=True)
    tiles: list[Image.Image] = []
    for r in recent:
        url = _cover_url(light.get(r.get("_k")))
        if not url:
            continue
        raw = _cover_bytes(url, cache)
        if not raw:
            continue
        try:
            tiles.append(Image.open(io.BytesIO(raw)).convert("RGB"))
        except Exception:
            continue
        if len(tiles) == _COLS * _ROWS:
            break
    return tiles


def render_og(snapshot: dict, light: dict, img_cache) -> bytes:
    data = (snapshot or {}).get("data") or {}
    games = (data.get("games") or {}).get("rows") or []
    completed = (data.get("completed") or {}).get("rows") or []
    hours = sum(r.get("playTime") or 0 for r in completed)

    img = Image.new("RGB", (W, H), BG)

    # ---- right: the collage --------------------------------------------
    tiles = _collage_tiles(completed, light or {}, img_cache)
    for i, tile in enumerate(tiles):
        col, row = i % _COLS, i // _COLS
        fitted = ImageOps.fit(tile, (_TILE_W, _TILE_H), Image.LANCZOS)
        img.paste(fitted, (_COLLAGE_X + col * (_TILE_W + _GAP),
                           row * (_TILE_H + _GAP)))
    if tiles:
        # Fade the collage's left edge into the background so the text side
        # doesn't butt against a hard seam.
        fade_w = 180
        grad = Image.new("L", (fade_w, 1))
        for x in range(fade_w):
            grad.putpixel((x, 0), 255 - int(x * 255 / (fade_w - 1)))
        grad = grad.resize((fade_w, H))
        img.paste(Image.new("RGB", (fade_w, H), BG), (_COLLAGE_X, 0), grad)

    # ---- left: wordmark, tagline, counts -------------------------------
    draw = ImageDraw.Draw(img)
    x = 64

    wordmark = _font("archivo-800.ttf", 82)
    draw.text((x, 56), "Game", font=wordmark, fill=TEXT)
    draw.text((x + draw.textlength("Game", font=wordmark), 56), "dex",
              font=wordmark, fill=MUTED)

    num_f = _font("archivo-800.ttf", 54)
    lbl_f = _font("plex-sans.ttf", 26)
    stats = [
        (f"{len(games):,}", "games cataloged"),
        (f"{len(completed):,}", "completed"),
        (f"{int(hours):,}", "hours played"),
    ]
    y0, row_h = 300, 84
    draw.rectangle([x, y0 + 6, x + 4, y0 + row_h * len(stats) - 22], fill=ACCENT)
    for i, (num, label) in enumerate(stats):
        y = y0 + i * row_h
        draw.text((x + 28, y), num, font=num_f, fill=TEXT)
        draw.text((x + 28 + draw.textlength(num, font=num_f) + 18, y + 26),
                  label, font=lbl_f, fill=MUTED)

    draw.text((x, H - 56), "games.zachd.duckdns.org",
              font=_font("plex-sans.ttf", 22), fill=DIM)

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


# ---- one game's card (#56) ---------------------------------------------------
#
# A deep link (/?game=<matchkey>) used to unfurl as the site card above. index_html()
# now points that link's og:image at /og/game.jpg: the same 1200x630 card, about one game. Only
# fields the public library view already shows go on it: title, platform, year,
# developer, where it sits in the collection, and the owner's rating once it's finished.
# Never notes or prices.

# The same order as the UI's coverSrc (static/enrich.js), minus the upload (the caller
# reads that off the volume). IGDB's 720p cut rather than the grid's cover_big: the card
# shows the cover at about 2x the grid's size.
_GAME_COVER_FIELDS = ("vnCover", "adbCover", "thumbyCover", "gtdbCover", "vgcCover")


def game_cover_url(light_entry: dict | None) -> str | None:
    e = light_entry or {}
    u = e.get("coverUrl")
    if u and u.startswith("http"):
        return u
    if e.get("cover"):
        return f"https://images.igdb.com/igdb/image/upload/t_720p/{e['cover']}.jpg"
    for f in _GAME_COVER_FIELDS:
        u = e.get(f)
        if u and u.startswith("http"):
            return u
    return None


def _text(r: dict, *keys) -> str:
    for k in keys:
        v = r.get(k)
        if v not in (None, "", "N/A"):
            return str(v).strip()
    return ""


def game_facts(row: dict, sheet: str) -> dict:
    """What the card and the meta tags say about one sheet row.

    {"title", "line": "Platform · Year", "by": developer, "status"}. `sheet` is the
    sheet the row came from (games / completed / onOrder)."""
    title = _text(row, "title", "game", "name") or "Untitled"
    year = _text(row, "releaseYear")
    if not year and sheet == "onOrder":
        year = _text(row, "estimatedRelease")
    line = " · ".join(x for x in (_text(row, "platform"), year) if x)
    done = sheet == "completed" or row.get("completed") is True
    if done:
        status = "Completed"
        when = _text(row, "date", "dateCompleted")[:4]
        if when.isdigit():
            status += f" in {when}"
        if isinstance(row.get("rating"), (int, float)):
            status += f" · rated {round(row['rating'] * 100)}/100"
    elif sheet == "onOrder":
        status = "On order"
    elif row.get("owned"):
        status = "In the collection"
    else:
        status = "On the list"
    return {"title": title, "line": line, "by": _text(row, "developer"), "status": status}


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        nxt = f"{cur} {word}".strip()
        if cur and draw.textlength(nxt, font=font) > width:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def _fit_title(draw, title: str, width: int, max_lines: int = 3):
    """The biggest size the title fits in `max_lines` at; the last line ellipsised if
    even the smallest size doesn't."""
    for size in (72, 64, 56, 50, 44):
        font = _font("archivo-800.ttf", size)
        lines = _wrap(draw, title, font, width)
        if len(lines) <= max_lines and all(draw.textlength(l, font=font) <= width for l in lines):
            return font, size, lines
    def clip(t: str, last: bool) -> str:
        if not last and draw.textlength(t, font=font) <= width:
            return t
        while t and draw.textlength(t + "…", font=font) > width:
            t = t[:-1]
        return t.rstrip() + "…"
    cut = len(lines) > max_lines
    lines = lines[:max_lines]
    return font, size, [clip(l, cut and i == len(lines) - 1) for i, l in enumerate(lines)]


def render_game_og(facts: dict, cover: bytes | None, host: str) -> bytes:
    img = Image.new("RGB", (W, H), BG)
    art = None
    if cover:
        try:
            art = Image.open(io.BytesIO(cover)).convert("RGB")
        except Exception:
            art = None

    x = 64
    if art is not None:
        # The cover, blurred and dimmed, as the whole card's backdrop: the card takes the
        # game's colours without the text fighting the art.
        from PIL import ImageFilter
        back = ImageOps.fit(art, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(36))
        img = Image.blend(back, img, 0.78)
        # The cover itself, whole (never cropped), in a 380x510 box. Tiny pixel art
        # (a Thumby icon) scales with hard edges.
        box_w, box_h = 380, 510
        scale = min(box_w / art.width, box_h / art.height)
        size = (max(1, round(art.width * scale)), max(1, round(art.height * scale)))
        sharp = art.resize(size, Image.NEAREST if max(art.size) <= 128 else Image.LANCZOS)
        cy = (H - size[1]) // 2
        shadow = Image.new("RGB", (size[0] + 2, size[1] + 2), (0, 0, 0))
        img.paste(shadow, (x - 1, cy - 1))
        img.paste(sharp, (x, cy))
        x += size[0] + 56

    draw = ImageDraw.Draw(img)
    width = W - x - 64

    mark = _font("archivo-800.ttf", 34)
    draw.text((x, 60), "Game", font=mark, fill=TEXT)
    draw.text((x + draw.textlength("Game", font=mark), 60), "dex", font=mark, fill=MUTED)

    font, size, lines = _fit_title(draw, facts["title"], width)
    y = 150
    for line in lines:
        draw.text((x, y), line, font=font, fill=TEXT)
        y += round(size * 1.12)

    y += 18
    meta_f = _font("plex-sans.ttf", 30)
    for text, colour in ((facts.get("line"), MUTED), (facts.get("by"), DIM)):
        if text:
            lines = _wrap(draw, text, meta_f, width)[:1]
            draw.text((x, y), lines[0] if lines else text, font=meta_f, fill=colour)
            y += 44

    status_f = _font("plex-sans.ttf", 28)
    sy = H - 128
    draw.rectangle([x, sy + 4, x + 4, sy + 34], fill=ACCENT)
    draw.text((x + 20, sy), facts["status"], font=status_f, fill=TEXT)

    draw.text((x, H - 64), host, font=_font("plex-sans.ttf", 22), fill=DIM)

    # JPEG, not PNG: a blurred photo backdrop is ~500 KB as PNG, and some unfurlers
    # (WhatsApp) skip an image that large. ~100 KB like this.
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88, optimize=True, progressive=True)
    return out.getvalue()
