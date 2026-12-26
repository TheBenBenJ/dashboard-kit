/*
 * Halos of the money pages, Budget, Investissements, Patrimoine and Freelance: each card has the
 * colour of its subject, and two neighbours never share one. The cards of these pages come from
 * eight layouts and from the generic frame; painting them here, once they are laid out, keeps the
 * whole palette in one table.
 */
const MONEY_THEMES = ['budget', 'finances', 'patrimoine', 'freelance'];

/**
 * Colours of a card, by the start of its title (« Ton décembre » changes every month: read by its
 * end). The first match wins.
 * @type {{ title: RegExp, main: string, second: string }[]}
 */
const MONEY_HALOS = [
  /* Budget */
  { title: /^(Ton mois|Ta semaine|Ton budget)/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Par catégorie/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Mouvements signalés/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Remboursements/, main: '--d-coeur', second: '--rk-c-violet' },
  { title: /alimentation/, main: '--rk-ambre-p', second: '--rk-vert' },
  { title: /^Tes comptes/, main: '--rk-bleu', second: '--rk-c-cyan' },
  { title: /net prévu/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /charges fixes/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /prélèvements/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  /* Investissements */
  { title: /^Ton portefeuille/, main: '--rk-bleu', second: '--rk-c-violet' },
  { title: /^Tes lignes/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Où vont/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Repères/, main: '--rk-c-cyan', second: '--rk-vert' },
  { title: /^Les mouvements du jour/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Économie/, main: '--rk-c-cyan', second: '--rk-vert' },
  /* Patrimoine */
  { title: /^Ton patrimoine/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Face aux/, main: '--rk-c-indigo', second: '--rk-c-cyan' },
  { title: /trésorerie/, main: '--rk-c-cyan', second: '--rk-vert' },
  { title: /^Ton emprunt/, main: '--rk-bleu', second: '--rk-c-cyan' },
  { title: /^(Tes prêts|Ton prêt)/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Ce que tu paies/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Ton crédit/, main: '--rk-bleu', second: '--rk-c-violet' },
  { title: /reste à payer/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^À prévoir/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  /* Freelance */
  { title: /^Ce que tu gagnes/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Ce qui va sortir/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Ton année/, main: '--rk-bleu', second: '--rk-vert' },
  { title: /^À regarder/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Les autres offres/, main: '--rk-c-cyan', second: '--rk-vert' },
];
/** The strips of references have no title; a card nobody named here keeps this one too. */
const MONEY_DEFAULT_HALO = { main: '--rk-c-indigo', second: '--rk-c-violet' };

/**
 * The two colours of a money card.
 * @param {string} title
 * @returns {{ main: string, second: string }} names of colour tokens
 */
function moneyHalo(title) {
  return MONEY_HALOS.find((halo) => halo.title.test(title)) || MONEY_DEFAULT_HALO;
}

/**
 * Tints every card of an area, the halo alone: a logo found by the generic frame goes away. A frame
 * inside another one stays bare, the outer card already has its colour.
 * @param {HTMLElement} area the page, or the part of it that was drawn again
 * @returns {void}
 */
function moneyPaintHalos(area) {
  area.querySelectorAll('.rk-cadre').forEach((card) => {
    if (card.parentElement.closest('.rk-cadre')) return;
    const heading = card.querySelector('.rk-cadre-t > b');
    const { main, second } = moneyHalo(heading ? heading.textContent.trim() : '');
    rkPaintBackdrop(card, null);
    card.classList.add('rk-halo');
    card.style.setProperty('--halo', 'var(' + main + ')');
    card.style.setProperty('--halo-2', 'var(' + second + ')');
  });
}
