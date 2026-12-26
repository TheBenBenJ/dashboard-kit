/*
 * Analysis charts of the Dashboard: route traces, reading cards with their mini-drawings, the donut
 * and breakdown rings, the multi-series line chart, the day timeline and the calendar of sessions.
 * Each render* function turns one block of build/ into a card; the helpers come from core/.
 */

const POLYLINE_PRECISION = 1e5; // Google encoded polylines store coordinates times 10^5
const POLYLINE_CHAR_OFFSET = 63;
const POLYLINE_CHUNK_MASK = 0x1f;
const POLYLINE_CONTINUE_BIT = 0x20;
const POLYLINE_CHUNK_BITS = 5;

/**
 * Reads one signed value of an encoded polyline, moving the cursor past it.
 * @param {string} encoded the encoded polyline
 * @param {{ index: number }} cursor the read position, advanced in place
 * @returns {number} the coordinate delta, times 10^5
 */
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

/**
 * Decodes an encoded polyline (Google algorithm) into [lat, lng] pairs.
 * @param {string} encoded the encoded polyline of a route, as sent by build/
 * @returns {Array<[number, number]>} the decoded points, in route order
 */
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

/**
 * Draws a route as a thin line, its start marked by a dot, fitted in the frame with the true
 * longitude/latitude ratio.
 * @param {string} encoded the encoded polyline of the route
 * @param {number} [width] the frame width in px
 * @param {number} [height] the frame height in px
 * @returns {SVGElement|null} the drawing, or null when the route has fewer than two points
 */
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

/**
 * Builds the favicon of an item, from its own icon or its domain.
 * @param {object} item the item (wire keys `icone`, `domaine`)
 * @returns {HTMLImageElement|null} the image (removed on load error), or null without a source
 */
function favicon(item) {
  const isAsked = item.domaine && !RK_OWNER.sans_logos;
  if (!item.icone && !isAsked) return null;
  const image = el('img', 'favicon');
  image.src =
    item.icone ||
    'https://www.google.com/s2/favicons?domain=' + encodeURIComponent(item.domaine) + '&sz=64';
  image.alt = '';
  image.loading = 'lazy';
  image.onerror = () => {
    image.remove();
  };
  return image;
}

/*
 * a block's summary line, modelled on the direct-debits table: the headline figure in large type,
 * then one row per point: brand logo or status dot, label, one line of text, right-aligned figure;
 * the full sentence opens in a sheet when it says more (p.detail)
 */
/* the headline figure: sign, digits, decimals and an optional unit */
const SUMMARY_FIGURE_SOURCE =
  '[+\\-−]?\\d[\\d \\u00a0\\u202f]*(?:[,.]\\d+)?(?:\\s?(?:k€|€|%|km|kcal)(?![\\wé]))?';
/* what follows the figure must not make it a date (« 12 nov ») or a time (« 7 h ») */
const SUMMARY_NOT_DATE_SOURCE =
  '(?!(?:janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc|h\\b))';
const SUMMARY_LINE_PATTERN = new RegExp(
  '^(' + SUMMARY_FIGURE_SOURCE + ')\\s+' + SUMMARY_NOT_DATE_SOURCE + '(\\S.*)$',
  'i'
);

/**
 * Finds the brand domain whose logo illustrates a reading point.
 * @param {object} point the point (wire keys `marque`, `texte`)
 * @param {string} itemName the point's title, searched for a brand
 * @param {boolean} clubs true when sports clubs count as brands
 * @returns {string|null} the domain, or null
 */
function rkReadingDomain(point, itemName, clubs) {
  if (point.marque) return rkResolveBrand(point.marque) || rkResolveMerchant(point.marque);
  return (
    rkResolveBrand(itemName) ||
    rkResolveBrand(point.texte) ||
    (clubs ? rkResolveClub(itemName + ' ' + (point.texte || '')) : null)
  );
}

const RK_LIGHT_LEVEL_COUNT = { rouge: 1, orange: 2, vert: 3 };

/**
 * The daily traffic light at the top of its reading, matching the three-step energy gauge.
 * @param {string} value the light's state (wire key `feu`)
 * @returns {HTMLElement} the three-segment gauge
 */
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

/**
 * Tags every block of a theme (and the blocks nested in a « deux » row) with the theme's id.
 * @param {object[]} blocks the blocks of the theme
 * @param {string} themeId the theme's id
 */
function readingTagSections(blocks, themeId) {
  (blocks || []).forEach((block) => {
    if (block.type === 'deux') readingTagSections(block.blocs, themeId);
    else if (block._section === undefined) block._section = themeId;
  });
}

/**
 * A reading's section (its tab), read once and for all in the briefs: its picto is that of a row
 * with no subject or logo.
 * @param {object} block the reading block
 * @returns {string|null} the theme id, or null when the block is in no theme
 */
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

/*
 * Health, Pacing, Fitness, and Budget: the subject's picto takes precedence over the brand logo («
 * Hors budget » is a category, not the insurer mentioned in its sentence); elsewhere, logo
 * first
 */
const PICTO_FIRST_SECTIONS = {
  sante: 1,
  pacing: 1,
  forme: 1,
  budget: 1,
};

const READING_ACTION_SCROLL_DELAY_MS = 350;

/** Units whose readings are a filled curve: bars from zero would show no variation. */
const READING_CURVE_UNITS = /^(ms|bpm)$/;

/**
 * Tooltip of one day of a reading's bars.
 * @param {object} viz the drawing spec (wire keys `libelles`, `unite`)
 * @param {number|null} value the day's value
 * @param {number} i the day's index
 * @returns {string} the hint
 */
function readingBarHint(viz, value, i) {
  const label = (viz.libelles || [])[i];
  const text =
    value == null ? 'pas de relevé' : formatNumber(value) + (viz.unite ? ' ' + viz.unite : '');
  return (label ? label + ' : ' : '') + text;
}

