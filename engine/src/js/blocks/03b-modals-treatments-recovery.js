/* Modal sheets, pharmacy treatments and recovery blocks of the Forme and pacing screens.
   Exports rkOpenSheetModal, rkSheetRows, rkPostJson and the pacing treatments and
   recovery renderers; depends on the core components (core/) and on rkListRow, rkKpiBanner. */

/* Swipe-down closing of a sheet on phones: distances in px, speed in px per ms. */
const SWIPE_CLOSE_PX = 110;
const SWIPE_FLICK_MIN_PX = 40;
const SWIPE_FLICK_PX_PER_MS = 0.6;
const SWIPE_FADE_PX = 500;
/* The parts of a sheet that always pull it down; its content does too, at its top. */
const SHEET_GRIP_SELECTOR = '.rk-f-tete, .rk-f-poignee';
/* Fields that follow the finger by themselves (a slider, a selection). */
const SHEET_TOUCH_FIELDS = 'input, textarea, select';
const SHEET_PHONE_QUERY = '(max-width:860px)';
const SHEET_FOCUSABLE_SELECTOR =
  'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),' +
  'select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
/**
 * Closes the sheet that is already open, so that only one exists at a time (#rk-lecteur).
 * @param {boolean} [isNested] a line of that sheet opens the new one, which leads back to it
 * @returns {{ origin: Element, parent: HTMLElement|null }} What takes the focus back when the new
 *   sheet closes, and the sheet to go back to.
 */
function rkSheetClosePrevious(isNested) {
  const previous = document.getElementById('rk-lecteur');
  if (!previous) return { origin: document.activeElement, parent: null };
  if (previous.__onKey) document.removeEventListener('keydown', previous.__onKey);
  previous.__scrolled = previous.querySelector('.rk-fiche-corps').scrollTop;
  previous.remove();
  if (!isNested) rkSheetTellClosed(previous);
  return {
    origin: previous.__origin || document.activeElement,
    parent: isNested ? previous : null,
  };
}

/**
 * Tells a sheet, and those it was opened from, that they are gone for good.
 * @param {HTMLElement} overlay The sheet overlay.
 */
function rkSheetTellClosed(overlay) {
  for (let sheet = overlay; sheet; sheet = sheet.__parent) if (sheet.__onClose) sheet.__onClose();
}

/**
 * The button that leads back to the sheet this one was opened from, left as it was.
 * @param {HTMLElement} overlay The sheet on view.
 * @returns {HTMLButtonElement}
 */
function rkSheetBackButton(overlay) {
  const button = el('button', 'rk-f-back');
  button.type = 'button';
  button.setAttribute('aria-label', 'Retour');
  button.innerHTML = rkSvg(RK_GLYPHS.chevron);
  button.onclick = () => {
    const parent = overlay.__parent;
    const scrolled = parent.__scrolled;
    document.removeEventListener('keydown', overlay.__onKey);
    overlay.remove();
    if (overlay.__onClose) overlay.__onClose();
    document.body.appendChild(parent);
    document.addEventListener('keydown', parent.__onKey);
    parent.querySelector('.rk-fiche-corps').scrollTop = scrolled || 0;
    parent.querySelector('.rk-lect-pan').focus({ preventScroll: true });
  };
  return button;
}

/**
 * Sheet header: the title, its context line below in grey, the close button. No pictogram, only the
 * sender's logo on a mail (`picture`), no band: the header sits on the sheet's own surface; a
 * hairline shows only once the body scrolls.
 * @param {object} spec title, subtitle, picture, backButton, closeButton and titleId (id of the
 *   heading).
 * @returns {HTMLElement} The header.
 */
function rkSheetHeader({ title, subtitle, picture, backButton, closeButton, titleId }) {
  const head = el('header', 'rk-f-tete');
  const heading = el('h2', null, title);
  heading.id = titleId;
  const titles = el('div', 'rk-f-titres');
  titles.appendChild(heading);
  titles.appendChild(el('p', 'rk-f-contexte', String(subtitle || '')));
  if (backButton) head.appendChild(backButton);
  if (picture) head.appendChild(picture);
  head.appendChild(titles);
  head.appendChild(closeButton);
  return head;
}

/**
 * The halo of the section on screen, so that a sheet has the colours of the page it opens from.
 * @returns {string} a key of `RK_HALOS`; empty for a screen without a colour of its own
 */
function rkSheetSectionHalo() {
  const theme = briefs[dayIndex]?.themes[themeIndex];
  return (theme && (READINGS_HALOS[theme.id] || theme.id)) || '';
}

/**
 * Shows the header's hairline only while the body is scrolled, so that a sheet at rest reads as
 * one surface and a scrolled one still separates its title from the content passing under it.
 * @param {HTMLElement} panel The sheet panel.
 * @param {HTMLElement} body The scrolling body of the sheet.
 */
function rkSheetBindScrollEdge(panel, body) {
  body.addEventListener(
    'scroll',
    () => {
      panel.classList.toggle('rk-f-defile', body.scrollTop > 0);
    },
    { passive: true }
  );
}

/**
 * Removes the sheet, restores the page and gives the focus back to what opened it.
 * @param {HTMLElement} overlay The sheet overlay.
 * @param {function(KeyboardEvent): void} onKey The keydown handler to unregister.
 */
function rkSheetDismiss(overlay, onKey) {
  overlay.remove();
  document.body.classList.remove('rk-lect-ouvert');
  document.removeEventListener('keydown', onKey);
  rkSheetTellClosed(overlay);
  const origin = overlay.__origin;
  if (origin && origin.isConnected && origin.focus && !document.getElementById('rk-lecteur'))
    try {
      origin.focus({ preventScroll: true });
    } catch (error) {}
}

/**
 * Keeps Tab inside the sheet: wraps from the last control to the first and back.
 * @param {KeyboardEvent} event The Tab key event.
 * @param {HTMLElement} panel The sheet panel.
 */
