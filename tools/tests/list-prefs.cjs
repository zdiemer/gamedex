/* The list prefs — saved views, challenges, pickers, RNG pins, the Plan queue, swipe
   history — synced between two simulated devices that share one revisioned server. */
const { readAppSource, coreFetch } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const path = require('node:path');
const vm = require('node:vm');

const read = (name) => readAppSource(path.join(__dirname, '../../static', name), 'utf8');

function server(initial = {}) {
  const rows = new Map(Object.entries(initial).map(([k, v]) => [k, { value: v, rev: 1 }]));
  const log = { gets: 0, puts: 0, conflicts: 0 };
  const respond = (status, body) => ({ ok: status < 300, status, json: async () => body, text: async () => JSON.stringify(body) });
  const handle = async (url, options = {}) => {
    const key = String(url).split('/').pop();
    if (options.method === 'PUT') {
      log.puts++;
      const cur = rows.get(key) || { value: null, rev: 0 };
      const want = options.headers && options.headers['If-Match'];
      if (want != null && +want !== cur.rev) {
        log.conflicts++;
        return respond(409, { error: 'conflict', value: cur.value, rev: cur.rev });
      }
      rows.set(key, { value: JSON.parse(options.body), rev: cur.rev + 1 });
      return respond(200, { ok: true, rev: cur.rev + 1 });
    }
    log.gets++;
    const prefs = {}, revs = {};
    for (const [k, r] of rows) { prefs[k] = r.value; revs[k] = r.rev; }
    return respond(200, { prefs, revs });
  };
  return { rows, log, handle, value: (k) => (rows.get(k) || {}).value };
}

function device(srv, { local = {}, admin = true, fetchImpl } = {}) {
  const storage = new Map(Object.entries(local).map(([k, v]) => [k, JSON.stringify(v)]));
  const repaints = [];
  const context = vm.createContext({
    TAB_RESET: {}, activeTab: 'plan', IS_ADMIN: admin, console,
    sessionStorage: { getItem: () => null },
    localStorage: { getItem: (k) => (storage.has(k) ? storage.get(k) : null), setItem: (k, v) => storage.set(k, String(v)) },
    showToast: () => {}, $: () => null, SPECIAL_TABS: [], tabState: {},
    document: { addEventListener() {}, activeElement: null },
    renderPlan: () => repaints.push('plan'), renderViews: () => repaints.push('views'),
    fetch: fetchImpl || ((u, o) => srv.handle(u, o)),
  });
  vm.runInContext(coreFetch(), context);
  vm.runInContext(read('events.js'), context);
  vm.runInContext(read('extras.js'), context);
  const d = {
    context, storage, repaints,
    run: (code) => vm.runInContext(code, context),
    get: (key) => JSON.parse(vm.runInContext(`JSON.stringify(prefsLocal(${JSON.stringify(key)}))`, context)),
    save: (key, value) => vm.runInContext(`prefsSave(${JSON.stringify(key)}, ${JSON.stringify(value)})`, context),
    load: (force = true) => vm.runInContext(`loadPrefs(${force})`, context),
  };
  return d;
}
const P = (track, key) => ({ track, key });

