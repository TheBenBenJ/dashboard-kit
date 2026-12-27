/*
 * Shared components (design-system/DESIGN_SYSTEM.md): a new screen reuses them instead of
 * rebuilding its own buttons, rows and badges.
 * Exports (globals): rkButton, rkDateLeaf, rkGapText, rkStatusBadge, rkListRow, rkStatusDot,
 * rkMakeFocusableAction, rkColumns, rkColumn, rkViewPager.
 * Depends on `el` and `createIcon` (core/00-dom-utils.js).
 * Options have English names (ButtonOptions, ListRowOptions in core/00-types.js).
 */

const BUTTON_CONFIRM_LABEL = 'Confirmer ?';
const BUTTON_CONFIRM_WINDOW_MS = 4000;
// noon avoids a day shift when a date-only string is read in a timezone behind UTC
const DATE_LEAF_NOON = 'T12:00:00';
/** Length of the day part (`YYYY-MM-DD`) of an ISO date-time, in characters. */
const DATE_LEAF_ISO_DAY_CHARS = 10;

/**
 * Runs the click handler of a button; a returned promise puts the button in a loading state until
 * it settles.
 *
 * @param {HTMLButtonElement|HTMLAnchorElement} button
 * @param {ButtonOptions} options
 * @param {Event} event
 */
function rkButtonRunClick(button, options, event) {
  if (!options.onClick) return;
  const result = options.onClick(button, event);
  if (!result || !result.then) return;
  button.classList.add('charge');
  button.disabled = true;
  const settle = () => {
    button.classList.remove('charge');
    button.disabled = false;
  };
  result.then(settle, settle);
}

/**
 * A button, light by default. `primary` marks the row's primary action; `confirm` asks for a
 * second click within 4 s before a consequential action; an `onClick` handler that returns a
 * promise puts the button in a loading state until it settles.
 *
 * @param {string} label - visible text
 * @param {ButtonOptions} [options]
 * @returns {HTMLButtonElement|HTMLAnchorElement} an `<a>` when `href` is set
 */
function rkButton(label, options = {}) {
  const button = el(
    options.href ? 'a' : 'button',
    'rk-btn' +
      (options.primary ? ' bleu' : '') +
      (options.round ? ' rond' : '') +
      (options.mini ? ' mini' : ''),
    label
  );
  let armed = false;
  if (options.href) {
    button.href = options.href;
    if (options.target) {
      button.target = options.target;
      button.rel = 'noopener';
    }
  } else button.type = options.type || 'button';
  if (options.ariaLabel) button.setAttribute('aria-label', options.ariaLabel);
  if (options.disabled) button.disabled = true;
  if (options.domain && typeof rkApplyBrandBadge === 'function') {
    const badge = el('i', 'rk-btn-ic');
    if (options.icon) badge.appendChild(createIcon(options.icon));
    rkApplyBrandBadge(badge, label, { domain: options.domain });
    button.insertBefore(badge, button.firstChild);
  } else if (options.icon) {
    button.insertBefore(createIcon(options.icon), button.firstChild);
  }
  button.onclick = (event) => {
    if (options.confirm && !armed) {
      armed = true;
      button.textContent = BUTTON_CONFIRM_LABEL;
      setTimeout(() => {
        armed = false;
        if (button.textContent === BUTTON_CONFIRM_LABEL) button.textContent = label;
      }, BUTTON_CONFIRM_WINDOW_MS);
      return;
    }
    armed = false;
    rkButtonRunClick(button, options, event);
  };
  return button;
}
/**
 * Lays an image or logo, blurred and enlarged, behind a card's content area (like the Music
 * player). Passing an empty/null url clears it.
 * @param {HTMLElement|null|undefined} element - the card or content panel
 * @param {string|null|undefined} url - image or logo address
 * @param {{logo?: boolean, glow?: {ink?: boolean}}} [options] - `logo: true` tunes blur and
 *   opacity for square brand logos; `glow` is set by `rkPaintGlow` only
 * @returns {void}
 */