/**
 * Bars of the recent days, on the shared mini chart of the banners; some days solid (`forts`:
 * the heavy days) when they are not all so, else the last one only. No threshold line: never a
 * target in Santé, Pacing and Forme.
 * @param {object} viz the drawing spec (wire keys `valeurs`, `forts`, `libelles`, `unite`)
 * @returns {HTMLElement|null} the chart, or null under three values
 */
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

/**
 * The journal days as the shared mini week: filled when logged, outlined for today.
 * @param {Array<object>} days the days (wire keys `fait`, `auj`, `libelle`, `court`)
 * @returns {HTMLElement|null} null when there is no day
 */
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

/**
 * The mini chart of a reading's point (p.viz), always one of the banners' shared mini charts (the
 * readings have no drawing of their own); nothing fabricated, no data no drawing.
 * @param {object} viz the drawing spec (wire key `type`: `anneau`, `barres`, `jours`, `points`)
 * @returns {HTMLElement|null} the drawing, or null when there is nothing to draw
 */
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

/**
 * A point's action (p.action): a neutral button leading to the block where it's done
 * (« Remplir »: Pacing journal).
 * @param {object} action the action (wire keys `libelle`, `cible`, `rubrique`)
 * @returns {HTMLElement} the button
 */
function rkReadingAction(action) {
  return rkButton(action.libelle, {
    onClick: (button, event) => {
      if (event) event.stopPropagation();
      if (action.cible === '.rk-pc-journal') {
        scrollToPacingJournal();
        return;
      }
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

/**
 * Fills the header of a reading: a traffic light and its name, the headline figure and its text, or
 * the plain title. One equal column per point on a wide card, five at most (the Pacing summary), 3
 * + 2 below 1,040 px.
 * @param {HTMLElement} header the `h4`
 * @param {object} block the reading block (wire keys `titre`, `feu`)
 */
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
    /* daily traffic light like a real one, next to its name */
    header.appendChild(el('b', null, match[1]));
    header.appendChild(el('span', null, match[2]));
  } else header.textContent = block.titre || '';
}

/**
 * Splits the points of a reading in those that carry a mini-graph (cells of a banner) and the
 * others (rows). One data type = one colour, from the same table as the charts (VFC cyan, heart
 * rate pink, sleep indigo); VFC and resting heart rate get a filled curve cropped to the data (bars
 * from zero show no variation).
 * @param {object[]} points the points of the block
 * @param {string} fallbackIcon the picto of a point that has none
 * @returns {{ cells: object[], visuals: Array<{ drawing: *, point: object }>, rest:
 *   object[] }} the banner cells, their drawings and the points left for the rows
 */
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

/**
 * Builds the banner of the points that carry a mini-graph: picto, label, big figure, note, the
 * `rkBarresMini` / `rkSparkMini` graph at the bottom over the cell's full width, no « graph on the
 * left, text on the right » row. Flat strip: the reading already sits in a card, no second frame
 * inside it.
 * @param {object[]} cells the banner cells
 * @param {Array<{ drawing: *, point: object }>} visuals the drawing of each cell
 * @returns {HTMLElement} the banner
 */
function analysisBuildBanner(cells, visuals) {
  const banner = rkKpiBanner(cells, 'lecture');
  banner.classList.add('plat');
  [].forEach.call(banner.querySelectorAll('.rk-kpi'), (kpi, i) => {
    analysisDecorateKpi(kpi, visuals[i]);
  });
  return banner;
}

/**
 * Gives one banner cell its subject's colour and its mini-graph at the bottom, so every cell
 * reads like the others.
 * @param {HTMLElement} kpi the banner cell
 * @param {{ drawing: *, point: object }} visual the cell's drawing and point
 */
function analysisDecorateKpi(kpi, visual) {
  const { drawing, point } = visual;
  const icon = kpi.querySelector('.rk-kpi-ic');
  if (icon && point.teinte) {
    icon.classList.add('rk-lc-ic');
    icon.style.setProperty('--ic', 'var(--' + point.teinte + ')');
  } /* the picto in its subject's colour on the neutral square (charter rule 1) */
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

/**
 * Appends the chips of a point's items (logo, name, figure) under its text.
 * @param {HTMLElement} row the point's row
 * @param {object[]} items the items (wire keys `nom`, `marque`, `valeur`)
 */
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

/**
 * Builds the row of a point: logo or picto, label, text, value or action, mini-drawing and items.
 * @param {object} point the point (wire keys `nom`, `titre`, `sous`, `texte`, `valeur`, `viz`...)
 * @param {{ block: object, section: string|null, fallbackIcon: string, seen: object, list:
 *   HTMLElement }} context the block, its section, the default picto, the logos already used and
 *   the list being built
 * @returns {HTMLElement} the row
 */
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
  if (domain) seen[domain] = 1; /* never the same logo twice in one block */
  const trailing = [];
  if (point.valeur) trailing.push(el('span', 'rk-lc-v', point.valeur));
  /* on the right of the row: the value, or the action when that is what matters (« Remplir ») */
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
  }); /* full sentence in the sheet when it says more, or when the row truncates it */
  if (point.action) row.querySelector('.rk-li-dr .rk-btn').classList.add('rk-lc-act');
  row.dataset.ton = point.ton || 'info';
  if (isNewLogo) row.classList.add('rk-lc-logo');
  else {
    row.dataset.sujet = iconKey;
    row.style.setProperty('--rk-sujet', 'var(--' + (point.teinte || 'rk-bleu') + ')');
    /*
     * a subject: its pictogram in its colour on a neutral square; with no subject or logo, the
     * tab's pictogram in blue, never a solid square
     */
  }
  if (point.ton && point.ton !== 'info')
    rkStatusDot(row); /* state: a dot before the title, never on the picto */
  if (point.items) analysisAppendItems(row, point.items);
  return row;
}

