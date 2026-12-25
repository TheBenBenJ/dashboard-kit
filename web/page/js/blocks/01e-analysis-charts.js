const POLYLINE_PRECISION = 1e5;
const POLYLINE_CHAR_OFFSET = 63;
const POLYLINE_CHUNK_MASK = 0x1f;
const POLYLINE_CONTINUE_BIT = 0x20;
const POLYLINE_CHUNK_BITS = 5;
function polylineReadDelta(encoded, cursor) {
  let chunk;
  let shift = 0;
  let result = 0;
  do {
    chunk = encoded.charCodeAt(cursor.index++) - POLYLINE_CHAR_OFFSET;
    result |= (chunk & POLYLINE_CHUNK_MASK) << shift;
    shift += POLYLINE_CHUNK_BITS;
  } while (chunk >= POLYLINE_CONTINUE_BIT);
  return result & 1 ? ~(result >> 1) : result >> 1;
}
function decodePolyline(encoded) {
  const points = [];
  const cursor = { index: 0 };
  let lat = 0;
  let lng = 0;
  while (cursor.index < encoded.length) {
    lat += polylineReadDelta(encoded, cursor);
    lng += polylineReadDelta(encoded, cursor);
    points.push([lat / POLYLINE_PRECISION, lng / POLYLINE_PRECISION]);
  }
  return points;
}
const ROUTE_DEFAULT_WIDTH_PX = 200;
const ROUTE_DEFAULT_HEIGHT_PX = 90;
const ROUTE_PADDING_PX = 8;
const ROUTE_MIN_SPAN = 1e-5;
const ROUTE_START_RADIUS_PX = 3;
const DEGREES_PER_HALF_TURN = 180;
function renderRouteSvg(encoded, width, height) {
  const points = decodePolyline(encoded);
  if (points.length < 2) return null;
  width = width || ROUTE_DEFAULT_WIDTH_PX;
  height = height || ROUTE_DEFAULT_HEIGHT_PX;
  const lats = points.map(([lat]) => lat);
  const lngs = points.map(([, lng]) => lng);
  const latMin = Math.min.apply(null, lats);
  const latMax = Math.max.apply(null, lats);
  const lngMin = Math.min.apply(null, lngs);
  const lngMax = Math.max.apply(null, lngs);
  const cosLat = Math.cos((((latMin + latMax) / 2) * Math.PI) / DEGREES_PER_HALF_TURN);
  const lngSpan = (lngMax - lngMin) * cosLat || ROUTE_MIN_SPAN;
  const latSpan = latMax - latMin || ROUTE_MIN_SPAN;
  const scale = Math.min(
    (width - 2 * ROUTE_PADDING_PX) / lngSpan,
    (height - 2 * ROUTE_PADDING_PX) / latSpan
  );
  const offsetX = (width - lngSpan * scale) / 2;
  const offsetY = (height - latSpan * scale) / 2;
  const path = points
    .map(
      ([lat, lng], i) =>
        (i ? 'L' : 'M') +
        (offsetX + (lng - lngMin) * cosLat * scale).toFixed(1) +
        ',' +
        (offsetY + (latMax - lat) * scale).toFixed(1)
    )
    .join('');
  const root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    class: 'trace',
    'aria-hidden': 'true',
  });
  root.appendChild(svg('path', { d: path }));
  const [firstLat, firstLng] = points[0];
  root.appendChild(
    svg('circle', {
      cx: (offsetX + (firstLng - lngMin) * cosLat * scale).toFixed(1),
      cy: (offsetY + (latMax - firstLat) * scale).toFixed(1),
      r: ROUTE_START_RADIUS_PX,
    })
  );
  return root;
}
const SUMMARY_FIGURE_SOURCE =
  '[+\\-−]?\\d[\\d \\u00a0\\u202f]*(?:[,.]\\d+)?(?:\\s?(?:k€|€|%|km|kcal)(?![\\wé]))?';
const SUMMARY_NOT_DATE_SOURCE =
  '(?!(?:janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc|h\\b))';