function rkSheetTrapTab(event, panel) {
  const focusables = [].slice
    .call(panel.querySelectorAll(SHEET_FOCUSABLE_SELECTOR))
    .filter((n) => n.offsetParent !== null || n === document.activeElement);
  if (!focusables.length) {
    event.preventDefault();
    panel.focus();
    return;
  }
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  const active = document.activeElement;
  if (!panel.contains(active) || active === panel) {
    event.preventDefault();
    (event.shiftKey ? last : first).focus();
  } else if (event.shiftKey && active === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}

/**
 * Keyboard handling of an open sheet: Esc closes (unless a viewer is on top), Tab is trapped.
 * @param {KeyboardEvent} event The key event.
 * @param {object} sheet panel, options and dismiss of the sheet.
 */
function rkSheetOnKey(event, { panel, options, dismiss }) {
  if (event.key === 'Escape') {
    if (document.querySelector('.tk-visu')) return;
    dismiss();
    return;
  }
  if (options.onKeyDown) options.onKeyDown(event);
  if (event.key === 'Tab') rkSheetTrapTab(event, panel);
}

/**
 * Whether a finger put here pulls the sheet: the header always, everything else while the content
 * is at its top, except a field and what scrolls by itself inside the content (a diagram, a long
 * list).
 * @param {Element} target
 * @param {HTMLElement} body the scrolling body of the sheet
 * @returns {boolean}
 */
function rkSheetIsGrip(target, body) {
  if (target.closest(SHEET_GRIP_SELECTOR)) return true;
  if (body.scrollTop > 0 || target.closest(SHEET_TOUCH_FIELDS)) return false;
  for (let node = target; node && node !== body; node = node.parentElement)
    if (rkSheetScrolls(node, 'Y')) return false;
  return true;
}

/**
 * Whether an element scrolls along an axis.
 * @param {Element} node
 * @param {'X'|'Y'} axis
 * @returns {boolean}
 */
function rkSheetScrolls(node, axis) {
  const hasRoom =
    axis === 'Y' ? node.scrollHeight > node.clientHeight : node.scrollWidth > node.clientWidth;
  return hasRoom && /auto|scroll/.test(getComputedStyle(node)['overflow' + axis]);
}

/**
 * Whether something between the touched element and the overlay can scroll.
 * @param {Element} target
 * @param {HTMLElement} overlay
 * @returns {boolean}
 */
function rkSheetCanScroll(target, overlay) {
  for (let node = target; node && node !== overlay; node = node.parentElement)
    if (rkSheetScrolls(node, 'Y') || rkSheetScrolls(node, 'X')) return true;
  return false;
}

/**
 * Keeps the page still under an open sheet: a finger on a part that does not scroll (backdrop,
 * header, footer, a short content) moved the page behind on the iPhone.
 * @param {HTMLElement} overlay
 */
function rkSheetHoldPage(overlay) {
  let isHeld = false;
  overlay.addEventListener(
    'touchstart',
    ({ target }) => {
      isHeld = !target.closest(SHEET_TOUCH_FIELDS) && !rkSheetCanScroll(target, overlay);
    },
    { passive: true }
  );
  overlay.addEventListener(
    'touchmove',
    (event) => {
      if (isHeld && event.touches.length === 1 && event.cancelable) event.preventDefault();
    },
    { passive: false }
  );
}

/**
 * Swipe down (phone), from the header or from the content at its top (`rkSheetIsGrip`).
 * The first movement decides: upwards or sideways, the finger scrolls or turns the page instead;
 * so does a second finger, or a row that is being dragged.
 * Past 110 px or on a fast flick, the sheet closes, otherwise it snaps back.
 * @param {object} sheet panel, body, overlay and dismiss of the sheet.
 */
function rkSheetBindSwipe({ panel, body, overlay, dismiss }) {
  let startX = 0;
  let startY = null;
  let deltaY = 0;
  let startTime = 0;
  const phoneQuery = window.matchMedia && window.matchMedia(SHEET_PHONE_QUERY);
  panel.addEventListener(
    'touchstart',
    (event) => {
      if (!phoneQuery.matches || event.touches.length !== 1) return;
      if (!rkSheetIsGrip(event.target, body)) return;
      startX = event.touches[0].clientX;
      startY = event.touches[0].clientY;
      deltaY = 0;
      startTime = Date.now();
    },
    { passive: true }
  );
  panel.addEventListener(
    'touchmove',
    (event) => {
      if (startY == null) return;
      const [{ clientX, clientY }] = event.touches;
      const isPulling = deltaY > 0;
      const isTaken = event.touches.length !== 1 || event.defaultPrevented;
      deltaY = Math.max(0, clientY - startY);
      if (!isPulling && (isTaken || deltaY <= Math.abs(clientX - startX))) {
        startY = null;
        return;
      }
      panel.style.transition = 'none';
      if (event.cancelable) event.preventDefault();
      panel.style.transform = 'translateY(' + deltaY + 'px)';
      overlay.style.setProperty('--rk-f-voile', String(Math.max(0, 1 - deltaY / SWIPE_FADE_PX)));
    },
    { passive: false }
  );
  panel.addEventListener(
    'touchend',
    () => {
      if (startY == null) return;
      const isFast = deltaY / Math.max(1, Date.now() - startTime) > SWIPE_FLICK_PX_PER_MS;
      startY = null;
      panel.style.transition = '';
      if (deltaY > SWIPE_CLOSE_PX || (isFast && deltaY > SWIPE_FLICK_MIN_PX)) {
        dismiss();
      } else {
        panel.style.transform = '';
        overlay.style.removeProperty('--rk-f-voile');
      }
      deltaY = 0;
    },
    { passive: true }
  );
}

/**
 * Detail sheet, redesigned as a mobile-app-style bottom sheet: on phone it slides up from the
 * bottom (handle, rounded corners, dimmed backdrop, swipe down to close), on wide screens it's a
 * centred dialog; same header everywhere (title, grey context line below, round close button),
 * optional summary (`summary`), optional sticky footer (`footer`); the sheet fits its content
 * height (up to 90 % of the screen, then the body scrolls). role=dialog, aria-modal, focus trapped
 * then restored to the triggering element, Esc closes. One sheet at a time (#rk-lecteur):
 * learnOpenReader and section context go through here. The overlay keeps `__close` (closes the
 * sheet) and `__onKey` (its keydown handler) for the code that closes it from outside.
 * @param {SheetOptions} options Title, breadcrumb, content and optional parts of the sheet.
 */
function rkOpenSheetModal(options) {
  const { title, subtitle, picture, fill } = options;
  const { origin, parent } = rkSheetClosePrevious(options.nested);
  const overlay = el(
    'div',
    'rk-lecteur rk-fiche' + (options.className ? ' ' + options.className : '')
  );
  overlay.id = 'rk-lecteur';
  overlay.__origin = origin;
  overlay.__parent = parent;
  overlay.__onClose = options.onClose;
  const panel = el('article', 'rk-lect-pan');
  const titleId = 'rk-f-t' + Date.now();
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-modal', 'true');
  panel.setAttribute('aria-labelledby', titleId);
  panel.tabIndex = -1;
  const closeButton = rkCrossButton('Fermer', () => dismiss());
  panel.appendChild(el('i', 'rk-f-poignee'));
  const backButton = parent && rkSheetBackButton(overlay);
  panel.appendChild(rkSheetHeader({ title, subtitle, picture, backButton, closeButton, titleId }));
  rkPaintHalo(panel, options.halo || rkSheetSectionHalo());
  const body = el('div', 'rk-fiche-corps');
  overlay.appendChild(panel);
  panel.appendChild(body);
  const dismiss = () => rkSheetDismiss(overlay, onKey);
  const onKey = (event) => rkSheetOnKey(event, { panel, options, dismiss });
  if (options.summary) {
    options.summary.classList.add('rk-f-resume');
    body.appendChild(options.summary);
  }
  const area = el('div', 'rk-f-zone');
  body.appendChild(area);
  fill(area, dismiss);
  if (options.footer) {
    const footerNode =
      typeof options.footer === 'function' ? options.footer(dismiss) : options.footer;
    if (footerNode) {
      const footerEl =
        footerNode instanceof HTMLElement && footerNode.tagName === 'FOOTER'
          ? footerNode
          : el('footer', 'rk-f-pied');
      if (footerEl !== footerNode) footerEl.appendChild(footerNode);
      else footerEl.classList.add('rk-f-pied');
      panel.appendChild(footerEl);
    }
  }
  document.body.appendChild(overlay);
  document.body.classList.add('rk-lect-ouvert');
  overlay.onclick = (event) => {
    if (event.target === overlay) dismiss();
  };
  document.addEventListener('keydown', onKey);
  overlay.__onKey = onKey;
  overlay.__close = dismiss;
  rkSheetBindSwipe({ panel, body, overlay, dismiss });
  rkSheetHoldPage(overlay);
  rkSheetBindScrollEdge(panel, body);
  panel.focus({ preventScroll: true });
}

const RK_BUDGET_CAT_COLORS = [
  { pattern: /alimentation/i, label: 'Alimentation', color: 'cat-4' },
  { pattern: /logement/i, label: 'Logement', color: 'serie-3' },
  { pattern: /transport|voyage/i, label: 'Transports et voyages', color: 'cat-2' },
  { pattern: /car/i, label: 'Voiture', color: 'cat-2' },
  { pattern: /abonnement/i, label: 'Abonnements', color: 'cat-1' },
  { pattern: /sant[ée]/i, label: 'Santé et bien-être', color: 'marche' },
  { pattern: /sortie|loisir/i, label: 'Sorties et loisirs', color: 'sommeil' },
  { pattern: /shopping/i, label: 'Shopping', color: 'rk-rose' },
  { pattern: /hors budget/i, label: 'Hors budget', color: 'rk-hors-budget' },
  { pattern: /charge.? fixe/i, label: 'Charges fixes', color: 'cat-2' },
  { pattern: /banque/i, label: 'Banque', color: 'serie-1' },
  {
    pattern: /[ée]pargne/i,
    label: ('Épargne ' + RK_OWNER.banques.placements).trim(),
    color: 'serie-3',
  },
  { pattern: /\bpro\b/i, label: 'Pro', color: 'texte-3' },
];
/* The top grid of a sheet holds four short values, or two; a single one goes to the list. */
const SHEET_GRID_MAX_CELLS = 4;
const SHEET_GRID_PAIR_CELLS = 2;
const SHEET_GRID_SHORT_CHARS = 28;
/* Rows with a long sentence, multiple lines, or a command stack full-width under their label
   with left-aligned text; shorter rows keep their value (and optional icon) right-aligned. */
const SHEET_VALUE_LONG_CHARS = 40;
/* A shell command or a repository path inside a row's text. It starts on a known program (ssh only
   before a host name, so « ssh depuis la maison » stays prose) or a path, and stops where the French
   sentence resumes. */
const SHEET_COMMAND_START = [
  'ssh (?=\\S*-)',
  '(?:sudo|launchctl|tail|cat|deploy-status|installer\\.sh|apply\\.py) ',
  '(?:server|mac|home/Library)/(?=\\w)',
  '~?/[\\w.-]+/',
].join('|');
const SHEET_COMMAND_END = '$| ;| :| \\(|, | (?:ou|et|sur|puis|pour) |\\.$';
const SHEET_COMMAND = new RegExp(
  `(?<=^|[\\s(])(?:${SHEET_COMMAND_START}).*?(?=${SHEET_COMMAND_END})`,
  'g'
);

/**
 * Budget-category chip (coloured circle and name) for a "Budget"/"Catégorie" row.
 * @param {string} label Row label.
 * @param {*} value Row value; only text is matched.
 * @returns {HTMLElement|null} The chip, null when the row is not a known category.
 */
function rkSheetCategoryNode(label, value) {
  if (typeof value !== 'string' || typeof bankCircle !== 'function') return null;
  if (rkSheetIsLong(value)) return null;
  if (!/^(budget|cat[ée]gorie)/i.test(String(label || '').trim())) return null;
  for (const { pattern, label: name, color } of RK_BUDGET_CAT_COLORS) {
    if (pattern.test(value)) {
      const span = el('span', 'rk-f-cat');
      span.appendChild(bankCircle(name, color, 'rk-f-cat-ic'));
      span.appendChild(document.createTextNode(value));
      return span;
    }
  }
  return null;
}

/**
 * Splits a row's text into prose and commands, so a command to copy never reads as a sentence.
 * @param {string} text Row value.
 * @returns {Array<{text: string, code: boolean}>} The parts in order; joined, they give the text.
 */
function rkSheetTextParts(text) {
  const parts = [];
  let done = 0;
  for (const match of text.matchAll(SHEET_COMMAND)) {
    let command = match[0];
    // The parenthesis that closes the sentence around a command is not part of it.
    while (command.endsWith(')') && command.split(')').length > command.split('(').length)
      command = command.slice(0, -1);
    if (match.index > done) parts.push({ text: text.slice(done, match.index), code: false });
    parts.push({ text: command, code: true });
    done = match.index + command.length;
  }
  if (done < text.length) parts.push({ text: text.slice(done), code: false });
  return parts;
}

/**
 * Puts a sheet row value (text, node or category chip) into its container.
 * @param {HTMLElement} target Container.
 * @param {string} label Row label.
 * @param {string|Node} value Row value.
 */
function rkSheetFillValue(target, label, value) {
  const categoryNode = rkSheetCategoryNode(label, value);
  if (categoryNode) target.appendChild(categoryNode);
  else if (value.nodeType) target.appendChild(value);
  else
    rkSheetTextParts(String(value)).forEach((part) => {
      target.appendChild(
        part.code ? el('code', 'rk-f-cmd', part.text) : document.createTextNode(part.text)
      );
    });
}

/**
 * Whether a row value is short enough to sit in the top grid of cells.
 * @param {string|Node} value Row value.
 * @returns {boolean} True for short text or a status badge.
 */
function rkSheetIsShort(value) {
  if (value && value.nodeType)
    return (
      value.classList &&
      (value.classList.contains('rk-etat') || value.classList.contains('rk-ecart'))
    );
  const text = String(value);
  return text.length <= SHEET_GRID_SHORT_CHARS && text.indexOf('\n') < 0;
}

/**
 * Whether a row value is a long sentence, multi-line text, or contains a command, in which case
 * the row stacks full-width under its label with left-aligned text.
 * @param {string|Node} value Row value.
 * @returns {boolean} True when the row should stack full-width.
 */
function rkSheetIsLong(value) {
  const text = value && value.nodeType ? String(value.textContent || '') : String(value);
  if (text.length > SHEET_VALUE_LONG_CHARS || text.indexOf('\n') >= 0) return true;
  return !(value && value.nodeType) && rkSheetTextParts(text).some((part) => part.code);
}

/**
 * Makes a label/value row open something: a chevron after its value, click and keyboard.
 * @param {HTMLElement} pairRow The row of the list.
 * @param {function(): void} onOpen What the row opens.
 */
function rkSheetBindRow(pairRow, onOpen) {
  pairRow.lastElementChild.appendChild(createIcon('chevron', 'rk-f-chev'));
  rkMakeFocusableAction(pairRow, onOpen);
}

/**
 * Renders label/value rows in a sheet: the first short values as a grid, the rest as a list. A row
 * with `onOpen` always goes to the list, where its chevron shows it opens.
 * @param {HTMLElement} sheetArea Sheet area.
 * @param {Array<SheetRow|null>} rows Rows; null rows and rows without a value are skipped.
 * @param {{ list?: boolean }} [options] `list`: every row in the list, none in the grid.
 */
function rkSheetRows(sheetArea, rows, options = {}) {
  const valid = (rows || []).filter((row) => row && row.value);
  if (!valid.length) return;
  let shortCount = 0;
  while (
    !options.list &&
    shortCount < valid.length &&
    shortCount < SHEET_GRID_MAX_CELLS &&
    !valid[shortCount].onOpen &&
    rkSheetIsShort(valid[shortCount].value)
  )
    shortCount++;
  const gridCount =
    shortCount >= SHEET_GRID_MAX_CELLS
      ? SHEET_GRID_MAX_CELLS
      : shortCount >= SHEET_GRID_PAIR_CELLS
        ? SHEET_GRID_PAIR_CELLS
        : 0;
  if (gridCount) {
    const grid = el('div', 'rk-f-grid');
    valid.slice(0, gridCount).forEach(({ label, value }) => {
      const cell = el('div', 'rk-f-cell');
      cell.appendChild(el('small', null, label));
      const valueEl = el('div', 'rk-f-val');
      rkSheetFillValue(valueEl, label, value);
      cell.appendChild(valueEl);
      grid.appendChild(cell);
    });
    sheetArea.appendChild(grid);
  }
  const rest = valid.slice(gridCount);
  if (rest.length) {
    const definitions = el('dl', 'rk-fiche-dl');
    rest.forEach(({ label, value, onOpen }) => {
      const pairRow = el('div', rkSheetIsLong(value) ? 'rk-f-kv rk-f-long' : 'rk-f-kv');
      pairRow.appendChild(el('dt', null, label));
      const valueEl = el('dd');
      rkSheetFillValue(valueEl, label, value);
      pairRow.appendChild(valueEl);
      if (onOpen) rkSheetBindRow(pairRow, onOpen);
      definitions.appendChild(pairRow);
    });
    sheetArea.appendChild(definitions);
  }
}

/**
 * POSTs JSON to the page server and reports the result in a small status element.
 * @param {PostJsonOptions} request Route, body, status element and success callback.
 */
function rkPostJson({ url, body, statusEl, onSuccess, onError }) {
  const refuse = (message) => {
    statusEl.textContent = message;
    if (onError) onError();
  };
  statusEl.textContent = '…';
  fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
    .then((response) => response.json().then((result) => ({ ok: response.ok, result })))
    .then(({ ok, result }) => {
      if (ok && result.ok) {
        statusEl.textContent = '✓ Enregistré, la page se met à jour d’elle-même';
        if (onSuccess) onSuccess(result);
      } else refuse((result && result.erreur) || 'Pas enregistré');
    })
    .catch(() => refuse('Serveur injoignable, réessaie'));
}

/* Keep stocks and prescriptions visible alongside the refill deadline and reminders. */
const TREATMENT_STOCK_MAX = 2000;
const TREATMENT_PER_DAY_MAX = 30;
const TREATMENT_BOX_FRACTIONS = [
  { label: 'Neuve', fraction: 1 },
  { label: '¾', fraction: 0.75 },
  { label: '½', fraction: 0.5 },
  { label: '¼', fraction: 0.25 },
  { label: 'Presque vide', fraction: 0.1 },
];
const TREATMENT_BOX_DAYS_PER_WEEK = 7;

/**
 * Days of reserve left of a treatment, counted until the day before the last intake.
 * @param {object} med Treatment wire entry (reste, jours).
 * @returns {number|null} Days, null when unknown.
 */
function pacingMedDaysLeft(med) {
  return med.reste === 0 ? 0 : med.jours == null ? null : Math.max(0, med.jours - 1);
}

/**
 * "5 jours" text of a reserve.
 * @param {object} med Treatment wire entry (estime).
 * @param {number} days Days left.
 * @returns {string} The text.
 */
function pacingMedDaysText(med, days) {
  return days + ' jour' + (days > 1 ? 's' : '');
}

/**
 * Treatments that the pharmacy header is about.
 * @param {object} head The `tete` wire block (ids).
 * @param {Array<object>} meds All treatments.
 * @returns {Array<object>} The affected treatments.
 */
function pacingAffectedMeds(head, meds) {
  return meds.filter((med) => (head.ids || []).indexOf(med.id) >= 0);
}

/**
 * Phone link of the pharmacy as a sleek glass pill button.
 * @param {object} pharmacy The `pharmacie` wire block (tel, nom).
 * @returns {HTMLElement} The call action element.
 */
function pacingPharmacyPhone(pharmacy) {
  const link = rkButton('Appeler', {
    ariaLabel: 'Appeler ' + pharmacy.nom + ' au ' + pharmacy.tel,
    href: 'tel:' + pharmacy.tel.replace(/\s/g, ''),
  });
  link.classList.add('tr-tel-btn');
  link.title = pharmacy.nom + ' · ' + pharmacy.tel;
  return link;
}

/**
 * Keep the call action in the frame even when no refill is due; with a refill it sits on the
 * deadline row instead.
 */
function pacingPharmacyHeader(frame, block) {
  const header = frame.querySelector('.rk-cadre-t');
  if (!header) return;
  header.querySelector('b').textContent = 'Pharmacie';
  if (block.pharmacie?.tel && !block.tete) header.appendChild(pacingPharmacyPhone(block.pharmacie));
}

/**
 * Refill deadline and affected medicines, with the original detail sheet.
 * @param {object} block The treatments block (tete, meds, pharmacie).
 * @param {function(object): void} openAlert Opens the sheet of an alert.
 * @returns {HTMLElement} The header row.
 */
function pacingTreatmentsPharmacyRow(block, openAlert) {
  const head = block.tete;
  const meds = block.meds || [];
  const topRow = el('div', 'haut');
  topRow.dataset.ton = head.ton;
  const textBox = el('div', 'tx');
  textBox.appendChild(el('b', null, head.titre));
  textBox.appendChild(
    el(
      'span',
      null,
      pacingAffectedMeds(head, meds)
        .map((med) => med.court)
        .join(' · ')
    )
  );
  rkMakeFocusableAction(textBox, () => {
    openAlert({
      titre: head.fiche,
      sous: pacingAffectedMeds(head, meds)
        .map((med) => med.court)
        .join(' · '),
      texte: head.texte,
      pharmacie: true,
    });
  });
  topRow.appendChild(textBox);
  if (block.pharmacie?.tel) topRow.appendChild(pacingPharmacyPhone(block.pharmacie));
  return topRow;
}

/**
 * One cell of the treatments card: its pictogram in its colour, the days left as the figure, and
 * the concise end date without repeated filler text.
 * @param {object} med Treatment wire entry.
 * @returns {object} Cell for the treatments card.
 */
function pacingMedCell(med) {
  const days = pacingMedDaysLeft(med);
  return {
    libelle: med.court,
    valeur:
      med.affiche ||
      (days == null ? 'À saisir' : med.reste === 0 ? 'Plus rien' : pacingMedDaysText(med, days)),
    note: days == null ? '' : rkShortDate(med.dernier),
    ico: 'rk-pilule',
    teinte: med.teinte || 'rk-bleu',
    sans_visuel: true,
  };
}

/**
 * A flat stock row keeps the last dose date next to the number of days left.
 * @param {object} med Treatment wire entry.
 * @param {function(object): void} openMed Opens the sheet of the treatment.
 * @returns {HTMLElement} The treatment row/tile element.
 */
function pacingMedItem(med, openMed) {
  const cell = pacingMedCell(med);
  const weekday = /^(lun|mar|mer|jeu|ven|sam|dim)\.\s+/i;
  const row = rkListRow({
    picture: cell.ico,
    subject: 'medicament',
    tint: cell.teinte,
    title: cell.libelle,
    trailing: [
      cell.note ? el('small', 'tr-med-date', cell.note.replace(weekday, '')) : null,
      el('span', 'tr-med-val', cell.valeur),
    ],
    onOpen: () => openMed(med),
  });
  if (med.etat === 'urgent' || med.etat === 'pharmacie') row.dataset.etat = med.etat;
  return row;
}

/**
 * Stocks in the same order as the treatment store.
 * @param {Array<object>} meds Treatments, at least one.
 * @param {function(object): void} openMed Opens the sheet of a treatment.
 * @returns {HTMLElement} The treatments list.
 */
function pacingTreatmentsBanner(meds, openMed) {
  const list = el('ul', 'rk-liste');
  meds.forEach((med) => {
    list.appendChild(pacingMedItem(med, openMed));
  });
  return list;
}

/**
 * Round checkbox of a reminder, same cell as « Rappels » on the home screen: ticking it posts
 * the state and undoes it on failure.
 * @param {object} alert The alert wire entry (rappel, fait).
 * @param {{element: HTMLElement|null}} rowRef Holder of the alert's row, filled once it exists.
 * @returns {HTMLInputElement} The checkbox.
 */
function pacingReminderCheckbox(alert, rowRef) {
  const checkbox = el('input', 'tr-case');
  checkbox.type = 'checkbox';
  checkbox.checked = !!alert.fait;
  checkbox.setAttribute('aria-label', 'Marquer comme fait');
  checkbox.onclick = (event) => {
    event.stopPropagation();
  };
  checkbox.onchange = () => {
    const checked = checkbox.checked;
    const row = rowRef.element;
    if (checked) row.dataset.fait = '1';
    else delete row.dataset.fait;
    fetch('/treatments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ rappel: alert.rappel, fait: checked }),
    })
      .then((response) => {
        if (!response.ok) throw response;
      })
      .catch(() => {
        checkbox.checked = !checked;
        if (checked) delete row.dataset.fait;
        else row.dataset.fait = '1';
      });
  };
  return checkbox;
}

