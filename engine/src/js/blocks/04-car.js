/*
 * Car block: the car read through voiture-pont.py (psa_car_controller), behind GET and POST
 * /car on the local server. None of it is in the published page.
 * Exports: the render*Block functions listed in 00-registry.js, plus carFormatDate and
 * carFormatReading (used by 06-notes.js) and hideEnclosingBlock (07, 08, 10, 12). Depends on
 * core/02-components.js and core/05-viz.js.
 */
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
const CAR_ISO_DATE_LENGTH = 10; // "YYYY-MM-DD" at the start of a bridge date-time
const CAR_NOON_HOUR = 12; // day counts run from noon, so that a DST change never shifts them
const CAR_DEGREES_PER_HALF_TURN = 180;
const CAR_DEGREES_PER_TURN = 360;
const CAR_CENTS_PER_EURO = 100;
const CAR_ONE_DECIMAL_FACTOR = 10; // round(x * 10) / 10 keeps one decimal
const CAR_WITHOUT_BRIDGE = ['service', 'a_la_main'];
const CAR_REVISION_PATTERN = /^révision/i;
const CAR_DUE_PICTOS = {
  ct: 'vt-cle',
  revision: 'vt-cle',
  assurance: 'rk-bouclier',
  garantie: 'papiers',
};
/** What the title of a due date says, for the ones typed on the page. */
const CAR_DUE_WORDS = [
  { pattern: /contrôle|révision|vidange|pneu|courroie|frein/i, picto: 'vt-cle' },
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /garantie|carte grise|vignette/i, picto: 'papiers' },
];
const CAR_DUE_WARRANTY = 'garantie'; // id of the due date of the extended warranty
const CAR_COST_PICTOS = [
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /emprunt|crédit/i, picto: 'euro' },
  { pattern: /carburant/i, picto: 'rk-carburant' },
  { pattern: /borne|recharge/i, picto: 'rk-eclair' },
];

/**
 * Formats an ISO 8601 duration (`PT1H30M`) as "1 h 30" or "45 min", for the charge time left.
 * @param {string} iso - the duration sent by the bridge
 * @returns {string|null} null when the duration is empty or unreadable
 */
function carFormatDuration(iso) {
  const match = /^PT(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!match) return null;
  const [, hours, minutes] = match;
  if (!hours && !minutes) return null;
  return rkMinutes(+(hours || 0) * CAR_MINUTES_PER_HOUR + +(minutes || 0));
}
/**
 * Formats an ISO 8601 duration as "HH:MM" to prefill the delayed-charge time field.
 * @param {string} iso - the duration sent by the bridge
 * @returns {string} an empty string when the duration is empty or unreadable
 */
function carFormatTime(iso) {
  const match = /^PT(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!match) return '';
  const [, hours, minutes] = match;
  if (!hours && !minutes) return '';
  return ('0' + (hours || 0)).slice(-2) + ':' + ('0' + (minutes || 0)).slice(-2);
}
/**
 * Formats a bridge date in the Dates charter's form, « jeu. 12 nov. » (the year only outside the
 * current one); also used by the notes block.
 * @param {string} dateText - a date or "YYYY-MM-DD HH:MM:SS" date-time
 * @returns {string} an empty string when the date is unreadable
 */
function carFormatDate(dateText) {
  const isoDate = carToIsoDate(dateText);
  return Number.isNaN(new Date(isoDate).getTime()) ? '' : rkShortDate(isoDate, 'date');
}
/**
 * Formats a reading time in the Dates charter's form, « jeu. 12 nov., 18 h 40 »; also used by the
 * notes block.
 * @param {string} dateText - "YYYY-MM-DD HH:MM:SS" as written by the bridge
 * @returns {string} an empty string when the date is unreadable
 */
function carFormatReading(dateText) {
  const isoDate = carToIsoDate(dateText);
  return Number.isNaN(new Date(isoDate).getTime()) ? '' : rkShortDate(isoDate);
}
/**
 * Formats a rounded number with French thousands separators.
 * @param {number|null} value
 * @returns {string} a dash when there is no value
 */
function carFormatNumber(value) {
  return value == null ? '—' : formatNumber(Math.round(value));
}
/**
 * Rounds a value to one decimal with a French decimal comma, the precision of the bridge's
 * consumption and energy figures.
 * @param {number} value
 * @returns {string} e.g. "4,7"
 */
