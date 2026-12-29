/* The verdict sentence on the prediction card (predictWhyHtml in drawer/hero.js).

   Confidence counts evidence, not agreement, so a well-evidenced score can land below your
   average while every signal shown sits above it. The card used to call that "Not much to
   go on" beside a HIGH CONFIDENCE chip.

   Run:  node tools/tests/predict-verdict.cjs */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

let prediction;
const context = {
  ENRICH: {}, predictedCached: () => prediction, tasteModel: () => ({ n: 900 }),
  escapeHtml: (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;'),
  icon: () => '', ratingClass: () => '', metacriticOf: () => null, userRatingOf: () => null,
  playtimeOf: () => null, mineStatCells: () => [], salesOf: () => null, collectionValueOf: () => null,
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../../static/components/drawer/hero.js'), 'utf8'), context);

const taste = (label, value) => ({ kind: 'Genre', label, value, n: 20, taste: true });
const critics = (value, label = 'Metacritic') => ({ kind: 'Critics', label, value, n: 40, taste: false });
const render = (score, confidence, signals) => {
  prediction = { score, confidence, baseline: 0.7, signals };
  return context.predictWhyHtml({ _k: 'x' });
};
const say = (...args) => /<span class="vd-say">(.*?)<\/span>/s.exec(render(...args))[1];

const above = [taste('Fighting', .86), taste('Capcom', .8), critics(.9)];
const below = [taste('Sports', .5), taste('EA', .55), critics(.4)];

// Plenty of evidence, all of it on the other side from the score.
let html = render(.52, .9, above);
assert.match(html, /vd-high/);
assert.doesNotMatch(html, /[Nn]ot much to go on|Little to go on/);
assert.match(say(.52, .9, above), /Below your usual.*None of the signals below is under your average/);
assert.doesNotMatch(say(.52, .9, above), /You rate|Metacritic/, 'names no reason that points the other way');
assert.match(say(.85, .9, below), /Better than your usual.*None of the signals below is above your average/);
assert.doesNotMatch(say(.85, .9, below), /You rate|Metacritic|to go on/);

// Only an outside opinion agrees: quote it, escaped, without calling it your taste.
assert.match(say(.52, .6, [taste('Fighting', .86), critics(.4, 'A<b')]), /A&lt;b gave it 40, against your 70% average/);

// Thin evidence still says so.
assert.match(say(.52, .2, [taste('Fighting', .86)]), /Not much to go on/);
assert.match(say(.52, .2, [critics(.4)]), /Little to go on beyond the critics, who gave it 40/);
assert.doesNotMatch(say(.52, .4, [taste('Fighting', .86), critics(.4)]), /beyond the critics/);

// Agreement and "about your usual" are unchanged.
assert.match(say(.52, .9, [...above, taste('Sports', .4)]), /You rate Sports lower/);
assert.match(say(.85, .9, above), /You rate Fighting and Capcom higher/);
assert.match(say(.71, .9, above), /About your usual/);

// The card already leads with the score, so the stat strip carries it only when there is no card.
render(.52, .9, above);
assert.doesNotMatch(context.heroStatsHtml({ _k: 'x' }), /Predicted/);
assert.equal(render(.52, .1, []), '');
assert.match(context.heroStatsHtml({ _k: 'x' }), /~52.*Predicted/);
console.log('Prediction verdict: evidence, agreement, outside opinions and the stat-strip fallback passed.');
