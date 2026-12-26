// Weather glyphs of the home weather card: a small set of layered, coloured drawings (sun, moon,
// cloud, rain, snow, storm, fog) picked from a WMO code or from a French forecast label.
// Exports (globals): weatherKindOfCode, weatherKindOfLabel, createWeatherGlyph. The cloud colours
// come from CSS variables (`--mt-nuage-*`), so a glyph stays readable on glass and on white.
// Depends on core/00-dom-utils.js (svg).

/** Viewbox side of a glyph, in SVG units. */
const WEATHER_GLYPH_SIZE = 48;
/** First WMO code of each family, highest first: a code belongs to the first entry it reaches. */
const WEATHER_CODE_KINDS = [
  { from: 95, kind: 'storm' },
  { from: 85, kind: 'snow' },
  { from: 82, kind: 'heavy' },
  { from: 80, kind: 'rain' },
  { from: 71, kind: 'snow' },
  { from: 65, kind: 'heavy' },
  { from: 63, kind: 'rain' },
  { from: 51, kind: 'drizzle' },
  { from: 45, kind: 'fog' },
  { from: 3, kind: 'cloud' },
  { from: 1, kind: 'partly' },
  { from: 0, kind: 'clear' },
];
/** The forecast labels of `collectors/web.py` (`WMO`), most specific first. */
const WEATHER_LABEL_KINDS = [
  { pattern: /orage/, kind: 'storm' },
  { pattern: /neige/, kind: 'snow' },
  { pattern: /brouillard/, kind: 'fog' },
  { pattern: /fortes averses|pluie forte|pluie verglaçante/, kind: 'heavy' },
  { pattern: /bruine|pluie faible/, kind: 'drizzle' },
  { pattern: /pluie|averse/, kind: 'rain' },
  { pattern: /couvert/, kind: 'cloud' },
  { pattern: /nuageux|variable/, kind: 'partly' },
];

/** Outline of the main cloud, and of the smaller one behind it. */
const WEATHER_CLOUD_PATH =
  'M14.5 35.5a8.5 8.5 0 0 1-.9-16.95A11 11 0 0 1 34.6 17.4a9.1 9.1 0 0 1-.6 18.1Z';
const WEATHER_BACK_CLOUD_PATH =
  'M27 22.5a6 6 0 0 1-.4-11.99A8 8 0 0 1 41.9 10.6a6.1 6.1 0 0 1-.6 11.9Z';
/** Lifts the cloud so that rain, snow, lightning or mist fits below it. */
const WEATHER_CLOUD_LIFT = 'translate(0 -6)';

/** Number of glyphs drawn so far: each has its own gradient ids. */
let weatherGlyphCount = 0;

/**
 * The glyph of a WMO weather code.
 *
 * @param {number|null|undefined} code - a WMO code (Open-Meteo `weather_code`)
 * @returns {string|null} null when the code is unknown
 */
function weatherKindOfCode(code) {
  if (code === null || code === undefined) return null;
  const family = WEATHER_CODE_KINDS.find(({ from }) => code >= from);
  return family ? family.kind : null;
}

/**
 * The glyph of a forecast label (clear sky by default), the same one as its words.
 *
 * @param {string} label - e.g. « pluie faible »
 * @returns {string}
 */
function weatherKindOfLabel(label) {
  const lowered = (label || '').toLowerCase();
  const match = WEATHER_LABEL_KINDS.find(({ pattern }) => pattern.test(lowered));
  return match ? match.kind : 'clear';
}

/**
 * A gradient definition with two stops; the colours may be CSS variables.
 *
 * @param {{id: string, type: string, from: string, to: string, place?: Object}} gradient
 * @returns {SVGElement}
 */
function weatherGradient({ id, type, from, to, place }) {
  const gradient = svg(type, Object.assign({ id }, place || {}));
  const start = svg('stop', { offset: '0' });
  start.style.stopColor = from;
  const end = svg('stop', { offset: '1' });
  end.style.stopColor = to;
  gradient.append(start, end);
  return gradient;
}

