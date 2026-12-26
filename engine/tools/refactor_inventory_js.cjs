#!/usr/bin/env node
'use strict';

/*
 * Measures the readability debt of the Dashboard's JavaScript (src/js) so that each refactoring batch is checked against
 * numbers, and writes docs/refactor-js-inventory.md (docs/refactor-js-plan.md, "Déroulé" 1).
 *
 *   node tools/refactor_inventory_js.cjs            rewrite the inventory
 *   node tools/refactor_inventory_js.cjs --stdout   print it instead
 *
 * Needs the TypeScript compiler API as a development tool (never shipped): set TS_PATH to a `typescript` folder, or have
 * `typescript` resolvable from here, or in ~/Projects/ai-toolbox/node_modules (or ~/ai-toolbox). The figures are approximate: they rank the work.
 */

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const SOURCE = path.join(ROOT, 'src', 'js');
const ADDONS = path.join(ROOT, 'addons');
const OUTPUT = path.join(ROOT, 'docs', 'refactor-js-inventory.md');
const MAX_FUNCTION_LINES = 60;
const MAX_NESTED_FUNCTION_LINES = 20;
const MAX_LINE = 100;
const WIDE_LINE = 140;
const MAX_POSITIONAL_PARAMS = 3;
const HARMLESS_NUMBERS = new Set([0, 1, 2, -1]);
const FRENCH_TOKENS = new Set(
  `lignes ligne jours jour titre carte cartes cadre bandeau blocs bloc semaine seances seance sante courbe libre pris cases case
   nom noms fichier fichiers etat lire ecrire valeur valeurs liste tableau barre anneau onglet fiche lecture sortie apercu voile
   pied tete peindre dessiner choix cible vers sur sous avec sans pour attente prochain pret prets charger envoyer ouvrir fermer
   modifier poste priorite relancer relire repondre dire dit qui mis mot mots texte touche trier plateau puce cite separation
   cellules enligne emphase debut fin haut bas bloque bouge montre montres clore parti doigt chezSoi pj pjs rep corps court
   brut lien genre locaux faits annule place`.split(/\s+/)
);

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

const ts = loadTypeScript();

function jsFiles(folder) {
  return fs
    .readdirSync(folder, { withFileTypes: true })
    .flatMap((entry) => {
      const full = path.join(folder, entry.name);
      return entry.isDirectory() ? jsFiles(full) : entry.name.endsWith('.js') ? [full] : [];
    })
    .sort();
}

const hasAccent = (text) => /[àâäçéèêëîïôöùûüÿœ]/i.test(text);
const frenchWords = (name) =>
  name
    .replace(/([a-z])([A-Z])/g, '$1_$2')
    .toLowerCase()
    .split(/[_\d]+/)
    .filter((word) => FRENCH_TOKENS.has(word));

function isFunctionNode(node) {
  return (
    ts.isFunctionDeclaration(node) ||
    ts.isFunctionExpression(node) ||
    ts.isArrowFunction(node) ||
    ts.isMethodDeclaration(node)
  );
}

function functionName(node, sf) {
  if (node.name) return node.name.getText(sf);
  const parent = node.parent;
  if (ts.isVariableDeclaration(parent) || ts.isPropertyAssignment(parent))
    return parent.name.getText(sf);
  return '(anonymous)';
}

