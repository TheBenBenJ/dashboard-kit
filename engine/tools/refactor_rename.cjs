#!/usr/bin/env node
'use strict';

/*
 * Scope-aware rename of JavaScript identifiers with the TypeScript language service (never a text replacement):
 * docs/refactor-js-plan.md, "Règle d'or". Run it on ONE file, check the result, then compare the rendered screens
 * (tools/refactor_snapshot.cjs).
 *
 *   node tools/refactor_rename.cjs FILE MAP.json [dry]
 *
 * MAP.json is {"vars": {"old": "new", "old@LINE": "new"}, "props": {"old": "new"}}:
 * - "vars" renames a declaration and all its references, by name, or only the declaration at that line ("name@line")
 *   when one name means several things in the file;
 * - "props" renames property names (".x" and "{ x: ... }") file-wide, for state objects that never leave the file.
 * It stops on a clash with an existing name and reports the names it did not find; "dry" only counts the edits.
 * TypeScript is a development tool: set TS_PATH to a typescript folder, or have it resolvable, or in ~/Projects/ai-toolbox (or ~/ai-toolbox).
 */

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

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

const ts = loadTypeScript();

const file = process.argv[2];
const map = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const dry = process.argv[4] === 'dry';
const text = fs.readFileSync(file, 'utf8');
const host = {
  getScriptFileNames: () => [file], getScriptVersion: () => '1', getScriptSnapshot: (f) => f === file ? ts.ScriptSnapshot.fromString(text) : undefined,
  getCurrentDirectory: () => process.cwd(), getCompilationSettings: () => ({ allowJs: true, checkJs: false, target: ts.ScriptTarget.Latest }),
  getDefaultLibFileName: (o) => ts.getDefaultLibFilePath(o), fileExists: ts.sys.fileExists, readFile: ts.sys.readFile,
};
const ls = ts.createLanguageService(host, ts.createDocumentRegistry());
const sf = ls.getProgram().getSourceFile(file);
const lineOf = (pos) => sf.getLineAndCharacterOfPosition(pos).line + 1;
const decls = [], props = [], declared = new Set(), free = new Set();
(function visit(n) {
  let id = null;
  if (ts.isVariableDeclaration(n) && ts.isIdentifier(n.name)) id = n.name;
  else if (ts.isFunctionDeclaration(n) && n.name) id = n.name;
  else if (ts.isParameter(n) && ts.isIdentifier(n.name)) id = n.name;
  else if (ts.isBindingElement(n) && ts.isIdentifier(n.name)) id = n.name;
  if (id) { decls.push({ name: id.text, pos: id.getStart(sf), line: lineOf(id.getStart(sf)) }); declared.add(id.text); }
  if (ts.isPropertyAccessExpression(n)) props.push({ name: n.name.text, start: n.name.getStart(sf), end: n.name.getEnd(), line: lineOf(n.name.getStart(sf)), kind: 'access' });
  else if (ts.isPropertyAssignment(n) && ts.isIdentifier(n.name)) props.push({ name: n.name.text, start: n.name.getStart(sf), end: n.name.getEnd(), line: lineOf(n.name.getStart(sf)), kind: 'key' });
  else if (ts.isShorthandPropertyAssignment(n)) props.push({ name: n.name.text, start: n.name.getStart(sf), end: n.name.getEnd(), line: lineOf(n.name.getStart(sf)), kind: 'shorthand' });
  else if (ts.isIdentifier(n)) {
    const p = n.parent;
    const isPropName = (ts.isPropertyAccessExpression(p) && p.name === n) || (ts.isPropertyAssignment(p) && p.name === n);
    if (!isPropName) free.add(n.text);
  }
  ts.forEachChild(n, visit);
})(sf);
const edits = new Map(); // start -> {start,end,text}
const log = [];
const newNames = new Set();
for (const d of decls) {
  const to = Object.hasOwn(map.vars, d.name + '@' + d.line) ? map.vars[d.name + '@' + d.line] : Object.hasOwn(map.vars, d.name) ? map.vars[d.name] : null;
  if (!to) continue;
  newNames.add(to);
  const locs = ls.findRenameLocations(file, d.pos, false, false, { providePrefixAndSuffixTextForRename: true }) || [];
  for (const l of locs) {
    const start = l.textSpan.start, end = start + l.textSpan.length;
    const rep = (l.prefixText || '') + to + (l.suffixText || '');
    const prev = edits.get(start);
    if (prev && prev.text !== rep) throw new Error('conflict at ' + start + ' ' + prev.text + ' vs ' + rep);
    edits.set(start, { start, end, text: rep });
  }
  log.push(`${d.name}@${d.line} -> ${to} (${locs.length})`);
}
for (const p of props) {
  const to = Object.hasOwn(map.props, p.name + '@' + p.line) ? map.props[p.name + '@' + p.line] : Object.hasOwn(map.props, p.name) ? map.props[p.name] : null;
  if (!to) continue;
  if (p.kind === 'shorthand') throw new Error('shorthand property ' + p.name + ' line ' + p.line);
  newNames.add(to);
  edits.set(p.start, { start: p.start, end: p.end, text: to });
}
// collisions: a new name must not already be a declared or free identifier of the file (unless it is itself being renamed away)
const renamedAway = new Set([...Object.keys(map.vars).map((k) => k.split('@')[0])]);
const clashes = [...newNames].filter((n) => (declared.has(n) || free.has(n)) && !renamedAway.has(n));
if (clashes.length) { console.log('CLASH', clashes.join(' ')); process.exit(2); }
// unknown old names that were not found at all
const seen = new Set(decls.map((d) => d.name));
const missing = Object.keys(map.vars).filter((k) => !decls.some((d) => d.name + '@' + d.line === k || d.name === k));
if (missing.length) console.log('NOT FOUND', missing.join(' '));
const sorted = [...edits.values()].sort((a, b) => b.start - a.start);
let out = text;
for (const e of sorted) out = out.slice(0, e.start) + e.text + out.slice(e.end);
console.log(log.join('\n'));
console.log('edits:', sorted.length);
if (!dry) fs.writeFileSync(file, out);
