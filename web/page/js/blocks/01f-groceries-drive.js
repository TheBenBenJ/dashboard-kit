const LIST_COPY_FEEDBACK_MS = 1500;
function listHeader(block) {
  const header = el('div', 'liste-tete');
  const titleBox = el('div');
  titleBox.appendChild(el('h4', null, block.titre));
  header.appendChild(titleBox);
  const actions = el('div', 'liste-actions');
  const count = rkStatusBadge('');
  count.classList.add('liste-compte');
  const copy = rkButton('Copier la liste');
  actions.appendChild(count);
  actions.appendChild(copy);
  if (safeUrl(block.lien)) {
    actions.appendChild(
      rkButton(block.lien_libelle || 'Ouvrir', {
        primary: true,
        href: block.lien,
        target: '_blank',
      })
    );
  }
  header.appendChild(actions);
  return { header, count, copy };
}
function listProductRow(model, product) {
  const row = el('label', 'liste-item');
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  checkbox.checked = model.isChecked(product);
  if (!checkbox.checked) row.classList.add('off');
  checkbox.onchange = () => {
    writeStorage(model.storageKey(product), checkbox.checked ? '1' : '0');
    row.classList.toggle('off', !checkbox.checked);
    model.update();
  };
  row.appendChild(checkbox);
  row.appendChild(el('span', 'n', (product.qte > 1 ? product.qte + ' × ' : '') + product.nom));
  row.appendChild(el('small', null, product.note));
  return row;
}
function listAisleZone(model, list) {
  const zone = el('div', 'liste-rayons');
  model.order.forEach((aisle) => {
    const products = model.aisles[aisle].filter((product) => list.indexOf(product) >= 0);
    if (!products.length) return;
    const aisleBlock = el('div', 'liste-rayon');
    aisleBlock.appendChild(el('h5', null, aisle));
    products.forEach((product) => {
      aisleBlock.appendChild(listProductRow(model, product));
    });
    zone.appendChild(aisleBlock);
  });
  return zone;
}
function listCheckedLines({ aisles, order, isChecked }) {
  return order
    .flatMap((aisle) => aisles[aisle].filter(isChecked))
    .map((product) => (product.qte > 1 ? product.qte + ' × ' : '') + product.nom);
}
function listCopyChecked(button, model) {
  const text = model.order
    .map((aisle) => {
      const checked = model.aisles[aisle].filter(model.isChecked);
      return checked.length
        ? aisle +
            '\n' +
            checked
              .map((product) => '- ' + (product.qte > 1 ? product.qte + ' × ' : '') + product.nom)
              .join('\n')
        : '';
    })
    .filter(Boolean)
    .join('\n\n');
  try {
    navigator.clipboard.writeText(text).then(() => {
      button.textContent = 'Copiée ✓';
      setTimeout(() => {
        button.textContent = 'Copier la liste';
      }, LIST_COPY_FEEDBACK_MS);
    });
  } catch (error) {
    window.prompt('Ta liste', text);
  }
}
function renderListBlock(block, brief) {
  const card = el('div', 'carte liste');
  const { header, count, copy } = listHeader(block);
  card.appendChild(header);
  const storageKey = (product) => 'perso:courses:' + (block.lot || brief.date) + ':' + product.nom;
  const isChecked = (product) => {
    const stored = readStorage(storageKey(product));
    return stored == null ? !!product.du : stored === '1';
  };
  const aisles = {};
  const order = [];
  (block.items || []).forEach((product) => {
    if (!aisles[product.rayon]) {
      aisles[product.rayon] = [];
      order.push(product.rayon);
    }
    aisles[product.rayon].push(product);
  });
  const update = () => {
    const checkedCount = (block.items || []).filter(isChecked).length;
    count.textContent = checkedCount + ' produit' + (checkedCount > 1 ? 's' : '') + ' cochés';
  };
  const model = { aisles, order, storageKey, isChecked, update };
  const due = (block.items || []).filter((product) => product.du);
  const others = (block.items || []).filter((product) => !product.du);
  if (due.length && others.length) {
    card.appendChild(listAisleZone(model, due));
    card.appendChild(
      rkMoreList({
        label: 'Autres habituels',
        value: String(others.length),
        title: 'Autres habituels',
        content: listAisleZone(model, others),
      })
    );
  } else card.appendChild(listAisleZone(model, block.items || []));
  update();
  copy.onclick = (event) => {
    event.stopPropagation();
    listCopyChecked(copy, model);
  };
  if (SYNC_ENABLED) copy.after(groceryPlanButton(brief, () => listCheckedLines(model)));
  return card;
}
const DRIVE_FIRST_WIDTH_PX = 360;
const DRIVE_VISUAL_HEIGHT_PX = 176;
const DRIVE_RHYTHM = {
  side: 6,
  baseline: 146,
  headroom: 26,
  topPadding: 10,
  maxBarWidth: 48,
  barGap: 10,
  floorRatio: 0.45,
  maxOrders: 8,
  dateY: 168,
  valueGap: 6,
  dateMinWidth: 48,
  minSlot: 32,
  nextInset: 0.75,
};
const DRIVE_BAR_MAX_RADIUS_PX = 7;
const DRIVE_BAR_COLOR = 'var(--rk-c-bleu)';
const DRIVE_SLOT_CENTER_RATIO = 0.5;
const DRIVE_CRISP_LINE_OFFSET_PX = 0.5;
const DRIVE_AISLE_ICONS = {
  Épicerie: 'rk-sac',
  Boissons: 'rk-goutte',
  'Fruits et légumes': 'rk-assiette',
  Frais: 'rk-gateau',
  'Hygiène et soin': 'sante',
  Maison: 'accueil',
};
const DRIVE_AISLE_TONES = {
  Épicerie: 'epicerie',
  Boissons: 'boissons',
  'Fruits et légumes': 'fruits',
  Frais: 'frais',
  'Hygiène et soin': 'hygiene',
  Maison: 'maison',
};
const DRIVE_AISLE_MAX_ROWS = 5;
const DRIVE_BUDGET_TOLERANCE_EUR = 0.5;
const DRIVE_WEEK_DAYS = 7;
const DRIVE_BUBBLE_GAP = 0.12;
const DRIVE_BUBBLE_EPSILON = 1e-6;
const DRIVE_BUBBLE_LABEL_SHARE = 0.45;
function driveFormatEuros(value, estimated) {
  return rkFormatNbsp(
    estimated ? formatNumber(Math.round(value)) + ' €' : formatNumber(value, 2) + ' €'
  );
}
function driveRenderVisual(width) {
  return svg('svg', {
    viewBox: '0 0 ' + width + ' ' + DRIVE_VISUAL_HEIGHT_PX,
    class: 'rk-pc-viz',
    preserveAspectRatio: 'xMidYMid meet',
    role: 'img',
  });
}
function driveFormatTooltip(node, text) {
  const title = svg('title', {});
  title.textContent = text;
  node.appendChild(title);
  return node;
}
function driveAppendText(group, label) {
  const node = svg('text', {
    x: Number(label.x).toFixed(1),
    y: label.y,
    class: label.cls || 'leg',
    'text-anchor': label.anchor || 'middle',
  });
  node.textContent = label.text;
  group.appendChild(node);
  return node;
}
function driveAppendOrderBar({ chart, order, index, ctx }) {
  const { barWidth, baseline, glass } = ctx;
  const height = order.montant != null ? ctx.barHeight(order.montant) : DRIVE_RHYTHM.topPadding;
  const centerX = ctx.centerX(index);
  const target = order.estime ? chart : glass.layer;
  target.appendChild(
    driveFormatTooltip(
      svg('rect', {
        x: (centerX - barWidth / 2).toFixed(1),
        y: (baseline - height).toFixed(1),
        width: barWidth.toFixed(1),
        height: height.toFixed(1),
        rx: Math.min(DRIVE_BAR_MAX_RADIUS_PX, barWidth / 2),
        ...(order.estime ? { class: 'est' } : { fill: glass.paint(DRIVE_BAR_COLOR) }),
      }),
      rkShortDate(order.retrait) +
        ' : ' +
        (order.montant != null
          ? driveFormatEuros(order.montant, order.estime)
          : 'montant pas encore connu') +
        ', ' +
        order.articles +
        ' articles'
    )
  );
  if (order.montant != null) {
    driveAppendText(chart, {
      x: centerX,
      y: (baseline - height - DRIVE_RHYTHM.valueGap).toFixed(1),
      text: formatNumber(Math.round(order.montant)),
      cls: 'val',
    });
  }
  if ((ctx.slots - 1 - index) % ctx.dateEvery === 0) {
    driveAppendText(chart, {
      x: centerX,
      y: DRIVE_RHYTHM.dateY,
      text: rkShortDate(order.retrait, 'court'),
      cls: 'leg',
    });
  }
}
function driveAppendNextBar(chart, next, ctx) {
  const { barWidth, baseline } = ctx;
  const inset = DRIVE_RHYTHM.nextInset;
  const height = ctx.barHeight(next.moyenne);
  const centerX = ctx.centerX(ctx.past);
  chart.appendChild(
    driveFormatTooltip(
      svg('rect', {
        x: (centerX - barWidth / 2 + inset).toFixed(1),
        y: (baseline - height + inset).toFixed(1),
        width: (barWidth - 2 * inset).toFixed(1),
        height: (height - 2 * inset).toFixed(1),
        rx: Math.min(DRIVE_BAR_MAX_RADIUS_PX, barWidth / 2),
        class: 'suite',
      }),
      'Prochaine, vers le ' +
        rkShortDate(next.date) +
        ' : ' +
        formatNumber(next.moyenne) +
        ' € en moyenne'
    )
  );
  driveAppendText(chart, {
    x: centerX,
    y: (baseline - height - DRIVE_RHYTHM.valueGap).toFixed(1),
    text: formatNumber(Math.round(next.moyenne)),
    cls: 'val auj',
  });
  driveAppendText(chart, {
    x: centerX,
    y: DRIVE_RHYTHM.dateY,
    text: rkShortDate(next.date, 'court'),
    cls: 'leg auj',
  });
}
function driveRenderTimeline(next, past) {
  const row = el('div', 'dv-timeline');
  const shown = past.slice(-2);
  shown.forEach((order, index) => {
    if (index > 0) row.appendChild(el('span', 'dv-tl-track'));
    const node = el('div', 'dv-tl-node');
    node.appendChild(el('i', 'dv-tl-dot'));
    node.appendChild(el('span', null, rkShortDate(order.retrait, 'court')));
    row.appendChild(node);
  });
  row.appendChild(el('span', 'dv-tl-track dashed'));
  const nextNode = el('div', 'dv-tl-node is-next');
  nextNode.appendChild(el('i', 'dv-tl-dot next'));
  nextNode.appendChild(el('span', null, rkShortDate(next.date, 'court')));
  row.appendChild(nextNode);
  return row;
}
function driveRenderRhythm(next) {
  const past = (next.historique || [])
    .filter((pastOrder) => pastOrder.retrait)
    .slice(-DRIVE_RHYTHM.maxOrders);
  if (past.length < 2 || !next.date) return null;
  const priced = past.filter((pastOrder) => pastOrder.montant != null);
  if (priced.length < 2) return driveRenderTimeline(next, past);
  const box = el('div', 'dv-rythme');
  const draw = (width) => driveRhythmSvg(next, past, width);
  box.appendChild(draw(DRIVE_FIRST_WIDTH_PX));
  rkFitWidth(box, draw);
  return box;
}
function driveRhythmSvg(next, orders, width) {
  const cfg = DRIVE_RHYTHM;
  const chart = driveRenderVisual(width);
  const past = orders.slice(1 - Math.floor((width - 2 * cfg.side) / cfg.minSlot));
  const slots = past.length + (next.moyenne ? 1 : 0);
  const slotWidth = (width - 2 * cfg.side) / slots;
  const amounts = past
    .map((pastOrder) => pastOrder.montant || 0)
    .filter(Boolean)
    .concat(next.moyenne ? [next.moyenne] : []);
  const top = Math.max.apply(null, amounts.concat([1]));
  const floor = Math.min.apply(null, amounts.concat([top])) * cfg.floorRatio;
  const ctx = {
    past: past.length,
    slots,
    baseline: cfg.baseline,
    barWidth: Math.min(cfg.maxBarWidth, slotWidth - cfg.barGap),
    centerX: (index) => cfg.side + slotWidth * (index + DRIVE_SLOT_CENTER_RATIO),
    barHeight: (value) =>
      cfg.topPadding +
      Math.max(0, (value - floor) / (top - floor || 1)) *
        (cfg.baseline - cfg.headroom - cfg.topPadding),
    dateEvery: Math.ceil(cfg.dateMinWidth / slotWidth),
    glass: barsGlassLayer(chart, { width, height: DRIVE_VISUAL_HEIGHT_PX }),
  };
  chart.appendChild(
    svg('line', {
      x1: 0,
      x2: width,
      y1: cfg.baseline + DRIVE_CRISP_LINE_OFFSET_PX,
      y2: cfg.baseline + DRIVE_CRISP_LINE_OFFSET_PX,
      class: 'base',
    })
  );
  past.forEach((order, index) => {
    driveAppendOrderBar({ chart, order, index, ctx });
  });
  if (next.moyenne) driveAppendNextBar(chart, next, ctx);
  return chart;
}
function driveRenderWeek(week) {
  if (week.budget == null) return null;
  const drive = Math.max(0, week.drive || 0);
  const others = Math.max(0, week.autres || 0);
  const scale = Math.max(week.budget, drive + others, 1);
  const track = el('div', 'dv-week-gauge');
  if (drive + others > week.budget) {
    track.style.setProperty('--limit', (week.budget / scale) * 100 + '%');
  } else if (week.jours > 0) {
    track.style.setProperty('--elapsed', (1 - week.jours / DRIVE_WEEK_DAYS) * 100 + '%');
  }
  if (drive > 0) {
    const driveBar = el('span', 'dv-gauge-seg drive');
    driveBar.style.width = ((drive / scale) * 100).toFixed(2) + '%';
    track.appendChild(driveBar);
  }
  if (others > 0) {
    const otherBar = el('span', 'dv-gauge-seg autres');
    otherBar.style.width = ((others / scale) * 100).toFixed(2) + '%';
    track.appendChild(otherBar);
  }
  return track;
}
function driveDueAisles(reorder) {
  const aisles = (reorder.rayons || [])
    .filter(([, due]) => due > 0)
    .sort(([, dueA], [, dueB]) => dueB - dueA)
    .map(([label, due]) => ({ label, due }));
  if (aisles.length <= DRIVE_AISLE_MAX_ROWS) return aisles;
  const rest = aisles.splice(DRIVE_AISLE_MAX_ROWS - 1);
  const due = rest.reduce((sum, aisle) => sum + aisle.due, 0);
  return [...aisles, { label: 'Autres rayons', due }];
}
function driveTangentSpots(first, second, radius) {
  const dx = second.x - first.x;
  const dy = second.y - first.y;
  const span = Math.hypot(dx, dy);
  const reachA = first.r + radius + DRIVE_BUBBLE_GAP;
  const reachB = second.r + radius + DRIVE_BUBBLE_GAP;
  if (!span || span > reachA + reachB) return [];
  const along = (reachA * reachA - reachB * reachB + span * span) / (2 * span);
  const across = Math.sqrt(Math.max(0, reachA * reachA - along * along));
  const midX = first.x + (dx * along) / span;
  const midY = first.y + (dy * along) / span;
  return [
    { x: midX - (dy * across) / span, y: midY + (dx * across) / span },
    { x: midX + (dy * across) / span, y: midY - (dx * across) / span },
  ];
}
function driveSpotIsFree(spot, radius, placed) {
  return placed.every(
    (circle) =>
      Math.hypot(spot.x - circle.x, spot.y - circle.y) >=
      circle.r + radius + DRIVE_BUBBLE_GAP - DRIVE_BUBBLE_EPSILON
  );
}
function driveBubbleCentre(placed) {
  const area = placed.reduce((sum, c) => sum + c.r * c.r, 0);
  return {
    x: placed.reduce((sum, c) => sum + c.x * c.r * c.r, 0) / area,
    y: placed.reduce((sum, c) => sum + c.y * c.r * c.r, 0) / area,
  };
}
function driveBubbleSpot(placed, radius) {
  if (placed.length === 1) {
    return { x: placed[0].r + radius + DRIVE_BUBBLE_GAP, y: 0 };
  }
  const centre = driveBubbleCentre(placed);
  let best = null;
  placed.forEach((first, index) => {
    placed.slice(index + 1).forEach((second) => {
      driveTangentSpots(first, second, radius).forEach((spot) => {
        if (!driveSpotIsFree(spot, radius, placed)) return;
        const distance = Math.hypot(spot.x - centre.x, spot.y - centre.y);
        if (!best || distance < best.distance) best = { ...spot, distance };
      });
    });
  });
  return best || { x: 0, y: placed.reduce((low, c) => Math.max(low, c.y + c.r), 0) + radius };
}
function driveBubbleLayout(counts) {
  const placed = [];
  counts.forEach((count) => {
    const radius = Math.sqrt(Math.max(count, DRIVE_BUBBLE_EPSILON));
    const spot = placed.length ? driveBubbleSpot(placed, radius) : { x: 0, y: 0 };
    placed.push({ x: spot.x, y: spot.y, r: radius });
  });
  if (!placed.length) return { ratio: 1, circles: [] };
  const left = Math.min(...placed.map((c) => c.x - c.r));
  const right = Math.max(...placed.map((c) => c.x + c.r));
  const top = Math.min(...placed.map((c) => c.y - c.r));
  const bottom = Math.max(...placed.map((c) => c.y + c.r));
  const width = right - left;
  const height = bottom - top;
  const circles = placed.map((c) => ({
    x: (c.x - left) / width,
    y: (c.y - top) / height,
    size: (2 * c.r) / width,
  }));
  return { ratio: width / height, circles };
}
const DRIVE_PERCENT = 100;
function driveAisleBubbles(reorder) {
  const aisles = driveDueAisles(reorder);
  if (!aisles.length) return null;
  const layout = driveBubbleLayout(aisles.map(({ due }) => due));
  const largest = aisles[0].due;
  const cloud = el('div', 'dv-bubbles');
  cloud.style.setProperty('--dv-ratio', layout.ratio.toFixed(3));
  cloud.setAttribute('role', 'img');
  cloud.setAttribute(
    'aria-label',
    'À racheter par rayon : ' + aisles.map(({ label, due }) => label + ' ' + due).join(', ')
  );
  aisles.forEach(({ label, due }, index) => {
    const spot = layout.circles[index];
    const bubble = el('div', 'dv-bubble');
    bubble.setAttribute('data-rayon', DRIVE_AISLE_TONES[label] || 'autres');
    bubble.style.setProperty('left', (spot.x * DRIVE_PERCENT).toFixed(2) + '%');
    bubble.style.setProperty('top', (spot.y * DRIVE_PERCENT).toFixed(2) + '%');
    bubble.style.setProperty('width', (spot.size * DRIVE_PERCENT).toFixed(2) + '%');
    if (due / largest < DRIVE_BUBBLE_LABEL_SHARE) bubble.classList.add('dv-small');
    bubble.title = label + ' · ' + due;
    bubble.appendChild(createIcon(DRIVE_AISLE_ICONS[label] || 'rk-colis'));
    bubble.appendChild(el('b', null, String(due)));
    bubble.appendChild(el('small', null, label));
    cloud.appendChild(bubble);
  });
  return cloud;
}
function driveSheetProductRows(products) {
  const list = el('ul', 'rk-liste dv-products');
  products.forEach(([name, quantity, unitPrice]) => {
    const price =
      unitPrice != null ? driveFormatEuros(quantity * unitPrice, false) : 'prix inconnu';
    list.appendChild(
      rkListRow({
        title: (quantity > 1 ? quantity + ' × ' : '') + name,
        trailing: el('b', 'dv-product-price', price),
      })
    );
  });
  return list;
}
function driveFillSheet(panel, last) {
  rkSheetRows(panel, [
    {
      label: 'Date',
      value: rkShortDate(last.retrait, 'date+rel') + (last.creneau ? ', ' + last.creneau : ''),
    },
    { label: 'Magasin', value: last.magasin },
    {
      label: 'Montant',
      value:
        last.montant != null
          ? driveFormatEuros(last.montant, last.estime) +
            (last.estime ? ' · estimé d’après les produits' : '')
          : 'pas encore connu',
    },
    {
      label: 'Articles',
      value:
        last.articles +
        ' article' +
        (last.articles > 1 ? 's' : '') +
        ', ' +
        last.produits +
        ' produit' +
        (last.produits > 1 ? 's' : ''),
    },
  ]);
  (last.rayons || []).forEach(([aisle, products]) => {
    panel.appendChild(el('h3', null, aisle));
    panel.appendChild(driveSheetProductRows(products));
  });
}
function openDriveModal(block) {
  const last = block.derniere || {};
  rkOpenSheetModal({
    title: 'Commande du ' + rkShortDate(last.commande_le),
    subtitle: last.magasin,
    className: 'dv-sheet',
    fill: (panel) => {
      driveFillSheet(panel, last);
    },
  });
}
function driveHeadStat(last) {
  const count = last.articles || 0;
  const articles = count + ' article' + (count > 1 ? 's' : '');
  const stat = el('div', 'dv-head-stat');
  const unknown = last.montant == null;
  const value = unknown ? articles : driveFormatEuros(last.montant, last.estime);
  const price = el('b', null, value);
  if (!unknown && last.estime) price.appendChild(el('small', null, ' estimé'));
  stat.appendChild(price);
  stat.appendChild(el('small', null, unknown ? 'Prix inconnu' : articles));
  return stat;
}
function driveDayContent(isOrder, isPickup) {
  if (isOrder) return { icon: 'courses', label: 'Commande' };
  if (isPickup) return { icon: 'rk-sac', label: 'Faite' };
  return { icon: 'agenda', label: '' };
}
function driveCalendar(iso, today, pickup) {
  const date = rkShortDateParse(iso, false);
  const offset = (date.getDay() + DRIVE_WEEK_DAYS - 1) % DRIVE_WEEK_DAYS;
  date.setDate(date.getDate() - offset);
  const track = el('ol', 'dv-calendar');
  track.setAttribute('aria-label', 'Semaine de la prochaine commande');
  const days = RK_WEEK_SHORT.map((name, index) => {
    const isoDay = rkIsoDay(date);
    const content = driveDayContent(index === offset, isoDay === pickup);
    const cell = el('li', index === offset ? 'choisi' : '');
    if (!content.label) cell.setAttribute('data-vide', '');
    track.appendChild(cell);
    const num = String(date.getDate());
    date.setDate(date.getDate() + 1);
    return { ...content, day: rkCapitalize(name), num, today: isoDay === today };
  });
  return rkFillWeekDays(track, days);
}
function driveAction(panel, title, action, container = panel) {
  const label = el('div', 'dv-label', title);
  rkMakeFocusableAction(container, action);
  label.appendChild(createIcon('chevron'));
  panel.appendChild(label);
}
function driveNextPanel(next) {
  const panel = el('div', 'dv-next');
  driveAction(panel, 'Prochaine commande', () => driveOpenHistory(next));
  panel.appendChild(el('b', null, rkCapitalize(rkShortDate(next.date))));
  panel.appendChild(el('span', null, rkCapitalize(rkShortDate(next.date, 'rel'))));
  return panel;
}
function driveOpenHistory(next) {
  rkOpenSheetModal({
    title: 'Tes commandes',
    subtitle: 'Courses',
    className: 'dv-sheet',
    fill: (panel) => {
      if (next.date) {
        rkSheetRows(panel, [
          { label: 'Prochaine commande', value: rkShortDate(next.date, 'date+rel') },
          {
            label: 'Panier moyen',
            value: next.moyenne != null ? formatNumber(next.moyenne) + ' €' : null,
          },
        ]);
      }
      const chart = driveRenderRhythm(next);
      if (chart) panel.appendChild(chart);
      const rows = el('ul', 'rk-liste');
      (next.historique || [])
        .slice()
        .reverse()
        .forEach((order) => {
          rows.appendChild(
            rkListRow({
              title: rkShortDate(order.retrait),
              trailing: driveHeadStat(order),
            })
          );
        });
      panel.appendChild(rows);
    },
  });
}
function driveHead(block) {
  const last = block.derniere;
  const day = rkShortDate(last.retrait, 'court');
  const title = last.a_retirer ? 'Prévue le ' + day : 'Commande du ' + day;
  const count = last.articles || 0;
  const articles = count + ' article' + (count > 1 ? 's' : '');
  const unknown = last.montant == null;
  const detail = [
    last.creneau,
    rkShortDate(last.retrait, 'rel'),
    unknown ? 'prix inconnu' : '',
    !unknown && last.estime ? 'estimé' : '',
  ];
  const value = unknown ? articles : driveFormatEuros(last.montant, last.estime);
  return rkListRow({
    picture: 'rk-ordo',
    className: last.a_retirer ? 'dv-pickup is-pending' : 'dv-pickup',
    title,
    subtitle: detail.filter(Boolean).join(' · '),
    trailing: el('b', null, value),
    onOpen: () => openDriveModal(block),
  });
}
function driveAverageRow(next) {
  const orders = next.historique || [];
  const amounts = orders.map((order) => order.montant);
  const count = next.moyenne == null ? orders.length : amounts.filter(Boolean).length;
  const amount = next.moyenne != null ? el('b', null, formatNumber(next.moyenne) + ' €') : null;
  return rkListRow({
    picture: 'rk-horloge',
    className: 'dv-history',
    title: amount ? 'Panier moyen' : 'Historique',
    subtitle: count + (count > 1 ? ' commandes' : ' commande'),
    trailing: amount,
    onOpen: () => driveOpenHistory(next),
  });
}
function driveOpenWeek(week) {
  rkOpenSheetModal({
    title: 'Budget alimentaire',
    subtitle: 'Cette semaine',
    className: 'dv-sheet',
    fill: (panel) => {
      rkSheetRows(panel, [
        { label: 'Budget', value: driveFormatEuros(week.budget, false) },
        {
          label: week.estime ? 'Drive estimé' : 'Drive',
          value: driveFormatEuros(week.drive || 0, week.estime),
        },
        {
          label: 'Autre alimentation',
          value: driveFormatEuros(Math.max(0, week.autres || 0), false),
        },
      ]);
      panel.appendChild(driveRenderWeek(week));
    },
  });
}
function driveWeekRow(week) {
  const sum = (week.drive || 0) + Math.max(0, week.autres || 0);
  const over = sum > week.budget + DRIVE_BUDGET_TOLERANCE_EUR;
  const balance = week.budget - sum;
  const remaining = Math.round(over ? -balance : Math.max(0, balance));
  const days =
    week.jours > 0
      ? 'encore ' + week.jours + (week.jours > 1 ? ' jours' : ' jour')
      : 'dernier jour';
  const spent = rkFormatNbsp(
    formatNumber(Math.round(sum)) + ' € sur ' + formatNumber(Math.round(week.budget)) + ' €'
  );
  const detail = [spent, week.estime ? 'estimé' : '', days].filter(Boolean).join(' · ');
  return rkListRow({
    picture: 'rk-tirelire',
    className: over ? 'dv-budget is-over' : 'dv-budget',
    title: over ? 'Dépassement' : 'Budget restant',
    subtitle: detail,
    trailing: el('b', null, formatNumber(remaining) + ' €'),
    onOpen: () => driveOpenWeek(week),
  });
}
function driveReorderRow(reorder, card) {
  const count = reorder.n || 0;
  return rkListRow({
    picture: 'courses',
    className: 'dv-due',
    title: count ? 'À racheter' : 'Rien à racheter',
    subtitle: 'Sur ' + reorder.habituels + ' habituels',
    trailing: count ? el('b', null, count + ' produit' + (count > 1 ? 's' : '')) : null,
    onOpen: () => {
      const shopping = card.closest('.diapo')?.querySelector('.carte.liste');
      if (shopping) shopping.scrollIntoView({ behavior: 'smooth', block: 'start' });
    },
  });
}
function driveSessionTier(block, card) {
  const next = block.prochaine || {};
  const reorder = block.racheter || {};
  const tier = el('div', 'dv-session');
  if (next.date) tier.appendChild(driveNextPanel(next));
  const rows = el('ul', 'rk-liste dv-orders');
  if (reorder.habituels) rows.appendChild(driveReorderRow(reorder, card));
  if (block.semaine?.budget != null) rows.appendChild(driveWeekRow(block.semaine));
  if (block.derniere?.retrait) rows.appendChild(driveHead(block));
  if (next.historique?.length) rows.appendChild(driveAverageRow(next));
  if (rows.children.length) tier.appendChild(rows);
  return tier;
}
function driveAisleTier(reorder) {
  const bubbles = reorder.habituels ? driveAisleBubbles(reorder) : null;
  if (!bubbles) return null;
  const tier = el('div', 'dv-basket');
  tier.appendChild(bubbles);
  tier.appendChild(el('small', null, 'Par rayon'));
  return tier;
}
function renderOrdersBlock(block) {
  const card = el('div', 'carte dv');
  const next = block.prochaine || {};
  const tiers = el('div', 'dv-tiers');
  if (next.date) {
    const today = rkIsoDay(new Date());
    tiers.appendChild(driveCalendar(next.date, today, block.derniere?.retrait));
  }
  const session = driveSessionTier(block, card);
  if (session.children.length) tiers.appendChild(session);
  const aisles = driveAisleTier(block.racheter || {});
  if (aisles) tiers.appendChild(aisles);
  if (tiers.children.length) card.appendChild(tiers);
  return card;
}
