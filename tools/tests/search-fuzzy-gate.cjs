const { readAppSource } = require('./app-source.cjs');
/* The typo pass is a last resort (#64): it runs only when literal hits are scarce, across every
   searched source together, and ranking skips typo tiers whenever matching did. */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const context = {
  matchMedia: () => ({ addEventListener() {} }),
  performance: { now: () => 0 },
  ENRICH_ENABLED: false, ENRICH: {},
};
vm.createContext(context);
vm.runInContext(readAppSource('static/textnorm.js', 'utf8'), context);   // foldText, numeralAlt's rule
vm.runInContext(readAppSource('static/filters.js', 'utf8'), context);
const run = (code) => vm.runInContext(code, context);
const cols = ['title'];
const titled = (titles) => titles.map((title) => ({ title }));
context.cols = cols;

// Scarce literal hits: the typo pass runs and rescues the misspelling.
context.few = titled(['Assassin\'s Creed', 'Metroid Prime', 'Tetris']);
let r = run('searchRowsGated([[few, cols]], ["assassn"])');
assert.equal(r.fuzzy, true, 'no literal hit, so the typo pass runs');
assert.deepEqual(r.lists[0].map((x) => x.title), ['Assassin\'s Creed']);

// Plenty of literal hits: literal only, and a near-miss title stays out.
context.many = titled([...Array.from({ length: 25 }, (_, i) => `Mario Party ${i + 1}`), 'Maryo Kart']);
r = run('searchRowsGated([[many, cols]], ["mario"])');
assert.equal(r.fuzzy, false, '25 literal hits skip the typo pass');
assert.equal(r.lists[0].length, 25);
assert.ok(!r.lists[0].some((x) => x.title === 'Maryo Kart'), 'a typo neighbour is not padded in');

// The gate counts every source together (the global search reads games + onOrder).
context.a = titled(Array.from({ length: 12 }, (_, i) => `Zelda ${i}`));
context.b = titled([...Array.from({ length: 10 }, (_, i) => `Zelda Order ${i}`), 'Zeldo']);
r = run('searchRowsGated([[a, cols], [b, cols]], ["zelda"])');
assert.equal(r.fuzzy, false, '12 + 10 literal hits across two sources clear the gate');
assert.deepEqual([r.lists[0].length, r.lists[1].length], [12, 10]);
r = run('searchRowsGated([[a, cols], [b, cols]], ["zelda"], 100)');
assert.equal(r.fuzzy, true, 'below the gate, the typo pass runs on every source');
assert.ok(r.lists[1].some((x) => x.title === 'Zeldo'));

// Numeral twins are literal matches, not typos: they still count toward the gate.
context.numbered = titled(Array.from({ length: 20 }, () => 'Final Fantasy VII'));
r = run('searchRowsGated([[numbered, cols]], ["7"])');
assert.equal(r.fuzzy, false, 'VII matches 7 without the typo pass');

// Ranking agrees with matching: no typo tier when the typo pass didn't run.
context.row = { title: 'Assassins Creed' };
assert.equal(run('searchScore(row, ["assassn"], true)') > 0, true, 'typo tier scores when fuzzy');
assert.equal(run('searchScore(row, ["assassn"], false)'), 0, 'and not when matching was literal');
assert.equal(run('searchScore(row, ["creed"], false)') > 0, true, 'literal tiers are unaffected');

console.log('Search fuzzy gate: scarcity gate, combined sources, numeral twins and ranking passed');
