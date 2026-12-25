const LEARN_OTHER_DOMAIN = LEARN_DOMAINS['Le saviez-vous ?'];
const LEARN_SWIPE_MIN_X_PX = 70;
const LEARN_SWIPE_MAX_Y_PX = 50;
const LEARN_TEASER_CHARS = 160;
const LEARN_TITLE_BAR_PX = 150;
function learnDomain(item) {
  if (item.halo) return item;
  return Object.hasOwn(LEARN_DOMAINS, item.domaine)
    ? LEARN_DOMAINS[item.domaine]
    : LEARN_OTHER_DOMAIN;
}
function learnTitle(item) {
  const prefix = item.annee ? item.annee + ' · ' : '';
  return prefix && item.titre.startsWith(prefix) ? item.titre.slice(prefix.length) : item.titre;
}
function learnTeaser(item) {
  const [first] = item.contenu || [];
  if (item.domaine === 'Le saviez-vous ?' && first) return first;
  const text = item.texte || '';
  if (text.length <= LEARN_TEASER_CHARS) return text;
  const ends = [...text.matchAll(/[.!?…]+[»”")]*(?=\s+[«“"(]?\s?\p{Lu})/gu)].map(
    (match) => match.index + match[0].length
  );
  const end = ends.filter((position) => position <= LEARN_TEASER_CHARS).pop() || ends[0];
  return end ? text.slice(0, end) : text;
}
function learnPhoto(item) {
  if (!safeUrl(item.image)) return null;
  const image = el('img');
  image.alt = '';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  image.onerror = () => image.remove();
  image.src = item.image;
  return image;
}
function learnContext(item) {
  return [item.domaine, item.annee, item.duree, item.langue === 'en' && 'en anglais']
    .filter(Boolean)
    .join(' · ');
}
function learnHero(item) {
  const photo = learnPhoto(item);
  const hero = el('div', 'lr-hero' + (photo ? '' : ' plain'));
  const text = el('div', 'lr-hero-text');
  if (photo) hero.appendChild(photo);
  text.appendChild(el('span', 'lr-context', learnContext(item)));
  text.appendChild(el('b', item.mot ? 'lr-word' : null, learnTitle(item)));
  const nature = [item.nature, item.prononciation].filter(Boolean).join(' · ');
  if (nature) text.appendChild(el('small', null, nature));
  hero.appendChild(text);
  return hero;
}
function learnPoster(item, onOpen) {
  const poster = learnHero(item);
  if (item.texte) poster.lastChild.appendChild(el('p', null, item.texte));
  poster.classList.add('lr-poster');
  return rkMakeFocusableAction(poster, onOpen);
}
function learnNav(count, go) {
  const nav = el('div', 'lr-nav');
  const [previous, next] = rkStepButtons({ labels: ['Précédent', 'Suivant'], onStep: go });
  const dots = el('div', 'lr-dots');
  dots.append(...Array.from({ length: count }, () => el('i')));
  dots.setAttribute('role', 'img');
  nav.append(previous, dots, next);
  nav.update = (index) => {
    previous.disabled = index <= 0;
    next.disabled = index >= count - 1;
    dots.setAttribute('aria-label', index + 1 + ' sur ' + count);
    [...dots.children].forEach((dot, position) => {
      dot.classList.toggle('on', position === index);
    });
  };
  return nav;
}
function learnSource(item) {
  const foot = el('div', 'lr-source');
  const url = safeUrl(item.lien);
  const isCredited = (item.contenu || []).some((text) => text.includes(item.credit));
  const credit = item.credit && !isCredited ? 'Photo : ' + item.credit : '';
  foot.appendChild(el('span', null, [item.source, credit].filter(Boolean).join(' · ')));
  if (url && !PUBLIE)
    foot.appendChild(
      rkButton(item.suite ? 'Lire la suite' : 'Voir la source', { href: url, target: '_blank' })
    );
  return foot;
}
function learnText(item) {
  const paragraphs = item.contenu && item.contenu.length ? item.contenu : [item.texte || ''];
  const body = el('div', 'lr-text');
  paragraphs
    .filter((text) => text && text.trim())
    .forEach((text) => body.appendChild(el('p', null, text)));
  if (body.firstChild && body.firstChild.textContent.length <= LEARN_TEASER_CHARS)
    body.firstChild.className = 'lr-intro';
  return body;
}
function learnReading(item, dismiss) {
  const body = el('div', 'lr-text');
  const foot = el('div', 'lr-source lr-open');
  body.appendChild(renderAnalysisText(item.lecture));
  if (!item.ouvrir) return [body];
  const onClick = () => {
    dismiss();
    item.ouvrir();
  };
  foot.appendChild(rkButton('Ouvrir ' + item.rubrique, { onClick }));
  return [body, foot];
}
function learnBindSwipe(panel, go) {
  let start = null;
  panel.addEventListener(
    'touchstart',
    (event) => {
      const touch = event.changedTouches[0];
      start = { x: touch.clientX, y: touch.clientY };
    },
    { passive: true }
  );
  panel.addEventListener(
    'touchend',
    (event) => {
      if (!start) return;
      const touch = event.changedTouches[0];
      const deltaX = touch.clientX - start.x;
      const deltaY = touch.clientY - start.y;
      start = null;
      if (Math.abs(deltaX) > LEARN_SWIPE_MIN_X_PX && Math.abs(deltaY) < LEARN_SWIPE_MAX_Y_PX)
        go(deltaX < 0 ? 1 : -1);
    },
    { passive: true }
  );
}
function learnShowCard(area, item, dismiss) {
  const panel = area.closest('.rk-lect-pan');
  const hero = learnHero(item);
  hero.querySelector('b').setAttribute('aria-hidden', 'true');
  panel.querySelector('.rk-f-titres h2').textContent = learnTitle(item);
  panel.classList.toggle('lr-plain', hero.classList.contains('plain'));
  rkPaintHalo(panel, learnDomain(item).halo);
  const content = item.lecture ? learnReading(item, dismiss) : [learnText(item), learnSource(item)];
  area.replaceChildren(hero, ...content);
  area.closest('.rk-fiche-corps').scrollTop = 0;
}
function learnOpenReader(items, index) {
  let position = index;
  let area = null;
  let dismiss = null;
  const go = (offset) => {
    const target = position + offset;
    if (target < 0 || target >= items.length) return;
    position = target;
    learnShowCard(area, items[position], dismiss);
    footer.update(position);
  };
  const footer = learnNav(items.length, go);
  footer.update(position);
  rkOpenSheetModal({
    title: learnTitle(items[index]),
    className: 'rk-fiche-art',
    footer,
    onKeyDown: (event) => {
      if (event.key === 'ArrowRight') go(1);
      else if (event.key === 'ArrowLeft') go(-1);
    },
    fill: (panel, close) => {
      area = panel;
      dismiss = close;
      const body = area.closest('.rk-fiche-corps');
      const sheet = area.closest('.rk-lect-pan');
      learnShowCard(area, items[index], dismiss);
      learnBindSwipe(sheet, go);
      body.addEventListener(
        'scroll',
        () => sheet.classList.toggle('lr-bar', body.scrollTop > LEARN_TITLE_BAR_PX),
        { passive: true }
      );
    },
  });
}
