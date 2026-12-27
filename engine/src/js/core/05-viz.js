/*
 * Lively visuals: coloured pictograms, mini-charts under the figures, rolling numbers and the
 * illustrated readings. Exports (globals): rkRealVisual, rkDataVisual, rkAnimateCounters,
 * rkApplyAllIcons, the rkMini* chart builders and the RK_PICTOGRAMS table. Depends on
 * core/00-dom-utils.js (el, createIcon, formatNumber).
 */
/**
 * Stroked pictograms of the key figures, by name; each one is registered in ICONS as `rk-<name>`
 * so that createIcon finds it like any other icon.
 */
const RK_PICTOGRAMS = {
  oeil: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  nuque: '<circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
  lune: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  cible:
    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
  pas: '<path d="M4 16v-2.38C4 11.5 2.97 10.5 3 8c.03-2.72 1.49-6 4.5-6C9.37 2 10 3.8 10 5.5c0 3.11-2 5.66-2 8.68V16a2 2 0 1 1-4 0Z"/><path d="M20 20v-2.38c0-2.12 1.03-3.12 1-5.62-.03-2.72-1.49-6-4.5-6C14.63 6 14 7.8 14 9.5c0 3.11 2 5.66 2 8.68V20a2 2 0 1 0 4 0Z"/><path d="M16 17h4M4 13h4"/>',
  flamme:
    '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.07-2.14-.22-4.05 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.15.43-2.29 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
  coeur:
    '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/><path d="M3.22 12H9.5l.5-1 2 4.5 2-7 1.5 3.5h5.27"/>',
  batterie: '<rect x="2" y="7" width="16" height="10" rx="2"/><path d="M22 11v2M6 11v2M10 11v2"/>',
  eclair: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
  goutte:
    '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>',
  vent: '<path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/><path d="M9.6 4.6A2 2 0 1 1 11 8H2"/><path d="M12.6 19.4A2 2 0 1 0 14 16H2"/>',
  hausse: '<path d="m22 7-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/>',
  baisse: '<path d="m22 17-8.5-8.5-5 5L2 7"/><path d="M16 17h6v-6"/>',
  etoile:
    '<path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>',
  carte: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/>',
  colis:
    '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="M3.3 7 12 12l8.7-5M12 22V12M16.5 9.4 7.55 4.24"/>',
  pieces:
    '<circle cx="8" cy="8" r="6"/><path d="M18.09 10.37A6 6 0 1 1 10.34 18"/><path d="M7 6h1v4M16.71 13.88l.7.71-2.82 2.82"/>',
  tirelire:
    '<path d="M19 5c-1.5 0-2.8 1.4-3 2-3.5-1.5-11-.3-11 5 0 1.8 0 3 2 4.5V20h4v-2h3v2h4v-4c1-.5 1.7-1 2-2h2v-4h-2c0-1-.5-1.5-1-2V5z"/><path d="M2 9v1c0 1.1.9 2 2 2h1M16 11h.01"/>',
  calcul:
    '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M8 6h8M16 14v4M16 10h.01M12 10h.01M8 10h.01M12 14h.01M8 14h.01M12 18h.01M8 18h.01"/>',
  alerte:
    '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  horloge: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  bouclier: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  haut: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  bas: '<path d="M12 5v14M19 12l-7 7-7-7"/>',
  canape:
    '<path d="M20 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v3"/><path d="M2 16a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5a2 2 0 0 0-4 0v1.5a.5.5 0 0 1-.5.5h-11a.5.5 0 0 1-.5-.5V11a2 2 0 0 0-4 0z"/><path d="M4 18v2M20 18v2"/>',
  lit: '<path d="M2 20v-8a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v8"/><path d="M4 10V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4"/><path d="M12 4v6M2 18h20"/>',
  lever:
    '<path d="M12 2v8M2 18h2M20 18h2M22 22H2"/><path d="m4.93 10.93 1.41 1.41M19.07 10.93l-1.41 1.41M8 6l4-4 4 4"/><path d="M16 18a4 4 0 0 0-8 0"/>',
  porte:
    '<path d="M11 20H2M22 20h-3M14 12h.01"/><path d="M11 4.56v16.16a1 1 0 0 0 1.24.97L19 20V5.56a2 2 0 0 0-1.52-1.94l-4-1A2 2 0 0 0 11 4.56z"/><path d="M11 4H8a2 2 0 0 0-2 2v14"/>',
  lampadaire:
    '<path d="M12 10v12M9 22h6"/><path d="M17.93 7.63A1 1 0 0 1 17 9H7a1 1 0 0 1-.93-1.37l2-5A1 1 0 0 1 9 2h6a1 1 0 0 1 .93.63z"/>',
  aura: '<path d="M22 17a10 10 0 0 0-20 0"/><path d="M6 17a6 6 0 0 1 12 0"/><path d="M10 17a2 2 0 0 1 4 0"/>',
  cast: '<path d="M2 8V6a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-6"/><path d="M2 12a9 9 0 0 1 8 8M2 16a5 5 0 0 1 4 4M2 20h.01"/>',
  batterie12:
    '<path d="M4 8h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z"/><path d="M6 8V5h3v3M15 8V5h3v3M6 14h3M15 14h3M16.5 12.5v3"/>',
  carburant:
    '<path d="M3 22h12M4 9h10"/><path d="M14 22V4a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v18"/><path d="M14 13h2a2 2 0 0 1 2 2v2a2 2 0 0 0 2 2 2 2 0 0 0 2-2V9.83a2 2 0 0 0-.59-1.42L18 5"/>',
};
Object.keys(RK_PICTOGRAMS).forEach((pictogramName) => {
  ICONS['rk-' + pictogramName] = RK_PICTOGRAMS[pictogramName];
});
/**
 * One palette, with its dark values in the CSS variables --rk-c-*: never a hard-coded hex.
 */
const RK_COLORS = {
  rouge: 'var(--rk-c-rouge)',
  indigo: 'var(--rk-c-indigo)',
  vert: 'var(--rk-c-vert)',
  orange: 'var(--rk-c-orange)',
  ambre: 'var(--rk-c-ambre)',
  ciel: 'var(--rk-c-ciel)',
  bleu: 'var(--rk-c-bleu)',
  violet: 'var(--rk-c-violet)',
  sarcelle: 'var(--rk-c-sarcelle)',
  ardoise: 'var(--rk-c-ardoise)',
  cyan: 'var(--rk-c-cyan)',
  pourpre: 'var(--rk-c-pourpre)',
};
/**
 * Tone of the default pictogram of each section: a single accent colour, the bar's blue; grey for
 * the rest.
 */
const RK_SECTION_ICONS = {
  deplacements: 'bleu',
  musique: 'bleu',
  systeme: 'bleu',
  routines: 'bleu',
  workflows: 'bleu',
  activite: 'bleu',
  tickets: 'bleu',
  notes: 'bleu',
  maison: 'bleu',
  voiture: 'bleu',
  accueil: 'bleu',
  'a-traiter': 'bleu',
  finances: 'bleu',
  budget: 'bleu',
  emprunt: 'bleu',
  patrimoine: 'bleu',
  freelance: 'bleu',
  sante: 'bleu',
  pacing: 'bleu',
  forme: 'bleu',
  courses: 'bleu',
  foot: 'bleu',
  missions: 'bleu',
  actu: 'bleu',
  papiers: 'bleu',
};
/**
 * Pictogram and tone called for by the words of a text, tried in order (rkApplyAllIcons). Money,
 * admin and monitoring are in blue, the blue of the nav bar.
 */
const RK_ICON_RULES = [
  { pattern: /^kilométrage\b/, icon: 'voiture', tone: 'bleu' },
  { pattern: /^prochaine révision\b/, icon: 'vt-cle', tone: 'bleu' },
  { pattern: /^santé de la batterie\b/, icon: 'rk-batterie', tone: 'vert' },
  { pattern: /^batterie 12 v\b/, icon: 'rk-eclair', tone: 'vert' },
  { pattern: /moins cher|coûte|coût d|prix moyen|par repas/, icon: 'rk-pieces', tone: 'ambre' },
  { pattern: /\bdrive\b|retrait|commande/, icon: 'rk-camion', tone: 'ambre' },
  { pattern: /\brepas\b|recette|menu/, icon: 'rk-assiette', tone: 'ambre' },
  { pattern: /record|meilleur effort|trophée|podium/, icon: 'rk-trophee', tone: 'ambre' },
  { pattern: /dénivel|altitude|montée/, icon: 'rk-montagne', tone: 'orange' },
  {
    pattern: /parcours|trajet|itinéraire|tracé|dernière sortie|dernière activité · course/,
    icon: 'rk-route',
    tone: 'orange',
  },
  { pattern: /âge physique/, icon: 'rk-coeur', tone: 'rouge' },
  { pattern: /vo2|forme physique/, icon: 'rk-jauge', tone: 'orange' },
  { pattern: /semi|marathon/, icon: 'rk-drapeau', tone: 'orange' },
  { pattern: /\b(5|10|21) km\b|chrono/, icon: 'rk-chrono', tone: 'orange' },
  { pattern: /sommeil|nuit\b|couché/, icon: 'rk-lune', tone: 'indigo' },
  { pattern: /body battery|récup/, icon: 'rk-batterie', tone: 'vert' },
  { pattern: /stress/, icon: 'rk-eclair', tone: 'ambre' },
  { pattern: /oxyg|spo2/, icon: 'rk-goutte', tone: 'ciel' },
  { pattern: /respiration/, icon: 'rk-vent', tone: 'ciel' },
  { pattern: /variabilit|\bfc\b|cœur|coeur|cardiaque|bpm|santé/, icon: 'rk-coeur', tone: 'rouge' },
  { pattern: /calorie|kcal/, icon: 'rk-flamme', tone: 'orange' },
  { pattern: /objectif/, icon: 'rk-cible', tone: 'vert' },
  { pattern: /\bpas\b/, icon: 'rk-pas', tone: 'vert' },
  { pattern: /allure|projection|\bchrono\b/, icon: 'rk-horloge', tone: 'orange' },
  {
    pattern: /séance|entraînement|musculation|legs|push|pull|rattrapage/,
    icon: 'forme',
    tone: 'orange',
  },
  {
    pattern: /courses|hellofresh|prepmymeal|drive|carrefour|uber|repas|alimentation/,
    icon: 'courses',
    tone: 'ambre',
  },
  { pattern: /\bcourse\b|distance|\bkm\b|sortie/, icon: 'rk-course', tone: 'orange' },
  { pattern: /\bgp\b|grand prix|formule|\bf1\b/, icon: 'volant', tone: 'pourpre' },
  { pattern: rkWordPattern(RK_OWNER.club.mots), icon: 'ballon', tone: 'pourpre' },
  { pattern: /match|ligue|bleus?\b|compo|stade/, icon: 'ballon', tone: 'pourpre' },
  { pattern: /crypto|bitcoin|ethereum|solana|chainlink|render/, icon: 'rk-pieces', tone: 'ambre' },
  { pattern: /simulation/, icon: 'rk-calcul', tone: 'bleu' },
  { pattern: /en retrait|baisse|recul|chute|moins bonne/, icon: 'rk-baisse', tone: 'rouge' },
  { pattern: /plus haut|record|meilleure?/, icon: 'rk-etoile', tone: 'ambre' },
  { pattern: /etf|panier|marché|cours|bourse|msci|nasdaq/, icon: 'finances', tone: 'bleu' },
  {
    pattern: /dette|emprunt|restant|échéance|mensualit|intérêt|palier|prêt/,
    icon: 'emprunt',
    tone: 'bleu',
  },
  { pattern: /patrimoine|immobilier|appartement/, icon: 'patrimoine', tone: 'bleu' },
  { pattern: /trésorerie|précaution|placement|épargne/, icon: 'rk-tirelire', tone: 'vert' },
  { pattern: /carte|paiement|refus/, icon: 'rk-carte', tone: 'rouge' },
  { pattern: /colis|livraison|chronopost|chronofresh/, icon: 'rk-colis', tone: 'ambre' },
  {
    pattern: /hellofresh|prepmymeal|drive|carrefour|uber|repas|courses|alimentation|produit/,
    icon: 'courses',
    tone: 'ambre',
  },
  {
    pattern: /urssaf|impôt|tva|factur|chiffre d.affaires|avancement|freelance|à sortir/,
    icon: 'freelance',
    tone: 'bleu',
  },
  { pattern: /budget|marge|prélèvement|charges|reste\b/, icon: 'budget', tone: 'bleu' },
  { pattern: /compte|solde|disponible|liquidit|€/, icon: 'euro', tone: 'bleu' },
  { pattern: /agenda|rendez-vous|calendrier/, icon: 'agenda', tone: 'ciel' },
  { pattern: /mail|gmail/, icon: 'mail', tone: 'bleu' },
  { pattern: /offre|mission|tjm|délai|profil|recherche/, icon: 'missions', tone: 'bleu' },
  { pattern: /fiabilit|source/, icon: 'rk-bouclier', tone: 'ardoise' },
  {
    pattern:
      /actu|une\b|mobilisation|violence|manifestation|élection|guerre|monde|france|israël|ukraine|gouvernement/,
    icon: 'actu',
    tone: 'ardoise',
  },
];
/**
 * Data-type colour token of a chart, from the words of its title, tried in order (rkChartColor).
 */
