const { readAppSource, coreFetch } = require('./app-source.cjs');
const assert = require('node:assert/strict');
const path = require('node:path');
const vm = require('node:vm');

const read = (name) => readAppSource(path.join(__dirname, '../../static', name), 'utf8');
const json = (context, expr) => JSON.parse(vm.runInContext(`JSON.stringify(${expr})`, context));

/* The prefs table as the server keeps it: a value and a revision per key, with If-Match
   refusing a write based on an older revision (src/prefs.py). Shared by every "device". */
function server(initial = {}) {
  const rows = new Map(Object.entries(initial).map(([k, v]) => [k, { value: v, rev: 1 }]));
  const log = { gets: 0, puts: 0, conflicts: 0 };
  const respond = (status, body) => ({ ok: status < 300, status, json: async () => body, text: async () => JSON.stringify(body) });
  const handle = async (url, options = {}) => {
    const key = String(url).split('/').pop();
    const cur = rows.get(key) || { value: null, rev: 0 };
    if (options.method === 'PUT') {
      log.puts++;
      const want = options.headers && options.headers['If-Match'];
      if (want != null && +want !== cur.rev) {
        log.conflicts++;
        return respond(409, { error: 'conflict', value: cur.value, rev: cur.rev });
      }
      rows.set(key, { value: JSON.parse(options.body), rev: cur.rev + 1 });
      return respond(200, { ok: true, rev: cur.rev + 1 });
    }
    log.gets++;
    return respond(200, { value: cur.value, rev: cur.rev });
  };
  return { rows, log, handle, value: (k) => (rows.get(k) || {}).value };
}

/* One browser: its own localStorage, the shared server, and whichever scripts it runs. */
function device(srv, scripts, { local = {}, admin = true, fetchImpl } = {}) {
  const storage = new Map(Object.entries(local).map(([k, v]) => [k, JSON.stringify(v)]));
  const context = vm.createContext({
    TAB_RESET: {}, activeTab: 'other', IS_ADMIN: admin,
    sessionStorage: { getItem: () => null },
    localStorage: { getItem: (k) => (storage.has(k) ? storage.get(k) : null), setItem: (k, v) => storage.set(k, String(v)) },
    _enrichEpoch: 0, DATA: { sheets: { games: { rows: [] } } }, ENRICH: {},
    criticOf: () => null, showToast: () => {},
    fetch: fetchImpl || srv.handle,
  });
  vm.runInContext(coreFetch(), context);
  for (const s of scripts) vm.runInContext(read(s), context);
  context.run = (code) => vm.runInContext(code, context);
  context.storage = storage;
  return context;
}

async function legacyAndFailures() {
  // Before `base` existed: the first sync per device runs each event's old additive merge,
  // then uploads the result so a fresh browser sees it.
  for (const failure of ['network', 'http', 'json', 'signed-out']) {
    const srv = server({ spooktober: { v: 2, cal: { 2026: { 2: 'phone-game' } }, pins: {} } });
    let broken = failure !== 'signed-out';
    const fetchImpl = async (url, options) => {
      if (broken && !options?.method) {
        srv.log.gets++;
        if (failure === 'network') throw new Error('offline');
        if (failure === 'http') return { ok: false, status: 503, json: async () => ({}) };
        return { ok: true, status: 200, json: async () => { throw new Error('invalid JSON'); } };
      }
      return srv.handle(url, options);
    };
    const d = device(srv, ['events.js', 'spooktober.js'], {
      admin: failure !== 'signed-out', fetchImpl,
      local: { 'gamedex.spooktober': { 2026: { 1: 'local-game' } } },
    });
    await d.run('spookLoadPrefs()');
    assert.equal(srv.log.gets, failure === 'signed-out' ? 0 : 1, `${failure}: one attempt`);
    broken = false;
    d.IS_ADMIN = true;
    await Promise.all([d.run('spookLoadPrefs(true)'), d.run('spookLoadPrefs(true)')]);
    assert.equal(srv.log.gets, failure === 'signed-out' ? 1 : 2, `${failure}: concurrent retries deduplicate`);
    assert.deepEqual(json(d, 'spookFile().cal[2026]'), { 1: 'local-game', 2: 'phone-game' }, `${failure}: merged`);
    assert.deepEqual(srv.value('spooktober').cal[2026], { 1: 'local-game', 2: 'phone-game' }, `${failure}: uploaded`);
    await d.run('spookLoadPrefs()');
    assert.equal(srv.log.gets, failure === 'signed-out' ? 1 : 2, `${failure}: a recent pull is not repeated`);
  }

  // A phone that holds a whole calendar the server never got.
  const phone = Object.fromEntries(Array.from({ length: 31 }, (_, i) => [i + 1, `game-${i + 1}`]));
  const srv = server({ spooktober: { v: 2, cal: { 2026: {} }, pins: { 2026: [] } } });
  const d = device(srv, ['events.js', 'spooktober.js'], { local: { 'gamedex.spooktober': { v: 2, cal: { 2026: phone }, pins: {} } } });
  await d.run('spookLoadPrefs()');
  await d.run('Promise.resolve()');
  assert.deepEqual(srv.value('spooktober').cal[2026], phone, 'the only copy is uploaded');

  // The events file: an event with no rule of its own takes the server's keys it lacks.
  const ev = server({ events: { v: 1, ev: { hearth: { 2: 'phone-game' } } } });
  const e = device(ev, ['events.js'], { local: { 'gamedex.events': { v: 1, ev: { hearth: { 1: 'local-game' } } } } });
  await e.run('evLoadPrefs()');
  assert.deepEqual(json(e, 'evFile().ev.hearth'), { 1: 'local-game', 2: 'phone-game' });
  assert.deepEqual(ev.value('events').ev.hearth, { 1: 'local-game', 2: 'phone-game' });
}