/** Eyebrow of the Traitement reading, drawn like « Lecture de l'entraînement ». */
const PACING_READING_EYEBROW = 'Lecture du pacing';

/**
 * The pacing reading in the training reading's format: its sentence as the title, every point a row
 * with its figure on the right, no traffic-light headline and no mini-graphs.
 * @param {object} block the reading block
 * @returns {object} a copy without `feu` and without the points' `viz`
 */
function analysisPacingAsTraining(block) {
  const points = (block.points || []).map((point) => Object.assign({}, point, { viz: null }));
  return Object.assign({}, block, { feu: null, points });
}

/**
 * Renders a reading (« lecture » / « analyse »): its summary header, a banner for the points that
 * carry a mini-graph and one row per other point.
 * @param {object} block the reading block (wire keys `titre`, `points`, `feu`, `clubs`...)
 * @returns {HTMLElement} the card
 */
function renderAnalysisBlock(block) {
  if (block.sur_titre === PACING_READING_EYEBROW && block.feu)
    return renderAnalysisBlock(analysisPacingAsTraining(block));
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

/**
 * The same reading as text only, for the reader of the « Lecture » view: whole sentences instead of
 * rows to open (`isFull`), without its title nor its actions, the reader has both; every point
 * becomes a row and no mini-graph is drawn, the graphs stay in the section itself. The points are
 * copied, the section's block keeps its `viz`.
 * @param {object} block the reading block (wire keys `titre`, `points`, `feu`, `clubs`...)
 * @returns {HTMLElement} the card
 */
function renderAnalysisText(block) {
  rkReadingSection(block); // tags the block itself: its copy is in no section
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
/* the angle a round end adds past the end of its arc */
const DONUT_CAP_ANGLE = DONUT_STROKE_PX / 2 / DONUT_RADIUS_PX;
/* the colour of « what is left » in the wire data: shown by the track itself */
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

/**
 * The SVG path of a ring arc (named `arc`: 01c-budget.js draws its own rings with it), from one
 * angle to another (radians, clockwise from the top).
 * @param {number} cx the ring's centre x
 * @param {number} cy the ring's centre y
 * @param {number} radius the ring's radius
 * @param {number} from the start angle
 * @param {number} to the end angle
 * @returns {string} the path data
 */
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

/**
 * Renders a `blocAnneau` block: a card around the shared ring.
 * @param {object} block the ring block of build/
 * @returns {HTMLElement} the card
 */
function renderDonutBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  card.appendChild(rkRenderDonut(block, card));
  return card;
}

/**
 * The font size of the ring's centre text, smaller as the text gets longer.
 * @param {number} length the number of characters
 * @returns {number} the size, in viewBox pixels
 */
function donutCenterFontSize(length) {
  const size = DONUT_FONT_SIZES.find((entry) => length <= entry.maxLength);
  return size ? size.px : DONUT_FONT_SMALLEST_PX;
}

/**
 * Draws the track and the arcs of the ring, with a tooltip on each arc. Thick ring, parts joined
 * without a dark separator and cut square; a lone part (progress on its track) has round ends.
 * @param {{ root: SVGElement, block: object, tooltip: ChartTooltip, total: number }} options
 */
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

/**
 * Where an arc starts and ends. Round ends go past the arc: it is shortened by as much, so the
 * drawn length stays the exact share; a part too short for its two ends, or a full turn, is square.
 * @param {{ angle: number, part: number, gap: number, rounded: boolean }} place the start, the
 *   angle of the part, the gap between parts and whether round ends are wanted
 * @returns {{ from: number, to: number, rounded: boolean }} the angles of the path
 */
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

/**
 * Draws the arc of one segment after the previous ones, with its tooltip; a segment with no
 * value or listed in the legend only draws nothing and leaves the angle where it was.
 * @param {{ layer: SVGElement, paint: function(string): string }} glass from `ringGlassLayer`
 * @param {object} segment the segment (wire keys `valeur`, `couleur`, `nom`, `legende_seule`)
 * @param {{ block: object, tooltip: object, total: number, gap: number, angle: number,
 *   alone: boolean }} ring the ring block, its tooltip, the sum, the gap between parts, the angle
 *   reached so far and whether this is the only coloured part
 * @returns {number} the angle where the next segment starts
 */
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

/**
 * Ring and its legend, shared by every block that shows parts of a whole (fixed charges,
 * envelopes...): one place for the ring look, so the budget and grocery rings stay identical.
 * A segment with `legende_seule` (wire key) is listed in the legend without an arc.
 * @param {object} block the ring block: `titre`, `total`, `centre`, `centre_sous`, `unite`,
 *   `segments`
 * @param {HTMLElement} card the card the ring is drawn in, used for its tooltip
 * @returns {HTMLElement} the ring and its legend
 */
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

/**
 * Renders a `blocRepartition` block: the ring of the Budget and its list of parts, no stacked bar
 * any more.
 * @param {object} block the breakdown block (wire keys `segments`, `unite`, `decimales`)
 * @returns {HTMLElement} the card
 */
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

/**
 * Prepares the data of a multi-series line chart. `axe_jours` (HRV, resting HR): one slot per day
 * between the first and last reading; a day with no reading stays on the axis as a grey dot at the
 * series mean, with the curve breaking there instead of crossing it; a constant series (range)
 * spans the entire axis.
 * @param {object} block the lines block (wire keys `series`, `axe_jours`)
 * @returns {{ days: string[], valuesBySeries: Array<Array<number|null>>, mean: number[],
 *   constant: boolean[], count: number, floor: number, ceiling: number }} the model
 */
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

/**
 * The x of a day of the multi-series line chart.
 * @param {object} layout the lines layout
 * @param {number} index the day's position
 * @returns {number} x in px
 */
function linesX(layout, index) {
  return MULTILINE_MARGIN_LEFT_PX + (index / (layout.count - 1)) * layout.plotWidth;
}

/**
 * The y of a value of the multi-series line chart.
 * @param {object} layout the lines layout
 * @param {number} value the value
 * @returns {number} y in px
 */
function linesY(layout, value) {
  const { marginTop, plotHeight, floor, ceiling } = layout;
  return marginTop + plotHeight - ((value - floor) / (ceiling - floor)) * plotHeight;
}

/**
 * Draws the five horizontal grid lines with their value labels, shared by the line charts that
 * crop the axis to the data.
 * @param {object} layout a layout with `root`, `width`, `marginRight`, `floor`, `ceiling`,
 *   `marginLeft` and a `valueY(value)` function
 */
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

/**
 * The smooth path through a run of `x,y` points (monotone curve: it passes through every value
 * and never overshoots it), the shape of the weather card's curve.
 * @param {string[]} run the `x,y` points of the run
 * @returns {string} the path, starting with its `M`
 */
function chartRunPath(run) {
  return rkSmoothPath(
    run.map((point) => {
      const [x, y] = point.split(',');
      return { x: Number(x), y: Number(y) };
    })
  );
}

/**
 * Draws the filled area under a run of points, down to the baseline.
 * @param {SVGElement} root the chart
 * @param {string[]} run the `x,y` points of the run
 * @param {{ baseY: number, fill: string }} style the baseline y and the fill colour
 */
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

/**
 * Splits the values of a series into runs of `x,y` points: a gap splits the curve into segments,
 * never a line across a day with no reading.
 * @param {object} layout the lines layout
 * @param {Array<number|null>} values the series values
 * @returns {string[][]} the runs
 */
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

/**
 * Draws one run of a series: a line (filled down to the baseline for the main series), or a
 * lone dot when a gap leaves a single reading, so an isolated day still shows. A measured curve
 * glows; a constant series is a reference line and stays plain.
 * @param {object} layout the lines layout
 * @param {string[]} run the `x,y` points of the run
 * @param {{ dataSeries: object, k: number }} line the series (wire key `couleur`) and its
 *   position
 */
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

/**
 * Draws the tinted normal-zone band (« ta zone ») replacing separate `haut` / `bas` grey lines.
 * @param {object} layout the lines layout with `zoneBand`
 */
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

/**
 * Draws one series: its smooth runs (a gap breaks the curve without grey dots), optional
 * in/out-of-zone markers when a normal band is shown, and the circled last dot.
 * @param {object} layout the lines layout
 * @param {object} dataSeries the series (wire keys `couleur`, `nom`)
 * @param {number} k the series' position
 * @returns {{ name: string, y: number }|null} end-label position, or null for hidden band series
 */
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

/**
 * Writes the series names at the end of their lines, never on top of each other.
 * @param {object} layout the lines layout
 * @param {Array<{ name: string, y: number }>} ends the names and where they want to sit
 */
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

/**
 * Adds the hover guide and zone of the line chart: a vertical guide and a tooltip with the day's
 * values (or its mean when there is no reading).
 * @param {object} layout the lines layout
 */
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

/**
 * The day under the pointer, clamped to the chart, so the guide snaps to a real day.
 * @param {object} layout the lines layout
 * @param {MouseEvent} event the pointer move
 * @returns {number} the day index
 */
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

/**
 * Builds the structured two-line glass tooltip payload for one day of a multi-series line chart.
 * @param {object} layout the lines layout
 * @param {number} i the day index
 * @returns {{ label: string, value?: string, color?: string, rows?: Array<object> }}
 */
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

/**
 * The dashed line of the block's reference value, when it falls inside the scale.
 * @param {object} layout the chart's layout (block, scale, margins, root)
 */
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

/**
 * The first, middle and last dates under the chart: more would touch on a phone.
 * @param {object} layout the chart's layout (block, days, count, height, root)
 */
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

/**
 * The last value of a single series, written in a pill beside its point.
 * @param {object} layout the chart's layout
 * @param {{ lastIndex: number, lastValue: number|null }} end the end of the series
 */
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

/**
 * Draws the multi-series line chart at the given size; used for the first drawing and by
 * rkFitWidth to redraw at the card's width, and at a vignette's height: the text keeps 11.5 px.
 * @param {{ block: object, data: { model: object, tooltip: object }, width: number, heightOverride: number|null }} options
 * @returns {SVGElement} the chart
 */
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

/**
 * Renders a multi-series line chart block with its legend (omitted when only one real series is
 * shown after turning `haut`/`bas` into a normal-zone band).
 * @param {object} block the lines block (wire keys `series`, `axe_jours`, `repere`)
 * @returns {HTMLElement} the card
 */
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

const DAYLINE_MARGIN_LEFT_PX = 40;
const DAYLINE_MARGIN_BOTTOM_PX = 24;
const DAYLINE_MARGIN_TOP_PX = 14;
const DAYLINE_MARGIN_RIGHT_PX = 14;
const DAYLINE_NARROW_WIDTH_PX = 500;
const DAYLINE_HEIGHT_NARROW_PX = 210;
const DAYLINE_HEIGHT_WIDE_PX = 250;
const DAYLINE_DEFAULT_WIDTH_PX = 760;
const DAYLINE_VALUE_STEP = 10;
const DAYLINE_MIN_MARGIN_MINUTES = 10;
const DAYLINE_MARGIN_RATIO = 0.03;
const DAYLINE_MIN_SPAN_MINUTES = 60;
const DAYLINE_MINUTES_PER_DAY = 1440;
const DAYLINE_MINUTES_PER_HOUR = 60;
const DAYLINE_DEFAULT_GAP_MINUTES = 25;
const DAYLINE_BAND_OPACITY = 0.16;
const DAYLINE_BAND_RADIUS_PX = 3;
const DAYLINE_BAND_MIN_WIDTH_PX = 3;
const DAYLINE_BAND_LABEL_ROOM_PX = 110;
const DAYLINE_BAND_LABEL_GAP_PX = 6;
const DAYLINE_BAND_LABEL_RISE_PX = 8;
const DAYLINE_HOUR_LABEL_MIN_PX = 46;
const DAYLINE_HOUR_LABEL_SLACK_PX = 6;
const DAYLINE_LABEL_BASELINE_PX = 6;
const DAYLINE_DOTS_MAX = 48;
const DAYLINE_DOT_RADIUS_PX = 2.6;
const DAYLINE_STROKE_PX = 1.6;
const DAYLINE_MAX_RADIUS_PX = 4;
const DAYLINE_MAX_LABEL_GAP_PX = 9;
const DAYLINE_HOUR_STEPS = [1, 2, 3, 6, 12];
/* character positions of the hours and minutes in a wire time `HH:MM`, read in base 10 */
const DAYLINE_HOURS_END = 2;
const DAYLINE_MINUTES_START = 3;
const DAYLINE_MINUTES_END = 5;
const DAYLINE_RADIX = 10;

/**
 * Converts a wire time (`HH:MM`) to minutes since midnight.
 * @param {string} time the time
 * @returns {number} the minutes
 */
function timelineToMinutes(time) {
  return (
    parseInt(time.slice(0, DAYLINE_HOURS_END), DAYLINE_RADIX) * DAYLINE_MINUTES_PER_HOUR +
    parseInt(time.slice(DAYLINE_MINUTES_START, DAYLINE_MINUTES_END), DAYLINE_RADIX)
  );
}

/**
 * Prepares the data of the day timeline. The axis covers only the measured range, from first to
 * last reading, a small margin; a touching workout band widens it just enough to fit whole.
 * @param {object} block the timeline block (wire keys `points`, `reperes`)
 * @returns {object} the model: `points` as `{ minutes, value, time }`, `values`, `floor`,
 *   `ceiling`, `bands`, `start` and `span` in minutes
 */
function timelineBuildModel(block) {
  const points = block.points.map(([time, value]) => ({
    minutes: timelineToMinutes(time),
    value,
    time,
  }));
  const values = points.map((point) => point.value);
  const floor = Math.floor(Math.min.apply(null, values) / DAYLINE_VALUE_STEP) * DAYLINE_VALUE_STEP;
  let ceiling = Math.ceil(Math.max.apply(null, values) / DAYLINE_VALUE_STEP) * DAYLINE_VALUE_STEP;
  if (ceiling === floor) ceiling = floor + DAYLINE_VALUE_STEP;
  const minutes = points.map((point) => point.minutes);
  let start = Math.min.apply(null, minutes);
  let end = Math.max.apply(null, minutes);
  const margin = Math.max(
    DAYLINE_MIN_MARGIN_MINUTES,
    Math.round((end - start) * DAYLINE_MARGIN_RATIO)
  );
  start -= margin;
  end += margin;
  const bands = (block.reperes || []).filter(
    (band) => timelineToMinutes(band.fin) >= start && timelineToMinutes(band.debut) <= end
  );
  bands.forEach((band) => {
    start = Math.min(start, timelineToMinutes(band.debut));
    end = Math.max(end, Math.min(DAYLINE_MINUTES_PER_DAY, timelineToMinutes(band.fin)));
  });
  start = Math.max(0, start);
  end = Math.min(DAYLINE_MINUTES_PER_DAY, end);
  const span = Math.max(end - start, DAYLINE_MIN_SPAN_MINUTES);
  return { points, values, floor, ceiling, bands, start, span };
}

/**
 * The x of a time (minutes since midnight) on the day timeline.
 * @param {object} layout the timeline layout
 * @param {number} minutes the time
 * @returns {number} x in px
 */
function timelineX(layout, minutes) {
  return DAYLINE_MARGIN_LEFT_PX + ((minutes - layout.start) / layout.span) * layout.plotWidth;
}

/**
 * The y of a value on the day timeline.
 * @param {object} layout the timeline layout
 * @param {number} value the value
 * @returns {number} y in px
 */
function timelineY(layout, value) {
  const { marginTop, plotHeight, floor, ceiling } = layout;
  return marginTop + plotHeight - ((value - floor) / (ceiling - floor)) * plotHeight;
}

/**
 * Draws the workout bands behind the curve, each named at its side.
 * @param {object} layout the timeline layout
 */
function timelineAppendBands(layout) {
  layout.bands.forEach((band) => timelineAppendBand(layout, band));
}

/**
 * Draws one workout band behind the curve and writes its name at its side, on the left when the
 * band is too close to the right edge for the name to fit.
 * @param {object} layout the timeline layout
 * @param {{ debut: string, fin: string, libelle: string }} band the band (wire shape)
 */
function timelineAppendBand(layout, band) {
  const { root, start, span, width, marginTop, plotHeight } = layout;
  const left = timelineX(layout, Math.max(start, timelineToMinutes(band.debut)));
  const right = timelineX(layout, Math.min(start + span, timelineToMinutes(band.fin)));
  root.appendChild(
    svg('rect', {
      x: left,
      y: marginTop,
      width: Math.max(right - left, DAYLINE_BAND_MIN_WIDTH_PX),
      height: plotHeight,
      fill: 'var(--serie-3)',
      opacity: DAYLINE_BAND_OPACITY,
      rx: DAYLINE_BAND_RADIUS_PX,
    })
  );
  const onRight = left > width - DAYLINE_MARGIN_RIGHT_PX - DAYLINE_BAND_LABEL_ROOM_PX;
  const label = svg('text', {
    x: onRight ? left - DAYLINE_BAND_LABEL_GAP_PX : right + DAYLINE_BAND_LABEL_GAP_PX,
    y: marginTop + plotHeight - DAYLINE_BAND_LABEL_RISE_PX,
    'text-anchor': onRight ? 'end' : 'start',
    class: 'val',
  });
  label.textContent = band.libelle;
  root.appendChild(label);
}

/**
 * Writes the whole-hour labels of the axis, within the range only, never two touching labels.
 * @param {object} layout the timeline layout
 */
function timelineAppendHours(layout) {
  const { root, start, span, width, height, plotWidth } = layout;
  const firstHour = Math.ceil(start / DAYLINE_MINUTES_PER_HOUR);
  const lastHour = Math.floor((start + span) / DAYLINE_MINUTES_PER_HOUR);
  const maxStep = DAYLINE_HOUR_STEPS[DAYLINE_HOUR_STEPS.length - 1];
  let hourStep = 1;
  while (
    hourStep < maxStep &&
    ((hourStep * DAYLINE_MINUTES_PER_HOUR) / span) * plotWidth < DAYLINE_HOUR_LABEL_MIN_PX
  )
    hourStep = DAYLINE_HOUR_STEPS[DAYLINE_HOUR_STEPS.indexOf(hourStep) + 1] || maxStep;
  for (let hour = Math.ceil(firstHour / hourStep) * hourStep; hour <= lastHour; hour += hourStep) {
    const x = timelineX(layout, hour * DAYLINE_MINUTES_PER_HOUR);
    const tickLabel = hour + ' h';
    const labelWidth = rkTextWidth(tickLabel);
    if (
      x - labelWidth / 2 < DAYLINE_MARGIN_LEFT_PX ||
      x + labelWidth / 2 > width - DAYLINE_MARGIN_RIGHT_PX + DAYLINE_HOUR_LABEL_SLACK_PX
    )
      continue;
    const label = svg('text', {
      x,
      y: height - DAYLINE_LABEL_BASELINE_PX,
      'text-anchor': 'middle',
    });
    label.textContent = tickLabel;
    root.appendChild(label);
  }
}

/**
 * Draws one run of the curve: its filled area, then its line.
 * @param {object} layout the timeline layout
 * @param {string[]} run the `x,y` points
 */
function timelineAppendRun(layout, run) {
  chartAppendRunArea(layout.root, run, {
    baseY: layout.marginTop + layout.plotHeight,
    fill: 'var(--serie-1)',
  });
  layout.root.appendChild(
    svg('path', {
      d: chartRunPath(run),
      fill: 'none',
      stroke: 'var(--serie-1)',
      'stroke-width': DAYLINE_STROKE_PX,
      'stroke-linejoin': 'round',
      'stroke-linecap': 'round',
    })
  );
}

/**
 * Draws the full curve in runs (a gap longer than `trou_min` breaks it), with a dot per reading
 * when there are few.
 * @param {object} layout the timeline layout
 */
function timelineAppendCurve(layout) {
  const { points, block } = layout;
  let run = [];
  let previous = null;
  points.forEach((point) => {
    if (
      previous !== null &&
      point.minutes - previous > (block.trou_min || DAYLINE_DEFAULT_GAP_MINUTES)
    ) {
      if (run.length > 1) timelineAppendRun(layout, run);
      run = [];
    }
    run.push(
      timelineX(layout, point.minutes).toFixed(1) + ',' + timelineY(layout, point.value).toFixed(1)
    );
    previous = point.minutes;
    if (points.length <= DAYLINE_DOTS_MAX) timelineAppendDot(layout, point);
  });
  if (run.length > 1) timelineAppendRun(layout, run);
}

/**
 * Draws the dot of one reading, so a day with few readings shows each of them.
 * @param {object} layout the timeline layout
 * @param {{ minutes: number, value: number }} point the reading
 */
function timelineAppendDot(layout, point) {
  layout.root.appendChild(
    svg('circle', {
      cx: timelineX(layout, point.minutes).toFixed(1),
      cy: timelineY(layout, point.value).toFixed(1),
      r: DAYLINE_DOT_RADIUS_PX,
      fill: 'var(--serie-1)',
    })
  );
}

/**
 * Marks the highest reading of the day with a dot and its label.
 * @param {object} layout the timeline layout
 */
function timelineAppendMax(layout) {
  const { root, points, values, block, width } = layout;
  const peak = points[values.indexOf(Math.max.apply(null, values))];
  root.appendChild(
    svg('circle', {
      cx: timelineX(layout, peak.minutes),
      cy: timelineY(layout, peak.value),
      r: DAYLINE_MAX_RADIUS_PX,
      fill: 'var(--serie-1)',
      stroke: 'var(--surface)',
      'stroke-width': 2,
    })
  );
  const text = peak.value + ' ' + (block.unite || '') + ' à ' + rkShortDate(peak.time, 'heure');
  const overflows =
    timelineX(layout, peak.minutes) + DAYLINE_MAX_LABEL_GAP_PX + rkTextWidth(text) > width;
  const label = svg('text', {
    x:
      timelineX(layout, peak.minutes) +
      (overflows ? -DAYLINE_MAX_LABEL_GAP_PX : DAYLINE_MAX_LABEL_GAP_PX),
    y: timelineY(layout, peak.value) + DAYLINE_MAX_RADIUS_PX,
    'text-anchor': overflows ? 'end' : 'start',
    class: 'val',
  });
  label.textContent = text;
  root.appendChild(label);
}

/**
 * Adds the hover guide and zone of the day timeline: the guide snaps to the nearest reading.
 * @param {object} layout the timeline layout
 */
function timelineAppendHover(layout) {
  const { root, points, block, tooltip, width, start, span } = layout;
  const { marginTop, plotHeight, plotWidth } = layout;
  const guide = svg('line', {
    y1: marginTop,
    y2: marginTop + plotHeight,
    stroke: 'var(--texte-3)',
    visibility: 'hidden',
  });
  root.appendChild(guide);
  const zone = svg('rect', {
    x: DAYLINE_MARGIN_LEFT_PX,
    y: marginTop,
    width: plotWidth,
    height: plotHeight,
    fill: 'transparent',
  });
  root.appendChild(zone);
  zone.addEventListener('mousemove', (event) => {
    const box = root.getBoundingClientRect();
    const minutes =
      start +
      ((((event.clientX - box.left) / box.width) * width - DAYLINE_MARGIN_LEFT_PX) / plotWidth) *
        span;
    let best = points[0];
    points.forEach((point) => {
      if (Math.abs(point.minutes - minutes) < Math.abs(best.minutes - minutes)) best = point;
    });
    guide.setAttribute('x1', timelineX(layout, best.minutes));
    guide.setAttribute('x2', timelineX(layout, best.minutes));
    guide.setAttribute('visibility', 'visible');
    tooltip.show(
      event,
      rkShortDate(best.time, 'heure') + ' · ' + best.value + ' ' + (block.unite || '')
    );
  });
  zone.addEventListener('mouseleave', () => {
    guide.setAttribute('visibility', 'hidden');
    tooltip.hide();
  });
}

/**
 * Draws the day timeline at the given size; used for the first drawing and by rkFitWidth to
 * redraw at the card's width, and at a vignette's height: the text keeps 11.5 px (it fell to
 * 4.9 px on a phone).
 * @param {{ block: object, data: { model: object, tooltip: object }, width: number, heightOverride: number|null }} options
 * @returns {SVGElement} the chart
 */
function timelineDraw({ block, data, width, heightOverride }) {
  const height =
    heightOverride ||
    (width < DAYLINE_NARROW_WIDTH_PX ? DAYLINE_HEIGHT_NARROW_PX : DAYLINE_HEIGHT_WIDE_PX);
  const layout = {
    ...data.model,
    block,
    tooltip: data.tooltip,
    width,
    height,
    marginRight: DAYLINE_MARGIN_RIGHT_PX,
    marginLeft: DAYLINE_MARGIN_LEFT_PX,
    marginTop: DAYLINE_MARGIN_TOP_PX,
    plotWidth: width - DAYLINE_MARGIN_LEFT_PX - DAYLINE_MARGIN_RIGHT_PX,
    plotHeight: height - DAYLINE_MARGIN_TOP_PX - DAYLINE_MARGIN_BOTTOM_PX,
    root: svg('svg', {
      viewBox: '0 0 ' + width + ' ' + height,
      role: 'img',
      'aria-label': block.titre,
    }),
  };
  layout.valueY = (value) => timelineY(layout, value);
  timelineAppendBands(layout);
  chartAppendQuarterGrid(layout);
  timelineAppendHours(layout);
  timelineAppendCurve(layout);
  timelineAppendMax(layout);
  timelineAppendHover(layout);
  return layout.root;
}

/**
 * Renders a `blocJournee` block: the day's readings on a time axis, with the workout bands.
 * @param {object} block the timeline block (wire keys `points`, `reperes`, `unite`, `trou_min`)
 * @returns {HTMLElement} the card
 */
function renderTimelineDayBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const tooltip = attachTooltip(card);
  const model = timelineBuildModel(block);
  const draw = (width, heightOverride) =>
    timelineDraw({ block, data: { model, tooltip }, width, heightOverride });
  card.appendChild(draw(CHART_FULL_WIDTH || DAYLINE_DEFAULT_WIDTH_PX, null));
  rkFitWidth(card, draw);
  if (block.reperes && block.reperes.length) {
    const legend = el('div', 'legende');
    legend.appendChild(el('span', null, 'Bandes : séances enregistrées'));
    card.appendChild(legend);
  }
  return card;
}

