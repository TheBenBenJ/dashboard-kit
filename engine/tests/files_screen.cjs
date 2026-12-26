/* Run the functions of 06b-files.js with stand-ins for the page; prints the answer of a scenario. */
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag, className, text) {
    Object.assign(this, { tag, className: className || '', text: text || '', children: [] });
    Object.assign(this, { dataset: {}, style: { setProperty() {} } });
    this.classList = { add() {}, remove() {} };
  }
  get firstChild() { return this.children[0]; }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  append(...nodes) { nodes.forEach((node) => this.appendChild(node)); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  insertBefore(child, next) {
    child.parent = this;
    this.children.splice(this.children.indexOf(next), 0, child);
  }
  replaceWith(node) { this.parent.children.splice(this.parent.children.indexOf(this), 1, node); }
  remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); }
  querySelector() { return new Element('i'); }
  set textContent(_text) { this.children = []; }
  get words() {
    return [this.text, ...this.children.flatMap((child) => child.words)].filter(Boolean);
  }
}
const el = (tag, className, text) => new Element(tag, className, text);
const context = {
  el, console, sheet: null, search: null, choose: null, badges: [],
  location: { protocol: 'http:' },
  window: { open: () => {} },
  createIcon: (name) => el('svg', name),
  formatNumber: String,
  rkShortDate: (date) => date,
  rkApplyBrandBadge: (_box, text) => context.badges.push(text),
  rkCard: ({ part, title, side, content, noMenu }) => {
    const card = el('section');
    if (noMenu) card.dataset.noMenu = '';
    card.dataset.part = part;
    card.appendChild(el('header')).appendChild(el('b', '', title));
    if (side) card.appendChild(el('span', '', side));
    if (content) card.appendChild(content);
    return card;
  },
  rkListRow: ({ title, subtitle, trailing }) => {
    const row = el('li', '', [title, subtitle].filter(Boolean).join(' | '));
    row.appendChild(trailing);
    return row;
  },
  rkSearchField: ({ label, onInput }) => {
    context.search = { label, onInput };
    return el('input');
  },
  rkMiniSegments: (items, _value, onChange) => {
    context.choose = onChange;
    return el('div', '', items.map((item) => item.label).join(' '));
  },
  rkOpenSheetModal: (options) => {
    context.sheet = el('div', '', options.title + ' | ' + options.subtitle);
    options.fill(context.sheet);
  },
};
vm.createContext(context);
vm.runInContext(
  fs.readFileSync('src/js/blocks/06b-files.js', 'utf8') +
    `
this.exercise = ({ blocks, query, source, folder }) => {
  const section = el('div');
  const wrappers = blocks.map(() => section.appendChild(el('div', 'bloc')));
  layoutFiles(section, { blocs: blocks }, wrappers);
  const label = this.search && this.search.label;
  if (source) this.choose(source);
  if (query) this.search.onInput(query);
  const page = section.children[0];
  if (!page) return {};
  const cards = page.children[1].children;
  if (folder) {
    const find = (node) =>
      node.className === 'fi-pochette' && node.words.includes(folder)
        ? [node]
        : node.children.flatMap(find);
    find(page)[0].onclick();
  }
  return {
    label,
    left: section.children.length,
    menus: cards.filter((card) => card.dataset.noMenu === undefined).length,
    cards: Object.fromEntries(cards.map((card) => [card.dataset.part, card.words])),
    sheet: this.sheet && this.sheet.words,
    badges: this.badges,
  };
};`,
  context
);
console.log(JSON.stringify(context.exercise(JSON.parse(process.argv[2]))));
