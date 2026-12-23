"use strict";

/* Title normalisation: the one browser implementation (#61).

   Search, Health, relations, challenges, the timeline, Dexle, the events and the
   autocomplete each used to fold titles with their own copy of "lowercase, strip accents,
   drop punctuation", and the copies drifted. Most of them only compare text with other
   text in the browser, so they could share this outright. Where a site has a job of its
   own (Health's typo key, search's query numerals) it builds on these steps and says why.

   Loaded first, and it reads no other globals, so any script can use it, and a VM test can
   load it before the feature it tests. The Python side is src/textnorm.py. Only one level
   here has to agree with a key the server computes: normAlnum, which is the server's
   "alnum" level and judges Dexle guesses. The rest are browser-only. A row's server match
   key already travels in its `_k`, so nothing here reproduces textnorm.match_key (see
   catalogue.js). */

// Combining accents (NFD splits "é" into "e" + U+0301), plus everything else Unicode calls
// a diacritic: spacing accents (´ ¨ ^ `), the middle dot, kana voicing marks.
const _TN_MARKS = /[\u0300-\u036f\p{Diacritic}]/gu;

// Lowercase with the accents stripped: "Pokémon" -> "pokemon". The base step.
const foldAccents = (s) => String(s || "").toLowerCase().normalize("NFD").replace(_TN_MARKS, "");

// ALNUM, = textnorm.alnum: lowercase, ASCII letters and digits only, NO accent folding
// ("Pokémon" -> "pokmon"). Use it where the browser must agree with the server's "alnum"
// judgement (Dexle's guesses), or for a plain letters-only test (palindromes).
const normAlnum = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

// NAME: accents folded, then letters and digits only ("Pokémon: Red" -> "pokemonred"). The
// browser's join key of last resort (relNorm), Health's duplicate key, the studio lists.
const normName = (s) => foldAccents(s).replace(/[^a-z0-9]/g, "");

// WORDS: compatibility-folded ("ﬁ" -> "fi", fullwidth -> ASCII), accents stripped, and every
// run of anything else one space: "Name: Subtitle" -> "name subtitle". The autocomplete's
// fold (acFold), where each typed word must appear somewhere in the title.
const normWords = (s) => String(s || "").toLowerCase().normalize("NFKD").replace(_TN_MARKS, "")
  .replace(/[^a-z0-9]+/g, " ").trim();

// SEARCH: the search box's fold, applied to the query AND the haystack. Four steps:
//   • lowercase, accents stripped: "pokemon" matches "Pokémon", "naive" matches "naïve".
//   • "&" → " and ": "ratchet and clank" matches "Ratchet & Clank".
//   • drop punctuation: "dont" matches "Don't", "qube" matches "Q.U.B.E", "spiderman"
//     matches "Spider-Man". Punctuation is DELETED, not split on, so the letters close up
//     ("Q.U.B.E" → "qube"). A single letter still matches ("qube" starts with "q"), so
//     "q" → "Q.U.B.E" keeps working.
// \p{P} is Unicode *punctuation* only, so letters of every script (CJK included) and
// symbols like "+" ("N++") survive. The "&" pass runs first, before the punctuation strip
// can delete it.
const foldText = (s) => foldAccents(String(s)).replace(/&/g, " and ").replace(/\p{P}/gu, "");

/* ---- Roman numerals (#62): ONE browser rule --------------------------------------------
   A word is a numeral when it is the canonical spelling of 1..20 ("iiii" and "vx" are not)
   AND it has at least two letters, or is "v" or "x". Search and Health both use it, in both
   directions.
     • A lone i/l/c/d/m stays a word: "I Am Setsuna" is not "1 Am Setsuna", and a typed "1"
       must not go looking for every "i".
     • 20 is the server's ceiling too, and for the same reason: past it the canonical
       spellings are mostly words. "DX" is 510, "MIX" 1009, "XL" 40, "CIV" 104, "DC" 600, so
       under a 3999 ceiling "Link's Awakening DX" keyed as a sequel numbered 510 and a typed
       "2000" searched for every "mm" ("Summer", "Hammer").
   The server's rule (textnorm.roman_numeralize, baked into every stored match key) differs
   in two ways: it DOES fold a lone "I", and it reads "N" as 0. Nothing in the browser
   compares a folded numeral against a key the server computed, so that is harmless, but
   don't use this one to rebuild a match key: the row's `_k` already carries it. */
const NUMERAL_MAX = 20;
const _ROMAN_DIGITS = [[1000, "m"], [900, "cm"], [500, "d"], [400, "cd"], [100, "c"], [90, "xc"],
                       [50, "l"], [40, "xl"], [10, "x"], [9, "ix"], [5, "v"], [4, "iv"], [1, "i"]];
// n -> its canonical lowercase spelling, or null outside 1..3999. No single-letter rule.
function arabicToRoman(n) {
  if (!(n >= 1 && n <= 3999)) return null;
  let r = "", x = n;
  for (const [val, sym] of _ROMAN_DIGITS) while (x >= val) { r += sym; x -= val; }
  return r;
}
// A lowercase roman spelling -> its value, or null unless it is canonical. No single-letter rule.
function romanToArabic(s) {
  const M = { i: 1, v: 5, x: 10, l: 50, c: 100, d: 500, m: 1000 };
  let n = 0, prev = 0;
  for (let i = s.length - 1; i >= 0; i--) {
    const v = M[s[i]];
    if (!v) return null;
    if (v < prev) n -= v; else { n += v; prev = v; }
  }
  return arabicToRoman(n) === s ? n : null;
}
// THE rule: a lowercase word's value as a roman numeral, or null.
function numeralValue(w) {
  if (!(w.length >= 2 || w === "v" || w === "x")) return null;
  const n = romanToArabic(w);
  return n != null && n <= NUMERAL_MAX ? n : null;
}
// The other direction under the same rule: 7 -> "vii", 5 -> "v", 1 -> null (a lone "i"),
// 21 -> null.
function numeralRoman(n) {
  const r = arabicToRoman(n);
  return r && numeralValue(r) != null ? r : null;
}