const SUMMARY_LINE_PATTERN = new RegExp(
  '^(' + SUMMARY_FIGURE_SOURCE + ')\\s+' + SUMMARY_NOT_DATE_SOURCE + '(\\S.*)$',
  'i'
);
function rkReadingDomain(point, itemName, clubs) {
  if (point.marque) return rkResolveBrand(point.marque) || rkResolveMerchant(point.marque);
  return (
    rkResolveBrand(itemName) ||
    rkResolveBrand(point.texte) ||
    (clubs ? rkResolveClub(itemName + ' ' + (point.texte || '')) : null)
  );
}
const RK_LIGHT_LEVEL_COUNT = { rouge: 1, orange: 2, vert: 3 };
function rkReadingStatusLight(value) {
  const lowered = String(value || '').toLowerCase();
  const color = ['rouge', 'orange', 'vert'].filter((name) => lowered.indexOf(name) >= 0)[0] || '';
  const filled = RK_LIGHT_LEVEL_COUNT[color] || 0;
  const gauge = el('span', 'rk-pc-segs');
  gauge.setAttribute('role', 'img');
  gauge.setAttribute('aria-label', color ? 'Feu ' + color : 'Feu');
  for (let i = 0; i < 3; i += 1) gauge.appendChild(el('i', i < filled ? 'seg on' : 'seg'));
  return gauge;
}
function readingTagSections(blocks, themeId) {
  (blocks || []).forEach((block) => {
    if (block.type === 'deux') readingTagSections(block.blocs, themeId);
    else if (block._section === undefined) block._section = themeId;
  });
}
function rkReadingSection(block) {
  if (block._section === undefined) {
    briefs.forEach((brief) => {
      (brief.themes || []).forEach((theme) => {
        readingTagSections(theme.blocs, theme.id);
      });
    });
    if (block._section === undefined) block._section = null;
  }
  return block._section;
}
const READING_ACTION_SCROLL_DELAY_MS = 350;
const READING_CURVE_UNITS = /^(ms|bpm)$/;
function readingBarHint(viz, value, i) {
  const label = (viz.libelles || [])[i];
  const text =
    value == null ? 'pas de relevé' : formatNumber(value) + (viz.unite ? ' ' + viz.unite : '');
  return (label ? label + ' : ' : '') + text;
}
function readingBars(viz) {
  const values = viz.valeurs || [];
  const strong = viz.forts || [];
  const chart = rkMiniBars(values, {
    count: values.length,
    strong: strong.some((isStrong) => !isStrong) ? strong : null,
  });
  if (chart)
    chart.querySelectorAll('.rk-mb-r>span').forEach((bar, i) => {
      bar.title = readingBarHint(viz, values[i], i);
    });
  return chart;
}
function readingDays(days) {
  if (!days.length) return null;
  const week = el('div', 'rk-viz rk-sem');
  days.forEach((day) => {
    const cell = el('span');
    const mark = el('i', (day.fait ? 'fait' : '') + (day.auj ? ' auj' : ''));
    mark.style.setProperty('--c', 'var(--t)');
    mark.title = (day.libelle || '') + (day.fait ? ' : rempli' : ' : pas rempli');
    cell.appendChild(mark);
    cell.appendChild(document.createTextNode(day.court || ''));
    week.appendChild(cell);
  });
  return week;
}
function rkReadingVisual(viz) {
  if (viz.type === 'anneau')
    return viz.total > 0
      ? rkApplyTint(rkMiniProgress(((viz.fait || 0) / viz.total) * 100), null, viz.titre)
      : null;
  if (viz.type === 'points') return rkMiniSparkline((viz.points || []).map(([, value]) => value));
  if (viz.type === 'jours') return readingDays(viz.jours || []);
  if (viz.type !== 'barres') return null;
  return READING_CURVE_UNITS.test(viz.unite || '')
    ? rkMiniSparkline(viz.valeurs || [])
    : readingBars(viz);
}
function rkReadingAction(action) {
  return rkButton(action.libelle, {
    onClick: (button, event) => {
      if (event) event.stopPropagation();
      const targetIndex = briefs[dayIndex].themes.findIndex(
        (theme) => theme.id === action.rubrique
      );
      if (targetIndex >= 0 && targetIndex !== themeIndex) goToTheme(targetIndex);
      setTimeout(
        () => {
          const target = [].slice
            .call(document.querySelectorAll(action.cible || '#rien'))
            .filter((node) => node.offsetParent)[0];
          if (target) target.scrollIntoView({ block: 'center', behavior: 'smooth' });
        },
        targetIndex >= 0 && targetIndex !== themeIndex ? READING_ACTION_SCROLL_DELAY_MS : 0
      );
    },
  });
}
const ANALYSIS_MAX_COLUMNS = 5;
const ANALYSIS_FIVE_COLUMNS = 5;
const ANALYSIS_FEW_POINTS = 3;
const ANALYSIS_TRUNCATED_SUBTITLE_LENGTH = 110;
function analysisFillHeader(header, block) {
  const match = SUMMARY_LINE_PATTERN.exec(block.titre || '');
  const lightMatch = block.feu && /^(Feu \S+)\s*:\s*(.+)$/.exec(block.titre || '');
  if (lightMatch) {
    const textBox = el('div');
    header.classList.add('a-feu');
    textBox.appendChild(el('b', null, lightMatch[1]));
    textBox.appendChild(
      el('span', null, lightMatch[2].charAt(0).toUpperCase() + lightMatch[2].slice(1))
    );
    header.appendChild(textBox);
    header.appendChild(rkReadingStatusLight(block.feu));
  } else if (match) {
    header.appendChild(el('b', null, match[1]));
    header.appendChild(el('span', null, match[2]));
  } else header.textContent = block.titre || '';
}
function analysisSplitVisuals(points, fallbackIcon) {
  const cells = [];
  const visuals = [];
  const rest = points.filter((point) => {
    const drawing = point.viz && !point.items ? rkReadingVisual(point.viz) : null;
    if (!drawing) return true;
    point.teinte = rkChartColor(String(point.nom || point.titre || '')) || point.teinte;
    cells.push({
      libelle: String(point.nom || point.titre || '').replace(/[.:]\s*$/, ''),
      valeur: point.valeur != null && point.valeur !== '' ? String(point.valeur) : '–',
      note: String(point.sous != null ? point.sous : point.texte || '').replace(/\.\s*$/, ''),
      ico: point.ico || fallbackIcon,
      teinte: point.teinte,
      sans_visuel: true,
    });
    visuals.push({ drawing, point });
    return false;
  });
  return { cells, visuals, rest };
}
function analysisBuildBanner(cells, visuals) {
  const banner = rkKpiBanner(cells, 'lecture');
  banner.classList.add('plat');
  [].forEach.call(banner.querySelectorAll('.rk-kpi'), (kpi, i) => {
    analysisDecorateKpi(kpi, visuals[i]);
  });
  return banner;
}
function analysisDecorateKpi(kpi, visual) {
  const { drawing, point } = visual;
  const icon = kpi.querySelector('.rk-kpi-ic');
  if (icon && point.teinte) {
    icon.classList.add('rk-lc-ic');
    icon.style.setProperty('--ic', 'var(--' + point.teinte + ')');
  }
  kpi.style.setProperty('--t', 'var(--' + (point.teinte || 'rk-bleu') + ')');
  kpi.appendChild(drawing);
  if (point.detail && point.texte)
    rkMakeFocusableAction(kpi, () => {
      rkOpenSheetModal({
        title: String(point.nom || point.titre || '').replace(/[.:]\s*$/, ''),
        fill: (sheet) => {
          sheet.appendChild(el('p', null, point.texte));
        },
      });
    });
}
function analysisAppendItems(row, items) {
  row.classList.add('a-items');
  const itemsBox = el('div', 'rk-lc-items');
  items.forEach((entry) => {
    const chip = el('span', 'rk-lc-item');
    const brand = rkResolveBrand(entry.marque || entry.nom);
    if (brand) chip.appendChild(rkLogo(brand, entry.nom, 'mini'));
    chip.appendChild(document.createTextNode(entry.nom));
    if (entry.valeur) chip.appendChild(el('b', null, rkFormatNbsp(entry.valeur)));
    itemsBox.appendChild(chip);
  });
  row.querySelector('.rk-li-tx').appendChild(itemsBox);
}
function analysisBuildPointRow(point, context) {
  const { block, section, fallbackIcon, seen, list } = context;
  const itemName = String(point.nom || point.titre || '').replace(/[.:]\s*$/, '');
  const sentence = block.isFull ? point.texte || point.sous : (point.sous ?? point.texte);
  const subtitle = block.isFull ? sentence || '' : String(sentence || '').replace(/\.\s*$/, '');
  const domain =
    point.items || (point.ico && PICTO_FIRST_SECTIONS[section])
      ? null
      : rkReadingDomain(point, String(point.titre || '').replace(/[.:]\s*$/, ''), block.clubs);
  const isNewLogo = domain && !seen[domain];
  const iconKey = point.ico || fallbackIcon;
  if (domain) seen[domain] = 1;
  const trailing = [];
  if (point.valeur) trailing.push(el('span', 'rk-lc-v', point.valeur));
  if (point.action) trailing.push(rkReadingAction(point.action));
  const row = rkListRow({
    picture: isNewLogo ? rkLogo(domain, itemName) : createIcon(iconKey),
    title: itemName,
    subtitle,
    trailing: trailing.length ? trailing : null,
    onOpen:
      !block.isFull &&
      (point.detail || (subtitle.length > ANALYSIS_TRUNCATED_SUBTITLE_LENGTH && point.texte))
        ? (event) => {
            if (event) event.stopPropagation();
            rkOpenSheetModal({
              title: itemName,
              subtitle: block.sur_titre || 'Lecture du jour',
              fill: (sheet) => {
                sheet.appendChild(el('p', null, point.texte));
              },
            });
          }
        : null,
  });
  if (point.action) row.querySelector('.rk-li-dr .rk-btn').classList.add('rk-lc-act');
  row.dataset.ton = point.ton || 'info';
  if (isNewLogo) row.classList.add('rk-lc-logo');
  else {
    row.dataset.sujet = iconKey;
    row.style.setProperty('--rk-sujet', 'var(--' + (point.teinte || 'rk-bleu') + ')');
  }
  if (point.ton && point.ton !== 'info')
    rkStatusDot(row);
  if (point.items) analysisAppendItems(row, point.items);
  return row;
}
function renderAnalysisBlock(block) {
  const card = el('div', 'carte lecture');
  const header = el('h4', 'rk-lc-tete');
  const list = el('ul', 'rk-liste rk-lc');
  const points = block.points || [];
  const section = rkReadingSection(block);
  const fallbackIcon =
    section === 'maison' ? 'telecommande' : ICONS[section] ? section : 'activite';
  list.style.setProperty('--rk-lc-n', Math.max(1, Math.min(ANALYSIS_MAX_COLUMNS, points.length)));
  if (points.length >= ANALYSIS_FIVE_COLUMNS) list.classList.add('cinq');
  analysisFillHeader(header, block);
  card.appendChild(header);
  const { cells, visuals, rest } = analysisSplitVisuals(points, fallbackIcon);
  if (cells.length) card.appendChild(analysisBuildBanner(cells, visuals));
  const context = { block, section, fallbackIcon, seen: {}, list };
  rest.forEach((point) => {
    list.appendChild(analysisBuildPointRow(point, context));
  });
  if (rest.length < ANALYSIS_FEW_POINTS) list.classList.add('peu');
  if (rest.length || !cells.length) card.appendChild(list);
  return card;
}
function renderAnalysisText(block) {
  rkReadingSection(block);
  const points = (block.points || []).map((point) =>
    Object.assign({}, point, { viz: null, action: null })
  );
  const card = renderAnalysisBlock(Object.assign({}, block, { points, isFull: true }));
  card.querySelector('.rk-lc-tete').remove();
  return card;
}
const DONUT_VIEWBOX_PX = 120;
const DONUT_CENTER_PX = 60;
const DONUT_RADIUS_PX = 46;
const DONUT_STROKE_PX = 20;
const DONUT_PART_GAP = 0.004;
const DONUT_CLOSE_EPSILON = 0.001;
const DONUT_CAP_ANGLE = DONUT_STROKE_PX / 2 / DONUT_RADIUS_PX;
const DONUT_TRACK_COLOR = 'surface-2';
const DONUT_PERCENT = 100;
const DONUT_TITLE_Y_PX = 66;
const DONUT_TITLE_WITH_SUB_Y_PX = 61;
const DONUT_SUB_Y_PX = 75;
const DONUT_SUB_FONT_PX = 9;
const DONUT_FONT_SIZES = [
  { maxLength: 4, px: 22 },
  { maxLength: 5, px: 19 },
  { maxLength: 7, px: 16 },
  { maxLength: 8, px: 14 },
];
const DONUT_FONT_SMALLEST_PX = 12;
function arc(cx, cy, radius, from, to) {
  const x0 = cx + radius * Math.sin(from);
  const y0 = cy - radius * Math.cos(from);
  const x1 = cx + radius * Math.sin(to);
  const y1 = cy - radius * Math.cos(to);
  return (
    'M' +
    x0.toFixed(2) +
    ',' +
    y0.toFixed(2) +
    'A' +
    radius +
    ',' +
    radius +
    ' 0 ' +
    (to - from > Math.PI ? 1 : 0) +
    ' 1 ' +
    x1.toFixed(2) +
    ',' +
    y1.toFixed(2)
  );
}
function renderDonutBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  card.appendChild(rkRenderDonut(block, card));
  return card;
}
function donutCenterFontSize(length) {
  const size = DONUT_FONT_SIZES.find((entry) => length <= entry.maxLength);
  return size ? size.px : DONUT_FONT_SMALLEST_PX;
}
function donutAppendArcs({ root, block, tooltip, total }) {
  const gap = block.segments.length > 1 ? DONUT_PART_GAP : 0;
  const drawn = block.segments.filter(
    (segment) =>
      segment.valeur > 0 && !segment.legende_seule && segment.couleur !== DONUT_TRACK_COLOR
  );
  let angle = 0;
  root.appendChild(
    svg('circle', {
      class: 'rk-an-track',
      cx: DONUT_CENTER_PX,
      cy: DONUT_CENTER_PX,
      r: DONUT_RADIUS_PX,
      fill: 'none',
      stroke: 'var(--surface-2)',
      'stroke-width': DONUT_STROKE_PX,
    })
  );
  const glass = ringGlassLayer(root, DONUT_VIEWBOX_PX);
  block.segments.forEach((segment) => {
    angle = donutAppendArc(glass, segment, {
      block,
      tooltip,
      total,
      gap,
      angle,
      alone: drawn.length === 1,
    });
  });
}
function donutArcSpan({ angle, part, gap, rounded }) {
  const isFull = part >= Math.PI * 2 - DONUT_CLOSE_EPSILON;
  if (rounded && !isFull && part > DONUT_CAP_ANGLE * 2)
    return { from: angle + DONUT_CAP_ANGLE, to: angle + part - DONUT_CAP_ANGLE, rounded: true };
  return {
    from: angle,
    to: Math.min(angle + part + gap, angle + Math.PI * 2 - DONUT_CLOSE_EPSILON),
    rounded: false,
  };
}
function donutAppendArc(glass, segment, ring) {
  const { block, tooltip, total, gap, angle, alone } = ring;
  const part = (segment.valeur / total) * Math.PI * 2;
  if (part <= 0 || segment.legende_seule) return angle;
  const onTrack = segment.couleur === DONUT_TRACK_COLOR;
  const span = donutArcSpan({ angle, part, gap, rounded: alone && !onTrack });
  const arcShape = svg('path', {
    class: span.rounded ? 'rk-an-arc rk-an-alone' : 'rk-an-arc',
    d: arc(DONUT_CENTER_PX, DONUT_CENTER_PX, DONUT_RADIUS_PX, span.from, span.to),
    fill: 'none',
    stroke: onTrack ? 'transparent' : glass.paint('var(--' + segment.couleur + ')'),
    'stroke-width': DONUT_STROKE_PX,
    'stroke-linecap': 'round',
  });
  glass.layer.appendChild(arcShape);
  arcShape.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: segment.nom,
      value:
        formatNumber(segment.valeur) +
        (block.unite ? '\u00a0' + block.unite : '') +
        ' (' +
        formatNumber((segment.valeur / total) * DONUT_PERCENT, 0) +
        '\u00a0%)',
      color: 'var(--' + segment.couleur + ')',
    });
  });
  arcShape.addEventListener('mouseleave', tooltip.hide);
  return angle + part;
}
function rkRenderDonut(block, card) {
  const wrap = el('div', 'anneau');
  const root = svg('svg', {
    viewBox: '0 0 ' + DONUT_VIEWBOX_PX + ' ' + DONUT_VIEWBOX_PX,
    role: 'img',
    'aria-label': block.titre,
  });
  const tooltip = attachTooltip(card);
  const total = block.total || block.segments.reduce((sum, segment) => sum + segment.valeur, 0);
  donutAppendArcs({ root, block, tooltip, total });
  const centerText = svg('text', {
    class: 'rk-an-c1',
    x: DONUT_CENTER_PX,
    y: block.centre_sous ? DONUT_TITLE_WITH_SUB_Y_PX : DONUT_TITLE_Y_PX,
    'text-anchor': 'middle',
    style: '--an-px:' + donutCenterFontSize(String(block.centre || '').length) + 'px',
  });
  centerText.textContent = block.centre || '';
  root.appendChild(centerText);
  if (block.centre_sous) {
    const subText = svg('text', {
      class: 'rk-an-c2',
      x: DONUT_CENTER_PX,
      y: DONUT_SUB_Y_PX,
      'text-anchor': 'middle',
      style: '--an-px:' + DONUT_SUB_FONT_PX + 'px',
    });
    subText.textContent = block.centre_sous;
    root.appendChild(subText);
  }
  wrap.appendChild(root);
  const keyList = el('div', 'cle');
  block.segments.forEach((segment) => {
    const legendRow = el('div', 'rk-an-row');
    const swatch = el('i');
    swatch.style.background =
      segment.couleur === DONUT_TRACK_COLOR
        ? 'var(--v-text-2,var(--texte-3))'
        : 'var(--' + segment.couleur + ')';
    legendRow.appendChild(swatch);
    legendRow.appendChild(el('span', 'rk-an-nm', segment.nom));
    legendRow.appendChild(
      el(
        'b',
        'rk-an-val',
        formatNumber(segment.valeur) + (block.unite ? '\u00a0' + block.unite : '')
      )
    );
    if (total > 0 && !segment.legende_seule) {
      const share = (segment.valeur / total) * DONUT_PERCENT;
      const pctText = share > 0 && share < 1 ? '<\u00a01\u00a0%' : Math.round(share) + '\u00a0%';
      legendRow.appendChild(el('small', 'rk-an-pct', pctText));
    }
    keyList.appendChild(legendRow);
  });
  wrap.appendChild(keyList);
  return wrap;
}
function renderBreakdownBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const total = block.segments.reduce((sum, segment) => sum + segment.valeur, 0);
  const decimals = block.decimales != null ? block.decimales : 1;
  const isPerHundred =
    block.unite === '€' && Math.abs(total - 100) < 5 && /\b100\s*€/.test(block.titre || '');
  const centre =
    block.centre ||
    (isPerHundred
      ? '100\u00a0€'
      : formatNumber(total, decimals) + (block.unite ? ' ' + block.unite : ''));
  card.appendChild(
    rkRenderDonut(
      {
        titre: block.titre,
        unite: block.unite,
        total: total,
        centre: centre,
        centre_sous: isPerHundred ? 'facturés' : block.centre_sous,
        segments: block.segments,
      },
      card
    )
  );
  return card;
}
const MULTILINE_MARGIN_LEFT_PX = 40;
const MULTILINE_MARGIN_BOTTOM_PX = 24;
const MULTILINE_MARGIN_TOP_PX = 24;
const MULTILINE_END_LABEL_PADDING_PX = 19;
const MULTILINE_SINGLE_RIGHT_PX = 14;
const MULTILINE_NARROW_WIDTH_PX = 500;
const MULTILINE_HEIGHT_NARROW_PX = 200;
const MULTILINE_HEIGHT_WIDE_PX = 230;
const MULTILINE_DEFAULT_WIDTH_PX = 560;
const MULTILINE_AXIS_STEP = 5;
const MULTILINE_MONTH_START = 5;
const MULTILINE_MONTH_END = 7;
const MULTILINE_DAY_START = 8;
const MULTILINE_DAY_END = 10;
const MULTILINE_GRID_LINES = 2;
const MULTILINE_TICK_GAP_PX = 6;
const MULTILINE_TICK_DROP_PX = 4;
const MULTILINE_DATE_BASELINE_PX = 6;
const MULTILINE_FILL_OPACITY = 0.14;
const MULTILINE_STROKE_PX = 2.5;
const MULTILINE_LONE_DOT_RADIUS_PX = 3.2;
const MULTILINE_BAND_DOT_RADIUS_PX = 3.2;
const MULTILINE_END_LABEL_GAP_PX = 13;
const MULTILINE_END_LABEL_X_PX = 13;
const ANALYSIS_MS_PER_DAY = 864e5;
const NOON_SUFFIX = 'T12:00:00';
function linesBuildModel(block) {
  const all = [];
  block.series.forEach((dataSeries) => {
    dataSeries.points.forEach(([, value]) => {
      all.push(value);
    });
  });
  const floor = Math.floor(Math.min.apply(null, all) / MULTILINE_AXIS_STEP) * MULTILINE_AXIS_STEP;
  const ceiling = Math.ceil(Math.max.apply(null, all) / MULTILINE_AXIS_STEP) * MULTILINE_AXIS_STEP;
  let count = block.series[0].points.length;
  let days = block.series[0].points.map(([day]) => day);
  let valuesBySeries = block.series.map((dataSeries) =>
    dataSeries.points.map(([, value]) => value)
  );
  const mean = block.series.map(
    (dataSeries) =>
      dataSeries.points.reduce((sum, [, value]) => sum + value, 0) / dataSeries.points.length
  );
  const constant = block.series.map((dataSeries) =>
    dataSeries.points.every(([, value]) => value === dataSeries.points[0][1])
  );
  if (block.axe_jours && days.length > 1) {
    const firstDate = new Date(days[0] + NOON_SUFFIX);
    const lastDate = new Date(days[days.length - 1] + NOON_SUFFIX);
    const dayCount = Math.round((lastDate - firstDate) / ANALYSIS_MS_PER_DAY) + 1;
    const allDays = [];
    const slotOf = {};
    for (let dayOffset = 0; dayOffset < dayCount; dayOffset++) {
      const iso = rkIsoDay(new Date(firstDate.getTime() + dayOffset * ANALYSIS_MS_PER_DAY));
      allDays.push(iso);
      slotOf[iso] = dayOffset;
    }
    valuesBySeries = block.series.map((dataSeries, k) => {
      let slots = allDays.map(() => null);
      dataSeries.points.forEach(([day, value]) => {
        if (slotOf[day] != null) slots[slotOf[day]] = value;
      });
      if (constant[k]) slots = slots.map(() => dataSeries.points[0][1]);
      return slots;
    });
    days = allDays;
    count = dayCount;
  }
  return { days, valuesBySeries, mean, constant, count, floor, ceiling };
}
function linesX(layout, index) {
  return MULTILINE_MARGIN_LEFT_PX + (index / (layout.count - 1)) * layout.plotWidth;
}
function linesY(layout, value) {
  const { marginTop, plotHeight, floor, ceiling } = layout;
  return marginTop + plotHeight - ((value - floor) / (ceiling - floor)) * plotHeight;
}
function chartAppendQuarterGrid(layout) {
  const { root, width, marginRight, marginLeft, floor, ceiling } = layout;
  for (let k = 0; k <= MULTILINE_GRID_LINES; k++) {
    const value = floor + ((ceiling - floor) * k) / MULTILINE_GRID_LINES;
    const y = layout.valueY(value);
    root.appendChild(
      svg('line', {
        x1: marginLeft,
        x2: width - marginRight,
        y1: y,
        y2: y,
        stroke: 'var(--v-line,var(--trait))',
        'stroke-dasharray': '2 4',
      })
    );
    const label = svg('text', {
      x: marginLeft - MULTILINE_TICK_GAP_PX,
      y: y + MULTILINE_TICK_DROP_PX,
      'text-anchor': 'end',
    });
    label.textContent = formatNumber(value);
    root.appendChild(label);
  }
}
function chartRunPath(run) {
  return rkSmoothPath(
    run.map((point) => {
      const [x, y] = point.split(',');
      return { x: Number(x), y: Number(y) };
    })
  );
}
function chartAppendRunArea(root, run, style) {
  const xFirst = run[0].split(',')[0];
  const xLast = run[run.length - 1].split(',')[0];
  const isGradient = String(style.fill || '').indexOf('url(') === 0;
  root.appendChild(
    svg('path', {
      d:
        'M' +
        xFirst +
        ',' +
        style.baseY +
        'L' +
        chartRunPath(run).slice(1) +
        'L' +
        xLast +
        ',' +
        style.baseY +
        'Z',
      fill: style.fill,
      'fill-opacity': isGradient ? 1 : MULTILINE_FILL_OPACITY,
      stroke: 'none',
      class: 'rk-aire',
    })
  );
}
function linesSplitRuns(layout, values) {
  const runs = [];
  let current = null;
  values.forEach((value, i) => {
    if (value == null) {
      current = null;
      return;
    }
    if (!current) {
      current = [];
      runs.push(current);
    }
    current.push(linesX(layout, i).toFixed(1) + ',' + linesY(layout, value).toFixed(1));
  });
  return runs;
}
function linesAppendRun(layout, run, line) {
  const { root, marginTop, plotHeight, zoneBand, mainAreaFill, backLayer, glowLayer } = layout;
  const { dataSeries, k } = line;
  const target = layout.constant[k] ? backLayer : glowLayer;
  if (run.length > 1 && k === 0 && !zoneBand)
    chartAppendRunArea(backLayer, run, {
      baseY: marginTop + plotHeight,
      fill: mainAreaFill || 'var(--' + dataSeries.couleur + ')',
    });
  if (run.length > 1)
    target.appendChild(
      svg('path', {
        d: chartRunPath(run),
        fill: 'none',
        stroke: 'var(--' + dataSeries.couleur + ')',
        'stroke-width': MULTILINE_STROKE_PX,
        'stroke-linejoin': 'round',
        'stroke-linecap': 'round',
        class: 'rk-lisse',
      })
    );
  else {
    const [x, y] = run[0].split(',');
    root.appendChild(
      svg('circle', {
        cx: x,
        cy: y,
        r: MULTILINE_LONE_DOT_RADIUS_PX,
        fill: 'var(--' + dataSeries.couleur + ')',
      })
    );
  }
}
function linesAppendZoneBand(layout) {
  const { root, zoneBand, width, marginRight, marginLeft } = layout;
  if (!zoneBand) return;
  const mainColor = 'var(--' + (zoneBand.dataSeries[0].couleur || 'serie-1') + ')';
  const yTop = linesY(layout, zoneBand.high);
  const yBottom = linesY(layout, zoneBand.low);
  root.appendChild(
    svg('rect', {
      x: marginLeft,
      y: yTop,
      width: width - marginLeft - marginRight,
      height: Math.max(0, yBottom - yTop),
      rx: GLASS_ZONE_BAND_RADIUS_PX,
      fill: mainColor,
      'fill-opacity': GLASS_ZONE_BAND_OPACITY,
      class: 'rk-zone-band',
    })
  );
  const label = svg('text', {
    x: width - marginRight - GLASS_ZONE_LABEL_INSET_X_PX,
    y: yTop + GLASS_ZONE_LABEL_INSET_Y_PX,
    'text-anchor': 'end',
    class: 'rk-zone-lbl',
  });
  label.textContent = 'ta zone';
  root.appendChild(label);
}
function linesAppendSeries(layout, dataSeries, k) {
  const { root, valuesBySeries, zoneBand } = layout;
  if (zoneBand && zoneBand.bandIndices.has(k)) return null;
  const values = valuesBySeries[k];
  const color = 'var(--' + dataSeries.couleur + ')';
  linesSplitRuns(layout, values).forEach((run) => {
    linesAppendRun(layout, run, { dataSeries, k });
  });
  let lastIndex = values.length - 1;
  while (lastIndex > 0 && values[lastIndex] == null) lastIndex--;
  if (zoneBand) {
    values.forEach((value, i) => {
      if (value == null || i === lastIndex) return;
      const out = value < zoneBand.low || value > zoneBand.high;
      root.appendChild(
        svg('circle', {
          cx: linesX(layout, i),
          cy: linesY(layout, value),
          r: MULTILINE_BAND_DOT_RADIUS_PX,
          fill: out ? 'var(--v-float,var(--surface))' : color,
          stroke: out ? color : 'var(--v-float,var(--surface))',
          'stroke-width': out ? 2 : 1.5,
        })
      );
    });
  }
  const last = values[lastIndex];
  if (last != null)
    chartAppendLastDot(root, {
      x: linesX(layout, lastIndex),
      y: linesY(layout, last),
      color,
      plain: layout.constant[k],
    });
  return {
    name: dataSeries.nom,
    y: linesY(layout, last != null ? last : 0) + MULTILINE_TICK_DROP_PX,
    lastIndex,
    lastValue: last,
  };
}
function linesAppendEndNames(layout, ends) {
  const { root, width, marginRight, height, marginBottom } = layout;
  ends.sort((first, second) => first.y - second.y);
  ends.forEach((end, i) => {
    if (i && end.y < ends[i - 1].y + MULTILINE_END_LABEL_GAP_PX)
      end.y = ends[i - 1].y + MULTILINE_END_LABEL_GAP_PX;
  });
  for (let endIndex = ends.length - 1; endIndex >= 0; endIndex--) {
    const limit =
      endIndex === ends.length - 1
        ? height - marginBottom + MULTILINE_TICK_DROP_PX
        : ends[endIndex + 1].y - MULTILINE_END_LABEL_GAP_PX;
    if (ends[endIndex].y > limit) ends[endIndex].y = limit;
  }
  ends.forEach((end) => {
    const label = svg('text', {
      x: width - marginRight + MULTILINE_END_LABEL_X_PX,
      y: end.y,
      class: 'val',
    });
    label.textContent = end.name;
    root.appendChild(label);
  });
}
function linesAppendHover(layout) {
  const { root, tooltip, marginTop, plotHeight, plotWidth, realSeries, valuesBySeries } = layout;
  const guide = svg('line', {
    y1: marginTop,
    y2: marginTop + plotHeight,
    stroke: 'var(--texte-3)',
    'stroke-dasharray': '2 3',
    visibility: 'hidden',
    class: 'rk-hover-guide',
  });
  root.appendChild(guide);
  const singleDot =
    realSeries.length === 1
      ? svg('circle', {
          r: 4.5,
          fill: 'var(--' + realSeries[0].couleur + ')',
          stroke: 'var(--v-float,var(--surface))',
          'stroke-width': 2,
          visibility: 'hidden',
          class: 'rk-hover-dot',
        })
      : null;
  if (singleDot) root.appendChild(singleDot);
  const zone = svg('rect', {
    x: MULTILINE_MARGIN_LEFT_PX,
    y: marginTop,
    width: plotWidth,
    height: plotHeight,
    fill: 'transparent',
  });
  root.appendChild(zone);
  zone.addEventListener('mousemove', (event) => {
    const i = linesHoverIndex(layout, event);
    const px = linesX(layout, i);
    guide.setAttribute('x1', px);
    guide.setAttribute('x2', px);
    guide.setAttribute('visibility', 'visible');
    if (singleDot) {
      const val = valuesBySeries[0][i];
      if (val != null) {
        singleDot.setAttribute('cx', px);
        singleDot.setAttribute('cy', linesY(layout, val));
        singleDot.setAttribute('visibility', 'visible');
      } else singleDot.setAttribute('visibility', 'hidden');
    }
    tooltip.show(event, linesTooltipPayload(layout, i));
  });
  zone.addEventListener('mouseleave', () => {
    guide.setAttribute('visibility', 'hidden');
    if (singleDot) singleDot.setAttribute('visibility', 'hidden');
    tooltip.hide();
  });
}
function linesHoverIndex(layout, event) {
  const { root, count, width, plotWidth } = layout;
  const box = root.getBoundingClientRect();
  return Math.max(
    0,
    Math.min(
      count - 1,
      Math.round(
        ((((event.clientX - box.left) / box.width) * width - MULTILINE_MARGIN_LEFT_PX) /
          plotWidth) *
          (count - 1)
      )
    )
  );
}
function linesTooltipPayload(layout, i) {
  const { block, days, valuesBySeries, zoneBand, realSeries } = layout;
  const dateLabel = rkShortDate(days[i]);
  const mainVal = valuesBySeries[0][i];
  if (block.axe_jours && mainVal == null) {
    return { label: dateLabel, value: 'pas de relevé', color: 'var(--texte-3)' };
  }
  if (realSeries.length === 1) {
    const unit =
      block.unite ||
      (/ms\b/i.test(block.sous_titre || '')
        ? 'ms'
        : /\bbpm\b/i.test(realSeries[0].nom || '')
          ? 'bpm'
          : '');
    const out = zoneBand && (mainVal < zoneBand.low || mainVal > zoneBand.high);
    return {
      label: dateLabel + (out ? ' \u00b7 hors zone' : ''),
      value: glassFormatValue(mainVal, unit, Math.abs(mainVal % 1) > 0.01 ? 1 : 0),
      color: 'var(--' + realSeries[0].couleur + ')',
    };
  }
  const rows = [];
  block.series.forEach((dataSeries, k) => {
    if (zoneBand && zoneBand.bandIndices.has(k)) return;
    const val = valuesBySeries[k][i];
    if (val == null) return;
    rows.push({
      label: dataSeries.nom,
      value: formatNumber(val, 1),
      color: 'var(--' + dataSeries.couleur + ')',
    });
  });
  return { label: dateLabel, rows };
}
function linesAppendMarker(layout) {
  const { block, floor, ceiling, root, width, marginRight } = layout;
  if (block.repere == null || block.repere < floor || block.repere > ceiling) return;
  root.appendChild(
    svg('line', {
      x1: MULTILINE_MARGIN_LEFT_PX,
      x2: width - marginRight,
      y1: linesY(layout, block.repere),
      y2: linesY(layout, block.repere),
      stroke: 'var(--texte-3)',
      'stroke-dasharray': '4 4',
    })
  );
}
function linesAppendDateAxis(layout) {
  const { block, count, days, height, root } = layout;
  [0, Math.floor((count - 1) / 2), count - 1].forEach((i) => {
    const label = svg('text', {
      x: linesX(layout, i),
      y: height - MULTILINE_DATE_BASELINE_PX,
      'text-anchor': i === 0 ? 'start' : i === count - 1 ? 'end' : 'middle',
    });
    const day = days[i];
    label.textContent = block.axisLabel
      ? block.axisLabel(day)
      : day.slice(MULTILINE_DAY_START, MULTILINE_DAY_END) +
        '/' +
        day.slice(MULTILINE_MONTH_START, MULTILINE_MONTH_END);
    root.appendChild(label);
  });
}
function linesAppendLastValue(layout, end) {
  if (end.lastValue == null) return;
  const { block, realSeries, root, width, marginRight } = layout;
  const unit = block.unite || (/\bbpm\b/i.test(realSeries[0].nom || '') ? 'bpm' : '');
  chartAppendValueLabel(root, {
    anchorX: linesX(layout, end.lastIndex),
    anchorY: linesY(layout, end.lastValue),
    text: glassFormatValue(end.lastValue, unit),
    width,
    marginLeft: MULTILINE_MARGIN_LEFT_PX,
    marginRight,
    marginTop: MULTILINE_MARGIN_TOP_PX,
  });
}
function linesDraw({ block, data, width, heightOverride }) {
  const height =
    heightOverride ||
    (width < MULTILINE_NARROW_WIDTH_PX ? MULTILINE_HEIGHT_NARROW_PX : MULTILINE_HEIGHT_WIDE_PX);
  const zoneBand = linesExtractZoneBand(block);
  const realSeries = zoneBand ? zoneBand.dataSeries : block.series;
  const marginRight =
    realSeries.length === 1
      ? MULTILINE_SINGLE_RIGHT_PX
      : Math.ceil(
          Math.max.apply(
            null,
            realSeries.map((dataSeries) => rkTextWidth(dataSeries.nom))
          ) + MULTILINE_END_LABEL_PADDING_PX
        );
  const root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    role: 'img',
    'aria-label': block.titre,
  });
  const mainAreaFill =
    !zoneBand && realSeries.length
      ? chartAppendAreaGradient(root, 'var(--' + realSeries[0].couleur + ')')
      : null;
  const layout = {
    ...data.model,
    block,
    zoneBand,
    realSeries,
    mainAreaFill,
    tooltip: data.tooltip,
    width,
    height,
    marginRight,
    marginLeft: MULTILINE_MARGIN_LEFT_PX,
    marginTop: MULTILINE_MARGIN_TOP_PX,
    marginBottom: MULTILINE_MARGIN_BOTTOM_PX,
    plotHeight: height - MULTILINE_MARGIN_TOP_PX - MULTILINE_MARGIN_BOTTOM_PX,
    plotWidth: width - MULTILINE_MARGIN_LEFT_PX - marginRight,
    root,
  };
  layout.valueY = (value) => linesY(layout, value);
  chartAppendQuarterGrid(layout);
  linesAppendZoneBand(layout);
  linesAppendMarker(layout);
  linesAppendDateAxis(layout);
  layout.backLayer = svg('g');
  root.appendChild(layout.backLayer);
  layout.glowLayer = chartGlowLayer(root, { width, height, blur: CURVE_GLOW_BLUR_PX }).layer;
  const ends = block.series
    .map((dataSeries, k) => linesAppendSeries(layout, dataSeries, k))
    .filter(Boolean);
  if (realSeries.length > 1) linesAppendEndNames(layout, ends);
  else if (!zoneBand && ends.length) linesAppendLastValue(layout, ends[0]);
  linesAppendHover(layout);
  return root;
}
function renderLinesBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const tooltip = attachTooltip(card);
  const draw = (width, heightOverride) => {
    const period = chartPeriodShown(block.titre, block.periodes);
    const shown = period
      ? {
          ...block,
          series: period.series,
          axisLabel: (day) => chartPeriodAxisLabel(day, period.id),
        }
      : block;
    const model = linesBuildModel(shown);
    return linesDraw({ block: shown, data: { model, tooltip }, width, heightOverride });
  };
  const scales = chartPeriodSwitch(block.titre, block.periodes, () => {
    chartPeriodRedraw(card, (width) => draw(width, null));
  });
  if (scales) card.appendChild(scales);
  card.appendChild(draw(CHART_FULL_WIDTH || MULTILINE_DEFAULT_WIDTH_PX, null));
  rkFitWidth(card, draw);
  const zoneBand = linesExtractZoneBand(block);
  const legendSeries = zoneBand ? zoneBand.dataSeries : block.series;
  if (legendSeries.length > 1) {
    const legend = el('div', 'legende');
    legendSeries.forEach((dataSeries) => {
      const item = el('span');
      const swatch = el('i');
      swatch.style.background = 'var(--' + dataSeries.couleur + ')';
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(dataSeries.nom));
      legend.appendChild(item);
    });
    card.appendChild(legend);
  }
  return card;
}