const RK_CHART_COLORS = [
  { pattern: /variabilit|\bvfc\b/, token: 'd-vfc' },
  { pattern: /body battery/, token: 'd-energie' },
  { pattern: /cardiaque|\bfc\b|cœur|coeur|\bbpm\b/, token: 'd-coeur' },
  { pattern: /sommeil|nuit/, token: 'd-sommeil' },
  { pattern: /calorie|kcal/, token: 'd-calories' },
  { pattern: /intensives/, token: 'd-duree' },
  { pattern: /stress/, token: 'd-stress' },
  { pattern: /\bpas\b/, token: 'd-pas' },
  { pattern: /poids|masse/, token: 'poids' },
  { pattern: /allure/, token: 'd-allure' },
  { pattern: /distance|courue|kilom/, token: 'd-distance' },
  { pattern: /charge d.entraînement|effort relatif/, token: 'd-charge' },
  { pattern: /performance|variation|cours|écart au plus haut/, token: 'marche' },
  { pattern: /épargne en fin/, token: 'serie-3' },
  { pattern: /jours factur/, token: 'cat-1' },
];
/**
 * Milliseconds in a day (a day-by-day series steps by this much; DST shifts are absorbed by noon).
 */
const RK_DAY_MS = 86400000;
/** Hour of the day, as a suffix, at which day-by-day series dates are read (avoids DST edges). */
const RK_NOON_SUFFIX = 'T12:00:00';
/** Default count of bars of a mini bar chart. */
const RK_MINI_BARS_DEFAULT_COUNT = 14;
/** Fewest known values a mini chart needs to be drawn. */
const RK_MINI_CHART_MIN_POINTS = 3;
/** Smallest bar height, in percent of the chart, so that a small value stays visible. */
const RK_MINI_BAR_MIN_HEIGHT_PCT = 6;
/** Delay, in ms, between two bars growing one after the other. */
const RK_MINI_BAR_STAGGER_MS = 28;
/** Smallest filled share, in percent, of a progress bar (a bare track would read as empty). */
const RK_MINI_PROGRESS_MIN_PCT = 3;
/**
 * Data-type colour token of a chart, from its title and subtitle (HRV and Body Battery before heart
 * rate and sleep, which they also name). Freelance: savings in the green of Wealth cash, billed
 * days in sky blue, next to blue revenue. Fitness and Sport: charts that aren't all blue; Health,
 * Pacing, Fitness: the data-type token.
 *
 * @param {string} [text] - the chart's title and subtitle
 * @returns {string|null} a CSS token name (`d-coeur`…), null when none matches
 */
function rkChartColor(text) {
  const lowered = String(text || '').toLowerCase();
  const rule = RK_CHART_COLORS.find(({ pattern }) => pattern.test(lowered));
  return rule ? rule.token : null;
}
/**
 * Tints a chart frame with the colour of its data type (pink heart rate, indigo sleep, fuchsia
 * calories, teal steps…), in the section frame; calendar and workout
 * ring use the category colours (orange cardio, violet strength) inside the chart only.
 *
 * @param {HTMLElement} frame - the card frame
 * @param {{type?: string, title?: string, subtitle?: string}} [options]
 * @param {string} [options.type] - the block type; only chart types are tinted
 * @param {string} [options.title]
 * @param {string} [options.subtitle]
 */
function rkChartTint(frame, { type, title, subtitle } = {}) {
  if (
    !/^(barres|ligne|lignes|aires|journee|anneau|fourchettes|allure|calendrier)$/.test(type || '')
  )
    return;
  const token = rkChartColor((title || '') + ' ' + (subtitle || ''));
  if (token) {
    frame.style.setProperty('--serie-1', 'var(--' + token + ')');
    frame.style.setProperty(
      '--serie-1-doux',
      'color-mix(in srgb,var(--' + token + ') 18%,transparent)'
    );
    if (/calorie|kcal/i.test(title || ''))
      frame.style.setProperty('--cardio', 'var(--' + token + ')');
  }
  if (/séances|seances|mois par mois/i.test(title || '')) {
    frame.style.setProperty('--cardio', 'var(--rk-sc-cardio)');
    frame.style.setProperty('--muscu', 'var(--rk-sc-muscu)');
    frame.style.setProperty('--rk-cardio', 'var(--rk-sc-cardio)');
    frame.style.setProperty('--rk-muscu', 'var(--rk-sc-muscu)');
  }
}
/**
 * Every pictogram the words of a text call for, one per pictogram, in rule order.
 *
 * @param {string} [text]
 * @returns {Array<{icon: string, tone: string}>} `tone` is a key of RK_COLORS
 */
function rkApplyAllIcons(text) {
  const lowered = String(text || '').toLowerCase();
  const found = [];
  const seen = {};
  RK_ICON_RULES.forEach(({ pattern, icon, tone }) => {
    if (!pattern.test(lowered) || seen[icon]) return;
    seen[icon] = 1;
    found.push({ icon, tone });
  });
  return found;
}
/**
 * Pictogram of a sport session, the same on every screen: the runner for a run, the footsteps for a
 * walk, the bicycle, the racket, the dumbbell for strength.
 * @param {string} category - wire category of the session: "muscu" or "cardio"
 * @param {string} [name] - name of the activity, which tells a walk or football from a run
 * @returns {string} a key of FILLED_ICONS
 */
function rkSportIcon(category, name) {
  if (category === 'muscu') return 'rk-halt';
  if (/foot(?!ing)|soccer/i.test(name || '')) return 'ballon';
  if (/\bv[ée]lo|cyclis|\bvtt\b/i.test(name || '')) return 'velo';
  if (/tennis|padel/i.test(name || '')) return 'tennis';
  return /marche|randonn/i.test(name || '') ? 'rk-pas' : 'rk-course';
}
/**
 * Pictogram pool per section, so a band never shows the same one twice.
 */
const RK_FALLBACK_ICONS = {
  voiture: ['voiture', 'rk-horloge', 'rk-batterie', 'rk-flamme', 'euro', 'rk-docs'],
  pacing: ['rk-batterie', 'rk-coeur', 'rk-horloge', 'rk-cible', 'rk-lune', 'rk-pas'],
  courses: ['rk-sac', 'rk-assiette', 'rk-camion', 'rk-pieces', 'rk-colis', 'rk-calcul'],
  sante: [
    'rk-coeur',
    'rk-lune',
    'rk-batterie',
    'rk-pas',
    'rk-flamme',
    'rk-goutte',
    'rk-vent',
    'rk-eclair',
  ],
  forme: [
    'forme',
    'rk-pas',
    'rk-chrono',
    'rk-trophee',
    'rk-route',
    'rk-montagne',
    'rk-jauge',
    'rk-drapeau',
  ],
  foot: ['ballon', 'rk-trophee', 'rk-horloge', 'volant', 'rk-drapeau', 'rk-etoile'],
  finances: ['finances', 'euro', 'rk-pieces', 'rk-tirelire', 'rk-hausse', 'rk-calcul'],
  budget: ['budget', 'euro', 'rk-calcul', 'rk-tirelire', 'rk-carte', 'rk-pieces'],
  emprunt: ['emprunt', 'rk-calcul', 'euro', 'rk-horloge', 'rk-tirelire'],
  patrimoine: ['patrimoine', 'rk-tirelire', 'finances', 'euro', 'rk-hausse'],
  freelance: ['freelance', 'euro', 'rk-calcul', 'rk-horloge', 'rk-tirelire'],
  accueil: ['activite', 'agenda', 'mail', 'rk-cible', 'rk-horloge'],
  'a-traiter': ['mail', 'rk-colis', 'rk-carte', 'rk-alerte', 'agenda'],
  actu: ['actu', 'rk-info', 'rk-alerte', 'rk-bouclier'],
  maison: ['maison', 'prise', 'rk-lune', 'rk-flamme'],
};
/**
 * Sport cells: five different pictograms, never twice the same (the F1 cell shows its logo first).
 */
const RK_FOOT_KPI_ICONS = [
  { pattern: /prochain match/i, icon: 'ballon' },
  { pattern: /dernier match/i, icon: 'rk-trophee' },
  { pattern: /ce soir/i, icon: 'rk-tele' },
  { pattern: /\bbleus?\b/i, icon: 'rk-drapeau' },
  { pattern: /prochain gp/i, icon: 'volant' },
];
/**
 * Pictogram of a KPI cell that no other cell of its band already uses: the cell's own words first,
 * then a per-section pool.
 *
 * @param {KpiItem} item
 * @param {string} section - section id
 * @param {Object} taken - icons already used in the band; updated here
 * @returns {{icon: string, tone: string}}
 */
function rkPickIcon(item, section, taken) {
  const fixed =
    section === 'foot' && RK_FOOT_KPI_ICONS.find(({ pattern }) => pattern.test(item.libelle));
  if (fixed) {
    taken[fixed.icon] = 1;
    return { icon: fixed.icon, tone: 'bleu' };
  }
  const text = item.libelle + ' ' + item.valeur;
  const candidates = rkApplyAllIcons(text).concat([
    { icon: rkGlyphIcon(text, section), tone: RK_SECTION_ICONS[section] || 'bleu' },
  ]);
  let free = candidates.find((candidate) => !taken[candidate.icon]);
  if (!free) {
    const spare = (RK_FALLBACK_ICONS[section] || []).find((name) => !taken[name]);
    free = spare ? { icon: spare, tone: candidates[0].tone } : candidates[0];
  }
  taken[free.icon] = 1;
  return free;
}
/**
 * First number of a displayed text (« −1,5 % », « 12 400 pas »), or null.
 *
 * @param {*} text
 * @returns {number|null}
 */
function rkParseNumber(text) {
  const match = String(text == null ? '' : text)
    .replace(/[  ]/g, '')
    .match(/[+\-−]?\d+(?:[,.]\d+)?/);
  return match ? parseFloat(match[0].replace('−', '-').replace(',', '.')) : null;
}
/**
 * Calls `visit` on every block of a list, going into the two-column blocks.
 *
 * @param {Array<Object>} [blocks]
 * @param {function(Object): void} visit
 */
