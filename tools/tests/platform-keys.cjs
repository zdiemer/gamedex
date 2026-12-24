/* The UI's per-platform tables are keyed by the sheet's platform name, one row each.

   One function folds platform spellings: platform_key() in src/platforms.py. Every
   platform string the browser sees is already the sheet's name (a row's `platform`
   is the cell, an ExcelPlatform value; the shelf payload's `p` goes through
   platform_key()), so these tables are looked up with the string exactly as served.
   A key that is not an ExcelPlatform value can never be hit. That is how alias rows
   ("Super Nintendo", "psx") and outright misses ("Game Gear" for the sheet's "Sega
   Game Gear") used to hide in here, so this rejects them.

   Run:  node tools/tests/platform-keys.cjs
*/
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '../..');
const read = (f) => fs.readFileSync(path.join(root, f), 'utf8');

const enumSrc = read('src/excel_game.py').split('class ExcelPlatform')[1].split('\nclass ')[0];
const SHEET = new Set([...enumSrc.matchAll(/^\s+\w+\s*=\s*"([^"]*)"/gm)].map((m) => m[1]));
assert.ok(SHEET.size > 150, `parsed only ${SHEET.size} ExcelPlatform values`);

// `const NAME = { ... };` at the top level of a file, evaluated on its own. The tables
// are plain literals apart from the odd shared style constant, which is stubbed.
function table(file, name) {
  const src = read(file);
  const start = src.indexOf(`const ${name} = {`);
  assert.ok(start >= 0, `${file} no longer declares ${name}`);
  const end = src.indexOf('\n};', start);
  const literal = src.slice(start + `const ${name} = `.length, end + 2);
  return vm.runInNewContext(`(${literal})`, new Proxy({}, { has: () => true, get: () => '' }));
}

const tables = [
  ['static/shelf.js', 'SPINE_OF'],
  ['static/components/shelf/shelf.js', 'SHELF_SHORT'],
  ['static/media.js', 'MEDIA'],
  ['static/launch.js', 'PLATFORM_STORE'],
  ['static/launch.js', 'ROMM_PLATFORM'],
  ['static/subplatform.js', 'SP_STOREFRONT'],
];
for (const [file, name] of tables) {
  const keys = Object.keys(table(file, name));
  assert.ok(keys.length > 5, `${file} ${name}: only ${keys.length} keys`);
  const stray = keys.filter((k) => !SHEET.has(k));
  assert.deepEqual(stray, [], `${file} ${name} has keys the sheet never spells`);
  console.log(`ok ${name}: ${keys.length} sheet platforms`);
}

// The spine table points at a look that exists.
const logos = Object.keys(table('static/shelf.js', 'SPINE_LOGOS'));
for (const [plat, look] of Object.entries(table('static/shelf.js', 'SPINE_OF'))) {
  assert.ok(logos.includes(look), `SPINE_OF[${plat}] -> ${look}, which SPINE_LOGOS lacks`);
}

// The cover editor's sideways platforms, and nothing folds a platform by hand.
const editor = read('static/components/shelf/shelf.js');
const sideways = editor.match(/SIDEWAYS_PLATS = new Set\((\[[^\]]*\])\)/);
assert.ok(sideways, 'SIDEWAYS_PLATS not found');
for (const p of JSON.parse(sideways[1])) assert.ok(SHEET.has(p), `SIDEWAYS_PLATS: ${p}`);
for (const f of ['static/shelf.js', 'static/media.js', 'static/launch.js',
  'static/components/shelf/shelf.js']) {
  assert.ok(!/\(platform \|\| ""\)\.trim\(\)|\(p \|\| ""\)\.trim\(\)\.toLowerCase\(\)/.test(read(f)),
    `${f} folds a platform spelling again; that is src/platforms.py's job`);
}
console.log('ok platform tables are keyed by the sheet\'s names');
