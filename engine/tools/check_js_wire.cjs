#!/usr/bin/env node
'use strict';

/*
 * Wire guard for src/js: compares, between two git revisions, the property names (object keys, `.member` accesses,
 * destructured keys) and the string literals of every changed file. A rename or a refactoring must not change any of
 * them except the local tables you meant to convert: the French JSON keys exchanged with build/ and the strings shown
 * to the owner are contracts (`coupee` and `soiree` were once renamed on the Python side only). Prints `str:` lines for
 * literals that appeared or disappeared and `.prop` / `key:` lines for names whose count changed.
 *
 *   node tools/check_js_wire.cjs BASE_REV HEAD_REV
 *
 * TypeScript is a development tool: set TS_PATH to a typescript folder, or have it resolvable, or in ~/Projects/ai-toolbox.
 */
const { execFileSync } = require('node:child_process');
const os = require('node:os'); const path = require('node:path');
const ts = loadTypeScript();

function loadTypeScript() {
  const candidates = [
    process.env.TS_PATH,
    'typescript',
    path.join(os.homedir(), 'Projects/ai-toolbox/node_modules/typescript'),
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

const [base, head] = process.argv.slice(2);
const files = execFileSync('git', ['diff', '--relative', '--name-only', base, head, '--', 'src/js', 'addons/*.js'], { encoding: 'utf8' }).split('\n').filter(Boolean);
function collect(rev, file) {
  let src; try { src = execFileSync('git', ['show', `${rev}:./${file}`], { encoding: 'utf8', maxBuffer: 1 << 26 }); } catch { return new Map(); }
  const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
  const m = new Map(); const add = (k) => m.set(k, (m.get(k) || 0) + 1);
  // fold "a" + "b" chains of plain string literals into one literal, so a wrapped long string compares equal
  function folded(n) {
    if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) return n.text;
    if (ts.isParenthesizedExpression(n)) return folded(n.expression);
    if (ts.isBinaryExpression(n) && n.operatorToken.kind === ts.SyntaxKind.PlusToken) {
      const l = folded(n.left), r = folded(n.right);
      return l !== null && r !== null ? l + r : null;
    }
    return null;
  }
  (function walk(n) {
    if (ts.isBinaryExpression(n) && n.operatorToken.kind === ts.SyntaxKind.PlusToken && !(ts.isBinaryExpression(n.parent) && n.parent.operatorToken.kind === ts.SyntaxKind.PlusToken)) {
      const f = folded(n);
      if (f !== null) { add('str:' + f); return; }
    }
    if (ts.isPropertyAccessExpression(n)) add('.' + n.name.text);
    else if (ts.isPropertyAssignment(n) || ts.isMethodDeclaration(n)) { if (n.name && (ts.isIdentifier(n.name) || ts.isStringLiteral(n.name))) add('key:' + n.name.text); }
    else if (ts.isShorthandPropertyAssignment(n)) add('key:' + n.name.text);
    else if (ts.isBindingElement(n) && n.propertyName) add('bind:' + n.propertyName.getText());
    else if (ts.isBindingElement(n) && ts.isObjectBindingPattern(n.parent) && ts.isIdentifier(n.name)) add('bind:' + n.name.text);
    if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) add('str:' + n.text);
    if (ts.isTemplateHead(n) || ts.isTemplateMiddle(n) || ts.isTemplateTail(n)) add('tpl:' + n.text);
    ts.forEachChild(n, walk);
  })(sf);
  return m;
}
let bad = 0;
for (const f of files) {
  const a = collect(base, f), b = collect(head, f); const diffs = [];
  for (const k of new Set([...a.keys(), ...b.keys()])) if ((a.get(k) || 0) !== (b.get(k) || 0)) diffs.push(`${k} ${a.get(k) || 0}->${b.get(k) || 0}`);
  if (diffs.length) { bad++; console.log(`== ${f} (${diffs.length})`); console.log(diffs.slice(0, 60).join('\n')); }
}
console.log(`files ${files.length}, with differences ${bad}`);
