const CAR_MS_PER_DAY = 864e5;
const CAR_MAP_ZOOM = 15;
const CAR_MAP_TILE_SIZE_PX = 256;
const CAR_MAP_TILES_LEFT = 2;
const CAR_MAP_TILES_ABOVE = 2;
const CAR_FUEL_ALERT_PERCENT = 15;
const CAR_DUE_SOON_DAYS = 60;
const CAR_UNDATED_SORT_DAYS = -1e6;
const CAR_UNAVAILABLE_TEXT =
  'La voiture ne répond pas pour l’instant : nouvel essai au retour sur la page.';
const CAR_MINUTES_PER_HOUR = 60;
const CAR_ISO_DATE_LENGTH = 10;
const CAR_NOON_HOUR = 12;
const CAR_DEGREES_PER_HALF_TURN = 180;
const CAR_DEGREES_PER_TURN = 360;
const CAR_CENTS_PER_EURO = 100;
const CAR_ONE_DECIMAL_FACTOR = 10;
const CAR_WITHOUT_BRIDGE = ['service', 'a_la_main'];
const CAR_REVISION_PATTERN = /^révision/i;
const CAR_DUE_PICTOS = {
  ct: 'vt-cle',
  revision: 'vt-cle',
  assurance: 'rk-bouclier',
  garantie: 'papiers',
};
const CAR_DUE_WORDS = [
  { pattern: /contrôle|révision|vidange|pneu|courroie|frein/i, picto: 'vt-cle' },
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /garantie|carte grise|vignette/i, picto: 'papiers' },
];
const CAR_DUE_ORGANISATIONS = { garantie: 'MMA' };
const CAR_COST_PICTOS = [
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /emprunt|crédit/i, picto: 'euro' },
  { pattern: /carburant/i, picto: 'rk-carburant' },
  { pattern: /borne|recharge/i, picto: 'rk-eclair' },
];
function carFormatDuration(iso) {
  const match = /^PT(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!match) return null;
  const [, hours, minutes] = match;
  if (!hours && !minutes) return null;
  return rkMinutes(+(hours || 0) * CAR_MINUTES_PER_HOUR + +(minutes || 0));
}
function carFormatTime(iso) {
  const match = /^PT(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!match) return '';
  const [, hours, minutes] = match;
  if (!hours && !minutes) return '';
  return ('0' + (hours || 0)).slice(-2) + ':' + ('0' + (minutes || 0)).slice(-2);
}
function carFormatDate(dateText) {
  const isoDate = carToIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate, 'date');
}
function carFormatReading(dateText) {
  const isoDate = carToIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate);
}
function carFormatNumber(value) {
  return value == null ? '—' : formatNumber(Math.round(value));
}
function carFormatOneDecimal(value) {
  const rounded = Math.round(value * CAR_ONE_DECIMAL_FACTOR) / CAR_ONE_DECIMAL_FACTOR;
  return String(rounded).replace('.', ',');
}
function carFormatEuros(amount) {
  return formatNumber(amount, Number(amount) % 1 ? 2 : 0) + ' €';
}
function carDoorsSummary(state) {
  const doors = state && state.portes;
  if (!doors || !doors.length) return null;
  return doors.indexOf('Locked') >= 0 || doors.indexOf('SuperLocked') >= 0
    ? 'Verrouillée'
    : 'Déverrouillée';
}
function carChargeSummary(state) {
  if (!state) return '';
  if (state.charge === 'InProgress')
    return (
      'En charge' +
      (carFormatDuration(state.charge_reste)
        ? ', encore ' + carFormatDuration(state.charge_reste)
        : '')
    );
  if (state.charge === 'Finished' && state.branchee) return 'Charge terminée';
  if (state.branchee) return 'Branchée';
  return 'Débranchée';
}
const CAR_STATE = {
  data: null,
  pending: null,
  subscribers: [],
};
function carNotify(data) {
  CAR_STATE.subscribers.forEach((listener) => {
    try {
      listener(data);
    } catch (error) {
      console.error(error);
    }
  });
}
function carLoadState() {
  if (CAR_STATE.pending) return CAR_STATE.pending;
  CAR_STATE.pending = fetch('/car', { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error('GET /car ' + response.status);
      return response.json();
    })
    .then((data) => {
      CAR_STATE.data = data;
      carNotify(data);
    })
    .catch(() => {
      if (!CAR_STATE.data) carNotify(null);
    })
    .then(() => {
      CAR_STATE.pending = null;
    });
  return CAR_STATE.pending;
}
function carSubscribe(listener) {
  CAR_STATE.subscribers.push(listener);
  if (CAR_STATE.data) listener(CAR_STATE.data);
  else carLoadState();
  if (CAR_STATE.subscribers.length === 1)
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) carLoadState();
    });
}
function hideEnclosingBlock(element, hide) {
  setTimeout(() => {
    const enclosingBlock = element.closest && element.closest('.bloc');
    if (enclosingBlock) enclosingBlock.style.display = hide ? 'none' : '';
  }, 0);
}
function carWithBrandLogo(row, text) {
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), text);
  return row;
}
function carCreateBlock(className, fill, { explains = false, guess }) {
  const card = el('div', 'carte ' + className);
  if (!SYNC_ENABLED) {
    if (explains)
      card.appendChild(
        rkEmptyState(
          'La voiture se lit depuis le serveur (adresse en :8765), sur le Mac ou sur l’iPhone ' +
            'par Tailscale.'
        )
      );
    else hideEnclosingBlock(card, true);
    return card;
  }
  const settle = rkHoldLoading(card, { key: 'voiture:' + className, guess });
  carSubscribe((data) => {
    settle(!!data);
    if (!data) {
      card.textContent = '';
      if (explains) card.appendChild(rkEmptyState(CAR_UNAVAILABLE_TEXT));
      else hideEnclosingBlock(card, true);
      return;
    }
    card.textContent = '';
    hideEnclosingBlock(card, false);
    fill(card, data);
  });
  return card;
}
function carToIsoDate(dateText) {
  return String(dateText || '').replace(/^(\d{4}-\d{2}-\d{2}) /, '$1T');
}
function carFormatWhen(dateText) {
  const shortDate = rkShortDate(carToIsoDate(dateText));
  return shortDate ? shortDate + ' · ' + rkShortDate(carToIsoDate(dateText), 'rel') : '';
}
function carFindCarButton(hasReading) {
  return rkButton('Comment la retrouver', {
    onClick: () => {
      rkOpenSheetModal({
        title: 'Retrouver la voiture',
        subtitle: 'Voiture',
        fill: (body) => {
          [
            'La voiture ne se suit que depuis le serveur : le compte Peugeot n’accepte qu’une ' +
              'connexion à la fois.',
            'Rallume le serveur, puis, deux minutes après, lance « mac/host.sh to-server » sur ' +
              'le Mac, dans le dossier home-server.',
            'Le Dashboard repasse alors sur le serveur, et la voiture revient avec lui.' +
              (hasReading ? ' D’ici là, la page montre le dernier relevé gardé.' : ''),
          ].forEach((text) => {
            body.appendChild(el('p', null, text));
          });
        },
      });
    },
  });
}
function carOnMacRow(data, hasReading) {
  const hosting = data.hebergement || {};
  return rkListRow({
    picture: 'sy-serveur',
    title: 'La voiture se suit depuis le serveur',
    subtitle: [
      hosting.depuis
        ? 'Le Dashboard tourne sur le Mac depuis le ' +
          rkShortDate(String(hosting.depuis).slice(0, CAR_ISO_DATE_LENGTH))
        : 'Le Dashboard tourne sur le Mac',
      hosting.serveur_eteint
        ? 'serveur éteint le ' +
          rkShortDate(String(hosting.serveur_eteint).slice(0, CAR_ISO_DATE_LENGTH))
        : '',
    ]
      .filter(Boolean)
      .join(', '),
    trailing: carFindCarButton(hasReading),
  });
}
function carCredentialsLabels(data, hasReading) {
  const labels = {
    a_connecter: {
      picto: 'vt-cadenas',
      title: 'Voiture pas encore connectée',
      subtitle:
        'Connecte ton compte MyPeugeot : e-mail, mot de passe, code reçu par SMS, code PIN de ' +
        'l’appli.',
    },
    expiree: {
      picto: 'vt-cadenas',
      title: 'Connexion à refaire',
      subtitle:
        'Peugeot a refusé la connexion enregistrée' +
        (hasReading ? ' ; les chiffres datent du dernier relevé' : ''),
    },
  }[data.connexion];
  return (
    labels || {
      picto: 'vt-cadenas',
      title: 'Commandes à activer',
      subtitle: 'Il manque le code reçu par SMS et le code PIN de l’appli.',
    }
  );
}
function carCredentialsRow(data, hasReading) {
  const isLocal = /^(localhost|127\.0\.0\.1)$/.test(location.hostname);
  const labels = carCredentialsLabels(data, hasReading);
  const actionEl = isLocal
    ? rkButton('Ouvrir la connexion', {
        primary: true,
        href: RK_RECONNECTIONS.voiture.steps[1].link.url,
        target: '_blank',
      })
    : rkReconnectButton({ key: 'voiture' });
  return rkListRow({
    picture: labels.picto,
    title: labels.title,
    subtitle: labels.subtitle,
    trailing: actionEl,
    tone: 'alerte',
  });
}
function carConnectionBadge(data) {
  if (data.connexion === 'ok' && data.commandes) return null;
  if (CAR_WITHOUT_BRIDGE.includes(data.connexion)) return null;
  const hasReading = !!(data.etat && data.etat.releve);
  let row;
  if (data.connexion === 'sur_le_mac') row = carOnMacRow(data, hasReading);
  else if (data.connexion === 'pont_arrete')
    row = rkListRow({
      picture: 'vt-signal',
      title: 'Liaison avec la voiture coupée',
      subtitle:
        'Elle se rétablit seule en quelques minutes' +
        (hasReading ? ' ; les chiffres datent du dernier relevé' : ''),
    });
  else row = carCredentialsRow(data, hasReading);
  const list = el('ul', 'rk-liste vt-liaison');
  list.appendChild(row);
  return list;
}
function carMapLink(position) {
  return 'https://maps.apple.com/?q=' + position.lat + ',' + position.lon;
}
function carBuildMapTiles(tileX, tileY) {
  const firstTileX = Math.floor(tileX);
  const firstTileY = Math.floor(tileY);
  const tiles = el('div', 'vt-carte-t');
  for (let dy = -CAR_MAP_TILES_ABOVE; dy <= CAR_MAP_TILES_ABOVE; dy++)
    for (let dx = -CAR_MAP_TILES_LEFT; dx <= CAR_MAP_TILES_LEFT; dx++) {
      const image = el('img');
      image.alt = '';
      image.loading = 'lazy';
      image.src =
        'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/' +
        'World_Light_Gray_Base/MapServer/tile/' +
        CAR_MAP_ZOOM +
        '/' +
        (firstTileY + dy) +
        '/' +
        (firstTileX + dx);
      image.style.left = (dx + CAR_MAP_TILES_LEFT) * CAR_MAP_TILE_SIZE_PX + 'px';
      image.style.top = (dy + CAR_MAP_TILES_ABOVE) * CAR_MAP_TILE_SIZE_PX + 'px';
      tiles.appendChild(image);
    }
  tiles.style.transform =
    'translate(calc(-' +
    ((tileX - firstTileX + CAR_MAP_TILES_LEFT) * CAR_MAP_TILE_SIZE_PX).toFixed(1) +
    'px + 0px),calc(-' +
    ((tileY - firstTileY + CAR_MAP_TILES_ABOVE) * CAR_MAP_TILE_SIZE_PX).toFixed(1) +
    'px + 0px))';
  return tiles;
}
function carRenderMap(position, options) {
  options = options || {};
  const tileCount = Math.pow(2, CAR_MAP_ZOOM);
  const latRad = (position.lat * Math.PI) / CAR_DEGREES_PER_HALF_TURN;
  const tileX = ((position.lon + CAR_DEGREES_PER_HALF_TURN) / CAR_DEGREES_PER_TURN) * tileCount;
  const tileY = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * tileCount;
  const link = el('a', 'vt-carte' + (options.point ? ' point' : ''));
  link.href = options.lien || carMapLink(position);
  link.target = '_blank';
  link.rel = 'noopener';
  link.setAttribute('aria-label', options.aide || 'Voir la position sur la carte');
  link.appendChild(carBuildMapTiles(tileX, tileY));
  const marker = el('i', 'vt-repere');
  if (!options.point) marker.appendChild(createIcon('voiture'));
  link.appendChild(marker);
  if (!options.point) link.appendChild(el('span', 'vt-carte-l', 'Voir sur la carte'));
  return link;
}
function carBuildAutonomy(state) {
  if (state.autonomie_elec == null && state.autonomie_carburant == null) return null;
  const autonomy = el('div', 'vt-auto');
  autonomy.appendChild(
    el(
      'b',
      null,
      carFormatNumber((state.autonomie_elec || 0) + (state.autonomie_carburant || 0)) + ' km'
    )
  );
  autonomy.appendChild(el('span', null, 'd’autonomie'));
  return autonomy;
}
function carBuildStateBadges(data, state, connected) {
  const states = el('div', 'vt-etats');
  if (!connected) return states;
  const isCharging = state.charge === 'InProgress';
  const doors = carDoorsSummary(state);
  if (isCharging || state.branchee)
    states.appendChild(rkStatusBadge(carChargeSummary(state), isCharging ? 'vert' : null));
  if (doors) states.appendChild(rkStatusBadge(doors, doors === 'Verrouillée' ? 'vert' : 'ambre'));
  if (state.clim === 'Enabled')
    states.appendChild(rkStatusBadge('Climatisation en marche', 'bleu'));
  if ((data.alertes || []).some((alert) => alert.active !== false))
    states.appendChild(rkStatusBadge('Alerte du véhicule', 'rouge'));
  return states;
}
function carAppendReadingAge(states, state, connected) {
  if (!state.releve) return;
  const age = Date.now() - new Date(carToIsoDate(state.releve)).getTime();
  if (!connected || age > CAR_MS_PER_DAY)
    states.appendChild(rkStatusBadge('Relevé le ' + carFormatWhen(state.releve)));
}
function carSendDue(body, statusEl, close) {
  rkPostJson({
    url: '/car/logbook',
    body,
    statusEl,
    onSuccess: () => {
      close();
      carLoadState();
    },
  });
}
function carBuildRecordFooter() {
  const actions = document.createDocumentFragment();
  if (RK_OWNER.reglages)
    actions.appendChild(
      rkButton('Modifier la fiche', { onClick: () => location.assign(RK_OWNER.reglages) })
    );
  return actions;
}
function carBuildDeadlineFooter(due, { input, note, close }) {
  const actions = document.createDocumentFragment();
  if (due.ajoutee)
    actions.appendChild(
      rkButton('Retirer', {
        confirm: true,
        onClick: () => {
          carSendDue({ oublier: due.id }, note, close);
        },
      })
    );
  actions.appendChild(
    rkButton(due.a_verifier ? 'Confirmer' : 'Enregistrer', {
      primary: true,
      onClick: () => {
        if (input.value) carSendDue({ echeance: { id: due.id, date: input.value } }, note, close);
      },
    })
  );
  return actions;
}
function openCarDeadlineModal(due) {
  const input = el('input');
  const note = el('p', 'note');
  input.type = 'date';
  input.value = due.date || '';
  rkOpenSheetModal({
    title: due.titre,
    subtitle: 'Échéance',
    footer: (close) =>
      due.fiche ? carBuildRecordFooter() : carBuildDeadlineFooter(due, { input, note, close }),
    fill: (body) => {
      if (due.note) body.appendChild(el('p', null, due.note));
      if (due.fiche) {
        rkSheetRows(body, [
          { label: 'Date', value: due.date ? rkShortDate(due.date, 'date+rel') : '' },
          { label: 'Kilométrage', value: due.a_km ? carFormatNumber(due.a_km) + ' km' : '' },
        ]);
        return;
      }
      const form = el('div', 'vt-form');
      const labelEl = el('label');
      labelEl.appendChild(el('span', null, 'Date'));
      labelEl.appendChild(input);
      form.appendChild(labelEl);
      form.appendChild(note);
      body.appendChild(form);
    },
  });
}
function carBuildServiceFooter(service, note, close) {
  const actions = document.createDocumentFragment();
  const removeBtn = rkButton('Retirer du carnet', {
    confirm: true,
    onClick: () => {
      rkPostJson({
        url: '/car/logbook',
        body: { retirer: service.uid },
        statusEl: note,
        onSuccess: () => {
          close();
          carLoadState();
        },
      });
    },
  });
  actions.appendChild(removeBtn);
  if (service.a_verifier)
    actions.appendChild(
      rkButton('Confirmer', {
        primary: true,
        onClick: () => {
          rkPostJson({
            url: '/car/logbook',
            body: { confirmer: service.uid },
            statusEl: note,
            onSuccess: () => {
              close();
              carLoadState();
            },
          });
        },
      })
    );
  return actions;
}
function openCarServiceModal(service) {
  const note = el('p', 'note');
  rkOpenSheetModal({
    title: service.objet,
    subtitle: 'Carnet d’entretien',
    footer: (close) =>
      service.fiche ? carBuildRecordFooter() : carBuildServiceFooter(service, note, close),
    fill: (body) => {
      rkSheetRows(body, [
        { label: 'Date', value: service.date ? rkShortDate(service.date, 'date+rel') : '' },
        { label: 'Garage', value: service.garage },
        {
          label: 'Kilométrage',
          value: service.km != null ? carFormatNumber(service.km) + ' km' : '',
        },
        { label: 'Montant', value: service.montant != null ? carFormatEuros(service.montant) : '' },
        { label: 'Note', value: service.note },
      ]);
      body.appendChild(note);
    },
  });
}
function carStatusDot(row, tone) {
  if (!tone) return row;
  row.dataset.ton = tone;
  return rkStatusDot(row);
}
function carDaysUntil(iso) {
  const now = new Date();
  return Math.round(
    (new Date(String(iso).slice(0, CAR_ISO_DATE_LENGTH) + 'T12:00:00') -
      new Date(now.getFullYear(), now.getMonth(), now.getDate(), CAR_NOON_HOUR)) /
      CAR_MS_PER_DAY
  );
}
function carRevisionDue(revision, daysLeft) {
  let nextDate = null;
  if (daysLeft != null) {
    nextDate = new Date();
    nextDate.setDate(nextDate.getDate() + daysLeft);
    nextDate =
      nextDate.getFullYear() +
      '-' +
      ('0' + (nextDate.getMonth() + 1)).slice(-2) +
      '-' +
      ('0' + nextDate.getDate()).slice(-2);
  }
  return {
    titre: 'Révision',
    date: nextDate,
    km: revision.mileageBeforeMaintenance,
    pic: 'vt-cle',
  };
}
function carDueTone(due) {
  if (due.km != null && due.km < 0) return 'mauvais';
  if (due._j == null) return due.km != null ? null : 'alerte';
  if (due._j < 0) return 'mauvais';
  return due._j <= CAR_DUE_SOON_DAYS ? 'alerte' : null;
}
function carDuePicto(due) {
  const told = CAR_DUE_WORDS.find(({ pattern }) => pattern.test(due.titre));
  return due.pic || CAR_DUE_PICTOS[due.id] || (told ? told.picto : 'rk-horloge');
}
function carDueDistance(due) {
  if (due.km >= 0 && due.km != null) return 'dans\u00a0' + carFormatNumber(due.km) + '\u00a0km';
  return due.a_km ? 'à\u00a0' + carFormatNumber(due.a_km) + '\u00a0km' : '';
}
function carLogbookDues(data) {
  const logbook = data.carnet || {};
  const mileage = (data.etat || {}).km ?? (logbook.vehicule || {}).km;
  return (logbook.echeances || []).map((due) =>
    due.a_km && mileage != null ? { ...due, km: due.a_km - mileage } : due
  );
}
function carBuildDueRow(due) {
  const distance = carDueDistance(due);
  const date = due.date ? rkShortDate(due.date) : '';
  const late = due._j < 0 || due.km < 0 ? 'Dépassée' : '';
  const row = rkListRow({
    picture: carDuePicto(due),
    title: due.titre,
    subtitle: [date, distance].filter(Boolean).join(', ou\u00a0') || 'Date à renseigner',
    trailing: rkStatusBadge(
      due.a_verifier ? 'À vérifier' : late || (due.date ? rkShortDate(due.date, 'rel') : '')
    ),
    onOpen: due.id
      ? () => {
          openCarDeadlineModal(due);
        }
      : null,
  });
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), CAR_DUE_ORGANISATIONS[due.id] || due.titre);
  return carStatusDot(row, carDueTone(due));
}
function carMergeRevision(dues, announced) {
  const index = dues.findIndex((due) => CAR_REVISION_PATTERN.test(due.titre));
  if (index < 0) {
    dues.push(announced);
    return;
  }
  const dates = [dues[index].date, announced.date].filter(Boolean).sort();
  dues[index] = { ...dues[index], date: dates[0] || null, km: announced.km, pic: announced.pic };
}
function carSortedDues(data) {
  const revision = data.revision || {};
  const daysLeft =
    revision.daysBeforeMaintenance != null
      ? revision.daysBeforeMaintenance
      : revision.daysBeforeMaintenace;
  const dues = carLogbookDues(data);
  if (daysLeft != null || revision.mileageBeforeMaintenance != null)
    carMergeRevision(dues, carRevisionDue(revision, daysLeft));
  const rank = (due) => (due._j == null ? CAR_UNDATED_SORT_DAYS : due._j);
  return dues
    .map((due) => Object.assign({}, due, { _j: due.date ? carDaysUntil(due.date) : null }))
    .sort((first, second) => rank(first) - rank(second));
}
function carBuildServiceRow(service) {
  return carWithBrandLogo(
    rkListRow({
      picture: 'vt-cle',
      title: service.objet,
      subtitle: [
        service.date ? rkShortDate(service.date) : '',
        service.garage,
        service.a_verifier ? 'à\u00a0vérifier' : '',
      ]
        .filter(Boolean)
        .join(' · '),
      trailing:
        service.montant != null ? el('b', 'vt-montant', carFormatEuros(service.montant)) : null,
      onOpen: () => {
        openCarServiceModal(service);
      },
    }),
    service.garage
  );
}
function carWithEnergyColor(row, tone) {
  row.dataset.obj = tone;
  return row;
}
function carBuildTripRow(trip) {
  return carWithEnergyColor(
    rkListRow({
      picture: 'volant',
      title: carFormatNumber(trip.distance) + ' km',
      subtitle: [
        rkShortDate(carToIsoDate(trip.start_at)),
        trip.duration ? rkMinutes(trip.duration) : '',
      ]
        .filter(Boolean)
        .join(' · '),
      trailing: trip.consumption_fuel_km
        ? el('b', 'vt-montant', carFormatOneDecimal(trip.consumption_fuel_km) + ' l/100')
        : rkStatusBadge('Électrique', 'vert'),
    }),
    trip.consumption_fuel_km ? 'feu' : 'vert'
  );
}
function carBuildChargeRow(charge) {
  return carWithEnergyColor(
    rkListRow({
      picture: 'rk-eclair',
      title:
        carFormatNumber(charge.start_level) + ' % → ' + carFormatNumber(charge.end_level) + ' %',
      subtitle: [
        rkShortDate(carToIsoDate(charge.start_at)),
        charge.kw ? carFormatOneDecimal(charge.kw) + ' kWh' : '',
      ]
        .filter(Boolean)
        .join(' · '),
      trailing: charge.price
        ? el(
            'b',
            'vt-montant',
            carFormatEuros(Math.round(charge.price * CAR_CENTS_PER_EURO) / CAR_CENTS_PER_EURO)
          )
        : null,
    }),
    'vert'
  );
}
function carGroupDocuments(docs) {
  const groups = {};
  const order = [];
  docs.forEach((doc) => {
    const docName = doc.nom.replace(/^\d{4}-\d{2}-\d{2}\s+/, '');
    const parts = docName.split(' - ');
    const issuer = parts.length > 1 ? parts[0] : 'Autres';
    const brandKey = rkResolveBrand(issuer) || issuer;
    let group = groups[brandKey];
    if (!group) {
      group = groups[brandKey] = { name: issuer, docs: [] };
      order.push(group);
    }
    if (issuer.length < group.name.length) group.name = issuer;
    group.docs.push({
      url: doc.url,
      label: (parts.slice(1).join(' - ') || docName)
        .replace(/\s+(assurance\s+)?auto\b.*$/i, '')
        .split(RK_OWNER.voiture.modele || null)[0]
        .trim(),
    });
  });
  return order;
}
function carDocumentEntries(docs) {
  return carGroupDocuments(docs).flatMap((group) =>
    group.docs.map((doc) => ({ url: doc.url, label: doc.label, issuer: group.name }))
  );
}
function carBuildDocumentRow(doc) {
  const row = rkListRow({
    picture: 'papiers',
    title: doc.label,
    subtitle: doc.issuer,
    onOpen: () => window.open(doc.url, '_blank', 'noopener'),
  });
  return carWithBrandLogo(row, doc.issuer);
}
function carBuildCostRow(cost) {
  const known = CAR_COST_PICTOS.find(({ pattern }) => pattern.test(cost.libelle));
  const row = rkListRow({
    picture: known ? known.picto : 'euro',
    title: cost.libelle,
    subtitle: cost.organisme === cost.libelle ? '' : cost.organisme,
    trailing: el('b', 'vt-montant', carFormatEuros(cost.montant)),
  });
  return carWithBrandLogo(row, cost.organisme);
}
