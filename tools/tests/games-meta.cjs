/* /api/games/meta loader (data.js) and the drawer's per-source cache registry.
   Run: node tools/tests/games-meta.cjs */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const { readAppSource, coreFetch } = require('./app-source.cjs');

// A fake server: ids in `slow` stay "pending" (completion time still resolving) for
// `slowRounds` requests that include them; ids in `broken` make the whole request fail.
function harness({ slow = [], slowRounds = 2, broken = [] } = {}) {
  const asked = [], timers = [], seen = new Map();
  const context = vm.createContext({
    console, Map, Set, Number, Object, Promise, Error,
    setTimeout: (fn) => { timers.push(fn); return timers.length; },
    fetch: async (url) => {
      const ids = new URL(url, 'https://x/').searchParams.get('ids').split(',').map(Number);
      asked.push(ids);
      if (ids.some((id) => broken.includes(id))) return { ok: false, json: async () => ({}) };
      const items = {}, pending = [];
      for (const id of ids) {
        if (id >= 9000) continue;                          // IGDB doesn't know it
        const n = (seen.get(id) || 0) + 1; seen.set(id, n);
        const resolving = slow.includes(id) && n <= slowRounds;
        items[id] = { name: 'Game ' + id, hltbBest: resolving ? null : 10 };
        if (resolving) pending.push(String(id));
      }
      return { ok: true, json: async () => ({ items, pending }) };
    },
  });
  vm.runInContext(coreFetch(), context);
  vm.runInContext(readAppSource('static/data.js', 'utf8'), context);
  const tick = async () => { const fns = timers.splice(0); for (const fn of fns) await fn(); };
  return { context, asked, tick, timers };
}

(async () => {
  // Answered ids are stored (unknown ones as null); pending ones re-poll until resolved.
  {
    const h = harness({ slow: [2, 3] });
    const store = {}, updates = [];
    const r = await h.context.fetchGamesMeta([1, 2, 3, 9001], store, { onUpdate: (d) => updates.push(d) });
    assert.deepEqual([...r.pending].sort(), [2, 3]);
    assert.equal(r.failed.size, 0);
    assert.equal(store[9001], null, 'IGDB-unknown ids are negative-cached');
    assert.equal(store[2].hltbBest, null);
    assert.equal(h.timers.length, 1, 'one re-poll scheduled');
    await h.tick();                                   // round 1: still pending
    assert.deepEqual(h.asked.at(-1), [2, 3], 'only pending ids are re-asked');
    assert.deepEqual(updates, [false]);
    await h.tick();                                   // round 2: resolved
    assert.equal(store[2].hltbBest, 10);
    assert.equal(store[3].hltbBest, 10);
    assert.deepEqual(updates, [false, true], 'done is reported once the backfill drains');
    assert.equal(h.timers.length, 0, 'the chain stops');
  }
  // Without onUpdate (Swipe) nothing re-polls.
  {
    const h = harness({ slow: [5] });
    await h.context.fetchGamesMeta([5], {});
    assert.equal(h.timers.length, 0);
  }
  // A failed request stores nothing and reports the ids, so the caller can retry.
  {
    const h = harness({ broken: [7] });
    const store = {};
    const r = await h.context.fetchGamesMeta([6, 7], store, { batchSize: 1 });
    assert.ok('6' in store);
    assert.ok(!('7' in store), 'a failed id is not negative-cached');
    assert.deepEqual([...r.failed], [7]);
  }
  // Several callers on one store share one chain; the round budget is bounded.
  {
    const h = harness({ slow: [11, 12], slowRounds: 1000 });
    const store = {}, a = [], b = [];
    await h.context.fetchGamesMeta([11], store, { onUpdate: (d) => a.push(d) });
    await h.context.fetchGamesMeta([12], store, { onUpdate: (d) => b.push(d) });
    assert.equal(h.timers.length, 1, 'one chain per store');
    for (let i = 0; i < 60 && h.timers.length; i++) await h.tick();
    assert.equal(h.timers.length, 0, 'gives up after the round budget');
    assert.equal(a.length, 40);
    assert.equal(a.at(-1), true);
    assert.deepEqual(a, b, 'every caller on the store hears each round');
  }
  // Re-polls go a bounded window at a time.
  {
    const ids = Array.from({ length: 450 }, (_, i) => i + 1);
    const h = harness({ slow: ids, slowRounds: 1 });
    await h.context.fetchGamesMeta(ids, {}, { onUpdate: () => {} });
    await h.tick();
    assert.equal(h.asked.at(-1).length, 200);
  }
  console.log('Games meta: negative cache, failed-id retry, bounded shared re-poll passed.');

  // The drawer registry: loadDetail fills every source, submitOverride clears every source.
  {
    const calls = [];
    const context = vm.createContext({
      console, Object, Set, Promise, JSON, encodeURIComponent,
      ENRICH: {}, renderTable: () => {}, currentFiltered: [],
      renderIgdbSection: (...a) => calls.push(a[2]),
      fetch: async (url) => ({
        ok: true,
        json: async () => url.includes('override') ? { record: null } : {
          status: 'no_match', hltb: { best: 1 }, vndb: { id: 'v1' }, khinsider: null, wikidata: { q: 'Q1' },
        },
      }),
    });
    const enrich = readAppSource('static/enrich.js', 'utf8');
    const decl = enrich.slice(enrich.indexOf('const SOURCE_CACHE'), enrich.indexOf('const ENRICH_REQUESTED'));
    vm.runInContext(coreFetch(), context);
    vm.runInContext(decl + '\nconst DETAIL = {}; let drawerRow = null;\n' + fs.readFileSync('static/panels.js', 'utf8'), context);   // orchestration only; renderer stubbed
    const SC = vm.runInContext('SOURCE_CACHE', context);
    await vm.runInContext('loadDetail("k", null)', context);
    assert.deepEqual(SC.hltb.k, { best: 1 });
    assert.deepEqual(SC.vndb.k, { id: 'v1' });
    assert.equal(SC.khinsider.k, null, 'a null answer is cached as "looked, none"');
    for (const src of Object.keys(SC)) SC[src].k = { stale: true };
    await vm.runInContext('submitOverride("k", "", "vndb")', context);
    assert.deepEqual(Object.keys(SC).filter((src) => 'k' in SC[src]), [], 'an override clears every source');
    assert.ok(Object.isFrozen(SC), 'the registry itself is fixed');
  }
  console.log('Source cache registry: fill and invalidate cover every source.');
})().catch((e) => { console.error(e); process.exitCode = 1; });
