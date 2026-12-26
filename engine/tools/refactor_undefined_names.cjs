#!/usr/bin/env node
'use strict';

/*
 * Lists the names that the Dashboard's JavaScript uses without defining them (TypeScript's "Cannot find name") over the
 * whole bundle, in the order build/assemble.py concatenates it. A DOM snapshot only proves what the demo data displays; this
 * catches the reference to a deleted or renamed global in a screen the demo never shows
 * (docs/refactor-js-plan.md, "Règle d'or").
 *
 *   node tools/refactor_undefined_names.cjs                 print the undefined names
 *   node tools/refactor_undefined_names.cjs --save FILE     write them to FILE (take it before a refactoring)
 *   node tools/refactor_undefined_names.cjs --against FILE  exit 1 if a name is undefined now and was not in FILE
 *
 * Some names are legitimately defined outside the bundle (the page template defines PUBLIE, for example): that is why
 * the check compares with a list taken before the change instead of expecting an empty one.
 * TypeScript is a development tool: set TS_PATH to a typescript folder, or have it resolvable, or in ~/Projects/ai-toolbox (or ~/ai-toolbox).
 */

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const SUBDIRS = ['core', 'blocks'];
const CANNOT_FIND_NAME = 2304;

function loadTypeScript() {
  const candidates = [process.env.TS_PATH, 'typescript', path.join(os.homedir(), 'Projects/ai-toolbox/node_modules/typescript'),
    path.join(os.homedir(), 'ai-toolbox/node_modules/typescript'),
  ];
  for (const candidate of candidates.filter(Boolean)) {
    try {
      return require(candidate);
    } catch {
      // try the next place
    }
  }
  throw new Error('TypeScript not found: set TS_PATH to a typescript folder');
}

// The documentation-only file (core/00-types.js, left out of the shipped page) is part of the check: its typedefs give
// the JSDoc type names of the other files something to resolve to.
// The scripts of the added modules (addons/<name>/js): `--without-addons` leaves them out, as a page without module.
function addonFiles() {
  const addons = path.join(ROOT, 'addons');
  return fs.readdirSync(addons).map((name) => path.join(addons, name, 'js')).filter((folder) => fs.existsSync(folder))
    .flatMap((folder) => fs.readdirSync(folder).filter((name) => name.endsWith('.js')).sort().map((name) => path.join(folder, name)));
}

function bundleText() {
  const chunks = [];
  for (const sub of SUBDIRS) {
    const folder = path.join(ROOT, 'src', 'js', sub);
    for (const name of fs.readdirSync(folder).sort()) {
      if (name.endsWith('.js')) {
        chunks.push(fs.readFileSync(path.join(folder, name), 'utf8'));
      }
    }
  }
  if (!process.argv.includes('--without-addons')) {
    chunks.push(...addonFiles().map((file) => fs.readFileSync(file, 'utf8')));
  }
  return chunks.join('\n\n');
}

function undefinedNames(ts) {
  const file = path.join(os.tmpdir(), 'dashboard-bundle-check.js');
  fs.writeFileSync(file, bundleText());
  const options = { allowJs: true, checkJs: true, noEmit: true, target: ts.ScriptTarget.ES2022, lib: ['lib.dom.d.ts', 'lib.es2022.d.ts'] };
  const program = ts.createProgram([file], options);
  const names = new Set();
  for (const diagnostic of ts.getPreEmitDiagnostics(program)) {
    if (diagnostic.code !== CANNOT_FIND_NAME) continue;
    const match = /Cannot find name '([^']+)'/.exec(ts.flattenDiagnosticMessageText(diagnostic.messageText, '\n'));
    if (match) names.add(match[1]);
  }
  return [...names].sort();
}

function main() {
  const names = undefinedNames(loadTypeScript());
  const args = process.argv.slice(2);
  const option = (flag) => (args.includes(flag) ? args[args.indexOf(flag) + 1] : null);
  const saveTo = option('--save');
  const against = option('--against');
  if (saveTo) fs.writeFileSync(saveTo, JSON.stringify(names, null, 1));
  if (against) {
    const known = new Set(JSON.parse(fs.readFileSync(against, 'utf8')));
    const added = names.filter((name) => !known.has(name));
    process.stdout.write(`undefined names: ${names.length} now, ${known.size} before, ${added.length} new\n`);
    if (added.length) process.stdout.write(`NEW: ${added.join(', ')}\n`);
    process.exit(added.length ? 1 : 0);
  }
  process.stdout.write(`${names.length} undefined names: ${names.join(', ')}\n`);
}

main();
