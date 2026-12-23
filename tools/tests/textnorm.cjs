/* static/textnorm.js replaced nine hand-rolled title folds (#61) and the two roman-numeral
   tables that disagreed (#62). Each copy is frozen below as it was. Where the shared level
   is a straight replacement the outputs must be identical; where a site moved onto the one
   numeral rule (Health), the test pins exactly what changed and nothing else. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { readAppSource } = require('./app-source.cjs');

const root = path.resolve(__dirname, '../..');
const ctx = vm.createContext({ matchMedia: () => ({ addEventListener() {} }), performance: { now: () => 0 } });
vm.runInContext(fs.readFileSync(path.join(root, 'static/textnorm.js'), 'utf8'), ctx);
vm.runInContext(readAppSource(path.join(root, 'static/filters.js'), 'utf8'), ctx);
const run = (code) => vm.runInContext(code, ctx);
const tn = run('({ foldAccents, normAlnum, normName, normWords, foldText, arabicToRoman, romanToArabic, numeralValue, numeralRoman, numeralAlt })');

// ---- the replaced copies, frozen -------------------------------------------------------
const old = {
  foldText: (s) => String(s).toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu, '')
    .replace(/&/g, ' and ').replace(/\p{P}/gu, ''),
  relNorm: (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]/g, ''),
  hzNorm: (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]/g, ''),
  bhmNorm: (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]/g, ''),
  alnum: (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, ''),   // dexle, pick, wishlist, translations
  acFold: (s) => String(s).toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ').trim(),
  chFirstLetter: (title) => {
    const t = String(title).toLowerCase().replace(/^(the|a|an)\s+/, '')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^0-9a-z\s]/g, '').trim();
    const c = t[0];
    if (!c) return '?';
    return /[a-z]/.test(c) ? c.toUpperCase() : /[0-9]/.test(c) ? '#' : '?';
  },
  tlLetter: (t) => {
    const c = String(t || '').trim().normalize('NFD').replace(/[̀-ͯ]/g, '').charAt(0).toUpperCase();
    return /[A-Z]/.test(c) ? c : '#';
  },
  hzTitleKey: (t) => {
    const R = { i: '1', ii: '2', iii: '3', iv: '4', v: '5', vi: '6', vii: '7', viii: '8', ix: '9', x: '10',
                xi: '11', xii: '12', xiii: '13' };
    return String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[[(][^\])]*[\])]/g, ' ').replace(/^(a|an|the)\s+/, '').replace(/&/g, 'and')
      .replace(/[×x]/g, 'x').split(/\s+/).map((w) => { const b = w.replace(/[^a-z0-9]/g, ''); return R[b] || b; })
      .join('').replace(/[^a-z0-9]/g, '');
  },
};
function oldArabicToRoman(n) {
  if (!(n >= 1 && n <= 3999)) return null;
  const T = [[1000, 'm'], [900, 'cm'], [500, 'd'], [400, 'cd'], [100, 'c'], [90, 'xc'],
             [50, 'l'], [40, 'xl'], [10, 'x'], [9, 'ix'], [5, 'v'], [4, 'iv'], [1, 'i']];
  let r = '', x = n;
  for (const [val, sym] of T) while (x >= val) { r += sym; x -= val; }
  return r;
}
function oldRomanToArabic(s) {
  const M = { i: 1, v: 5, x: 10, l: 50, c: 100, d: 500, m: 1000 };
  let n = 0, prev = 0;
  for (let i = s.length - 1; i >= 0; i--) {
    const v = M[s[i]];
    if (!v) return null;
    if (v < prev) n -= v; else { n += v; prev = v; }
  }
  return oldArabicToRoman(n) === s ? n : null;
}
function oldNumeralAlt(t) {
  if (/^[0-9]{1,4}$/.test(t)) {
    const n = parseInt(t, 10), r = oldArabicToRoman(n);
    return r && (r.length >= 2 || n === 5 || n === 10) ? r : null;
  }
  if (/^[ivxlcdm]{2,}$/.test(t)) { const n = oldRomanToArabic(t); return n != null ? String(n) : null; }
  return null;
}

// ---- the new sites, exactly as they now read -----------------------------------------
const now = {
  chFirstLetter: (title) => {
    const t = tn.foldAccents(String(title).toLowerCase().replace(/^(the|a|an)\s+/, ''))
      .replace(/[^0-9a-z\s]/g, '').trim();
    const c = t[0];
    if (!c) return '?';
    return /[a-z]/.test(c) ? c.toUpperCase() : /[0-9]/.test(c) ? '#' : '?';
  },
  tlLetter: (t) => {
    const c = tn.foldAccents(String(t || '').trim()).charAt(0).toUpperCase();
    return /[A-Z]/.test(c) ? c : '#';
  },
};
const healthSrc = fs.readFileSync(path.join(root, 'static/health.js'), 'utf8');
const keySrc = healthSrc.match(/^function hzTitleKey\(t\) \{[\s\S]*?^\}/m)[0];
vm.runInContext(keySrc, ctx);
now.hzTitleKey = (t) => run(`hzTitleKey(${JSON.stringify(t)})`);

// ---- corpus -----------------------------------------------------------------------------
const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV',
  'XV', 'XVI', 'XIX', 'XX', 'XXI', 'XL', 'L', 'C', 'D', 'M', 'MIX', 'MCMXCIX', 'IIII', 'VX', 'N'];
const corpus = [
  '', ' ', 'The Legend of Zelda', 'Legend of Zelda, The', 'A Boy and His Blob', 'An American Tail',
  'Ratchet & Clank', 'Ys I & II', 'Final Fantasy VII', 'Final Fantasy XIV: A Realm Reborn',
  'FINAL FANTASY XV', 'Final Fantasy X-2', 'Mega Man X', 'I Am Setsuna', 'Grand Theft Auto V',
  'Ōkami', 'Kōryū no Mimi', 'Pokémon™ Red', 'POKéMON', 'Götzendiener', 'Crème brûlée', 'Æon Flux',
  'Straße', 'İstanbul', 'Déjà Vu', 'naïve', 'ﬁnal ﬁght', 'Zeit²', 'ClayFighter 63⅓', 'Police 24/7',
  "Don't Starve", 'Don’t Starve', 'Q.U.B.E.', 'N++', 'L.A. Noire', 'Resident Evil 4 [VR]',
  'Resident Evil 2 (Remake) (2019)', 'Spider-Man', 'ドラゴンクエスト', 'ガンダム', '大神', 'Hello·World',
  'Steins;Gate Elite', 'Ⅱ', 'Ｆｕｌｌｗｉｄｔｈ', '#IDARB', "'Splosion Man", 'À la carte', 'Éclair',
  'the', 'Ninja Gaiden Σ', 'Puyo Puyo Tetris 2', 'Marvel vs. Capcom', 'Persona 4 Golden',
  ...ROMAN.flatMap((r) => [r, `Game ${r}`, `Game ${r}: Subtitle`, `${r} Game`]),
];
for (const f of ['screenscraper.json', 'gamerankings.json']) {
  const d = JSON.parse(fs.readFileSync(path.join(root, 'data', f), 'utf8'));
  if (d.games) for (const [k, g] of Object.entries(d.games)) corpus.push(g.name || '', k.split('|')[0]);
  else for (const k of Object.keys(d)) corpus.push(k.split('|')[0]);
}
// TEXTNORM_CORPUS=<file.json> adds more titles (a JSON array), e.g. a live library dump.
if (process.env.TEXTNORM_CORPUS) corpus.push(...JSON.parse(fs.readFileSync(process.env.TEXTNORM_CORPUS, 'utf8')));
const inputs = [...new Set(corpus)];
assert.ok(inputs.length > 5000, 'the corpus includes the baked data titles');

function same(label, a, b, filter = () => true) {
  const bad = inputs.filter(filter).filter((t) => a(t) !== b(t));
  assert.deepEqual(bad.slice(0, 5).map((t) => [t, a(t), b(t)]), [], `${label}: ${bad.length} differ`);
}

// Straight replacements: identical everywhere.
same('foldText', old.foldText, tn.foldText);
same('relNorm/normName', old.relNorm, tn.normName);
same('hzNorm/normName', old.hzNorm, tn.normName);
same('bhmNorm/normName', old.bhmNorm, tn.normName);
same('dexle/pick/wishlist/translations normAlnum', old.alnum, tn.normAlnum);
same('chFirstLetter', old.chFirstLetter, now.chFirstLetter);
assert.equal(now.chFirstLetter('À la carte'), 'A', 'the article still goes before the accents');
assert.equal(now.chFirstLetter('The Éclair'), 'E');
for (const v of [null, undefined, '', 0]) {
  assert.equal(tn.normName(v), old.relNorm(v));
  assert.equal(tn.normAlnum(v), old.alnum(v));
}
assert.equal(tn.foldText(null), old.foldText(null));

// Display/autocomplete folds: identical except where a title carries a diacritic outside the
// combining block (´ ¨ · ^ `, kana voicing marks), which the shared mark class also strips.
const odd = (t) => /\p{Diacritic}/u.test(t.normalize('NFKD').replace(/[\u0300-\u036f]/g, ''));
same('acFold/normWords', old.acFold, tn.normWords, (t) => !odd(t));
same('timeline letter', old.tlLetter, now.tlLetter, (t) => !odd(t));
assert.equal(tn.normWords('Hello·World'), 'helloworld');
assert.equal(tn.normWords('Name: Subtitle'), 'name subtitle');
assert.equal(tn.normWords('ﬁnal ﬁght'), 'final fight');
assert.equal(now.tlLetter('Ōkami'), 'O');

// ---- #62: one numeral rule -----------------------------------------------------------
// Canonical spellings of 1..20; among single letters only V and X. Search keeps its old
// answers up to 20 and loses the ones past it, which were mostly words ("dx" -> 510).
for (let n = 1; n <= 3999; n++) {
  assert.equal(tn.arabicToRoman(n), oldArabicToRoman(n));
  assert.equal(tn.romanToArabic(oldArabicToRoman(n)), n);
  const r = tn.numeralRoman(n);
  if (r != null) assert.equal(tn.numeralValue(r), n, 'both directions agree');
  assert.equal(tn.numeralValue(oldArabicToRoman(n)) != null, n <= 20 && n !== 1,
    `${oldArabicToRoman(n)} is a numeral`);
  assert.equal(tn.numeralAlt(String(n)), n <= 20 ? oldNumeralAlt(String(n)) : null, `search alt for ${n}`);
  const w = oldArabicToRoman(n);
  if (w.length >= 2) assert.equal(tn.numeralAlt(w), n <= 20 ? String(n) : null, `search alt for ${w}`);
}
for (const w of ['iiii', 'vx', 'ic', 'mmmm', 'did', 'n', 'i', 'v', 'x', 'l', 'c'])
  assert.equal(tn.numeralAlt(w), oldNumeralAlt(w), `search alt for ${w}`);
for (const w of ['dx', 'mix', 'xl', 'civ', 'dc', 'mm', 'xxi'])
  assert.equal(tn.numeralValue(w), null, `${w} is a word, not a numeral`);
assert.equal(tn.numeralRoman(1), null, 'a typed "1" never becomes "i"');
assert.equal(tn.numeralRoman(5), 'v');
assert.equal(tn.numeralRoman(2000), null, 'a typed "2000" no longer searches for "mm"');
assert.equal(tn.numeralValue('i'), null, 'a lone i is a word');
assert.equal(tn.numeralValue('x'), 10);
assert.equal(tn.numeralAlt('x'), null, 'but a lone typed x stays a letter in search');
assert.equal(tn.numeralValue('xiv'), 14);
assert.equal(tn.numeralValue('xx'), 20);

// Health's key now uses that rule. It changes on exactly two kinds of word: a lone "i" stays
// a letter, and XIV..XX fold instead of silently staying letters. And one bug goes:
// the old table was an object literal, so "constructor" looked itself up on Object.prototype
// and "Bridge Constructor" keyed as "bridgefunctionobjectnativecode".
const changed = (t) => old.hzTitleKey(t) !== now.hzTitleKey(t);
const explained = (t) => tn.foldAccents(t).replace(/[[(][^\])]*[\])]/g, ' ').split(/\s+/)
  .map((w) => w.replace(/[^a-z0-9]/g, '')).some((w) => w === 'i' || (tn.numeralValue(w) || 0) > 13
    || w in Object.prototype)
  || odd(t);
const unexplained = inputs.filter(changed).filter((t) => !explained(t));
assert.deepEqual(unexplained.slice(0, 5), [], 'hzTitleKey changed only where the rule did');
assert.equal(now.hzTitleKey('Final Fantasy XIV'), 'finalfantasy14');
assert.equal(now.hzTitleKey('Final Fantasy XV'), now.hzTitleKey('Final Fantasy 15'));
assert.equal(now.hzTitleKey('Mega Man X'), 'megaman10');
assert.equal(now.hzTitleKey('I Am Setsuna'), 'iamsetsuna');
assert.equal(now.hzTitleKey("Link's Awakening DX"), 'linksawakeningdx');
assert.equal(now.hzTitleKey('The Witcher 3 [GOTY]'), 'witcher3');
assert.equal(now.hzTitleKey('Bridge Constructor'), 'bridgeconstructor');

console.log(`textnorm: ${inputs.length} titles; every replaced fold matches, and the numeral rule is shared.`);
