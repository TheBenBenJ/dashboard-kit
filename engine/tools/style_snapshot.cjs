#!/usr/bin/env node
'use strict';

/*
 * Computed-style snapshot of every screen of the Dashboard, to prove that a CSS change (a cleanup, a move, a merge)
 * changed nothing visible: the DOM snapshot of tools/refactor_snapshot.cjs cannot see a lost rule, this one can.
 * For every visible element of every section, in light 1,440 px, dark 1,440 px and light 390 px, it records a set of
 * layout and paint properties as the browser computes them.
 *
 *   python3 tools/demo_server.py &                      a read-only copy of the page on demo data, port 8801
 *   node tools/style_snapshot.cjs before.json
 *   (change the CSS, restart the demo server)
 *   node tools/style_snapshot.cjs after.json
 *   node tools/style_snapshot.cjs --diff before.json after.json     lists what moved; exit 1 when something did
 *
 * Animations and transitions are switched off. Run it twice on the same code to check that the screens are stable
 * (demo data, no live source). Parallel agents: SNAPSHOT_PORT=<port> with `python3 tools/demo_server.py <port>`.
 * Needs Playwright (PLAYWRIGHT_PATH, or resolvable, or the Homebrew global install).
 */

const fs = require('node:fs');

const PORT = Number(process.env.SNAPSHOT_PORT || 8801);
const MAX_DIFFS_SHOWN = 12;
const SETTLE_MS = 1200;
const MODES = [
  { label: 'light 1440', width: 1440, height: 1000, scheme: 'light' },
  { label: 'dark 1440', width: 1440, height: 1000, scheme: 'dark' },
  { label: 'light 390', width: 390, height: 844, scheme: 'light' },
];
const PROPS = [
  'display', 'position', 'width', 'height', 'marginTop', 'marginRight', 'marginBottom', 'marginLeft',
  'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'fontSize', 'fontWeight', 'lineHeight',
  'letterSpacing', 'color', 'backgroundColor', 'backgroundImage', 'borderTopWidth', 'borderRightWidth',
  'borderBottomWidth', 'borderLeftWidth', 'borderTopColor', 'borderTopLeftRadius', 'boxShadow',
  'gridTemplateColumns', 'flexDirection', 'flexWrap', 'justifyContent', 'alignItems', 'columnGap', 'rowGap',
  'textAlign', 'textTransform', 'whiteSpace', 'visibility', 'opacity', 'overflowX', 'overflowY', 'zIndex',
  'textDecorationLine', 'fill', 'stroke',
];

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_PATH, 'playwright', '/opt/homebrew/lib/node_modules/playwright'];
  for (const candidate of candidates.filter(Boolean)) {
    try {
      return require(candidate);
    } catch {
      // try the next place
    }
  }
  throw new Error('Playwright not found: set PLAYWRIGHT_PATH');
}

/* Runs in the page: one line per visible element of the screen, its path and its computed properties. */
function collectStyles(props) {
  const lines = [];
  const root = document.querySelector('.page');
  /* relative times and clock times change between two runs: give them a fixed text before measuring */
  const relative = /(?:à l.instant|il y a [^\n]+|aujourd.hui[^\n]*|\bhier\b[^\n]*|mis à jour[^\n]*)/gi;
  const clock = /\d{1,2}(?: | )h(?:(?: | )\d{2})?(?![a-z])/g;
  const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const node = texts.currentNode;
    const fixed = node.nodeValue.replace(relative, 'T').replace(clock, 'HH');
    if (fixed !== node.nodeValue) node.nodeValue = fixed;
  }
  const pathOf = (node) => {
    const parts = [];
    for (let p = node; p && p !== root.parentElement; p = p.parentElement) {
      const index = p.parentElement ? [...p.parentElement.children].indexOf(p) : 0;
      parts.unshift(p.tagName.toLowerCase() + (p.classList.length ? '.' + [...p.classList].sort().join('.') : '') + ':' + index);
    }
    return parts.join('>');
  };
  for (const node of [root, ...root.querySelectorAll('*')]) {
    if (!node.getClientRects().length) continue;
    const style = getComputedStyle(node);
    lines.push(pathOf(node) + '\t' + props.map((prop) => style[prop]).join('|'));
  }
  return lines;
}

async function snapshot(out) {
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch();
  const result = { errors: [] };
  for (const mode of MODES) {
    const context = await browser.newContext({
      viewport: { width: mode.width, height: mode.height },
      colorScheme: mode.scheme,
      reducedMotion: 'reduce',
    });
    await context.addInitScript((scheme) => {
      try {
        localStorage.setItem('perso:mode', scheme);
      } catch {
        // private mode: the colour scheme still applies
      }
      document.addEventListener('DOMContentLoaded', () => {
        const style = document.createElement('style');
        style.textContent = '*,*::before,*::after{animation:none!important;transition:none!important}';
        document.head.appendChild(style);
      });
    }, mode.scheme);
    const page = await context.newPage();
    page.on('pageerror', (error) => result.errors.push(`${mode.label}: ${String(error).slice(0, 160)}`));
    await page.goto(`http://127.0.0.1:${PORT}/?v=${Date.now()}`);
    await page.waitForSelector('.page', { timeout: 15000 });
    const ids = await page.evaluate(() =>
      [...document.querySelectorAll('#scene .diapo')].map((d) => d.dataset.rub || 'accueil')
    );
    for (const [index, id] of ids.entries()) {
      await page.evaluate((i) => document.querySelectorAll('#onglets .onglet')[i].click(), index);
      await page.waitForTimeout(SETTLE_MS);
      result[`${mode.label}:${id}`] = await page.evaluate(collectStyles, PROPS);
    }
    await context.close();
  }
  await browser.close();
  fs.writeFileSync(out, JSON.stringify(result));
  const screens = Object.keys(result).filter((key) => key !== 'errors');
  console.log(`${screens.length} screens, errors: ${result.errors.length}`);
}

function diff(beforePath, afterPath) {
  const before = JSON.parse(fs.readFileSync(beforePath, 'utf8'));
  const after = JSON.parse(fs.readFileSync(afterPath, 'utf8'));
  let moved = 0;
  for (const screen of Object.keys(before).filter((key) => key !== 'errors')) {
    const left = new Map((before[screen] || []).map((line) => line.split('\t')));
    const right = new Map((after[screen] || []).map((line) => line.split('\t')));
    const changes = [];
    for (const [path, values] of left) {
      if (!right.has(path)) changes.push(`gone  ${path}`);
      else if (right.get(path) !== values) {
        const a = values.split('|');
        const b = right.get(path).split('|');
        const detail = PROPS.map((prop, i) => (a[i] !== b[i] ? `${prop}: ${a[i]} -> ${b[i]}` : null)).filter(Boolean);
        changes.push(`moved ${path}\n        ${detail.join('\n        ')}`);
      }
    }
    for (const path of right.keys()) if (!left.has(path)) changes.push(`new   ${path}`);
    if (!changes.length) continue;
    moved += changes.length;
    console.log(`${screen}: ${changes.length} element(s)`);
    changes.slice(0, MAX_DIFFS_SHOWN).forEach((change) => console.log('    ' + change.slice(0, 400)));
  }
  console.log(moved ? `${moved} element(s) differ` : 'identical computed styles');
  return moved ? 1 : 0;
}

if (process.argv[2] === '--diff') {
  process.exit(diff(process.argv[3], process.argv[4]));
} else {
  snapshot(process.argv[2]).catch((error) => {
    console.error('FAIL', error.message);
    process.exit(1);
  });
}
