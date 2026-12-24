"""Which Evercade cartridge a game is: its line and its number, for the shelf's spine.

There is no scan of an Evercade spine anywhere the shelf can reach: ScreenScraper has no
Evercade system, Cover Project never had an Evercade directory, and every one of the 52 on
the shelf showed the generic spine. But the spine is a simple, fixed design, and the box
renders on IGDB show it plainly: the box in its LINE's colour (red for the console line,
purple for arcade, blue for home computer), the cartridge's number in a white outlined
box at the top, a small EVERCADE wordmark under it, and the title in white capitals down
the middle. The colour and the number are the only things that differ, so a table of
cartridges is all it takes to print it. static/components/shelf/shelf.js draws it.

The numbers are Wikipedia's "List of Evercade games" (2026-12-24), which agrees with the
number printed on every render checked against it. A cartridge released after that just
draws the ordinary spine until it is added here; a title that is spelt differently on the
sheet does the same, so add an alias rather than guess.
"""
from __future__ import annotations

import re
import unicodedata

# line -> number -> title, as Blaze prints it
CARTS = {
    "console": {
        1: "Atari Collection 1",
        2: "Namco Museum Collection 1",
        3: "Data East Collection 1",
        4: "Interplay Collection 1",
        5: "Atari Collection 2",
        6: "Namco Museum Collection 2",
        7: "Interplay Collection 2",
        8: "Mega Cat Studios Collection 1",
        9: "Piko Interactive Collection 1",
        10: "Technōs Collection 1",
        11: "Xeno Crisis & Tanglewood",
        12: "The Oliver Twins Collection",
        13: "Atari Lynx Collection 1",
        14: "Atari Lynx Collection 2",
        15: "Jaleco Collection 1",
        16: "Piko Interactive Collection 2",
        17: "Indie Heroes Collection 1",
        18: "Worms Collection 1",
        19: "Codemasters Collection 1",
        20: "Mega Cat Studios Collection 2",
        21: "Intellivision Collection 1",
        22: "The Bitmap Brothers Collection 1",
        23: "Renovation Collection 1",
        24: "Gremlin Collection 1",
        25: "Morphcat Games Collection 1",
        26: "Intellivision Collection 2",
        27: "Alwa's Awakening & Cathedral",
        28: "Indie Heroes Collection 2",
        29: "Piko Interactive Collection 3",
        30: "The Sydney Hunter Collection",
        31: "Sunsoft Collection 1",
        32: "Full Void",
        33: "Duke Nukem Collection 1",
        34: "Duke Nukem Collection 2",
        35: "Goodboy Galaxy & Witch n' Wiz",
        36: "Demons of Asteborg & Astebros",
        37: "Indie Heroes Collection 3",
        38: "Sunsoft Collection 2",
        39: "Piko Interactive Collection 4",
        40: "Tomb Raider Collection 1",
        41: "Legacy of Kain Collection",
        42: "Metal Dragon & Life on Mars",
        43: "Indie Heroes Collection 4",
        44: "Broken Sword Collection",
        45: "Tomb Raider Collection 2",
        46: "Gremlin Collection 2",
        47: "Activision Collection 1",
        48: "Rare Collection 1",
        49: "The Turrican Collection",
        50: "Activision Collection 2",
        51: "Mega Cat Studios Collection 3",
        52: "Activision Collection 3",
        53: "Banjo-Kazooie Double Pack",
        54: "James Pond Collection",
    },
    "arcade": {
        1: "Technōs Arcade 1",
        2: "Data East Arcade 1",
        3: "Gaelco Arcade 1",
        4: "Atari Arcade 1",
        5: "Jaleco Arcade 1",
        6: "Gaelco Arcade 2",
        7: "Irem Arcade 1",
        8: "Toaplan Arcade 1",
        9: "Toaplan Arcade 2",
        10: "Piko Interactive Arcade 1",
        11: "Toaplan Arcade 3",
        12: "Data East Arcade 2",
        13: "Toaplan Arcade 4",
        14: "Atari Arcade 2",
        15: "Windjammers, Karnov & Friends",
        16: "Neo Geo Arcade 1",
        17: "Taito Arcade 1",
        18: "Taito Arcade 2",
        19: "Neo Geo Arcade 2",
        20: "Neo Geo Arcade 3",
        21: "Taito Arcade 3",
        22: "Neo Geo Arcade 4",
        23: "Visco Arcade 1",
        24: "Visco Arcade 2",
        25: "Neo Geo Arcade 5",
    },
    "computer": {
        1: "THEC64 Collection 1",
        2: "THEC64 Collection 2",
        3: "Team17 Collection 1",
        4: "Delphine Software Collection 1",
        5: "Home Computer Heroes Collection 1",
        6: "THEC64 Collection 3",
        7: "Thalamus Collection 1",
        8: "The Bitmap Brothers Collection 2",
        9: "Roguecraft DX",
        10: "The Llamasoft Collection",
        11: "The Doom Collection",
        12: "The Last Ninja and IK Collection",
    },
}

# The sheet's spelling, where it differs past what _norm folds, -> the table's title.
ALIASES = {
    "Metal Dragon / Life on Mars": "Metal Dragon & Life on Mars",
}


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"^the\s+", "", t.replace("&", " and ").replace("/", " and "))
    return re.sub(r"[^a-z0-9]", "", t)


_BY_TITLE = {_norm(t): {"line": line, "n": n}
             for line, carts in CARTS.items() for n, t in carts.items()}


def cart(title: str | None) -> dict | None:
    """{"line": "console" | "arcade" | "computer", "n": 47} for an Evercade title, or None."""
    t = ALIASES.get((title or "").strip(), title)
    return _BY_TITLE.get(_norm(t)) if t else None
