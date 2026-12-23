const { readAppSource, coreTables } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');

// "Pick me one from any bucket": every remaining bucket that still has a candidate, as one
// Pick criterion whose values are all of those keys.
// Pick's pool settles "not completed" and "Playable is Yes" (pickPoolSettles, pick.js), so
// those drop out of the handed-over pool and everything else travels as itself.
const context = {
  DATA:{sheets:{games:{rows:[]}}}, ENRICH:{}, _enrichEpoch:0, TAB_RESET:{},
  pickFieldByKey: (k) => (k === 'genre' ? { key: k } : null),
  pickGroup: (op = 'and', kids = []) => ({ op, not: false, kids }),
  pickCond: (key, vals) => ({ key, vals, not: false }),
  pickDecode: (s) => {
    const un = (x) => (x.k ? { op: x.o ? 'or' : 'and', not: !!x.n, kids: x.k.map(un) } : { key: x.f, vals: x.v, not: !!x.n });
    return un(JSON.parse(s));
  },
  pickPoolSettles: (n) => (n.key === 'completed' ? true : n.key === 'playable' ? !n.not : null),
};
vm.createContext(context);
vm.runInContext(coreTables(), context);
vm.runInContext(readAppSource('static/challenges.js'), context);
const run = (code) => vm.runInContext(code, context);
const plain = (v) => JSON.parse(JSON.stringify(v));

run(`var res = { c: { groupBy: 'genre' }, remaining: new Map([['RPG', [{}]], ['Empty', []], ['Puzzle', [{}, {}]]]) }`);
assert.deepEqual(plain(run('chPickableKeys(res)')), ['RPG', 'Puzzle'], 'empty buckets are left out');
const picked = plain(run('chPickCriteria(res.c, chPickableKeys(res))'));
assert.deepEqual(picked.kids[0], { key: 'genre', vals: ['RPG', 'Puzzle'], not: false }, 'the buckets lead');
assert.deepEqual(picked.kids.slice(1).map((k) => k.key || 'group'),
  ['priority', 'group', '__pk_released'], 'the pool travels as its own conditions, minus what Pick implies');
assert.deepEqual(picked.kids[1].vals, ['Must Play', 'Will Play', 'Want to Play', 'Might Play']);
assert.ok(!JSON.stringify(picked).includes('__pk_candidate'), 'no opaque candidate chip');
assert.deepEqual(plain(run(`chPickCriteria(res.c, 'RPG')`)).kids[0].vals, ['RPG'], 'one bucket still works');
assert.equal(run(`chPickCriteria(CHALLENGES.find((c) => c.id === 'unplayable'), 'NES')`), null,
  'a pool Pick cannot reach offers no roll');
// A custom challenge's own pool is what travels.
const own = plain(run(`chPickCriteria({ groupBy: 'genre', custom: { pool: JSON.stringify({ o: 0, n: 0, k: [{ f: 'platform', v: ['NES'], n: 0 }] }) } }, 'RPG')`));
assert.deepEqual(own.kids.map((k) => k.key), ['genre', 'platform']);
assert.deepEqual(plain(run(`chPickableKeys({ c: { group: () => 'x' }, remaining: res.remaining })`)), [],
  'a challenge Pick cannot express offers no roll');
console.log('Challenges: pick across every remaining bucket passed.');
