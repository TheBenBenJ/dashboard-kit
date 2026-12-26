/*
 * Sport events on the model of the TV programme: the picture on the left (the two crests or flags
 * when there are two sides), « A – B », a line under it, the chips (channel, live minute) under the
 * text on a phone, and the time or the score on its own at the right edge, level with the title.
 * The rows take the classes of a TV row (`tv-li`), so that they share its layout to the pixel. The
 * two sides are joined by a dash and drawn as two round crests. Exports: sportEventRow.
 */

/**
 * One side of the picture: the crest or flag, or the initials on a colour until it loads, as in the TV
 * programme.
 * @param {{ name: string, logo?: string|null, faded?: boolean }} side `faded`: the loser of a result
 * @returns {HTMLElement}
 */
function sportEventCrest(side) {
  const badge = el('span', 'blason' + (side.faded ? ' battu' : ''));
  badge.textContent = tvChannelBadge(side.name);
  badge.style.background = tvChannelTint(side.name);
  rkRenderCrest(badge, side.name, side.logo || undefined);
  return badge;
}

/**
 * The title of an event: « A – B », or a plain title. Each side is its own box (`sp-camp`), so that
 * a long match wraps between the two clubs (« Olympique Lyonnais – » / « AS Monaco ») rather than
 * inside a club's name.
 * @param {{ home?: string, away?: string, title?: string|Node }} options
 * @returns {Node}
 */
function sportEventTitle({ home, away, title: plainTitle }) {
  if (!home || !away)
    return plainTitle && plainTitle.nodeType ? plainTitle : el('b', null, plainTitle);
  const title = el('b');
  const first = el('span', 'sp-camp');
  first.append(document.createTextNode(home), el('span', 'vs', '–'));
  title.append(first, el('span', 'sp-camp', away));
  return title;
}

/**
 * A sport event row in the layout of the TV programme.
 * @param {object} options
 * @param {Array<{name: string, logo?: string|null, faded?: boolean}>} [options.sides] The two
 *   sides, or the one flag of a race or a driver, drawn as the picture.
 * @param {Node} [options.picture] A picture of its own, without sides.
 * @param {string} [options.home] First side, for the « A – B » title.
 * @param {string} [options.away] Second side.
 * @param {string|Node} [options.title] Plain title, without two sides.
 * @param {string} [options.subtitle] The line under the title.
 * @param {Array<Node|null>} [options.chips] Channel, live minute: under the text on a phone.
 * @param {string} [options.right] What stands at the right edge: the time, or the score.
 * @param {() => void} [options.onOpen] Opens the row's sheet (a chevron at the end, as every list).
 * @param {string} [options.className] Extra classes (`vedette` for the followed club).
 * @returns {HTMLLIElement}
 */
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
