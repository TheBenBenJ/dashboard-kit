/*
 * What the components of the program (`engine/src/js`) read and the kit decides: names, menus, colours and pictograms. This file and
 * the other seams share the scope of that page (`kit/page/assembly.py` puts them together): the names it expects are
 * kept as they are.
 */

/** What the kit gives the page: who it is for, and what a menu opens. The modules of `web/js/` fill it. */
const KIT = {
  profile: { name: '', place: '', title: '', logos: false },
  /** The element of a screen of the kit: `{ services: (block) => … }`. */
  screens: {},
  /** The services to name next to the data of a card. */
  creditsOf: () => [],
  /** Whether the person writes the data of a card in the page: nothing is read then. */
  isWritten: () => false,
  /** Opens what feeds a card: `openSources('news')`. */
  openSources: () => {},
  /** The sheet of a medicine, and the form that adds or changes one. */
  openMedicine: () => {},
  /** The sheet of a record (« fiche ») of a part made of them, by its id. */
  openRecord: () => {},
  /** The form of a new record: `writeRecord('car', 'service')`. */
  writeRecord: () => {},
  /** The sheet of a note written in the page, and the form that adds or changes one. */
  openNote: () => {},
  editNote: () => {},
  /** Opens how often what feeds a card is read: `openRhythm('news')`. */
  openRhythm: () => {},
  /** Closes the session. */
  signOut: () => {},
};

/** Every request says that it comes from this page; a closed session opens the password again. */
const fetch = async (address, { headers, ...options } = {}) => {
  const place = address.startsWith('/') ? window.KIT_BASE + address : address;
  const answer = await window.fetch(place, {
    ...options,
    headers: { ...headers, 'X-Dashboard-Kit': '1' },
  });
  if (answer.status === 401) window.location.reload();
  return answer;
};

/** The page always comes from its server: what is ticked or changed is sent to it. */
const SYNC_ENABLED = true;
const RK_ADMIN = [];
const RK_MOVED_TABS = {};
const RK_NO_LINK_TABS = [];
const SCREENS_AHEAD = [
  'a-traiter',
  'actu',
  'budget',
  'patrimoine',
  'sante',
  'traitement',
  'dossier',
  'courses',
  'voiture',
  'notes',
  'fichiers',
  'musique',
];

const RK_NAV_GROUPS = [
  { title: 'Aujourd’hui', ids: ['accueil', 'a-traiter', 'actu'] },
  { title: 'Argent', ids: ['budget', 'patrimoine'] },
  { title: 'Santé', ids: ['sante', 'traitement', 'dossier'] },
  { title: 'Outils', ids: ['courses', 'voiture', 'notes', 'fichiers', 'musique'] },
  { title: 'Réglages', ids: ['services', 'routines', 'affichage'] },
];
/** One per group, in the same order. */
const RK_TAB_BAR_ITEMS = [
  { label: 'Accueil', icon: 'accueil' },
  { label: 'Argent', icon: 'budget' },
  { label: 'Santé', icon: 'sante' },
  { label: 'Outils', icon: 'papiers' },
  { label: 'Réglages', icon: 'vt-cle' },
];
const HOME_GROUPS = [
  {
    title: 'En un coup d’œil',
    ids: [
      'budget',
      'patrimoine',
      'sante',
      'traitement',
      'dossier',
      'courses',
      'voiture',
      'notes',
      'fichiers',
      'musique',
    ],
  },
];

/** The capability whose services feed each screen, for the menu of its cards. */
const KIT_CAPABILITIES = {
  'a-traiter': 'mail',
  actu: 'news',
  budget: 'bank',
  patrimoine: 'wealth',
  sante: 'health',
  traitement: 'treatment',
  dossier: 'medical',
  courses: 'groceries',
  voiture: 'car',
  notes: 'notes',
  fichiers: 'files',
  musique: 'music',
};
/** The cards that another capability feeds, by the type of their block. */
const KIT_CARD_CAPABILITIES = { agenda: 'calendar' };

const NAV_TODO_RUBRIC_ICONS = {
  mail: 'mail',
  agenda: 'agenda',
  réglages: 'vt-cle',
  pharmacie: 'rk-pilule',
  ordonnance: 'rk-ordo',
  consultation: 'rk-stetho',
  vaccin: 'rk-bouclier',
  voiture: 'voiture',
  courses: 'courses',
};
/** A mail has no priority of its own: only what an agent left to finish says so. */
const NAV_TODO_PRIORITIES = { haute: { label: 'À compléter', tone: 'ambre' } };
const INBOX_COLUMNS = [
  { title: 'Reçus aujourd’hui', priority: 'haute', sky: 'rk-sky-table' },
  { title: 'Cette semaine', priority: 'moyenne', sky: 'rk-sky-stage' },
  { title: 'Plus anciens', priority: 'basse', sky: 'rk-sky-aurora' },
];

