const SWIPE_CLOSE_PX = 110;
const SWIPE_FLICK_MIN_PX = 40;
const SWIPE_FLICK_PX_PER_MS = 0.6;
const SWIPE_FADE_PX = 500;
const SHEET_GRIP_SELECTOR = '.rk-f-tete, .rk-f-poignee';
const SHEET_TOUCH_FIELDS = 'input, textarea, select';
const SHEET_PHONE_QUERY = '(max-width:860px)';
const SHEET_FOCUSABLE_SELECTOR =
  'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),' +
  'select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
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
function rkSheetTellClosed(overlay) {
  for (let sheet = overlay; sheet; sheet = sheet.__parent) if (sheet.__onClose) sheet.__onClose();
}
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
function rkSheetSectionHalo() {
  const theme = briefs[dayIndex]?.themes[themeIndex];
  return (theme && (READINGS_HALOS[theme.id] || theme.id)) || '';
}
function rkSheetBindScrollEdge(panel, body) {
  body.addEventListener(
    'scroll',
    () => {
      panel.classList.toggle('rk-f-defile', body.scrollTop > 0);
    },
    { passive: true }
  );
}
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
function rkSheetOnKey(event, { panel, options, dismiss }) {
  if (event.key === 'Escape') {
    if (document.querySelector('.tk-visu')) return;
    dismiss();
    return;
  }
  if (options.onKeyDown) options.onKeyDown(event);
  if (event.key === 'Tab') rkSheetTrapTab(event, panel);
}
function rkSheetIsGrip(target, body) {
  if (target.closest(SHEET_GRIP_SELECTOR)) return true;
  if (body.scrollTop > 0 || target.closest(SHEET_TOUCH_FIELDS)) return false;
  for (let node = target; node && node !== body; node = node.parentElement)
    if (rkSheetScrolls(node, 'Y')) return false;
  return true;
}
function rkSheetScrolls(node, axis) {
  const hasRoom =
    axis === 'Y' ? node.scrollHeight > node.clientHeight : node.scrollWidth > node.clientWidth;
  return hasRoom && /auto|scroll/.test(getComputedStyle(node)['overflow' + axis]);
}
function rkSheetCanScroll(target, overlay) {
  for (let node = target; node && node !== overlay; node = node.parentElement)
    if (rkSheetScrolls(node, 'Y') || rkSheetScrolls(node, 'X')) return true;
  return false;
}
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
const SHEET_GRID_MAX_CELLS = 4;
const SHEET_GRID_PAIR_CELLS = 2;
const SHEET_GRID_SHORT_CHARS = 28;
const SHEET_VALUE_LONG_CHARS = 40;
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
function rkSheetTextParts(text) {
  const parts = [];
  let done = 0;
  for (const match of text.matchAll(SHEET_COMMAND)) {
    let command = match[0];
    while (command.endsWith(')') && command.split(')').length > command.split('(').length)
      command = command.slice(0, -1);
    if (match.index > done) parts.push({ text: text.slice(done, match.index), code: false });
    parts.push({ text: command, code: true });
    done = match.index + command.length;
  }
  if (done < text.length) parts.push({ text: text.slice(done), code: false });
  return parts;
}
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
function rkSheetIsShort(value) {
  if (value && value.nodeType)
    return (
      value.classList &&
      (value.classList.contains('rk-etat') || value.classList.contains('rk-ecart'))
    );
  const text = String(value);
  return text.length <= SHEET_GRID_SHORT_CHARS && text.indexOf('\n') < 0;
}
function rkSheetIsLong(value) {
  const text = value && value.nodeType ? String(value.textContent || '') : String(value);
  if (text.length > SHEET_VALUE_LONG_CHARS || text.indexOf('\n') >= 0) return true;
  return !(value && value.nodeType) && rkSheetTextParts(text).some((part) => part.code);
}
function rkSheetBindRow(pairRow, onOpen) {
  pairRow.lastElementChild.appendChild(createIcon('chevron', 'rk-f-chev'));
  rkMakeFocusableAction(pairRow, onOpen);
}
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
function affectedMedicines(head, meds) {
  return meds.filter((med) => (head.ids || []).indexOf(med.id) >= 0);
}
function pharmacyPhone(pharmacy) {
  const link = rkButton('Appeler', {
    ariaLabel: 'Appeler ' + pharmacy.nom + ' au ' + pharmacy.tel,
    href: 'tel:' + pharmacy.tel.replace(/\s/g, ''),
  });
  link.classList.add('tr-tel-btn');
  link.title = pharmacy.nom + ' · ' + pharmacy.tel;
  return link;
}
function pharmacyHeader(frame, block) {
  const header = frame.querySelector('.rk-cadre-t');
  if (!header) return;
  header.querySelector('b').textContent = 'Pharmacie';
  if (block.pharmacie?.tel && !block.tete) header.appendChild(pharmacyPhone(block.pharmacie));
}
function treatmentsPharmacyRow(block, openAlert) {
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
      affectedMedicines(head, meds)
        .map((med) => med.court)
        .join(' · ')
    )
  );
  rkMakeFocusableAction(textBox, () => {
    openAlert({
      titre: head.fiche,
      sous: affectedMedicines(head, meds)
        .map((med) => med.court)
        .join(' · '),
      texte: head.texte,
      pharmacie: true,
    });
  });
  topRow.appendChild(textBox);
  if (block.pharmacie?.tel) topRow.appendChild(pharmacyPhone(block.pharmacie));
  return topRow;
}
function medicineItem(med, openMed) {
  const cell = medicineCell(med);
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
function treatmentsBanner(meds, openMed) {
  const list = el('ul', 'rk-liste');
  meds.forEach((med) => {
    list.appendChild(medicineItem(med, openMed));
  });
  return list;
}
function treatmentAlertRow(alert, onServer, openAlert) {
  const rowRef = { element: null };
  const aside = alert.rappel && onServer ? treatmentReminderCheckbox(alert, rowRef) : null;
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
function treatmentAlertsColumn(alerts, onServer, openAlert) {
  const alertsEl = el('div', 'tr-af');
  const alertTitle = el('div', 'rk-col-t');
  const alertList = el('ul', 'rk-liste' + (alerts.length > 1 ? ' deux' : ''));
  alertTitle.appendChild(el('b', null, 'À faire'));
  alertsEl.appendChild(alertTitle);
  alerts.forEach((alert) => {
    alertList.appendChild(treatmentAlertRow(alert, onServer, openAlert));
  });
  alertsEl.appendChild(alertList);
  return alertsEl;
}
function prescriptionSheet(prescription) {
  rkOpenSheetModal({
    title: prescription.prescripteur,
    subtitle: 'Ordonnance',
    fill: (sheetArea) => {
      rkSheetRows(sheetArea, prescriptionRows(prescription));
    },
  });
}
function prescriptionRow(prescription) {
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
      prescriptionSheet(prescription);
    },
  });
}
function prescriptionsList(prescriptions) {
  const details = el('section', 'tr-ords');
  const list = el('ul', 'rk-liste');
  prescriptions.forEach((prescription) => {
    list.appendChild(prescriptionRow(prescription));
  });
  details.appendChild(list);
  return details;
}
function treatmentAlertFooter(alert, block) {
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
function treatmentAlertSheet(alert, block) {
  rkOpenSheetModal({
    title: alert.titre,
    subtitle: alert.sous,
    footer: treatmentAlertFooter(alert, block),
    fill: (sheetArea) => {
      (alert.texte || []).forEach((paragraph) => {
        if (paragraph) sheetArea.appendChild(el('p', null, paragraph));
      });
    },
  });
}
function renderTreatmentsBlock(block) {
  const card = el('div', 'carte rk-pc rk-pc-palier rk-pc-trt');
  panelHeader(card, block);
  const onServer = /^https?:$/.test(location.protocol) && !PUBLIE;
  const meds = block.meds || [];
  const prescriptions = block.ordonnances || [];
  const openAlert = (alert) => treatmentAlertSheet(alert, block);
  if (block.tete) card.appendChild(treatmentsPharmacyRow(block, openAlert));
  if (block.alertes?.length)
    card.appendChild(treatmentAlertsColumn(block.alertes, onServer, openAlert));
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
      stock.appendChild(treatmentsBanner(meds, (med) => medicineSheet(med, onServer)));
    if (prescriptions.length) stock.appendChild(prescriptionsList(prescriptions));
    card.appendChild(stock);
  } else if (!block.tete && !block.alertes?.length) {
    card.appendChild(rkEmptyState('Aucun traitement'));
  }
  if (block.listes && onServer) card.appendChild(medicineAddRow(block));
  return card;
}
