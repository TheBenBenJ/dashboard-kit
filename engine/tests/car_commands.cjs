/* Exercise the real car states, command tiles and reconnection with a small offline DOM and fake timers. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag, className = '', text = '') {
    this.tag = tag;
    this.className = className || '';
    this.textContent = text || '';
    this.children = [];
    this.dataset = {};
    this.style = { setProperty() {} };
    const names = () => this.className.split(' ').filter(Boolean);
    this.classList = {
      toggle: (name, on) => {
        this.className = [...names().filter((other) => other !== name), ...(on ? [name] : [])].join(' ');
      },
      contains: (name) => names().includes(name),
    };
  }
  setAttribute(name, value) { this[name] = value; }
  appendChild(child) {
    if (child.parent) child.parent.children.splice(child.parent.children.indexOf(child), 1);
    child.parent = this;
    this.children.push(child);
    return child;
  }
  remove() {
    this.parent.children.splice(this.parent.children.indexOf(this), 1);
    this.parent = null;
  }
  insertBefore(child, reference) {
    child.parent = this;
    this.children.splice(this.children.indexOf(reference), 0, child);
  }
  get firstChild() { return this.children[0] || null; }
  querySelector(selector) {
    const name = selector.slice(1);
    for (const child of this.children) {
      if (child.className.split(' ').includes(name)) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
    return null;
  }
}
const media = { matches: true, addEventListener() {} };
const context = {
  window: { matchMedia: () => media },
  document: { querySelectorAll: () => [] },
  el: (tag, cls, text) => new Element(tag, cls, text),
  rkStatusBadge: (text) => new Element('span', '', text),
  rkPaintBackdrop() {},
  rkRenderBrandIcon: (name) => name,
  createIcon: () => new Element('svg'),
  location: { hostname: 'serveur.local' },
  navigator: {},
  rkListRow: ({ title, trailing }) => {
    const row = new Element('div', 'rk-li', title);
    row.appendChild(trailing);
    return row;
  },
  rkButton: (text, options) => {
    const button = new Element(options.href ? 'a' : 'button', 'rk-btn', text);
    button.href = options.href;
    button.onclick = options.onClick;
    return button;
  },
  cloudLoginKnows: () => false,
  rkOpenSheetModal: (options) => {
    context.sheet = new Element('div', 'rk-fiche-corps');
    context.sheet.classList.add = () => {};
    options.fill(context.sheet);
    context.footer = options.footer;
  },
  rkMinutes: (minutes) => Math.floor(minutes / 60) + ' h ' + (minutes % 60),
  setTimeout: (run, delay) => {
    context.timers.push({ run, delay, id: ++context.lastTimer });
    return context.lastTimer;
  },
  clearTimeout: (id) => {
    context.timers = context.timers.filter((timer) => timer.id !== id);
  },
  timers: [],
  lastTimer: 0,
  posts: [],
  fetch: (url, options) => {
    context.posts.push(JSON.parse(options.body));
    return Promise.resolve({ json: () => Promise.resolve(context.answer) });
  },
  console,
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('src/js/core/00a-owner.js', 'utf8'), context);
const read = (name) => fs.readFileSync('src/js/blocks/' + name, 'utf8');
const home = read('05-home-control.js');
const functionOf = (name) => {
  const start = home.indexOf('function ' + name + '(');
  return home.slice(start, home.indexOf('\n}\n', start) + 3);
};
const exported = 'carBuildStateBadges, carCredentialsRow, carBuildCommandTiles, openCarDelayedChargeModal';
vm.runInContext(
  [
    read('04-car.js'),
    read('04b-car-remote.js'),
    read('10c-reconnect.js'),
    functionOf('homeBuildTile'),
    functionOf('homeLaunchButton'),
    'this.car = { ' + exported + ' };',
  ].join('\n'),
  context
);
const { car } = context;
const flat = (node) => node.children.flatMap((child) => [child, ...flat(child)]);
const settle = () => new Promise((resolve) => setImmediate(resolve));
/** Runs the fake timers waiting for that delay. */
const elapse = (delay) => {
  const due = context.timers.filter((timer) => timer.delay === delay);
  context.timers = context.timers.filter((timer) => timer.delay !== delay);
  due.forEach((timer) => timer.run());
};
const CONFIRM_MS = 4000;
const RESET_MS = 2500;