const CALENDAR_RECENT_OUTINGS = 5;
const CALENDAR_OPEN_MAX_DAYS = 31;
const CALENDAR_BULLETS_MAX = 3;
const CALENDAR_ROUTE_PX = 64;
const CALENDAR_DAY_KEY_LENGTH = 10;
const CALENDAR_MONTH_KEY_LENGTH = 7;

/*
 * sessions: the Agenda calendar, a session filled in its subject's colour, neutral badge if only
 * noted in the agenda; beside it, the selected day then recent runs, their route instead of the
 * pictogram
 */
const CALENDAR_SECTION_STATE = {};

/**
 * Converts a session of the wire days into an agenda event.
 * @param {object} session the session (wire keys `cat`, `libelle`, `src`)
 * @returns {object} the agenda event (keys read by renderAgendaBlock)
 */
function calendarSessionEvent(session) {
  const category = session.cat === 'muscu' ? 'muscu' : 'cardio';
  const label = String(session.libelle || '');
  const itemName = label.split(' · ')[0].replace(/ \(montre\)$/, '');
  return {
    cat: 'sc-' + category + (session.src === 'agenda' ? ' sc-note' : ''),
    pt: 'sc-' + category,
    sc: category,
    ico: rkSportIcon(category, itemName),
    titre: itemName,
    court: itemName
      .replace(/^Course\s+/, '')
      .replace(/^Séance\s+\d+\s*:\s*/, '')
      .replace(/^Musculation\b/, 'Muscu'),
    src: session.src,
    sous:
      session.src === 'agenda'
        ? 'Noté dans ton agenda' + (label.indexOf(' · ') > 0 ? ', ' + label.split(' · ')[1] : '')
        : label.split(' · ')[1] || (session.src === 'garmin' ? 'D’après ta montre' : ''),
  };
}

