/*
 * Investissement › En direct (GET /live/markets): what the portfolio is worth now, its curve since
 * midnight and its lines; then the levels crossed today beside the business dispatches.
 */
const LIVE_MARKETS_POLL_MS = 15000;
const LIVE_CURVE_MIN_POINTS = 3;
const LIVE_EVENTS_MAX = 12;
const LIVE_OPEN_TEXT = 'Bourse ouverte jusqu’à ';
const LIVE_CLOSED_TEXT = 'Bourse fermée, les cryptos continuent';

/**
 * An amount to the cent, which is what moves from one reading to the next.
 * @param {number} value
 * @returns {string}
 */
function liveEuros(value) {
  return formatNumber(value, 2) + '\u00a0€';
}

/**
 * Writes a figure, lit for a moment when it changes.
 * @param {HTMLElement} node
 * @param {string} text
 */
function liveFlashText(node, text) {
  if (node.textContent === text) return;
  const isFirst = !node.textContent;
  node.textContent = text;
  if (isFirst) return;
  node.classList.remove('lv-flash');
  void node.offsetWidth; // starts the animation again
  node.classList.add('lv-flash');
}

/**
 * What an event says.
 * @param {LiveEvent} event
 * @returns {string} « Bitcoin dépasse +2 % », « NVIDIA passe sous −1 % », « CAC 40, clôture à +1,1 % »
 */
function liveEventTitle({ genre: kind, nom: name, var_pct: change }) {
  const digits = Number.isInteger(change) ? 0 : 1;
  const level = investSigned(change, digits, '%');
  if (kind === 'ouverture') return name + ', ouverture à ' + level;
  if (kind === 'cloture') return name + ', clôture à ' + level;
  return name + (change > 0 ? ' dépasse ' : ' passe sous ') + level;
}

/**
 * When a line was last priced: nothing while it moves, else the time of its last session.
 * @param {LiveLine} line
 * @returns {string} « ETF · clôture hier à 17 h 30 »
 */
function liveLineNote(line) {
  return line.classe + (line.ouvert ? '' : ' · clôture ' + rkWhen(line.releve));
}

/**
 * One line of the portfolio, whose price is rewritten in place.
 * @param {LiveLine} line
 * @returns {HTMLElement}
 */
function buildLiveLine(line) {
  const logo = investLogo(line);
  return rkListRow({
    className: 'lv-line',
    picture: logo,
    logo: !!logo.querySelector('img'),
    title: line.nom,
    subtitle: ' ',
    trailing: investPair(el('b', 'lv-price'), el('span', 'lv-move')),
  });
}

/**
 * @param {HTMLElement} row
 * @param {LiveLine} line
 */
function updateLiveLine(row, line) {
  liveSetText(row.querySelector('.rk-li-tx small'), liveLineNote(line));
  liveFlashText(row.querySelector('.lv-price'), formatPrice(line.dernier, line.devise));
  row.querySelector('.lv-move').replaceChildren(formatVariation(line.var_jour_pct));
}

/**
 * One event of the day, with the logo of its line.
 * @param {LiveEvent} event
 * @param {Map<string, LiveLine>} lines by symbol
 * @returns {HTMLElement}
 */
function buildLiveEvent(event, lines) {
  const logo = investLogo(lines.get(event.symbole) || { nom: event.nom });
  const note = el('small', null, event.prix ? formatPrice(event.prix, event.devise) + ' · ' : '');
  note.appendChild(liveAge(event.publie));
  return rkListRow({
    className: 'lv-line',
    picture: logo,
    logo: !!logo.querySelector('img'),
    title: liveEventTitle(event),
    subtitle: note,
  });
}

/**
 * The parts of the portfolio's card that each reading rewrites.
 * @returns {LiveMarketsView}
 */