const MONEY_THEMES = ['budget', 'patrimoine'];
const MONEY_HALOS = [
  { title: /^(Ton mois|Ta semaine|Ton budget)/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Par catégorie/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /mouvements/i, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Tes comptes/, main: '--rk-bleu', second: '--rk-c-cyan' },
  { title: /charges fixes/, main: '--rk-c-violet', second: '--rk-c-rose' },
];

/** The two colours of the glow behind a card, by what it is about. */
const RK_HALOS = {
  budget: { main: 'var(--rk-vert)', second: 'var(--rk-c-sarcelle)' },
  patrimoine: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  agenda: { main: 'var(--rk-bleu)', second: 'var(--rk-c-violet)' },
  rappels: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  taches: { main: 'var(--rk-c-sarcelle)', second: 'var(--rk-bleu)' },
  lecture: { main: 'var(--rk-c-violet)', second: 'var(--rk-bleu)' },
  musique: { main: 'var(--rk-c-rose)', second: 'var(--rk-c-violet)' },
  sante: { main: 'var(--rk-c-rose)', second: 'var(--rk-c-orange)' },
  traitement: { main: 'var(--rk-vert)', second: 'var(--rk-c-cyan)' },
  dossier: { main: 'var(--rk-c-cyan)', second: 'var(--rk-c-rose)' },
  courses: { main: 'var(--rk-c-orange)', second: 'var(--rk-vert)' },
  voiture: { main: 'var(--rk-bleu)', second: 'var(--rk-c-cyan)' },
  notes: { main: 'var(--rk-c-orange)', second: 'var(--rk-vert)' },
  fichiers: { main: 'var(--rk-c-cyan)', second: 'var(--rk-c-indigo)' },
  playlists: { main: 'var(--rk-c-indigo)', second: 'var(--rk-c-violet)' },
  artistes: { main: 'var(--rk-c-orange)', second: 'var(--rk-c-rose)' },
  meteo: { main: 'var(--rk-c-cyan)', second: 'var(--rk-bleu)' },
  reglages: { main: 'var(--rk-bleu)', second: 'var(--rk-c-sarcelle)' },
};
const NEWS_READING_HALO = 'lecture';
const READINGS_OTHER_HALO = 'lecture';
const READINGS_LEAD_IDS = ['actu'];
const READINGS_HALOS = { 'a-traiter': 'rappels', actu: 'lecture' };
const LEARN_DOMAINS = {};
const RK_CARD_SKIES = {};
const RK_READING_VEILS = {};
const PICTO_FIRST_SECTIONS = { budget: 1 };
const RK_SECTION_ICONS = {};
const NAV_AGENDA_ICONS = { agenda: 'agenda', budget: 'budget' };

