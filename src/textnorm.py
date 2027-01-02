"""Title normalisation: the one Python implementation, at named strictness levels.

Every source that compares a title against ours used to carry its own hand-rolled
"lowercase it and strip the punctuation", and the copies drifted (#61). They are not all
the same job, though, and several of them produce KEYS that are stored or compared against
stored data, so they cannot simply be merged into the strictest one. A level here is one
caller's exact behaviour given a name, built from the shared steps below, so a new source
picks a level instead of writing another copy.

THE LEVELS, roughly loosest-to-most-processed (`normalize(text, level)` dispatches on
the name; each also has its own function):

  "alnum"        `alnum`: lowercase, then keep ASCII [a-z0-9] only. No accent folding, so
                 an accented letter is DROPPED ("Pokémon" -> "pokmon"). The comparison key
                 of manuals.py, khinsider.py and dexle.py. Dexle's puzzle `accept` lists are
                 built with it and cached, and static/dexle.js mirrors it (normAlnum) for its
                 "already tried that" check, so it must not change.
  "no_articles"  `no_articles`: gametdb.title_key. Lowercase, every standalone the/a/an
                 dropped wherever it sits, then [a-z0-9] only. Deliberately aggressive:
                 GameTDB's titles carry subtitle punctuation and trademark noise ours don't.
  "words"        `words`: gamerankings._norm. Lowercase, apostrophes deleted (so "Don't"
                 stays one word), other punctuation runs -> one space, ONE leading article
                 dropped. The keys of the frozen archive baked into data/gamerankings.json;
                 tools/gamerankings.py builds that archive with this same function, which is
                 what keeps the two "in step" now that they share it.
  "folded"       `folded`: tools/nas_index.norm. Japanese long vowels spelled out (see
                 `expand_long_vowels`), accents stripped, "Legend of Zelda, The" un-inverted,
                 a leading article dropped, "&" -> "and", punctuation -> spaces. `squash=True`
                 joins the words ("ninja warriors" -> "ninjawarriors").
  "match"        `match_key`: MatchValidator.normalize, the row identity. It is the title
                 part of every match key (matchkey.py), so it is baked into every provider's
                 cache, data/covers-resolved.json and data/screenscraper.json. Do not change
                 its output without regenerating all of those.

tools/tests/text_normalization.py pins every level against a frozen copy of the function it
replaced, on awkward titles and on every title the baked data files carry.

ROMAN NUMERALS (#62). The "match" level folds a whitespace token to its number when the
token, reduced to its letters and digits, parses as a strict Roman numeral (the `roman`
package) worth at most 20: "VII" -> "7", "II:" -> "2", and a lone "I", "V" or "X" too
("Mega Man X" -> "megaman10"). The package also reads "N" as 0, so "N" becomes "0" (since
roman 5.1 only with special_case=True, which roman_numeralize passes). Those quirks are in
stored keys and stay. The browser shares ONE rule between search and Health
(static/textnorm.js, numeralValue): the same strict spellings and the same ceiling of 20,
but among single letters only V and X, so a lone "I" stays a word there, and no "N". Nothing
in the browser compares a folded numeral against a key computed here, so that difference is
harmless; a row's server key travels with it in `_k` instead.

`roman` and `unidecode` are imported lazily, inside the "match" level only. tools/nas_index.py
runs on a workstation with nothing but the standard library, and it imports this module.
"""

from __future__ import annotations

import html
import re
import unicodedata

LEVELS = ("alnum", "no_articles", "words", "folded", "match")

# ---- shared steps -----------------------------------------------------------------

_NOT_ALNUM = re.compile(r"[^a-z0-9]")
_NOT_ALNUM_RUN = re.compile(r"[^a-z0-9]+")
_SPACES = re.compile(r"\s+")
_LEADING_ARTICLE = re.compile(r"^(the|a|an)\s+")
_ANY_ARTICLE = re.compile(r"\b(the|a|an)\b")
_TRAILING_ARTICLE = re.compile(r"^(.*?),\s*(the|a|an)\b")      # "Legend of Zelda, The"
_TRAILING_TAG = re.compile(r"( (\(|\[)[^\(\)\[\]]+(\)|\]))$")    # " (2004)", " [VR]"

# Japanese long vowels, written with a macron in the sheet ("Kōryū no Mimi") and spelled
# out by most sources ("Kouryuu no Mimi"). ō is the odd one out: sources write it "ou"
# AND "oo" ("Chou Aniki", "Oosouji"), so its second letter is a parameter.
MACRONS = {"a": "ā", "e": "ē", "i": "ī", "o": "ō", "u": "ū"}


def expand_long_vowels(text: str, long_o: str = "u", vowels: str = "aeiou") -> str:
    """Spell macron vowels out: "Kōryū" -> "Kouryuu" (long_o="u") or "Kooryuu" ("o").

    Expand BEFORE stripping accents. Strip first and the macron collapses to a bare vowel,
    so "Kōryū" and "Kouryuu" never meet. `vowels` limits which macrons are expanded: the
    "match" level expands only ō and ū (vowels="ou") and lets unidecode reduce the rest
    to a bare vowel. Its keys are stored, so that stays as it was.
    """
    for vowel in vowels:
        mark = MACRONS[vowel]
        second = long_o if vowel == "o" else vowel
        text = text.replace(mark, vowel + second).replace(mark.upper(), vowel.upper() + second)
    return text


