/* Read a feature with its component declarations for VM/unit tests.
   Browser tests still exercise the actual deferred script order. */
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const manifest = require('../components/locations.json');
function readAppSource(filename, options) {
  const relative = path.relative(path.join(root, 'static'), path.resolve(filename)).split(path.sep).join('/');
  const files = manifest.bindings[relative];
  if (!files) return fs.readFileSync(filename, options);
  return files.map(file => fs.readFileSync(path.join(root, 'static', file), options)).join('\n');
}
// The shared constant tables from core.js that feature files read at load time (the month
// names). Extracted rather than restated, so a sandbox can't drift from the real table;
// core.js itself needs a browser and isn't loaded whole.
function coreTables() {
  const core = fs.readFileSync(path.join(root, 'static', 'core.js'), 'utf8');
  const decls = ['MONTH_NAMES', 'MONTH_ABBR'].map((name) => {
    const m = core.match(new RegExp(`^const ${name} = [\\s\\S]*?;$`, 'm'));
    if (!m) throw new Error(`core.js no longer declares ${name}`);
    return m[0];
  });
  return decls.join('\n');
}
// core.js's API request helpers (fetchJSON, apiErrorMessage), the whole "API requests"
// section. A sandbox that loads a feature which fetches runs this first, exactly as the page
// loads core.js first; the helpers call whatever `fetch` the sandbox stubs.
function coreFetch() {
  const core = fs.readFileSync(path.join(root, 'static', 'core.js'), 'utf8');
  const m = core.match(/^\/\/ ---- API requests -+\n[\s\S]*?(?=^\/\/ ---- )/m);
  if (!m || !/function fetchJSON\(/.test(m[0]) || !/function apiErrorMessage\(/.test(m[0])) {
    throw new Error('core.js no longer has an "API requests" section with fetchJSON and apiErrorMessage');
  }
  return m[0];
}
/* The Subplatform rule table (subplatform.js) running on the real criteria engine
   (criteria.js) and the real facet reader (_rowFacetItems, launch.js), in a VM with the
   rest of the page stubbed. `columns` are the Games columns as the server describes them;
   `saved()` is the stored table (prefsLocal). Returns the VM context: call
   ctx.spSubplatform(row), and spRulesChanged() after changing what saved() returns. */
function subplatformSandbox(columns, saved = () => []) {
  const vm = require('node:vm');
  const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');
  const launch = read('static/launch.js');
  const grab = (re, what) => {
    const m = launch.match(re);
    if (!m) throw new Error(`launch.js no longer has ${what}`);
    return m[0];
  };
  const ctx = vm.createContext({
    console,
    DATA: { sheets: { games: { columns, rows: [] }, completed: { rows: [] } } },
    ENRICH: {}, ENRICH_COMPLETE: true,
    document: { addEventListener() {} },
    gamesFacetCols: () => columns.filter((c) => c.facet),
    pickEligible: () => [], orderBy: () => () => 0, usd: String, collectionValueOf: () => null,
    chGroupCol: () => null, bucketLabel: () => null, igdbRecOf: () => ({}),
    prefsLocal: () => saved(),
  });
  vm.runInContext([
    grab(/^const BOOL_NEGATABLE = .*$/m, 'BOOL_NEGATABLE'),
    grab(/^function _rowFacetItems\(row, col\) \{[\s\S]*?\n\}$/m, '_rowFacetItems'),
    'const rowFacetItems = _rowFacetItems;',
    read('static/criteria.js'),
    read('static/subplatform.js'),
    // Top-level declarations stay in the script scope; hand the ones tests call to the context.
    'Object.assign(this, { spSubplatform, spRulesChanged, spDefaultRules, SP_STOREFRONT });',
  ].join('\n'), ctx);
  return ctx;
}
// The Games columns the Subplatform table reads, as the server describes them. Labels
// matter: "Filled in" answers with a column's label.
const SUBPLATFORM_COLUMNS = [
  ['title', 'Title', 'text', false], ['platform', 'Platform', 'text', true],
  ['releaseRegion', 'Release Region', 'text', true], ['format', 'Format', 'text', true],
  ['owned', 'Owned', 'bool', true], ['vr', 'VR', 'bool', true], ['dlc', 'DLC', 'bool', true],
  ['mameRomset', 'MAME Romset', 'text', false], ['notes', 'Notes', 'text', false],
  ['digitalPlatform', 'Digital Platform', 'text', true], ['subscription', 'Subscription', 'text', true],
  ['requiredAccessory', 'Required Accessory', 'text', false],
].map(([key, label, type, facet]) => ({ key, label, type, facet }));
module.exports = { readAppSource, coreTables, coreFetch, subplatformSandbox, SUBPLATFORM_COLUMNS };