function rkWalkBlocks(blocks, visit) {
  (blocks || []).forEach((block) => {
    if (block.type === 'deux') {
      rkWalkBlocks(block.blocs, visit);
      return;
    }
    visit(block);
  });
}
/**
 * Chart blocks (and the workout programme) of the brief, cached on it: the series that the
 * key-figure mini charts are drawn from.
 *
 * @param {Brief} brief
 * @returns {Array<Object>}
 */
function rkCollectBlocks(brief) {
  if (brief._rkSeries) return brief._rkSeries;
  const found = [];
  brief.themes.forEach((theme) => {
    rkWalkBlocks(theme.blocs, (block) => {
      if (/^(barres|ligne|lignes|aires|programme)$/.test(block.type)) found.push(block);
    });
  });
  brief._rkSeries = found;
  return found;
}
/**
 * First chart block whose title matches.
 *
 * @param {Brief} brief
 * @param {RegExp} pattern
 * @returns {Object|undefined}
 */
function rkFindBlock(brief, pattern) {
  return rkCollectBlocks(brief).find((block) => pattern.test(block.titre || ''));
}
/**
 * Values of a dated series with one slot per calendar day (null where the day has no reading).
 *
 * @param {Array<Array<*>>} points - `[iso day, value]` pairs, in date order
 * @returns {Array<number|null>}
 */
function rkDailyValues(points) {
  const byDay = {};
  points.forEach(([day, value]) => {
    byDay[day] = value;
  });
  const [firstDay] = points[0];
  const [lastDay] = points[points.length - 1];
  const last = new Date(lastDay + RK_NOON_SUFFIX);
  const values = [];
  for (
    let day = new Date(firstDay + RK_NOON_SUFFIX);
    day <= last;
    day = new Date(day.getTime() + RK_DAY_MS)
  ) {
    const value = byDay[rkIsoDay(day)];
    values.push(value == null ? null : value);
  }
  return values;
}
/**
 * The plain values of a chart block, whatever its type, to feed a mini chart.
 *
 * @param {Object} [block]
 * @param {RegExp} [seriesName] - picks the series of a multi-line block
 * @returns {Array<number|null>|null}
 */
function rkExtractSeriesValues(block, seriesName) {
  if (!block) return null;
  if (block.type === 'ligne') return block.points.map(([, value]) => value);
  if (block.type === 'lignes') {
    const series =
      block.series.find((entry) => seriesName && seriesName.test(entry.nom)) || block.series[0];
    if (block.axe_jours && series.points.length > 1) return rkDailyValues(series.points);
    return series.points.map(([, value]) => value);
  }
  if (block.type === 'aires')
    return block.categories.map((_, index) =>
      block.series.reduce((sum, series) => sum + (series.valeurs[index] || 0), 0)
    );
  if (block.type === 'barres' && block.series && block.series[0]) {
    const missing = block.manquants || [];
    return block.series[0].valeurs.map((value, index) =>
      missing.indexOf(index) >= 0 && !value ? null : value
    );
  }
  return null;
}
/**
 * Two-tone progress bar, its figure at the end of the bar and an optional caption under it.
 *
 * @param {number} percent - filled share, 0 to 100 (a full bar turns solid)
 * @param {string} [rightText] - figure at the end of the bar
 * @param {string} [leftText] - caption under the bar
 * @returns {HTMLElement}
 */
function rkMiniProgress(percent, rightText, leftText) {
  const wrapper = el('div', 'rk-viz');
  const track = el('div', 'rk-prog' + (percent >= 100 ? ' plein' : ''));
  const fill = el('i');
  fill.style.setProperty('--p', Math.max(RK_MINI_PROGRESS_MIN_PCT, Math.min(100, percent)) + '%');
  track.appendChild(fill);
  if (rightText) {
    const row = el('div', 'rk-prog-r');
    row.appendChild(track);
    row.appendChild(el('b', null, rightText));
    wrapper.appendChild(row);
  } else wrapper.appendChild(track);
  if (leftText) {
    const caption = el('div', 'rk-prog-l');
    caption.appendChild(el('span', null, leftText));
    wrapper.appendChild(caption);
  }
  return wrapper;
}
/**
 * Puts a dashed limit (threshold, base, budget) behind what is already drawn: a limit never crosses
 * the bars or the curve it limits.
 *
 * @param {SVGElement} chart
 * @param {SVGElement} line
 */
function rkDrawBehind(chart, line) {
  chart.insertBefore(line, chart.firstChild);
}
/**
 * CSS state of a mini bar relative to the highlighted position (before, current, after).
 *
 * @param {{value: *, index: number, here: number, hasPosition: boolean, strong: boolean}} bar
 * @returns {string}
 */
function rkMiniBarClass({ value, index, here, hasPosition, strong }) {
  let state = '';
  if (index === here) state = ' der';
  else if (index > here) state = ' apres';
  else if (hasPosition) state = ' avant';
  return (value == null ? 'rk-nul' : '') + state + (strong ? ' fort' : '');
}
/**
 * Mini bar chart of the last values; a missing value is drawn at the average height.
 *
 * @param {Array<number|null>} values
 * @param {MiniBarsOptions} [options] - how many bars, which one is highlighted, emphasis, threshold
 * @returns {HTMLElement|null} null when fewer than three values are known
 */
function rkMiniBars(values, options = {}) {
  const { count, position, strong, threshold } = options;
  const recent = (values || []).slice(-(count || RK_MINI_BARS_DEFAULT_COUNT));
  if (recent.filter((value) => value != null).length < RK_MINI_CHART_MIN_POINTS) return null;
  const maxValue =
    Math.max.apply(null, recent.map((value) => value || 0).concat([threshold || 0])) || 1;
  const known = recent.filter((value) => value != null);
  const average = known.reduce((sum, value) => sum + value, 0) / known.length;
  const wrapper = el('div', 'rk-viz rk-mb');
  const row = el('div', 'rk-mb-r');
  const hasPosition = position != null && position >= 0;
  const here = hasPosition ? position : recent.length - 1;
  recent.forEach((value, index) => {
    const bar = el(
      'span',
      rkMiniBarClass({ value, index, here, hasPosition, strong: !!(strong && strong[index]) })
    );
    const level = value == null ? average : value;
    bar.style.setProperty(
      '--h',
      Math.max(RK_MINI_BAR_MIN_HEIGHT_PCT, (level / maxValue) * 100) + '%'
    );
    bar.style.transitionDelay = index * RK_MINI_BAR_STAGGER_MS + 'ms';
    row.appendChild(bar);
  });
  if (threshold > 0) {
    const tick = el('i', 'rk-mb-seuil');
    tick.style.bottom = (threshold / maxValue) * 100 + '%';
    wrapper.appendChild(tick); /* before the bars: a limit stays behind what it limits */
  }
  wrapper.appendChild(row);
  return wrapper;
}
/** Width of the sparkline viewBox, in user units. */
const RK_SPARK_WIDTH = 100;
/** Height of the sparkline viewBox, in user units. */
const RK_SPARK_HEIGHT = 32;
/** Margin, in user units, kept above and below the lowest and highest points of a sparkline. */
const RK_SPARK_MARGIN = 6;
/** Height, in user units, taken from the plot by the two margins. */
const RK_SPARK_PLOT_LOSS = 13;
/** Length of the invisible stroke that draws a lone dot (a round cap turns it into a dot). */
const RK_SPARK_DOT_LENGTH = 0.01;
/** Look of a lone known point of a gapped sparkline: a round dot in the curve's colour. */
const RK_SPARK_LONE_DOT_STYLE = 'stroke:currentColor;stroke-width:5;stroke-linecap:round';
/** Months in a year: the « mois de charges » gauge is full at a year. */
const RK_MONTHS_PER_YEAR = 12;
/** Size of the small budget ring, in user units. */
const RK_RING_SIZE = 60;
/** Centre of the small budget ring, in user units. */
const RK_RING_CENTRE = 30;
/** Radius of the small budget ring, in user units. */
const RK_RING_RADIUS = 23;
/** Stroke width of the small budget ring, in user units. */
const RK_RING_STROKE = 11;
/** Angle, in radians, by which neighbouring ring segments overlap so that no seam shows. */
const RK_RING_OVERLAP_RAD = 0.01;
/**
 * Angle, in radians, that keeps a full ring from closing on itself (a closed arc draws nothing).
 */
const RK_RING_CLOSE_GUARD_RAD = 0.001;
/** Pictogram of each traffic-light colour. */
const RK_LIGHT_ICONS = {
  rouge: 'rk-batterie',
  orange: 'rk-pas',
  vert: 'rk-eclair',
};
/** Colour of each traffic light in a chart. */
const RK_LIGHT_COLORS = {
  rouge: 'var(--rk-rouge)',
  orange: 'var(--rk-ambre-p)',
  vert: 'var(--rk-vert)',
};
/** Hour of the day, local time, taken as the end of a heavy day: a post-effort window opens. */
const RK_WINDOW_START_TIME = 'T18:00:00';
/** Hour of the morning, local time, taken as the wake-up that closes a post-effort window. */
const RK_WINDOW_END_TIME = 'T08:00:00';
/** Default right end of a range track, as a multiple of the band's high end... */
const RK_RANGE_TOP_OVER_HIGH_RATIO = 1.25;
/** ...or of the value, whichever is further right. */
const RK_RANGE_TOP_OVER_VALUE_RATIO = 1.1;
/** Default left end of a range track, as a multiple of the band's low end... */
const RK_RANGE_BOTTOM_UNDER_LOW_RATIO = 0.6;
/** ...or of the value, whichever is further left. */
const RK_RANGE_BOTTOM_UNDER_VALUE_RATIO = 0.9;
/**
 * Skips the lone readings before a hole at the start of a series: on the left edge a lone dot is
 * cut in half. They stay when the curve would be left with too few points.
 *
 * @param {Array<number|null>} values
 * @param {number} first - index of the first known value
 * @param {number} last - index of the last known value
 * @returns {number} index where the curve starts
 */
function rkSparkCurveStart(values, first, last) {
  let start = first;
  while (start < last && values[start + 1] == null) {
    start++;
    while (values[start] == null) start++;
  }
  const kept = values.slice(start, last + 1).filter((value) => value != null);
  return kept.length >= RK_MINI_CHART_MIN_POINTS ? start : first;
}
/**
 * What the sparkline draws: the known values, and when the series has holes inside its range,
 * the full body with its nulls (the curve breaks there).
 *
 * @param {Array<number|null>} [values]
 * @param {number} [position] - highlighted point; a series with a position never has gaps
 * @returns {{values: Array<number>, gaps: Array<number|null>|null, average: number}}
 */
function rkSparklineData(values, position) {
  let gaps = null;
  let average = 0;
  let known = values;
  if (position == null && values) {
    let first = 0;
    let last = values.length - 1;
    while (first <= last && values[first] == null) first++;
    while (last >= first && values[last] == null) last--;
    first = rkSparkCurveStart(values, first, last);
    const body = values.slice(first, last + 1);
    const actuals = body.filter((value) => value != null);
    known = actuals;
    // a day without a reading in the range keeps its slot: grey dot at the average, the curve
    // breaks there
    if (actuals.length >= RK_MINI_CHART_MIN_POINTS && actuals.length < body.length) {
      gaps = body;
      average = actuals.reduce((sum, value) => sum + value, 0) / actuals.length;
    }
  }
  if (!gaps) known = (known || []).filter((value) => value != null);
  return { values: known, gaps, average };
}
/**
 * Vertical position of a value in the sparkline's viewBox.
 *
 * @param {number} value
 * @param {{min: number, range: number}} scale
 * @returns {number}
 */
