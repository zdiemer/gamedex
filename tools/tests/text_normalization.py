#!/usr/bin/env python3
"""PYTHONPATH=src python tools/tests/text_normalization.py (needs roman + unidecode for "match").

src/textnorm.py replaced eight hand-rolled title normalisers (#61). Several of them make
KEYS that are stored or compared against stored data: every match key (provider caches,
data/covers-resolved.json, data/screenscraper.json), the GameRankings archive baked into
data/gamerankings.json, Dexle's cached accept lists. Each one is frozen below exactly as it
was before the move. The test proves the shared level its caller now uses gives the same
output, byte for byte, on a set of awkward titles plus every title the baked data files
carry.

The furniture strippers are the exception, on purpose (#71). khinsider's must be
unchanged; manuals' now also strips "(Disc N)" tags and a trailing ":", and only that.
"""
from __future__ import annotations

import html
import importlib.util
import json
import pathlib
import re
import sys
import unicodedata
import unittest

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "src"))

import textnorm  # noqa: E402

try:                                   # the "match" level's two dependencies
    import roman
    from unidecode import unidecode
    HAVE_MATCH_DEPS = True
except ImportError:                    # a bare workstation: the other levels still run
    HAVE_MATCH_DEPS = False


# ---- the functions textnorm replaced, frozen verbatim --------------------------------

def legacy_match_romanize(string):                       # MatchValidator.romanize
    return (string.replace("ō", "ou").replace("ū", "uu")
            .replace("Ō", "Ou").replace("Ū", "Uu"))


def legacy_roman_numeralize(string, _max=20):             # MatchValidator.roman_numeralize
    def try_roman_numeralize(_str):
        try:
            _filter_str = "".join(filter(str.isalnum, _str))
            _num = roman.fromRoman(_filter_str.upper())
            if _num > _max:
                return _str
            return str(_num)
        except roman.InvalidRomanNumeralError:
            return _str
    return " ".join([try_roman_numeralize(_str) for _str in string.split()])


def legacy_match_normalize(string):                      # MatchValidator.normalize
    string = str(string)
    return "".join(filter(str.isalnum, unidecode(re.sub(
        r"( (\(|\[)[^\(\)\[\]]+(\)|\]))$", "",
        html.unescape(legacy_roman_numeralize(legacy_match_romanize(
            string.replace("™", "").replace("®", "").replace("©", ""))))
        .casefold().replace("&", "and"),
    )).strip()))


def legacy_alnum(s):          # manuals._norm, khinsider._norm, dexle._norm, app.py's lambdas
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def legacy_gamerankings(t):   # src/gamerankings._norm and its twin tools/gamerankings.norm
    t = (t or "").lower().replace("’", "").replace("'", "")
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    t = re.sub(r"^(the|a|an)\s+", "", t)
    return re.sub(r"\s+", " ", t)


def legacy_gametdb(s):        # gametdb.title_key (tools/gametdb_covers.py imports it)
    s = (s or "").lower()
    s = re.sub(r"\b(the|a|an)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


_NAS_MACRON = {"ō": "ou", "ū": "uu", "ā": "aa", "ē": "ee", "ī": "ii",
               "Ō": "ou", "Ū": "uu", "Ā": "aa", "Ē": "ee", "Ī": "ii"}


def legacy_nas(t, squash=False):                          # tools/nas_index.norm
    for k, v in _NAS_MACRON.items():
        t = (t or "").replace(k, v)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"^(.*?),\s*(the|a|an)\b", r"\2 \1", t)
    t = re.sub(r"^(the|a|an)\s+", "", t)
    t = t.replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    t = re.sub(r"\s+", " ", t)
    return t.replace(" ", "") if squash else t


def legacy_igdb_fold(title):                              # igdb._fold
    return "".join(ch for ch in unicodedata.normalize("NFKD", title)
                   if not unicodedata.combining(ch))


_IGDB_LONG = {"ā": "aa", "ē": "ee", "ī": "ii", "ū": "uu", "Ā": "Aa", "Ē": "Ee", "Ī": "Ii", "Ū": "Uu"}


def legacy_igdb_romanize(title, long_o):                  # igdb._romanize
    for mark, spelled in _IGDB_LONG.items():
        title = title.replace(mark, spelled)
    return title.replace("ō", "o" + long_o).replace("Ō", "O" + long_o)


_LEGACY_MANUALS_FURNITURE = re.compile(
    r"\b(manual|instruction[s]?|booklet|scan[s]?|pdf|complete|hq|high\s*quality|"
    r"official|game|guide|insert|box\s*art|cover)\b", re.I)