/**
 * One « À faire » row, with a status dot on the pictogram for a prescription to renew.
 * @param {object} alert The alert wire entry.
 * @param {boolean} onServer True when the page is served by the server (reminders can be ticked).
 * @param {function(object): void} openAlert Opens the sheet of an alert.
 * @returns {HTMLElement} The row.
 */
function pacingAlertRow(alert, onServer, openAlert) {
  const rowRef = { element: null };
  const aside = alert.rappel && onServer ? pacingReminderCheckbox(alert, rowRef) : null;
  const row = rkListRow({
    picture: alert.icone || 'activite',
    title: alert.titre,
    subtitle: alert.sous,
    trailing: aside,
    onOpen: () => {
      openAlert(alert);
    },
    tone:
      !alert.rappel && (alert.ton === 'urgent' || alert.ton === 'bientot')
        ? alert.ton === 'urgent'
          ? 'mauvais'
          : 'alerte'
        : null,
  });
  rowRef.element = row;
  if (alert.fait) row.dataset.fait = '1';
  return row;
}

/**
 * The « À faire » column.
 * @param {Array<object>} alerts Alert wire entries, at least one.
 * @param {boolean} onServer True when reminders can be ticked.
 * @param {function(object): void} openAlert Opens the sheet of an alert.
 * @returns {HTMLElement} The column.
 */