function rkPaintBackdrop(element, url, options = {}) {
  if (!element) return;
  const value = url ? 'url(' + JSON.stringify(String(url)) + ')' : 'none';
  element.classList.toggle('rk-fond-img', !!url);
  element.classList.toggle('rk-fond-logo', !!(url && options.logo));
  element.classList.toggle('rk-fond-lueur', !!(url && options.glow));
  element.classList.toggle('rk-fond-lueur-encre', !!(url && options.glow?.ink));
  if (element.style.getPropertyValue('--rk-fond-img') !== value)
    element.style.setProperty('--rk-fond-img', value);
}
/**
 * Lays the glow of a brand behind a card that keeps its plain glass: the one way to give a card a
 * brand backdrop (skill `card-backdrop`).
 * @param {HTMLElement} card - the whole frame (`.rk-cadre`) or tile (`.rk-kpi`), never its content
 * @param {string} brand - a key of `RK_GLOWS`
 * @returns {void}
 */
function rkPaintGlow(card, brand) {
  const glow = RK_GLOWS[brand];
  rkPaintBackdrop(card, glow.image, { logo: true, glow });
}
// Loading bar: every write request (anything but GET) shows it until the response; background polls
// do not.
(() => {
  const originalFetch = window.fetch;
  let pending = 0;
  let bar = null;
  if (!originalFetch) return;
  window.fetch = function (...args) {
    const init = args[1];
    const isWrite = init && init.method && init.method.toUpperCase() !== 'GET';
    if (!isWrite) return originalFetch.apply(this, args);
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'rk-filet';
      document.body.appendChild(bar);
    }
    pending++;
    document.body.classList.add('rk-occupe');
    const release = () => {
      if (--pending <= 0) {
        pending = 0;
        document.body.classList.remove('rk-occupe');
      }
    };
    const request = originalFetch.apply(this, args);
    request.then(release, release);
    return request;
  };
})();
/**
 * A date as a calendar sheet (Pacing appointments, Fitness sessions): the --rk-cal banner on a
 * white sheet in both themes.
 *
 * @param {string} isoDate - an ISO date or date-time; only its first 10 characters (the day) are
 *   read
 * @param {string} [className] - extra class, `mini` inside a figures cell
 * @returns {HTMLDivElement}
 */
function rkDateLeaf(isoDate, className) {
  const date = new Date(String(isoDate).slice(0, DATE_LEAF_ISO_DAY_CHARS) + DATE_LEAF_NOON);
  const leaf = el('div', 'ds-date' + (className ? ' ' + className : ''));
  leaf.appendChild(el('small', null, RK_DAYS_SHORT[date.getDay()]));
  leaf.appendChild(el('b', null, String(date.getDate())));
  leaf.appendChild(el('small', null, RK_MONTHS_SHORT[date.getMonth()]));
  return leaf;
}
/**
 * A budget variance: a red dot and neutral text, never a tinted pill.
 *
 * @param {string} text
 * @returns {HTMLSpanElement}
 */
function rkGapText(text) {
  return el('span', 'rk-ecart', text);
}
/**
 * A state in plain neutral text, without pill, dot nor colour: grey, dark and bold for the red
 * tone.
 *
 * @param {string} text
 * @param {string} [tone] - one of the design system's tone names: `mauvais`, `alerte`, `bleu`…
 * @returns {HTMLSpanElement}
 */
function rkStatusBadge(text, tone) {
  const badge = el('span', 'rk-etat', text);
  if (tone) badge.dataset.ton = tone;
  return badge;
}
/**
 * A hairline list row: an optional leading icon/node, a title (text or node), one line of detail,
 * optional extra body nodes, and whatever goes on the right.
 *
 * @param {ListRowOptions} options
 * @returns {HTMLLIElement}
 */