function rkSparkY(value, { min, range }) {
  return (
    RK_SPARK_HEIGHT -
    RK_SPARK_MARGIN -
    ((value - min) / range) * (RK_SPARK_HEIGHT - RK_SPARK_PLOT_LOSS)
  );
}
/**
 * A dot drawn as a zero-length round-capped stroke.
 *
 * @param {number} x
 * @param {number} y
 * @param {{style: string, class: string}} look
 * @returns {SVGElement}
 */
function rkSparkDot(x, y, { style, class: className }) {
  return svg('line', {
    x1: x,
    x2: x + RK_SPARK_DOT_LENGTH,
    y1: y,
    y2: y,
    style,
    'vector-effect': 'non-scaling-stroke',
    class: className,
  });
}
/**
 * Draws one unbroken stretch of a gapped sparkline: a lone point is a dot, longer ones a curve
 * with its filled area.
 *
 * @param {SVGElement} chart
 * @param {Array<ChartPoint>} segment
 */
function rkSparkSegment(chart, segment) {
  const { x: firstX, y: firstY } = segment[0];
  if (segment.length < 2) {
    chart.appendChild(rkSparkDot(firstX, firstY, { style: RK_SPARK_LONE_DOT_STYLE, class: 'l' }));
    return;
  }
  const path = rkSmoothPath(segment);
  const { x: lastX } = segment[segment.length - 1];
  chart.appendChild(
    svg('path', {
      d: path + ' L' + lastX + ',' + RK_SPARK_HEIGHT + ' L' + firstX + ',' + RK_SPARK_HEIGHT + ' Z',
      class: 'a',
    })
  );
  chart.appendChild(svg('path', { d: path, class: 'l' }));
}
/**
 * Round "last value" dot laid over the sparkline. At the right end it is marked `fin`: a cell that
 * the curve fills to its edges hides it there, where it would be cut in half.
 *
 * @param {number} x - in user units (the sparkline is 100 wide, so also a percentage)
 * @param {number} y
 * @returns {HTMLElement}
 */
function rkSparkLastDot(x, y) {
  const dot = el('i', x >= RK_SPARK_WIDTH ? 'pt fin' : 'pt');
  dot.style.left = x + '%';
  dot.style.top = (y / RK_SPARK_HEIGHT) * 100 + '%';
  return dot;
}
/**
 * Empty sparkline SVG at the shared viewBox.
 *
 * @returns {SVGElement}
 */
function rkSparkCanvas() {
  return svg('svg', {
    viewBox: '0 0 ' + RK_SPARK_WIDTH + ' ' + RK_SPARK_HEIGHT,
    preserveAspectRatio: 'none',
    class: 'rk-spark',
  });
}
/**
 * Sparkline of a series with holes: the curve breaks cleanly at each hole without grey dots.
 *
 * @param {Array<number|null>} gaps
 * @param {{min: number, range: number}} scale
 * @returns {HTMLElement}
 */
function rkSparklineWithGaps(gaps, scale) {
  const wrapper = el('div', 'rk-viz rk-sw');
  const chart = rkSparkCanvas();
  const segments = [];
  let current = null;
  let lastPoint = null;
  gaps.forEach((value, index) => {
    const x = (index / (gaps.length - 1)) * RK_SPARK_WIDTH;
    if (value == null) {
      current = null;
      return;
    }
    if (!current) {
      current = [];
      segments.push(current);
    }
    const y = rkSparkY(value, scale);
    current.push({ x, y });
    lastPoint = { x, y };
  });
  segments.forEach((segment) => {
    rkSparkSegment(chart, segment);
  });
  wrapper.appendChild(chart);
  wrapper.appendChild(rkSparkLastDot(lastPoint.x, lastPoint.y));
  return wrapper;
}
/**
 * Sparkline of an unbroken series, with its future part (after `position`) drawn faded.
 *
 * @param {Array<number>} values
 * @param {number|undefined} position - highlighted point
 * @param {{min: number, range: number}} scale
 * @returns {HTMLElement}
 */
function rkSparklineContinuous(values, position, scale) {
  const future = position != null && position > 0 && position < values.length - 1;
  const points = values.map((value, index) => ({
    x: (index / (values.length - 1)) * RK_SPARK_WIDTH,
    y: rkSparkY(value, scale),
  }));
  const here = future ? position : points.length - 1;
  const path = rkSmoothPath(points.slice(0, here + 1));
  const { x: lastX, y: lastY } = points[here];
  const wrapper = el('div', 'rk-viz rk-sw');
  const chart = rkSparkCanvas();
  chart.appendChild(
    svg('path', {
      d: path + ' L' + lastX + ',' + RK_SPARK_HEIGHT + ' L0,' + RK_SPARK_HEIGHT + ' Z',
      class: 'a',
    })
  );
  chart.appendChild(svg('path', { d: path, class: 'l' }));
  if (future) {
    const futurePath = rkSmoothPath(points.slice(here));
    chart.appendChild(
      svg('path', {
        d:
          futurePath +
          ' L' +
          RK_SPARK_WIDTH +
          ',' +
          RK_SPARK_HEIGHT +
          ' L' +
          lastX +
          ',' +
          RK_SPARK_HEIGHT +
          ' Z',
        class: 'a f',
      })
    );
    chart.appendChild(svg('path', { d: futurePath, class: 'l f' }));
  }
  wrapper.appendChild(chart);
  wrapper.appendChild(rkSparkLastDot(lastX, lastY));
  return wrapper;
}
/**
 * Smoothed mini line chart with its last point marked; with a `position`, the points after it
 * are the faded future. A threshold elsewhere is a grey dashed reference (the weekly budget),
 * like the Pacing run threshold and the budget in « Tes semaines contre le budget ».
 *
 * @param {Array<number|null>} [values]
 * @param {number} [position] - highlighted point (disables hole handling)
 * @returns {HTMLElement|null} null when fewer than three values are known
 */
function rkMiniSparkline(values, position) {
  const data = rkSparklineData(values, position);
  if (data.values.length < RK_MINI_CHART_MIN_POINTS) return null;
  const min = Math.min.apply(null, data.values);
  const max = Math.max.apply(null, data.values);
  const scale = { min, range: max - min || 1 };
  if (data.gaps) return rkSparklineWithGaps(data.gaps, scale);
  return rkSparklineContinuous(data.values, position, scale);
}
/**
 * The small ring of the Budget: thick, square ends, no separator; it replaces the small stacked
 * bars of the cells. A total greater than the sum leaves the remainder as a grey track.
 *
 * @param {Array<{valeur: number, couleur: string}>} segments
 * @param {number} [base] - total the ring stands for
 * @returns {SVGElement}
 */
function rkMiniRing(segments, base) {
  const ring = svg('svg', {
    viewBox: '0 0 ' + RK_RING_SIZE + ' ' + RK_RING_SIZE,
    class: 'rk-part-an',
    'aria-hidden': 'true',
  });
  const sum = segments.reduce((total, segment) => total + segment.valeur, 0);
  const whole = Math.max(base || sum, sum);
  let angle = 0;
  ring.appendChild(
    svg('circle', {
      cx: RK_RING_CENTRE,
      cy: RK_RING_CENTRE,
      r: RK_RING_RADIUS,
      fill: 'none',
      stroke: 'var(--surface-2)',
      'stroke-width': RK_RING_STROKE,
    })
  );
  segments.forEach((segment) => {
    const sweep = (segment.valeur / whole) * Math.PI * 2;
    if (sweep <= 0) return;
    const overlap = segments.length > 1 ? RK_RING_OVERLAP_RAD : 0;
    ring.appendChild(
      svg('path', {
        d: arc(
          RK_RING_CENTRE,
          RK_RING_CENTRE,
          RK_RING_RADIUS,
          angle,
          Math.min(angle + sweep + overlap, angle + Math.PI * 2 - RK_RING_CLOSE_GUARD_RAD)
        ),
        fill: 'none',
        stroke: 'var(--' + segment.couleur + ')',
        'stroke-width': RK_RING_STROKE,
      })
    );
    angle += sweep;
  });
  return ring;
}
/**
 * The search field at the top of a screen or a sheet: a plain pill, its placeholder says what it
 * searches (Fichiers and Notes).
 *
 * @param {{ label: string, onInput: function(string): void }} options
 * @returns {HTMLInputElement}
 */
function rkSearchField({ label, onInput }) {
  const field = el('input', 'rk-search');
  field.type = 'search';
  field.placeholder = label;
  field.setAttribute('aria-label', label);
  field.oninput = () => {
    onInput(field.value);
  };
  return field;
}
/**
 * The segmented control of every Month / Week, view or period switch. The returned node's
 * `update(value)` moves the pressed button.
 *
 * @param {Array<SegmentChoice>} items
 * @param {*} value - the pressed value
 * @param {function(*): void} [onChange]
 * @param {MiniSegmentsOptions} [options]
 * @returns {HTMLElement & {update: function(*): void}}
 */
function rkMiniSegments(items, value, onChange, options) {
  const settings = options || {};
  const group = settings.into || el('div', 'rk-seg');
  group.classList.add('rk-seg');
  if (settings.className) group.classList.add(settings.className);
  group.setAttribute('role', 'group');
  if (settings.label) group.setAttribute('aria-label', settings.label);
  group.update = (pressed) => {
    [].forEach.call(group.children, (button) => {
      button.setAttribute('aria-pressed', button.dataset.v === String(pressed) ? 'true' : 'false');
    });
  };
  items.forEach(({ value: itemValue, label: itemLabel, domain, disabled, content }) => {
    const button = el('button', null, content ? '' : itemLabel);
    if (content) {
      button.title = itemLabel;
      button.setAttribute('aria-label', itemLabel);
      button.appendChild(content);
    }
    button.disabled = Boolean(disabled);
    if (domain) {
      const logo = rkLogo(domain, itemLabel, 'mini');
      logo.setAttribute('aria-hidden', 'true');
      button.prepend(logo);
    }
    button.type = 'button';
    button.dataset.v = String(itemValue);
    button.onclick = () => {
      group.update(itemValue);
      if (onChange) onChange(itemValue);
    };
    group.appendChild(button);
  });
  group.update(value);
  return group;
}
/**
 * The on/off switch of the page: a `button.maison-switch` with role=switch, its knob and its
 * accessible name. The caller keeps what a click does; the returned node's `setOn(on)` moves it
 * (class and aria-checked) and returns the node.
 *
 * @param {MiniSwitchOptions} [options]
 * @returns {HTMLButtonElement & {setOn: function(boolean): HTMLButtonElement}}
 */
function rkMiniSwitch(options) {
  const settings = options || {};
  const toggle = el(
    settings.drawn ? 'span' : 'button',
    'maison-switch' + (settings.mini ? ' mini' : '')
  );
  if (!settings.drawn) {
    toggle.type = 'button';
    toggle.setAttribute('role', 'switch');
  }
  if (settings.label) toggle.setAttribute('aria-label', settings.label);
  toggle.appendChild(el('i'));
  toggle.setOn = (on) => {
    toggle.classList.toggle('on', !!on);
    if (!settings.drawn) toggle.setAttribute('aria-checked', on ? 'true' : 'false');
    return toggle;
  };
  toggle.setOn(!!settings.on);
  return toggle;
}
/**
 * Mini breakdown: a ring and a legend, in the chart's colours.
 *
 * @param {Array<{nom: string, valeur: number, couleur: string}>} [segments]
 * @param {number} [total] - total the ring stands for (default: the sum)
 * @param {string} [unit] - when given, the legend shows amounts in this unit instead of percents
 * @returns {HTMLElement|null} null when there is nothing to draw
 */