/**
 * The gradients of one glyph: sun, moon, both clouds and water.
 *
 * @param {string} prefix - the id prefix of this glyph
 * @returns {SVGElement}
 */
function weatherGlyphDefs(prefix) {
  const vertical = { x1: 0, y1: 0, x2: 0, y2: 1 };
  const defs = svg('defs', {});
  const add = (key, type, from, to, place) =>
    defs.appendChild(weatherGradient({ id: prefix + key, type, from, to, place }));
  const glowOrigin = { cx: 0.36, cy: 0.3, r: 0.78 };
  add('sun', 'radialGradient', '#ffe98a', '#ffab1f', glowOrigin);
  add('moon', 'radialGradient', '#fffbe6', '#f3d27a', glowOrigin);
  add('cloud', 'linearGradient', 'var(--mt-nuage-1)', 'var(--mt-nuage-2)', vertical);
  add('back', 'linearGradient', 'var(--mt-nuage-3)', 'var(--mt-nuage-4)', vertical);
  add('water', 'linearGradient', 'var(--mt-eau-1)', 'var(--mt-eau-2)', vertical);
  return defs;
}

/**
 * The sun: a disc with a ring of rounded rays.
 *
 * @param {string} prefix - the id prefix of the glyph
 * @param {{x: number, y: number, radius: number}} place
 * @returns {SVGElement}
 */
function weatherSun(prefix, { x, y, radius }) {
  const RAY_COUNT = 8;
  const FULL_TURN_DEGREES = 360;
  const group = svg('g', { transform: 'translate(' + x + ' ' + y + ')' });
  for (let i = 0; i < RAY_COUNT; i++)
    group.appendChild(
      svg('line', {
        y1: -radius * 1.42,
        y2: -radius * 1.78,
        transform: 'rotate(' + (i * FULL_TURN_DEGREES) / RAY_COUNT + ')',
        class: 'mt-rayon',
        'stroke-width': radius * 0.3,
      })
    );
  group.appendChild(svg('circle', { r: radius, fill: 'url(#' + prefix + 'sun)' }));
  return group;
}

/**
 * The moon: a crescent.
 *
 * @param {string} prefix - the id prefix of the glyph
 * @param {{x: number, y: number, scale: number}} place
 * @returns {SVGElement}
 */
function weatherMoon(prefix, { x, y, scale }) {
  return svg('path', {
    d: 'M3.6-12.4A12.6 12.6 0 1 0 12.9 4.2 10.4 10.4 0 0 1 3.6-12.4Z',
    transform: 'translate(' + x + ' ' + y + ') scale(' + scale + ')',
    fill: 'url(#' + prefix + 'moon)',
  });
}

/**
 * A row of falling marks (drops or flakes) under the cloud.
 *
 * @param {string} prefix - the id prefix of the glyph
 * @param {{x: number, y: number, length: number}[]} drops - the top of each drop and its length
 * @returns {SVGElement[]}
 */
function weatherDrops(prefix, drops) {
  const SLANT = 0.32;
  return drops.map(({ x, y, length }) => {
    const bottomX = x - length * SLANT;
    return svg('path', {
      d: 'M' + x + ' ' + y + 'L' + bottomX + ' ' + (y + length),
      class: 'mt-goutte',
      // a vertical gradient needs a box with a width: the slant gives it one
      stroke: 'url(#' + prefix + 'water)',
    });
  });
}

/**
 * What falls under, or hides, the cloud.
 *
 * @param {string} kind - the glyph kind
 * @param {string} prefix - the id prefix of the glyph
 * @returns {SVGElement[]}
 */