def strip_marks(text: str) -> str:
    """Drop combining marks: "Pokémon" -> "Pokemon", "Götzendiener" -> "Gotzendiener".

    NFKD, so compatibility forms unfold too ("ﬁ" -> "fi", "²" -> "2"). Case is kept.
    """
    return "".join(ch for ch in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(ch))


# ---- the levels ---------------------------------------------------------------------

def alnum(text: str) -> str:
    """"alnum": lowercase, ASCII letters and digits only. "Pokémon" -> "pokmon"."""
    return _NOT_ALNUM.sub("", (text or "").lower())


def no_articles(text: str) -> str:
    """"no_articles": every standalone the/a/an removed, then letters and digits only."""
    return _NOT_ALNUM.sub("", _ANY_ARTICLE.sub(" ", (text or "").lower()))


def words(text: str) -> str:
    """"words": apostrophes deleted, punctuation runs -> one space, a leading article dropped."""
    t = (text or "").lower().replace("’", "").replace("'", "")
    t = _NOT_ALNUM_RUN.sub(" ", t).strip()
    t = _LEADING_ARTICLE.sub("", t)
    return _SPACES.sub(" ", t)


def folded(text: str, squash: bool = False) -> str:
    """"folded": long vowels spelled out, accents stripped, articles and "&" settled."""
    t = expand_long_vowels(text or "")
    t = strip_marks(t).lower()
    t = _TRAILING_ARTICLE.sub(r"\2 \1", t)
    t = _LEADING_ARTICLE.sub("", t)
    t = t.replace("&", " and ")
    t = _NOT_ALNUM_RUN.sub(" ", t).strip()
    t = _SPACES.sub(" ", t)
    return t.replace(" ", "") if squash else t


def roman_numeralize(text: str, _max: int = 20) -> str:
    """Whitespace tokens that are Roman numerals worth <= `_max` become their number.

    A token is judged on its letters and digits only ("II:" -> "2"), by the `roman`
    package's strict parser. The whitespace is collapsed to single spaces either way.
    This is the "match" level's rule; see the module docstring for the browser's.
    """
    import roman                     # lazy: see the module docstring

    def one(token: str) -> str:
        try:
            # special_case=True keeps "N" -> 0 (roman >= 5.1 gates it behind this flag).
            num = roman.fromRoman("".join(filter(str.isalnum, token)).upper(), special_case=True)
        except roman.InvalidRomanNumeralError:
            return token
        return token if num > _max else str(num)

    return " ".join(one(token) for token in text.split())


def match_key(text) -> str:
    """"match": MatchValidator.normalize, the title part of every row's match key.

    Strips trademark/copyright signs, spells ō/ū out, folds Roman numerals <= 20,
    unescapes HTML, casefolds, turns "&" into "and", drops ONE trailing "(…)" / "[…]"
    tag, transliterates to ASCII and keeps letters and digits. The order of those steps
    is part of the key; it is reproduced exactly.
    """
    from unidecode import unidecode  # lazy: see the module docstring

    s = str(text).replace("™", "").replace("®", "").replace("©", "")
    s = roman_numeralize(expand_long_vowels(s, vowels="ou"))
    s = html.unescape(s).casefold().replace("&", "and")
    s = unidecode(_TRAILING_TAG.sub("", s)).strip()
    return "".join(filter(str.isalnum, s))


_BY_LEVEL = {"alnum": alnum, "no_articles": no_articles, "words": words,
             "folded": folded, "match": match_key}


def normalize(text, level: str = "match") -> str:
    """The key of `text` at a named level (see LEVELS and the module docstring)."""
    try:
        fn = _BY_LEVEL[level]
    except KeyError:
        raise ValueError(f"unknown normalisation level {level!r}; one of {LEVELS}") from None
    return fn(text)


# ---- furniture: the packaging a source wraps a game's name in ------------------------

# Region and disc tags. A tag is a paren whose text STARTS with one of these codes (no word
# boundary: "(USA, Europe)", "(Japan) (Rev 1)"), up to its closing paren.
REGION_CODES = ("usa", "us", "eu", "europe", "jp", "japan", "pal", "ntsc", "world")
DISC = r"disc\s*\d+"


def region_paren(*codes: str) -> re.Pattern:
    """A pattern for "(…)" tags whose text starts with any of `codes` (regex fragments)."""
    return re.compile(r"\((?:" + "|".join(codes) + r")[^)]*\)", re.I)


_EMPTY_PAREN = re.compile(r"\(\s*\)")


def strip_furniture(name: str, furniture: re.Pattern, region: re.Pattern) -> str:
    """`name` without its region tags and the source's packaging words.

    `furniture` is the part that is legitimately per-source: a manual scan is wrapped in
    "manual" / "instruction booklet", an album in "Original Soundtrack". The region tags go
    first, then the furniture words, then the empty parens they leave behind, and the edges
    are trimmed of separators ("Chrono Trigger - OST" -> "Chrono Trigger").
    """
    s = region.sub(" ", name or "")
    s = furniture.sub(" ", s)
    s = _EMPTY_PAREN.sub(" ", s)
    return _SPACES.sub(" ", s).strip(" -–—:_")