/**
 * The picture of an outing row: its route, or the pictogram of its category.
 * @param {object} outing the outing (wire keys `trace`, `cat`)
 * @returns {SVGElement|string} the route drawing or the pictogram name
 */
function calendarPicture(outing) {
  const route = outing.trace && renderRouteSvg(outing.trace, CALENDAR_ROUTE_PX, CALENDAR_ROUTE_PX);
  return route || rkSportIcon(outing.cat, outing.titre);
}

/**
 * Builds the row of an outing.
 * @param {object} outing the outing (wire keys `titre`, `puces`, `trace`)
 * @param {HTMLElement|null} trailing the right side of the row
 * @param {Function} [onOpen] called when the row is pressed
 * @returns {HTMLElement} the row
 */
function calendarOutingRow(outing, trailing, onOpen) {
  const row = rkListRow({
    picture: calendarPicture(outing),
    title: outing.titre,
    subtitle: (outing.puces || []).slice(0, CALENDAR_BULLETS_MAX).join(' · '),
    trailing,
    onOpen,
  });
  if (outing.trace) row.querySelector('.rk-li-pic').classList.add('sc-trace');
  return row;
}

/**
 * Builds the rows of a day panel: the day's outings, then the agenda sessions they do not cover.
 * @param {{ activities: object }} data the outings by day
 * @param {object[]} events the agenda events of the day
 * @param {string} key the day key
 * @returns {HTMLElement[]} the rows
 */
