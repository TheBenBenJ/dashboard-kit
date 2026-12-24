/* The health screen: the layout of the exported page, with the measures the services of the kit give. */

const KIT_SESSION_ROWS = 8;

/** Cards of a row and strips of figures, by the titles `kit/page/health.py` gives them. */
const HEALTH_PARTS = [
  {
    title: 'Ta nuit',
    rows: [
      { cards: [['Durée de sommeil'], ['Variabilité cardiaque, 30 nuits']] },
      { figures: ['Sommeil moyen', 'Variabilité cardiaque', 'Cœur au repos'] },
    ],
  },
  {
    title: 'Tes journées',
    rows: [
      { cards: [['Pas par jour'], ['Calories actives par jour']] },
      { figures: ['Pas par jour', 'Poids'] },
    ],
  },
  { title: 'Au fil des semaines', rows: [{ cards: [['Cœur au repos'], ['Séances']] }] },
];
const HEALTH_DUPLICATE_CHARTS = [];
const HEALTH_FIGURE_CARDS = {};
const HEALTH_SKIES = { 'Durée de sommeil': 'rk-sky-night' };
const HEALTH_READING_TITLE = 'Lecture de la santé';
/** No card of the kit has the backdrop of a brand. */
const HEALTH_HEART_TITLE = null;
function rkPaintGlow() {}

function kitSessionRow({ titre, sous, quand }) {
  return rkListRow({
    picture: 'activite',
    title: titre,
    subtitle: sous,
    trailing: el('small', null, quand),
  });
}

BLOCK_RENDERERS.seances = (block) =>
  rkCard({
    title: block.titre,
    halo: 'sante',
    content: rkShortList({
      items: block.items,
      build: kitSessionRow,
      limit: KIT_SESSION_ROWS,
      title: block.titre,
    }),
  });