function pacingAlertsColumn(alerts, onServer, openAlert) {
  const alertsEl = el('div', 'tr-af');
  const alertTitle = el('div', 'rk-col-t');
  const alertList = el('ul', 'rk-liste' + (alerts.length > 1 ? ' deux' : ''));
  alertTitle.appendChild(el('b', null, 'À faire'));
  alertsEl.appendChild(alertTitle);
  alerts.forEach((alert) => {
    alertList.appendChild(pacingAlertRow(alert, onServer, openAlert));
  });
  alertsEl.appendChild(alertList);
  return alertsEl;
}

/**
 * Rows of a prescription sheet.
 * @param {object} prescription Prescription wire entry.
 * @returns {Array<SheetRow>} The sheet rows.
 */
function pacingPrescriptionRows(prescription) {
  return [
    { label: 'Service', value: prescription.role },
    {
      label: 'Ordonnance',
      value: prescription.date_complete
        ? 'du ' + prescription.date_complete + ' · ' + prescription.detail
        : null,
    },
    { label: 'Traitements', value: (prescription.traitements || []).join(', ') },
    {
      label: 'Délivrance',
      value: prescription.total
        ? prescription.delivrance_n +
          'e sur ' +
          prescription.total +
          ', ' +
          prescription.delivrances_restantes +
          ' restante' +
          (prescription.delivrances_restantes > 1 ? 's' : '')
        : null,
    },
    { label: 'Valable', value: 'jusqu’au ' + prescription.fin_txt },
    { label: 'Médecin', value: 'rendez-vous à prendre dès le ' + prescription.medecin_txt },
  ];
}

/**
 * Sheet of a prescription.
 * @param {object} prescription Prescription wire entry.
 */
function pacingPrescriptionSheet(prescription) {
  rkOpenSheetModal({
    title: prescription.prescripteur,
    subtitle: 'Ordonnance',
    fill: (sheetArea) => {
      rkSheetRows(sheetArea, pacingPrescriptionRows(prescription));
    },
  });
}

/**
 * One prescription row: prescriber, treatments and end date, a badge when it is to be renewed
 * or has expired, so that a renewal is never missed; its sheet on click.
 * @param {object} prescription Prescription wire entry.
 * @returns {HTMLElement} The row.
 */
function pacingPrescriptionRow(prescription) {
  const aside = prescription.a_renouveler
    ? rkStatusBadge(
        prescription.expiree ? 'Expirée' : 'À renouveler',
        prescription.expiree ? 'rouge' : 'ambre'
      )
    : null;
  return rkListRow({
    picture: 'rk-ordo',
    title: prescription.prescripteur,
    subtitle: (prescription.traitements || []).join(' · '),
    trailing: aside,
    onOpen: () => {
      pacingPrescriptionSheet(prescription);
    },
  });
}

/**
 * One row per prescription, with its own sheet.
 * @param {Array<object>} prescriptions Prescription wire entries, at least one.
 * @returns {HTMLElement} The prescriptions section.
 */
function pacingPrescriptionsList(prescriptions) {
  const details = el('section', 'tr-ords');
  const list = el('ul', 'rk-liste');
  prescriptions.forEach((prescription) => {
    list.appendChild(pacingPrescriptionRow(prescription));
  });
  details.appendChild(list);
  return details;
}

/**
 * Footer buttons of a treatment alert sheet: call the pharmacy and/or write to the contact mail.
 * @param {object} alert The alert wire entry.
 * @param {object} block The treatments block (pharmacie).
 * @returns {DocumentFragment|null} Footer buttons, or null when the alert has no action.
 */
function pacingAlertFooter(alert, block) {
  const hasPhone = !!(alert.pharmacie && block.pharmacie && block.pharmacie.tel);
  if (!hasPhone && !alert.mail) return null;
  const actions = document.createDocumentFragment();
  if (alert.mail) actions.appendChild(rkButton(alert.mail, { href: 'mailto:' + alert.mail }));
  if (hasPhone)
    actions.appendChild(
      rkButton('Appeler ' + block.pharmacie.nom + ' · ' + block.pharmacie.tel, {
        primary: true,
        href: 'tel:' + block.pharmacie.tel.replace(/\s/g, ''),
      })
    );
  return actions;
}

/**
 * Sheet of an alert; the dossier alert opens the full pacing dossier instead.
 * @param {object} alert The alert wire entry.
 * @param {object} block The treatments block (pharmacie).
 */
function pacingAlertSheet(alert, block) {
  if (alert.dossier && PACING_FOLDER_DATA) return openFullPacingDossier(PACING_FOLDER_DATA);
  rkOpenSheetModal({
    title: alert.titre,
    subtitle: alert.sous,
    footer: pacingAlertFooter(alert, block),
    fill: (sheetArea) => {
      (alert.texte || []).forEach((paragraph) => {
        if (paragraph) sheetArea.appendChild(el('p', null, paragraph));
      });
    },
  });
}

/**
 * Stock line of a treatment sheet: tablets left, fraction of a box, or estimated end.
 * @param {object} med Treatment wire entry.
 * @returns {string} The text.
 */
function pacingMedStockText(med) {
  if (med.reste != null)
    return med.reste
      ? String(med.reste).replace('.', ',') +
          ' ' +
          med.unite +
          (med.reste > 1 ? 's' : '') +
          (med.dernier_txt ? ', dernière prise ' + med.dernier_txt : '')
      : 'plus rien';
  if (med.fraction != null)
    return (
      'environ ' +
      med.fraction_txt +
      (med.stock_le_txt ? ' le ' + med.stock_le_txt : '') +
      ', une boîte tient à peu près ' +
      Math.round(med.boite_jours / TREATMENT_BOX_DAYS_PER_WEEK) +
      ' semaines : dernière prise vers le ' +
      med.dernier_txt
    );
  return med.fin_txt ? 'fin estimée le ' + med.fin_txt : 'inconnu';
}

/**
 * Prescription line of a treatment sheet.
 * @param {object|undefined} prescription The treatment's prescription wire entry.
 * @returns {string|null} The text, null without a prescription.
 */
function pacingMedPrescriptionText(prescription) {
  if (!prescription) return null;
  const written = [prescription.prescripteur, prescription.date_complete].filter(Boolean);
  const plural = prescription.delivrances_restantes > 1 ? 's' : '';
  const refills = prescription.total
    ? prescription.delivrances_restantes +
      ' délivrance' +
      plural +
      ' restante' +
      plural +
      ' sur ' +
      prescription.total
    : prescription.detail;
  return (
    [written.join(', '), refills].filter(Boolean).join(' · ') + ', jusqu’au ' + prescription.fin_txt
  );
}

/**
 * Rows of a treatment sheet.
 * @param {HTMLElement} sheetArea Sheet area.
 * @param {object} med Treatment wire entry.
 */
