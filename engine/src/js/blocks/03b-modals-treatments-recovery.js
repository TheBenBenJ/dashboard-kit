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
function pacingMedDaysLeft(med) {
  return med.reste === 0 ? 0 : med.jours == null ? null : Math.max(0, med.jours - 1);
}
function pacingMedDaysText(med, days) {
  return days + ' jour' + (days > 1 ? 's' : '');
}
function pacingAffectedMeds(head, meds) {
  return meds.filter((med) => (head.ids || []).indexOf(med.id) >= 0);
}
function pacingPharmacyPhone(pharmacy) {
  const link = rkButton('Appeler', {
    ariaLabel: 'Appeler ' + pharmacy.nom + ' au ' + pharmacy.tel,
    href: 'tel:' + pharmacy.tel.replace(/\s/g, ''),
  });
  link.classList.add('tr-tel-btn');
  link.title = pharmacy.nom + ' · ' + pharmacy.tel;
  return link;
}
function pacingPharmacyHeader(frame, block) {
  const header = frame.querySelector('.rk-cadre-t');
  if (!header) return;
  header.querySelector('b').textContent = 'Pharmacie';
  if (block.pharmacie?.tel && !block.tete) header.appendChild(pacingPharmacyPhone(block.pharmacie));
}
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
function pacingTreatmentsBanner(meds, openMed) {
  const list = el('ul', 'rk-liste');
  meds.forEach((med) => {
    list.appendChild(pacingMedItem(med, openMed));
  });
  return list;
}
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
function pacingPrescriptionSheet(prescription) {
  rkOpenSheetModal({
    title: prescription.prescripteur,
    subtitle: 'Ordonnance',
    fill: (sheetArea) => {
      rkSheetRows(sheetArea, pacingPrescriptionRows(prescription));
    },
  });
}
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
function pacingPrescriptionsList(prescriptions) {
  const details = el('section', 'tr-ords');
  const list = el('ul', 'rk-liste');
  prescriptions.forEach((prescription) => {
    list.appendChild(pacingPrescriptionRow(prescription));
  });
  details.appendChild(list);
  return details;
}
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
const RECOVERY_HALF_STEP = 0.5;
const RECOVERY_SYMPTOM_BAR_MAX_WIDTH_PX = 9;
const RECOVERY_SYMPTOM_BAR_STEP_RATIO = 0.14;
const RECOVERY_SYMPTOM_BAR_GAP_RATIO = 1.7;
const RECOVERY_SYMPTOM_BAR_HEADROOM_PX = 4;
const RECOVERY_SYMPTOM_BAR_MAX_RADIUS_PX = 2.5;
const RECOVERY_BAR_RADIUS_DIVISOR = 3;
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
const RECOVERY_BAR_MAX_WIDTH_PX = 34;
const RECOVERY_LOAD_SCALE_HEADROOM_RATIO = 1.6;
const RECOVERY_STUB_HEIGHT_PX = 3;
const RECOVERY_STUB_RADIUS_PX = 1.5;
const RECOVERY_TONE_BY_STATE = { vert: 'bon', ambre: 'alerte', rouge: 'mauvais' };
function recoveryToday(block, fallback = RECOVERY_DEFAULT_TODAY) {
  return block.j_auj == null ? fallback : block.j_auj;
}
function recoveryRow(block, key) {
  return (block.lignes || []).find((line) => line.cle === key) || null;
}
function recoveryDayDate(block, k) {
  const date = new Date(((block.jours || [])[0] || {}).date + 'T12:00:00');
  date.setDate(date.getDate() + k);
  return date;
}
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
function recoverySeriesZones(chart, spec) {
  const step = spec.geometry.width / (spec.values.length || RECOVERY_DEFAULT_INDEX_DAYS);
  spec.values.forEach((value, i) => {
    recoverySeriesZone(chart, { ...spec, value, i, step });
  });
}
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