function measureFile(file) {
  const text = fs.readFileSync(file, 'utf8');
  const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
  const lineOf = (pos) => sf.getLineAndCharacterOfPosition(pos).line + 1;
  const stats = {
    file: path.relative(ROOT, file),
    lines: text.split('\n').length,
    longFunctions: [],
    longNested: [],
    manyParams: [],
    frenchNames: new Set(),
    positional: 0,
    magic: 0,
    letNeverReassigned: 0,
    oneLetter: 0,
    wide: 0,
    long: 0,
    accentedComments: 0,
    functionsWithoutJsdoc: 0,
    topLevelFunctions: 0,
  };
  const lines = text.split('\n');
  for (const line of lines) {
    if (line.length > MAX_LINE) stats.long++;
    if (line.length > WIDE_LINE) stats.wide++;
    if (/^\s*(\/\/|\/\*|\*)/.test(line) && hasAccent(line)) stats.accentedComments++;
  }
  const assigned = new Set();
  const lets = [];
  (function visit(node, depth) {
    if (isFunctionNode(node) && node.body) {
      const length = lineOf(node.getEnd()) - lineOf(node.getStart(sf)) + 1;
      const name = functionName(node, sf);
      if (length > MAX_FUNCTION_LINES) stats.longFunctions.push([name, length]);
      else if (depth > 0 && length > MAX_NESTED_FUNCTION_LINES)
        stats.longNested.push([name, length]);
      if (node.parameters.length > MAX_POSITIONAL_PARAMS)
        stats.manyParams.push([name, node.parameters.length]);
      if (ts.isFunctionDeclaration(node) && depth === 0) {
        stats.topLevelFunctions++;
        if (!(ts.getJSDocTags(node).length || ts.getJSDocCommentsAndTags(node).length))
          stats.functionsWithoutJsdoc++;
      }
      depth += 1;
    }
    if (
      (ts.isVariableDeclaration(node) || ts.isFunctionDeclaration(node) || ts.isParameter(node)) &&
      node.name
    ) {
      if (ts.isIdentifier(node.name)) {
        const name = node.name.text;
        frenchWords(name).length && stats.frenchNames.add(name);
        if (name.length === 1 && !/^[ijkn_]$/.test(name)) stats.oneLetter++;
      }
    }
    if (ts.isVariableDeclarationList(node) && node.flags & ts.NodeFlags.Let) {
      for (const d of node.declarations) if (ts.isIdentifier(d.name)) lets.push(d.name.text);
    }
    if (
      ts.isBinaryExpression(node) &&
      node.operatorToken.kind >= ts.SyntaxKind.FirstAssignment &&
      node.operatorToken.kind <= ts.SyntaxKind.LastAssignment
    ) {
      if (ts.isIdentifier(node.left)) assigned.add(node.left.text);
    }
    if (
      (ts.isPrefixUnaryExpression(node) || ts.isPostfixUnaryExpression(node)) &&
      ts.isIdentifier(node.operand)
    )
      assigned.add(node.operand.text);
    if (
      ts.isElementAccessExpression(node) &&
      ts.isNumericLiteral(node.argumentExpression) &&
      Number(node.argumentExpression.text) <= 4
    )
      stats.positional++;
    if (ts.isNumericLiteral(node) && !HARMLESS_NUMBERS.has(Number(node.text))) {
      const declaration = ts.findAncestor(node, ts.isVariableDeclaration);
      const named =
        declaration &&
        ts.isIdentifier(declaration.name) &&
        /^[A-Z][A-Z0-9_]+$/.test(declaration.name.text);
      if (!named) stats.magic++;
    }
    ts.forEachChild(node, (child) => visit(child, depth));
  })(sf, 0);
  stats.letNeverReassigned = lets.filter((name) => !assigned.has(name)).length;
  return stats;
}

function table(headers, rows, aligns = '') {
  const separator = headers.map((_, i) =>
    (aligns[i] ?? (i === 0 ? 'l' : 'r')) === 'l' ? '---' : '---:'
  );
  return [
    `| ${headers.join(' | ')} |`,
    `|${separator.join('|')}|`,
    ...rows.map((r) => `| ${r.join(' | ')} |`),
  ];
}