function pacingMedRows(sheetArea, med) {
  rkSheetRows(sheetArea, [
    { label: 'Dose', value: med.dose === med.posologie ? null : med.dose },
    { label: 'Posologie', value: med.posologie },
    { label: 'Stock', value: pacingMedStockText(med) },
    {
      label: 'Pharmacie',
      value:
        med.etat === 'ok'
          ? med.pharmacie_le && 'à partir du ' + med.pharmacie_le
          : med.etat === 'pharmacie'
            ? 'avant le ' + med.fin_txt
            : med.etat === 'inconnu'
              ? null
              : 'au plus vite',
    },
    {
      label: 'Préparation',
      value: med.preparation_j
        ? med.preparation_j +
          ' jours à la pharmacie' +
          (med.commander_txt ? ', à commander au plus tard le ' + med.commander_txt : '')
        : null,
    },
    { label: 'Ordonnance', value: pacingMedPrescriptionText(med.ordonnance) },
    { label: 'Fin du traitement', value: med.fin_traitement_txt },
  ]);
}

/**
 * « Où en est la boîte ? »: roughly, without counting capsules.
 * @param {object} med Treatment wire entry (id, fraction).
 * @param {boolean} onServer True when the page can post.
 * @param {HTMLElement} statusEl Status element of the sheet.
 * @returns {HTMLElement} The row of fraction buttons.
 */
function pacingMedBoxFractions(med, onServer, statusEl) {
  const partsEl = el('div', 'rk-fiche-act rk-fiche-parts');
  partsEl.appendChild(el('span', null, 'Où en est la boîte ?'));
  let saved = med.fraction;
  const choices = TREATMENT_BOX_FRACTIONS.map(({ label, fraction }) => ({
    value: fraction,
    label,
    disabled: !onServer,
  }));
  const segments = rkMiniSegments(
    choices,
    saved,
    (fraction) => {
      // pressed only once the server has kept it
      segments.update(saved);
      rkPostJson({
        url: '/treatments',
        body: { id: med.id, fraction },
        statusEl,
        onSuccess: () => {
          saved = fraction;
          segments.update(saved);
        },
      });
    },
    { label: 'Où en est la boîte ?' }
  );
  partsEl.appendChild(segments);
  partsEl.appendChild(statusEl);
  return partsEl;
}

/**
 * Stock entry form of a treatment: what is left and the intake per day (its action buttons live in
 * the sheet footer).
 * @param {object} med Treatment wire entry.
 * @param {string} formId Form id linked to the footer's submit button.
 * @param {HTMLElement} statusEl Status element of the sheet.
 * @returns {HTMLFormElement} The form.
 */
function pacingMedStockForm(med, formId, statusEl) {
  const form = el('form', 'rk-fiche-act');
  const leftLabel = el('label');
  const input = el('input');
  let perDay = null;
  form.id = formId;
  input.type = 'number';
  input.min = '0';
  input.max = String(TREATMENT_STOCK_MAX);
  if (med.saisie) input.step = 'any';
  input.inputMode = 'numeric';
  input.required = true;
  input.placeholder = med.reste != null ? String(med.reste) : '?';
  leftLabel.appendChild(document.createTextNode('Il me reste '));
  leftLabel.appendChild(input);
  leftLabel.appendChild(document.createTextNode(' ' + med.unite + 's'));
  form.appendChild(leftLabel);
  if (!med.par_jour && !med.saisie) {
    const perDayLabel = el('label');
    perDay = el('input');
    perDay.type = 'number';
    perDay.min = '1';
    perDay.max = String(TREATMENT_PER_DAY_MAX);
    perDay.inputMode = 'numeric';
    perDay.placeholder = '?';
    perDayLabel.appendChild(perDay);
    perDayLabel.appendChild(document.createTextNode(' par jour'));
    form.appendChild(perDayLabel);
  }
  form.appendChild(statusEl);
  form.onsubmit = (event) => {
    event.preventDefault();
    rkPostJson({
      url: '/treatments',
      body: {
        id: med.id,
        reste: +input.value,
        par_jour: perDay && perDay.value !== '' ? +perDay.value : null,
      },
      statusEl,
    });
  };
  return form;
}

/**
 * Footer buttons of a counted-stock treatment sheet: « Boîte neuve » on the left and « Enregistrer »
 * on the right.
 * @param {object} med Treatment wire entry.
 * @param {boolean} onServer True when the page can post.
 * @param {string} formId Form id linked to the submit button.
 * @param {HTMLElement} statusEl Status element of the sheet.
 * @returns {DocumentFragment} The footer buttons.
 */
function pacingMedStockFooter(med, onServer, formId, statusEl) {
  const actions = document.createDocumentFragment();
  if (med.saisie)
    actions.appendChild(rkButton('Modifier', { onClick: () => openMedicineForm(med) }));
  if (med.boite && med.par_jour) {
    const newBoxButton = rkButton('Boîte neuve (' + med.boite + ')', {
      disabled: !onServer,
      onClick: () => {
        rkPostJson({ url: '/treatments', body: { id: med.id, boite_neuve: true }, statusEl });
      },
    });
    actions.appendChild(newBoxButton);
  }
  const saveButton = rkButton('Enregistrer', {
    primary: true,
    type: 'submit',
    disabled: !onServer,
  });
  saveButton.setAttribute('form', formId);
  actions.appendChild(saveButton);
  return actions;
}

/**
 * Sheet of a treatment: facts, vigilance and the stock entry (with its action buttons in the
 * sheet footer when counted by unit).
 * @param {object} med Treatment wire entry.
 * @param {boolean} onServer True when the page can post.
 */
function pacingMedSheet(med, onServer) {
  const statusEl = el('span', 'st');
  const formId = 'rk-trt-stock-' + String(med.id || 'med');
  rkOpenSheetModal({
    title: med.nom,
    subtitle: med.classe,
    footer: med.boite_jours ? null : pacingMedStockFooter(med, onServer, formId, statusEl),
    fill: (sheetArea) => {
      pacingMedRows(sheetArea, med);
      if (med.vigilance) sheetArea.appendChild(el('p', 'rk-fiche-vig', med.vigilance));
      sheetArea.appendChild(
        med.boite_jours
          ? pacingMedBoxFractions(med, onServer, statusEl)
          : pacingMedStockForm(med, formId, statusEl)
      );
    },
  });
}

/**
 * Treatments and prescriptions block of the pacing programme.
 * @param {object} block The wire block (meds, tete, pharmacie, alertes, ordonnances, titre, note).
 * @returns {HTMLElement} The card.
 */
function renderPacingTreatmentsBlock(block) {
  const card = el('div', 'carte rk-pc rk-pc-palier rk-pc-trt');
  pacingHeader(card, block);
  const onServer = /^https?:$/.test(location.protocol) && !PUBLIE;
  const meds = block.meds || [];
  const prescriptions = block.ordonnances || [];
  const openAlert = (alert) => pacingAlertSheet(alert, block);
  if (block.tete) card.appendChild(pacingTreatmentsPharmacyRow(block, openAlert));
  if (block.alertes?.length)
    card.appendChild(pacingAlertsColumn(block.alertes, onServer, openAlert));
  if (meds.length || prescriptions.length) {
    const stock = el('section', 'tr-stock');
    const label =
      meds.length && prescriptions.length
        ? 'Stocks et ordonnances'
        : meds.length
          ? 'Stocks'
          : 'Ordonnances';
    const heading = el('h3', 'tr-stock-title', label);
    const renewCount = prescriptions.filter((prescription) => prescription.a_renouveler).length;
    if (renewCount) heading.appendChild(rkStatusBadge(renewCount + ' à renouveler', 'ambre'));
    stock.appendChild(heading);
    if (meds.length)
      stock.appendChild(pacingTreatmentsBanner(meds, (med) => pacingMedSheet(med, onServer)));
    if (prescriptions.length) stock.appendChild(pacingPrescriptionsList(prescriptions));
    card.appendChild(stock);
  } else if (!block.tete && !block.alertes?.length) {
    card.appendChild(rkEmptyState('Aucun traitement'));
  }
  if (block.listes && onServer) card.appendChild(medicineAddRow(block));
  return card;
}

/* Your recovery after a run. A slim header: status dot before the verdict, a short sentence, the
 track from the run to waking that closes the window (.ag-j cells from Agenda, each day its sheet).
 Then two cells matching the « Ta récupération » template (.cf-n): morning recovery index from the
 prior week to D+3 waking, and load above threshold; the prior week pale, lit from the run on,
 nothing for a future day. « À guetter » and the log on one line below. */