const DOORS = ['events.js', 'ev-doors.js', 'ev-hearth.js', 'ev-audit.js'];
const doors = (d) => json(d, "evFile().ev.doors.years['2026']");
const setDoors = (d, code) => d.run(`(() => { const y = evState('doors').years['2026']; ${code}; return evSave(); })()`);

async function twoDevices() {
  const srv = server();
  const desk = device(srv, DOORS);
  const phone = device(srv, DOORS);
  await desk.run('evLoadPrefs()');
  await desk.run(`(() => { evState('doors').years['2026'] = { doors: { 1: 'a', 2: 'b', 3: 'c', 4: 'd', 5: 'e' }, opened: [1], swaps: 2 }; return evSave(); })()`);
  await phone.run('evLoadPrefs()');
  assert.deepEqual(doors(phone).doors, doors(desk).doors, 'a second device sees the drawn month');

  // The bug: the desktop was left open. The phone opens door 2, then the stale desktop
  // opens door 3 — which used to write its whole file and put door 2 back.
  await setDoors(phone, 'y.opened.push(2)');
  await setDoors(desk, 'y.opened.push(3)');
  assert.equal(srv.log.conflicts, 1, 'the stale write was refused once');
  assert.deepEqual(srv.value('events').ev.doors.years['2026'].opened.sort(), [1, 2, 3], 'nothing the phone did is lost');
  assert.deepEqual(doors(desk).opened.sort(), [1, 2, 3], 'the desktop now shows the phone’s door');
  await phone.run('evLoadPrefs(true)');
  assert.deepEqual(doors(phone).opened.sort(), [1, 2, 3], 'and the phone shows the desktop’s');

  // Changes, not just additions, travel: a swap, then a whole new month.
  await setDoors(phone, "y.doors['4'] = 'z'; y.swaps = 1");
  await desk.run('evLoadPrefs(true)');
  assert.equal(doors(desk).doors['4'], 'z', 'a swapped door reaches the other device');
  assert.equal(doors(desk).swaps, 1);
  await setDoors(desk, "y.doors = { 1: 'n1', 2: 'n2' }; y.opened = []; y.swaps = 2");
  await phone.run('evLoadPrefs(true)');
  assert.deepEqual(doors(phone), { doors: { 1: 'n1', 2: 'n2' }, opened: [], swaps: 2 }, 'a redraw replaces the month everywhere');

  // Both devices spend a swap before either hears about the other's: two tokens are gone.
  await setDoors(desk, "y.doors['1'] = 's1'; y.swaps = 1");
  await setDoors(phone, "y.doors['2'] = 's2'; y.swaps = 1");
  assert.deepEqual(srv.value('events').ev.doors.years['2026'], { doors: { 1: 's1', 2: 's2' }, opened: [], swaps: 0 },
    'concurrent swaps both stand and both count');

  // Removals travel too: a Hearth slot cleared, an Audit verdict undone.
  await desk.run(`(() => { const h = evState('hearth'); h.shelf = ['g1', 'g2', null, null, null, null]; h.lit = ['g1']; evState('audit').verdicts = { g9: { v: 'drop', at: '2026-12-01' } }; return evSave(); })()`);
  await phone.run('evLoadPrefs(true)');
  await phone.run(`(() => { const h = evState('hearth'); h.shelf[0] = null; h.lit = []; delete evState('audit').verdicts.g9; return evSave(); })()`);
  await desk.run(`(() => { evState('hearth').shelf[3] = 'g4'; return evSave(); })()`);   // stale: conflict, merged
  const merged = srv.value('events').ev;
  assert.deepEqual(merged.hearth.shelf, [null, 'g2', null, 'g4', null, null], 'a clear on one device and a fill on the other both land');
  assert.deepEqual(merged.hearth.lit, []);
  assert.deepEqual(merged.audit.verdicts, {}, 'an undone verdict stays undone');

  // Offline edits are kept and sent on the next pull.
  const offline = device(srv, DOORS, {
    fetchImpl: async (url, o) => { if (offline.down) throw new Error('offline'); return srv.handle(url, o); },
  });
  offline.down = false;
  await offline.run('evLoadPrefs()');
  offline.down = true;
  await setDoors(offline, 'y.opened.push(2)');
  offline.down = false;
  await offline.run('evLoadPrefs(true)');
  await offline.run('Promise.resolve()');
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(srv.value('events').ev.doors.years['2026'].opened, [2], 'an offline open is uploaded once back');
}

async function signedOut() {
  const srv = server({ events: { v: 1, ev: { doors: { years: {} } } } });
  const d = device(srv, DOORS, { admin: false });
  await d.run('evLoadPrefs()');
  await d.run(`(() => { evState('doors').years['2026'] = { doors: {}, opened: [1], swaps: 2 }; return evSave(); })()`);
  assert.equal(srv.log.gets + srv.log.puts, 0, 'a signed-out browser never asks');
  assert.ok(d.storage.get('gamedex.events').includes('"opened":[1]'), 'but keeps its own copy');
}

(async () => {
  await legacyAndFailures();
  await twoDevices();
  await signedOut();
  console.log('Event prefs: migration, retries, conflicts, removals, swaps and offline sync passed');
})().catch((error) => { console.error(error); process.exitCode = 1; });
