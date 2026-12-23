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
module.exports = { readAppSource, coreTables };
