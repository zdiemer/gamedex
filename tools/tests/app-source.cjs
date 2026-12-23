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
module.exports = { readAppSource, coreTables, coreFetch };