function rkMiniShare(segments, total, unit) {
  const shown = (segments || []).filter((segment) => segment.valeur > 0);
  if (!shown.length) return null;
  const sum = shown.reduce((runningSum, segment) => runningSum + segment.valeur, 0);
  const base = total || sum;
  const wrapper = el('div', 'rk-viz rk-part');
  const legend = el('div', 'rk-part-l');
  shown.forEach((segment) => {
    const name = String(segment.nom).replace(/\s*\(.*$/, '');
    const entry = el('span');
    const swatch = el('i');
    swatch.style.background = 'var(--' + segment.couleur + ')';
    entry.appendChild(swatch);
    // the name in its own element: a long one truncates with "…" and the figure stays in the
    // cell's margin
    entry.appendChild(el('span', 'rk-part-n', name));
    entry.appendChild(
      el(
        'b',
        null,
        unit
          ? formatNumber(segment.valeur, 0) + ' ' + unit
          : Math.round((segment.valeur / base) * 100) + ' %'
      )
    );
    entry.title = name;
    legend.appendChild(entry);
  });
  wrapper.appendChild(rkMiniRing(shown, base));
  wrapper.appendChild(legend);
  return wrapper;
}
/**
 * Mini stacked bars: chart colours, trailing empty months removed.
 *
 * @param {{categories: Array<string>, series: Array<{valeurs: Array<number>, couleur: string,
 *   nom: string}>}} block
 * @returns {HTMLElement|null}
 */
function rkMiniStack(block) {
  const totals = block.categories.map((_, index) =>
    block.series.reduce((sum, series) => sum + (series.valeurs[index] || 0), 0)
  );
  const maxTotal = Math.max.apply(null, totals) || 1;
  const wrapper = el('div', 'rk-viz rk-mb rk-pile');
  const row = el('div', 'rk-mb-r');
  let count = totals.length;
  while (count && !totals[count - 1]) count--;
  if (count < 2) return null;
  for (let index = 0; index < count; index++) {
    const column = el('span');
    column.style.setProperty(
      '--h',
      Math.max(RK_MINI_BAR_MIN_HEIGHT_PCT, (totals[index] / maxTotal) * 100) + '%'
    );
    column.style.transitionDelay = index * RK_MINI_BAR_STAGGER_MS + 'ms';
    block.series.forEach((series) => {
      const slice = el('i');
      slice.style.cssText =
        'flex:' + (series.valeurs[index] || 0) + ' 0 0;background:var(--' + series.couleur + ')';
      slice.title = series.nom;
      column.appendChild(slice);
    });
    row.appendChild(column);
  }
  wrapper.appendChild(row);
  return wrapper;
}
/**
 * Figure of a price row: a number is formatted with its unit, a text is kept.
 *
 * @param {number|string} value
 * @param {string} [unit]
 * @returns {string}
 */
function rkFormatPrice(value, unit) {
  if (typeof value !== 'number') return value;
  return formatNumber(value, value % 1 ? 2 : 0) + (unit ? ' ' + unit : '');
}
/**
 * Logo (or dot) of a price row; a logo that fails to load turns into the dot, or disappears
 * when the row has no dot.
 *
 * @param {string} domain
 * @param {boolean} hasDots - rows come with one domain each ('' without logo)
 * @returns {HTMLElement}
 */
function rkBuildPriceLogo(domain, hasDots) {
  const mark = el('i', 'rk-marque mini');
  const image = rkImg(domain);
  image.onerror = () => {
    if (hasDots) {
      image.remove();
      mark.className = 'rk-prix-pt';
    } else mark.remove();
  };
  mark.appendChild(image);
  return mark;
}
/**
 * Brands and figures side by side: logo, figure. With `domains` (one per row, '' without logo)
 * it becomes a list: merchant logo or dot in the cell's colour, name always shown, figure at the
 * edge, like the legend of « Tes semaines contre le budget ».
 *
 * @param {{names: Array<string>, values: Array<number|string>, unit?: string, domains?: Array<string>, tooltips?: Array<string>}} options
 * @param {Array<string>} options.names
 * @param {Array<number|string>} options.values
 * @param {string} [options.unit]
 * @param {Array<string>} [options.domains]
 * @param {Array<string>} [options.tooltips]
 * @returns {HTMLElement}
 */
function rkMiniPrice({ names, values, unit, domains, tooltips }) {
  const wrapper = el('div', 'rk-viz rk-prix' + (domains ? ' rk-prix-l' : ''));
  names.forEach((name, index) => {
    const row = el('span');
    const domain = domains ? domains[index] : rkResolveBrand(name);
    row.title = (tooltips && tooltips[index]) || name;
    if (domain) row.appendChild(rkBuildPriceLogo(domain, !!domains));
    else row.appendChild(domains ? el('i', 'rk-prix-pt') : el('small', null, name));
    if (domains) row.appendChild(el('span', 'rk-part-n', name));
    row.appendChild(el('b', null, rkFormatPrice(values[index], unit)));
    wrapper.appendChild(row);
  });
  return wrapper;
}
/**
 * Traffic light of the day as a filled pictogram on a neutral square, in the state colour (no more
 * three-light icon or orb).
 *
 * @param {string} [value] - text that names the colour (rouge, orange, vert)
 * @returns {HTMLElement}
 */
function rkStatusLightIcon(value) {
  const lowered = String(value || '').toLowerCase();
  const color = ['rouge', 'orange', 'vert'].filter((name) => lowered.indexOf(name) >= 0)[0] || '';
  const icon = el('i', 'rk-feu-pic');
  icon.dataset.feu = color;
  icon.setAttribute('role', 'img');
  icon.setAttribute('aria-label', color ? 'Feu ' + color : 'Feu');
  icon.appendChild(createIcon(RK_LIGHT_ICONS[color] || 'rk-eclair'));
  return icon;
}
/**
 * Colour variable of a workout day's mark: cardio or strength.
 *
 * @param {{seance?: string, cat?: string, faits?: Array<string>}} day
 * @returns {string}
 */
function rkWeekDayColor(day) {
  const isCardio = day.seance ? day.cat === 'cardio' : !/muscu|renfo/i.test(day.faits[0]);
  return isCardio ? 'var(--rk-sc-cardio)' : 'var(--rk-sc-muscu)';
}
/**
 * One day of the workout week: a mark that says done, missed or planned, and the day's initial.
 *
 * @param {Object} day - `jour`, `seance`, `fait`, `passe`, `auj`, `cat`, `faits`
 * @returns {HTMLElement}
 */
function rkBuildWeekDay(day) {
  const extra = !day.seance && day.faits && day.faits.length;
  const cell = el('span');
  let state = '';
  if (day.fait || extra) state = 'fait';
  else if (day.seance && day.passe) state = 'rate';
  else if (day.seance) state = 'prevu';
  const mark = el('i', state + (day.auj ? ' auj' : ''));
  if (day.seance || extra) mark.style.setProperty('--c', rkWeekDayColor(day));
  mark.title =
    (day.seance || 'repos') +
    (day.fait ? ' · faite' : day.seance && day.passe ? ' · pas faite' : '');
  cell.appendChild(mark);
  cell.appendChild(
    document.createTextNode(
      String(day.jour || '')
        .charAt(0)
        .toUpperCase()
    )
  );
  return cell;
}
/**
 * The week of the workout programme as seven marks: done, missed, planned, today.
 *
 * @param {Array<Object>} week
 * @returns {HTMLElement}
 */
function rkMiniWeek(week) {
  const wrapper = el('div', 'rk-viz rk-sem');
  week.forEach((day) => {
    wrapper.appendChild(rkBuildWeekDay(day));
  });
  return wrapper;
}
/**
 * Range chart: a band `[low, high]` on a track and a marker for the value.
 *
 * @param {number} value
 * @param {number} low
 * @param {number} high
 * @param {MiniRangeOptions} [settings] - captions, track ends, colour token
 * @returns {HTMLElement}
 */
function rkMiniRange(value, low, high, settings = {}) {
  const { leftText, rightText } = settings;
  const top =
    settings.trackMax != null
      ? settings.trackMax
      : Math.max(high * RK_RANGE_TOP_OVER_HIGH_RATIO, value * RK_RANGE_TOP_OVER_VALUE_RATIO);
  const bottom =
    settings.trackMin != null
      ? settings.trackMin
      : Math.min(low * RK_RANGE_BOTTOM_UNDER_LOW_RATIO, value * RK_RANGE_BOTTOM_UNDER_VALUE_RATIO);
  const position = (point) => Math.max(0, Math.min(100, ((point - bottom) / (top - bottom)) * 100));
  const wrapper = el('div', 'rk-viz');
  if (settings.tint) wrapper.style.setProperty('--t', 'var(--' + settings.tint + ')');
  const track = el('div', 'rk-plage');
  const fill = el('i', 'valeur');
  fill.style.width = position(value) + '%';
  track.appendChild(fill);
  [low, high].forEach((bound) => {
    const marker = el('i', 'borne');
    marker.style.left = position(bound) + '%';
    track.appendChild(marker);
  });
  wrapper.appendChild(track);
  if (!settings.hideLegend) {
    const captions = el('div', 'rk-prog-l');
    captions.appendChild(el('span', null, leftText ?? 'plage ' + low + ' à ' + high));
    let where = 'au-dessus';
    if (value >= low && value <= high) where = 'dans la plage';
    else if (value < low) where = 'sous la plage';
    captions.appendChild(rightText ? el('span', null, rightText) : el('b', null, where));
    wrapper.appendChild(captions);
  }
  return wrapper;
}
/**
 * Gives a visual its colour token and tooltip.
 *
 * @param {HTMLElement|null} visual
 * @param {string|null} [token] - CSS token name
 * @param {string} [title]
 * @returns {HTMLElement|null} the same visual
 */
function rkApplyTint(visual, token, title) {
  if (visual && token) visual.style.setProperty('--t', 'var(--' + token + ')');
  if (visual && title) visual.title = title;
  return visual;
}
/**
 * Every block of the brief, cached on it, going into the two-column blocks.
 *
 * @param {Brief} brief
 * @returns {Array<Object>}
 */
function rkAllThemeBlocks(brief) {
  if (brief._rkBlocs) return brief._rkBlocs;
  const found = [];
  brief.themes.forEach((theme) => {
    rkWalkBlocks(theme.blocs, (block) => {
      found.push(block);
    });
  });
  brief._rkBlocs = found;
  return found;
}
/**
 * First block of a type whose title matches.
 *
 * @param {Brief} brief
 * @param {string} type
 * @param {RegExp} [pattern]
 * @returns {Object|undefined}
 */
function rkFindBlockByType(brief, type, pattern) {
  return rkAllThemeBlocks(brief).filter(
    (block) => block.type === type && (!pattern || pattern.test(block.titre || ''))
  )[0];
}
/**
 * The market quote of a named instrument, from the first "cours" block that has it.
 *
 * @param {Brief} brief
 * @param {string} name
 * @returns {Object|null}
 */
function rkFindMarketQuote(brief, name) {
  let quote = null;
  rkAllThemeBlocks(brief).forEach((block) => {
    if (block.type === 'cours' && !quote)
      quote = (block.items || []).filter((item) => item.nom === name)[0] || null;
  });
  return quote;
}
/**
 * Index of the benchmark ("repère") a chart marks with an accent, e.g. today on an amortization
 * curve.
 *
 * @param {{reperes?: Array<{accent?: boolean, i: number}>}} [block]
 * @returns {number|null}
 */
function rkMiniBenchmark(block) {
  const marker = ((block && block.reperes) || []).filter((entry) => entry.accent)[0];
  return marker ? marker.i : null;
}
/** Heaviest value, in euros, below which a budget bar is not drawn. */
const RK_BUDGET_BAR_MIN_VALUE = 0.5;
/** Smallest height, in percent, of a budget bar that is drawn. */
const RK_BUDGET_BAR_MIN_HEIGHT_PCT = 4;
/** Segments named in the legend of the budget breakdown cell. */
const RK_BUDGET_LEGEND_COUNT = 3;
/** Smallest width, in percent, of a bar of the ranked expenses. */
const RK_STANDINGS_BAR_MIN_WIDTH_PCT = 3;
/**
 * The visual a build-time cell describes with its data (`visuel` field), drawn from the same
 * calculation as its figure: never read from another block or another period. Kinds: bars (one
 * tooltip per bar), part (ring), depenses (a price list).
 *
 * @param {Object} visual - the cell's `visuel` wire object
 * @returns {HTMLElement|null}
 */
function rkDataVisual(visual) {
  if (visual.type === 'barres') return rkDataBarsVisual(visual);
  if (visual.type === 'jauge') return rkMiniProgress(visual.pct, visual.droite, visual.gauche);
  if (visual.type === 'fenetre') return rkMiniWindow(visual);
  if (visual.type === 'part') return rkMiniShare(visual.segs, visual.total || 0, visual.unite);
  if (visual.type === 'barres_b') return rkMiniBarsBudget(visual);
  if (visual.type === 'part_b') return rkMiniShareBudget(visual);
  if (visual.type === 'classement') return rkMiniStandings(visual);
  if (visual.type === 'depenses')
    return rkMiniPrice({
      names: visual.items.map((item) => item.nom),
      values: visual.items.map((item) => item.valeur),
      unit: '€',
      domains: visual.items.map(
        (item) =>
          item.domaine || rkResolveBrand(item.libelle) || rkResolveMerchant(item.libelle) || ''
      ),
      tooltips: visual.items.map((item) => item.libelle),
    });
  return null;
}
/**
 * The post-effort window as one bar that fills from the heavy day to the closing wake-up; both
 * dates and the cause in the tooltip, no text.
 *
 * @param {{debut: string, fin: string, cause: string}} visual - ISO days of the heavy day and of the wake-up
 * @returns {HTMLElement}
 */
function rkMiniWindow({ debut, fin, cause }) {
  const start = Date.parse(debut + RK_WINDOW_START_TIME);
  const end = Date.parse(fin + RK_WINDOW_END_TIME);
  const elapsed = ((Date.now() - start) / (end - start)) * 100;
  const gauge = rkMiniProgress(elapsed);
  const span = 'Du ' + rkShortDate(debut) + ' au réveil du ' + rkShortDate(fin);
  return rkApplyTint(gauge, null, span + (cause ? ', ' + cause : ''));
}
/**
 * Mini bars of a data visual, with a tooltip per bar and on the threshold tick; `tons` gives each
 * bar the colour of its traffic light.
 *
 * @param {Object} visual - `vals`, `pos`, `seuil`, `titres`, `seuil_titre`, `titre`, `tons`
 * @returns {HTMLElement|null}
 */
function rkDataBarsVisual(visual) {
  const chart = rkMiniBars(visual.vals, {
    count: visual.vals.length,
    position: visual.pos,
    threshold: visual.seuil,
  });
  if (chart && visual.titres)
    [].forEach.call(chart.querySelectorAll('.rk-mb-r>span'), (bar, index) => {
      if (visual.titres[index]) bar.title = visual.titres[index];
    });
  if (chart && visual.tons)
    [].forEach.call(chart.querySelectorAll('.rk-mb-r>span'), (bar, index) => {
      const color = RK_LIGHT_COLORS[visual.tons[index]];
      if (color) bar.style.setProperty('--t', color);
    });
  const tick = chart && chart.querySelector('.rk-mb-seuil');
  if (tick && visual.seuil_titre) tick.title = visual.seuil_titre;
  return chart ? rkApplyTint(chart, null, visual.titre) : null;
}
/**
 * One bar column of the budget cell: the bar, its budget tick and its tooltip.
 *
 * @param {Object} visual - the `barres_b` visual
 * @param {{value: number, index: number, maxValue: number}} bar
 * @returns {HTMLElement}
 */
function rkBuildBudgetColumn(visual, { value, index, maxValue }) {
  const thresholds = visual.seuils || [];
  const state = index === visual.pos ? 'der' : index > visual.pos ? 'apres' : 'avant';
  const column = el('span', state);
  if (value > RK_BUDGET_BAR_MIN_VALUE) {
    const bar = el('i');
    bar.style.height = Math.max(RK_BUDGET_BAR_MIN_HEIGHT_PCT, (value / maxValue) * 100) + '%';
    column.appendChild(bar);
  }
  if (thresholds[index] > 0) {
    const tick = el('u');
    tick.style.bottom = (thresholds[index] / maxValue) * 100 + '%';
    column.appendChild(tick);
  }
  if (visual.titres && visual.titres[index]) column.title = visual.titres[index];
  return column;
}
/**
 * Budget cell visual: one anatomy for the four cells, a visual of the same height pinned to the
 * bottom of the cell. `barres_b`: one bar per day or per week, label below (today in the calendar's
 * blue circle, the current week in bold), each bar's budget in a short tick.
 *
 * @param {Object} visual - `vals`, `seuils`, `pos`, `jours`, `titres`, `etiquettes`, `titre`
 * @returns {HTMLElement|null}
 */
function rkMiniBarsBudget(visual) {
  const values = visual.vals || [];
  if (!values.length) return null;
  const maxValue = Math.max.apply(null, values.concat(visual.seuils || []).concat([1]));
  const wrapper = el('div', 'rk-viz rk-vb' + (visual.jours ? ' jours' : ''));
  const bars = el('div', 'rk-vb-p');
  const labels = el('div', 'rk-vb-e');
  values.forEach((value, index) => {
    bars.appendChild(rkBuildBudgetColumn(visual, { value, index, maxValue }));
    const label = el('span', index === visual.pos ? 'ici' : index > visual.pos ? 'apres' : null);
    label.appendChild(el('b', null, (visual.etiquettes || [])[index] || ''));
    labels.appendChild(label);
  });
  wrapper.appendChild(bars);
  if (visual.etiquettes) wrapper.appendChild(labels);
  wrapper.setAttribute('aria-label', visual.titre || '');
  return wrapper;
}
/**
 * Budget cell visual `part_b`: the breakdown ring, the top three segments named.
 *
 * @param {Object} visual - `segs`, `unite`
 * @returns {HTMLElement|null}
 */
function rkMiniShareBudget(visual) {
  const segments = (visual.segs || []).filter((segment) => segment.valeur > 0);
  if (!segments.length) return null;
  const wrapper = el('div', 'rk-viz rk-pb');
  const legend = el('div', 'rk-pb-l');
  segments.slice(0, RK_BUDGET_LEGEND_COUNT).forEach((segment) => {
    const entry = el('span');
    const dot = el('i');
    dot.style.background = 'var(--' + segment.couleur + ')';
    entry.appendChild(dot);
    entry.appendChild(el('span', 'rk-part-n', segment.nom));
    entry.appendChild(
      el('b', null, rkFormatNbsp(formatNumber(segment.valeur, 0) + ' ' + (visual.unite || '')))
    );
    legend.appendChild(entry);
  });
  wrapper.appendChild(rkMiniRing(segments));
  wrapper.appendChild(legend);
  return wrapper;
}
/**
 * One ranked expense: merchant logo or dot, name, amount and a bar scaled to the largest one.
 *
 * @param {{nom: string, libelle?: string, domaine?: string, valeur: number}} item
 * @param {{maxValue: number, unit: string}} scale
 * @returns {HTMLElement}
 */
function rkBuildStandingRow(item, { maxValue, unit }) {
  const row = el('span');
  const domain =
    item.domaine || rkResolveBrand(item.libelle) || rkResolveMerchant(item.libelle) || '';
  let mark;
  row.title = item.libelle || item.nom;
  if (domain) {
    mark = el('i', 'rk-marque mini');
    const image = rkImg(domain);
    image.onerror = () => {
      image.remove();
      mark.className = 'rk-cl-pt';
    };
    mark.appendChild(image);
  } else mark = el('i', 'rk-cl-pt');
  row.appendChild(mark);
  row.appendChild(el('span', 'rk-part-n', item.nom));
  row.appendChild(el('b', null, rkFormatNbsp(formatNumber(item.valeur, 0) + ' ' + unit)));
  const track = el('u', 'rk-cl-b');
  const bar = el('s');
  bar.style.width = Math.max(RK_STANDINGS_BAR_MIN_WIDTH_PCT, (item.valeur / maxValue) * 100) + '%';
  track.appendChild(bar);
  row.appendChild(track);
  return row;
}
/**
 * Budget cell visual `classement`: the largest expenses as ranked bars, merchant logo or dot,
 * readable name, amount.
 *
 * @param {Object} visual - `items`, `unite`
 * @returns {HTMLElement|null}
 */
function rkMiniStandings(visual) {
  const items = visual.items || [];
  if (!items.length) return null;
  const maxValue = Math.max.apply(null, items.map((item) => item.valeur).concat([1]));
  const wrapper = el('div', 'rk-viz rk-cl');
  items.forEach((item) => {
    wrapper.appendChild(rkBuildStandingRow(item, { maxValue, unit: visual.unite || '€' }));
  });
  return wrapper;
}
/**
 * Ring of a block's segments, or undefined when the block is absent (so that the next rule runs).
 *
 * @param {Brief} brief
 * @param {string} type
 * @param {RegExp} pattern - title of the block
 * @returns {HTMLElement|null|undefined}
 */
function rkShareOfBlock(brief, type, pattern) {
  const block = rkFindBlockByType(brief, type, pattern);
  return block ? rkMiniShare(block.segments) : undefined;
}
/**
 * Cells that carry their own data: breakdown parts, progress, series, price list.
 *
 * @param {{item: KpiItem}} cell - see rkRealVisual
 * @returns {HTMLElement|null|undefined} undefined when the cell has none of them
 */
function rkOwnDataVisual({ item }) {
  if (item.parts) return rkMiniShare(item.parts);
  if (item.prog != null) return rkMiniProgress(item.prog, '', 'depuis le dernier entretien');
  if (item.serie) return rkApplyTint(rkMiniSparkline(item.serie), null, 'À chaque sortie');
  if (item.detail)
    return rkMiniPrice({
      names: item.detail.map(([name]) => name),
      values: item.detail.map(([, amount]) => amount),
    });
  return undefined;
}
/**
 * Finances: the line or basket over 3 months, in the colour of its direction (the 3 months it
 * draws, not the day: charter, « Graphiques »; never the ETF's colour, a green curve under « −1,5 %
 * » read as a rise).
 *
 * @param {{label: string, note: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkMarketVisual({ label, note, brief }) {
  if (/meilleure|moins bonne/.test(label)) {
    const quote = rkFindMarketQuote(brief, note);
    if (quote && quote.serie)
      return rkApplyTint(
        rkMiniSparkline(quote.serie.map(([, price]) => price)),
        quote.var_3m_pct < 0 ? 'rk-rouge' : 'rk-vert',
        'Cours sur 3 mois'
      );
  }
  if (/panier (etf|crypto)/.test(label)) {
    const block = rkFindBlock(brief, /ETF contre cryptos/);
    const series =
      block && block.series.filter((entry) => label.indexOf(entry.nom.toLowerCase()) >= 0)[0];
    if (series && series.points.length >= RK_MINI_CHART_MIN_POINTS) {
      const [, firstValue] = series.points[0];
      const [, lastValue] = series.points[series.points.length - 1];
      const falling = lastValue < firstValue;
      return rkApplyTint(
        rkMiniSparkline(series.points.map(([, value]) => value)),
        falling ? 'rk-rouge' : 'rk-vert',
        'Panier sur 3 mois'
      );
    }
  }
  return undefined;
}
/**
 * Budget: monthly breakdown and food (the week's cells bring their own `visuel`).
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkBudgetVisual({ label, brief }) {
  if (/taux d.épargne/.test(label)) {
    const share = rkShareOfBlock(brief, 'repartition', /^Ton /);
    if (share !== undefined) return share;
  }
  if (/^charges fixes/.test(label)) {
    const share = rkShareOfBlock(brief, 'anneau', /charges fixes/);
    if (share !== undefined) return share;
  }
  if (/^alimentation/.test(label)) {
    const block = rkFindBlock(brief, /dépenses d.alimentation/);
    if (block) return rkMiniStack(block);
  }
  return undefined;
}
/**
 * Colours of the wealth data types, the same as `ASSET_COLORS` of build/wealth/overview.py: real
 * estate in violet, cash in sky blue.
 */
const RK_WEALTH_COLORS = { realEstate: 'rk-c-violet', cash: 'rk-c-ciel' };
/**
 * Wealth: asset ring colours, owned share of the property, months of charges, placements.
 *
 * @param {{label: string, note: string, number: number|null, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkWealthVisual({ label, note, number, brief }) {
  if (/^patrimoine net/.test(label)) {
    const share = rkShareOfBlock(brief, 'anneau', /Répartition de tes actifs/);
    if (share !== undefined) return share;
  }
  if (/^immobilier net/.test(label)) {
    const estimate = note.match(/([\d  ]+)\s?€ estimé/);
    if (estimate && number != null) {
      const [, estimatedValue] = estimate;
      return rkMiniShare(
        [{ nom: 'À toi', valeur: number, couleur: RK_WEALTH_COLORS.realEstate }],
        rkParseNumber(estimatedValue)
      );
    }
  }
  const months = note.match(/(\d+) mois de charges/);
  if (months) {
    const [, monthCount] = months;
    return rkApplyTint(
      rkMiniProgress((Math.min(+monthCount, RK_MONTHS_PER_YEAR) / RK_MONTHS_PER_YEAR) * 100),
      RK_WEALTH_COLORS.cash
    );
  }
  if (/^placements/.test(label)) return rkShareOfBlock(brief, 'anneau', /Où vont tes/);
  return undefined;
}
/**
 * The monthly payment of a loan split into credit, insurance and guarantee, read from the
 * note of its "reste à payer" block.
 *
 * @param {Brief} brief
 * @returns {HTMLElement|null|undefined}
 */
function rkLoanPaymentSplit(brief) {
  const block = rkFindBlockByType(brief, 'repartition', /reste à payer/);
  const amounts =
    block &&
    String(block.note || '').match(
      /([\d,]+)\s€\sde crédit,\s([\d,]+)\s€\sd.assurance[^,]*?\set\s([\d,]+)\s€\sd.extension/
    );
  if (!amounts) return undefined;
  const [, credit, insurance, guarantee] = amounts;
  return rkMiniShare([
    { nom: 'Crédit', valeur: rkParseNumber(credit), couleur: 'serie-1' },
    { nom: 'Assurance', valeur: rkParseNumber(insurance), couleur: 'serie-3' },
    { nom: 'Garantie', valeur: rkParseNumber(guarantee), couleur: 'cat-4' },
  ]);
}
/**
 * Loans: the true amortization curve with today marked on it, the payment profile and split, and
 * the interest paid per year.
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkLoanVisual({ label, brief }) {
  if (/restant dû/.test(label)) {
    const curves = rkCollectBlocks(brief).filter(
      (block) => block.type === 'aires' && /Capital restant dû/.test(block.titre || '')
    );
    const curve = /^capital/.test(label) ? curves[curves.length - 1] : curves[0];
    if (curve) return rkMiniSparkline(rkExtractSeriesValues(curve), rkMiniBenchmark(curve));
  }
  if (/^mensualité/.test(label)) {
    const profile = rkFindBlock(brief, /Profil de la mensualité/);
    const markerIndex = rkMiniBenchmark(profile);
    if (profile && markerIndex != null)
      return rkMiniShare(
        profile.series
          .map((series) => ({
            nom: series.nom,
            valeur: series.valeurs[markerIndex],
            couleur: series.couleur,
          }))
          .sort((first, second) => second.valeur - first.valeur)
      );
  }
  if (/^prélevé par mois/.test(label)) {
    const split = rkLoanPaymentSplit(brief);
    if (split !== undefined) return split;
  }
  if (/^intérêts payés/.test(label)) {
    const block = rkFindBlock(brief, /Capital remboursé et intérêts/);
    const interest = block && block.series.filter((series) => /intérêts/i.test(series.nom))[0];
    if (interest)
      return rkApplyTint(
        rkMiniBars(interest.valeurs, {
          count: interest.valeurs.length,
          position: block.categories.indexOf(String(new Date().getFullYear()).slice(2)),
        }),
        interest.couleur,
        'Intérêts par année'
      );
  }
  return undefined;
}
/**
 * Bars of the offers found per publication day.
 *
 * @param {Array<{date: string}>} offers
 * @returns {HTMLElement|null}
 */
function rkOffersPerDay(offers) {
  const dates = [];
  const counts = {};
  offers.forEach((offer) => {
    if (!(offer.date in counts)) {
      counts[offer.date] = 0;
      dates.unshift(offer.date);
    }
    counts[offer.date]++;
  });
  return rkApplyTint(
    rkMiniBars(
      dates.map((date) => counts[date]),
      { count: dates.length }
    ),
    'd-sommeil',
    'Offres par jour de publication'
  );
}
/**
 * Freelance and missions: URSSAF per quarter, offers, daily rate range.
 *
 * @param {{label: string, value: string, note: string, number: number|null, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkFreelanceVisual({ label, value, note, number, brief }) {
  if (/prochain urssaf/.test(label)) {
    const block = rkFindBlockByType(brief, 'table', /Déclarations trimestrielles/);
    if (block) {
      const column = block.colonnes.map((entry) => entry.libelle).indexOf('URSSAF');
      const amounts = block.lignes.map((row) => rkParseNumber(row[column]));
      return rkApplyTint(
        rkMiniBars(amounts, { count: amounts.length, position: amounts.indexOf(number) }),
        'cat-1',
        'URSSAF par trimestre'
      );
    }
  }
  if (/prochain impôt/.test(label)) {
    const block = rkFindBlockByType(brief, 'table', /Déclarations trimestrielles/);
    if (block) {
      const column = block.colonnes.map((entry) => entry.libelle).indexOf('TVA');
      if (column >= 0) {
        const amounts = block.lignes.map((row) => rkParseNumber(row[column]));
        return rkApplyTint(
          rkMiniBars(amounts, { count: amounts.length, position: amounts.indexOf(number) }),
          'cat-2',
          'Échéances par trimestre'
        );
      }
    }
  }
  if (/offres retenues|télétravail/.test(label)) {
    const block = rkFindBlockByType(brief, 'liens', /Offres repérées/);
    if (block && block.items && block.items.length) {
      if (/télétravail/.test(label) && number != null)
        return rkApplyTint(rkMiniProgress((number / block.items.length) * 100), 'd-vfc');
      return rkOffersPerDay(block.items);
    }
  }
  if (/tjm relevé/.test(label)) {
    const range = value.match(/(\d+)\s*à\s*(\d+)/);
    const own = note.match(/(\d+)\s?€/);
    if (range && own) {
      const [, lowRate, highRate] = range;
      const [, ownRate] = own;
      return rkApplyTint(
        rkMiniRange(+ownRate, +lowRate, +highRate, {
          leftText: lowRate + ' à ' + highRate + ' €',
          rightText: 'toi : ' + ownRate + ' €',
        }),
        'd-calories'
      );
    }
  }
  return undefined;
}
/**
 * Health: history only, never a target to hit.
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkHealthVisual({ label, brief }) {
  const history = (pattern, title) => {
    const bars = rkMiniBars(rkExtractSeriesValues(rkFindBlock(brief, pattern)));
    return bars ? rkApplyTint(bars, null, title) : undefined;
  };
  if (/body battery/.test(label)) {
    const bars = history(/Body Battery et stress/, 'Maximum par jour, 14 jours');
    if (bars) return bars;
  }
  if (/^objectif .*pas/.test(label)) {
    const bars = history(/Pas par jour/, 'Pas par jour, 14 jours');
    if (bars) return bars;
  }
  if (/minutes intensives/.test(label)) {
    const bars = history(/Minutes intensives/, 'Minutes par semaine');
    if (bars) return bars;
  }
  return undefined;
}
/**
 * Pacing: minutes above the ceiling over 4 weeks (the light and the post-effort window carry
 * their own `visuel`).
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkPacingVisual({ label, brief }) {
  if (/^au-dessus de \d+ bpm/.test(label)) {
    const block = rkFindBlockByType(brief, 'pacing_frise');
    if (block)
      return rkApplyTint(
        rkMiniBars(
          block.jours.map((day) => day.min_plafond),
          { count: block.jours.length, strong: block.jours.map((day) => day.lourd) }
        ),
        null,
        'Minutes par jour, 4 semaines ; en plein, une journée chargée'
      );
  }
  return undefined;
}
/** Days of the "training, 7 days" row. */
const RK_WEEK_DAYS = 7;
/** Characters of the `YYYY-MM-DD` day at the start of an ISO date-time. */
const RK_ISO_DAY_LENGTH = 10;
/**
 * The last seven days as mini bars, full on a day that had a workout, today in full colour: which
 * days, not a count to fill (strokes are not a gauge of the design system).
 *
 * @param {{aujourdhui: string, jours: Object}} calendar - the sessions calendar block
 * @returns {HTMLElement|null}
 */
function rkWorkoutDaysBars(calendar) {
  const today = new Date(calendar.aujourdhui + RK_NOON_SUFFIX);
  const days = [];
  for (let offset = 0; offset < RK_WEEK_DAYS; offset++) {
    const day = new Date(today.getTime() - (RK_WEEK_DAYS - 1 - offset) * RK_DAY_MS)
      .toISOString()
      .slice(0, RK_ISO_DAY_LENGTH);
    days.push(calendar.jours[day] ? 1 : 0);
  }
  return rkMiniBars(days, { count: RK_WEEK_DAYS });
}
/**
 * Fitness: 10 km projection, workouts of the week, physical age range.
 *
 * @param {{item: KpiItem, label: string, value: string, note: string, number: number|null,
 *   brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkFitnessVisual({ item, label, note, number, brief }) {
  if (/projection 10 km/.test(label)) {
    const block = rkFindBlockByType(brief, 'allure');
    if (block)
      return rkApplyTint(
        rkMiniSparkline(block.points.map(([, pace]) => -pace)),
        item.teinte || 'd-allure'
      );
  }
  if (/entraînement, 7 jours/.test(label)) {
    const block = rkFindBlockByType(brief, 'calendrier');
    if (block && block.jours) return rkWorkoutDaysBars(block);
  }
  if (/âge physique/.test(label)) {
    const ages = note.match(/pour (\d+) ans ; atteignable (\d+)/);
    if (ages && number != null) {
      const [, realAge, reachableAge] = ages;
      return rkApplyTint(
        rkMiniRange(number, +reachableAge, +realAge, {
          leftText: 'atteignable ' + reachableAge,
          rightText: 'réel ' + realAge,
        }),
        'rk-t3'
      );
    }
  }
  return undefined;
}
/**
 * Groceries: how much each store cost per month, the cheapest meal.
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|null|undefined}
 */
function rkGroceriesVisual({ label, brief }) {
  if (/^(prepmymeal|dernier drive|uber eats)/.test(label)) {
    const block = rkFindBlock(brief, /dépenses d.alimentation/);
    const store =
      block &&
      block.series.filter(
        (series) => label.indexOf(series.nom.toLowerCase().replace('drive carrefour', 'drive')) >= 0
      )[0];
    if (store) {
      const amounts = store.valeurs.slice();
      while (amounts.length && !amounts[amounts.length - 1]) amounts.pop();
      return rkApplyTint(
        rkMiniBars(amounts, { count: amounts.length }),
        store.couleur,
        'Dépenses par mois'
      );
    }
  }
  if (/repas le moins cher/.test(label)) {
    const block = rkFindBlock(brief, /Ce que te coûte un repas/);
    if (block && block.valeurs)
      return rkMiniPrice({ names: block.categories, values: block.valeurs, unit: '€' });
  }
  return undefined;
}
/** The families of cells whose visual is drawn from a real block, in the order they are tried. */
const RK_REAL_VISUAL_FAMILIES = [
  rkOwnDataVisual,
  rkMarketVisual,
  rkBudgetVisual,
  rkWealthVisual,
  rkLoanVisual,
  rkFreelanceVisual,
  rkHealthVisual,
  rkPacingVisual,
  rkFitnessVisual,
  rkGroceriesVisual,
];
/**
 * One cell, one visual drawn from its real data, in its chart's colour; no data, no visual. The
 * families are tried in order and the first that answers (even with null) decides.
 *
 * @param {{item: KpiItem, label: string, value: string, note: string, number: number|null, brief: Brief}} cell
 * @param {KpiItem} cell.item
 * @param {string} cell.label - lower-cased label
 * @param {string} cell.value - displayed figure
 * @param {string} cell.note
 * @param {number|null} cell.number - the figure as a number
 * @param {Brief} cell.brief
 * @returns {HTMLElement|null}
 */
function rkRealVisual(cell) {
  for (const family of RK_REAL_VISUAL_FAMILIES) {
    const visual = family(cell);
    if (visual !== undefined) return visual;
  }
  return null;
}
/** Highest score, and hence the full width of its progress bar. */
const RK_SCORE_MAX = 100;
/** Highest percentage a "%" cell may show before it is not drawn as a progress bar. */
const RK_PERCENT_BAR_MAX = 300;
/**
 * Cells about today: the workout week, today's steps, Body Battery.
 *
 * @param {{label: string, value: string, number: number|null, brief: Brief}} cell
 * @returns {HTMLElement|undefined}
 */
function rkTodayVisual({ label, value, number, brief }) {
  if (/séance du jour/.test(label)) {
    const program = rkCollectBlocks(brief).find((block) => block.type === 'programme');
    if (program && (program.semaine || []).length) return rkMiniWeek(program.semaine);
  }
  if (/aujourd.hui|pas aujourd/.test(label) && /\bpas\b/.test(value) && number != null) {
    const bars = rkMiniBars(rkExtractSeriesValues(rkFindBlock(brief, /Pas par jour/)));
    if (bars) return rkApplyTint(bars, null, 'Pas par jour, 14 jours');
  }
  if (/body battery/.test(label)) {
    const curve = rkMiniSparkline(
      rkExtractSeriesValues(rkFindBlock(brief, /Body Battery aujourd/))
    );
    if (curve) return curve;
    if (number != null)
      return rkMiniProgress(number, number + ' / ' + RK_SCORE_MAX, 'réserve d’énergie');
  }
  return undefined;
}
/**
 * Cells whose own text says how to draw them: a range in the note, a score, a percentage, a
 * "x / y" count, an amount over a total.
 *
 * @param {{label: string, value: string, note: string, number: number|null}} cell
 * @returns {HTMLElement|undefined}
 */
function rkTextVisual({ label, value, note, number }) {
  const range = note.match(/plage (\d+) à (\d+)/);
  if (range && number != null) {
    const [, low, high] = range;
    /* the note above already says the range */
    return rkMiniRange(number, +low, +high, { leftText: '' });
  }
  if (/score/.test(label) && number != null && number <= RK_SCORE_MAX)
    return rkMiniProgress(number, number + ' / ' + RK_SCORE_MAX, '');
  if (
    /%/.test(value) &&
    !/^[+\-−]/.test(value.trim()) &&
    number != null &&
    number >= 0 &&
    number <= RK_PERCENT_BAR_MAX
  )
    return rkMiniProgress(
      number,
      '',
      /hier/.test(value) ? 'hier' : /net/.test(value) ? 'du revenu net' : ''
    );
  const count = value.match(/^(\d+)\s+\/\s+(\d+)$/);
  if (count) {
    const [, doneCount, totalCount] = count;
    return rkMiniProgress((+doneCount / +totalCount) * 100);
  }
  const ofTotal = note.match(/sur ([\d  ]+(?:,\d+)?)\s?€/);
  if (ofTotal && /€/.test(value) && number != null) {
    const [, totalText] = ofTotal;
    const total = rkParseNumber(totalText);
    if (total)
      return rkApplyTint(
        rkMiniProgress((number / total) * 100, Math.round((number / total) * 100) + ' %', ''),
        /agios|intérêts/.test(label) ? 'cat-2' : null
      );
  }
  return undefined;
}
/**
 * Cells drawn from the series of a chart block: which cell label, which block title, which
 * series, as bars or as a line.
 */
const RK_SERIES_VISUAL_RULES = [
  { label: /calorie/, block: /Calories brûlées/, kind: 'bars' },
  { label: /sommeil moyen/, block: /Durée de sommeil/, kind: 'bars' },
  { label: /fc au repos/, block: /Fréquence cardiaque au repos/, kind: 'line' },
  { label: /marge|liquidit/, block: /Liquidités/, kind: 'line' },
  { label: /panier etf/, block: /ETF contre cryptos/, kind: 'line', series: /ETF/ },
  { label: /panier crypto/, block: /ETF contre cryptos/, kind: 'line', series: /Crypto/ },
  { label: /épargne fin|épargne en fin/, block: /Épargne en fin de mois/, kind: 'line' },
  { label: /course, 4 semaines|distance/, block: /Distance courue/, kind: 'bars' },
  { label: /restant dû/, block: /Capital restant dû/, kind: 'line' },
  { label: /jours facturés/, block: /Jours facturés/, kind: 'bars' },
  { label: /pas, moyenne|moyenne 7 jours/, block: /Pas par jour/, kind: 'bars' },
];
/**
 * The first series rule that matches the cell and has data.
 *
 * @param {{label: string, brief: Brief}} cell
 * @returns {HTMLElement|undefined}
 */
function rkSeriesVisual({ label, brief }) {
  for (const rule of RK_SERIES_VISUAL_RULES) {
    if (!rule.label.test(label)) continue;
    const values = rkExtractSeriesValues(rkFindBlock(brief, rule.block), rule.series);
    const visual = rule.kind === 'bars' ? rkMiniBars(values) : rkMiniSparkline(values);
    if (visual) return visual;
  }
  return undefined;
}
/**
 * The mini chart of a KPI cell. A cell the build described (`visuel`) is drawn from that and
 * nothing else, never substituting another drawing, even when there isn't enough data to plot;
 * otherwise the cell's words decide.
 *
 * @param {KpiItem} item
 * @param {Brief} brief
 * @returns {HTMLElement|null}
 */
function rkBuildKpiVisual(item, brief) {
  if (item.visuel) return rkDataVisual(item.visuel);
  const label = String(item.libelle || '').toLowerCase();
  const value = String(item.valeur || '');
  const note = String(item.note || '');
  const number = rkParseNumber(value);
  const cell = { item, label, value, note, number, brief };
  const real = rkRealVisual(cell);
  if (real) return real;
  return rkTodayVisual(cell) || rkTextVisual(cell) || rkSeriesVisual(cell) || null;
}
/** Share of a cell, between 0 and 1, that must be visible before its figure starts rolling. */
const RK_OBSERVER_VISIBLE_RATIO = 0.25;
/**
 * Observer that rolls the numbers and grows the bars every time a cell appears; null when the
 * browser has none or the reader prefers reduced motion.
 */
const RK_COUNTER_OBSERVER =
  window.IntersectionObserver &&
  !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)
    ? new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            const cell = entry.target;
            if (!entry.isIntersecting) return;
            if (cell.classList.contains('rk-vu')) return;
            cell.classList.add('rk-vu');
            RK_COUNTER_OBSERVER.unobserve(cell);
            const figure = cell.querySelector('.rk-kpi-v b');
            if (figure) rkAnimateCounters(figure);
          });
        },
        { threshold: RK_OBSERVER_VISIBLE_RATIO }
      )
    : null;
