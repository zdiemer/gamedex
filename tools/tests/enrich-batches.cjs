/* How the app asks POST api/enrichment for on-screen games (static/enrich.js), #123.

   The server now refuses more than 500 keys a call, and signed out it no longer pushes a
   page's games up the crawl queue. So the client:
   - sends larger sets in chunks of at most 500;
   - polls every batch's still-pending games together, on ONE timer (the old code kept
     only the last batch's poll, so earlier batches' pending games were never asked again);
   - backs off (2.5 s, x1.6, up to a minute) while polls resolve nothing, and snaps back
     to 2.5 s once one does, or once a new batch arrives;
   - asks again about a batch whose request failed.

   Runs the real functions in a VM with fetchJSON and setTimeout faked. */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { readAppSource } = require('./app-source.cjs');

const src = readAppSource('static/enrich.js', 'utf8');
const cut = (from, to) => {
  const a = src.indexOf(from), b = src.indexOf(to, a);
  assert.ok(a >= 0 && b > a, `slice ${from}..${to}`);
  return src.slice(a, b);
};
const decls = cut('const ENRICH_BATCH_MAX', 'let enrichIdle = 0;') + 'let enrichIdle = 0;\n';
const fnStart = src.indexOf('// Queue enrichment for any on-screen rows');
const postAt = src.indexOf('async function postEnrich');
const fnEnd = src.indexOf('\n}\n', postAt) + 3;
const fns = src.slice(fnStart, fnEnd);

function sandbox(respond) {
  const timers = [];
  const posts = [];
  const ctx = vm.createContext({
    ENRICH: {}, ENRICH_REQUESTED: new Set(), ENRICH_ENABLED: true, ENRICH_BATCH_DONE: null,
    _enrichEpoch: 0, activeTab: 'games', enrichTimer: null,
    updateEnrichStatus() {}, resetSearchCache() {}, patchEnrichedCells() {},
    setTimeout(fn, ms) { const t = { fn, ms, live: true }; timers.push(t); return t; },
    clearTimeout(t) { if (t) t.live = false; },
    async fetchJSON(url, { json }) { posts.push(Array.from(json.keys)); return respond(Array.from(json.keys), posts.length); },
    Math, Object, Set, Array, String,
  });
  vm.runInContext(decls + 'let enrichTimer = null;\n' + fns, ctx);
  const live = () => timers.filter((t) => t.live);
  const fire = async () => {
    const [t] = live();
    assert.ok(t, 'a poll is scheduled');
    t.live = false;
    t.fn();
    await new Promise((r) => setImmediate(r));
    return t.ms;
  };
  return { ctx, posts, live, fire };
}
const rows = (n, p = 'g') => Array.from({ length: n }, (_, i) => ({ _k: `${p}${i}` }));
const flush = () => new Promise((r) => setImmediate(r));

(async () => {
  // Chunks of 500, and nothing pending means no poll.
  {
    const s = sandbox((keys) => ({ items: {}, pending: [] }));
    s.ctx.maybeEnrich(rows(1200));
    await flush();
    assert.deepEqual(s.posts.map((p) => p.length), [500, 500, 200]);
    assert.equal(new Set(s.posts.flat()).size, 1200);
    assert.equal(s.live().length, 0);
    s.ctx.maybeEnrich(rows(1200));                      // already asked: nothing new is sent
    await flush();
    assert.equal(s.posts.length, 3);
  }

  // Every batch's pending games are polled, together, on one timer.
  {
    const s = sandbox((keys, n) => ({ items: {}, pending: n <= 2 ? keys.slice(0, 2) : [] }));
    s.ctx.maybeEnrich(rows(3, 'a'));
    s.ctx.maybeEnrich(rows(3, 'b'));
    await flush();
    assert.equal(s.live().length, 1, 'one timer for both batches');
    assert.equal(await s.fire(), 2500, 'a new batch gets a quick first poll');
    assert.deepEqual(s.posts[2].sort(), ['a0', 'a1', 'b0', 'b1']);
    assert.equal(s.live().length, 0, 'all resolved: polling stops');
  }

  // Polls that resolve nothing back off to a minute; one that resolves something snaps back.
  {
    let resolveFrom = Infinity;
    const s = sandbox((keys, n) => ({ items: {}, pending: n >= resolveFrom ? keys.slice(1) : keys }));
    s.ctx.maybeEnrich(rows(3));
    await flush();
    const delays = [];
    for (let i = 0; i < 9; i++) delays.push(await s.fire());
    assert.deepEqual(delays.map(Math.round), [2500, 4000, 6400, 10240, 16384, 26214, 41943, 60000, 60000],
      `backoff ${delays}`);
    resolveFrom = s.posts.length + 1;
    await s.fire();
    assert.equal(s.live()[0].ms, 2500, 'progress resets the delay');
    assert.deepEqual(s.posts.at(-1).length, 3);
  }

  // A failed request is asked about again, more slowly.
  {
    let fail = true;
    const s = sandbox((keys) => { if (fail) throw new Error('offline'); return { items: {}, pending: [] }; });
    s.ctx.maybeEnrich(rows(4));
    await flush();
    assert.equal(s.live().length, 1);
    fail = false;
    assert.equal(await s.fire(), 4000, 'a failure counts as no progress');
    assert.deepEqual(s.posts.at(-1).sort(), ['g0', 'g1', 'g2', 'g3']);
    assert.equal(s.live().length, 0);
  }

  console.log('Enrichment batches: 500-key chunks, one shared pending poll, backoff and retry passed.');
})().catch((e) => { console.error(e); process.exitCode = 1; });
