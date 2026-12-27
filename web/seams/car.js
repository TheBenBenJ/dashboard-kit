/* Voiture: the cards of the program, from the records of `kit/page/car.py`; a line opens its record. */

/** What is due, a cost or a service: each one is changed in the record it comes from. */
const openCarDeadlineModal = ({ id }) => KIT.openRecord(id);
const openCarServiceModal = ({ id }) => KIT.openRecord(id);
const openCarAddServiceModal = () => KIT.writeRecord('car', 'service');
const openCarAddDueModal = () => KIT.writeRecord('car', 'due');
const openCarFactsModal = ({ id }) => (id ? KIT.openRecord(id) : KIT.writeRecord('car', 'car'));

const carCostOpener = (cost) => () => KIT.openRecord(cost.id);

/** A service that no longer answers says it in « Services ». */
const carConnectionBadge = () => null;

/** « dans 3 200 km » is worked out by the server, or « à 90 000 km » when nobody knows where the car is at. */
function carBuildDueRow(due) {
  const day = due.date ? rkShortDate(due.date) : '';
  const isLate = due._j != null && due._j < 0;
  const row = rkListRow({
    picture: carDuePicto(due),
    title: due.titre,
    subtitle: [day, due.distance].filter(Boolean).join(', ou\u00a0') || 'Date à renseigner',
    trailing: rkStatusBadge(isLate ? 'Dépassée' : due.date ? rkShortDate(due.date, 'rel') : ''),
    onOpen: () => openCarDeadlineModal(due),
  });
  return carWithBrandLogo(row, due.organisme || due.titre);
}

BLOCK_RENDERERS.voiture = (block) => {
  const page = el('div', 'vt-page pat');
  page.append(...block.voitures.map((car) => carBuildHero(car, { name: car.nom })));
  const cards = [
    carBuildDuesCard({ carnet: { echeances: block.echeances }, saisie: true }),
    carBuildCostsCard(block.couts),
    carBuildLogbookCard(block.entretiens),
  ];
  page.append(carBuildCardRow(cards));
  return page;
};