/**
 * Watches a cell for the rolling-number animation, or shows it at once when animations are off
 * or the page is refreshing quietly.
 *
 * @param {HTMLElement} cell
 */
function rkObserveAnimations(cell) {
  if (RK_COUNTER_OBSERVER && !RK_QUIET_REFRESH) RK_COUNTER_OBSERVER.observe(cell);
  else cell.classList.add('rk-vu');
}
/** Longest duration, in ms, of a rolling number. */
const RK_COUNTER_MAX_MS = 1200;
/** Base duration, in ms, of a rolling number, before its digits add to it. */
const RK_COUNTER_BASE_MS = 500;
/** Duration, in ms, that each digit of the target adds to a rolling number. */
const RK_COUNTER_PER_DIGIT_MS = 90;
/** Exponent of the ease-out curve of a rolling number (3: cubic, fast start, soft landing). */
const RK_COUNTER_EASE_EXPONENT = 3;
/** Units after which a figure may roll (anything else, like a date or a name, stays still). */
const RK_COUNTER_UNITS =
  /^[  ]?(€|k€|%|pas\b|kcal|km\b|min\b|h\b|bpm|ms\b|\/min|j\b|jours?\b|séances?|mails?|produits?|repas|sorties?|nuits?)/;
/**
 * Rolls a figure from zero to its value (ease-out), then restores its exact text. Figures with
 * an unknown unit, or equal to zero, stay still.
 *
 * @param {HTMLElement} figure - the `<b>` that holds the value
 */