function buildLiveMarketsView() {
  const view = {
    badge: rkStatusBadge('En direct'),
    value: el('b'),
    move: el('p', 'note'),
    curve: el('div'),
    marks: el('div', 'lv-marks'),
    lines: el('ul', 'rk-liste lv-list'),
    events: el('ul', 'rk-liste lv-list'),
    quiet: rkEmptyState('Aucun palier franchi depuis minuit'),
    isFirst: true,
  };
  const worth = el('div', 'bk-gros');
  worth.appendChild(view.value);
  const side = el('div', 'lv-worth');
  side.append(worth, view.move, view.curve, view.marks);
  view.content = el('div', 'rk-contenu bk-ana-in');
  view.content.append(side, view.lines);
  view.card = rkCard({
    className: 'bk-ana lv-markets',
    title: 'Ton portefeuille',
    description: ' ',
    side: view.badge,
    bare: true,
    content: view.content,
  });
  view.session = view.card.querySelector('.rk-cadre-sub');
  return view;
}

/**
 * The worth of the portfolio and its curve since midnight.
 * @param {LiveMarketsView} view
 * @param {LiveMarkets} data
 */
function updateLiveWorth(view, data) {
  const { valeur: value, jour: day, jour_pct: dayPercent, courbe: curve } = data;
  const end = data.bourse_jusqu_a;
  liveSetText(view.session, end ? LIVE_OPEN_TEXT + rkShortDate(end, 'heure') : LIVE_CLOSED_TEXT);
  if (value === null) return;
  liveFlashText(view.value, liveEuros(value));
  const moveText = investSigned(day, 2, '€') + ' (' + investSigned(dayPercent, 2, '%') + ')';
  view.move.replaceChildren(investMove(day, moveText), ' depuis minuit');
  view.curve.className = 'inv-courbe lv-curve ' + (day < 0 ? 'baisse' : 'hausse');
  if (curve.length >= LIVE_CURVE_MIN_POINTS) view.curve.replaceChildren(sparkline(curve));
}

/**
 * Applies a reading.
 * @param {LiveMarketsView} view
 * @param {LiveMarkets} data
 */
function updateLiveMarkets(view, data) {
  const { lignes: lines, reperes: marks, evenements: events } = data;
  const { isFirst } = view;
  updateLiveWorth(view, data);
  const figures = marks.map((mark) => ({
    label: mark.nom,
    value: formatNumber(mark.dernier, mark.devise === 'pts' ? 0 : 3),
    note: investSigned(mark.var_jour_pct, 2, '%'),
  }));
  view.marks.replaceChildren(buildBudgetFigureRow(figures));
  liveSyncList(
    view.lines,
    lines.map((line) => ({ ...line, id: line.symbole, isKnown: true })),
    { build: buildLiveLine, isFirst }
  );
  lines.forEach((line, index) => {
    updateLiveLine(view.lines.children[index], line);
  });
  const bySymbol = new Map([...lines, ...marks].map((line) => [line.symbole, line]));
  liveSyncList(view.events, events.slice(0, LIVE_EVENTS_MAX), {
    build: (event) => buildLiveEvent(event, bySymbol),
    isFirst,
  });
  view.quiet.hidden = events.length > 0;
  view.isFirst = false;
}

/**
 * Investissement › En direct.
 * @param {HTMLElement} page
 */
function buildLiveMarkets(page) {
  page.className = 'pc-overview bk bk-acc inv lv';
  const view = buildLiveMarketsView();
  const settle = rkHoldLoading(view.content, { key: 'direct:bourse', guess: [{ rows: 8 }] });
  const events = rkCard({ title: 'Les mouvements du jour', content: [view.events, view.quiet] });
  const news = liveNewsCard({ title: 'Économie', thread: 'economie', guess: [{ rows: 8 }] });
  page.append(view.card, pacingRow([events, news]));
  rkWatchLive({
    host: view.card,
    url: '/live/markets',
    everyMs: LIVE_MARKETS_POLL_MS,
    badge: view.badge,
    draw: (data) => {
      settle(true);
      updateLiveMarkets(view, data);
    },
  });
}
