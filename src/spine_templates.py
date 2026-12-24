"""What a platform's spine looks like, learned from the real spines already on the shelf.

About 870 boxes on the shelf have no scanned spine: a cover-only game, a front-only
upload. The browser draws those itself, and for a long time it drew them from a
hand-written guess per platform: a coloured band with "PS5" typed in it. Next to the
real PS5 boxes it was plainly wrong. A real PS5 spine is a white band with the logo
over a black body, and the guess had those the other way round.

The real ones are right there, though. Line up sixty Switch spines and take the median
of every pixel: what every box has in common (the red, the logo at the top, the
Nintendo mark at the bottom) survives, and what is particular to each game (its title)
blurs away. Where the scans agree is the printing; where they disagree is the game.

    learn(images) -> (template image, meta)

meta says where the printed bands end and what the body is, so the browser can lay the
template over a generated spine, keep its printed top and bottom, and paint the body
and the title in between:

    top, bottom  fractions of the height taken by the printed band at each end
    body         the body colour when every box shares it (a Switch is red), else None
    base         the body's typical colour, which a game's own hue tints when body is None
    ink          the title colour that reads on that body

Pure functions over PIL images, no I/O, so the tests can feed it synthetic spines.
Pure Python too: the image has no numpy, and at 40 x 640 it is a couple of seconds a
platform in a background thread.
"""
from __future__ import annotations

from PIL import Image, ImageFilter

VERSION = "1"
MIN_SCANS = 8            # fewer than this and the median is mostly one or two boxes
MAX_SCANS = 60           # plenty; more only costs time
W, H = 40, 640           # the template's own size (a spine is ~14 x 220 px at 1x)
_AW, _AH = 12, 200       # the coarser grid the bands are found on

# Median absolute deviation, 0-255, below which a row counts as printed (the boxes agree).
# Scans are cut by different hands and never line up to the pixel, so a logo band's rows
# sit around 12-24 and a title's around 30+.
_AGREE = 22
# A single pixel of print: the boxes agree on it, and it is not the body colour.
_PX_AGREE = 18
_PX_INK = 70
# A band is only a band if it is at least this much of the spine…
_MIN_BAND = 0.04
# …and the boxes have to disagree for this long before it ends (a logo's own thin gaps
# are not the end of the logo).
_GAP = 4


def _hex(c) -> str:
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c[:3])


def _lum(c) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _pixels(im: Image.Image, w: int, h: int) -> list:
    im = im.convert("RGB").resize((w, h), Image.BILINEAR)
    get = getattr(im, "get_flattened_data", None)    # Pillow 12+; getdata is going away
    return list(get() if get else im.getdata())


def usable(im: Image.Image) -> bool:
    """A spine stands upright: taller than wide, and not a sliver of a mis-cut wrap."""
    w, h = im.size
    return h >= 2 * w and w >= 6


# Scans are not all cut alike. Some keep the printer's bleed and some are trimmed to the
# box, so the same logo sits at 3% of one spine and 14% of the next (the Series X archive
# is half and half), and the median prints it twice. _register slides each scan to where
# the others agree before the median is taken: a shift for its top and one for its bottom,
# so a trimmed scan is stretched back into register as well as moved.
_REG_REACH = 0.12        # how far a scan may be moved, as a fraction of its height
_REG_GAIN = 0.7          # …and only when that cuts its mismatch to this fraction
# Only for a stack that borrows (learn(register=True)). Your own boxes for a platform agree
# already, and there it does harm: a PS3 title starts right under the logo, the window
# matches on the titles, and the logo comes out doubled where it was sharp. Measured on the
# shelf's own spines, 2026-12-24: sharper on Wii, softer on PS3, no change elsewhere.
_REG_END = 0.22          # the window at each end it is matched on: the printing, not the title
_REG_STRETCH = 0.12      # a trimmed scan is a few % short, never more than this


def _profile(px: list, w: int, h: int) -> list:
    """Each row's mean colour: what a scan looks like down its length."""
    return [tuple(sum(px[y * w + x][k] for x in range(w)) / w for k in range(3)) for y in range(h)]


