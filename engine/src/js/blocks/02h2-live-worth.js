/*
 * The usual tabs of Investissement and Patrimoine follow the prices too: their amounts are
 * rewritten in place from GET /live/markets, at the pace of « En direct », instead of waiting for
 * the next page.
 */

/**
 * Follows the portfolio while a card is on screen, its state at the end of the card's title.
 * @param {HTMLElement} card
 * @param {function(LiveMarkets): void} draw
 */
function followLiveWorth(card, draw) {
  const badge = rkStatusBadge('');
  card.querySelector('.rk-cadre-t').appendChild(badge);
  rkWatchLive({ host: card, url: '/live/markets', everyMs: LIVE_MARKETS_POLL_MS, badge, draw });
}

/**
 * Brings a quote of the page to its live price. What was paid does not move, so the gain follows.
 * @param {Object} item - a quote (wire keys), changed in place: its sheet reads it when it opens
 * @param {LiveLine} line
 */
function applyLiveQuote(item, line) {
  item.dernier = line.dernier;
  item.var_jour_pct = line.var_jour_pct;
  if (!item.valeur || !line.valeur) return;
  const cost = item.valeur - (item.plus_value || 0);
  item.valeur = line.valeur;
  item.plus_value = line.valeur - cost;
  item.plus_value_pct = cost > 0 ? (item.plus_value / cost) * INVEST_PERCENT : 0;
}

/**
 * Rewrites the row of a quote. A crypto already priced by CoinGecko keeps that price and its 24 h
 * move (navUpdateCryptoCard): two sources would take turns in the same cell.
 * @param {HTMLElement} row
 * @param {Object} item - a quote (wire keys)
 */
function updateLiveInvestRow(row, item) {
  if (!row.classList.contains('en-direct')) {
    liveFlashText(row.querySelector('.prix'), formatPrice(item.dernier, item.devise));
    const day = row.querySelector('.ligne-jour .var') || row.querySelector('.prix + .var');
    if (day) day.replaceWith(formatVariation(item.var_jour_pct));
  }
  const worth = row.querySelector('.inv-v > b:not(.prix)');
  if (!worth || !item.valeur) return;
  liveFlashText(worth, formatEuros(item.valeur));
  const gain = item.plus_value || 0;
  worth.nextElementSibling.replaceWith(investMove(gain, investSigned(gain, 0, '€')));
}

/**
 * Investissement › Portefeuille: the total, the gain, the day's move and every line.
 * @param {HTMLElement} section
 * @param {Theme} theme
 */
function followInvestments(section, theme) {
  const page = section.querySelector('.inv:not(.lv)');
  const card = page && page.querySelector('.bk-ana');
  if (!card || !theme.parties) return; // a published page has no server behind it
  const quotes = (title) => theme.blocs.find((block) => block.titre === title)?.items || [];
  const held = quotes(INVEST_LINES_TITLE);
  const items = [...held, ...quotes(INVEST_MARKS_TITLE)];
  const reading = theme.blocs.find((block) => block.type === 'analyse');
  followLiveWorth(card, (data) => {
    const live = new Map([...data.lignes, ...data.reperes].map((line) => [line.symbole, line]));
    const rows = new Map(
      [...page.querySelectorAll('.inv-li')].map((row) => [row.dataset.sym, row])
    );
    items.forEach((item) => {
      const line = live.get(item.symbole);
      if (!line) return;
      applyLiveQuote(item, line);
      const row = rows.get(item.symbole);
      if (row) updateLiveInvestRow(row, item);
    });
    const totals = investTotals(held);
    updateLiveTotals(card, totals, reading);
    updateLiveAllocation(card, totals, held);
  });
}

/**
 * @param {HTMLElement} card - « Ton portefeuille »
 * @param {Object} totals - see investTotals
 * @param {AnalysisBlock} [reading]
 */
function updateLiveTotals(card, totals, reading) {
  liveFlashText(card.querySelector('.bk-gros b'), formatEuros(totals.value));
  const percent = investSigned(totals.gainPercent, 1, '%');
  const gain = investSigned(totals.gain, 0, '€') + ' (' + percent + ')';
  card.querySelector('.note .var').replaceWith(investMove(totals.gain, gain));
  const figures = buildBudgetFigureRow(investFigures(totals, reading));
  card.querySelector('.bk-chiffres').replaceWith(figures);
}

/**
 * The figures of the allocation ring: its total must not disagree with the one above it. The arcs
 * wait for the next page, a day on the markets does not move them by a visible amount.
 * @param {HTMLElement} card - « Ton portefeuille »
 * @param {Object} totals - see investTotals
 * @param {Array<Object>} held - quotes (wire keys)
 */
function updateLiveAllocation(card, totals, held) {
  const center = card.querySelector('.rk-an-c1');
  if (!center) return;
  liveSetText(center, formatEuros(totals.value));
  const gain = card.querySelector('.rk-an-c2');
  if (gain) liveSetText(gain, investSigned(totals.gainPercent, 2, '%'));
  card.querySelectorAll('.rk-an-row').forEach((row) => {
    const kind = row.querySelector('.rk-an-nm').textContent;
    const worth = held
      .filter((item) => item.classe === kind)
      .reduce((sum, item) => sum + (item.valeur || 0), 0);
    if (worth) liveSetText(row.querySelector('.rk-an-val'), formatEuros(worth));
  });
}

/**
 * Patrimoine › Bilan: the investments, and the net worth that counts them. The ring keeps its
 * shares until the next page: a day on the markets does not move them by a visible amount.
 * @param {HTMLElement} section
 * @param {Array<Object>} [assets] - see wealthAssets; none when the part was not laid out
 */
function followWealth(section, assets) {
  const invested = (assets || []).find((asset) => asset.name === WEALTH_INVESTED_NAME);
  if (!invested) return;
  const card = section.querySelector('.pat .bk-ana');
  const row = card.querySelectorAll('.pat-bien')[assets.indexOf(invested)];
  const net = card.querySelector('.bk-gros b');
  const note = card.querySelector('.note');
  const add = (text, change) =>
    text.replace(/^[^€]+€/, (amount) => formatEuros(rkParseNumber(amount) + change));
  followLiveWorth(card, ({ placements: worth }) => {
    const change = worth === null ? 0 : Math.round(worth) - invested.amount;
    if (!change) return;
    const value = formatEuros(invested.amount + change);
    invested.text = invested.text.replace(invested.value, value);
    invested.amount += change;
    invested.value = value;
    liveFlashText(row.querySelector('.pat-part + b'), value);
    liveFlashText(net, add(net.textContent, change));
    liveSetText(note, add(note.textContent, change));
  });
}
