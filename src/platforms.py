"""One platform key: the sheet's own platform name.

The spreadsheet's Platform cell is an ExcelPlatform value ("SNES", "Nintendo
GameCube", "Sega Genesis"), and that value is the canonical key every per-platform
table is written against: which case a box comes in (shelf.py), which spine a box
wears, which medium is inside it, which storefront launches it, which RomM folder
holds it, which completion bucket a playthrough lands in (the static/*.js tables).

Those tables used to fold alternate spellings each in its own way: the shelf's spine
table lowercased and carried "psx" and "mega drive", the case table carried both
"Super Nintendo Entertainment System" and "SNES", the media table matched only the
exact string, and the launch tables matched exactly but had keys the sheet never
spells. `platform_key()` is now the only place a spelling folds. The tables carry
one row per platform, keyed by the sheet's name, and a tools/tests guard rejects a
key that is not an ExcelPlatform value.

The UI does not fold at all. Every platform string it sees comes from the server:
a row's `platform` is the sheet's cell, and the shelf payload's `p` passes through
`platform_key()` here. So the browser looks its tables up with the string as served.

This is NOT constants.PLATFORM_NAMES. That table maps a sheet platform to what OTHER
sites call it, and read backwards it collides ("snes" is listed under BS-X, "ds"
under DSiWare, "android" under Amazon Fire TV). An alias here must name exactly one
platform.
"""

from __future__ import annotations

from excel_game import ExcelPlatform

# Lowercased, so the fold is case-blind like the match key (matchkey.py lowercases the
# platform, and shelf.py reads a platform back out of a key).
_CANONICAL = {p.value.lower(): p.value for p in ExcelPlatform}

# Other spellings of a sheet platform, lowercased -> the sheet's name. These are the
# spellings the per-feature tables used to accept; none of them is how the sheet spells
# a platform, so none can shadow one (tools/tests/platform_keys.py checks).
PLATFORM_ALIASES = {
    "nintendo entertainment system": "NES",
    "super nintendo entertainment system": "SNES", "super nintendo": "SNES",
    "n64": "Nintendo 64",
    "gamecube": "Nintendo GameCube",
    "wii": "Nintendo Wii",
    "wii u": "Nintendo Wii U",
    "switch": "Nintendo Switch",
    "switch 2": "Nintendo Switch 2",
    "3ds": "Nintendo 3DS",
    "ds": "Nintendo DS", "nds": "Nintendo DS",
    "nintendo game boy": "Game Boy",
    "nintendo game boy color": "Game Boy Color",
    "nintendo game boy advance": "Game Boy Advance",
    "nintendo virtual boy": "Virtual Boy",
    "playstation 1": "PlayStation", "ps1": "PlayStation", "psx": "PlayStation",
    "ps one": "PlayStation",
    "ps2": "PlayStation 2",
    "ps3": "PlayStation 3",
    "ps4": "PlayStation 4",
    "ps5": "PlayStation 5",
    "psp": "PlayStation Portable",
    "ps vita": "PlayStation Vita", "vita": "PlayStation Vita",
    # "xbox series x" is also what a naive split of a match key yields, since the
    # sheet's name for it has a "|" in it.
    "xbox series x": "Xbox Series X|S", "xbox series s": "Xbox Series X|S",
    "xbox series": "Xbox Series X|S",
    "genesis": "Sega Genesis", "mega drive": "Sega Genesis",
    "sega mega drive": "Sega Genesis",
    "game gear": "Sega Game Gear",
    "dreamcast": "Sega Dreamcast",
    "saturn": "Sega Saturn",
    "snk neo geo cd": "Neo-Geo CD",
}


def platform_key(name):
    """The sheet's name for a platform, from any spelling of it.

    Case and surrounding whitespace don't matter, and the aliases above fold onto the
    platform they name. A string that names no sheet platform comes back trimmed but
    otherwise as given, so a lookup with it misses rather than guessing. Anything that
    is not a string (None, a blank cell) comes back unchanged.
    """
    if not isinstance(name, str):
        return name
    s = name.strip()
    f = s.lower()
    return _CANONICAL.get(f) or PLATFORM_ALIASES.get(f) or s


def platform_of_match_key(key: str) -> str:
    """The platform spelled inside a match key, '<title>|<platform>|<year>' with an
    optional '#<region>' on the end (matchkey.py). The normalised title and the year
    never contain '|', but one platform does ("Xbox Series X|S"), so the platform is
    everything between the first '|' and the last."""
    mk = (key or "").rsplit("#", 1)[0]
    if mk.count("|") < 2:
        return ""
    return mk.split("|", 1)[1].rsplit("|", 1)[0]
