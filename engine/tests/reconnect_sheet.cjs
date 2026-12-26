/* Exercise the shared « Se reconnecter » button and sheet (10c-reconnect.js) offline. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag, className = '', text = '') {
    this.tag = tag;
    this.className = className || '';
    this.textContent = text || '';
    this.children = [];
    this.classList = { add: (name) => { this.className += ' ' + name; } };
  }
  appendChild(child) {
    this.children.push(child);
    return child;
  }
}
const opened = { sheet: null, options: null, cloud: '' };
const context = {
  el: (tag, cls, text) => new Element(tag, cls, text),
  rkButton: (text, options) => {
    const button = new Element(options.href ? 'a' : 'button', 'rk-btn', text);
    button.href = options.href;
    button.onclick = options.onClick;
    return button;
  },
  rkOpenSheetModal: (options) => {
    opened.options = options;
    opened.sheet = new Element('div', 'rk-fiche-corps');
    options.fill(opened.sheet);
  },
  openedCloud: (agent) => { opened.cloud = agent; },
  navigator: {},
  window: { prompt: (label, text) => { opened.prompted = text; } },
  setTimeout,
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('src/js/core/00a-owner.js', 'utf8'), context);
vm.runInContext(fs.readFileSync('src/js/blocks/10c-reconnect.js', 'utf8') + `
RK_LIVE_SIGN_INS.claude = (request) => { openedCloud(request.key); };
this.api = { rkReconnectKeyOf, rkReconnectButton, rkOpenReconnectSheet };`, context);
const { rkReconnectKeyOf, rkReconnectButton, rkOpenReconnectSheet } = context.api;

/* Problem ids → dependency keys. */
assert.equal(rkReconnectKeyOf('grant:garmin'), 'garmin');
assert.equal(rkReconnectKeyOf('grant:claude'), 'claude');
assert.equal(rkReconnectKeyOf('monitor:icloud-reconnect'), 'icloud');
assert.equal(rkReconnectKeyOf('monitor:service-dashboard'), '');
assert.equal(rkReconnectKeyOf(undefined), '');

/* The car: numbered steps, the tunnel with its copy button, the login page as a button. */
const flat = (node) => node.children.flatMap((child) => [child, ...flat(child)]);
const leaves = () => flat(opened.sheet).filter((node) => node.textContent);
const texts = () => leaves().map((node) => node.textContent);
const links = () => flat(opened.sheet).map((node) => node.href).filter(Boolean);
rkOpenReconnectSheet({ key: 'voiture' });
assert.equal(opened.options.title, 'Reconnecter la voiture');
assert.deepEqual(texts().slice(0, 2), ['1', 'Sur le Mac, dans le Terminal, ouvre le tunnel vers le serveur :']);
assert.equal(texts().includes('ssh -L 5051:127.0.0.1:5051 serveur'), true);
assert.equal(texts().includes('Copier'), true);
assert.deepEqual(links(), ['http://127.0.0.1:5051/config']);

/* Copy without a clipboard (plain http): the prompt shows the command. */
const copy = leaves().find((node) => node.textContent === 'Copier');
copy.onclick();
assert.equal(opened.prompted, 'ssh -L 5051:127.0.0.1:5051 serveur');

/* iCloud and Outlook have their own steps. */
rkOpenReconnectSheet({ key: 'icloud' });
assert.equal(texts().includes('ssh -t serveur sudo icloud-reconnect'), true);
rkOpenReconnectSheet({ key: 'outlook' });
assert.deepEqual(texts(), ['Demande à l’agent cloud :', 'reconnecte mon compte Outlook', 'Copier']);

/* A dependency without an entry: the problem's « À faire », unnumbered, under its title. */
rkOpenReconnectSheet({ key: 'strava', title: 'Strava à reconnecter', todo: 'Refaire le jeton.' });
assert.equal(opened.options.title, 'Strava à reconnecter');
assert.deepEqual(texts(), ['Refaire le jeton.']);

/* The button: the steps for most, the live sign-in for Claude; the row under it does not open. */
let stopped = 0;
const event = { stopPropagation: () => { stopped += 1; } };
const carButton = rkReconnectButton({ key: 'voiture' });
assert.equal(carButton.textContent, 'Se reconnecter');
opened.options = null;
carButton.onclick(carButton, event);
assert.equal(opened.options.title, 'Reconnecter la voiture');
opened.options = null;
rkReconnectButton({ key: 'claude' }).onclick(null, event);
assert.equal(opened.cloud, 'claude');
assert.equal(opened.options, null);
assert.equal(stopped, 2);
