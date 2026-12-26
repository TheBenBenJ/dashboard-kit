function sportEventCrest(side) {
  const badge = el('span', 'blason' + (side.faded ? ' battu' : ''));
  badge.textContent = tvChannelBadge(side.name);
  badge.style.background = tvChannelTint(side.name);
  rkRenderCrest(badge, side.name, side.logo || undefined);
  return badge;
}
function sportEventTitle({ home, away, title: plainTitle }) {
  if (!home || !away)
    return plainTitle && plainTitle.nodeType ? plainTitle : el('b', null, plainTitle);
  const title = el('b');
  const first = el('span', 'sp-camp');
  first.append(document.createTextNode(home), el('span', 'vs', '–'));
  title.append(first, el('span', 'sp-camp', away));
  return title;
}
function sportEventRow(options) {
  let picture = options.picture || null;
  if (options.sides && options.sides.length) {
    picture = el('div', 'tv-vis');
    options.sides.forEach((side) => {
      picture.appendChild(sportEventCrest(side));
    });
  }
  const chips = (options.chips || []).filter(Boolean);
  const row = rkListRow({
    picture,
    title: sportEventTitle(options),
    subtitle: options.subtitle || null,
    trailing: chips.length ? chips : null,
    logo: !!options.picture,
    onOpen: options.onOpen,
    className: 'tv-li sp-ev' + (options.className ? ' ' + options.className : ''),
  });
  if (options.right) {
    const time = el('time', 'tv-h');
    time.appendChild(el('b', null, options.right));
    row.appendChild(time);
  }
  return row;
}