_LEGACY_MANUALS_REGION = re.compile(
    r"\((?:usa|us|u|eu|europe|jp|japan|j|pal|ntsc|world|en|fr|de)[^)]*\)", re.I)


def legacy_manuals_strip(name):                           # manuals._strip_furniture
    s = _LEGACY_MANUALS_REGION.sub(" ", name or "")
    s = _LEGACY_MANUALS_FURNITURE.sub(" ", s)
    s = re.sub(r"\(\s*\)", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -–—_")


_LEGACY_KH_FURNITURE = re.compile(
    r"\b(original\s+sound(?:\s*track|\s*version)?|original\s+game\s+soundtrack|"
    r"arranged\s+soundtrack|complete\s+soundtrack|full\s+soundtrack|soundtrack|"
    r"original\s+version|game\s+music|ost|osv|bgm|vocal\s+collection|"
    r"the\s+definitive\s+soundtrack)\b", re.I)
_LEGACY_KH_REGION = re.compile(
    r"\((?:usa|us|eu|europe|jp|japan|pal|ntsc|world|disc\s*\d+)[^)]*\)", re.I)


def legacy_khinsider_strip(name):                         # khinsider._strip_furniture
    s = _LEGACY_KH_REGION.sub(" ", name or "")
    s = _LEGACY_KH_FURNITURE.sub(" ", s)
    s = re.sub(r"\(\s*\)", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -–—:_")


# ---- the corpus --------------------------------------------------------------------

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII",
         "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXIV", "XL", "L", "XC",
         "C", "CD", "D", "CM", "M", "MCMXCIX", "MMMCMXCIX", "MMMM", "IIII", "VX", "IC", "N",
         "iv", "Xi", "mix", "MiX", "civ", "dc", "II:", "IV.", "(II)", "X-Men", "XIII-2"]

TITLES = [
    "", " ", "  The  Legend   of Zelda ", "The Legend of Zelda", "Legend of Zelda, The",
    "A Boy and His Blob", "An American Tail", "Theme Park", "Another World", "Anarchy",
    "A-Train", "Ys I & II", "Ratchet & Clank", "Ratchet &amp; Clank", "Tom &amp;amp; Jerry",
    "Final Fantasy VII", "Final Fantasy XIV: A Realm Reborn", "FINAL FANTASY XV",
    "Final Fantasy X-2", "Final Fantasy XIII-2", "Final Fantasy XVI", "Rocky V", "Rocky XX",
    "Super Street Fighter II Turbo", "Street Fighter II: The World Warrior", "Mega Man X",
    "Mega Man X8", "I Am Setsuna", "Civilization IV", "Civilization VI (2016)",
    "Grand Theft Auto V", "Sonic N", "Ys Origin", "Mix", "Mixx", "Dragon Quest XI S",
    "Kingdom Hearts II.8", "Ōkami", "Ōkami HD", "Kōryū no Mimi", "Chō Jikū Yōsai Macross",
    "Ōsōji", "Kyūkyoku Tiger", "Bōken Jidai Katsugeki Goemon", "Shin Megami Tensei: Nocturne",
    "Dragon Quest: Yūsha Abel Densetsu", "Mārio", "Ēiyū Densetsu", "Īsu", "ŌKAMIDEN",
    "Pokémon™ Red", "Pokémon Red Version", "POKéMON", "Pokemon Legends: Z-A",
    "Götzendiener", "Ñandú", "Crème brûlée", "Æon Flux", "Œuvre", "Straße", "İstanbul",
    "Déjà Vu", "naïve", "Señor", "ﬁnal ﬁght", "Zeit²", "ClayFighter 63⅓", "Police 24/7",
    "Halo®", "SEGA©", "Tetris™ Effect", "Spider-Man", "Marvel's Spider-Man 2",
    "Don't Starve", "Don’t Starve", "Assassin's Creed IV", "Q.U.B.E.", "N++", "L.A. Noire",
    "Resident Evil 4 [VR]", "Resident Evil 4 (2005)", "Resident Evil 2 (Remake) (2019)",
    "Game (USA)", "Game (U) [!]", "Game (Europe) (En,Fr,De)", "(Japan) Game", "Game ()",
    "Batman: Arkham Asylum - Game of the Year Edition", "Half-Life 2: Episode One",
    "Chrono Trigger: Resurrection - Premium OST", "Chrono Trigger Original Sound Version",
    "Persona 4 Golden", "Persona 3 FES", "Shin Megami Tensei IV: Apocalypse",
    "ドラゴンクエスト", "ファイナルファンタジーVII", "大神", "Hàn Xìn", "Hello·World",
    "Steins;Gate Elite", "Death Stranding: Director's Cut", "Wii Sports + Wii Sports Resort",
    "Bayonetta 3 / Bayonetta Origins", "tab\tseparated", "new\nline", "Ⅱ", "Ⅻ",
    "Ⅳ Remake", "Ｆｕｌｌｗｉｄｔｈ", "Kingdom Hearts 358/2 Days", "#IDARB", "99Vidas",
    "1942", "'Splosion Man", "...And Justice", "Elden Ring: Shadow of the Erdtree",
    "Thé Game", "À la carte", "The", "A", "An", "the the", ", The", "Legend, A",
]

FURNITURE_NAMES = [
    "Super Mario World (USA) Manual", "Super Mario World (U) instruction booklet",
    "Mega Man 2 NES Manual", "Final Fantasy VII (Disc 1) (USA) manual", "Zelda: manual",
    "Chrono Trigger (Japan) - Official Guide", "Game (Deluxe Edition) scans",
    "Game (France) booklet", "Game (Unl) manual", "Game () manual", "Myst (Disc 2)",
    "Chrono Trigger Original Sound Version", "Zelda Original Soundtrack",
    "Final Fantasy VII: Original Soundtrack (Disc 2)", "Persona 5 OST: Vocal Collection",
    "Undertale Yellow - OST", "Game (Deluxe Edition) Soundtrack", "Game (Unused Tracks) OST",
    "Mother 3 (Japan) Game Music", "Hades II - Original Soundtrack", "", "   ",
]


def _tool(name):
    """tools/<name>.py by path: tools/gamerankings.py shares its name with src/'s."""
    spec = importlib.util.spec_from_file_location(f"tool_{name}", REPO / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load(name):
    for base in (pathlib.Path("/app/data"), REPO / "data"):
        path = base / name
        if path.exists():
            return json.loads(path.read_text())
    return None


def corpus():
    """Hand-picked titles, roman numerals in context, and every title the baked data holds."""
    out = list(TITLES)
    for r in ROMAN:
        out += [r, f"Game {r}", f"Game {r}: Subtitle", f"{r} Game", f"Final Fantasy {r} (2004)"]
    ss = _load("screenscraper.json")
    if ss:
        out += [g.get("name") or "" for g in ss.get("games", {}).values()]
        out += [k.split("|")[0] for k in ss.get("games", {})]
    gr = _load("gamerankings.json")
    if gr:
        out += [k.split("|")[0] for k in gr]
    return list(dict.fromkeys(out))


CORPUS = corpus()


class LevelsReproduceTheirCallers(unittest.TestCase):
    def assertSame(self, label, legacy, new, inputs=CORPUS):
        bad = [(t, legacy(t), new(t)) for t in inputs if legacy(t) != new(t)]
        self.assertEqual(bad[:10], [], f"{label}: {len(bad)} of {len(inputs)} differ")

    def test_corpus_is_representative(self):
        self.assertGreater(len(CORPUS), 500)

    @unittest.skipUnless(HAVE_MATCH_DEPS, "roman/unidecode not installed")
    def test_match_level_is_matchvalidator_normalize(self):
        self.assertSame("match", legacy_match_normalize, textnorm.match_key)
        self.assertSame("normalize(match)", legacy_match_normalize,
                        lambda t: textnorm.normalize(t, "match"))
        self.assertSame("roman_numeralize", legacy_roman_numeralize, textnorm.roman_numeralize)
        self.assertSame("roman_numeralize(_max=3999)",
                        lambda t: legacy_roman_numeralize(t, 3999),
                        lambda t: textnorm.roman_numeralize(t, 3999))
        try:
            from match_validator import MatchValidator
        except ImportError:            # edit_distance missing: textnorm alone is still proven
            return
        v = MatchValidator()
        self.assertSame("MatchValidator.normalize", legacy_match_normalize, v.normalize)
        self.assertSame("MatchValidator.romanize", legacy_match_romanize, v.romanize)
        self.assertSame("MatchValidator.roman_numeralize", legacy_roman_numeralize,
                        v.roman_numeralize)

    @unittest.skipUnless(HAVE_MATCH_DEPS, "roman/unidecode not installed")
    def test_match_level_examples(self):
        for title, key in [("Final Fantasy XIV", "finalfantasy14"), ("Mega Man X", "megaman10"),
                           ("I Am Setsuna", "1amsetsuna"), ("Ys I & II", "ys1and2"),
                           ("Pokémon™ Red", "pokemonred"), ("Kōryū no Mimi", "kouryuunomimi"),
                           ("Civ IV (2005)", "civ4"), ("Rocky XXI", "rockyxxi"),
                           ("Sonic N", "sonic0"), ("Street Fighter II: Turbo", "streetfighter2turbo")]:
            self.assertEqual(textnorm.match_key(title), key, title)

    def test_alnum_level(self):
        self.assertSame("alnum", legacy_alnum, textnorm.alnum)
        self.assertSame("normalize(alnum)", legacy_alnum, lambda t: textnorm.normalize(t, "alnum"))
        self.assertEqual(textnorm.alnum(None), "")
        self.assertEqual(textnorm.alnum("Pokémon"), "pokmon")

    def test_words_level_keeps_the_gamerankings_archive(self):
        self.assertSame("words", legacy_gamerankings, textnorm.words)
        self.assertEqual(textnorm.words(None), "")
        self.assertIs(_tool("gamerankings").norm, textnorm.words)   # builds the archive
        try:
            import gamerankings                   # src/: looks the archive up
        except ImportError:
            return
        self.assertIs(gamerankings._norm, textnorm.words)

    def test_no_articles_level_is_gametdb_title_key(self):
        self.assertSame("no_articles", legacy_gametdb, textnorm.no_articles)
        self.assertEqual(textnorm.no_articles(None), "")

    def test_folded_level_is_nas_index_norm(self):
        self.assertSame("folded", legacy_nas, textnorm.folded)
        self.assertSame("folded squash", lambda t: legacy_nas(t, True),
                        lambda t: textnorm.folded(t, squash=True))
        self.assertIs(_tool("nas_index").norm, textnorm.folded)    # stdlib only

    def test_igdb_query_spellings(self):
        self.assertSame("strip_marks", legacy_igdb_fold, textnorm.strip_marks)
        for long_o in ("u", "o"):
            self.assertSame(f"expand_long_vowels({long_o})",
                            lambda t: legacy_igdb_romanize(t, long_o),
                            lambda t: textnorm.expand_long_vowels(t, long_o))
        self.assertSame("expand_long_vowels(ou)", legacy_match_romanize,
                        lambda t: textnorm.expand_long_vowels(t, vowels="ou"))

    def test_unknown_level_is_an_error(self):
        with self.assertRaises(ValueError):
            textnorm.normalize("x", "strictest")


class FurnitureStripper(unittest.TestCase):
    """#71: one stripper, the per-source furniture passed in as data."""

    def setUp(self):
        self.names = FURNITURE_NAMES + CORPUS
        self.manuals_region = textnorm.region_paren(
            *textnorm.REGION_CODES, "u", "j", "en", "fr", "de", textnorm.DISC)
        self.kh_region = textnorm.region_paren(*textnorm.REGION_CODES, textnorm.DISC)

    def test_khinsider_is_unchanged(self):
        new = lambda n: textnorm.strip_furniture(n, _LEGACY_KH_FURNITURE, self.kh_region)
        bad = [n for n in self.names if new(n) != legacy_khinsider_strip(n)]
        self.assertEqual(bad, [])

    def test_manuals_only_gains_disc_tags_and_a_trailing_colon(self):
        new = lambda n: textnorm.strip_furniture(n, _LEGACY_MANUALS_FURNITURE, self.manuals_region)
        for n in self.names:
            if re.search(r"\(\s*disc\s*\d", n, re.I) or ":" in n:
                continue
            self.assertEqual(new(n), legacy_manuals_strip(n), n)
        self.assertEqual(new("Final Fantasy VII (Disc 1) (USA) manual"), "Final Fantasy VII")
        self.assertEqual(legacy_manuals_strip("Final Fantasy VII (Disc 1) (USA) manual"),
                         "Final Fantasy VII (Disc 1)")
        self.assertEqual(new("Zelda: manual"), "Zelda")
        self.assertEqual(new("Zelda (France) booklet"), "Zelda")     # still a prefix match

    def test_khinsider_keeps_album_subtitles(self):
        strip = lambda n: textnorm.strip_furniture(n, _LEGACY_KH_FURNITURE, self.kh_region)
        self.assertEqual(strip("Game (Deluxe Edition) Soundtrack"), "Game (Deluxe Edition)")
        self.assertEqual(strip("Final Fantasy VII: Original Soundtrack (Disc 2)"), "Final Fantasy VII")

    def test_modules_use_it(self):
        try:
            import manuals
            import khinsider
        except ImportError:            # requests / curl_cffi missing outside the image
            self.skipTest("app dependencies not installed")
        self.assertEqual(manuals._REGION_PAREN.pattern, self.manuals_region.pattern)
        self.assertEqual(khinsider._REGION_PAREN.pattern, self.kh_region.pattern)
        for n in self.names:
            self.assertEqual(khinsider._strip_furniture(n), legacy_khinsider_strip(n), n)


if __name__ == "__main__":
    unittest.main(verbosity=2)