function carFormatOneDecimal(value) {
  const rounded = Math.round(value * CAR_ONE_DECIMAL_FACTOR) / CAR_ONE_DECIMAL_FACTOR;
  return String(rounded).replace('.', ',');
}
/**
 * Formats an amount in euros, with cents only when there are some.
 * @param {number|string} amount
 * @returns {string}
 */
function carFormatEuros(amount) {
  return formatNumber(amount, Number(amount) % 1 ? 2 : 0) + ' €';
}
/**
 * Says whether the doors are locked, from the car reading.
 * @param {object} state - the car reading (`etat` of GET /car)
 * @returns {string|null} null when the doors state is unknown
 */
function carDoorsSummary(state) {
  const doors = state && state.portes;
  if (!doors || !doors.length) return null;
  return doors.indexOf('Locked') >= 0 || doors.indexOf('SuperLocked') >= 0
    ? 'Verrouillée'
    : 'Déverrouillée';
}
/**
 * Sums up the charging state of the car in a few words.
 * @param {object} state - the car reading (`etat` of GET /car)
 * @returns {string}
 */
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
/* One GET /car fetch shared by all blocks; each block redraws on each reading. */
const CAR_STATE = {
  data: null,
  pending: null,
  subscribers: [],
};
/**
 * Hands a reading to every subscribed block; null says the car could not be read.
 * @param {object|null} data - GET /car, or null
 */
function carNotify(data) {
  CAR_STATE.subscribers.forEach((listener) => {
    try {
      listener(data);
    } catch (error) {
      console.error(error);
    }
  });
}
/**
 * Fetches GET /car once at a time and hands the result to every subscribed block. A failed reading
 * keeps the last good one on screen, or says the car does not answer when there is none (the blocks
 * used to stay blank).
 * @returns {Promise<void>} the shared request in flight
 */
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
/**
 * Registers a block to redraw on each car reading. The shared fetch starts at the first subscriber
 * and refetches when the page becomes visible again.
 * @param {(data: object) => void} listener - redraws the block from the car state
 * @returns {void}
 */
function carSubscribe(listener) {
  CAR_STATE.subscribers.push(listener);
  if (CAR_STATE.data) listener(CAR_STATE.data);
  else carLoadState();
  if (CAR_STATE.subscribers.length === 1)
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) carLoadState();
    });
}
/**
 * Hides the enclosing block when there is nothing to show. Runs after a timeout so that the block
 * is already in the page.
 * @param {HTMLElement} element - an element inside the block
 * @param {boolean} hide - true to hide the block
 * @returns {void}
 */
function hideEnclosingBlock(element, hide) {
  setTimeout(() => {
    const enclosingBlock = element.closest && element.closest('.bloc');
    if (enclosingBlock) enclosingBlock.style.display = hide ? 'none' : '';
  }, 0);
}
/**
 * Row naming a company: its logo replaces the pictogram.
 * @param {HTMLElement} row - a row built by rkListRow
 * @param {string} text - the company name the logo is looked up with
 * @returns {HTMLElement} the same row
 */
function carWithBrandLogo(row, text) {
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), text);
  return row;
}
/**
 * Builds a car block shell. Outside the server it shows the explanation (first block) or
 * disappears; on the server it is filled by `fill` on each reading.
 * @param {string} className - extra class of the card
 * @param {(card: HTMLElement, data: object) => void} fill
 * @param {{ explains?: boolean, guess: Array<LoadingSection> }} options - `explains`: whether this
 *   block says why the car is missing; `guess`: its layout before the first visit (rkHoldLoading)
 * @returns {HTMLElement}
 */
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
/**
 * Turns a bridge date ("2026-11-12 18:40:12+00:00") into an ISO date readable by rkShortDate.
 * @param {string} dateText
 * @returns {string}
 */
function carToIsoDate(dateText) {
  return String(dateText || '').replace(/^(\d{4}-\d{2}-\d{2}) /, '$1T');
}
/**
 * Writes a reading as its date, its time, then how long ago (charter "Dates").
 * @param {string} dateText - a bridge date
 * @returns {string} an empty string when the date is unreadable
 */
