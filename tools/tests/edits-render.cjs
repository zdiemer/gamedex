const { readAppSource, coreFetch } = require('./app-source.cjs');
/* Render-path check for static/edits.js.

   The write surfaces are ~500 lines of template literal, and the failure mode they
   have is not a wrong pixel: `escapeHtml` calls `.replace` on its argument, so
   handing it a number throws, and a throw part-way through building innerHTML
   leaves the skeleton that was there before it on screen FOREVER. It reads as a
   hang rather than an error — which is exactly how the IGDB search shipped in
   1.75.0 (`r.year` is a number).

   Half the values on these screens are numbers off the API — a release year, a
   price, a rating, an IGDB id — so this renders all three surfaces with
   API-shaped data, numbers as numbers, and fails if anything throws or if a
   value doesn't make it into the markup.

   The DOM is a stub, not jsdom (no npm in this pod). Elements record what is
   assigned to their innerHTML and return the SAME stub for a given selector, so
   the test can read back what each surface rendered and can pre-seed the handful
   of properties the code reads before it writes (an input's value, the node lists
   it wires handlers onto). That is enough to execute every template literal,
   which is the whole point.

   Run:  node tools/tests/edits-render.cjs
*/

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

let PRESEED = {};

function makeEl(sel = '') {
  const el = {
    sel, innerHTML: '', textContent: '', value: '', hidden: false, disabled: false,
    checked: false, open: false, dataset: {}, children: [], _kids: new Map(), _all: {},
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); },
      toggle(c, on) { if (on === undefined ? !this._s.has(c) : on) this._s.add(c); else this._s.delete(c); },
      contains(c) { return this._s.has(c); },
    },
    appendChild(c) { el.children.push(c); return c; },
    insertBefore(c) { el.children.push(c); return c; },
    removeChild() {}, remove() {}, focus() {}, blur() {},
    setAttribute() {}, getAttribute: () => null, closest: () => null,
    addEventListener() {}, removeEventListener() {},
    querySelector(s) {
      if (!el._kids.has(s)) {
        const kid = makeEl(s);
        Object.assign(kid, PRESEED[s] || {});
        el._kids.set(s, kid);
      }
      return el._kids.get(s);
    },
    querySelectorAll(s) { return el._all[s] || []; },
  };
  Object.assign(el, PRESEED[sel] || {});
  return el;
}

function makeDoc() {
  const body = makeEl('body');
  const doc = {
    body, created: [],
    createElement(tag) { const e = makeEl(tag); e.tag = tag; doc.created.push(e); return e; },
    querySelector(s) { return body.querySelector(s); },
    querySelectorAll(s) { return body.querySelectorAll(s); },
    addEventListener() {}, removeEventListener() {},
    documentElement: makeEl('html'),
  };
  return doc;
}

// Numbers as numbers, exactly as /api/data serves them.
const SHEET = {
  meta: { edits: { fields: 2, conflicts: 1, orphans: 0, added: 1 } },
  sheets: {
    games: {
      columns: [
        { key: 'title', label: 'Title', type: 'text' },
        { key: 'platform', label: 'Platform', type: 'text' },
        { key: 'rating', label: 'Rating', type: 'rating' },
        { key: 'playingStatus', label: 'Playing Status', type: 'text' },
        { key: 'purchasePrice', label: 'Purchase Price', type: 'money' },
        { key: 'completionTime', label: 'Completion Time', type: 'hours' },
      ],
      rows: [
        { _k: 'k1', title: 'Chrono Trigger', platform: 'SNES', releaseYear: 1995,
          genre: 'RPG', format: 'Cartridge', condition: 'Complete', releaseRegion: 'NA',
          rating: 0.95, purchasePrice: 120.5, franchise: 'Chrono',
          publisher: 'Square', developer: 'Square' },
        { _k: 'k2', title: 'Wall World', platform: 'PC', releaseYear: 2023 },
        { _rowId: 'add:abc', _added: true, _k: 'k3', title: 'Tempest 2000',
          platform: 'Atari Jaguar', releaseYear: 1994 },
      ],
    },
    completed: { columns: [{ key: 'game', label: 'Game', type: 'text' }], rows: [] },
    onOrder: { columns: [], rows: [] },
  },
};

function load(extra = {}) {
  const document = makeDoc();
  const ctx = vm.createContext({
    document, window: {}, console, setTimeout, clearTimeout, Promise,
    Math, Date, JSON, String, Number, Boolean, Object, Array, Set, Map,
    isFinite, parseInt, encodeURIComponent,
    // The globals edits.js shares with the rest of static/ (core.js, enrich.js).
    escapeHtml: (s) => s.replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])),
    icon: (id, size) => `<svg data-i="${id}" width="${size || 16}"></svg>`,
    fmtDate: (iso) => String(iso),
    fmtCell: (v) => (v === null || v === undefined ? '—' : String(v)),
    fmtHours: (h) => `${h}h`, ratingClass: () => 'r-hi',
    heroHtml: (row, title) => `<header>${title}</header>`,
    IMG: (id, size) => (id ? `/api/img?u=${id}-${size}` : ''),
    IS_ADMIN: true, drawerSheet: 'games',
    showToast: () => {}, renderAll: () => {}, syncScrollLock: () => {}, rowFacetForget: () => {},
    setNav: () => {}, openDrawer: () => {}, closeDrawer: () => {}, confirm: () => true,
    DATA: JSON.parse(JSON.stringify(SHEET)),
    ...extra,
  });
  vm.runInContext(coreFetch(), ctx);
  for (const file of ['components', 'components/dialog', 'edits']) vm.runInContext(readAppSource(
    path.join(__dirname, `../../static/${file}.js`), 'utf8'), ctx);
  return { ctx, document };
}