function calendarDayRows(data, events, key) {
  const dayOutings = data.activities[key] || [];
  const categories = {};
  dayOutings.forEach((outing) => {
    categories[outing.cat === 'muscu' ? 'muscu' : 'cardio'] = 1;
  });
  return dayOutings
    .map((outing) => {
      const trailing = [];
      if (outing.lien && !PUBLIE)
        trailing.push(rkRowAction('Voir sur Strava', { domain: 'strava.com', href: outing.lien }));
      if (outing.heure) {
        const when = el('span', 'ag-lh');
        when.appendChild(el('b', null, rkShortDate(outing.heure, 'heure')));
        trailing.push(when);
      }
      return calendarOutingRow(outing, trailing.length ? trailing : null);
    })
    .concat(
      events
        .filter((event) => event.src || !categories[event.sc])
        .map((event) => rkListRow({ picture: event.ico, title: event.titre, subtitle: event.sous }))
    );
}

/**
 * Adds the « Dernières sorties » list under the day panel.
 * @param {{ outings: object[] }} data the outings, most recent first
 * @param {HTMLElement} panel the day panel
 * @param {(key: string) => void} goTo opens a day of the calendar
 */
function calendarAddRecentOutings(data, panel, goTo) {
  const latest = data.outings.slice(0, CALENDAR_RECENT_OUTINGS);
  if (!latest.length) return;
  const columnTitle = el('div', 'rk-col-t');
  const list = el('ul', 'rk-liste');
  columnTitle.appendChild(el('b', null, 'Dernières sorties'));
  panel.appendChild(columnTitle);
  latest.forEach((outing) => {
    const trailing = el('span', 'ag-lh');
    trailing.appendChild(
      el('small', null, rkShortDate(String(outing.iso).slice(0, CALENDAR_DAY_KEY_LENGTH)))
    );
    list.appendChild(
      calendarOutingRow(outing, trailing, () => {
        goTo(outing.iso);
      })
    );
  });
  panel.appendChild(list);
}