function carFormatWhen(dateText) {
  const shortDate = rkShortDate(carToIsoDate(dateText));
  return shortDate ? shortDate + ' · ' + rkShortDate(carToIsoDate(dateText), 'rel') : '';
}
/**
 * Explains in a sheet why the car is followed from the server only.
 * @param {boolean} hasReading - whether a kept reading is still shown
 * @returns {HTMLElement} the "Comment la retrouver" button
 */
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
/**
 * Row shown while the Dashboard runs on the Mac: the Peugeot account accepts one connection at a
 * time, so only the server tracks the car.
 * @param {object} data - GET /car
 * @param {boolean} hasReading - whether a kept reading is still shown
 * @returns {HTMLElement}
 */
function carOnMacRow(data, hasReading) {
  const hosting = data.hebergement || {};
  /* An action: a neutral button, never a coloured link. */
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
/**
 * Picks the pictogram, title and subtitle of the row asking to connect the Peugeot account.
 * @param {object} data - GET /car
 * @param {boolean} hasReading - whether a kept reading is still shown
 * @returns {{ picto: string, title: string, subtitle: string }}
 */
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
/**
 * Row asking to (re)connect the Peugeot account; the action only exists on the Mac itself.
 * @param {object} data - GET /car
 * @param {boolean} hasReading - whether a kept reading is still shown
 * @returns {HTMLElement}
 */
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
/**
 * Car connection, on a picto row (rkListRow), never in a callout box; nothing when the bridge
 * responds, nor for a car that has none: a service around reads it, or the person writes what they
 * want to follow. On the Mac (GET /car: "sur_le_mac") the bridge is not running; on the server a
 * stopped bridge restarts by itself. The amber dot shows on the picto only when an action is needed
 * (rule 3).
 * @param {object} data - GET /car
 * @returns {HTMLElement|null} null when everything works
 */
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
/**
 * Apple Maps link of the last known position.
 * @param {{ lat: number, lon: number }} position
 * @returns {string}
 */
function carMapLink(position) {
  return 'https://maps.apple.com/?q=' + position.lat + ',' + position.lon;
}
/**
 * Builds the 5 x 5 Esri tile images around a point, with the transform that centres the point.
 * @param {number} tileX - fractional tile column of the point
 * @param {number} tileY - fractional tile row of the point
 * @returns {HTMLElement}
 */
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
/**
 * Draws the grey map of a position from Esri tiles (the 5 x 5 tiles around the point), as behind
 * the Forme routes.
 * @param {{ lat: number, lon: number }} position - position from the car state
 * @param {{ point?: boolean, lien?: string, aide?: string }} [options]
 * @returns {HTMLElement}
 */
function carRenderMap(position, options) {
  options = options || {};
  const tileCount = 2 ** CAR_MAP_ZOOM;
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
/**
 * Builds the "autonomie" figure (electric plus fuel range).
 * @param {object} state - the car reading
 * @returns {HTMLElement|null} null when no range is known
 */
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
/**
 * Builds the live state badges (charge, doors, A/C, alerts). Only what teaches something: an
 * unplugged car or the absence of alerts shows nothing.
 * @param {object} data - GET /car
 * @param {object} state - the car reading
 * @param {boolean} connected - false when only a kept reading exists: no live states then
 * @returns {HTMLElement}
 */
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
/**
 * Dates the reading when it is not live, or more than a day old.
 * @param {HTMLElement} states - the state badges, completed in place
 * @param {object} state - the car reading
 * @param {boolean} connected - false when only a kept reading exists
 * @returns {void}
 */
function carAppendReadingAge(states, state, connected) {
  if (!state.releve) return;
  const age = Date.now() - new Date(carToIsoDate(state.releve)).getTime();
  if (!connected || age > CAR_MS_PER_DAY)
    states.appendChild(rkStatusBadge('Relevé le ' + carFormatWhen(state.releve)));
}
/**
 * Sends a change of a due date to the logbook, then closes its sheet and redraws the screen.
 * @param {object} body - the change, as POST /car/logbook takes it
 * @param {HTMLElement} statusEl - where a refusal is said
 * @param {() => void} close - closes the sheet
 * @returns {void}
 */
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
/**
 * The footer of what a paper told: it is changed where it was written, in the settings around the page.
 * @returns {DocumentFragment}
 */
function carBuildRecordFooter() {
  const actions = document.createDocumentFragment();
  if (RK_OWNER.reglages)
    actions.appendChild(
      rkButton('Modifier la fiche', { onClick: () => location.assign(RK_OWNER.reglages) })
    );
  return actions;
}
/**
 * The footer of a due date: "Retirer" for one typed on the page, then the button that saves it.
 * @param {object} due - the due date of the logbook
 * @param {{ input: HTMLInputElement, note: HTMLElement, close: () => void }} sheet
 * @returns {DocumentFragment}
 */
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
/**
 * Opens the sheet of a due date: a date field and the "Confirmer" / "Enregistrer" footer button.
 * "À vérifier" is resolved here, with the same gesture in both lists (an inferred due date, or a
 * service logged from an appointment).
 * @param {object} due - the due date of the logbook
 * @returns {void}
 */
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
/**
 * Fills the sheet of a logbook service: its facts, "Confirmer" when to check, "Retirer du carnet".
 * @param {object} service - the service of the logbook
 * @param {HTMLElement} body - the sheet body
 * @param {() => void} close - closes the sheet
 * @returns {void}
 */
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
/**
 * Opens the sheet of a logbook service.
 * @param {object} service - the service of the logbook
 * @returns {void}
 */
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
/**
 * Puts the urgency dot on a row's logo corner: amber at 60 days or less or undated, red once
 * overdue, nothing otherwise (rule 3).
 * @param {HTMLElement} row - a row built by rkListRow
 * @param {string|null} tone - `alerte`, `mauvais` or null
 * @returns {HTMLElement} the same row
 */
function carStatusDot(row, tone) {
  if (!tone) return row;
  row.dataset.ton = tone;
  return rkStatusDot(row);
}
/**
 * Counts the days between today (at noon) and an ISO date.
 * @param {string} iso - a date or date-time
 * @returns {number} negative once the date is past
 */
function carDaysUntil(iso) {
  const now = new Date();
  return Math.round(
    (new Date(String(iso).slice(0, CAR_ISO_DATE_LENGTH) + 'T12:00:00') -
      new Date(now.getFullYear(), now.getMonth(), now.getDate(), CAR_NOON_HOUR)) /
      CAR_MS_PER_DAY
  );
}
/**
 * Builds the "Révision" due item from the car's own maintenance counters.
 * @param {object} revision - `revision` of GET /car
 * @param {number|null} daysLeft - days before the next service
 * @returns {object} a due item (same shape as the logbook's `echeances`)
 */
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
/**
 * Chooses the urgency tone of a due item: undated and without mileage is amber, overdue is red,
 * 60 days or less is amber.
 * @param {object} due - a due item whose `_j` holds the days left (null when undated)
 * @returns {string|null}
 */
function carDueTone(due) {
  if (due.km != null && due.km < 0) return 'mauvais';
  if (due._j == null) return due.km != null ? null : 'alerte';
  if (due._j < 0) return 'mauvais';
  return due._j <= CAR_DUE_SOON_DAYS ? 'alerte' : null;
}
/**
 * The pictogram of a due item: its own, that of its kind, else what its title says.
 * @param {object} due
 * @returns {string}
 */
function carDuePicto(due) {
  const told = CAR_DUE_WORDS.find(({ pattern }) => pattern.test(due.titre));
  return due.pic || CAR_DUE_PICTOS[due.id] || (told ? told.picto : 'rk-horloge');
}
/**
 * « dans 3 200 km », or the mileage to reach while nobody knows where the car is at.
 * @param {object} due
 * @returns {string}
 */
function carDueDistance(due) {
  if (due.km >= 0 && due.km != null) return 'dans\u00a0' + carFormatNumber(due.km) + '\u00a0km';
  return due.a_km ? 'à\u00a0' + carFormatNumber(due.a_km) + '\u00a0km' : '';
}
/**
 * The due dates of the logbook; what is left before the mileage of a paper follows the car's.
 * @param {object} data - GET /car
 * @returns {Array<object>}
 */
function carLogbookDues(data) {
  const logbook = data.carnet || {};
  const mileage = (data.etat || {}).km ?? (logbook.vehicule || {}).km;
  return (logbook.echeances || []).map((due) =>
    due.a_km && mileage != null ? { ...due, km: due.a_km - mileage } : due
  );
}
/**
 * Builds one row of the due dates: the insurer's or garage's logo, the date or the mileage, the time
 * left (or "À vérifier") on the right and the urgency dot.
 * @param {object} due - a due item with `_j`
 * @returns {HTMLElement}
 */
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
  const holder = due.id === CAR_DUE_WARRANTY ? RK_OWNER.voiture.garantie : '';
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), holder || due.titre);
  return carStatusDot(row, carDueTone(due));
}
/**
 * Joins the service the car announces to the one of the logbook, so that it shows once: the car's
 * mileage, and the earlier of the two dates.
 * @param {Array<object>} dues - `carnet.echeances` of GET /car, completed in place
 * @param {object} announced - built by carRevisionDue
 * @returns {void}
 */
