/*
 * Patrimoine › Emprunt voiture: the same screen as the home loan (01m-home-loan.js), whose curve
 * ends on the big last payment. The contract, the insurances and the rest open in sheets. The data
 * also feeds Home and the Reading view.
 */
const CAR_LOAN_PART = 'voiture';
const CAR_LOAN_TITLES = {
  contract: 'Le contrat',
  insurance: 'Assurances et garanties',
  change: 'Si tu veux changer quelque chose',
  contacts: 'Qui appeler',
  schedule: 'Échéancier restant',
};
/** Points of the reading (wire titles) that every loan has; the others come from its contract. */
const CAR_LOAN_POINTS = { final: 'Dernière échéance.', progress: 'Où tu en es.' };

/**
 * Lays out the part. Without its figures, its curve or its last payment (a loan paid off), the
 * blocks stay as they are.
 *
 * @param {HTMLElement} section - the `.diapo` of the theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 */
function layoutCarLoan(section, theme, wrappers) {
  const cards = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => wrapper && block.partie === CAR_LOAN_PART);
  const typed = (type) => cards.find(({ block }) => block.type === type);
  const titled = (title) => cards.find(({ block }) => block.titre === title);
  const reading = typed('analyse');
  const figures = typed('kpis');
  const charts = typed('deux');
  const points = reading ? reading.block.points || [] : [];
  const point = (title) => points.find((entry) => entry.titre === title);
  const final = point(CAR_LOAN_POINTS.final);
  if (!figures || !charts || !final) return;
  const curve = charts.block.blocs.find((child) => child.type === 'aires');
  const leftIndex = charts.block.blocs.findIndex((child) => child.type === 'repartition');
  const page = el('div', 'bk bk-acc pret');
  page.dataset.partie = CAR_LOAN_PART;
  section.insertBefore(page, cards[0].wrapper);
  page.appendChild(buildCarLoanCard(figures.block.items, curve, final));
  const pair = el('div', 'pret-pied');
  if (leftIndex >= 0) {
    const frame = charts.wrapper.querySelector('.deux').children[leftIndex];
    /* the ring already says the amount of the title */
    const title = frame.querySelector('b');
    if (title) title.textContent = title.textContent.split(' : ')[0];
    pair.appendChild(frame);
  }
  const milestones = typed('jalons');
  if (milestones) pair.appendChild(buildCarLoanMilestones(milestones.block));
  page.appendChild(pair);
  const tables = {};
  Object.entries(CAR_LOAN_TITLES).forEach(([key, title]) => {
    tables[key] = titled(title);
  });
  const documents = typed('liens');
  const left = charts.block.blocs[leftIndex];
  const debit = (left && left.note) || '';
  /* what the contract warns about, in its order: what kind of loan it is, then what it leaves out */
  const common = Object.values(CAR_LOAN_POINTS);
  const notices = points.filter((entry) => !common.includes(entry.titre));
  const [kind, uninsured] = notices.map((notice) => notice.texte);
  page.appendChild(
    buildLoanReferences(carLoanReferences({ tables, documents, debit, kind, uninsured }))
  );
  [reading, figures, charts, milestones, documents, ...Object.values(tables)].forEach((card) => {
    if (card) card.wrapper.remove();
  });
}
/**
 * « Ton crédit voiture »: what is left, what to put aside, and the curve down to the last payment.
 *
 * @param {Array<KpiItem>} figures - balance, monthly payment, payments made, interest paid
 * @param {AreaBlock} curve - the balance after each payment
 * @param {AnalysisPoint} final - its line says the date and the amount to put aside each month
 * @returns {HTMLElement}
 */
function buildCarLoanCard(figures, curve, final) {
  const [balance, payment, , interest] = figures;
  const [, date, monthly] = final.sous.match(/^(.*), soit (.*) à mettre de côté/) || [];
  const content = el('div', 'rk-contenu bk-ana-in');
  const side = el('div');
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, balance.valeur));
  side.appendChild(lead);
  side.appendChild(el('p', 'note', 'à rembourser, ' + balance.note));
  const cells = [
    {
      label: 'Prochain prélèvement',
      value: payment.valeur,
      note: payment.note.replace(/^prochain /, ''),
    },
    { label: 'Intérêts payés', value: interest.valeur, note: interest.note },
  ];
  if (monthly) {
    const note = 'pour la dernière échéance';
    cells.splice(1, 0, { label: 'À mettre de côté', value: monthly + ' par mois', note });
  }
  side.appendChild(buildBudgetFigureRow(cells));
  content.appendChild(side);
  const today = curve.reperes.length ? curve.reperes[0].i : 0;
  const month = (label) => label.replace(/^\d+(er)? /, '');
  content.appendChild(
    buildLoanCurve({
      balances: curve.series[0].valeurs,
      today,
      marks: curve.reperes.length ? [{ index: today, text: 'aujourd’hui', main: true }] : [],
      start: month(curve.categories[0]),
      end: month(curve.categories[curve.categories.length - 1]),
      color: curve.series[0].couleur,
      final: { value: final.valeur + ' d’un coup', text: date || '' },
    })
  );
  return rkCard({ className: 'bk-ana', title: 'Ton crédit voiture', content });
}
/**
 * « À prévoir »: a click says more about the date.
 *
 * @param {MilestonesBlock} block
 * @returns {HTMLElement}
 */