const HBARS_BRAND_COLOURS = {};
const RK_FOOT_KPI_ICONS = [];
const RK_SERIES_VISUAL_RULES = [];
const RK_REAL_VISUAL_FAMILIES = [rkOwnDataVisual, rkBudgetVisual];
const RK_FALLBACK_ICONS = {
  budget: ['budget', 'euro', 'rk-calcul', 'rk-tirelire', 'rk-carte', 'rk-pieces'],
  patrimoine: ['patrimoine', 'emprunt', 'rk-tirelire', 'euro'],
  accueil: ['activite', 'agenda', 'mail', 'rk-cible', 'rk-horloge'],
  'a-traiter': ['mail', 'rk-colis', 'rk-carte', 'rk-alerte', 'agenda'],
  actu: ['actu', 'rk-info', 'rk-alerte', 'rk-bouclier'],
  sante: ['sante', 'activite', 'rk-horloge'],
  traitement: ['rk-pilule', 'rk-ordo', 'rk-croix'],
  dossier: ['rk-stetho', 'agenda', 'rk-bouclier', 'rk-ordo'],
  courses: ['courses', 'agenda', 'rk-tirelire', 'rk-sac'],
  voiture: ['voiture', 'vt-cle', 'euro', 'rk-bouclier'],
  notes: ['notes', 'rk-info', 'fichier'],
  fichiers: ['papiers', 'fichier', 'image'],
  musique: ['musique', 'rk-etoile', 'rk-horloge', 'casque'],
};
const RK_GLYPH_ICON_RULES = [
  { pattern: /mail/, icon: 'mail' },
  { pattern: /écout|titre|artiste|playlist/, icon: 'musique' },
  { pattern: /échéance|rendez-vous/, icon: 'agenda' },
  { pattern: /épargne|trésorerie|mensualité|charges|€/, icon: 'euro' },
];
const RK_ICON_RULES = [
  { pattern: /sommeil|nuit/, icon: 'rk-lune', tone: 'indigo' },
  { pattern: /cœur|cardiaque|poids/, icon: 'sante', tone: 'rose' },
  { pattern: /\bpas\b/, icon: 'activite', tone: 'vert' },
  { pattern: /épargne/, icon: 'rk-tirelire', tone: 'vert' },
  { pattern: /crédit|emprunt|dette/, icon: 'rk-calcul', tone: 'indigo' },
  { pattern: /compte|solde/, icon: 'rk-carte', tone: 'bleu' },
  { pattern: /dépens|sorti/, icon: 'rk-pieces', tone: 'ambre' },
  { pattern: /revenu|entré|reçu/, icon: 'rk-hausse', tone: 'vert' },
  { pattern: /mail/, icon: 'mail', tone: 'bleu' },
  { pattern: /rendez-vous|agenda/, icon: 'agenda', tone: 'bleu' },
];
const RK_BUDGET_CAT_COLORS = [
  { pattern: /alimentation|courses|restaurant/i, label: 'Alimentation', color: 'cat-4' },
  { pattern: /logement|maison|loyer/i, label: 'Logement', color: 'serie-3' },
  { pattern: /transport|voyage|auto|carburant/i, label: 'Transports', color: 'cat-2' },
  { pattern: /abonnement|téléph|internet/i, label: 'Abonnements', color: 'cat-1' },
  { pattern: /sant[ée]|bien-être/i, label: 'Santé', color: 'marche' },
  { pattern: /sortie|loisir/i, label: 'Sorties et loisirs', color: 'rk-c-indigo' },
  { pattern: /shopping|achat/i, label: 'Achats', color: 'rk-rose' },
  { pattern: /hors budget/i, label: 'Hors budget', color: 'rk-hors-budget' },
  { pattern: /banque|impôt/i, label: 'Banque', color: 'serie-1' },
  { pattern: /[ée]pargne/i, label: 'Épargne', color: 'serie-3' },
];

/** Companies recognised in a text, for their logo. A mail brings its own domain: it needs no line here. */
const RK_BRANDS = [
  { pattern: /colissimo/, domain: 'colissimo.fr' },
  { pattern: /chronopost/, domain: 'chronopost.fr' },
  { pattern: /mondial relay/, domain: 'mondialrelay.fr' },
  { pattern: /amazon/, domain: 'amazon.fr' },
  { pattern: /paypal/, domain: 'paypal.com' },
  { pattern: /netflix/, domain: 'netflix.com' },
  { pattern: /spotify/, domain: 'spotify.com' },
  { pattern: /deezer/, domain: 'deezer.com' },
];
/** Merchants of a bank statement, looked for only there: their names are common words elsewhere. */
const RK_MERCHANTS = [
  { pattern: /\bcarrefour\b/, domain: 'carrefour.fr' },
  { pattern: /\bleclerc\b/, domain: 'e.leclerc' },
  { pattern: /\blidl\b/, domain: 'lidl.fr' },
  { pattern: /\bauchan\b/, domain: 'auchan.fr' },
  { pattern: /\bmonoprix\b/, domain: 'monoprix.fr' },
  { pattern: /intermarch/, domain: 'intermarche.com' },
  { pattern: /\bpicard\b/, domain: 'picard.fr' },
  { pattern: /\bsncf\b/, domain: 'sncf-connect.com' },
  { pattern: /\bratp\b/, domain: 'ratp.fr' },
  { pattern: /uber ?eats/, domain: 'ubereats.com' },
  { pattern: /\buber\b/, domain: 'uber.com' },
  { pattern: /deliveroo/, domain: 'deliveroo.fr' },
  { pattern: /\bfnac\b/, domain: 'fnac.com' },
  { pattern: /decathlon/, domain: 'decathlon.fr' },
  { pattern: /\bikea\b/, domain: 'ikea.com' },
  { pattern: /\bedf\b/, domain: 'edf.fr' },
  { pattern: /\bengie\b/, domain: 'engie.fr' },
  { pattern: /\bfree\b/, domain: 'free.fr' },
  { pattern: /\borange\b/, domain: 'orange.fr' },
  { pattern: /\bsfr\b/, domain: 'sfr.fr' },
  { pattern: /bouygues/, domain: 'bouyguestelecom.fr' },
];