function weatherFallout(kind, prefix) {
  const drop = (x, y, length) => ({ x, y, length });
  if (kind === 'drizzle') return weatherDrops(prefix, [drop(20, 34, 7), drop(30.5, 34, 7)]);
  if (kind === 'rain')
    return weatherDrops(prefix, [drop(16.5, 34, 6.5), drop(25, 35.5, 8), drop(33.5, 34, 6.5)]);
  if (kind === 'heavy')
    return weatherDrops(prefix, [
      drop(14.5, 33.5, 8),
      drop(21.5, 34.5, 11),
      drop(28.5, 33.5, 8),
      drop(35.5, 34.5, 11),
    ]);
  if (kind === 'snow')
    return [
      { cx: 16, cy: 37 },
      { cx: 24.5, cy: 41.5 },
      { cx: 33, cy: 37 },
    ].map((center) => svg('circle', Object.assign({ r: 2.3, class: 'mt-flocon' }, center)));
  if (kind === 'storm')
    return [
      svg('path', { d: 'M26.5 27 18 37.4h5.6l-2.2 8L31 34h-5.8l3.4-7Z', class: 'mt-eclair' }),
    ];
  if (kind === 'fog')
    return [
      { x1: 11, x2: 37, y1: 35, y2: 35 },
      { x1: 16, x2: 33, y1: 40.5, y2: 40.5 },
    ].map((line) => svg('line', Object.assign({ class: 'mt-brume' }, line)));
  return [];
}

/**
 * The drawing of a weather kind, with the moon instead of the sun at night.
 *
 * @param {string} kind - `clear`, `partly`, `cloud`, `drizzle`, `rain`, `heavy`, `snow`, `storm`
 *   or `fog`
 * @param {boolean} [night]
 * @returns {SVGSVGElement}
 */
function createWeatherGlyph(kind, night) {
  weatherGlyphCount += 1;
  const prefix = 'mt' + weatherGlyphCount;
  const side = WEATHER_GLYPH_SIZE;
  const glyph = svg('svg', {
    viewBox: '0 0 ' + side + ' ' + side,
    class: 'mt-glyphe',
    'aria-hidden': 'true',
  });
  glyph.appendChild(weatherGlyphDefs(prefix));
  if (kind === 'clear') {
    glyph.appendChild(
      night
        ? weatherMoon(prefix, { x: 24, y: 24, scale: 1.25 })
        : weatherSun(prefix, { x: 24, y: 24, radius: 11 })
    );
    return glyph;
  }
  if (kind === 'partly')
    glyph.appendChild(
      night
        ? weatherMoon(prefix, { x: 32, y: 16, scale: 0.8 })
        : weatherSun(prefix, { x: 31, y: 16.5, radius: 8 })
    );
  const fallout = weatherFallout(kind, prefix);
  if (kind === 'cloud')
    glyph.appendChild(
      svg('path', { d: WEATHER_BACK_CLOUD_PATH, fill: 'url(#' + prefix + 'back)' })
    );
  const cloud = svg('path', { d: WEATHER_CLOUD_PATH, fill: 'url(#' + prefix + 'cloud)' });
  if (fallout.length) cloud.setAttribute('transform', WEATHER_CLOUD_LIFT);
  else cloud.setAttribute('transform', 'translate(0 3)');
  glyph.appendChild(cloud);
  glyph.append(...fallout);
  return glyph;
}

/**
 * The sun on the horizon, rising or setting.
 *
 * @param {boolean} rising
 * @returns {SVGSVGElement}
 */
function createHorizonGlyph(rising) {
  const glyph = svg('svg', { viewBox: '0 0 24 24', class: 'mt-horizon', 'aria-hidden': 'true' });
  glyph.append(
    svg('path', { d: 'M6.8 17.5a5.2 5.2 0 0 1 10.4 0Z', class: 'mt-disque' }),
    svg('path', {
      d: 'M1.8 16.6h1.8M20.4 16.6h1.8M4.9 10l1.2 1.2M19.1 10l-1.2 1.2',
      class: 'mt-rayon',
    }),
    svg('path', { d: 'M3 21h18', class: 'mt-trait' }),
    svg('path', {
      d: rising ? 'M12 8.6V3M9.4 5.4 12 2.8l2.6 2.6' : 'M12 2.8v5.6M9.4 6 12 8.6 14.6 6',
      class: 'mt-trait',
    })
  );
  return glyph;
}