function render(all) {
  const sum = (key) =>
    all.reduce(
      (n, s) => n + (typeof s[key] === 'number' ? s[key] : (s[key].length ?? s[key].size)),
      0
    );
  const out = [
    '# JavaScript readability inventory',
    '',
    'Generated by `node tools/refactor_inventory_js.cjs` (docs/refactor-js-plan.md, "Déroulé" 1). Approximate figures that rank the',
    'work; rerun after every batch and commit the result. Do not edit by hand.',
    '',
    '## Totals',
    '',
    ...table(
      ['Measure', 'Count'],
      [
        ['files', all.length],
        ['lines', sum('lines')],
        [`functions over ${MAX_FUNCTION_LINES} lines`, sum('longFunctions')],
        [`nested functions over ${MAX_NESTED_FUNCTION_LINES} lines`, sum('longNested')],
        [`functions with more than ${MAX_POSITIONAL_PARAMS} parameters`, sum('manyParams')],
        ['top-level functions without JSDoc', sum('functionsWithoutJsdoc')],
        ['declared names that look French', sum('frenchNames')],
        ['comment lines with accents', sum('accentedComments')],
        [`lines over ${MAX_LINE} characters`, sum('long')],
        [`lines over ${WIDE_LINE} characters`, sum('wide')],
        ['`x[0]` … `x[4]` positional accesses', sum('positional')],
        ['numbers outside an UPPER_CASE constant', sum('magic')],
        ['`let` never reassigned', sum('letNeverReassigned')],
        ['one-letter names (outside i, j, k, n)', sum('oneLetter')],
      ]
    ),
    '',
    `## Functions over ${MAX_FUNCTION_LINES} lines (longest first)`,
    '',
    ...table(
      ['Lines', 'Function', 'File'],
      all
        .flatMap((s) => s.longFunctions.map(([name, n]) => [n, `\`${name}\``, `\`${s.file}\``]))
        .sort((a, b) => b[0] - a[0])
        .slice(0, 40),
      'rll'
    ),
    '',
    '## Functions with more than 3 positional parameters',
    '',
    ...table(
      ['Parameters', 'Function', 'File'],
      all
        .flatMap((s) => s.manyParams.map(([name, n]) => [n, `\`${name}\``, `\`${s.file}\``]))
        .sort((a, b) => b[0] - a[0])
        .slice(0, 40),
      'rll'
    ),
    '',
    '## Files by debt (top 30)',
    '',
    ...table(
      [
        'File',
        'Lines',
        'Long fn',
        'Long lines',
        'x[0..4]',
        'Magic nb',
        'FR names',
        'FR comments',
        'let',
        'No JSDoc',
      ],
      [...all]
        .sort(
          (a, b) =>
            b.longFunctions.length * 5 +
            b.long +
            b.positional -
            (a.longFunctions.length * 5 + a.long + a.positional)
        )
        .slice(0, 30)
        .map((s) => [
          `\`${s.file}\``,
          s.lines,
          s.longFunctions.length,
          s.long,
          s.positional,
          s.magic,
          s.frenchNames.size,
          s.accentedComments,
          s.letNeverReassigned,
          s.functionsWithoutJsdoc,
        ])
    ),
    '',
    '## How the figures are made',
    '',
    '- Everything comes from the TypeScript syntax tree of every `src/js/**/*.js` file (arrow functions, methods and callbacks count as functions).',
    '- A name is "French" when one of its words (split on `_` and camelCase) is in the stem list of the tool: a lower bound; extend the list',
    '  with the vocabulary of `docs/decisions.md`.',
    '- A `let` is "never reassigned" when its name is never an assignment or `++` target anywhere in the file: an upper bound.',
    '- Numbers inside an UPPER_CASE declaration are the named constants we want and are not counted; 0, 1, 2 and -1 are ignored.',
    '',
  ];
  return out.join('\n');
}

const result = render([...jsFiles(SOURCE), ...jsFiles(ADDONS)].map(measureFile));
if (process.argv.includes('--stdout')) process.stdout.write(result);
else {
  fs.writeFileSync(OUTPUT, result);
  process.stdout.write(`wrote ${path.relative(ROOT, OUTPUT)}\n`);
}