/**
 * Builds one swatch of the calendar's legend.
 * @param {string} className the swatch's CSS class
 * @param {string} text the legend text
 * @returns {HTMLElement} the item
 */
function calendarLegendItem(className, text) {
  const item = el('span');
  item.appendChild(el('i', className));
  item.appendChild(document.createTextNode(text));
  return item;
}

/**
 * Builds the sessions calendar: the Agenda calendar fed with the sessions.
 * @param {object} block the calendar block (wire keys `activites`, `jours`, `aujourdhui`)
 * @returns {HTMLElement} the calendar
 */
function renderCalendarBlock(block) {
  const activities = {};
  const outings = block.activites || [];
  const countByMonth = {};
  outings.forEach((outing) => {
    if (outing.iso) (activities[outing.iso] = activities[outing.iso] || []).push(outing);
  });
  const data = { activities, outings };
  const sessionDays = block.jours || {};
  const days = Object.keys(sessionDays).map((key) => {
    countByMonth[key.slice(0, CALENDAR_MONTH_KEY_LENGTH)] =
      (countByMonth[key.slice(0, CALENDAR_MONTH_KEY_LENGTH)] || 0) + sessionDays[key].length;
    return { date: key, evenements: sessionDays[key].map(calendarSessionEvent) };
  });
  if (!sessionDays[block.aujourdhui]) days.push({ date: block.aujourdhui, evenements: [] });
  const lastDay = Object.keys(sessionDays)
    .filter((key) => key <= block.aujourdhui)
    .sort()
    .pop();
  /* opens on the last session of the last month: the 1st of the month, not an empty grid */
  const openDay =
    lastDay &&
    (Date.parse(block.aujourdhui) - Date.parse(lastDay)) / ANALYSIS_MS_PER_DAY <=
      CALENDAR_OPEN_MAX_DAYS
      ? lastDay
      : null;
  const legend = el('div', 'rk-part-l sc-leg');
  legend.appendChild(calendarLegendItem('sc-cardio', 'Cardio'));
  legend.appendChild(calendarLegendItem('sc-muscu', 'Musculation'));
  if (
    Object.keys(sessionDays).some((key) =>
      sessionDays[key].some((session) => session.src === 'agenda')
    )
  )
    legend.appendChild(calendarLegendItem('sc-note', 'Noté dans l’agenda'));
  return renderAgendaBlock({
    calendrier: days,
    options: {
      openDay,
      className: 'sc-cal',
      state: CALENDAR_SECTION_STATE,
      hideViews: true,
      legend,
      emptyText: 'Aucune séance',
      dayRows: (events, key) => calendarDayRows(data, events, key),
      afterDay: (panel, goTo) => calendarAddRecentOutings(data, panel, goTo),
      periodSummary: (date) => {
        const count = countByMonth[rkIsoDay(date).slice(0, CALENDAR_MONTH_KEY_LENGTH)];
        return count ? ' · ' + count + ' séance' + (count > 1 ? 's' : '') : '';
      },
    },
  });
}
