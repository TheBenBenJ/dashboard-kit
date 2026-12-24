function packLayoutRows(grid) {
  const cards = Array.prototype.filter.call(
    grid.children,
    (card) => getComputedStyle(card).gridColumnEnd !== '-1'
  );
  const count = cards.length;
  grid.style.gridTemplateColumns = '';
  cards.forEach((card) => {
    card.style.gridColumn = '';
    card.style.removeProperty('--span');
    card.classList.remove('large');
  });
  if (!count) return;
  const maxColumns = Math.max(
    1,
    getComputedStyle(grid)
      .gridTemplateColumns.split(' ')
      .filter((track) => parseFloat(track) > 0).length
  );
  const rowCount = Math.ceil(count / maxColumns);
  const columns = Math.ceil(count / rowCount);
  const rest = count - (rowCount - 1) * columns;
  grid.style.gridTemplateColumns = 'repeat(' + columns + ',minmax(0,1fr))';
  if (rest >= columns) return;
  for (let index = 0; index < rest; index++) {
    const span = Math.floor(columns / rest) + (index < columns % rest ? 1 : 0);
    const card = cards[count - rest + index];
    if (span > 1) {
      card.style.gridColumn = 'span ' + span;
      card.style.setProperty('--span', span);
      card.classList.add('large');
    }
  }
}
function packFullRows(grid) {
  let lastWidth = 0;
  const align = () => {
    const width = grid.clientWidth;
    if (!width || width === lastWidth) return;
    lastWidth = width;
    packLayoutRows(grid);
  };
  if (window.ResizeObserver) {
    new ResizeObserver(() => {
      requestAnimationFrame(align);
    }).observe(grid);
  } else {
    window.addEventListener('resize', align);
    setTimeout(align, 0);
  }
  return grid;
}
function magazineCard(article, isFront) {
  const card = el('a', 'carte' + (isFront ? ' une' : '') + (safeUrl(article.image) ? '' : ' sans'));
  if (safeUrl(article.lien)) {
    card.href = article.lien;
    card.target = '_blank';
    card.rel = 'noopener';
  }
  if (safeUrl(article.image)) {
    const photo = el('div', 'ph');
    photo.style.backgroundImage = 'url("' + article.image.replace(/"/g, '%22') + '")';
    if (!isFront) {
      card.classList.add('mag-fond');
      card.style.setProperty(
        '--mag-fond-img',
        'url(' + JSON.stringify(String(article.image)) + ')'
      );
    }
    card.appendChild(photo);
  }
  const textBox = el('div', 'tx');
  textBox.appendChild(el('b', null, article.titre));
  if (article.resume) textBox.appendChild(el('p', null, article.resume));
  textBox.appendChild(
    el('small', null, [article.source, rkFormatNbsp(article.date)].filter(Boolean).join(' · '))
  );
  card.appendChild(textBox);
  return card;
}
function magazineHeroPhoto(url) {
  const frame = el('div', 'ph');
  if (safeUrl(url)) {
    const img = document.createElement('img');
    img.src = url;
    img.alt = '';
    img.decoding = 'async';
    img.onerror = () => {
      img.remove();
    };
    frame.appendChild(img);
  }
  return frame;
}
function magazineApplyLink(card, url) {
  if (!safeUrl(url)) return;
  card.href = url;
  card.target = '_blank';
  card.rel = 'noopener';
}
function magazineHeroLead(article) {
  const card = el('a', 'hero-une' + (safeUrl(article.image) ? '' : ' sans'));
  magazineApplyLink(card, article.lien);
  card.appendChild(magazineHeroPhoto(article.image));
  const textBox = el('div', 'tx');
  if (article.source || article.date) {
    const meta = el('div', 'hero-meta');
    if (article.source) meta.appendChild(el('span', 'hero-src', article.source));
    if (article.date) meta.appendChild(el('time', null, rkFormatNbsp(article.date)));
    textBox.appendChild(meta);
  }
  textBox.appendChild(el('b', null, article.titre));
  if (article.resume) textBox.appendChild(el('p', null, article.resume));
  card.appendChild(textBox);
  return card;
}
function magazineHeroSideItem(article) {
  const { image, titre, source, date } = article;
  return rkListRow({
    href: safeUrl(article.lien),
    photo: safeUrl(image) ? magazineHeroPhoto(image) : null,
    title: titre,
    subtitle: [source, rkFormatNbsp(date)].filter(Boolean).join(' · '),
  });
}
function renderMagazineHeroBlock(magazineBlock) {
  const items = magazineBlock.items || [];
  const grid = el('div', 'magazine hero' + (items.length <= 1 ? ' solo' : ''));
  if (!items.length) return grid;
  grid.appendChild(magazineHeroLead(items[0]));
  if (items.length > 1) {
    const list = el('ul', 'rk-liste hero-liste');
    items.slice(1).forEach((article) => {
      list.appendChild(magazineHeroSideItem(article));
    });
    grid.appendChild(list);
  }
  return grid;
}
function renderMagazineBlock(magazineBlock) {
  if (magazineBlock.format === 'hero') return renderMagazineHeroBlock(magazineBlock);
  const grid = el('div', 'magazine' + (magazineBlock.format === 'ligne' ? ' ligne' : ''));
  magazineBlock.items.forEach((article, index) => {
    grid.appendChild(
      magazineCard(article, index === 0 && article.image && magazineBlock.format !== 'ligne')
    );
  });
  return packFullRows(grid);
}
