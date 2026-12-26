#!/usr/bin/env node
'use strict';

/*
 * DOM snapshot of every screen of the Dashboard at 1440 and 390 px, to prove that a readability refactoring changed
 * nothing visible: take one before, one after, and compare them (docs/refactor-js-plan.md, "Règle d'or").
 *
 *   python3 tools/demo_server.py &                       a read-only copy of the page on demo data, port 8801
 *   node tools/refactor_snapshot.cjs before.json
 *   (refactor, then restart the demo server)
 *   node tools/refactor_snapshot.cjs after.json && cmp before.json after.json
 *
 * Parallel agents: give each one its own port, `python3 tools/demo_server.py 8811 &` then
 * `SNAPSHOT_PORT=8811 node tools/refactor_snapshot.cjs before.json`; otherwise one agent can photograph another's code.
 *
 * Clock times, ids made of a timestamp and "x minutes ago" texts are normalised so that two runs of the same code are
 * byte-identical: run it twice on the same code to check. Needs Playwright (PLAYWRIGHT_PATH, or resolvable, or the
 * Homebrew global install).
 */

const fs = require('node:fs');

const PORT = Number(process.env.SNAPSHOT_PORT || 8801);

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

const { chromium } = loadPlaywright();
const out = process.argv[2];
const IDS = ['accueil', 'pacing', 'forme', 'budget', 'systeme', 'routines', 'workflows', 'activite', 'tickets', 'notifications'];
const normalize = (h) =>
  h
    .replace(/rk-[a-z]-t\d+|rk-f-t\d+/g, 'rk-ID')
    .replace(/\d{1,2}(?:&nbsp;| )h(?:(?:&nbsp;| )\d{2})?(?![a-z])/g, 'HH')
    .replace(/(?:à l.instant|il y a [^<"]+|aujourd.hui[^<"]*|hier[^<"]*|mis à jour[^<"]*)/gi, 'T')
    .replace(/\b\d{10,13}\b/g, 'EPOCH')
    // the live indicator appears once a background poll has answered: timing, not content
    .replace(/ · suivi en direct/g, '')
    .replace(/style="[^"]*animation[^"]*"/g, '');
(async () => {
  const browser = await chromium.launch();
  const result = { errors: [] };
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    const page = await browser.newPage({ viewport: { width, height } });
    page.on('pageerror', (e) => result.errors.push(`${width}: ${String(e).slice(0, 160)}`));
    // the demo server answers /batteries from the Mac's real devices (pmset, Bluetooth): a phone that drops to
    // 20 % between two runs adds an alert pill, so the snapshot gets a fixed, empty reading
    await page.route(/\/batteries(\?.*)?$/, (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: '{"appareils": []}' })
    );
    for (const id of IDS) {
      await page.goto(`http://127.0.0.1:${PORT}/?v=${Date.now()}${id === 'accueil' ? '' : '#' + id}`);
      await page.waitForSelector('.page', { timeout: 15000 });
      await page.waitForTimeout(900);
      const html = await page.evaluate(() => document.querySelector('.page').outerHTML);
      result[`${width}:${id}`] = normalize(html);
    }
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(out, JSON.stringify(result));
  console.log(Object.entries(result).filter(([k]) => k !== 'errors').map(([k, v]) => `${k}=${v.length}`).join(' '), 'errors:', result.errors.length);
})().catch((e) => { console.error('FAIL', e.message); process.exit(1); });