function rkListRow(options) {
  const { picture, title, subtitle, trailing, onOpen } = options;
  const row = el('li', 'rk-li');
  const textBox = el('div', 'rk-li-tx');
  if (options.className)
    String(options.className)
      .split(' ')
      .forEach((cssClass) => {
        if (cssClass) row.classList.add(cssClass);
      });
  if (options.subject) {
    row.dataset.sujet = options.subject;
    row.style.setProperty('--rk-sujet', 'var(--' + (options.tint || 'rk-bleu') + ')');
  }
  if (options.photo) {
    const frame = el('i', 'rk-li-photo');
    frame.appendChild(options.photo);
    row.appendChild(frame);
  } else if (picture != null) {
    const iconBox = el('i', 'rk-li-pic');
    iconBox.appendChild(picture.nodeType ? picture : createIcon(picture));
    if (options.logo) iconBox.classList.add('rk-a-logo');
    row.appendChild(iconBox);
  }
  if (options.kicker) textBox.appendChild(el('span', 'rk-li-kicker', options.kicker));
  if (options.href) textBox.appendChild(rkRowLink(options.href, title));
  else if (title && title.nodeType) textBox.appendChild(title);
  else textBox.appendChild(el('b', null, title));
  if (subtitle) textBox.appendChild(subtitle.nodeType ? subtitle : el('small', null, subtitle));
  if (options.body) {
    (options.body.forEach ? options.body : [options.body]).forEach((node) => {
      if (node) textBox.appendChild(node);
    });
  }
  row.appendChild(textBox);
  if (trailing) {
    const trailingBox = el('div', 'rk-li-dr');
    (trailing.forEach ? trailing : [trailing]).forEach((node) => {
      if (node) trailingBox.appendChild(node);
    });
    row.appendChild(trailingBox);
  }
  if (options.href) row.classList.add('ouvrable');
  if (onOpen) rkMakeFocusableAction(row, onOpen);
  if (options.tone) {
    row.dataset.ton = options.tone;
    rkStatusDot(row);
  }
  return row;
}
/**
 * The title of a row that opens an address: a true link, stretched over the row by the stylesheet,
 * so that a middle click or a long press works anywhere on it.
 *
 * @param {string} href
 * @param {string} title
 * @returns {HTMLElement}
 */
function rkRowLink(href, title) {
  const heading = el('b');
  const link = el('a', 'rk-li-link', title);
  link.href = href;
  link.target = '_blank';
  link.rel = 'noopener';
  heading.appendChild(link);
  return heading;
}
/**
 * The action of a list row: one round pictogram on the right of the text, its name in `title` and
 * `aria-label`. Never a labelled button under the text, which makes the row taller.
 *
 * @param {string} name - what the button does, read by a screen reader
 * @param {{icon?: string, domain?: string, href?: string, onClick?: Function}} options - see
 *   `rkButton`; `domain` shows a brand's logo in place of the pictogram
 * @returns {HTMLElement}
 */
function rkRowAction(name, options) {
  const button = rkButton('', {
    ...options,
    target: options.href ? '_blank' : undefined,
    round: true,
    mini: true,
    ariaLabel: name,
  });
  button.classList.add('rk-li-act');
  button.title = name;
  return button;
}
/**
 * The state of a row: a small dot placed before its title, never on the pictogram.
 *
 * @param {HTMLElement} row - a row built by rkListRow
 * @returns {HTMLElement} the same row
 */
function rkStatusDot(row) {
  const titleEl = row.querySelector('.rk-li-tx b');
  if (titleEl && !titleEl.querySelector('.rk-lc-etat'))
    titleEl.insertBefore(el('i', 'rk-lc-etat'), titleEl.firstChild);
  return row;
}
/**
 * Makes an element a button for the mouse and the keyboard (Enter, Space), with a chevron on a list
 * row.
 *
 * @param {HTMLElement} node
 * @param {Function} onOpen
 * @returns {HTMLElement} the same node
 */
function rkMakeFocusableAction(node, onOpen) {
  node.classList.add('ouvrable');
  if (node.classList.contains('rk-li') && !node.querySelector('.rk-li-chev'))
    node.appendChild(createIcon('chevron', 'rk-li-chev'));
  node.tabIndex = 0;
  node.setAttribute('role', 'button');
  node.onclick = onOpen;
  node.onkeydown = (event) => {
    if (event.target === node && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      onOpen();
    }
  };
  return node;
}
/**
 * Lists side by side with a divider rule between them.
 *
 * @param {...(Node|null)} columns - the columns, from rkColumn; empty ones are skipped
 * @returns {HTMLDivElement}
 */