const RECOVERY_UNITS = {
  fc: ' bpm',
  vfc: ' ms',
  sommeil: '',
  bb: '',
  charge: '',
  symptomes: '',
  mpe: '',
};
const RECOVERY_CELLS = [
  { key: 'indice', label: 'Indice de récupération', icon: 'rk-lever', tone: 'd-energie' },
  { key: 'charge', label: 'Au-dessus du seuil', icon: 'rk-jauge', tone: 'd-charge' },
];
const RECOVERY_DEFAULT_DAYS = 4;
const RECOVERY_DEFAULT_INDEX_DAYS = 11;
const RECOVERY_DEFAULT_TODAY = 3;
const RECOVERY_DEFAULT_WINDOW_DAYS = 2;
const RECOVERY_GOOD_INDEX = 80;
const RECOVERY_INDEX_SCALE = 100;
const RECOVERY_MINI_WIDTH_MIN_PX = 120;
const RECOVERY_MINI_WIDTH_DEFAULT_PX = 180;
const RECOVERY_MINI_HEIGHT_MIN_PX = 48;
const RECOVERY_MINI_PAD_PX = 8;
const RECOVERY_SYMPTOM_BAR_LEVELS = [0.42, 0.71, 1];
/* Every mark sits in the middle of its day. */
const RECOVERY_HALF_STEP = 0.5;
/* Symptom level: three thin bars side by side, a little below the top of the frame. */
const RECOVERY_SYMPTOM_BAR_MAX_WIDTH_PX = 9;
const RECOVERY_SYMPTOM_BAR_STEP_RATIO = 0.14;
const RECOVERY_SYMPTOM_BAR_GAP_RATIO = 1.7;
const RECOVERY_SYMPTOM_BAR_HEADROOM_PX = 4;
const RECOVERY_SYMPTOM_BAR_MAX_RADIUS_PX = 2.5;
/* Rounded bar corners: a third of the bar width, capped. */
const RECOVERY_BAR_RADIUS_DIVISOR = 3;
/* Malaise round, and its tick drawn for a 15-unit radius then scaled to the round. */
const RECOVERY_MALAISE_MAX_RADIUS_PX = 14;
const RECOVERY_MALAISE_STEP_RATIO = 0.24;
const RECOVERY_MALAISE_HEIGHT_RATIO = 0.34;
const RECOVERY_TICK_DESIGN_RADIUS = 15;
const RECOVERY_TICK = {
  left: 6,
  down: 0.5,
  shortStroke: 4.2,
  longRight: 8,
  longUp: 8.4,
  width: 2.2,
};
/* Index and load bars; a morning without index but with a known night gets a grey stub. */
/** Two wide cells: the bars stay as slim as those of the five cells of « Sur la journée ». */
const RECOVERY_BAR_MAX_WIDTH_PX = 34;
const RECOVERY_LOAD_SCALE_HEADROOM_RATIO = 1.6;
const RECOVERY_STUB_HEIGHT_PX = 3;
const RECOVERY_STUB_RADIUS_PX = 1.5;
const RECOVERY_TONE_BY_STATE = { vert: 'bon', ambre: 'alerte', rouge: 'mauvais' };

/**
 * Index of "today" in the recovery track (day of the run is 0).
 * @param {object} block The recovery wire block (j_auj).
 * @param {number} [fallback] Value when the block gives none.
 * @returns {number} The index.
 */
function recoveryToday(block, fallback = RECOVERY_DEFAULT_TODAY) {
  return block.j_auj == null ? fallback : block.j_auj;
}

/**
 * Row of the recovery block by key.
 * @param {object} block The recovery wire block (lignes).
 * @param {string} key Row key (`cle`).
 * @returns {object|null} The row, null when absent.
 */
function recoveryRow(block, key) {
  return (block.lignes || []).find((line) => line.cle === key) || null;
}

/**
 * Calendar date of day D+k after the run.
 * @param {object} block The recovery wire block (jours).
 * @param {number} k Days after the run.
 * @returns {Date} The date.
 */
function recoveryDayDate(block, k) {
  const date = new Date(((block.jours || [])[0] || {}).date + 'T12:00:00');
  date.setDate(date.getDate() + k);
  return date;
}

/**
 * Symptom level of one day: three bars, filled up to the level.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec geometry ({padTop, padBottom}), cell, centerX, step and emptyClass.
 */
function recoverySymptomMark(chart, { geometry, cell, centerX, step, emptyClass }) {
  const { padTop, padBottom } = geometry;
  const barWidth = Math.min(
    RECOVERY_SYMPTOM_BAR_MAX_WIDTH_PX,
    step * RECOVERY_SYMPTOM_BAR_STEP_RATIO
  );
  const barGap = barWidth * RECOVERY_SYMPTOM_BAR_GAP_RATIO;
  RECOVERY_SYMPTOM_BAR_LEVELS.forEach((share, n) => {
    const barHeight = Math.round((padBottom - padTop - RECOVERY_SYMPTOM_BAR_HEADROOM_PX) * share);
    chart.appendChild(
      svg('rect', {
        x: (centerX + (n - 1) * barGap - barWidth / 2).toFixed(1),
        y: padBottom - barHeight,
        width: barWidth.toFixed(1),
        height: barHeight,
        rx: Math.min(
          RECOVERY_SYMPTOM_BAR_MAX_RADIUS_PX,
          barWidth / RECOVERY_BAR_RADIUS_DIVISOR
        ).toFixed(1),
        class: emptyClass || (n < cell.niv ? 'on' : 'peu'),
      })
    );
  });
}

/**
 * Malaise of one day: a round, with a tick when the day was noted without malaise.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec geometry ({padTop, padBottom}), cell, centerX, step and emptyClass.
 */
function recoveryMalaiseMark(chart, { geometry, cell, centerX, step, emptyClass }) {
  const { padTop, padBottom } = geometry;
  const radius = Math.min(
    RECOVERY_MALAISE_MAX_RADIUS_PX,
    step * RECOVERY_MALAISE_STEP_RATIO,
    (padBottom - padTop) * RECOVERY_MALAISE_HEIGHT_RATIO
  );
  const centerY = padTop + (padBottom - padTop) / 2;
  const unit = radius / RECOVERY_TICK_DESIGN_RADIUS;
  chart.appendChild(
    svg('circle', {
      cx: centerX.toFixed(1),
      cy: centerY.toFixed(1),
      r: radius.toFixed(1),
      class: emptyClass || (cell.ton === 'rouge' ? 'rouge' : 'on'),
    })
  );
  if (cell.v != null && cell.ton !== 'rouge')
    chart.appendChild(
      svg('path', {
        d:
          'M' +
          (centerX - RECOVERY_TICK.left * unit).toFixed(1) +
          ' ' +
          (centerY + RECOVERY_TICK.down * unit).toFixed(1) +
          ' l' +
          (RECOVERY_TICK.shortStroke * unit).toFixed(1) +
          ' ' +
          (RECOVERY_TICK.shortStroke * unit).toFixed(1) +
          ' l' +
          (RECOVERY_TICK.longRight * unit).toFixed(1) +
          ' ' +
          (-RECOVERY_TICK.longUp * unit).toFixed(1),
        class: 'coche',
        style: 'stroke-width:' + (RECOVERY_TICK.width * unit).toFixed(1) + 'px',
      })
    );
}

/**
 * Hover zone of one day of the symptoms and malaise chart.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec block, geometry, cell, k (day index), step, future and tooltip.
 */
function recoveryDayZone(chart, { block, geometry, cell, k, step, future, tooltip }) {
  const days = block.jours || [];
  cardioZone(chart, {
    x: k * step,
    width: step,
    height: geometry.height,
    text:
      ((days[k] || {}).lib || '') +
      ' · ' +
      rkShortDate(recoveryDayDate(block, k)) +
      ' : ' +
      (cell.v == null
        ? future
          ? 'à venir'
          : 'non noté'
        : cell.v + (cell.aide ? ' (' + cell.aide + ')' : '')),
    tooltip,
  });
}

/**
 * Symptoms and malaise mini chart: one case per day, from the run to the waking that closes the
 * window, the level of the journal or the malaise as a round, grey ticked for a day noted without
 * one.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec key (symptomes|mpe), block, geometry, today, dayCount and tooltip.
 * @returns {SVGElement} The chart.
 */
function recoveryDayMarks(chart, { key, block, geometry, today, dayCount, tooltip }) {
  const row = recoveryRow(block, key);
  const step = geometry.width / dayCount;
  ((row || {}).cases || []).forEach((cell, k) => {
    const centerX = (k + RECOVERY_HALF_STEP) * step;
    const future = k > today;
    const emptyClass = cell.v == null ? (future ? 'vide avenir' : 'vide') : '';
    const mark = { geometry, cell, centerX, step, emptyClass };
    if (key === 'symptomes') recoverySymptomMark(chart, mark);
    else recoveryMalaiseMark(chart, mark);
    if (tooltip) recoveryDayZone(chart, { block, geometry, cell, k, step, future, tooltip });
  });
  return chart;
}

/**
 * Hover zone of one day of the index or load bars.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec block, geometry, value, i (series index), firstDay, step, today, tooltip
 *   and isIndex.
 */
function recoverySeriesZone(
  chart,
  { block, geometry, value, i, firstDay, step, today, tooltip, isIndex }
) {
  const days = block.jours || [];
  const k = i - firstDay;
  const indexEntry = isIndex ? (block.indice || [])[i] || {} : {};
  cardioZone(chart, {
    x: i * step,
    width: step,
    height: geometry.height,
    text:
      rkShortDate(recoveryDayDate(block, k)) +
      (k >= 0 ? ' · ' + ((days[k] || {}).lib || '') : '') +
      ' : ' +
      (value != null
        ? isIndex
          ? value + ' sur 100' + (indexEntry.plafond ? '\nplafonné : ' + indexEntry.plafond : '')
          : rkMinutes(value)
        : k > today
          ? 'à venir'
          : isIndex
            ? cardioNightText(indexEntry.nuit)
            : 'pas de relevé'),
    tooltip,
  });
}

/**
 * Hover zones of the index and load bars, one per day of the series.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec block, geometry, values, firstDay, today, tooltip and isIndex.
 */
function recoverySeriesZones(chart, spec) {
  const step = spec.geometry.width / (spec.values.length || RECOVERY_DEFAULT_INDEX_DAYS);
  spec.values.forEach((value, i) => {
    recoverySeriesZone(chart, { ...spec, value, i, step });
  });
}

/**
 * Grey stubs of the index for mornings without a value but with a known night.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec block, geometry, xOf and barWidth.
 */
function recoveryIndexStubs(chart, { block, geometry, xOf, barWidth }) {
  (block.indice || []).forEach((indexEntry, i) => {
    if (indexEntry && indexEntry.v == null && CARDIO_GREY_NIGHT_TEXTS[indexEntry.nuit])
      chart.appendChild(
        svg('rect', {
          x: (xOf(i) - barWidth / 2).toFixed(1),
          y: geometry.padBottom - RECOVERY_STUB_HEIGHT_PX,
          width: barWidth.toFixed(1),
          height: RECOVERY_STUB_HEIGHT_PX,
          rx: RECOVERY_STUB_RADIUS_PX,
          class: 'gris',
        })
      );
  });
}