function rkAnimateCounters(figure) {
  const text = figure.dataset.v || figure.textContent;
  figure.dataset.v = text;
  const parts = text.match(/^([+\-−]?)(\d[\d  ]*(?:[,.]\d+)?)(.*)$/);
  if (!parts) return;
  const [, sign, amountText, unitText] = parts;
  const digits = amountText.replace(/[  ]+$/, '');
  const suffix = amountText.slice(digits.length) + unitText;
  if (suffix.trim() && !RK_COUNTER_UNITS.test(suffix)) return;
  const target = parseFloat(digits.replace(/[  ]/g, '').replace(',', '.'));
  const decimals = (digits.split(/[,.]/)[1] || '').length;
  if (!Number.isFinite(target) || target === 0) return;
  let startTime = null;
  const duration = Math.min(
    RK_COUNTER_MAX_MS,
    RK_COUNTER_BASE_MS + target.toString().length * RK_COUNTER_PER_DIGIT_MS
  );
  function step(time) {
    if (!startTime) startTime = time;
    const progress = Math.min(1, (time - startTime) / duration);
    const eased = 1 - (1 - progress) ** RK_COUNTER_EASE_EXPONENT;
    figure.textContent = sign + formatNumber(target * eased, decimals) + suffix;
    if (progress < 1) requestAnimationFrame(step);
    else figure.textContent = text;
  }
  requestAnimationFrame(step);
}