function rkColumns(...nodes) {
  const columns = el('div', 'rk-cols');
  nodes.forEach((node) => {
    if (node) columns.appendChild(node);
  });
  return columns;
}
/**
 * One column: a title (with an optional action on its right) above a list.
 *
 * @param {string} title
 * @param {Node} list
 * @param {Node|null} [action]
 * @returns {HTMLElement}
 */
function rkColumn(title, list, action) {
  const section = el('section', 'rk-col');
  const titleBar = el('div', 'rk-col-t');
  titleBar.appendChild(el('b', null, title));
  if (action) titleBar.appendChild(action);
  section.appendChild(titleBar);
  section.appendChild(list);
  return section;
}
/**
 * Reads the view last shown by a pager in this tab: an automatic reload keeps it, a new visit
 * starts on the first view. A blocked storage only loses the memory of the choice.
 * @param {string} storageKey
 * @returns {string|null}
 */
function rkViewPagerStored(storageKey) {
  try {
    return sessionStorage.getItem(storageKey);
  } catch (storageError) {
    return null;
  }
}

/**
 * Shows several views of the same subject in one place, with two arrows: map or figures of the
 * latest run. Every view keeps its room in the stage, so the arrows never resize the card, on a
 * phone either: a view much taller than the others is made compact in CSS. The caller places `nav`,
 * usually at the end of the card's header.
 *
 * @param {Array<PagerView>} views - at least two views, the one to arrive on first
 * @param {{storageKey: string}} options - `storageKey` keeps the shown view across page reloads
 * @returns {{nav: HTMLElement, stage: HTMLElement}}
 */
function rkViewPager(views, { storageKey }) {
  const nav = el('div', 'rk-vues-nav');
  const stage = el('div', 'rk-vues');
  const storedKey = rkViewPagerStored(storageKey);
  let current = Math.max(
    0,
    views.findIndex((view) => view.key === storedKey)
  );
  const neighbour = (step) => (current + step + views.length) % views.length;
  const arrows = rkStepButtons({
    labels: ['', ''],
    onStep: (step) => {
      current = neighbour(step);
      update();
      try {
        sessionStorage.setItem(storageKey, views[current].key);
      } catch (storageError) {}
    },
  });
  nav.append(...arrows);
  function update() {
    views.forEach(({ node }, index) => {
      node.classList.toggle('cachee', index !== current);
      node.inert = index !== current;
    });
    [-1, 1].forEach((step, index) => {
      arrows[index].setAttribute('aria-label', 'Voir ' + views[neighbour(step)].label);
    });
  }
  views.forEach(({ node }) => {
    stage.appendChild(node);
  });
  update();
  return { nav, stage };
}

/**
 * The days of a week, one look on every screen: Forme programme and Drive order week. One row per
 * day on a wide card, a strip of seven on a phone. The caller owns the nodes, because a day is a
 * button where it can be chosen and a plain list item elsewhere: a chosen item wears `choisi`, an
 * empty one `data-vide` (a button says it with `aria-pressed` and `disabled`).
 *
 * @param {HTMLElement} track - parent holding one node per day
 * @param {Array<WeekDayCell>} days - same order as the nodes
 * @returns {HTMLElement} the track
 */
function rkFillWeekDays(track, days) {
  track.classList.add('rk-seg', 'rk-week-days');
  days.forEach((day, index) => {
    const node = track.children[index];
    const icon = el('i', 'rk-week-day-ico');
    icon.appendChild(createIcon(day.icon, day.iconClass || ''));
    if (day.today) node.setAttribute('aria-current', 'date');
    node.replaceChildren(
      icon,
      el('small', null, day.day),
      el('b', null, day.num),
      el('span', null, day.label)
    );
  });
  return track;
}
