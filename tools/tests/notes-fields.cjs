/* The Notes-derived fields have ONE implementation: src/notes.py.

   The server unpacks Notes into digitalPlatform / subscription / requiredAccessory
   (and the rest) on every Games row, and re-derives them when a Notes edit lands.
   The browser must take those fields rather than re-deriving them:

   1. The Subplatform rules (subplatform.js) bucket games by the served fields, and
      neither they nor challenges.js carry a copy of the vocabularies (a copy drifts:
      it already used different field names).
   2. editPost / editDrop patch the in-memory row with the `derived` fields the
      server returns, so the Steam -> GOG edit you just made moves the game to the
      right challenge bucket without a reload.

   Run:  node tools/tests/notes-fields.cjs
*/
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { readAppSource, coreFetch, subplatformSandbox, SUBPLATFORM_COLUMNS } = require('./app-source.cjs');

const root = path.resolve(__dirname, '../..');

// ---- 1. the Subplatform rules read the served fields -------------------------
// challenges.js no longer buckets by hand (subplatform.js holds the rule table), and
// neither file carries a copy of the Notes vocabularies.
for (const file of ['static/challenges.js', 'static/subplatform.js']) {
  const src = fs.readFileSync(path.join(root, file), 'utf8');
  for (const copy of ['chNoteFacts', 'CH_DIGITAL_PLATFORMS', 'CH_SUBSCRIPTIONS',
    'CH_LIMITED_PRINT', 'CH_MEDIA_FORMATS', 'CH_ACCESSORIES', '"Xbox Game Pass"', '"Super Scope"']) {
    assert.ok(!src.includes(copy), `${file} re-derives Notes again (${copy})`);
  }
}
const bucket = subplatformSandbox(SUBPLATFORM_COLUMNS).spSubplatform;

const cases = [
  [{ platform: 'PC', notes: 'Steam', digitalPlatform: 'Steam', owned: true }, 'PC (Steam)'],
  [{ platform: 'PC', notes: 'Steam', digitalPlatform: 'Steam', vr: true, dlc: true }, 'PC (Steam) (VR) (DLC)'],
  [{ platform: 'Xbox One', notes: 'Xbox Game Pass', subscription: 'Xbox Game Pass', format: 'Digital' }, 'Xbox One (Xbox Game Pass)'],
  [{ platform: 'SNES', notes: 'Super Scope', requiredAccessory: 'Super Scope', releaseRegion: 'Japan', owned: true }, 'SNES (Super Scope)'],
  [{ platform: 'SNES', releaseRegion: 'Japan', owned: true }, 'SNES (Super Famicom)'],
  [{ platform: 'Arcade', notes: 'LaserDisc', physicalMedia: 'LaserDisc' }, 'Arcade (LaserDisc)'],
  [{ platform: 'NES', notes: 'Bootleg', owned: true }, 'NES (Bootleg)'],
  // A Notes value with no served field is just text, never a storefront.
  [{ platform: 'PC', notes: 'Steam', owned: true }, 'PC'],
];
for (const [row, want] of cases) assert.equal(bucket(row), want, JSON.stringify(row));

// ---- 2. edits apply the server's derived fields ----------------------------
let reply;
const ctx = vm.createContext({
  console, renders: 0,
  document: { addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
  fetch: async () => ({ ok: true, json: async () => reply }),
  showToast() {}, escapeHtml: (s) => String(s),
  rowFacetForget() {},                 // launch.js's facet memo; nothing to forget here
  DATA: { sheets: { games: { rows: [] } } },
});
vm.runInContext(coreFetch(), ctx);
vm.runInContext('function renderAll() { renders++; }', ctx);
vm.runInContext(readAppSource(path.join(root, 'static/edits.js'), 'utf8'), ctx);
vm.runInContext('function editsPaintBadge() {}', ctx);
const editPost = vm.runInContext('editPost', ctx);
const editDrop = vm.runInContext('editDrop', ctx);

(async () => {
  const row = { _k: 'k', platform: 'PC', notes: 'Steam', digitalPlatform: 'Steam' };
  ctx.DATA.sheets.games.rows.push(row);
  const none = { digitalPlatform: null, subscription: null, requiredAccessory: null, edition: null };

  reply = { ok: true, value: 'Xbox Game Pass', rows: 1, derived: { ...none, subscription: 'Xbox Game Pass' } };
  await editPost(row, 'notes', 'Xbox Game Pass');
  assert.equal(row.notes, 'Xbox Game Pass');
  assert.equal(row.subscription, 'Xbox Game Pass');
  assert.ok(!('digitalPlatform' in row), 'the old storefront is cleared');
  assert.ok(!('edition' in row), 'null fields are removed, not stored as null');
  assert.equal(bucket(row), 'PC (Xbox Game Pass)');

  // Dropping the edit puts the sheet's Notes back, with the fields the server re-derived.
  reply = { ok: true, dropped: true, state: 'pending', base: 'Steam', derived: { ...none, digitalPlatform: 'Steam' } };
  await editDrop('games', 'k', 'notes');
  assert.equal(row.notes, 'Steam');
  assert.equal(row.digitalPlatform, 'Steam');
  assert.ok(!('subscription' in row));
  assert.equal(bucket(row), 'PC (Steam)');

  // Any other column carries no `derived`, and touches nothing else.
  reply = { ok: true, value: 0.9, rows: 1 };
  await editPost(row, 'rating', 0.9);
  assert.equal(row.rating, 0.9);
  assert.equal(row.digitalPlatform, 'Steam');

  console.log('notes-fields: ok');
})().catch((e) => { console.error(e); process.exitCode = 1; });
