/* Patrimoine: the cards of the exported page, from the records of `kit/page/wealth.py`; a line opens its record. */

const WEALTH_TITLE = 'Ton patrimoine';

/** A line of the list opens the record itself: it can be read, changed or taken away there. */
function openWealthSheet(asset) {
  KIT.openRecord(asset.id);
}

/** What is owned, as the list of the page reads it. */
const kitAsset = (item) => ({
  id: item.id,
  name: item.nom,
  brand: item.marque,
  value: item.valeur,
  amount: Math.max(item.montant, 0),
  color: item.couleur,
  note: [item.note, item.gain && `${item.gain} depuis l’achat`].filter(Boolean).join(', '),
});

/** A loan that no owned thing stands for: it is read under the list. */
const kitDebt = (item) =>
  rkListRow({
    picture: 'emprunt',
    title: item.nom,
    subtitle: item.note,
    trailing: el('b', null, item.valeur),
    onOpen: () => KIT.openRecord(item.id),
  });

/** The households of the same age: the median, the person, and the average. */
function kitAgesCard({ titre, toi, mediane, moyenne, source }) {
  const values = [toi, mediane, moyenne];
  const block = { titre, series: [{ couleur: 'rk-c-violet', valeurs: values }] };
  const card = buildWealthComparison(block);
  card.querySelector('.rk-contenu').append(el('p', 'note', source));
  return card;
}

BLOCK_RENDERERS.patrimoine = (block) => {
  const page = el('div', 'bk bk-acc pat');
  const assets = block.biens.map(kitAsset);
  const ring = renderDonutBlock({ type: 'anneau', unite: '€', centre: '', segments: block.parts });
  const figures = [{ libelle: WEALTH_TITLE, valeur: block.net, note: block.note }];
  const card = buildWealthCard({ figures, ring, assets });
  if (block.dettes.length) card.querySelector('.pat-biens').append(...block.dettes.map(kitDebt));
  page.append(card);
  if (block.ages) {
    const foot = el('div', 'pat-pied');
    foot.append(kitAgesCard(block.ages));
    page.append(foot);
  }
  return page;
};

/** The lines under a loan: its schedule, when it can be worked out here, and its record. */
function kitLoanLinks(block, schedule) {
  const lines = [
    {
      title: 'La fiche',
      subtitle: block.faits.join(', ') || 'Ce que tu sais de ce crédit',
      open: () => KIT.openRecord(block.id),
    },
  ];
  // the page works a schedule out from the loan itself, and knows no big last payment
  if (schedule && !schedule.prets.some((loan) => loan.solde_final)) {
    const card = renderMortgageScheduleBlock(schedule);
    const fill = (area) => {
      area.append(card);
      card.drawRows();
      requestAnimationFrame(() => showHomeLoanNextMonth(card));
    };
    lines.unshift({ title: 'Échéancier', subtitle: 'Mois par mois, avec l’export CSV', fill });
  }
  return buildLoanReferences(lines);
}

/** The figures of a loan, its curve, and what it costs each year. */
function kitLoanCards(block) {
  const { soldes: balances, mois: categories, echeancier: schedule, couleur } = block;
  const curve = { categories, series: [{ valeurs: balances }] };
  const paid = { valeurs: block.capital, couleur };
  const interest = { valeurs: block.interets, couleur: 'cat-2' };
  return [
    buildHomeLoanCard({ figures: block.chiffres, schedule, curve }),
    buildHomeLoanYears({ series: [paid, interest] }, schedule),
  ];
}

/** A loan whose schedule is not known: only what is left. */
function kitPlainLoan({ reste, note }) {
  const content = el('div', 'rk-contenu');
  const lead = el('div', 'bk-gros');
  lead.append(el('b', null, reste));
  content.append(lead, el('p', 'note', `à rembourser, ${note}`));
  return [rkCard({ className: 'bk-ana', title: 'Ton emprunt', content })];
}

BLOCK_RENDERERS.credit = (block) => {
  const page = el('div', 'bk bk-acc pret');
  const [card, ...others] = block.soldes ? kitLoanCards(block) : kitPlainLoan(block);
  card.querySelector('.rk-cadre-t b').textContent = block.nom;
  page.append(card, ...others, kitLoanLinks(block, block.echeancier));
  return page;
};