/**
 * Values, « bon » mark and scale top of the index or load drawing.
 * @param {object} block The recovery wire block (indice, lignes).
 * @param {boolean} isIndex True for the index, false for the load.
 * @returns {{values: Array<number|null>, baseline: number|undefined, top: number}} The series.
 */
function recoverySeries(block, isIndex) {
  if (isIndex)
    return {
      values: (block.indice || []).map((entry) => (entry ? entry.v : null)),
      baseline: RECOVERY_GOOD_INDEX,
      top: RECOVERY_INDEX_SCALE,
    };
  const row = recoveryRow(block, 'charge') || {};
  const values = row.serie || [];
  const measured = values.filter((value) => value != null);
  return {
    values,
    baseline: row.seuil,
    top: Math.max(...measured, (row.seuil || 1) * RECOVERY_LOAD_SCALE_HEADROOM_RATIO),
  };
}

/**
 * Recovery index and load mini chart, drawn like the nights of « Sur la journée » (cardioMiniBars,
 * cardioMiniBaseline): the week before pale, the run and the days after it lit, nothing for a day
 * to come, the « bon » mark as the soft shelf.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec key (indice|charge), block, geometry, today, dayCount and tooltip.
 * @returns {SVGElement} The chart.
 */
function recoverySeriesBars(chart, { key, block, geometry, today, dayCount, tooltip }) {
  const { width, height, padTop: plotTop, padBottom: plotBottom } = geometry;
  const isIndex = key === 'indice';
  const { values, baseline, top } = recoverySeries(block, isIndex);
  const count = values.length || RECOVERY_DEFAULT_INDEX_DAYS;
  const firstDay = count - dayCount;
  const step = width / count;
  const barWidth = Math.min(
    RECOVERY_BAR_MAX_WIDTH_PX,
    Math.max(CARDIO_MINI_BAR_MIN_WIDTH_PX, step - CARDIO_BAR_GAP_PX)
  );
  const xOf = (i) => (i + RECOVERY_HALF_STEP) * step;
  const yOf = (value) => plotBottom - (Math.min(value, top) / top) * (plotBottom - plotTop);
  const plot = { shape: 'barres', values, baseline, width, height, plotTop, plotBottom, xOf, yOf };
  if (values.some((value) => value != null)) {
    cardioMiniBaseline(chart, plot);
    cardioMiniBars(chart, { ...plot, barWidth, litFrom: firstDay });
  }
  if (isIndex) recoveryIndexStubs(chart, { block, geometry, xOf, barWidth });
  if (tooltip)
    recoverySeriesZones(chart, { block, geometry, values, firstDay, today, tooltip, isIndex });
  return chart;
}

/**
 * One cell's drawing, the gauge of the cells of « Ta récupération » (cardioMiniChart): `width` px
 * wide (its cell, rkFitWidth), no text.
 * @param {object} spec key (indice|charge|symptomes|mpe), block (recovery wire block), width,
 *   tooltip (from attachTooltip) and height (defaults to CARDIO_DEFAULT_HEIGHT_PX).
 * @returns {SVGElement} The chart.
 */
function recoveryMiniBar({ key, block, width, tooltip, height }) {
  const frameWidth = Math.max(
    RECOVERY_MINI_WIDTH_MIN_PX,
    Math.round(width || RECOVERY_MINI_WIDTH_DEFAULT_PX)
  );
  const frameHeight = Math.max(
    RECOVERY_MINI_HEIGHT_MIN_PX,
    Math.round(height || CARDIO_DEFAULT_HEIGHT_PX)
  );
  const geometry = {
    width: frameWidth,
    height: frameHeight,
    padTop: RECOVERY_MINI_PAD_PX,
    padBottom: frameHeight - RECOVERY_MINI_PAD_PX,
  };
  const dayCount = (block.jours || []).length || RECOVERY_DEFAULT_DAYS;
  const chart = svg('svg', {
    viewBox: '0 0 ' + frameWidth + ' ' + frameHeight,
    width: frameWidth,
    height: frameHeight,
    class: 'cf-mini',
    'aria-hidden': 'true',
  });
  const spec = { key, block, geometry, today: recoveryToday(block), dayCount, tooltip };
  return key === 'symptomes' || key === 'mpe'
    ? recoveryDayMarks(chart, spec)
    : recoverySeriesBars(chart, spec);
}

/**
 * The night's signs that the morning index reads, for one day of the series, so that the index
 * sheet shows what the figure is made of.
 * @param {{restingHr: Array, hrv: Array, sleep: Array, battery: Array}} series Rows of the block.
 * @param {number} i Index in the series.
 * @returns {string} The signs, comma-separated; empty when none was measured.
 */
function recoveryNightDetails(series, i) {
  const { restingHr, hrv, sleep, battery } = series;
  return [
    restingHr[i] != null ? 'FC au repos ' + restingHr[i] + ' bpm' : '',
    hrv[i] != null ? 'VFC ' + hrv[i] + ' ms' : '',
    sleep[i] != null ? 'sommeil ' + cardioFormatNumber('profond', sleep[i]) : '',
    battery[i] != null ? 'Body Battery ' + battery[i] + ' au réveil' : '',
  ]
    .filter(Boolean)
    .join(', ');
}

/**
 * Index cell's sheet content: day by day, the index and the night's signs it reads (resting
 * heart rate, HRV, sleep, Body Battery on waking): the data of the former cells.
 * @param {object} block The recovery wire block (jours, indice, lignes).
 * @returns {Array<SheetRow>} The sheet rows, most recent first.
 */
function recoveryIndexRows(block) {
  const dayCount = (block.jours || []).length || RECOVERY_DEFAULT_DAYS;
  const count = (block.indice || []).length || RECOVERY_DEFAULT_INDEX_DAYS;
  const firstDay = count - dayCount;
  const today = recoveryToday(block);
  const seriesOf = (key) => (recoveryRow(block, key) || {}).serie || [];
  const series = {
    restingHr: seriesOf('fc'),
    hrv: seriesOf('vfc'),
    sleep: seriesOf('sommeil'),
    battery: seriesOf('bb'),
  };
  return (block.indice || [])
    .map((indexEntry, i) => {
      const k = i - firstDay;
      const details = recoveryNightDetails(series, i);
      return {
        label:
          rkShortDate(recoveryDayDate(block, k)) +
          (k >= 0 ? ' · ' + ((block.jours[k] || {}).lib || '') : ''),
        value:
          k > today
            ? 'à venir'
            : (indexEntry && indexEntry.v != null
                ? indexEntry.v +
                  ' sur 100' +
                  (indexEntry.plafond ? ' (plafonné : ' + indexEntry.plafond + ')' : '')
                : cardioNightText((indexEntry || {}).nuit)) + (details ? ' · ' + details : ''),
      };
    })
    .reverse();
}

/**
 * Opens the recovery index sheet.
 * @param {object} block The recovery wire block.
 */
function openRecoveryMetricModal(block) {
  rkOpenSheetModal({
    title: 'Indice de récupération',
    subtitle: block.titre,
    fill: (sheetArea) => {
      sheetArea.appendChild(
        el(
          'p',
          null,
          'L’indice du matin de « Ta récupération », de la semaine d’avant au réveil qui ferme ' +
            'la fenêtre : il lit tes repères de la nuit. 80 et plus : récupéré.'
        )
      );
      rkSheetRows(sheetArea, recoveryIndexRows(block));
    },
  });
}

/**
 * Opens the sheet of one recovery row (resting heart rate, HRV, sleep...): value per day.
 * @param {object} line The row wire entry (nom, repere, cases, cle).
 * @param {object} block The recovery wire block.
 */
function openRecoverySheet(line, block) {
  rkOpenSheetModal({
    title: line.nom,
    subtitle: block.titre,
    fill: (sheetArea) => {
      if (line.repere) sheetArea.appendChild(el('p', null, pacingUpdate(line.repere) + '.'));
      rkSheetRows(
        sheetArea,
        (block.jours || []).map((day, k) => {
          const cell = line.cases[k];
          return {
            label: day.lib + ' · ' + day.court,
            value:
              cell.v == null
                ? k > recoveryToday(block)
                  ? 'à venir'
                  : 'non relevé'
                : cell.v +
                  RECOVERY_UNITS[line.cle] +
                  (cell.ok == null
                    ? ''
                    : !k
                      ? ' · référence'
                      : cell.ok
                        ? ' · bon'
                        : ' · hors repère') +
                  (cell.aide ? ' (' + cell.aide + ')' : ''),
          };
        })
      );
    },
  });
}

/**
 * Opens the sheet of one day of the track: every row's value that day.
 * @param {object} block The recovery wire block.
 * @param {number} k Index of the day after the run.
 */
function openRecoveryDayModal(block, k) {
  const day = block.jours[k];
  rkOpenSheetModal({
    title: pacingUpdate(day.lib === 'sortie' ? 'jour de la sortie' : day.lib) + ' · ' + day.court,
    subtitle: block.titre,
    fill: (sheetArea) => {
      rkSheetRows(
        sheetArea,
        (block.lignes || []).map((line) => {
          const cell = line.cases[k];
          return {
            label: line.nom,
            value:
              cell.v == null
                ? 'non relevé'
                : cell.v +
                  RECOVERY_UNITS[line.cle] +
                  (cell.ok == null || !k ? '' : cell.ok ? ' · bon' : ' · hors repère'),
          };
        })
      );
    },
  });
}

/**
 * One day of the recovery track: today in a blue circle, a status dot under a logged day. The
 * run serves as the comparison: no status dot.
 * @param {object} block The recovery wire block.
 * @param {number} k Index of the day after the run.
 * @param {number} today Index of today.
 * @returns {HTMLElement} The day button.
 */