function carMergeRevision(dues, announced) {
  const index = dues.findIndex((due) => CAR_REVISION_PATTERN.test(due.titre));
  if (index < 0) {
    dues.push(announced);
    return;
  }
  const dates = [dues[index].date, announced.date].filter(Boolean).sort();
  dues[index] = { ...dues[index], date: dates[0] || null, km: announced.km, pic: announced.pic };
}
/**
 * The due dates of the logbook plus the service the car announces, most urgent first, undated ones
 * on top.
 * @param {object} data - GET /car
 * @returns {Array<object>} due items, whose `_j` holds the days left (null when undated)
 */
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
/**
 * Builds one row of the service logbook; its mileage is in its sheet.
 * @param {object} service - a service of the logbook
 * @returns {HTMLElement}
 */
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
/**
 * Colours a list row's pictogram by energy type: electric in green, fuel in orange.
 * @param {HTMLElement} row - a row built by rkListRow
 * @param {string} tone - the object colour (`vert`, `feu`...)
 * @returns {HTMLElement} the same row
 */
function carWithEnergyColor(row, tone) {
  row.dataset.obj = tone;
  return row;
}
/**
 * Builds one row of the recent trips list.
 * @param {object} trip - a trip of GET /car
 * @returns {HTMLElement}
 */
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
/**
 * Builds one row of the recent charges list.
 * @param {object} charge - a charge of GET /car
 * @returns {HTMLElement}
 */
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
/**
 * Groups the car documents by issuer, without repeating the issuer's name or the car on each
 * line.
 * @param {Array<object>} docs - `documents` of GET /car
 * @returns {Array<{ name: string, docs: Array<{ url: string, label: string }> }>} groups in order
 */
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
/**
 * The documents one by one, those of an issuer kept together.
 * @param {Array<object>} docs - `documents` of GET /car
 * @returns {Array<{ url: string, label: string, issuer: string }>}
 */
