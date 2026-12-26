const MONEY_THEMES = ['budget', 'finances', 'patrimoine', 'freelance'];
const MONEY_HALOS = [
  { title: /^(Ton mois|Ta semaine|Ton budget)/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Par catégorie/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Mouvements signalés/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Remboursements/, main: '--d-coeur', second: '--rk-c-violet' },
  { title: /alimentation/, main: '--rk-ambre-p', second: '--rk-vert' },
  { title: /^Tes comptes/, main: '--rk-bleu', second: '--rk-c-cyan' },
  { title: /net prévu/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /charges fixes/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /prélèvements/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Ton portefeuille/, main: '--rk-bleu', second: '--rk-c-violet' },
  { title: /^Tes lignes/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Où vont/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Repères/, main: '--rk-c-cyan', second: '--rk-vert' },
  { title: /^Les mouvements du jour/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Économie/, main: '--rk-c-cyan', second: '--rk-vert' },
  { title: /^Ton patrimoine/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Face aux/, main: '--rk-c-indigo', second: '--rk-c-cyan' },
  { title: /trésorerie/, main: '--rk-c-cyan', second: '--rk-vert' },
  { title: /^Ton emprunt/, main: '--rk-bleu', second: '--rk-c-cyan' },
  { title: /^(Tes prêts|Ton prêt)/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Ce que tu paies/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Ton crédit/, main: '--rk-bleu', second: '--rk-c-violet' },
  { title: /reste à payer/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^À prévoir/, main: '--rk-c-orange', second: '--rk-ambre-p' },
  { title: /^Ce que tu gagnes/, main: '--rk-vert', second: '--rk-c-cyan' },
  { title: /^Ce qui va sortir/, main: '--rk-c-orange', second: '--rk-c-rose' },
  { title: /^Ton année/, main: '--rk-bleu', second: '--rk-vert' },
  { title: /^À regarder/, main: '--rk-c-violet', second: '--rk-c-rose' },
  { title: /^Les autres offres/, main: '--rk-c-cyan', second: '--rk-vert' },
];
const MONEY_DEFAULT_HALO = { main: '--rk-c-indigo', second: '--rk-c-violet' };
function moneyHalo(title) {
  return MONEY_HALOS.find((halo) => halo.title.test(title)) || MONEY_DEFAULT_HALO;
}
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
