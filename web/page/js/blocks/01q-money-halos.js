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