(async () => {
  // ---- the Plan queue: the stale-tab bug, then concurrent edits that both land
  {
    const srv = server();
    const desk = device(srv), phone = device(srv);
    await desk.load();
    await desk.save('plan', [P('aaa', 'a'), P('aaa', 'b'), P('indie', 'c')]);
    await phone.load();
    assert.deepEqual(phone.get('plan'), desk.get('plan'), 'the phone sees the desktop queue');
    assert.ok(phone.repaints.includes('plan'), 'and repaints the Plan tab it is on');

    // The desktop is left open. The phone adds a game and removes one...
    await phone.save('plan', [P('aaa', 'a'), P('indie', 'c'), P('retro', 'd')]);
    // ...and the stale desktop moves c to the front. It used to write its whole old list.
    await desk.save('plan', [P('indie', 'c'), P('aaa', 'a'), P('aaa', 'b')]);
    assert.equal(srv.log.conflicts, 1, 'the stale write is refused once');
    assert.deepEqual(srv.value('plan'), [P('indie', 'c'), P('aaa', 'a'), P('retro', 'd')],
      'the desktop’s reorder, the phone’s add and the phone’s removal all land');
    assert.deepEqual(desk.get('plan'), srv.value('plan'));
    await phone.load();
    assert.deepEqual(phone.get('plan'), srv.value('plan'), 'and the phone converges');

    // A game moved to another lane on one device is the same entry, not a duplicate.
    await desk.save('plan', [P('indie', 'c'), P('retro', 'a'), P('retro', 'd')]);
    await phone.load();
    assert.deepEqual(phone.get('plan'), [P('indie', 'c'), P('retro', 'a'), P('retro', 'd')]);
  }

  // ---- saved views, pins, swipe history, single values
  {
    const srv = server();
    const desk = device(srv), phone = device(srv);
    await desk.load(); await phone.load();
    const view = (name, query) => ({ name, tab: 'games', query, desc: '' });
    await desk.save('views', [view('RPGs', '?g=rpg'), view('Short', '?t=5')]);
    await phone.load();
    await phone.save('views', [view('RPGs', '?g=rpg')]);                    // forget one
    await desk.save('views', [view('New', '?n=1'), view('RPGs', '?g=rpg'), view('Short', '?t=5')]);   // stale: add one
    assert.deepEqual(srv.value('views').map((v) => v.name), ['New', 'RPGs'],
      'a forgotten view stays forgotten; a new one lands at the front');

    await desk.save('pins', [{ slot: 'aaa', key: 'g1' }, { slot: 'indie', key: 'g2' }]);
    await phone.load();
    await phone.save('pins', [{ slot: 'indie', key: 'g2' }]);              // unpin aaa
    await desk.save('pins', [{ slot: 'aaa', key: 'g1' }, { slot: 'indie', key: 'g2' }, { slot: 'retro', key: 'g3' }]);
    assert.deepEqual(srv.value('pins'), [{ slot: 'indie', key: 'g2' }, { slot: 'retro', key: 'g3' }],
      'an unpin on one device and a pin on the other both land');

    await desk.save('swiped', [1, 2, 3]);
    await phone.load();
    await phone.save('swiped', [1, 2, 3, 4]);
    await desk.save('swiped', [2, 3, 5]);                                   // stale: undo 1, swipe 5
    assert.deepEqual(srv.value('swiped').slice().sort(), [2, 3, 4, 5], 'swipe history merges as a set');

    await desk.save('birthday', ['12-05']);
    await phone.load();
    await phone.save('birthday', ['01-02']);
    await desk.save('birthday', ['03-04']);                                 // both changed it
    assert.deepEqual(srv.value('birthday'), ['03-04'], 'a single value never becomes two');
    await desk.save('birthday', []);
    await phone.load();
    assert.deepEqual(phone.get('birthday'), [], 'clearing it clears it everywhere');

    await desk.save('theme', ['dark']);
    await phone.load();
    assert.deepEqual(phone.get('theme'), ['dark'], 'the theme follows you');
    await phone.save('theme', ['light']);
    await desk.load();
    assert.deepEqual(desk.get('theme'), ['light'], 'both ways');
  }

  // ---- first sync after upgrading: the server stays the truth; local-only lists go up
  {
    const srv = server({ swiped: [], plan: [P('aaa', 'server')] });
    const d = device(srv, { local: {
      'gamedex.swiped': [1, 2], 'gamedex.plan': [P('aaa', 'stale')],
      'gamedex.pickers': [{ name: 'Short RPGs', fb: 'x' }], 'gamedex.birthday': ['12-05'], 'gamedex.theme': ['light'],
    } });
    await d.load();
    assert.deepEqual(d.get('swiped'), [], 'a cleared server list beats stale local history');
    assert.deepEqual(d.get('plan'), [P('aaa', 'server')]);
    await new Promise((r) => setTimeout(r, 0));
    assert.deepEqual(srv.value('pickers'), [{ name: 'Short RPGs', fb: 'x' }], 'a list the server never had is uploaded');
    assert.deepEqual(srv.value('birthday'), ['12-05']);
    assert.deepEqual(srv.value('theme'), ['light'], 'an explicit theme from before is uploaded');
    assert.equal(srv.value('swiped').length, 0, 'the stale history is not');
  }

  // ---- offline edits are kept and sent; signed out never asks
  {
    const srv = server();
    let down = false;
    const d = device(srv, { fetchImpl: async (u, o) => { if (down) throw new Error('offline'); return srv.handle(u, o); } });
    await d.load();
    down = true;
    await d.save('plan', [P('aaa', 'x')]);
    assert.deepEqual(d.get('plan'), [P('aaa', 'x')], 'the edit is kept on the device');
    down = false;
    await d.load();
    await new Promise((r) => setTimeout(r, 0));
    assert.deepEqual(srv.value('plan'), [P('aaa', 'x')], 'and uploaded once back online');

    const out = server();
    const anon = device(out, { admin: false });
    await anon.load();
    await anon.save('plan', [P('aaa', 'y')]);
    assert.equal(out.log.gets + out.log.puts, 0, 'a signed-out browser never asks');
    assert.deepEqual(anon.get('plan'), [P('aaa', 'y')]);

    const quick = server();
    const q = device(quick);
    await q.load(false); await q.load(false);
    assert.equal(quick.log.gets, 1, 'a load inside the freshness window is not repeated');
  }

  console.log('List prefs: stale tabs, reorders, removals, pins, sets, single values, migration and offline passed');
})().catch((error) => { console.error(error); process.exitCode = 1; });
