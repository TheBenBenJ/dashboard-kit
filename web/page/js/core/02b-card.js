function rkPaintHalo(card, subject) {
  const halo = RK_HALOS[subject];
  if (!card || !halo) return;
  card.classList.add('rk-halo');
  card.style.setProperty('--halo', halo.main);
  card.style.setProperty('--halo-2', halo.second);
}
function rkSetCardCount(card, count) {
  const node = card.querySelector('.rk-cadre-n');
  if (!node) return;
  node.textContent = count ? String(count) : '';
  node.hidden = !count;
}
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
