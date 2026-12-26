const MISSIONS_PART = 'missions';
const MISSIONS_REMOTE_LABEL = '100 % télétravail';
const MISSIONS_UNKNOWN_PATTERN = /non précisée?/i;
function layoutMissions(section, theme, wrappers) {
  const cards = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => wrapper && block.partie === MISSIONS_PART);
  const typed = (type) => cards.find(({ block }) => block.type === type);
  const offers = typed('liens');
  const strip = typed('kpis');
  if (!offers || !strip || !offers.block.items.length) return;
  const [first, ...others] = offers.block.items;
  const page = el('div', 'bk bk-acc pret');
  page.dataset.partie = MISSIONS_PART;
  section.insertBefore(page, cards[0].wrapper);
  const summary = missionsSummary(offers.block.items, strip.block.items);
  page.appendChild(buildFirstMission(first, summary));
  if (others.length) page.appendChild(buildOtherMissions(others, offers.block.items));
  cards.forEach((card) => card.wrapper.remove());
}
function missionFacts(offer) {
  const bullets = offer.puces || [];
  const known = (text) => (text && !MISSIONS_UNKNOWN_PATTERN.test(text) ? text : null);
  const [place, remote, rateText, duration] = [0, 1, 2, 3].map((index) => known(bullets[index]));
  const amounts = ((rateText || '').match(/\d+/g) || []).map(Number);
  return {
    place,
    remote,
    rateText,
    rate: amounts.length ? Math.max(...amounts) : null,
    isRange: amounts.length > 1,
    duration: duration && duration.replace(/^1 ans$/, '1 an'),
  };
}
function missionsSummary(offers, figures) {
  const [kept, remote, rate] = figures;
  const ownRate = /actuel/.test(rate.note || '') ? rkParseNumber(rate.note) : null;
  const facts = offers.map(missionFacts);
  return {
    count: offers.length,
    read: rkParseNumber(kept.note),
    remote: facts.filter((fact) => fact.remote === MISSIONS_REMOTE_LABEL).length,
    near: rkParseNumber(remote.note),
    ownRate,
    above: facts.filter((fact) => ownRate && fact.rate > ownRate).length,
  };
}
function missionRateGap({ rate, isRange }, ownRate) {
  if (!rate || !ownRate) return '';
  const gap = rate - ownRate;
  if (!gap) return 'comme toi';
  const most = isRange && gap > 0 ? 'jusqu’à ' : '';
  return most + formatEuros(Math.abs(gap)) + (gap > 0 ? ' de plus' : ' de moins') + ' que toi';
}
function buildFirstMission(offer, summary) {
  const facts = missionFacts(offer);
  const content = el('div', 'rk-contenu mi-une');
  const main = el('div');
  main.appendChild(el('h3', 'mi-titre', offer.titre));
  const published = offer.date ? 'publiée le ' + offer.date : '';
  main.appendChild(el('p', 'note', [offer.resume, published].filter(Boolean).join(', ')));
  const figures = [
    {
      label: 'Tarif',
      value: facts.rateText || 'Non précisé',
      note: missionRateGap(facts, summary.ownRate),
    },
  ];
  if (facts.duration) figures.push({ label: 'Durée', value: facts.duration });
  if (facts.remote || facts.place) {
    const note = facts.remote ? facts.place : '';
    figures.push({ label: 'Lieu', value: facts.remote || facts.place, note });
  }
  main.appendChild(buildBudgetFigureRow(figures));
  const href = safeUrl(offer.lien);
  if (href) main.appendChild(rkButton('Voir l’offre', { href, target: '_blank' }));
  content.appendChild(main);
  content.appendChild(buildMissionsSummary(summary));
  return rkCard({ className: 'bk-ana', title: 'À regarder en premier', content });
}
function buildMissionsSummary({ count, read, remote, near, ownRate, above }) {
  const side = el('div');
  const plural = count > 1 ? 's' : '';
  side.appendChild(freelanceLead(count + ' offre' + plural));
  const total = read ? ' sur ' + formatNumber(read, 0) + ' lues' : '';
  side.appendChild(el('p', 'note', 'retenue' + plural + total + ' ces 30 derniers jours'));
  const list = el('ul', 'rk-liste mi-compte');
  const addLine = (title, value) => {
    list.appendChild(rkListRow({ title, trailing: el('b', null, String(value)) }));
  };
  addLine('100\u00a0% télétravail', remote);
  if (near != null) addLine('À ' + RK_OWNER.ville + ' ou autour', near);
  if (ownRate) addLine('Au-dessus de tes ' + formatEuros(ownRate) + ' par jour', above);
  side.appendChild(list);
  return side;
}
function buildOtherMissions(others, all) {
  const allRemote = all.every((offer) => missionFacts(offer).remote === MISSIONS_REMOTE_LABEL);
  const content = el('div', 'rk-contenu');
  const list = el('ul', 'rk-liste bk-liste mi-offres');
  others.forEach((offer) => list.appendChild(offersBuildRow(offer, allRemote)));
  content.appendChild(list);
  return rkCard({ title: 'Les autres offres', content });
}
