"""Which regional printing of a box to prefer: the one table every cover source ranks by.

A game can come in several printings: a US box, a PAL box, a Japanese box. Each cover
source names them in its own words. Cover Project says `US`, `GB`, `JP` (or nothing at
all), GameTDB files art under language folders (`US`, `EN`, `JA`), and a GameTDB id says
it in one letter (`RMGE01`). Before this module, each of the four places that chose
between those printings kept its own preference table, and they contradicted each other:
`tools/resolve_covers.py` ranked an unlabelled scan second-best, `tools/coverproject_index.py`
ranked it dead last, GameTDB ignored the sheet's region entirely (an Asian copy got the US
disc), and its tool had a third order of its own.

Now there is one table and each source only TRANSLATES. A source maps its own labels onto
the codes in `TERRITORY` (that mapping is vocabulary, and it lives with the source: see
`gametdb.FOLDER_REGION`), then asks `rank()` how good each printing is for the sheet's
`releaseRegion`. How strict to be is still the source's call. `resolve_covers.py` refuses
a foreign box outright (`admissible`); GameTDB falls back to one. But the ORDER is decided
here, once.

WHERE AN UNLABELLED PRINTING RANKS (the deliberate decision). An empty region is a printing
we cannot place. It ranks straight after the sheet's own market and ahead of every printing
labelled as some other market. A label naming another market is evidence that it is the
wrong box; no label is only an absence of evidence. It is also what the data says. Cover
Project's unlabelled scans are almost always the US box (resolve_covers.py found this, and
9 of the 10 unlabelled wraps it kept are North American copies matched against their IGDB
cover). For a North American copy, which is nearly the whole library, "no label" is
usually the right box. `coverproject_index.py` ranked it last for no reason: that order
only sorted the stored index, and nothing reads it in that order, because
`resolve_covers.py` ranks every candidate list again. So the two tables disagreed by
accident. Neither of them was
compensating for a source that mislabels its regions, so there is no per-source "unknown"
parameter. If a source ever does need one, add it here as a named argument to `rank()`,
not as a second table.

A label this module does not know (`XX`) is the opposite of unlabelled. It names some
market, just not one we can place, so it ranks after every known one and is never
admissible.

ScreenScraper (src/screenscraper.py) ranks through it too, with one extra kind of label:
its worldwide and composite entries, which are UNIVERSAL — the box whatever you own.

Pinned by tools/tests/cover_regions.py.
"""

from __future__ import annotations

UNKNOWN = ""
# A printing made for every market at once: ScreenScraper's worldwide ("wor") entry, a
# region-free card with one printing worldwide. Unlike an unlabelled printing, this one
# is KNOWN to be the box you own, whatever your market, so it ranks with your own
# market's best printings and counts as yours (`own`).
UNIVERSAL = "WORLD"

# A printing's territory -> (the market whose box it is, its place within that market).
# Markets are named by their sheet region. The place within a market only orders printings
# of the SAME market: a US box before a Canadian one for a North American copy, the
# pan-European and UK printings before a single country's. Aliases (US/NA, GB/UK) share
# a place on purpose: the stable sort then keeps the source's own order between them.
# A Canadian printing IS a North American box: the same front, the same ESRB rating, a
# bilingual back. resolve_covers.py used to refuse it, which left a game Cover Project only
# has a CA scan of (Fire Emblem Engage, Kinect Adventures) with no wrap at all.
TERRITORY: dict[str, tuple[str, int]] = {
    "US": ("North America", 0), "NA": ("North America", 0), "CA": ("North America", 1),
    "EU": ("Europe", 0), "GB": ("Europe", 0), "UK": ("Europe", 0),
    "DE": ("Europe", 1), "FR": ("Europe", 1), "ES": ("Europe", 1), "IT": ("Europe", 1),
    "NL": ("Europe", 1), "SE": ("Europe", 1), "SW": ("Europe", 1),
    "AU": ("Australia", 0),
    "BR": ("Brazil", 0),
    "JP": ("Japan", 0),
    "KR": ("Korea", 0),
    "AS": ("Asia", 0), "HK": ("Asia", 0), "TW": ("Asia", 1), "CN": ("Asia", 1),
}

