const READINGS_ASIDE_ID = 'a-traiter';
const READINGS_LEAD_IDS = ['actu', 'foot'];
const READINGS_REST_TITLE = 'Et aussi';
const READINGS_HALOS = { 'a-traiter': 'rappels', actu: 'lecture_actu', foot: 'match' };
const READINGS_OTHER_HALO = 'agenda';
function readingsTeaser(block) {
  const points = block.points || [];
  const label = (point) => String(point.nom || point.titre || '').replace(/[.:]\s*$/, '');
  const figures = points.filter((point) => point.valeur);
  if (figures.length)
    return figures.map((point) => label(point) + '\u00a0' + point.valeur).join(' · ');
  const [first] = points;
  return first ? learnTeaser({ texte: first.sous || first.texte || '' }) : '';
}
function readingsPhoto(theme) {
  if (!READINGS_LEAD_IDS.includes(theme.id)) return null;
  const blocks = theme.blocs || [];
  const match = blocks.find((block) => block.type === 'match' && safeUrl(block.image));
  const story = newsLead(blocks.filter((block) => block.type === 'liens'));
  return match?.image || story?.image || null;
}
function readingsAnswers(brief) {
  return readingsOfRoutines(brief).map((block) => ({
    id: 'reponse',
    domaine: block.sur_titre,
    titre: block.titre,
    texte: readingsTeaser(block),
    image: null,
    halo: 'lecture',
    icon: 'livre',
    lecture: block,
    rubrique: '',
  }));
}
function readingsCollect(brief, open) {
  const cards = [];
  brief.themes.forEach((theme, position) => {
    const isFirst = () => !cards.some((card) => card.id === theme.id);
    rkWalkBlocks(theme.blocs, (block) => {
      if (block.type !== 'analyse') return;
      cards.push({
        id: theme.id,
        domaine: [theme.titre, !isFirst() && block.sur_titre].filter(Boolean).join(' · '),
        titre: block.titre || block.sur_titre || theme.titre,
        texte: readingsTeaser(block),
        image: isFirst() ? readingsPhoto(theme) : null,
        halo:
          READINGS_HALOS[theme.id] ||
          (Object.hasOwn(RK_HALOS, theme.id) ? theme.id : READINGS_OTHER_HALO),
        icon: theme.id === 'maison' ? 'telecommande' : theme.id,
        lecture: block,
        rubrique: theme.titre,
        ouvrir: () => open(position, block.partie),
      });
    });
  });
  return [...cards, ...readingsAnswers(brief)];
}
function readingsLayout(cards) {
  const [lead = null, second = null] = READINGS_LEAD_IDS.map((id) =>
    cards.find((card) => card.id === id && card.image)
  ).filter(Boolean);
  const aside = cards.find((card) => card.id === READINGS_ASIDE_ID) || null;
  const free = cards.filter((card) => ![lead, second, aside].includes(card));
  const lists = HOME_GROUPS.map(({ title, icon, ids }) => ({
    title,
    icon,
    items: ids.flatMap((id) => free.filter((card) => card.id === id)),
  })).filter((list) => list.items.length);
  const rest = free.filter((card) => !lists.some((list) => list.items.includes(card)));
  const listed = lists.flatMap((list) => list.items);
  const order = [lead, aside, ...listed, second, ...rest].filter(Boolean);
  return { lead, aside, second, lists, rest, order };
}
function readingsRow(card, onOpen) {
  const row = rkListRow({
    picture: card.icon,
    kicker: card.domaine,
    title: rkFormatNbsp(card.titre),
    subtitle: card.texte ? rkFormatNbsp(card.texte) : '',
    onOpen,
  });
  row.style.setProperty('--rk-sujet', RK_HALOS[card.halo].main);
  return row;
}
function readingsListCard({ title, icon, items }, open) {
  const rows = el('ul', 'rk-liste lr-rows');
  rows.append(...items.map((card) => readingsRow(card, () => open(card))));
  return rkCard({ halo: items[0].halo, mark: icon, title, content: rows });
}
function readingsAsideCard(card, onOpen) {
  const points = (card.lecture.points || []).map((point) => {
    const line = el('p');
    line.appendChild(el('b', null, String(point.titre || '').replace(/[.:]\s*$/, '')));
    line.appendChild(
      el('span', null, point.valeur || learnTeaser({ texte: point.sous || point.texte || '' }))
    );
    return line;
  });
  const frame = rkCard({
    halo: card.halo,
    className: 'lr-word-card lr-aside',
    bare: true,
    content: [learnHero(card), ...points],
  });
  return rkMakeFocusableAction(frame, onOpen);
}
function readingsPage(brief) {
  const page = el('div', 'rk-lectures');
  const cards = readingsCollect(brief, (position, part) => {
    rkSetViewMode('tableau');
    rkScrollToSection(position, part);
    rkShowScreenTop();
  });
  if (!cards.length) {
    page.appendChild(el('p', 'note', 'Aucune lecture ce jour-là.'));
    return page;
  }
  const { lead, aside, second, lists, rest, order } = readingsLayout(cards);
  const open = (card) => learnOpenReader(order, order.indexOf(card));
  const poster = (card) => card && learnPoster(card, () => open(card));
  const others = rest.length
    ? { title: READINGS_REST_TITLE, icon: RK_READING_ICON, items: rest }
    : null;
  const overview = el('div', 'pc-overview');
  const rows = [
    pacingRow([poster(lead), aside && readingsAsideCard(aside, () => open(aside))], 'lr-first'),
    pacingRow(lists.map((list) => readingsListCard(list, open))),
    pacingRow([poster(second), others && readingsListCard(others, open)]),
  ];
  overview.append(...rows.filter(Boolean));
  page.appendChild(overview);
  return page;
}
