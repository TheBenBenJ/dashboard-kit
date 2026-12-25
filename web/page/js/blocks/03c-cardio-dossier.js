function dossierSheetBody(sheet, dossier) {
  const reference = dossier.reference && safeUrl(dossier.reference.lien);
  if (reference) sheet.appendChild(dossierReference(dossier.reference, reference));
  if (dossier.rdv && (dossier.rdv.points || []).length) {
    sheet.appendChild(el('h3', null, 'À aborder'));
    const list = el('ul');
    dossier.rdv.points.forEach((point) => {
      list.appendChild(el('li', null, point.texte || point));
    });
    sheet.appendChild(list);
  }
  (dossier.sections || []).forEach((section) => {
    sheet.appendChild(el('h3', null, section.titre));
    const list = el('ul');
    (section.points || []).forEach((point) => {
      list.appendChild(el('li', null, point));
    });
    sheet.appendChild(list);
  });
  if ((dossier.documents || []).length) {
    sheet.appendChild(el('h3', null, 'Documents'));
    const documents = el('div', 'rk-docs');
    dossier.documents.forEach((file) => {
      const link = el('a');
      const icon = el('i');
      icon.appendChild(createIcon('fichier'));
      link.appendChild(icon);
      link.appendChild(document.createTextNode(file.nom));
      link.href = file.lien;
      link.target = '_blank';
      link.rel = 'noopener';
      documents.appendChild(link);
    });
    sheet.appendChild(documents);
  }
}
function openFullDossier(dossier) {
  rkOpenSheetModal({
    title: dossier.titre,
    subtitle: dossier.rdv ? dossier.rdv.quand : '',
    fill: (sheet) => {
      dossierSheetBody(sheet, dossier);
    },
  });
}
function dossierChip(point) {
  const chip = el('button');
  const icon = el('i');
  chip.type = 'button';
  icon.appendChild(createIcon(point.icone || 'checks'));
  chip.appendChild(icon);
  chip.appendChild(document.createTextNode(point.court || point));
  chip.onclick = () => {
    rkOpenSheetModal({
      title: point.court || 'À aborder',
      subtitle: 'À aborder',
      fill: (sheet) => {
        sheet.appendChild(el('p', null, point.texte || point));
      },
    });
  };
  return chip;
}
function dossierPlace(rdv) {
  const place = el('span', 'ds-lieu');
  const piece = (iconName, text) => {
    const item = el('span');
    item.appendChild(createIcon(iconName));
    item.appendChild(document.createTextNode(text));
    place.appendChild(item);
  };
  if (rdv.heure)
    piece(
      'agenda',
      rkShortDate(rdv.heure, 'heure') + (rdv.dans >= 0 ? ' · ' + rkShortDate(rdv.date, 'rel') : '')
    );
  if (rdv.role) piece('rk-stetho', rdv.role);
  if (rdv.telephone) piece('rk-tel', 'par téléphone');
  if (rdv.lieu) piece('rk-epingle', rdv.lieu);
  if (rdv.trajet_min) piece('voiture', rdv.trajet_min + ' min en voiture');
  return place;
}
function dossierAppointment(dossier) {
  const row = el('div', 'ds-rdv');
  row.appendChild(rkDateLeaf(dossier.rdv.date));
  const textBox = el('div', 'ds-tx');
  const name = el('div', 'ds-nom');
  const button = rkButton('Dossier complet', {
    primary: true,
    onClick: () => {
      openFullDossier(dossier);
    },
  });
  name.appendChild(
    el('b', null, dossier.rdv.nom || dossier.rdv.titre.replace(/^rendez-vous chez /i, ''))
  );
  name.appendChild(button);
  textBox.appendChild(name);
  textBox.appendChild(dossierPlace(dossier.rdv));
  if ((dossier.rdv.points || []).length) {
    textBox.appendChild(el('small', 'ds-lib', 'À aborder'));
    const points = el('div', 'ds-pts rk-docs');
    dossier.rdv.points.forEach((point) => {
      points.appendChild(dossierChip(point));
    });
    textBox.appendChild(points);
  }
  row.appendChild(textBox);
  if (dossier.rdv.lat != null)
    row.appendChild(
      carRenderMap(
        { lat: dossier.rdv.lat, lon: dossier.rdv.lon },
        { point: true, lien: safeUrl(dossier.rdv.itineraire), aide: 'Voir le trajet sur la carte' }
      )
    );
  return row;
}