function buildCarLoanMilestones(block) {
  const list = el('ul', 'rk-liste rk-contenu pret-lignes');
  block.items.forEach((item) => {
    const wait = rkShortDate(item.date, 'rel');
    list.appendChild(
      rkListRow({
        ...loanPicture(item.marque, item.picto || 'agenda'),
        title: item.titre,
        subtitle: 'le ' + item.quand,
        trailing: el('span', null, wait),
        onOpen: () => {
          rkOpenSheetModal({
            title: item.titre,
            subtitle: 'le ' + item.quand + ', ' + wait,
            className: 'bk-fiche',
            fill: (area) => {
              area.appendChild(el('p', 'note', item.detail));
            },
          });
        },
      })
    );
  });
  return rkCard({ title: block.titre, content: list });
}
/**
 * The lines of the last card, in reading order; a missing block has no line.
 *
 * @param {{tables: Record<string, {block: TableBlock, wrapper: HTMLElement}|undefined>,
 *   documents?: {block: LinksBlock, wrapper: HTMLElement}, debit: string, kind: string,
 *   uninsured: string}} parts - the last three are sentences put above a sheet's rows
 * @returns {Array<{title: string, subtitle: string, fill: Function}>}
 */
function carLoanReferences({ tables, documents, debit, kind, uninsured }) {
  const { schedule, contract, insurance, change, contacts } = tables;
  /* the same nodes at each opening */
  const scheduleTable = schedule ? schedule.wrapper.querySelector('.carte') : null;
  if (scheduleTable) scheduleTable.classList.add('pret-restant');
  const files = documents ? documents.wrapper.querySelector('.rk-liste') : null;
  if (files) files.classList.add('pret-dossier');
  const references = [];
  const add = (card, reference) => {
    if (!card) return;
    const { title, subtitle, note, fill } = reference(card.block);
    const withNote = (area) => {
      if (note) area.appendChild(el('p', 'note', note));
      fill(area);
    };
    references.push({ title, subtitle, fill: withNote });
  };
  /* the company is in the row's name */
  const branded = (block) => loanTableRows(block).map((row) => ({ ...row, brand: row.name }));
  add(schedule, (block) => ({
    title: 'Échéancier',
    subtitle: block.lignes.length + ' prélèvements restants, et le prix pour solder',
    note: debit,
    fill: (area) => area.appendChild(scheduleTable),
  }));
  add(contract, (block) => ({
    title: block.titre,
    subtitle: 'Prêteur, taux, voiture, vendeur',
    note: kind,
    fill: (area) => fillLoanRows(area, loanTableRows(block), { plain: true }),
  }));
  add(insurance, (block) => ({
    title: block.titre,
    subtitle: carLoanCompanies(block),
    note: uninsured,
    fill: (area) => {
      const rows = branded(block).map((row, index) => {
        return { ...row, text: block.lignes[index][1] + '. ' + row.text };
      });
      fillLoanRows(area, rows);
    },
  }));
  add(change, (block) => ({
    title: 'Changer quelque chose',
    subtitle: 'Solder, reporter, rembourser une partie',
    fill: (area) => fillLoanRows(area, loanTableRows(block), { plain: true }),
  }));
  add(contacts, (block) => ({
    title: block.titre,
    subtitle: carLoanCompanies(block),
    fill: (area) => fillLoanRows(area, branded(block)),
  }));
  add(documents, (block) => ({
    title: 'Documents',
    subtitle: block.items.length + ' documents dans iCloud',
    fill: (area) => area.appendChild(files),
  }));
  return references;
}
/**
 * @param {TableBlock} block - rows named « Perte financière (Assureur) »
 * @returns {string} « Assureur, Autre assureur »
 */
function carLoanCompanies(block) {
  const names = block.lignes.map(([name]) => (name.match(/\((.+)\)/) || [])[1]);
  return [...new Set(names.filter(Boolean))].join(', ');
}