function recoveryTrackDay(block, k, today) {
  const day = block.jours[k];
  const date = new Date(day.date + 'T12:00:00');
  const button = el('button', 'ag-j' + (day.auj ? ' auj' : '') + (k > today ? ' rc-avenir' : ''));
  const label = el('span', 'ag-sj-l');
  button.type = 'button';
  label.appendChild(el('em', 'rc-lib', day.lib));
  label.appendChild(el('span', 'ag-num', String(date.getDate())));
  button.appendChild(label);
  button.appendChild(el('span', 'ag-pts'));
  if (k > today) {
    button.disabled = true;
    button.setAttribute('aria-label', day.lib + ', ' + day.court + ' : à venir');
  } else {
    button.setAttribute('aria-label', day.lib + ', ' + day.court);
    button.onclick = () => {
      openRecoveryDayModal(block, k);
    };
  }
  return button;
}

/**
 * Slim header of the recovery block, with the title and cue of the day view (`.cf-jour`): verdict,
 * the run's date and the track of days. The window is F days, closed at waking on the next one (48
 * h and one night).
 * @param {object} block The recovery wire block.
 * @param {{windowDays: number, today: number}} state Window length and index of today.
 * @returns {HTMLElement} The header row.
 */
function recoveryHeader(block, { windowDays, today }) {
  const topRow = el('div', 'haut cf-jour rc-tete');
  const textBox = el('div', 'tx');
  const verdict = el('b', null, block.verdict);
  topRow.dataset.etat = block.etat || '';
  verdict.appendChild(
    el(
      'span',
      'cf-nuit-date',
      ' · sortie du ' +
        rkShortDate(((block.jours || [])[0] || {}).date) +
        (today > windowDays ? ' · fenêtre fermée' : '')
    )
  );
  textBox.appendChild(verdict);
  textBox.appendChild(el('span', 'cf-course', block.texte));
  topRow.appendChild(textBox);
  const track = el('div', 'rk-pc-stat rc-frise');
  const week = el('div', 'ag-sent rk-pc-sem');
  week.style.gridTemplateColumns =
    'repeat(' + ((block.jours || []).length || RECOVERY_DEFAULT_DAYS) + ',minmax(0,1fr))';
  (block.jours || []).forEach((day, k) => {
    week.appendChild(recoveryTrackDay(block, k, today));
  });
  track.appendChild(week);
  topRow.appendChild(track);
  return topRow;
}

/**
 * Latest morning index computed since the run, for the index cell.
 * @param {object} block The recovery wire block (indice, jours).
 * @param {number} firstDay Index of the run's day in the index series.
 * @param {number} lastValue Last day index to consider.
 * @returns {{value: string, tone: string, subtitle: string, day: number}} Figure, tone, note and
 *   day index (-1 when none).
 */
function recoveryIndexSummary(block, firstDay, lastValue) {
  let latest = null;
  let day = -1;
  for (let k = 0; k <= lastValue; k++) {
    const entry = (block.indice || [])[firstDay + k];
    if (entry && entry.v != null) {
      latest = entry;
      day = k;
    }
  }
  let value = '—';
  let tone = 'info';
  if (latest) {
    value = latest.v + ' / 100';
    tone = RECOVERY_TONE_BY_STATE[latest.etat] || 'info';
  }
  const subtitle = latest
    ? 'bon : 80 et plus'
    : cardioNightText(((block.indice || [])[firstDay + lastValue] || {}).nuit).split(' : ')[0];
  return { value, tone, subtitle, day };
}

/**
 * Latest value of a recovery row, for its cell.
 * @param {object} line The row wire entry (cases, cle, repere).
 * @param {number} lastValue Last day index to consider.
 * @returns {{value: string, tone: string, subtitle: string, day: number}} Figure, tone, note and
 *   day index (-1 when none).
 */
function recoveryRowSummary(line, lastValue) {
  let latest = null;
  let day = -1;
  line.cases.forEach((cell, k) => {
    if (cell.v != null && k <= lastValue) {
      latest = cell;
      day = k;
    }
  });
  let value = '—';
  let tone = 'info';
  if (latest) {
    value = latest.v + RECOVERY_UNITS[line.cle];
    tone =
      latest.ton === 'rouge'
        ? 'mauvais'
        : latest.ok === false
          ? 'alerte'
          : latest.ok
            ? 'bon'
            : 'info';
  }
  return { value, tone, subtitle: latest ? line.repere : 'pas encore noté', day };
}

/**
 * One cell of the recovery block: mini chart, label, figure, note; its sheet on click.
 * @param {object} block The recovery wire block.
 * @param {object} spec One entry of RECOVERY_CELLS.
 * @param {{firstDay: number, lastValue: number}} range Index of the run in the index series and
 *   last day index.
 * @returns {HTMLElement|null} The cell, null when its row is missing.
 */
function recoveryCell(block, { key, label, icon, tone: cellTone }, { firstDay, lastValue }) {
  const line = key === 'indice' ? null : recoveryRow(block, key);
  if (key !== 'indice' && !line) return null;
  const row = el('li', 'cf-n');
  const viz = el('div', 'cf-n-viz');
  const tooltip = attachTooltip(viz);
  const title = el('div', 'cf-n-t');
  const pic = el('i', 'cf-n-pic');
  const summary =
    key === 'indice'
      ? recoveryIndexSummary(block, firstDay, lastValue)
      : recoveryRowSummary(line, lastValue);
  const { value, day } = summary;
  let { tone, subtitle } = summary;
  if (day === 0) tone = 'info';
  if (day >= 0 && day < lastValue) subtitle += ' · ' + ((block.jours[day] || {}).lib || '');
  row.dataset.cle = key;
  row.dataset.ton = tone;
  row.style.setProperty('--su', 'var(--' + cellTone + ')');
  viz.appendChild(recoveryMiniBar({ key, block, width: RECOVERY_MINI_WIDTH_DEFAULT_PX, tooltip }));
  rkFitWidth(viz, (width) =>
    recoveryMiniBar({ key, block, width, tooltip, height: cardioDrawingHeightPx(viz) })
  );
  row.appendChild(viz);
  pic.appendChild(createIcon(icon));
  title.appendChild(pic);
  title.appendChild(el('b', null, label));
  row.appendChild(title);
  const valueRow = el('div', 'cf-n-val');
  valueRow.appendChild(el('div', 'cf-n-v' + (day < 0 ? ' gris' : ''), value));
  valueRow.appendChild(el('small', 'cf-n-b', subtitle));
  row.appendChild(valueRow);
  row.setAttribute('aria-label', label + ' : ' + value + (subtitle ? ', ' + subtitle : ''));
  rkMakeFocusableAction(
    row,
    key === 'indice'
      ? () => {
          openRecoveryMetricModal(block);
        }
      : () => {
          openRecoverySheet(line, block);
        }
  );
  return row;
}

/**
 * Footer of the recovery block: what signals a malaise on one line, then the journal button; the
 * info link comes after it, on the block's last line.
 * @param {object} block The recovery wire block (guetter_items, journal, titre, note).
 * @returns {HTMLElement} The footer.
 */
function recoveryFooter(block) {
  const footer = el('div', 'cf-pied rc-pied');
  const watch = el('div', 'rc-guet');
  const actions = el('div', 'cf-act');
  watch.appendChild(el('b', null, 'À guetter'));
  (block.guetter_items || []).forEach(([iconName, text]) => {
    const item = el('span');
    item.appendChild(createIcon(iconName));
    item.appendChild(document.createTextNode(text));
    watch.appendChild(item);
  });
  footer.appendChild(watch);
  if (block.journal) {
    actions.appendChild(
      rkButton('Remplir le journal', { primary: true, onClick: scrollToPacingJournal })
    );
    footer.appendChild(actions);
  }
  return footer;
}

/**
 * "Ta récupération" block: header with the track, the index and load cells, the footer.
 * @param {object} block The recovery wire block.
 * @param {boolean} [embedded] True when it is a pane of « Ta récupération »: no card and no title
 *   of its own.
 * @returns {HTMLElement} The block.
 */
function renderPacingRecoveryBlock(block, embedded) {
  const windowDays = block.fenetre_jours || RECOVERY_DEFAULT_WINDOW_DAYS;
  const container = el('div', embedded ? 'rk-pc rk-recup' : 'carte rk-pc rk-pc-palier cf rk-recup');
  const today = recoveryToday(block, windowDays + 1);
  const dayCount = (block.jours || []).length || RECOVERY_DEFAULT_DAYS;
  if (embedded) {
  } else pacingHeader(container, block);
  container.appendChild(recoveryHeader(block, { windowDays, today }));
  const list = el('ul', 'cf-nuit-l duo rc-l');
  const range = {
    firstDay: ((block.indice || []).length || RECOVERY_DEFAULT_INDEX_DAYS) - dayCount,
    lastValue: Math.min(today, dayCount - 1),
  };
  RECOVERY_CELLS.forEach((spec) => {
    const cell = recoveryCell(block, spec, range);
    if (cell) list.appendChild(cell);
  });
  container.appendChild(list);
  container.appendChild(recoveryFooter(block));
  return container;
}

/* Your heart rate at easy pace: the Pacing programme header (a marker instead of the ring, verdict
 and next run, baseline on the right, its sheet on click), then the curve and the test-kilometre
 rule side by side. The curve: one point per measured run over the last 6 weeks, at its date (scaled
 time axis), coloured by state, hollow for a run's average (less accurate), heart rate in pink
 between them, baseline in grey dashes written in the margin, no target band; tooltip « date · pace
 · heart rate · estimated hr at 6:30 ». Drawn at its container's width (rkFitWidth), and at its card
 height on Accueil. Data: easy_heart_block from build/health/easy_hr.py */
