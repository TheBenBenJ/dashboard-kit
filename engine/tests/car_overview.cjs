/* Render the Voiture screen with its real functions and a small offline DOM; prints what it shows. */
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag, className, text) {
    this.tag = tag;
    this.className = className || '';
    this.text = text || '';
    this.children = [];
    this.dataset = {};
    this.style = { setProperty() {} };
    this.classList = {
      add: (name) => { this.className += ' ' + name; },
      remove() {},
      toggle() {},
      contains: (name) => this.className.split(' ').includes(name),
    };
  }
  get firstChild() { return this.children[0]; }
  get lastChild() { return this.children[this.children.length - 1]; }
  appendChild(child) { this.children.push(child); return child; }
  append(...nodes) { this.children.push(...nodes); }
  prepend(child) { this.children.unshift(child); }
  replaceChildren() { this.children = []; }
  querySelector() { return new Element('i'); }
  setAttribute() {}
  get textContent() {
    return [this.text, ...this.children.map((child) => child.textContent)].filter(Boolean).join('|');
  }
}
const el = (tag, className, text) => new Element(tag, className, text);
const card = ({ part, className, title, side, content }) => {
  const node = el('section', className);
  node.dataset.part = part;
  if (title) node.appendChild(el('header')).appendChild(el('b', '', title));
  [typeof side === 'string' ? el('span', '', side) : side, content]
    .flat()
    .filter(Boolean)
    .forEach((child) => node.appendChild(child));
  return node;
};
const context = {
  Date, console, el, columns: [], sheets: [], facts: [],
  window: { matchMedia: () => ({ matches: false, addEventListener() {} }) },
  document: { querySelectorAll: () => [] },
  location: { hostname: 'example.org' },
  navigator: {},
  formatNumber: (value, digits = 0) =>
    value.toLocaleString('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits }),
  createIcon: () => el('svg'),
  cloudLoginKnows: () => false,
  rkCard: card,
  rkOpenSheetModal: ({ title, fill }) => {
    const area = el('div');
    fill(area);
    const lists = area.children.filter((child) => child.tag === 'ul');
    context.sheets.push({ title, rows: lists.map((list) => list.children.length) });
  },
  buildWealthChart: (_color, columns) => {
    context.columns = columns;
    return el('div');
  },
  rkRenderBrandIcon: (name) => name,
  brands: [],
  rkApplyBrandBadge: (_picture, name) => context.brands.push(name),
  rkSheetRows: (area, rows) => {
    context.facts = rows.filter((row) => row.value).map(({ label, value }) => [label, value]);
    area.appendChild(el('ul'));
  },
  rkButton: (text) => el('button', '', text),
  rkReconnectButton: () => el('button', '', 'Reconnecter'),
  rkListRow: ({ title, subtitle, trailing, className, onOpen }) => {
    if (className === 'rk-li-more') onOpen();
    const row = el('li', '', [title, subtitle].filter(Boolean).join(', '));
    if (trailing) row.appendChild(typeof trailing === 'string' ? el('span', '', trailing) : trailing);
    return row;
  },
  rkMakeFocusableAction: (node, action) => { node.action = action; },
  rkEmptyState: (text, tag = 'p') => el(tag, 'vide', text),
  rkShortDate: (_date, shape) => (shape === 'rel' ? 'dans 16 jours' : 'ven. 8 janv.'),
  rkStatusBadge: (text) => el('span', '', text),
  rkStatusDot: (row) => row,
  RK_OWNER: { voiture: { marque: 'peugeot', garantie: 'Garant' } },
  RK_DAYS_SHORT: ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'],
};
vm.createContext(context);
const files = [
  'core/02c-list.js',
  'blocks/04-car.js',
  'blocks/04a-car-overview.js',
  'blocks/04b-car-remote.js',
  'blocks/04c-car-notes.js',
];
const source = files
  .map((name) => fs.readFileSync('src/js/' + name, 'utf8'))
  .join('\n');
vm.runInContext(
  source +
    `
const connectionBadge = carConnectionBadge;
this.showsConnection = (data) => !!connectionBadge(data);
this.exercise = (data) => {
  carRenderMap = () => el('a', 'vt-carte', 'plan');
  carConnectionBadge = () => (data.connexion === 'ok' ? null : el('ul', '', 'liaison'));
  carBuildCommandTiles = () => el('div', '', 'tuiles');
  if ('days' in data) carDaysUntil = () => data.days;
  const options = { name: 'Peugeot 208 GT', refresh: { timer: null } };
  const draw = (fill) => {
    const page = el('div');
    fill(page, data, options);
    return page.children;
  };
  const top = (nodes) => nodes.filter((node) => node.className !== 'vt-rang').map((n) => n.textContent.split('|'));
  const drawn = draw(carFillOverview);
  const rows = drawn.filter((node) => node.className === 'vt-rang').map((row) => row.children);
  const sheets = [...this.sheets];
  openCarFactsModal(data, options.name);
  return {
    hero: drawn[0].className,
    top: top(drawn),
    remote: top(draw(carFillTop)),
    rows: rows.map((cards) => cards.map((c) => c.dataset.part)),
    cards: Object.fromEntries(rows.flat().map((c) => [c.dataset.part, c.textContent.split('|')])),
    columns: this.columns.map(({ label, text, color }) => ({ label, text, color })),
    dues: carSortedDues(data).map(({ titre, date, km }) => ({ titre, date, km })),
    pictures: carSortedDues(data).map(carDuePicto),
    brands: [...this.brands],
    connection: this.showsConnection(data),
    sheets,
    facts: this.facts,
  };
};`,
  context
);
console.log(JSON.stringify(context.exercise(JSON.parse(process.argv[2]))));