def _best_shift(prof: list, ref: list, rows: range, reach: int) -> int:
    def cost(s):
        d = n = 0
        for y in rows:
            if 0 <= y + s < len(prof):
                d += sum(abs(prof[y + s][k] - ref[y][k]) for k in range(3))
                n += 1
        return d / n if n else 1e9
    still = cost(0)
    best = min(range(-reach, reach + 1), key=lambda s: (cost(s), abs(s)))
    return best if cost(best) < still * _REG_GAIN else 0


def _register(coarse: list) -> list[tuple[float, float]]:
    """Per scan, the row map (a, b) that lines it up with the rest: output row fraction f
    reads source row fraction a*f + b. Two rounds against the median of the others."""
    h = _AH
    reach = int(h * _REG_REACH)
    profs = [_profile(px, _AW, h) for px in coarse]
    maps = [(1.0, 0.0)] * len(profs)
    top, bot = range(0, int(h * _REG_END)), range(int(h * (1 - _REG_END)), h)
    mt, mb = _REG_END / 2, 1 - _REG_END / 2             # the windows' middles
    for _ in range(2):
        moved = [_remap(p, 1, h, a, b) for p, (a, b) in zip(profs, maps)]
        ref = [tuple(sorted(p[y][k] for p in moved)[len(moved) // 2] for k in range(3)) for y in range(h)]
        out = []
        for p in profs:
            st = _best_shift(p, ref, top, reach)
            sb = _best_shift(p, ref, bot, reach)
            if not sb:
                sb = st                    # nothing agrees at the bottom: just move it
            # the middles of the two windows land st and sb rows lower
            y1, y2 = mt + st / h, mb + sb / h
            a = (y2 - y1) / (mb - mt)
            if abs(a - 1) > _REG_STRETCH:    # not a trim: trust the top, just move it
                a, y2 = 1.0, mb + st / h
            out.append((a, y1 - a * mt))
        maps = out
    return maps


def _remap(px: list, w: int, h: int, a: float, b: float) -> list:
    if a == 1.0 and b == 0.0:
        return px
    out = []
    for y in range(h):
        sy = min(h - 1, max(0, int((a * (y + 0.5) / h + b) * h)))
        out.extend(px[sy * w:(sy + 1) * w])
    return out


def _median_image(stack: list, w: int, h: int) -> list:
    n = len(stack)
    out = []
    for i in range(w * h):
        out.append(tuple(sorted(px[i][k] for px in stack)[n // 2] for k in range(3)))
    return out


def _spread(stack: list, w: int, h: int) -> list[float]:
    """Each pixel's median absolute deviation from the median, averaged over its
    channels. Robust: a few odd printings don't make a band disappear."""
    n = len(stack)
    out = []
    for i in range(w * h):
        acc = 0.0
        for k in range(3):
            v = sorted(px[i][k] for px in stack)
            m = v[n // 2]
            acc += sorted(abs(a - m) for a in v)[n // 2]
        out.append(acc / 3)
    return out


def _rows(px: list[float], w: int, h: int, cols=None) -> list[float]:
    cols = list(cols if cols is not None else range(w))
    return [sum(px[y * w + x] for x in cols) / len(cols) for y in range(h)]


def _run(agree: list[bool]) -> int:
    """How many rows from the start the printing runs before the boxes disagree for
    _GAP rows in a row. The band ends where that disagreement starts."""
    bad = 0
    for i, ok in enumerate(agree):
        if ok:
            bad = 0
            continue
        bad += 1
        if bad >= _GAP:
            return i - bad + 1
    return len(agree)


def _band(agree: list[bool]) -> float:
    end = _run(agree)
    frac = end / len(agree)
    return frac if frac >= _MIN_BAND else 0.0


def _printed(med: list, spread: list[float], body, h: int, w: int) -> list[bool]:
    """Rows holding print: a pixel the boxes agree on that is not the body colour (the
    logo, the maker's mark). Used when the whole spine shares one colour (a Switch is red
    top to bottom, and its thin titles barely move a row's spread). Both conditions
    matter: the titles' blur also differs from the body, but the boxes disagree on it."""
    out = []
    for y in range(h):
        hit = False
        for x in range(w):
            i = y * w + x
            c = med[i]
            if spread[i] < _PX_AGREE and sum(abs(c[k] - body[k]) for k in range(3)) / 3 > _PX_INK:
                hit = True
                break
        out.append(hit)
    return out


def _print_band(printed: list[bool]) -> float:
    """How far the print at one end of a single-colour spine reaches: from the first
    printed row near the end, on until a clear gap. The gap is the space between the logo
    and the titles; going on to "the last printed row in the top third" took in any height
    where more than half the boxes happen to have their title, which the median then
    reads as print."""
    n = len(printed)
    gap = max(2, int(n * 0.08))       # a logo has gaps of its own: "NINTENDO  3DS"
    first = next((i for i, p in enumerate(printed[: int(n * 0.12)]) if p), None)
    if first is None:
        return 0.0
    end, miss = first, 0
    for i in range(first, n // 3):
        if printed[i]:
            end, miss = i + 1, 0
        else:
            miss += 1
            if miss >= gap:
                break
    frac = end / n + 0.01                    # a hair of margin below the print
    return frac if frac >= _MIN_BAND else 0.0


def learn(images: list[Image.Image], register: bool = False) -> tuple[Image.Image, dict] | None:
    """The template for one platform from its real spines, or None without enough of them.
    `register` lines the scans up first (_register): for a stack mixing in borrowed scans."""
    ims = [im for im in images if usable(im)][:MAX_SCANS]
    if len(ims) < MIN_SCANS:
        return None
    full = [_pixels(im, W, H) for im in ims]
    coarse = [_pixels(im, _AW, _AH) for im in ims]
    if register:
        maps = _register(coarse)
        full = [_remap(px, W, H, a, b) for px, (a, b) in zip(full, maps)]
        coarse = [_remap(px, _AW, _AH, a, b) for px, (a, b) in zip(coarse, maps)]

    med = _median_image(full, W, H)
    cmed = _median_image(coarse, _AW, _AH)
    px = _spread(coarse, _AW, _AH)
    spread = _rows(px, _AW, _AH)

    # The body: the middle of the spine, at its edges, where titles (set down the
    # centre) don't reach. Constant if the boxes agree there.
    lo, hi = int(_AH * 0.35), int(_AH * 0.65)
    edges = [0, 1, _AW - 2, _AW - 1]
    mid = [cmed[y * _AW + x] for y in range(lo, hi) for x in edges]
    base = tuple(sorted(c[k] for c in mid)[len(mid) // 2] for k in range(3))
    edge_spread = _rows(px, _AW, _AH, cols=edges)
    constant = sum(edge_spread[lo:hi]) / (hi - lo) < _AGREE

    if constant:
        # The whole spine agrees, so spread can't say where the print is. Look for the
        # rows that differ from the body instead, within the top and bottom third.
        printed = _printed(cmed, px, base, _AH, _AW)
        top = _print_band(printed)
        bottom = _print_band(printed[::-1])
    else:
        agree = [s < _AGREE for s in spread]
        top = _band(agree)
        bottom = _band(agree[::-1])

    if top + bottom > 0.6:          # nothing left for a title: not a template worth using
        return None
    if not top and not bottom and not constant:
        return None                 # the boxes agree on nothing: no common printing

    tpl = Image.new("RGB", (W, H))
    tpl.putdata(med)
    # No two scans are cut to the same pixel, so the median's print is a touch soft.
    tpl = tpl.filter(ImageFilter.UnsharpMask(radius=1.2, percent=90, threshold=2))
    ink = (16, 16, 20) if _lum(base) > 0.4 else (245, 245, 248)
    return tpl, {
        "v": VERSION,
        "n": len(ims),
        "top": round(top, 3),
        "bottom": round(bottom, 3),
        "body": _hex(base) if constant else None,
        "base": _hex(base),
        "ink": _hex(ink),
    }