function carDocumentEntries(docs) {
  return carGroupDocuments(docs).flatMap((group) =>
    group.docs.map((doc) => ({ url: doc.url, label: doc.label, issuer: group.name }))
  );
}
/**
 * Builds the row of a document, which opens it.
 * @param {{ url: string, label: string, issuer: string }} doc
 * @returns {HTMLElement}
 */
function carBuildDocumentRow(doc) {
  const row = rkListRow({
    picture: 'papiers',
    title: doc.label,
    subtitle: doc.issuer,
    onOpen: () => window.open(doc.url, '_blank', 'noopener'),
  });
  return carWithBrandLogo(row, doc.issuer);
}
/** What a cost opens when it is touched: nothing, its line says it all. */
function carCostOpener(_cost) {
  return null;
}

/**
 * Builds the row of a monthly cost, under the logo of the company paid.
 * @param {object} cost - an item of `couts` of GET /car
 * @returns {HTMLElement}
 */
function carBuildCostRow(cost) {
  const known = CAR_COST_PICTOS.find(({ pattern }) => pattern.test(cost.libelle));
  const row = rkListRow({
    picture: known ? known.picto : 'euro',
    title: cost.libelle,
    subtitle: cost.organisme === cost.libelle ? '' : cost.organisme,
    trailing: el('b', 'vt-montant', carFormatEuros(cost.montant)),
    onOpen: carCostOpener(cost),
  });
  return carWithBrandLogo(row, cost.organisme);
}
