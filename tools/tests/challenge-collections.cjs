const { readAppSource, coreTables } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');

// The Orange Box is one Games row; its contents are Finished Games rows naming it as their
// Collection. GoldenEye has a Games row of its own, so its entry must not count twice.
const games = [
  {title:'The Orange Box', platform:'Xbox 360', _k:'ob', completed:true, dateCompleted:'2009-11-29', purchasePrice:20},
  {title:'GoldenEye 007', platform:'Xbox Series X|S', _k:'ge', completed:true, dateCompleted:'2023-02-13'},
  {title:'Rare Replay', platform:'Xbox One', _k:'rr'},
  {title:'Unbeaten', platform:'PC', _k:'ub'},
  {title:'Lone Box', platform:'PC', _k:'lb', completed:true, dateCompleted:'2024-01-01'},
];
const completed = [
  {game:'Half-Life 2: Episode Two', platform:'Xbox 360', collection:'The Orange Box', date:'2009-11-28', genre:'Shooter', _k:'ep2'},
  {game:'Portal', platform:'Xbox 360', collection:'The Orange Box', date:'2009-11-29', _k:'portal'},
  {game:'GoldenEye 007', platform:'Xbox Series X|S', collection:'Rare Replay', date:'2023-02-13', _k:'ge'},
  {game:'Orphan', platform:'PC', collection:'No Such Box', date:'2020-01-01', _k:'orphan'},
  {game:'Solo', platform:'PC', date:'2021-01-01', _k:'solo'},
];
const context = {
  DATA:{sheets:{games:{rows:games}, completed:{rows:completed}}}, ENRICH:{}, _enrichEpoch:0, TAB_RESET:{},
  relNorm: (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, ''),
  opened: null, openDrawer: (row, sheet) => { context.opened = [row, sheet]; },
};
vm.createContext(context);
vm.runInContext(coreTables(), context);
vm.runInContext(readAppSource('static/challenges.js'), context);
const run = (code) => vm.runInContext(code, context);

const hist = run('chHistory()');
assert.deepEqual(JSON.parse(JSON.stringify(hist.map((r) => r.title))),
  ['Half-Life 2: Episode Two', 'Portal', 'GoldenEye 007', 'Lone Box'],
  'entries join in date order and replace their box; own-row and orphan entries skipped; a box without entries still counts');
const ep2 = hist[0];
assert.equal(ep2.dateCompleted, '2009-11-28');
assert.equal(ep2.genre, 'Shooter', 'the entry describes itself');
assert.equal(ep2.purchasePrice, 20, 'purchase facts come from the box');
assert.equal(ep2.completed, true);
assert.equal(games[0].title, 'The Orange Box', 'the parent row is untouched');

// The day-of-year bucket the replay hands out: Nov 28 falls to Episode Two.
const { cur } = run(`chReplay({}, (r) => [r.dateCompleted.slice(5)], new Set(['11-28','11-29','02-13']), new Set(['01-01']))`);
assert.equal(cur.cleared.get('11-28')[0].title, 'Half-Life 2: Episode Two');
assert.equal(cur.cleared.get('11-29')[0].title, 'Portal');

run('chOpenRow(chHistory()[0])');
assert.equal(context.opened[1], 'completed');
assert.equal(context.opened[0], completed[0], 'an entry opens its own Finished Games row');
run('chOpenRow(chHistory()[3])');
assert.deepEqual([context.opened[0], context.opened[1]], [games[4], 'games']);
console.log('Challenges: collection entries count as completions passed.');
