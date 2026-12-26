#!/usr/bin/env node
'use strict';

/*
 * Shadowing guard for src/js (the files are concatenated into one script, so a rename that gives an inner variable the
 * name of an outer one breaks code silently: a real case made the body diagram throw as soon as a session listed
 * muscles). Lists the bindings that hide a binding of an enclosing scope and reports the ones that are new between two
 * git revisions.
 *
 *   node tools/check_js_shadowing.cjs BASE_REV HEAD_REV      exit 1 when a new shadowing appears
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
const list = (rev) => execFileSync('git', ['ls-tree', '-r', '--name-only', rev, 'src/js', 'addons'], { encoding: 'utf8' }).split('\n').filter((f) => f.endsWith('.js'));
function shadows(rev, file) {
  let src; try { src = execFileSync('git', ['show', `${rev}:./${file}`], { encoding: 'utf8', maxBuffer: 1 << 26 }); } catch { return new Map(); }
  const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
  const out = new Map(); const stack = [new Set()];
  const names = (b) => { const r = []; (function g(n) { if (ts.isIdentifier(n)) r.push(n.text); else if (ts.isObjectBindingPattern(n) || ts.isArrayBindingPattern(n)) n.elements.forEach((e) => { if (!ts.isOmittedExpression(e)) g(e.name); }); })(b); return r; };
  const declare = (name, n) => {
    for (let i = 0; i < stack.length - 1; i++) if (stack[i].has(name)) {
      const line = sf.getLineAndCharacterOfPosition(n.getStart()).line + 1;
      const key = name; const arr = out.get(key) || []; arr.push(line); out.set(key, arr); break;
    }
    stack[stack.length - 1].add(name);
  };
  const isScope = (n) => ts.isFunctionLike(n) || ts.isBlock(n) || ts.isForStatement(n) || ts.isForOfStatement(n) || ts.isForInStatement(n) || ts.isCatchClause(n) || ts.isSourceFile(n);
  (function walk(n) {
    const scoped = isScope(n) && !ts.isSourceFile(n);
    if (scoped) stack.push(new Set());
    if (ts.isFunctionLike(n)) n.parameters.forEach((p) => names(p.name).forEach((x) => declare(x, p)));
    if (ts.isVariableDeclaration(n)) names(n.name).forEach((x) => declare(x, n));
    if (ts.isCatchClause(n) && n.variableDeclaration) names(n.variableDeclaration.name).forEach((x) => declare(x, n));
    if (ts.isFunctionDeclaration(n) && n.name) { stack[stack.length - (scoped ? 2 : 1)].add(n.name.text); }
    ts.forEachChild(n, walk);
    if (scoped) stack.pop();
  })(sf);
  return out;
}
let total = 0;
// a file moved since the base is compared with what it was: git follows it by its content
const movedFrom = new Map(execFileSync('git', ['diff', '--relative', '-M', '--name-status', '--diff-filter=R', base, head], { encoding: 'utf8' })
  .split('\n').filter(Boolean).map((line) => line.split('\t')).map(([, from, to]) => [to, from]));
for (const f of list(head)) {
  const a = shadows(base, movedFrom.get(f) || f), b = shadows(head, f);
  for (const [name, lines] of b) {
    const before = (a.get(name) || []).length;
    if (lines.length > before) { total++; console.log(`${f}: "${name}" shadowed ${before} -> ${lines.length} (lines ${lines.join(',')})`); }
  }
}
console.log(`new shadowings: ${total}`);
process.exitCode = total ? 1 : 0;