function drawTiles(state) {
  const line = new Element('p');
  const tiles = car.carBuildCommandTiles({ line, refresh: { timer: null } }, state).children;
  const list = tiles.map((tile) => {
    const nodes = flat(tile);
    return {
      title: nodes.find((node) => node.tag === 'b').textContent,
      text: () => nodes.find((node) => node.tag === 'small').textContent,
      on: () => tile.classList.contains('on'),
      button: nodes.find((node) => node.tag === 'button'),
    };
  });
  return { line, list, named: (title) => list.find((tile) => tile.title === title) };
}

function checkStates() {
  const texts = (alerts, state, connected) =>
    car.carBuildStateBadges({ alertes: alerts }, state, connected).children.map((x) => x.textContent);
  assert.deepEqual(texts([], { charge: 'Disconnected' }, true), []);
  assert.deepEqual(texts([{ active: true }], { charge: 'InProgress' }, true), [
    'En charge',
    'Alerte du véhicule',
  ]);
  assert.deepEqual(texts([{ active: true }], {}, false), []);
}

function checkReconnection() {
  const [button] = car.carCredentialsRow({ connexion: 'expiree' }, true).children;
  assert.equal(button.textContent, 'Se reconnecter');
  button.onclick();
  const nodes = flat(context.sheet);
  assert.ok(nodes.some((x) => x.textContent === 'ssh -L 5051:127.0.0.1:5051 serveur'));
  assert.deepEqual(nodes.map((x) => x.href).filter(Boolean), ['http://127.0.0.1:5051/config']);
}

async function checkConfirmation() {
  const { named, line } = drawTiles({ portes: ['Locked'] });
  const doors = named('Portes');
  assert.ok(doors.on());
  doors.button.onclick();
  assert.equal(doors.text(), 'Déverrouiller ?');
  assert.deepEqual(context.posts, [], 'the first touch only asks');
  elapse(CONFIRM_MS);
  assert.equal(doors.text(), 'Verrouillées');
  doors.button.onclick();
  assert.deepEqual(context.posts, [], 'the question has expired: it is asked again');
  doors.button.onclick();
  await settle();
  assert.deepEqual(context.posts.splice(0), [{ action: 'deverrouiller' }]);
  assert.equal(doors.text(), 'Envoyé');
  assert.match(line.textContent, /^Commande envoyée/);
  assert.equal(doors.button.disabled, true);
  elapse(RESET_MS);
  assert.equal(doors.button.disabled, false);
  named('Klaxon').button.onclick();
  assert.equal(named('Klaxon').text(), 'Klaxonner ?');
  assert.deepEqual(context.posts, []);
}

async function checkDirectCommands() {
  const { named } = drawTiles({ portes: ['Unlocked'], charge: 'InProgress', charge_reste: 'PT1H20M' });
  assert.equal(named('Charge').text(), 'Encore 1 h 20');
  for (const title of ['Portes', 'Charge', 'Phares']) named(title).button.onclick();
  await settle();
  const sent = context.posts.splice(0).map(({ action }) => action);
  assert.deepEqual(sent, ['verrouiller', 'charge_off', 'feux']);
}

async function checkRefusal() {
  const { named, line } = drawTiles({ clim: 'Disabled' });
  const climate = named('Climatisation');
  context.answer = { ok: false, erreur: 'Déjà demandé' };
  climate.button.onclick();
  assert.ok(climate.on(), 'lit at once');
  await settle();
  assert.ok(!climate.on(), 'put back when the car refuses');
  assert.equal(climate.text(), 'Échec');
  assert.equal(line.textContent, 'Déjà demandé');
  assert.deepEqual(context.posts.splice(0), [{ action: 'clim_on' }]);
  context.answer = { ok: true };
}

async function checkDelayedCharge() {
  car.openCarDelayedChargeModal({ refresh: { timer: null } }, '07:05');
  const input = flat(context.sheet).find((node) => node.tag === 'input');
  assert.equal(input.value, '07:05');
  context.footer.onclick(context.footer);
  await settle();
  assert.deepEqual(context.posts.splice(0), [{ action: 'heure_charge', heure: 7, minute: 5 }]);
}

(async () => {
  context.answer = { ok: true };
  checkStates();
  checkReconnection();
  assert.equal(drawTiles({ portes: ['Locked'] }).list.length, 6);
  const unknown = drawTiles({}).list.filter((tile) => tile.title === 'Portes');
  assert.deepEqual(unknown.map((tile) => tile.text()), ['Verrouiller', 'Déverrouiller']);
  await checkConfirmation();
  await checkDirectCommands();
  await checkRefusal();
  await checkDelayedCharge();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
