/*
 * The one card of the dashboard. Every screen builds its cards with `rkCard`; what differs between
 * two cards is an option, never another builder. `rkCardFrame` (04-ranketta.js) is the same card
 * around a block sent by the server. The look of the header is in src/css/blocks/94-card.css, and
 * tests/test_one_card.py refuses a card built by hand.
 *
 * Exports: rkCard, rkBuildCardHeader, rkSetCardCount, rkPaintHalo, RK_HALOS.
 */

/**
 * The two soft colours of each subject, laid on the glass of its card. Two cards of one screen never
 * share a pair.
 * @type {Object<string, { main: string, second: string }>}
 */
const RK_HALOS = {
  budget: { main: 'var(--rk-vert)', second: 'var(--rk-c-sarcelle)' },
  finances: { main: 'var(--rk-bleu)', second: 'var(--rk-vert)' },
  patrimoine: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  freelance: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-cyan)' },
  sante: { main: 'var(--rk-c-rose)', second: 'var(--rk-c-violet)' },
  pacing: { main: 'var(--d-energie)', second: 'var(--rk-vert)' },
  forme: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  courses: { main: 'var(--rk-c-cyan)', second: 'var(--rk-bleu)' },
  agenda: { main: 'var(--rk-bleu)', second: 'var(--rk-c-violet)' },
  batterie: { main: 'var(--d-energie)', second: 'var(--rk-c-cyan)' },
  rappels: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  taches: { main: 'var(--rk-c-sarcelle)', second: 'var(--rk-bleu)' },
  match: { main: 'var(--rk-rouge)', second: 'var(--rk-c-rose)' },
  ligue1: { main: 'var(--rk-bleu)', second: 'var(--rk-c-cyan)' },
  bleus: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-rose)' },
  f1: { main: 'var(--rk-rouge)', second: 'var(--rk-c-orange)' },
  mma: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  tele: { main: 'var(--rk-c-sarcelle)', second: 'var(--rk-bleu)' },
  paris: { main: 'var(--rk-vert)', second: 'var(--rk-c-sarcelle)' },
  france: { main: 'var(--rk-bleu)', second: 'var(--rk-c-rose)' },
  monde: { main: 'var(--rk-c-sarcelle)', second: 'var(--rk-c-cyan)' },
  lecture_actu: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  savoir_image: { main: 'var(--rk-bleu)', second: 'var(--rk-c-cyan)' },
  savoir_mot: { main: 'var(--rk-c-violet)', second: 'var(--rk-c-rose)' },
  savoir_dates: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  savoir_science: { main: 'var(--rk-vert)', second: 'var(--rk-c-cyan)' },
  savoir_anecdotes: { main: 'var(--rk-c-sarcelle)', second: 'var(--rk-c-cyan)' },
  articles: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  epingles: { main: 'var(--rk-ambre-p)', second: 'var(--rk-c-orange)' },
  raccourcis: { main: 'var(--rk-c-cyan)', second: 'var(--rk-bleu)' },
  recents: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-violet)' },
  resultats: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-violet)' },
  dossiers: { main: 'var(--rk-bleu)', second: 'var(--rk-c-sarcelle)' },
  voiture: { main: 'var(--rk-bleu)', second: 'var(--rk-vert)' },
  prevoir: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  musique: { main: 'var(--rk-c-rose)', second: 'var(--rk-c-violet)' },
  lecture: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  artistes: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  playlists: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-violet)' },
};

/**
 * Tints a card with the halo of its subject: two soft colours laid on its glass, no blur.
 * @param {HTMLElement|null} card
 * @param {string} subject - a key of `RK_HALOS`
 * @returns {void}
 */
function rkPaintHalo(card, subject) {
  const halo = RK_HALOS[subject];
  if (!card || !halo) return;
  card.classList.add('rk-halo');
  card.style.setProperty('--halo', halo.main);
  card.style.setProperty('--halo-2', halo.second);
}

/**
 * The number after the title of a card, hidden at zero. It can change while the card is shown.
 * @param {HTMLElement} card
 * @param {number} count
 * @returns {void}
 */
function rkSetCardCount(card, count) {
  const node = card.querySelector('.rk-cadre-n');
  if (!node) return;
  node.textContent = count ? String(count) : '';
  node.hidden = !count;
}

/**
 * The title line of a card, the same everywhere: pictogram, title, number, line of explanation,
 * then what stands on the right.
 * @param {CardHeader} options
 * @returns {HTMLElement}
 */
function rkBuildCardHeader({ title, mark, count, side, description }) {
  const header = el('div', 'rk-cadre-t');
  if (mark) header.appendChild(typeof mark === 'string' ? createIcon(mark, 'rk-cadre-pic') : mark);
  header.appendChild(el('b', null, title));
  if (count != null) {
    const number = el('span', 'rk-cadre-n', count ? String(count) : '');
    number.hidden = !count;
    header.appendChild(number);
  }
  if (description) header.appendChild(el('span', 'rk-cadre-sub', description));
  [side]
    .flat()
    .filter(Boolean)
    .forEach((part) => {
      header.appendChild(typeof part === 'string' ? el('span', 'rk-cadre-side', part) : part);
    });
  return header;
}

/**
 * A card: its title line, then its content. Every option is optional.
 * @param {CardOptions} options
 * @returns {HTMLElement}
 */
function rkCard({ part, halo = part, sky, tint, className, noMenu, bare, content, ...header }) {
  const card = el('section', ['rk-cadre', className, sky].filter(Boolean).join(' '));
  if (part) card.dataset.part = part;
  if (noMenu) card.dataset.noMenu = '';
  if (tint) card.style.setProperty('--rk-sujet', 'var(--' + tint + ')');
  rkPaintHalo(card, halo);
  if (header.title) {
    card.appendChild(rkBuildCardHeader(header));
    const mark = card.querySelector('.rk-cadre-pic');
    if (mark && RK_HALOS[halo]) mark.style.color = RK_HALOS[halo].main;
  }
  const nodes = [content].flat().filter(Boolean);
  if (bare) card.append(...nodes);
  else if (nodes.length) card.appendChild(rkBuildCardPanel(nodes));
  return card;
}

/**
 * The inside of a card, with the margins shared by all of them. A panel that is ready, or a block
 * drawn on its own surface, becomes the inside itself instead of being wrapped.
 * @param {Array<HTMLElement>} nodes
 * @returns {HTMLElement}
 */
function rkBuildCardPanel(nodes) {
  const [first] = nodes;
  const isPanel = (name) => nodes.length === 1 && first.classList?.contains(name);
  if (isPanel('rk-contenu')) return first;
  if (isPanel('carte') && !isPanel('affiche')) {
    first.classList.add('rk-panneau');
    return first;
  }
  const panel = el('div', 'rk-contenu');
  panel.append(...nodes);
  return panel;
}
