// The rating predictor is scored forward in time and weights recent ratings (#122).
//   node tools/tests/predict-forward.cjs
const { readAppSource } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');

const context = {};
vm.createContext(context);
vm.runInContext(`
  var DATA = { sheets: { completed: { rows: [] }, games: { rows: [] } } };
  const igdbRecOf = () => ({});
  const criticOf = (r) => r.critic;
  const criticSourceOf = () => null;
  const rowsByK = () => ({ games: new Map(), completed: new Map() });
`, context);
vm.runInContext(readAppSource('static/predict.js', 'utf8'), context);
const run = (code) => vm.runInContext(code, context);

// A library whose standard falls a point a year, rated 2010-2025, plus undated rows.
run(`
  const GENRES = ["RPG", "Shooter", "Puzzle", "Platformer"];
  const rows = [];
  for (let y = 2010; y <= 2025; y++) {
    for (let i = 0; i < 12; i++) {
      const genre = GENRES[i % 4];
      const quality = ((i * 7) % 10) / 10;               // the game's own merit, 0..0.9
      rows.push({ game: "g" + y + "-" + i, genre, date: y + "-0" + (1 + (i % 9)) + "-15",
        critic: 0.6 + 0.3 * quality, rating: Math.max(0.1, 0.95 - 0.02 * (y - 2010) - 0.1 + 0.2 * quality) });
    }
  }
  for (let i = 0; i < 20; i++) rows.push({ game: "old" + i, genre: GENRES[i % 4], critic: 0.8, rating: 0.9 });
  DATA.sheets.completed.rows = rows;
`);

// 1. Weights halve every halfLife years from the newest rating; undated count as oldest.
const weights = run(`(() => { const t = [{ date: "2020-01-01", rating: 1 }, { date: "2025-01-01", rating: 1 },
  { date: "2010-01-01", rating: 1 }, { rating: 1 }]; const w = recencyWeights(t); return t.map(w); })()`);
assert.ok(Math.abs(weights[1] - 1) < 1e-9, 'the newest rating weighs 1');
assert.ok(Math.abs(weights[0] - 0.5 ** (5 / run('RECENCY.halfLife'))) < 1e-3, 'five years back weighs 0.5^(5/halfLife)');
assert.ok(Math.abs(weights[3] - weights[2]) < 1e-12, 'an undated rating counts as the oldest');
run('RECENCY.halfLife = 0');
assert.deepEqual(Array.from(run(`(() => { const t = [{ date: "2020-01-01" }, { date: "2025-01-01" }, {}]; return t.map(recencyWeights(t)); })()`)),
  [1, 1, 1], 'halfLife 0 turns the weighting off');
run('RECENCY.halfLife = 2.5');

// 2. A row with weight 0 contributes nothing to the ridge fit.
const fit = Array.from(run(`ridgeFit([[1, 1], [2, 1], [3, 1], [10, 1]], [1, 2, 3, 0], 0, [1, 1, 1, 0])`));
assert.ok(Math.abs(fit[0] - 1) < 1e-9 && Math.abs(fit[1]) < 1e-9, 'zero-weight row is ignored: ' + fit);

// 3. Forward evaluation never trains on a game rated in or after the year it scores.
run(`
  const realFit = fitEncoder;
  globalThis.__folds = [];
  fitEncoder = (train, scope) => {
    __folds.push(train.map(ratedYear));
    return realFit(train, scope);
  };
  globalThis.__eval = evaluateScope(DATA.sheets.completed.rows, SCOPES.full);
  fitEncoder = realFit;
`);
const e = run('__eval'), folds = run('__folds').map((f) => Array.from(f));
assert.equal(e.folds, run('EVAL_YEARS'), 'one fold per evaluated year');
assert.equal(e.from, 2025 - run('EVAL_YEARS') + 1, 'the last EVAL_YEARS years are scored');
assert.equal(e.tested, 12 * run('EVAL_YEARS'), 'every game in those years is scored once');
folds.forEach((years, i) => {
  const scored = e.from + i;
  assert.ok(years.every((y) => y == null || y < scored), `fold ${scored} trains only on earlier years`);
  assert.ok(years.includes(null), `fold ${scored} keeps the undated ratings`);
});
assert.ok(Number.isFinite(e.bias) && Number.isFinite(e.mae), 'bias and MAE are reported');

// 4. With a falling standard, weighting removes most of the forward bias.
const biasAt = (hl) => { run(`RECENCY.halfLife = ${hl}; resetTaste()`);
  return run('evaluateScope(DATA.sheets.completed.rows, SCOPES.full).bias'); };
const flat = biasAt(0), weighted = biasAt(2.5);
assert.ok(flat > 0, `unweighted runs generous on a falling standard (${flat})`);
assert.ok(Math.abs(weighted) < Math.abs(flat), `weighted is less biased (${weighted} vs ${flat})`);
run('RECENCY.halfLife = 2.5; resetTaste()');

// 5. The all-time mean stays plain; the shrinkage target leans recent.
const m = run('tasteModel()');
const ratings = run('DATA.sheets.completed.rows.map((r) => r.rating)');
const plain = ratings.reduce((a, b) => a + b, 0) / ratings.length;
assert.ok(Math.abs(m.allTime - plain) < 1e-12, 'allTime is the plain mean');
assert.ok(m.global < m.allTime, 'the weighted mean leans toward the recent, harsher ratings');

console.log('Predictor recency weights, forward evaluation and the all-time mean passed.');
