/* Dossier santé: the card a person shows in a consultation, from the records of `kit/page/medical.py`; a line opens its record. */

const FILE_SUBTITLE = 'Dossier santé';

/** The file has no reference document of its own, and an appointment no map. */
function dossierReference() {}
function carRenderMap() {}

/** A record of a section; a medicine is changed in its own screen. */
const dossierLine = ({ id, titre, note, valeur }) =>
  rkListRow({
    title: titre,
    subtitle: note,
    trailing: valeur ? el('b', null, valeur) : null,
    onOpen: () => (id ? KIT.openRecord(id) : rkNavigateToTabId('traitement')),
  });

/** A section on one line: how much it holds, and its records one tap away. */
const dossierSection = (section) =>
  rkListRow({
    picture: section.icone,
    title: section.titre,
    subtitle: section.resume,
    trailing: el('b', null, String(section.lignes.length)),
    onOpen: () =>
      rkOpenSheetModal({
        title: section.titre,
        subtitle: FILE_SUBTITLE,
        fill: (sheet) => {
          const list = el('ul', 'rk-liste');
          list.append(...section.lignes.map(dossierLine));
          sheet.append(list);
        },
      }),
  });

BLOCK_RENDERERS.dossier = (block) => {
  const card = el('div', 'carte rk-pc rk-pc-dos');
  const list = el('ul', 'rk-liste');
  list.append(...block.sections.map(dossierSection));
  if (block.rdv) card.append(dossierAppointment(block));
  card.append(list);
  if (!block.rdv && block.sections.length) {
    const actions = el('div', 'kit-actions');
    actions.append(rkButton('Dossier complet', { onClick: () => openFullDossier(block) }));
    card.append(actions);
  }
  return card;
};