const flush = () => new Promise((r) => setTimeout(r, 0));
const ok = (s) => process.stdout.write(`  ok   ${s}\n`);

(async () => {
  // ---- 1. the drawer's quick-log strip ----------------------------------
  {
    PRESEED = {};
    const { ctx } = load();
    const quick = vm.runInContext('editsQuickHtml', ctx);
    const html = quick({
      _k: 'k1', title: 'Chrono Trigger', platform: 'SNES', releaseYear: 1995,
      rating: 0.95, completionTime: 24.5, owned: true, completed: false,
      dateStarted: '2026-01-02', priority: 'Must Play', _edited: ['rating'],
    });
    assert.ok(html.includes('Quick log'), 'renders the strip');
    assert.ok(html.includes('95'), 'numeric rating rendered as a percent');
    assert.ok(html.includes('24.5'), 'numeric hours rendered');
    assert.ok(html.includes('ql-dot'), 'the staged-value dot marks the edited cell');
    assert.ok(html.includes('data-ql-toggle="owned"'), 'the owned toggle is there');
    ok('quick log renders with a numeric rating and hours');

    assert.ok(quick({ _k: 'k2', title: 'X', platform: 'PC' }).includes('Quick log'));
    ok('quick log renders for a row with nothing filled in');

    assert.equal(quick({ _k: 'k', _collection: true }), '');
    assert.equal(quick({ _k: 'k', _wlOnly: true }), '');
    assert.equal(quick({ title: 'no key' }), '');
    assert.ok(quick({ _k: 'k', _members: [1, 2] }).includes('Open a single copy'));
    ok('quick log is gated off grouped / wishlist / collection / keyless rows');

    const staged = quick({ _k: 'k3', title: 'Tempest 2000', platform: 'Atari Jaguar',
                           _rowId: 'add:abc', _added: true });
    assert.ok(staged.includes('data-ql-unadd="add:abc"'), 'staged rows offer a discard');
    ok('quick log on a staged row offers to discard it');
  }

  // ---- 2. "Add a game" — the result list and the form ------------------
  {
    // The exact shape /api/igdb/search returns. `year` and `igdbId` are numbers and
    // `status` is null for a released game: this is the payload that shipped broken.
    const payload = {
      query: 'wall world 2',
      results: [{
        igdbId: 325123, name: 'Wall World 2', url: 'https://www.igdb.com/games/wall-world-2',
        cover: 'co7abc', year: 2025, status: 'Early Access', summary: 'Mine, fight, repeat.',
        platforms: [{ igdb: 'PC (Microsoft Windows)', sheet: 'PC' },
                    { igdb: 'Nintendo Switch', sheet: 'Nintendo Switch' }],
        fields: { title: 'Wall World 2', releaseDate: '2025-06-11', releaseYear: 2025,
                  genre: 'Indie', publisher: 'Alawar', developer: 'Alawar' },
      }, {
        // Everything optional missing, including the cover and the platform mapping.
        igdbId: 999, name: 'Wall World', cover: null, year: null, status: null,
        summary: null, platforms: [{ igdb: 'Oculus Quest 2', sheet: null }],
        fields: { title: 'Wall World' },
      }],
    };
    const hits = [makeEl('hit0'), makeEl('hit1')];
    hits[0].dataset = { i: '0' };
    hits[1].dataset = { i: '1' };
    // What the code reads before it writes: the query box's value, and the node
    // list it wires the result clicks onto.
    PRESEED = {
      '#agQ': { value: 'wall world 2' },
      '#agResults': { _all: { '.ed-hit': hits } },
    };
    const posted = [];
    const { ctx } = load({
      fetch: async (url, opts) => {
        if (opts && opts.method === 'POST') {
          posted.push(JSON.parse(opts.body));
          return { ok: true, status: 200, json: async () => ({
            ok: true, rowId: 'add:new1', matchKey: 'wallworld2|pc|2025',
            fields: { title: 'Wall World 2', platform: 'PC', releaseYear: 2025 },
            igdbPinned: true, counts: { fields: 0, conflicts: 0, orphans: 0, added: 1 },
          }) };
        }
        // One search box, five sources: only IGDB has this one.
        if (String(url).includes('source=igdb')) return { ok: true, status: 200, json: async () => payload };
        return { ok: true, status: 200, json: async () => ({ results: [] }) };
      },
    });

    vm.runInContext('openAddGame', ctx)('wall world 2');
    await flush();

    const scrim = vm.runInContext('document.created', ctx).at(-1);
    const edBody = scrim.querySelector('.ed-body');
    const results = edBody.querySelector('#agResults');
    assert.ok(!results.innerHTML.includes('skel'),
      'THE BUG: the skeleton is still on screen — the result list threw while rendering');
    assert.ok(results.innerHTML.includes('Wall World 2'), 'the hit is listed');
    assert.ok(results.innerHTML.includes('2025'), 'the numeric year is rendered');
    assert.ok(results.innerHTML.includes('Early Access'), 'the release status is rendered');
    assert.ok(results.innerHTML.includes('/api/img?u=co7abc'), 'the cover goes through the proxy');
    assert.ok(results.innerHTML.includes('ed-nocover'), 'the coverless hit gets a placeholder');
    ok('IGDB results render — numeric year, status, cover and a bare candidate');

    // Clicking a hit builds the form, which interpolates numbers of its own.
    assert.equal(typeof hits[0].onclick, 'function', 'the hits got click handlers');
    hits[0].onclick();
    const form = edBody.querySelector('#agForm');
    assert.ok(form.innerHTML.includes('Wall World 2'), 'the form is titled with the pick');
    assert.ok(form.innerHTML.includes('value="2025"'), 'the numeric year reaches the field');
    assert.ok(form.innerHTML.includes('2025-06-11'), 'the release date is prefilled');
    assert.ok(form.innerHTML.includes('Indie'), 'the genre is prefilled from IGDB');
    assert.ok(form.innerHTML.includes('Alawar'), 'publisher/developer are prefilled');
    assert.ok(form.innerHTML.includes('ag-prov src') && form.innerHTML.includes('IGDB'),
      'each prefilled field says it came from IGDB');
    assert.ok(edBody.innerHTML.includes('value="Cartridge"'), "the sheet's own format vocabulary is offered");
    assert.ok(results.innerHTML.includes('ag-hit-src'), 'each hit names its source');
    ok('the add form renders with IGDB values prefilled and tagged');

    // And the bare candidate, where every optional field is null.
    hits[1].onclick();
    assert.ok(form.innerHTML.includes('Wall World'), 'the bare candidate renders too');
    assert.ok(form.innerHTML.includes('no IGDB match') === false, 'it still has an IGDB id');
    ok('the add form renders a candidate with no year, cover or platform mapping');

    // Saving: the form reads its inputs, so seed the two that matter.
    edBody.querySelector('[name="platform"]').value = 'PC';
    edBody.querySelector('[name="title"]').value = 'Wall World 2';
    edBody.querySelector('#agSave').onclick();
    await flush();
    assert.equal(posted.length, 1, 'the add was posted');
    assert.equal(posted[0].platform, 'PC');
    assert.equal(posted[0].igdbId, 999, 'it posts the candidate that is selected');
    assert.equal(posted[0].linkUrl, null, 'an IGDB pick posts no link');
    ok('saving posts the chosen platform and IGDB id');
  }

  // ---- 2b. "Add a game" from a pasted link ------------------------------
  {
    PRESEED = { '#agQ': { value: 'https://store.steampowered.com/app/367520/' } };
    const posted = [];
    const { ctx } = load({
      fetch: async (url, opts) => {
        const body = opts && opts.body ? JSON.parse(opts.body) : null;
        posted.push({ url, body });
        if (String(url).includes('resolve-link')) {
          return { ok: true, status: 200, json: async () => ({ result: {
            source: 'steam', sourceLabel: 'Steam', igdbId: null, name: 'Hollow Knight',
            url: 'https://store.steampowered.com/app/367520/', cover: null,
            coverUrl: 'https://cdn.test/header.jpg', year: 2017, status: null, summary: '',
            platforms: [], fields: { title: 'Hollow Knight', releaseYear: 2017, genre: 'Action' } } }) };
        }
        return { ok: true, status: 200, json: async () => ({
          ok: true, rowId: 'add:new2', matchKey: 'hollowknight|pc|2017',
          fields: { title: 'Hollow Knight', platform: 'PC', releaseYear: 2017 },
          igdbPinned: true, pinnedSource: 'Steam', counts: { fields: 0, conflicts: 0, orphans: 0, added: 1 } }) };
      },
    });
    vm.runInContext('openAddGame', ctx)();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    edBody.querySelector('#agGo').onclick();   // a link in the search box is looked up, not searched
    await flush(); await flush();
    const results = edBody.querySelector('#agResults');
    assert.ok(results.innerHTML.includes('Hollow Knight') && results.innerHTML.includes('Steam'), 'the resolved page is listed');
    assert.ok(results.innerHTML.includes('https://cdn.test/header.jpg'), 'a source cover URL is used as-is');
    const form = edBody.querySelector('#agForm');
    assert.ok(form.innerHTML.includes('value="2017"') && form.innerHTML.includes('Steam'), 'its fields fill in, tagged Steam');
    assert.equal(edBody.querySelector('[name="platform"]').value, 'PC', 'a Steam page means PC');
    edBody.querySelector('[name="title"]').value = 'Hollow Knight';
    edBody.querySelector('#agSave').onclick();
    await flush();
    const add = posted.find((p) => p.url === 'api/games');
    assert.ok(add, 'the add was posted');
    assert.equal(add.body.igdbId, null);
    assert.equal(add.body.linkUrl, 'https://store.steampowered.com/app/367520/', 'the pasted link is posted for the server to pin');
    ok('a pasted Steam link resolves, fills the form and is pinned on save');
  }

  // ---- 2c. a hit from another source is read when picked -----------------
  {
    const hit = makeEl('hit0'); hit.dataset = { i: '0' };
    PRESEED = { '#agQ': { value: 'hollow knight' }, '#agResults': { _all: { '.ed-hit': [hit] } } };
    const calls = [];
    const { ctx } = load({
      fetch: async (url, opts) => {
        calls.push(String(url));
        if (String(url).includes('resolve-link')) {
          return { ok: true, status: 200, json: async () => ({ result: {
            source: 'launchbox', sourceLabel: 'LaunchBox', igdbId: null, name: 'Hollow Knight',
            url: 'https://gamesdb.launchbox-app.com/games/details/1-hollow-knight', year: 2017,
            platforms: [{ igdb: 'Nintendo Switch', sheet: 'Nintendo Switch' }],
            fields: { title: 'Hollow Knight', releaseYear: 2017 } } }) };
        }
        if (String(url).includes('source=launchbox')) {
          return { ok: true, status: 200, json: async () => ({ results: [{ source: 'launchbox',
            sourceLabel: 'LaunchBox', name: 'Hollow Knight', resolve: true,
            linkUrl: 'https://gamesdb.launchbox-app.com/games/details/1-hollow-knight',
            platforms: [], fields: { title: 'Hollow Knight' } }] }) };
        }
        return { ok: true, status: 200, json: async () => ({ results: [] }) };
      },
    });
    vm.runInContext('openAddGame', ctx)('hollow knight');
    await flush();
    assert.equal(['igdb', 'steam', 'launchbox', 'ign', 'keitai'].filter((s) => calls.some((c) => c.includes(`source=${s}`))).length, 5,
      'one search asks every source');
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    assert.ok(edBody.querySelector('#agResults').innerHTML.includes('LaunchBox'), 'the hit names its source');
    hit.onclick();
    await flush(); await flush();
    assert.ok(calls.some((c) => c.includes('resolve-link')), 'picking it reads its page');
    assert.equal(edBody.querySelector('[name="platform"]').value, 'Nintendo Switch', 'its one platform is filled in');
    ok('one search box asks every source; a non-IGDB pick is resolved on demand');
  }

  // ---- 3. "Add a game" with no IGDB hits ------------------------------
  {
    PRESEED = { '#agQ': { value: 'zzzznothing' } };
    const { ctx } = load({
      fetch: async () => ({ ok: true, status: 200, json: async () => ({ query: 'z', results: [] }) }),
    });
    vm.runInContext('openAddGame', ctx)('zzzznothing');
    await flush();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    const results = edBody.querySelector('#agResults');
    assert.ok(results.innerHTML.includes('agManual') && results.innerHTML.includes('No results'), 'offers the manual path');
    assert.ok(!results.innerHTML.includes('skel'), 'the skeleton is cleared');
    ok('an empty IGDB search offers to add the game by hand');
  }

  // ---- 4. a failed search must say so, not sit on the skeleton --------
  {
    PRESEED = { '#agQ': { value: 'anything' } };
    const { ctx } = load({ fetch: async () => { throw new Error('offline'); } });
    vm.runInContext('openAddGame', ctx)('anything');
    await flush();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    const html = edBody.querySelector('#agResults').innerHTML;
    assert.ok(html.includes('didn’t answer') && html.includes('IGDB') && html.includes('Keitai Wiki'),
      'every source that failed is named');
    ok('a failed search replaces the skeleton with the error');
  }

  // ---- 5. the pending-edits list --------------------------------------
  {
    // Values of every type the sheet has, as the API serves them.
    const pending = {
      counts: { fields: 3, conflicts: 1, orphans: 1, added: 1 },
      fields: [
        { sheet: 'games', matchKey: 'k1', column: 'rating', value: 0.95, base: 0.8,
          state: 'pending', sheetValue: null, sheetCode: null, updatedAt: '2026-10-03T18:00:00+00:00' },
        { sheet: 'games', matchKey: 'k1', column: 'playingStatus', value: 'Playing', base: null,
          state: 'conflict', sheetValue: 'On Hold', sheetCode: '1', updatedAt: '2026-10-03T18:01:00+00:00' },
        { sheet: 'games', matchKey: 'gone', column: 'purchasePrice', value: 40, base: null,
          state: 'orphan', sheetValue: null, sheetCode: null, updatedAt: '2026-10-03T18:02:00+00:00' },
      ],
      added: [{ rowId: 'add:abc', sheet: 'games', igdbId: 1671, matchKey: 'k3',
                igdbUrl: 'https://www.igdb.com/games/tempest-2000',
                fields: { title: 'Tempest 2000', platform: 'Atari Jaguar', releaseDate: '1994-04-01',
                          releaseYear: 1994, developer: 'Llamasoft', publisher: 'Atari',
                          franchise: 'Tempest', genre: 'Shooter' },
                createdAt: '2026-10-03T18:03:00+00:00', retiredAt: null }],
    };
    const pendRows = [makeEl('p0'), makeEl('p1'), makeEl('p2')];
    pendRows.forEach((r, i) => { r.dataset = { sheet: 'games', key: pending.fields[i].matchKey,
                                               col: pending.fields[i].column }; });
    const addedRows = [makeEl('a0')];
    addedRows[0].dataset = { row: 'add:abc' };
    PRESEED = { '.ed-body': { _all: {
      '.ed-pend[data-col]': pendRows, '.ed-pend[data-row]': addedRows } } };
    let opened = null;
    const withoutPendingRow = JSON.parse(JSON.stringify(SHEET));
    withoutPendingRow.sheets.games.rows = withoutPendingRow.sheets.games.rows
      .filter((row) => row._rowId !== 'add:abc');
    const { ctx } = load({
      fetch: async () => ({ ok: true, status: 200, json: async () => pending }),
      DATA: withoutPendingRow,
      openDrawer: (row, sheet, keepStack, returnTo) => {
        opened = { row, sheet, keepStack, returnTo };
      },
    });
    vm.runInContext('openPendingEdits', ctx)();
    await flush();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    const h = edBody.innerHTML;
    assert.ok(!h.includes('Loading…'), 'the loading line was replaced');
    assert.ok(h.includes('Conflicts'), 'the conflict section renders');
    assert.ok(h.includes('On Hold'), "the sheet's conflicting value is shown");
    assert.ok(h.includes('0.95'), 'a numeric staged value renders');
    assert.ok(h.includes('40'), 'a numeric orphaned value renders');
    assert.ok(h.includes('type <b>1</b>'), 'the Excel code to type is shown');
    assert.ok(h.includes('Chrono Trigger'), 'the row is named from the dataset');
    assert.ok(h.includes('Orphans'), 'the orphan section renders');
    assert.ok(h.includes('Tempest 2000') && h.includes('IGDB 1671'), 'the added row renders');
    for (const value of ['Atari Jaguar', '1994-04-01', 'Llamasoft', 'Atari', 'Tempest', 'Shooter']) {
      assert.ok(h.includes(value), `the added row shows ${value}`);
    }
    assert.ok(h.includes('href="https://www.igdb.com/games/tempest-2000"'),
      'the IGDB id links to the canonical game page');
    ok('the pending list renders conflicts, orphans, numbers and added rows');

    assert.equal(typeof pendRows[0].querySelector('[data-drop]').onclick, 'function');
    assert.equal(typeof pendRows[1].querySelector('[data-keep]').onclick, 'function');
    assert.equal(typeof addedRows[0].querySelector('[data-unadd]').onclick, 'function');
    addedRows[0].querySelector('[data-open]').onclick();
    assert.equal(opened.sheet, 'games');
    assert.equal(opened.row._rowId, 'add:abc');
    assert.equal(opened.row._k, 'k3');
    assert.equal(opened.row.title, 'Tempest 2000');
    assert.equal(opened.keepStack, false);
    assert.equal(opened.returnTo.label, 'Pending edits');
    assert.equal(typeof opened.returnTo.open, 'function');
    ok('the pending list wires actions and gives the drawer a Pending edits return');
  }

  // ---- 6. nothing staged ----------------------------------------------
  {
    PRESEED = {};
    const { ctx } = load({
      fetch: async () => ({ ok: true, status: 200, json: async () => ({
        counts: { fields: 0, conflicts: 0, orphans: 0, added: 0 }, fields: [], added: [] }) }),
    });
    vm.runInContext('openPendingEdits', ctx)();
    await flush();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    assert.ok(edBody.innerHTML.includes('Nothing staged'), 'says so plainly');
    ok('an empty pending list says everything matches the spreadsheet');
  }

  // ---- 7. the drawer's edit mode ----------------------------------------
  {
    PRESEED = {};
    const { ctx } = load();
    const editHtml = vm.runInContext('drawerEditHtml', ctx);
    const modeHtml = vm.runInContext('drawerModeHtml', ctx);
    const formHtml = vm.runInContext('playthroughFormHtml', ctx);
    const row = {
      _k: 'k1', title: 'Chrono Trigger', platform: 'SNES', releaseYear: 1995,
      rating: 0.955, playingProgress: 0.5, completionTime: 24.5, purchasePrice: 120.5,
      owned: true, vr: false, playingStatus: 'Playing', english: 'Full', format: 'Cartridge',
      notes: 'Limited Run Games', limitedPrint: 'Limited Run Games', copiesOwned: 2,
      _edited: ['purchasePrice'],
    };
    const pts = [
      { _k: 'k1', game: 'Chrono Trigger', date: '2019-04-11', started: '2019-03-02',
        playTime: 41.3, rating: 0.95, notes: 'Peerless.' },
      { _k: 'k1', game: 'Chrono Trigger', date: '2026-12-25', playTime: 22,
        rating: 0.9, _rowId: 'add:pt1', _added: true, steamDeck: true },
    ];
    const html = editHtml(row, { playthroughs: pts, hours: 27.5 });
    assert.ok(html.includes('value="96"'), 'a 0..1 rating shows as a whole percent');
    assert.ok(html.includes('value="50"'), 'progress shows as a percent');
    assert.ok(html.includes('value="120.5"'), 'a numeric price renders');
    assert.ok(html.includes('data-de="owned" data-kind="bool" checked'), 'flags reflect the row');
    assert.ok(/<option selected>Playing<\/option>/.test(html), 'the status select picks the cell');
    assert.ok(html.includes('Native English'), 'blank translation reads as native');
    assert.ok(html.includes('Limited print: Limited Run Games'), 'Notes facts are named');
    assert.ok(html.includes('Copies: 2'), 'a numeric Notes fact renders');
    assert.ok(html.includes('ql-dot'), 'a staged cell carries the dot');
    assert.ok(html.indexOf('2026-12-25') < html.indexOf('2019-04-11'), 'newest playthrough first');
    assert.ok(html.includes('data-de-unlog="add:pt1"'), 'a staged playthrough can be discarded');
    assert.ok(!html.includes('data-de-unlog="undefined"'), 'sheet playthroughs cannot');
    assert.ok(html.includes('data-de-save disabled'), 'nothing to save until something changes');
    ok('edit mode renders a copy with numbers as numbers');

    const open = editHtml(row, { playthroughs: [], logOpen: true, hours: 27.5 });
    assert.ok(open.includes('id="deLog"') && open.includes('HowLongToBeat: 28'), 'log form opens with the hint');
    assert.ok(open.includes('None yet'), 'empty list says so');
    ok('edit mode opens straight into the log form');

    const bare = editHtml({ _k: 'k2', title: 'Wall World', platform: 'PC' }, {});
    assert.ok(bare.includes('data-de="notes"') && bare.includes('Playthroughs'), 'a row with nothing filled in still renders');
    const form = formHtml({ _k: 'k2', title: 'X', platform: 'PC', rating: 0.8, vr: true }, {});
    assert.ok(form.includes('data-pt="rating" value="80"'), 'the game rating prefills the playthrough');
    assert.ok(form.includes('data-pt="vr" checked'), 'a VR game prefills VR');
    ok('log form prefills from the copy');

    assert.ok(modeHtml(row, 'view').includes('data-de-mode="edit"'));
    assert.equal(modeHtml({ _k: 'k', _collection: true }, 'view'), '');
    assert.equal(modeHtml({ _k: 'k', _members: [1, 2] }, 'view'), '');
    assert.equal(modeHtml({ title: 'no key' }, 'view'), '');
    ok('the View / Edit switch is gated like the quick log');
  }

  // ---- 8. edit mode's "The game": your word on top of IGDB's ------------
  {
    PRESEED = {};
    const rec = { igdbId: 14593, genres: ['Platform', 'Adventure'], developers: ['Team Cherry'],
      publishers: ['Team Cherry'], franchises: [] };
    const sw = { _k: 'hk|sw', title: 'Hollow Knight', platform: 'Nintendo Switch', genre: 'Metroidvania',
      developer: 'Team Cherry', publisher: 'team cherry ' };
    const pc = { _k: 'hk|pc', title: 'Hollow Knight', platform: 'PC', genre: 'Metroidvania', developer: 'Team Cherry' };
    const own = { _k: 'hk|ps4', title: 'Hollow Knight', platform: 'PlayStation 4', genre: 'Action' };
    const posted = [];
    const data = JSON.parse(JSON.stringify(SHEET));
    data.sheets.games.rows = [sw, pc, own];
    const { ctx } = load({
      DATA: data,
      igdbRecOf: (r) => (r && r._k && r._k.startsWith('hk|') ? rec : {}),
      fetch: async (url, opts) => {
        const body = JSON.parse(opts.body);
        posted.push(body);
        return { ok: true, status: 200, json: async () => ({ ok: true, value: body.value,
          counts: { fields: posted.length, conflicts: 0, orphans: 0, added: 0 } }) };
      },
    });
    const game = vm.runInContext('deGameCtx', ctx)(sw);
    assert.equal(game.label, 'IGDB');
    assert.equal(game.base.genre, 'Platform', "IGDB's first genre is the suggestion");
    assert.equal(game.base.franchise, undefined, 'an empty IGDB list suggests nothing');
    assert.equal(game.copies.length, 2, 'the other copies of the same IGDB game');
    const html = vm.runInContext('drawerEditHtml', ctx)(sw, { game });
    const sec = html.slice(html.indexOf('de-game'), html.indexOf('</section>', html.indexOf('de-game')));
    assert.ok(sec.includes('data-ag-undo="genre"'), 'a genre that differs from IGDB is yours, with an undo');
    assert.ok(/data-de-prov="developer">\s*<span class="ag-prov src">/.test(sec), 'a developer equal to IGDB is tagged IGDB');
    assert.ok(/data-de-prov="publisher">\s*<span class="ag-prov src">/.test(sec), 'case and spacing do not make it yours');
    assert.ok(sec.includes('ag-prov src') && sec.includes('IGDB'), 'the tags name the source');
    assert.ok(sec.includes('Also change on PC, PlayStation 4'), 'it offers to change the other copies');
    assert.ok(html.indexOf('de-game') < html.indexOf('<h3>Your copy'), 'it sits above Your copy');
    ok('The game section tags each field against IGDB and offers the other copies');

    const unlinked = vm.runInContext('deGameCtx', ctx)({ _k: 'x', title: 'Bootleg', platform: 'NES', genre: 'Action' });
    const bare = vm.runInContext('drawerEditHtml', ctx)({ _k: 'x', title: 'Bootleg', genre: 'Action' }, { game: unlinked });
    assert.ok(bare.includes('data-de="genre"') && bare.includes('value="Action"'), 'unlinked: the field is still editable');
    assert.ok(!bare.includes('class="ag-prov ') && !bare.includes('data-de-copies') && !bare.includes('on top of'),
      'unlinked: no source tags and no copies offer');
    ok('an unlinked game still edits its game fields');

    // Saving a new genre carries to the copy that said the same thing, not the one with its own word.
    const box = { checked: true };
    const body = { querySelector: (sel) => (sel === '[data-de-copies]' ? box : null) };
    const n = await vm.runInContext('deWriteCopies', ctx)(body, sw, [{ col: 'genre', value: 'Soulslike' },
      { col: 'rating', value: 0.9 }], game);
    assert.equal(n, 1, 'one other copy changed');
    assert.deepEqual(posted.map((p) => [p.key, p.column, p.value]), [['hk|pc', 'genre', 'Soulslike']],
      'only the matching copy, only the game column');
    box.checked = false;
    assert.equal(await vm.runInContext('deWriteCopies', ctx)(body, sw, [{ col: 'genre', value: 'X' }], game), 0,
      'unticked: this copy only');
    ok('a game-column edit carries to copies that agreed, and only when asked');
  }

  // ---- 9. per-row parity: the cells that were add-only, playthroughs, orders --
  {
    PRESEED = {};
    const posted = [];
    const data = JSON.parse(JSON.stringify(SHEET));
    const copy = { _k: 'ct|snes|1995', title: 'Chrono Trigger', platform: 'SNES', releaseYear: 1995,
      releaseRegion: 'Japan', metacriticRating: 0.92, mameRomset: 'chrono' };
    const run1 = { _k: 'ct|snes|1995', game: 'Chrono Trigger', date: '2019-04-11', rating: 0.95, playTime: 41.3,
      genre: 'RPG', col: 41 };
    const run2 = { _k: 'ct|snes|1995', game: 'Chrono Trigger', date: '2026-12-25', rating: 0.9,
      _rowId: 'add:pt9', _added: true, col: 1756 };
    data.sheets.games.rows = [copy];
    data.sheets.completed = { columns: [], rows: [run1, run2] };
    data.sheets.onOrder = { columns: [], rows: [{ _k: 'cp|switch|', title: 'Corpse Party', platform: 'Nintendo Switch',
      vendor: 'Amazon', status: 'Pending', format: 'Physical', price: 38.86, orderedDate: '2026-01-24',
      estimatedRelease: 'N/A' }] };
    const { ctx } = load({
      DATA: data, drawerSheet: 'games', igdbRecOf: () => ({}),
      fetch: async (url, opts) => {
        const body = opts && opts.body ? JSON.parse(opts.body) : null;
        posted.push({ url, method: (opts && opts.method) || 'GET', body });
        return { ok: true, status: 200, json: async () => ({ ok: true, value: body && body.value,
          fields: { ...(body || {}) }, counts: { fields: 1, conflicts: 0, orphans: 0, added: 0 } }) };
      },
    });
    const html = vm.runInContext('drawerEditHtml', ctx)(copy, { playthroughs: [run1, run2], game: { base: {}, label: '', copies: [] } });
    assert.ok(html.includes('data-de="releaseRegion"') && html.includes('value="Japan"'), 'release region is editable');
    assert.ok(html.includes('data-de="metacriticRating" data-kind="pct"') && html.includes('value="92"'), 'Metacritic shows as a percent');
    assert.ok(html.includes('data-de="mameRomset"') && html.includes('value="chrono"'), 'MAME romset is editable');
    assert.ok(html.includes('data-de-pt-edit="ct|snes|1995@2019-04-11"'), 'a sheet playthrough is addressed by its finish date');
    assert.ok(html.includes('data-de-pt-edit="add:pt9"'), 'a staged playthrough by its row id');
    ok('the add-only cells are editable, and every playthrough has an Edit button');

    const form = vm.runInContext('playthroughFormHtml', ctx)(copy, {}, run1);
    assert.ok(form.includes('Edit playthrough') && form.includes('#41'), 'the edit form names the run');
    assert.ok(/data-pt="date"\s+value="2019-04-11"\s*disabled/.test(form), "a sheet run's finish date is locked");
    assert.ok(/data-pt="playTime" value="41.3"/.test(form.replace(/\s+/g, " ")) && form.includes('data-pt="rating" value="95"'), 'it prefills from the run');
    assert.ok(form.includes('data-pt="genre"') && form.includes('value="RPG"'), "the row's game cells are there too");
    assert.ok(!form.includes('data-pt-mark'), 'no "also mark the copy" on an edit');
    const staged = vm.runInContext('playthroughFormHtml', ctx)(copy, {}, run2);
    assert.ok(!/data-pt="date"[^>]*disabled/.test(staged), "a staged run's date can still be corrected");
    ok('the playthrough edit form prefills from the run and locks a sheet row’s finish date');

    // The key helper and the pending list's lookup agree on the playthrough key.
    const found = vm.runInContext('rowForEditKey', ctx)('completed', 'ct|snes|1995@2019-04-11');
    assert.equal(found, run1, 'rowForEditKey finds the run by its playthrough key');
    assert.equal(vm.runInContext('rowForEditKey', ctx)('games', 'ct|snes|1995'), copy);
    await vm.runInContext('editPost', ctx)(run1, 'rating', 0.97, 'completed', { quiet: true, key: 'ct|snes|1995@2019-04-11' });
    assert.deepEqual(posted.at(-1).body, { key: 'ct|snes|1995@2019-04-11', column: 'rating', value: 0.97, sheet: 'completed' },
      'an edit to one run posts its playthrough key');
    ok('a playthrough edit is posted under that run’s own key');

    // On Order: edit mode and the add dialog.
    vm.runInContext('drawerSheet = "onOrder"', ctx);
    const order = data.sheets.onOrder.rows[0];
    assert.ok(vm.runInContext('drawerModeHtml', ctx)(order, 'view').includes('data-de-mode="edit"'), 'orders get the Edit switch');
    assert.ok(!vm.runInContext('drawerModeHtml', ctx)(order, 'view').includes('data-de-log'), 'but no Log a finished game');
    const oh = vm.runInContext('orderEditHtml', ctx)(order);
    assert.ok(oh.includes('data-de="vendor"') && oh.includes('value="Amazon"'), 'vendor prefills');
    assert.ok(oh.includes('data-de="price" data-kind="money"') && oh.includes('value="38.86"'), 'price prefills');
    assert.ok(/data-de="estimatedRelease" data-kind="date" value=""/.test(oh) && oh.includes('The sheet says N/A'),
      '"N/A" shows as a blank date with a hint');
    ok('an order row edits its vendor, status, format, price and dates');

    const deChanges = vm.runInContext('deChanges', ctx);
    const el = (de, kind, value) => ({ dataset: { de, kind }, value, checked: false });
    const fake = (els) => ({ querySelectorAll: () => els });
    const plain = (v) => JSON.parse(JSON.stringify(v));   // arrays from the vm realm
    assert.deepEqual(plain(deChanges(fake([el('estimatedRelease', 'date', '')]), order)), [], 'leaving "N/A" blank is no change');
    assert.deepEqual(plain(deChanges(fake([el('estimatedRelease', 'date', '2027-03-01')]), order)),
      [{ col: 'estimatedRelease', value: '2027-03-01' }], 'a real date replaces it');
    ok('a date cell holding words survives saving other fields');
    vm.runInContext('drawerSheet = "games"', ctx);
  }

  // ---- 10. Add an order -------------------------------------------------
  {
    PRESEED = {};
    const posted = [];
    const data = JSON.parse(JSON.stringify(SHEET));
    data.sheets.onOrder = { columns: [], rows: [{ _k: 'x', title: 'Corpse Party', platform: 'Nintendo Switch', vendor: 'Amazon', status: 'Pending' }] };
    const { ctx } = load({
      DATA: data,
      fetch: async (url, opts) => {
        posted.push({ url, body: JSON.parse(opts.body) });
        return { ok: true, status: 200, json: async () => ({ ok: true, rowId: 'add:o1', matchKey: 'corpseparty2|nintendo switch|',
          fields: { title: 'Corpse Party 2', platform: 'Nintendo Switch', vendor: 'Amazon' }, counts: { fields: 0, conflicts: 0, orphans: 0, added: 1 } }) };
      },
    });
    vm.runInContext('openAddOrder', ctx)();
    const edBody = vm.runInContext('document.created', ctx).at(-1).querySelector('.ed-body');
    assert.ok(edBody.innerHTML.includes('data-ag-kind="onOrder" aria-pressed="true"') && edBody.innerHTML.includes('name="vendor"'), 'it opens switched to On order, with the order fields');
    assert.ok(!edBody.innerHTML.includes('name="condition"'), 'no copy-only fields');
    for (const n of ['platform', 'vendor', 'status']) {
      assert.ok(edBody.innerHTML.includes(`<select name="${n}" data-pot="${n}">`), `${n} is a dropdown`);
      assert.ok(edBody.innerHTML.includes(`data-pot-text="${n}" hidden`), `${n} can switch to typing a new value`);
    }
    assert.ok(/<option value="Amazon">Amazon<\/option>/.test(edBody.innerHTML), "the sheet's vendors are the options");
    assert.ok(/<option value="Pending" selected>/.test(edBody.innerHTML), 'status starts at the usual one');
    const pot = vm.runInContext('pickOrTypeHtml', ctx);
    const grouped = pot('platform', [{ label: 'This game', values: ['PC', 'PC'] }, { label: 'Yours', values: ['SNES', '', 'PC'] }], { value: 'Vectrex' });
    assert.equal((grouped.match(/>PC</g) || []).length, 1, 'repeats are dropped');
    assert.ok(grouped.indexOf('Vectrex') < grouped.indexOf('This game'), 'a value not in the list is kept, first');
    assert.ok(grouped.includes('Other…') && grouped.includes('<optgroup label="Yours">'), 'groups and the escape hatch');
    assert.ok(pot('v', ['<b>']).includes('&lt;b&gt;'), 'values are escaped');
    assert.ok(edBody.innerHTML.includes('Add the order'), 'the button says what it does');
    const all = vm.runInContext('addGameFieldsHtml', ctx)({ title: 'X', genre: 'Role-playing (RPG)' }, { genre: 'Role-playing (RPG)' }, 'IGDB');
    assert.ok(all.includes('<select name="genre" data-pot="genre">') && all.includes('<select name="releaseRegion"'), 'genre and region are dropdowns');
    assert.ok(/<option value="Role-playing \(RPG\)" selected>/.test(all), "a source's genre outside the list is kept, selected");
    assert.ok(/data-ag-prov="genre">\s*<span class="ag-prov src">/.test(all), 'and tagged with its source');
    assert.ok(all.includes('name="publisher" data-ag-field') && all.includes('list="agPub"'), 'publisher stays a text box with suggestions');
    const titleOnly = vm.runInContext('addGameFieldsHtml', ctx)({ title: 'X' }, {}, '', ['title']);
    assert.ok(titleOnly.includes('name="title"') && !titleOnly.includes('name="genre"'), 'an order asks only for the title');
    edBody.querySelector('[name="title"]').value = 'Corpse Party 2';
    edBody.querySelector('[name="platform"]').value = 'Nintendo Switch';
    edBody.querySelector('[name="vendor"]').value = 'Amazon';
    edBody.querySelector('[name="price"]').value = '42.5';
    edBody.querySelector('#agSave').onclick();
    await flush();
    const add = posted.find((p) => p.url === 'api/games');
    assert.equal(add.body.sheet, 'onOrder', 'posted to the order sheet');
    assert.equal(add.body.fields.vendor, 'Amazon');
    assert.equal(add.body.fields.price, 42.5);
    assert.equal(add.body.fields.genre, undefined, 'no game columns on an order');
    assert.equal(data.sheets.onOrder.rows.length, 2, 'the order joins the live On Order list');
    ok('Add an order posts an onOrder row and shows it straight away');
  }

  process.stdout.write('\nall render checks passed\n');
})().catch((err) => {
  process.stdout.write(`\nFAILED: ${err.message}\n${err.stack}\n`);
  process.exit(1);
});
