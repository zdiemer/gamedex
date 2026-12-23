const { readAppSource, coreTables } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');

// "Pick me one from any bucket": every remaining bucket that still has a candidate, as one
// Pick criterion whose values are all of those keys.
const context = {
  DATA:{sheets:{games:{rows:[]}}}, ENRICH:{}, _enrichEpoch:0, TAB_RESET:{},
  pickFieldByKey: (k) => (k === 'genre' ? { key: k } : null),
  pickGroup: (op, kids) => ({ op, not: false, kids }),
  pickCond: (key, vals) => ({ key, vals, not: false }),
};
vm.createContext(context);
vm.runInContext(coreTables(), context);
vm.runInContext(readAppSource('static/challenges.js'), context);
const run = (code) => vm.runInContext(code, context);
const plain = (v) => JSON.parse(JSON.stringify(v));

run(`var res = { c: { groupBy: 'genre' }, remaining: new Map([['RPG', [{}]], ['Empty', []], ['Puzzle', [{}, {}]]]) }`);
assert.deepEqual(plain(run('chPickableKeys(res)')), ['RPG', 'Puzzle'], 'empty buckets are left out');
assert.deepEqual(plain(run('chPickCriteria(res.c, chPickableKeys(res))')), {
  op: 'and', not: false,
  kids: [{ key: '__pk_candidate', vals: ['Yes'], not: false }, { key: 'genre', vals: ['RPG', 'Puzzle'], not: false }],
});
assert.deepEqual(plain(run(`chPickCriteria(res.c, 'RPG')`)).kids[1].vals, ['RPG'], 'one bucket still works');
assert.deepEqual(plain(run(`chPickableKeys({ c: { group: () => 'x' }, remaining: res.remaining })`)), [],
  'a challenge Pick cannot express offers no roll');
console.log('Challenges: pick across every remaining bucket passed.');