# The sheet's own country-level regions (parse._REGIONS) buy from a bigger market's shelf.
SHEET_MARKET = {
    "Germany": "Europe", "France": "Europe", "Spain": "Europe", "Italy": "Europe",
    "Sweden": "Europe", "Yugoslavia": "Europe", "Taiwan": "Asia", "China": "Asia",
}
DEFAULT_MARKET = "North America"     # a blank sheet region is the owner's own market

# For each market: the markets whose boxes are the next best thing, best first. A PAL
# market falls back to the other PAL market before NTSC. The Asian markets fall back to
# each other before the West. Brazil's boxes are mostly the US art translated.
FALLBACK: dict[str, tuple[str, ...]] = {
    "North America": ("Europe", "Australia", "Brazil", "Japan", "Asia", "Korea"),
    "Europe": ("Australia", "North America", "Brazil", "Japan", "Asia", "Korea"),
    "Australia": ("Europe", "North America", "Brazil", "Japan", "Asia", "Korea"),
    "Brazil": ("North America", "Europe", "Australia", "Japan", "Asia", "Korea"),
    "Japan": ("Asia", "North America", "Europe", "Australia", "Korea", "Brazil"),
    "Asia": ("Japan", "Korea", "North America", "Europe", "Australia", "Brazil"),
    "Korea": ("Asia", "Japan", "North America", "Europe", "Australia", "Brazil"),
}

# rank() positions: the own market is 0, an unlabelled printing 1, then FALLBACK from 2.
_OWN, _UNLABELLED, _FIRST_FALLBACK = 0, 1, 2
_UNPLACED = _FIRST_FALLBACK + len(FALLBACK["North America"])


def market(sheet_region: str | None) -> str:
    """The market a copy with this sheet `releaseRegion` wants its box from."""
    r = (sheet_region or "").strip()
    r = SHEET_MARKET.get(r, r)
    return r if r in FALLBACK else DEFAULT_MARKET


def market_of(region: str | None) -> str | None:
    """The market a printing labelled `region` (a TERRITORY code) belongs to, or None
    when it is unlabelled or labelled with something we cannot place."""
    t = TERRITORY.get((region or "").strip().upper())
    return t[0] if t else None


def rank(region: str | None, sheet_region: str | None = None) -> tuple[int, int]:
    """How good a printing labelled `region` is for a copy from `sheet_region`. Lower is
    better, so this is a sort key: `sorted(cands, key=lambda c: rank(c["region"], want))`.

    `region` is a TERRITORY code. A source translates its own vocabulary first.
    `sheet_region` is the sheet's `releaseRegion`; blank means North America."""
    code = (region or "").strip().upper()
    if not code:
        return (_UNLABELLED, 0)
    if code == UNIVERSAL:
        return (_OWN, 0)
    t = TERRITORY.get(code)
    if t is None:
        return (_UNPLACED, 0)
    mkt, place = t
    want = market(sheet_region)
    if mkt == want:
        return (_OWN, place)
    return (_FIRST_FALLBACK + FALLBACK[want].index(mkt), place)


def admissible(region: str | None, sheet_region: str | None = None) -> bool:
    """Could this printing be the box you own? Your own market's, or one with no label.
    For sources that treat the region as a constraint rather than a preference."""
    return rank(region, sheet_region)[0] in (_OWN, _UNLABELLED)


def own(region: str | None, sheet_region: str | None = None) -> bool:
    """Is this printing the box you own: your own market's, or one made for every market?
    Stricter than `admissible`, which also lets an unlabelled printing through: a badge
    that names the region must not claim a box it cannot place is yours."""
    return rank(region, sheet_region)[0] == _OWN
