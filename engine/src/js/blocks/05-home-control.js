/*
 * Home screen pieces: the « Maison » shortcuts and accessories (launched by the local server), the
 * batteries and their alerts, game mode, the task lists (fold, reorder by drag) and tab navigation.
 * Exports: the render*Block functions listed in 00-registry.js, rkSetupTaskList, goToTheme,
 * countThemeItems, updateTabCounts, batteryRing, rkLoadBatteries,
 * rkRenderBatteryAlerts, rkFetchJson, RK_LAST_SELF_EDIT_MS (used by core/ and other blocks).
 */
const HOME_FETCH_RETRY_DELAY_MS = 2500;
const HOME_BATTERY_POLL_MS = 60000;
const HOME_BATTERY_SCROLL_DELAY_MS = 80;
const HOME_BATTERY_SCROLL_MARGIN_PX = 12;
const HOME_BATTERY_RING_RADIUS = 37;
const HOME_BATTERY_RING_CENTER = 43;
const HOME_BATTERY_MIN_ARC_PERCENT = 1.5;
const HOME_STATE_REREAD_DELAY_MS = 1200;
const HOME_FEEDBACK_RESET_MS = 3000;
const HOME_SWITCH_FAIL_RESET_MS = 2500;
const HOME_REBOOT_TICK_MS = 500;
const HOME_REBOOT_RESET_MS = 3500;
const HOME_REBOOT_MIN_DELAY_S = 1;
const HOME_REBOOT_MAX_DELAY_S = 60;
const HOME_REBOOT_DEFAULT_DELAY_S = 10;
const HOME_MS_PER_SECOND = 1000;
const HOME_FETCH_DEFAULT_TRIES = 3; // one try and two retries, see rkFetchJson
const HOME_FULL_PERCENT = 100;
/** Large scene tiles on one row, on a wide screen. */
const HOME_SCENES_PER_ROW = 6;
/** Up to here two scenes per row on a phone, three beyond. */
const HOME_SCENES_TWO_ABREAST = 4;
/** Beyond, two batteries per row beside the rooms. */
const HOME_BATTERIES_ONE_COLUMN = 4;
/* Home: shortcuts from the « Maison » folder of the Mac Shortcuts app, launched by the local
   server. Pictogram of a Maison tile from the shortcut name (« Scène … » scenes, « Allumer /
   Éteindre … » accessories built by maison-raccourcis.py); off in grey, the rest in blue. */
/**
 * Picks the pictogram and colour of a Maison tile from its shortcut name.
 * @param {string} name - the shortcut name
 * @returns {{ icon: string, tone: string }} `tone` is `gris` for « éteindre » shortcuts, else
 *   `bleu`
 */
function homeDeviceIcon(name) {
  const label = (name || '').replace(/^scène\s+/i, '').toLowerCase();
  const turnedOff =
    /^(éteindre|eteindre|couper|fermer)\b/.test(label) || /\béteindre\b|\beteindre\b/.test(label);
  const tone = turnedOff ? 'gris' : 'bleu';
  if (/barre de son|enceinte|haut-parleur|hifi|sonos|homepod/.test(label))
    return { icon: 'enceinte', tone };
  if (/lampe|ampoule|lumi|light|\bled\b/.test(label)) return { icon: 'maison', tone };
  if (/\btv\b|télé|tele|cinéma|cinema|film|apple tv/.test(label)) return { icon: 'tv', tone };
  if (/gaming|\bjeu|console|manette|playstation|xbox|switch/.test(label))
    return { icon: 'jeu', tone };
  if (/feu|cheminée|cheminee|chauff|therm|clim|radiateur/.test(label))
    return { icon: 'flamme', tone };
  if (/nuit|couch|dodo|dors|sommeil/.test(label)) return { icon: 'lune', tone };
  if (/bonjour|matin|réveil|reveil|lever|journée|journee|^jour\b| jour\b/.test(label))
    return { icon: 'sun', tone };
  if (/sortie|départ|depart|pars|absent|arriv|rentr|retour/.test(label))
    return { icon: 'accueil', tone };
  if (/volet|store|rideau/.test(label)) return { icon: 'sun', tone };
  if (/prise|\bpc\b|ordi|multiprise/.test(label)) return { icon: 'prise', tone };
  return { icon: 'maison', tone };
}
/* Remote colour and picto: an object keeps its colour (data-obj, --rk-o-*), a scene uses its mood
   colour, and never the same picto twice in a row; any other name falls back to the index picto,
   grey if it has no colour. */
const HOME_OBJECTS = {
  lampe: 'lampe',
  télé: 'tele',
  prise: 'son',
  interrupteur: 'son',
  ventilateur: 'ciel',
  serrure: 'son',
};
/** How an accessory's state reads under its name; a lock is « on » when locked. */
/**
 * A tile at rest is its name alone, the light says on or off. The line only speaks while something
 * happens or fails.
 */
const HOME_IDLE_LINE = '';
/** The line of a tile whose state the house did not give. */
const HOME_UNREAD_LINE = 'Pas de réponse';
/** A lock is the exception: whether the door is open must not rest on a shade of light. */
const HOME_LOCK_WORDS = { on: 'Verrouillée', off: 'Déverrouillée' };
const HOME_SCENE_TONES = {
  lune: 'nuit',
  sun: 'ciel',
  flamme: 'feu',
  'rk-coeur': 'rose',
  tv: 'tele',
  jeu: 'tele',
  accueil: 'son',
};
/**
 * Lowercases and normalises a name so that accented names compare equal whatever their encoding.
 * @param {string} text
 * @returns {string}
 */
function homeComparableName(text) {
  return String(text || '')
    .normalize('NFC')
    .toLowerCase();
}
/**
 * Picks the pictogram and colour of a scene from its name, falling back to the index picto.
 * @param {string} name - the scene name
 * @param {string} picto - the pictogram given by the shortcut index
 * @returns {{ picto: string, tone: string|undefined }}
 */
function homeSceneStyle(name, picto) {
  const label = homeComparableName(name);
  return /sortie|départ/.test(label)
    ? { picto: 'rk-porte', tone: 'son' }
    : /bonjour|réveil|matin/.test(label)
      ? { picto: 'rk-lever', tone: 'lampe' }
      : /couch/.test(label)
        ? { picto: 'rk-lit', tone: 'nuit' }
        : { picto, tone: HOME_SCENE_TONES[picto] };
}
/**
 * Picks the pictogram of a room section.
 * @param {string} name - the room name
 * @returns {string}
 */
function homeRoomPicto(name) {
  const label = homeComparableName(name);
  return /séjour|salon/.test(label) ? 'rk-canape' : /chambre/.test(label) ? 'rk-lit' : 'accueil';
}
/* An accessory's pictogram by its label, first match wins: never the same picto twice in a room
   (Apple TV beside the TV, the Ambilight modes beside the Ambilight). */
const HOME_ACCESSORY_PICTOS = [
  { pattern: /^lampe/, picto: 'rk-lampadaire' },
  { pattern: /^apple tv/, picto: 'telecommande' },
  { pattern: /^ambilight modes/, picto: 'sparkles' },
  { pattern: /ambilight/, picto: 'rk-aura' },
  { pattern: /chromecast/, picto: 'rk-cast' },
  { pattern: /^clim/, picto: 'vt-clim' },
  { pattern: /^charge/, picto: 'rk-eclair' },
];
/**
 * Picks the pictogram of an accessory card, from its label first.
 * @param {object} accessory - an accessory of the shortcut index
 * @returns {string}
 */
function homeAccessoryIcon(accessory) {
  const label = homeComparableName(accessory.libelle || accessory.nom);
  const match = HOME_ACCESSORY_PICTOS.find((entry) => entry.pattern.test(label));
  return match ? match.picto : accessory.picto || 'maison';
}
/* Batteries: everything the Mac can read, most urgent first, polled every minute while the block is
   shown. Alert: badge in the top bar across all sections, and card on Home, only when recharging is
   needed. */
let RK_BATTERY_STATE = null;
/** Remembers on the device that batteries were low: `{ count, pillWidth }`. */
const HOME_LOW_BATTERIES_KEY = 'rk:batteries-faibles';
const HOME_LOW_BATTERIES_SHAPE = 'accueil-batteries';
/**
 * Fetches a URL, retrying twice before reporting an outage: the page server restarts for a few
 * seconds on every deployment.
 * @param {string} url
 * @param {number} [tries] - attempts left, 3 by default
 * @returns {Promise<Response>}
 */
function rkFetchJson(url, tries) {
  tries = tries || HOME_FETCH_DEFAULT_TRIES;
  return fetch(url, { cache: 'no-store' }).catch((error) => {
    if (tries <= 1) throw error;
    return new Promise((resolve) => {
      setTimeout(resolve, HOME_FETCH_RETRY_DELAY_MS);
    }).then(() => rkFetchJson(url, tries - 1));
  });
}
/**
 * Reads GET /batteries, redraws the alerts and calls back.
 * @param {() => void} [done] - called once the state is stored and the alerts drawn
 * @param {() => void} [failed] - called when the server did not answer
 * @returns {void}
 */
function rkLoadBatteries(done, failed) {
  if (!SYNC_ENABLED) return;
  rkFetchJson('/batteries')
    .then((response) => response.json())
    .then((data) => {
      RK_BATTERY_STATE = data;
      rkRenderBatteryAlerts();
      if (done) done();
    })
    .catch(() => {
      if (!RK_BATTERY_STATE) rkClearBatteryAlerts();
      if (failed) failed();
    });
}
/**
 * Scrolls to the batteries block of the Maison section, right under the tabs.
 * @returns {void}
 */
function rkScrollToBatteries() {
  const themeIndexOfHome = briefs[dayIndex].themes.findIndex((theme) => theme.id === 'maison');
  if (themeIndexOfHome < 0) return;
  rkScrollToSection(themeIndexOfHome, 'maison');
  setTimeout(() => {
    let target = document.getElementById('rk-batteries');
    const tabs = document.getElementById('rk-onglets');
    if (!target) return;
    target = target.closest('.rk-cadre') || target;
    window.scrollTo({
      top:
        target.getBoundingClientRect().top +
        window.scrollY -
        (tabs ? tabs.getBoundingClientRect().bottom : 0) -
        HOME_BATTERY_SCROLL_MARGIN_PX,
      behavior: 'smooth',
    });
  }, HOME_BATTERY_SCROLL_DELAY_MS);
}
/**
 * Builds the pill of the top bar that announces low batteries.
 * @param {Array<object>} alerts - the devices that need recharging
 * @param {string} text - the pill text
 * @returns {HTMLElement}
 */
function rkBuildBatteryPill(alerts, text) {
  const pill = el('button', 'rk-pil rk-batt');
  pill.type = 'button';
  pill.appendChild(createIcon('rk-batterie')).classList.add('rk-alerte-p');
  pill.appendChild(el('span', 'rk-batt-txt', text));
  pill.appendChild(el('b', 'rk-batt-n', alerts[0].alerte_niveau + ' %'));
  pill.setAttribute('aria-label', text);
  pill.title = alerts.map((device) => device.nom + ' : ' + device.alerte_niveau + ' %').join('\n');
  pill.onclick = (event) => {
    event.stopPropagation();
    rkScrollToBatteries();
  };
  return pill;
}
/**
 * Builds the Home card that lists the batteries to recharge.
 * @param {Array<object>} alerts - the devices that need recharging
 * @returns {HTMLElement}
 */
function rkBuildBatteryCard(alerts) {
  const { section, list } = rkBuildBatteryFrame(alerts.length);
  alerts.forEach((device) => {
    list.appendChild(
      rkListRow({
        picture: batteryIcon(device),
        title: device.nom,
        subtitle: device.detail,
        trailing: rkStatusBadge(device.alerte_niveau + ' %', device.alerte),
        onOpen: rkScrollToBatteries,
      })
    );
  });
  return section;
}
/**
 * The Home card of the low batteries, its list still empty.
 * @param {number} count - how many devices it is for
 * @returns {{ section: HTMLElement, list: HTMLElement }}
 */
function rkBuildBatteryFrame(count) {
  const section = el('section', 'carte afaire rk-batt-carte');
  const header = el('header');
  const title = el('h3');
  const list = el('ul', 'rk-liste');
  section.id = 'rk-batt-carte';
  title.appendChild(createIcon('rk-batterie'));
  title.appendChild(
    document.createTextNode(count > 1 ? 'Batteries à recharger' : 'Batterie à recharger')
  );
  header.appendChild(title);
  section.appendChild(header);
  section.appendChild(list);
  rkPaintHalo(section, 'batterie');
  return { section, list };
}
/**
 * Removes the pill and the card of the low batteries.
 * @returns {void}
 */
function rkClearBatteryAlerts() {
  document.querySelectorAll('.rk-batt, #rk-batt-carte').forEach((node) => node.remove());
}
/**
 * Puts the card of the low batteries at the top of Home.
 * @param {HTMLElement} card
 * @returns {void}
 */
function rkPlaceBatteryCard(card) {
  const reference = document.querySelector('.carte.afaire');
  const host = reference ? reference.parentNode : document.getElementById('tuiles');
  if (host) host.insertBefore(card, reference || host.firstChild);
}
/**
 * Before the first reading: the place of the pill and of the card, when the last visit had them.
 * @returns {void}
 */
function rkHoldBatteryAlerts() {
  const { count, pillWidth } = JSON.parse(readStorage(HOME_LOW_BATTERIES_KEY) || '{}');
  if (!count || !SYNC_ENABLED) return;
  const { section, list } = rkBuildBatteryFrame(count);
  rkHoldLoading(list, { key: HOME_LOW_BATTERIES_SHAPE, guess: [{ rows: count }] });
  rkPlaceBatteryCard(section);
  const filters = document.querySelector('#rk-barre .rk-filtres');
  if (!filters || !pillWidth) return;
  const pill = el('span', 'rk-pil rk-batt');
  pill.setAttribute('aria-hidden', 'true');
  pill.style.width = pillWidth + 'px';
  filters.insertBefore(pill, filters.querySelector('.rk-moi-w'));
}
/**
 * Draws the battery alerts: a pill in the top bar and a card at the top of Home, urgent rows
 * first; both are removed when nothing needs recharging.
 * @returns {void}
 */
function rkRenderBatteryAlerts() {
  rkClearBatteryAlerts();
  if (!RK_BATTERY_STATE) {
    rkHoldBatteryAlerts();
    return;
  }
  const alerts = (RK_BATTERY_STATE.appareils || []).filter((device) => device.alerte);
  if (!alerts.length) {
    writeLocalStorage(HOME_LOW_BATTERIES_KEY, null);
    return;
  }
  const filters = document.querySelector('#rk-barre .rk-filtres');
  const text =
    alerts.length > 1
      ? alerts.length + ' batteries faibles'
      : alerts[0].court + ' ' + alerts[0].alerte_niveau + ' %';
  const pill = rkBuildBatteryPill(alerts, text);
  if (filters) filters.insertBefore(pill, filters.querySelector('.rk-moi-w'));
  const card = rkBuildBatteryCard(alerts);
  rkPlaceBatteryCard(card);
  rkRememberSoon(card.querySelector('.rk-liste'), HOME_LOW_BATTERIES_SHAPE);
  writeLocalStorage(
    HOME_LOW_BATTERIES_KEY,
    JSON.stringify({ count: alerts.length, pillWidth: Math.ceil(pill.offsetWidth) })
  );
}
/**
 * Maps the 12 V battery type to its own pictogram.
 * @param {object} device - a device of GET /batteries
 * @returns {string}
 */
function batteryIcon(device) {
  return device.type === 'rk-eclair' ? 'rk-batterie12' : device.type;
}
/**
 * Shortens a device detail to fit under its ring; the full sentence and name stay in the tooltip.
 * @param {object} device - a device of GET /batteries
 * @returns {string}
 */
function batterySubtitle(device) {
  let detail = device.detail || '';
  if (device.boitier != null) detail = detail.replace(/^.*?(Boîtier)/, '$1');
  return detail
    .replace(/ · relevé le .*$/, '')
    .replace(/ · relevé /, ' · ')
    .replace(/^Relevé à /, 'À ')
    .replace(/^À la fin de la séance du /, 'Le ');
}
/**
 * Draws the arc of a battery ring: always green, paler as it empties, never amber or red. The car's
 * fuel, which carries its own colour (`obj`), keeps its alert tones.
 * @param {object} device - a device of GET /batteries
 * @param {number} circumference - length of the ring
 * @returns {SVGElement}
 */
function batteryArc(device, circumference) {
  const shownPercent = Math.max(
    HOME_BATTERY_MIN_ARC_PERCENT,
    Math.min(HOME_FULL_PERCENT, device.niveau)
  );
  const length = (shownPercent / HOME_FULL_PERCENT) * circumference;
  const arc = svg('circle', {
    cx: HOME_BATTERY_RING_CENTER,
    cy: HOME_BATTERY_RING_CENTER,
    r: HOME_BATTERY_RING_RADIUS,
    class: 'v',
    'stroke-dasharray': length + ' ' + circumference,
  });
  if (device.perime) arc.dataset.ton = 'gris';
  else if (!device.obj)
    arc.style.setProperty('--bt-vif', (shownPercent / HOME_FULL_PERCENT).toFixed(2));
  else if (device.alerte) arc.dataset.ton = device.alerte;
  else if (device.niveau < 20) arc.dataset.ton = 'rouge';
  else if (device.niveau < 50) arc.dataset.ton = 'ambre';
  else arc.dataset.obj = device.obj;
  return arc;
}
/**
 * Normalised green backlight intensity of a battery tile (0 to 1, 0 when stale or absent).
 * @param {object} device - a device of GET /batteries
 * @returns {number}
 */
function batteryGlowLevel(device) {
  if (device.niveau == null || device.perime) return 0;
  return Math.max(0, Math.min(HOME_FULL_PERCENT, device.niveau)) / HOME_FULL_PERCENT;
}
/**
 * Draws a battery ring with its level, name and subtitle. A low level shows by a short, pale green
 * ring, without a label. Charging is shown by a lightning bolt before the percentage, never as a
 * badge on the picto.
 * @param {object} device - a device of GET /batteries (also built by the car block)
 * @param {{ compact?: boolean }} [options] - compact: name and level only, as in the Home app; the
 *   detail stays in the tooltip, except when the low level is the charging case's
 * @returns {HTMLElement}
 */
function batteryRing(device, { compact = false } = {}) {
  const item = el('div', 'bt-an' + (device.niveau == null ? ' absent' : ''));
  const ring = el('div', 'bt-r');
  const arcBox = svg('svg', { viewBox: '0 0 86 86', 'aria-hidden': 'true', class: 'bt-arc' });
  const circumference = 2 * Math.PI * HOME_BATTERY_RING_RADIUS;
  const glow = batteryGlowLevel(device);
  if (glow > 0) item.style.setProperty('--bt-niv', glow.toFixed(2));
  if (device.alerte && device.obj) item.dataset.ton = device.alerte;
  item.title = device.nom + (device.detail ? ' : ' + device.detail : '');
  arcBox.appendChild(
    svg('circle', {
      cx: HOME_BATTERY_RING_CENTER,
      cy: HOME_BATTERY_RING_CENTER,
      r: HOME_BATTERY_RING_RADIUS,
      class: 'p',
    })
  );
  if (device.niveau != null) arcBox.appendChild(batteryArc(device, circumference));
  ring.appendChild(arcBox);
  ring.appendChild(createIcon(batteryIcon(device)));
  const level = el(
    'div',
    'bt-n',
    device.niveau == null ? '—' : carFormatNumber(device.niveau) + ' %'
  );
  if (device.charge) {
    const bolt = el('span', 'bt-charge');
    bolt.title = 'En charge';
    bolt.appendChild(createIcon('rk-eclair'));
    level.insertBefore(bolt, level.firstChild);
  }
  item.appendChild(ring);
  item.appendChild(level);
  const body = el('div', 'bt-corps');
  body.appendChild(el('div', 'bt-nom', device.court || device.nom));
  const caseAlert = device.alerte && device.boitier != null && device.boitier < device.niveau;
  const subtitle = !compact || caseAlert ? batterySubtitle(device) : '';
  if (subtitle) body.appendChild(el('small', null, subtitle));
  item.appendChild(body);
  return item;
}
/**
 * Posts the game-mode request and reports the outcome on the tile and the feedback line.
 * @param {{ card: HTMLElement, button: HTMLButtonElement, subtitle: HTMLElement,
 *   feedback: HTMLElement }} target - the Mode jeu tile and its feedback line
 * @returns {void}
 */
function homeStartGameMode(target) {
  const { card, button, subtitle, feedback } = target;
  const restore = () => {
    button.disabled = false;
    card.classList.remove('en-cours', 'on');
    subtitle.textContent = HOME_IDLE_LINE;
  };
  button.disabled = true;
  card.classList.remove('scene-maison');
  card.classList.add('en-cours');
  subtitle.textContent = 'Bascule…';
  feedback.textContent = '';
  fetch('/game-mode', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{}',
  })
    .then((response) => response.json())
    .then((result) => {
      feedback.textContent = result.message || result.erreur || 'Pas de réponse du serveur.';
      if (result.ok) {
        card.classList.remove('en-cours');
        card.classList.add('on');
        subtitle.textContent = 'En route';
      } else restore();
    })
    .catch(() => {
      feedback.textContent = 'Le serveur ne répond pas.';
      restore();
    });
}
/**
 * Remote > Home > Living room PC: game mode, the server reboots once into Windows, Playnite
 * fullscreen (home-server, docs/game-mode.md). Same tile shape as the switches; two touches within
 * 4 s to confirm, then the server's response: it refuses as long as an agent, backup, or update
 * would be interrupted.
 * @param {object} block - the block (unused)
 * @returns {HTMLElement}
 */
function renderGameModeBlock(block) {
  const card = el('div', 'carte');
  const grid = el('div', 'maison-accs');
  const feedback = el('p', 'note vt-retour');
  if (!SYNC_ENABLED) {
    card.appendChild(
      rkEmptyState(
        'Le mode jeu se lance depuis le serveur (adresse en :8765), ' +
          'sur le Mac ou sur l’iPhone par Tailscale.'
      )
    );
    return card;
  }
  const { card: tile, line: subtitle } = homeBuildTile({
    picto: 'manette',
    tone: 'tele',
    title: 'Mode jeu',
    line: HOME_IDLE_LINE,
  });
  const button = homeLaunchButton('Lancer le mode jeu');
  let armed = false;
  let armTimer = null;
  button.onclick = () => {
    if (button.disabled) return;
    if (!armed) {
      armed = true;
      tile.classList.add('scene-maison');
      subtitle.textContent = BUTTON_CONFIRM_LABEL;
      armTimer = setTimeout(() => {
        armed = false;
        tile.classList.remove('scene-maison');
        if (subtitle.textContent === BUTTON_CONFIRM_LABEL) subtitle.textContent = HOME_IDLE_LINE;
      }, BUTTON_CONFIRM_WINDOW_MS);
      return;
    }
    clearTimeout(armTimer);
    armed = false;
    homeStartGameMode({ card: tile, button, subtitle, feedback });
  };
  tile.appendChild(button);
  grid.appendChild(tile);
  card.appendChild(grid);
  card.appendChild(feedback);
  return card;
}
/**
 * Block "Batteries": a ring per device the Mac can read, refreshed every minute while shown.
 * @param {object} block - the block (unused)
 * @returns {HTMLElement}
 */
function renderBatteriesBlock(block) {
  const card = el('div', 'carte');
  const rings = el('div', 'bt-anneaux');
  card.id = 'rk-batteries';
  if (!SYNC_ENABLED) {
    card.appendChild(
      rkEmptyState(
        'Les batteries se lisent depuis le serveur (adresse en :8765), ' +
          'sur le Mac ou sur l’iPhone par Tailscale.'
      )
    );
    return card;
  }
  card.appendChild(rings);
  /* a line instead of a blank card when the server does not answer and when no device reports */
  const showStatus = (text) => {
    rings.textContent = '';
    rings.appendChild(rkEmptyState(text));
  };
  function drawRings() {
    const devices = (RK_BATTERY_STATE || {}).appareils || [];
    rings.textContent = '';
    if (!devices.length) showStatus('Aucun appareil ne donne sa batterie pour l’instant.');
    rings.classList.toggle('nombreuses', devices.length > HOME_BATTERIES_ONE_COLUMN);
    devices.forEach((device) => {
      rings.appendChild(batteryRing(device, { compact: true }));
    });
  }
  const showUnavailable = () => {
    if (!RK_BATTERY_STATE)
      showStatus('Les batteries ne répondent pas pour l’instant : nouvel essai dans une minute.');
  };
  if (RK_BATTERY_STATE) drawRings();
  const settle = RK_BATTERY_STATE
    ? () => {}
    : rkHoldLoading(rings, { key: 'batteries', guess: [{ tiles: 6, perRow: 2 }] });
  rkLoadBatteries(
    () => {
      settle(true);
      drawRings();
    },
    () => {
      settle(false);
      showUnavailable();
    }
  );
  const timer = setInterval(() => {
    if (!document.contains(card)) clearInterval(timer);
    else rkLoadBatteries(drawRings, showUnavailable);
  }, HOME_BATTERY_POLL_MS);
  return card;
}
/**
 * Normalises a name so that accented names compare equal whatever their encoding.
 * @param {string} text
 * @returns {string}
 */
function homeNormalize(text) {
  try {
    return String(text || '').normalize('NFC');
  } catch (error) {
    return String(text || '');
  }
}
/**
 * Builds the shared state of one Maison block. Live state: the server runs the « État X » shortcuts
 * (GET /home/state); each accessory card and each scene pair that depends on it subscribes here.
 * The state cached on the device (last action or last reading) is only used while waiting for the
 * reading; a switch sends the opposite of what it shows.
 * @param {{ scenes: HTMLElement, body: HTMLElement, info: HTMLElement }} parts - where the scenes
 *   and the rooms go, and the status line
 * @returns {{ scenes: HTMLElement, body: HTMLElement, info: HTMLElement, deviceStates: object,
 *   sceneListeners: Function[], read: Set<string>, reading: Promise|null, remembered: object,
 *   blue: string }}
 */
function homeCreateContext({ scenes, body, info }) {
  let remembered = {};
  try {
    remembered = JSON.parse(localStorage.getItem('perso:maison:etats') || '{}') || {};
  } catch (error) {}
  return {
    scenes,
    body,
    info,
    deviceStates: {},
    sceneListeners: [],
    read: new Set(),
    reading: null,
    remembered,
    blue: (typeof RK_COLORS !== 'undefined' && RK_COLORS.bleu) || 'var(--rk-bleu)',
  };
}
/**
 * Applies a reading of the accessories to their cards and to the scene pairs that follow them.
 * @param {object} home - see homeCreateContext
 * @param {object} states - `etat` of GET /home/state
 * @returns {void}
 */
function homeApplyStates(home, states) {
  const accessories = (states && states.accessoires) || {};
  Object.keys(accessories).forEach((name) => {
    const listener = home.deviceStates[homeNormalize(name)];
    if (listener) listener(accessories[name]);
  });
  home.sceneListeners.forEach((listener) => {
    listener(accessories);
  });
}
/**
 * The house did not answer: a tile whose state this device never knew says so, since a switch at
 * rest would read « éteint ». What the device remembers stays, as while waiting for the reading.
 * @param {object} home - see homeCreateContext
 * @returns {void}
 */
function homeShowUnread(home) {
  Object.keys(home.deviceStates).forEach((name) => {
    home.deviceStates[name](null);
  });
  home.sceneListeners.forEach((listener) => {
    listener(null);
  });
}
/**
 * Reads the real state of the accessories, one request at a time.
 * @param {object} home - see homeCreateContext
 * @returns {void}
 */
function homeReadStates(home) {
  if (home.reading) return;
  home.reading = rkFetchJson('/home/state')
    .then((response) => response.json())
    .then((result) => {
      if (result && result.etat) homeApplyStates(home, result.etat);
      else homeShowUnread(home);
    })
    .catch(() => {
      homeShowUnread(home);
    })
    .then(() => {
      home.reading = null;
    });
}
/**
 * Re-reads the real state shortly after an action, once the shortcut has had time to run.
 * @param {object} home - see homeCreateContext
 * @returns {void}
 */
function homeReadStatesSoon(home) {
  setTimeout(() => {
    homeReadStates(home);
  }, HOME_STATE_REREAD_DELAY_MS);
}
/**
 * Launches a shortcut through POST /home; the real state is re-read right after.
 * @param {object} home - see homeCreateContext
 * @param {string} name - the shortcut name
 * @param {(ok: boolean, message: string) => void} done - receives the result
 * @returns {void}
 */
function homeLaunch(home, name, done) {
  fetch('/home', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: name }),
  })
    .then((response) => response.json())
    .then((result) => {
      done(!!result.ok, result.ok ? '' : result.erreur || 'Le raccourci n’a pas abouti');
      if (result.ok) homeReadStatesSoon(home);
    })
    .catch(() => {
      done(false, 'Serveur injoignable');
    });
}
/**
 * Shows the outcome of a launch on a tile for a few seconds, then restores it.
 * @param {HTMLElement} button
 * @param {{ ok: boolean, message?: string, reset?: () => void }} outcome
 * @returns {void}
 */
function homeFeedback(button, outcome) {
  const { ok, message, reset } = outcome;
  button.classList.remove('en-cours');
  button.classList.add(ok ? 'fait' : 'rate');
  if (message) button.title = message;
  setTimeout(() => {
    button.disabled = false;
    button.classList.remove('fait', 'rate');
    button.title = '';
    if (reset) reset();
  }, HOME_FEEDBACK_RESET_MS);
}
/**
 * Builds the title of a Maison section: pictogram, name and optional count.
 * @param {string} picto
 * @param {string} text
 * @param {string|number} [subtitle]
 * @returns {HTMLElement}
 */
function homeSectionTitle(picto, text) {
  const title = el('div', 'maison-titre');
  const icon = el('i');
  icon.appendChild(createIcon(picto));
  title.appendChild(icon);
  title.appendChild(el('b', null, text));
  return title;
}
/**
 * The button of a tile that starts something: it covers the tile, the stylesheet hides it.
 * @param {string} label read by a screen reader
 * @returns {HTMLButtonElement}
 */
function homeLaunchButton(label) {
  const button = el('button', 'maison-lancer');
  button.type = 'button';
  button.setAttribute('aria-label', label);
  return button;
}
/**
 * A tile of the Télécommande: picto, name and a line under it, the drawing shared by accessories
 * and scenes so that every button has the same shape, as in the Home app.
 * @param {{ picto: string, tone?: string, title: string, line: string, scene?: boolean }} options
 * @returns {{ card: HTMLElement, line: HTMLElement }} the tile and its line, which the state rewrites
 */
function homeBuildTile(options) {
  const { picto, tone, title, line, scene } = options;
  const card = el('div', 'maison-acc-carte' + (scene ? ' scene-maison' : ''));
  if (tone) card.dataset.obj = tone;
  const head = el('div', 'tete');
  const icon = el('i');
  icon.appendChild(createIcon(picto));
  head.appendChild(icon);
  const text = el('div');
  const subtitle = el('small', null, line);
  text.appendChild(el('b', null, title));
  text.appendChild(subtitle);
  head.appendChild(text);
  card.appendChild(head);
  return { card, line: subtitle };
}
/**
 * A scene launched in one touch: a tile whose whole surface is its button, lit in the colour of
 * the scene for a moment once it has run.
 * @param {object} home - see homeCreateContext
 * @param {string} name - the shortcut name
 * @param {object|undefined} meta - the shortcut's entry of the index
 * @returns {HTMLElement}
 */
function homeBuildSceneChip(home, name, meta) {
  const title = meta && meta.libelle ? meta.libelle : name.replace(/^Scène\s+/i, '');
  const scene = homeSceneStyle(
    (meta && meta.libelle) || name,
    meta && meta.picto ? meta.picto : homeDeviceIcon(name).icon
  );
  const { card, line } = homeBuildTile({
    picto: scene.picto,
    tone: scene.tone,
    title,
    line: HOME_IDLE_LINE,
    scene: true,
  });
  const button = homeLaunchButton('Lancer ' + title);
  button.onclick = () => {
    button.disabled = true;
    card.classList.add('en-cours');
    line.textContent = 'Lancement…';
    homeLaunch(home, name, (ok, message) => {
      card.classList.remove('en-cours');
      card.classList.toggle('on', ok);
      line.textContent = ok ? 'Lancée' : 'Échec';
      homeFeedback(button, {
        ok,
        message,
        reset: () => {
          card.classList.remove('on');
          line.textContent = HOME_IDLE_LINE;
        },
      });
    });
  };
  card.appendChild(button);
  return card;
}
/**
 * Stores the last known state of a switch on this device.
 * @param {object} home - see homeCreateContext
 * @param {string} key - `scene:…` or `acc:…`
 * @param {string} state - `on` or `off`
 * @returns {void}
 */
function homeRemember(home, key, state) {
  home.remembered[key] = state;
  try {
    localStorage.setItem('perso:maison:etats', JSON.stringify(home.remembered));
  } catch (error) {}
}
/**
 * Handles a click on a switch: flips it optimistically, launches the opposite shortcut and rolls
 * back if it fails.
 * @param {object} home - see homeCreateContext
 * @param {{ sw: HTMLElement, names: { on?: string, off?: string }, key: string,
 *   setState: (state: string) => void }} control - the switch and what it drives
 * @returns {void}
 */
function homeToggleSwitch(home, control) {
  const { sw, names, key, setState } = control;
  if (sw.disabled) return;
  const target = sw.classList.contains('on') ? 'off' : 'on';
  const name = names[target];
  if (!name) {
    return;
  }
  sw.disabled = true;
  sw.classList.add('en-cours');
  setState(target);
  homeLaunch(home, name, (ok, message) => {
    sw.disabled = false;
    sw.classList.remove('en-cours');
    if (ok) {
      homeRemember(home, key, target);
    } else {
      setState(target === 'on' ? 'off' : 'on');
      sw.classList.add('rate');
      sw.title = message || 'Échec';
      setTimeout(() => {
        sw.classList.remove('rate');
      }, HOME_SWITCH_FAIL_RESET_MS);
    }
  });
}
/**
 * Slide switch: `names` holds the shortened {on, off} shortcut names; `key` stores the state;
 * `onChange(state)` updates the card.
 * @param {object} home - see homeCreateContext
 * @param {{ names: { on?: string, off?: string }, key: string, onChange?: (state: string) => void }} options
 * @returns {HTMLElement} the switch, with a `setState` method for the live readings
 */
function homeBuildSwitch(home, options) {
  const { names, key, onChange } = options;
  const sw = rkMiniSwitch();
  function setState(state) {
    sw.setAttribute('aria-checked', state === 'on' ? 'true' : 'false');
    sw.classList.toggle('on', state === 'on');
    sw.title = state === 'on' ? 'Éteindre' : 'Allumer';
    if (onChange) onChange(state);
  }
  setState(home.remembered[key] || 'off');
  sw.onclick = () => {
    homeToggleSwitch(home, { sw, names, key, setState });
  };
  if (!names.on || !names.off) sw.classList.add('seul');
  sw.setState = setState;
  return sw;
}
/**
 * Two scenes « Allumer X » / « Éteindre X »: one tile with its switch, like an accessory.
 * @param {object} home - see homeCreateContext
 * @param {{ group: string, picto?: string, on?: string, off?: string, suit?: object }} pair
 * @returns {HTMLElement}
 */
function homeBuildSceneToggle(home, pair) {
  const scene = homeSceneStyle(pair.group, pair.picto || 'tv');
  const key = 'scene:' + homeNormalize(pair.group);
  const { card, line } = homeBuildTile({
    picto: scene.picto,
    tone: scene.tone,
    title: pair.group,
    line: HOME_IDLE_LINE,
    scene: true,
  });
  const sw = homeBuildSwitch(home, {
    names: { on: pair.on, off: pair.off },
    key,
    onChange: (state) => {
      card.classList.toggle('on', state === 'on');
    },
  });
  card.appendChild(sw);
  /* `suit` (maison-index.json): readable accessories turned on by the « Allumer » scene; lit if all
     of them are on, just like in the Home app. */
  if (pair.suit)
    home.sceneListeners.push((accessories) => {
      const names = Object.keys(pair.suit);
      const isRead = names.every((name) => home.read.has(homeNormalize(name)));
      if (!accessories && (sw.disabled || home.remembered[key] || !isRead)) return;
      card.classList.toggle('muet', !accessories);
      line.textContent = accessories ? HOME_IDLE_LINE : HOME_UNREAD_LINE;
      if (!accessories) return;
      if (sw.disabled || !names.every((name) => accessories[name] && accessories[name].etat))
        return;
      const state = names.every((name) => accessories[name].etat === pair.suit[name])
        ? 'on'
        : 'off';
      homeRemember(home, key, state);
      sw.setState(state);
    });
  return card;
}
/**
 * Ends a reboot: restores the switch and the button, writes the outcome on the status line.
 * @param {object} home - see homeCreateContext
 * @param {object} run - the running reboot (see homeBuildRebootButton)
 * @param {{ ok: boolean, text: string, detail?: string }} outcome
 * @returns {void}
 */
function homeFinishReboot(home, run, outcome) {
  const { button, sw, line, key, bubble } = run;
  clearInterval(run.timer);
  if (outcome.ok) {
    homeRemember(home, key, 'on');
    sw.setState('on');
  } else {
    sw.setState(run.before);
    button.classList.add('rate');
    button.title = outcome.detail || 'Échec';
  }
  line.textContent = outcome.text;
  button.classList.remove('en-cours');
  setTimeout(() => {
    button.disabled = false;
    sw.disabled = false;
    button.classList.remove('rate');
    button.title = bubble;
    sw.setState(sw.classList.contains('on') ? 'on' : 'off');
    homeReadStates(home);
  }, HOME_REBOOT_RESET_MS);
}
/**
 * Starts a reboot: power off, wait `delay` seconds, power back on; the server chains both
 * shortcuts (POST /home with `puis`) and the card counts down in its status line.
 * @param {object} home - see homeCreateContext
 * @param {object} run - the running reboot (see homeBuildRebootButton)
 * @returns {void}
 */
function homeStartReboot(home, run) {
  const { button, sw, line, accessory, delay } = run;
  if (button.disabled) return;
  run.before = sw.classList.contains('on') ? 'on' : 'off';
  button.disabled = true;
  sw.disabled = true;
  button.classList.add('en-cours');
  sw.setState('off');
  line.textContent = 'Extinction…';
  const startedAt = Date.now();
  run.timer = setInterval(() => {
    const seconds = Math.max(
      0,
      Math.round(delay + 2 - (Date.now() - startedAt) / HOME_MS_PER_SECOND)
    );
    line.textContent = seconds > 1 ? 'Rallumage ' + (seconds - 1) + ' s' : 'Rallumage…';
  }, HOME_REBOOT_TICK_MS);
  fetch('/home', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: accessory.off, puis: accessory.on, delai: delay }),
  })
    .then((response) => response.json())
    .then((result) => {
      const failed = (result.etapes || []).filter((step) => !step.ok)[0];
      homeFinishReboot(home, run, {
        ok: !!result.ok,
        text: result.ok ? '✓ Redémarré' : 'Échec',
        detail: failed
          ? 'Échec : ' + (failed.nom || '') + (failed.erreur ? ' · ' + failed.erreur : '')
          : '',
      });
    })
    .catch(() => {
      homeFinishReboot(home, run, { ok: false, text: 'Serveur injoignable' });
    });
}
/**
 * Reboot button of an accessory: power off, wait, power back on.
 * @param {object} home - see homeCreateContext
 * @param {{ accessory: object, key: string, sw: HTMLElement, line: HTMLElement }} target - the
 *   accessory, its storage key, its switch and the status line that counts down
 * @returns {HTMLElement}
 */
function homeBuildRebootButton(home, target) {
  const { accessory } = target;
  const delay = Math.max(
    HOME_REBOOT_MIN_DELAY_S,
    Math.min(
      HOME_REBOOT_MAX_DELAY_S,
      parseInt(accessory.redemarrage, 10) || HOME_REBOOT_DEFAULT_DELAY_S
    )
  );
  const bubble = 'Éteindre puis rallumer après ' + delay + ' s';
  const button = el('button', 'maison-reboot');
  button.type = 'button';
  button.title = bubble;
  button.setAttribute('aria-label', 'Redémarrer ' + accessory.nom);
  const icon = el('i');
  icon.appendChild(createIcon('refresh'));
  button.appendChild(icon);
  const run = { ...target, button, delay, bubble, before: 'off', timer: null };
  button.onclick = () => {
    homeStartReboot(home, run);
  };
  return button;
}
/**
 * An accessory: card with its switch. Its live state makes the switch follow and remember it; an
 * unreachable accessory is greyed out (« pas de réponse ») and its switch remains usable.
 * @param {object} home - see homeCreateContext
 * @param {object} accessory - an accessory of the shortcut index, with its `on` / `off` shortcuts
 * @returns {HTMLElement}
 */
function homeBuildAccessoryCard(home, accessory) {
  const isLock = homeNormalize(accessory.categorie) === 'serrure';
  const { card, line: subtitle } = homeBuildTile({
    picto: homeAccessoryIcon(accessory),
    tone: HOME_OBJECTS[homeNormalize(accessory.categorie)] || 'son',
    title: accessory.libelle || accessory.nom,
    line: HOME_IDLE_LINE,
  });
  const key = 'acc:' + homeNormalize(accessory.nom);
  const sw = homeBuildSwitch(home, {
    names: { on: accessory.on, off: accessory.off },
    key,
    onChange: (state) => {
      card.classList.toggle('on', state === 'on' && !card.classList.contains('muet'));
      subtitle.textContent =
        isLock && home.remembered[key] ? HOME_LOCK_WORDS[state] : HOME_IDLE_LINE;
    },
  });
  /* ⟳ before the switch, which stays right-aligned with those on the other cards. */
  if (accessory.redemarrage && accessory.on && accessory.off)
    card.appendChild(homeBuildRebootButton(home, { accessory, key, sw, line: subtitle }));
  card.appendChild(sw);
  home.deviceStates[homeNormalize(accessory.nom)] = (reading) => {
    if (sw.disabled) return;
    if (!reading && (home.remembered[key] || !home.read.has(homeNormalize(accessory.nom)))) return;
    const { etat, erreur } = reading || {};
    card.classList.toggle('muet', !etat);
    if (etat) {
      homeRemember(home, key, etat);
      sw.setState(etat);
    } else {
      card.classList.remove('on');
      subtitle.textContent = HOME_UNREAD_LINE;
      sw.title = HOME_UNREAD_LINE + (erreur ? ' : ' + erreur : '');
    }
  };
  return card;
}
/**
 * Files one shortcut among the scenes, under its room's accessory (with its `on` / `off`
 * shortcut) or among the remaining ones; each keeps the order GET /home gives, the Home app's.
 * @param {{ scenes: Array<{ name: string, meta: object }>, rooms: object, others: string[] }} grouped
 *   - filled in place
 * @param {object} shortcut - a shortcut of GET /home
 * @param {object|undefined} meta - its entry of the shortcut index
 * @returns {void}
 */
function homeFileShortcut(grouped, shortcut, meta) {
  const { scenes, rooms, others } = grouped;
  if (meta && meta.genre === 'scene') scenes.push({ name: shortcut.nom, meta });
  else if (meta && meta.genre === 'accessoire') {
    const room = meta.piece || 'Sans pièce';
    const accessories = (rooms[room] = rooms[room] || {});
    const accessory =
      accessories[meta.accessoire] ||
      (accessories[meta.accessoire] = {
        nom: meta.accessoire,
        libelle: meta.libelle,
        categorie: meta.categorie,
        picto: meta.picto,
        redemarrage: meta.redemarrage,
      });
    accessory[meta.etat === 'off' ? 'off' : 'on'] = shortcut.nom;
  } else others.push(shortcut.nom);
}
/**
 * The accessories whose state the house gives, as the server says: silence only means something for
 * them, the others never say whether they are on.
 * @param {object} data - GET /home
 * @returns {Set<string>} their normalized names
 */
function homeReadNames(data) {
  return new Set((data.lus || []).map(homeNormalize));
}
/**
 * Sorts the shortcuts of the « Maison » folder by what the index says they are: scenes, accessories
 * (by room, with their `on` / `off` shortcuts) and the rest. Rooms come in the Home app's order
 * (`ordre.pieces`), then the index's.
 * @param {object} data - GET /home
 * @returns {{ roomOrder: string[], scenes: Array<{ name: string, meta: object }>,
 *   rooms: object, others: string[], count: number }}
 */
function homeGroupShortcuts(data) {
  const index = (data.index && data.index.raccourcis) || {};
  const homeAppRooms = (data.ordre && data.ordre.pieces) || [];
  const indexRooms = (data.index && data.index.pieces) || [];
  const roomOrder = homeAppRooms.concat(indexRooms.filter((room) => !homeAppRooms.includes(room)));
  const grouped = { roomOrder, scenes: [], rooms: {}, others: [], count: 0 };
  (data.raccourcis || []).forEach((shortcut) => {
    const meta = index[homeNormalize(shortcut.nom)];
    grouped.count++;
    homeFileShortcut(grouped, shortcut, meta);
  });
  return grouped;
}
/**
 * Builds the grid of scene tiles, a pair of « Allumer / Éteindre » scenes becoming one tile with a
 * switch, at the place of its first scene.
 * @param {object} home - see homeCreateContext
 * @param {Array<{ name: string, meta: object }>} items - the scenes, in the Home app's order
 * @returns {HTMLElement}
 */
function homeBuildSceneRow(home, items) {
  const row = el('div', 'maison-accs');
  const doneGroups = {};
  items.forEach((item) => {
    const meta = item.meta;
    if (meta && meta.groupe) {
      if (doneGroups[meta.groupe]) return;
      doneGroups[meta.groupe] = 1;
      const pair = { group: meta.groupe, picto: meta.picto };
      items.forEach((other) => {
        if (other.meta && other.meta.groupe === meta.groupe) {
          pair[other.meta.etat === 'off' ? 'off' : 'on'] = other.name;
          if (other.meta.etat !== 'off' && other.meta.suit) pair.suit = other.meta.suit;
        }
      });
      row.appendChild(homeBuildSceneToggle(home, pair));
    } else row.appendChild(homeBuildSceneChip(home, item.name, meta));
  });
  return row;
}
/**
 * Builds the scenes: large tiles in the Home app's order, no time-of-day headings, as the Home app
 * shows them. Beyond one row, the rows hold as many tiles as each other.
 * @param {object} home - see homeCreateContext
 * @param {Array<{ name: string, meta: object }>} scenes - see homeGroupShortcuts
 * @returns {HTMLElement}
 */
function homeBuildScenesSection(home, scenes) {
  const row = homeBuildSceneRow(home, scenes);
  const count = row.children.length;
  const rows = Math.ceil(count / HOME_SCENES_PER_ROW);
  row.setAttribute('role', 'group');
  row.setAttribute('aria-label', 'Scènes');
  row.style.setProperty('--scenes', String(Math.ceil(count / rows)));
  row.classList.toggle('nombreuses', count > HOME_SCENES_TWO_ABREAST);
  return row;
}
/**
 * Builds the section of a room: its accessories as cards.
 * @param {object} home - see homeCreateContext
 * @param {string} room - the room name
 * @param {object} accessoryMap - the room's accessories by name
 * @returns {HTMLElement}
 */
function homeBuildRoomSection(home, room, accessoryMap) {
  const accessories = Object.keys(accessoryMap).map((name) => accessoryMap[name]);
  const section = el('section', 'maison-section piece');
  section.appendChild(homeSectionTitle(homeRoomPicto(room), room));
  const grid = el('div', 'maison-accs');
  accessories.forEach((accessory) => {
    grid.appendChild(homeBuildAccessoryCard(home, accessory));
  });
  section.appendChild(grid);
  return section;
}
/**
 * Builds the tile of a shortcut the index knows nothing about, using the same switch-shaped glass
 * tile as scenes and accessories.
 * @param {object} home - see homeCreateContext
 * @param {string} name - the shortcut name
 * @returns {HTMLElement}
 */
function homeBuildShortcutTile(home, name) {
  const device = homeDeviceIcon(name);
  const title = name.replace(/^Scène\s+/i, '');
  const { card, line } = homeBuildTile({
    picto: device.icon,
    title,
    line: HOME_IDLE_LINE,
  });
  const button = homeLaunchButton('Lancer ' + title);
  button.onclick = () => {
    button.disabled = true;
    card.classList.add('en-cours');
    line.textContent = 'En cours…';
    homeLaunch(home, name, (ok, message) => {
      card.classList.remove('en-cours');
      card.classList.toggle('on', ok);
      line.textContent = ok ? '✓ Fait' : message;
      homeFeedback(button, {
        ok,
        message,
        reset: () => {
          card.classList.remove('on');
          line.textContent = HOME_IDLE_LINE;
        },
      });
    });
  };
  card.appendChild(button);
  return card;
}
/**
 * Builds the section of the remaining shortcuts, in the same grid as scenes and rooms.
 * @param {object} home - see homeCreateContext
 * @param {string[]} names - the shortcut names
 * @param {boolean} hasOtherSections - whether a title is needed to tell them apart
 * @returns {HTMLElement}
 */
function homeBuildOtherSection(home, names, hasOtherSections) {
  const section = el('section', 'maison-section autres');
  if (hasOtherSections) section.appendChild(homeSectionTitle('prise', 'Autres raccourcis'));
  const grid = el('div', 'maison-accs');
  names.forEach((name) => {
    grid.appendChild(homeBuildShortcutTile(home, name));
  });
  section.appendChild(grid);
  return section;
}
/**
 * Writes the status line under the sections: empty when the sections speak for themselves. `vide` is what the
 * service of a home says when it has nothing.
 * @param {object} data - GET /home
 * @param {number} count - number of shortcuts
 * @param {boolean} hasSections - whether scenes or rooms were drawn
 * @returns {string}
 */
function homeInfoText(data, count, hasSections) {
  if (!count && data.vide) return data.vide;
  return !count
    ? 'Aucun raccourci pour l’instant : crée-les dans le dossier « ' +
        data.dossier +
        (' » de l’app Raccourcis du Mac, ' +
          'ou lance maison-raccourcis.py qui les fabrique depuis HomeKit.')
    : hasSections
      ? ''
      : 'Les raccourcis du dossier « ' +
        data.dossier +
        (' » de l’app Raccourcis du Mac. ' +
          'Lance maison-raccourcis.py pour les ranger par pièce et par moment.');
}
/**
 * Draws the scenes, rooms and other shortcuts of GET /home, then applies the live states.
 * @param {object} home - see homeCreateContext
 * @param {object} data - GET /home
 * @returns {void}
 */
function homeShowShortcuts(home, data) {
  home.scenes.textContent = '';
  home.body.textContent = '';
  home.deviceStates = {};
  home.sceneListeners = [];
  home.read = homeReadNames(data);
  const grouped = homeGroupShortcuts(data);
  const { roomOrder, scenes, rooms, others, count } = grouped;
  const sceneCount = scenes.length;
  if (sceneCount) home.scenes.appendChild(homeBuildScenesSection(home, scenes));
  const roomNames = roomOrder
    .filter((room) => rooms[room])
    .concat(Object.keys(rooms).filter((room) => roomOrder.indexOf(room) < 0));
  roomNames.forEach((room) => {
    home.body.appendChild(homeBuildRoomSection(home, room, rooms[room]));
  });
  if (others.length)
    home.body.appendChild(homeBuildOtherSection(home, others, !!(sceneCount || roomNames.length)));
  home.info.textContent = homeInfoText(data, count, !!(sceneCount || roomNames.length));
  if (data.etat) homeApplyStates(home, data.etat);
  if (roomNames.length || home.sceneListeners.length) homeReadStates(home);
}
/**
 * Reads GET /home and draws it; a failed read leaves a short message.
 * @param {object} home - see homeCreateContext
 * @param {boolean} fresh - ask the server to rebuild the index instead of using its cache
 * @param {(isLoaded: boolean) => void} [onLoaded] - releases the loading shapes, before the drawing
 * @returns {void}
 */
function homeLoad(home, fresh, onLoaded) {
  rkFetchJson('/home' + (fresh ? '?frais=1' : ''))
    .then((response) => response.json())
    .then((data) => {
      if (data.erreur) throw new Error(data.erreur);
      if (onLoaded) onLoaded(true);
      homeShowShortcuts(home, data);
    })
    .catch(() => {
      if (onLoaded) onLoaded(false);
      home.info.textContent = 'Raccourcis momentanément indisponibles.';
    });
}
/**
 * Block "Maison": the shortcuts of the « Maison » folder as scene pills, accessory cards by room
 * and plain tiles, with live state.
 * @param {object} block - the block (unused: the content comes from GET /home)
 * @returns {HTMLElement}
 */
function renderHomeControlBlock(block) {
  const card = el('div', 'carte maison');
  const info = el('p', 'note maison-info');
  const scenes = el('div', 'tl-scenes');
  const body = el('div', 'maison-corps');
  if (!SYNC_ENABLED) {
    card.appendChild(
      rkEmptyState(
        'La maison se pilote depuis le serveur (adresse en :8765), ' +
          'sur le Mac ou sur l’iPhone par Tailscale.'
      )
    );
    return card;
  }
  card.appendChild(scenes);
  card.appendChild(body);
  card.appendChild(info);
  /* two places: the scenes stand above the card of the rooms (05a-remote-overview.js) */
  const settles = [
    rkHoldLoading(scenes, { key: 'maison-raccourcis', guess: [{ tiles: 9 }] }),
    rkHoldLoading(body, { key: 'maison-pieces', guess: [{ tiles: 9, perRow: 3 }] }),
  ];
  const home = homeCreateContext({ scenes, body, info });
  homeLoad(home, false, (isLoaded) => {
    settles.forEach((settle) => settle(isLoaded));
  });
  /* returning to the page (tab, app foregrounded on iPhone): state may have changed via Siri or
     the Maison app */
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && card.isConnected && Object.keys(home.deviceStates).length)
      homeReadStates(home);
  });
  return card;
}
/* Task lists (« À faire », « Cette semaine », « Aujourd’hui »): they are ordered by dragging, fold
   above 5 tasks, and the whole list opens in a sheet. On touch, long-press then drag, like Rappels.
   Order syncs across devices, a new row keeps its natural place. Each row holds its key in
   data-tri. */
const TASKS_VISIBLE_ROWS = 5;
const TASKS_GROUP_REORDER_DELAY_MS = 450;
const TASKS_SETTLE_ANIMATION_MS = 220;
const TASKS_SWAP_ANIMATION_MS = 130;
const TASKS_DROP_ANIMATION_MS = 140;
const TASKS_CLICK_SUPPRESS_MS = 300; /* a click this soon after a drop is the drop, not a click */
const TASKS_LONG_PRESS_MS = 300;
const TASKS_MOUSE_DRAG_THRESHOLD_PX = 5;
const TASKS_TOUCH_CANCEL_THRESHOLD_PX = 8;
const TASKS_AUTOSCROLL_TOP_EDGE_PX = 130;
const TASKS_AUTOSCROLL_BOTTOM_EDGE_PX = 70;
const TASKS_AUTOSCROLL_BOTTOM_LIST_MARGIN_PX = 20;
const TASKS_AUTOSCROLL_STEP_PX = 7;
/** The row that adds a task: it stays between the open rows and the handled ones. */
const TASKS_ADD_ROW_CLASS = 'tache-nouvelle';
let RK_LAST_SELF_EDIT_MS = 0;
/**
 * Lists the rows of a task list, in their current order.
 * @param {{ ul: HTMLElement }} list - see rkSetupTaskList
 * @returns {HTMLElement[]}
 */
function tasksRows(list) {
  return [].slice.call(list.ul.children).filter((row) => row.dataset.tri);
}
/**
 * Tells whether a row is ticked ("fait").
 * @param {HTMLElement} row
 * @returns {boolean}
 */
function tasksIsDone(row) {
  return row.classList.contains('fait');
}
/**
 * Serialises the order of the rows, to detect a change after a drag.
 * @param {object} list - see rkSetupTaskList
 * @returns {string}
 */
function tasksKeys(list) {
  return JSON.stringify(tasksRows(list).map((row) => row.dataset.tri));
}
/**
 * Puts the rows in the stored order, the ticked ones last under a « Traitées » heading. The rows
 * move around the add row, never the reverse: a moved field loses the focus while one types.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksOrder(list) {
  const rank = Object.create(null);
  const rows = tasksRows(list);
  let next = 0;
  try {
    JSON.parse(readStorage(list.storageKey) || '[]').forEach((key, position) => {
      rank[key] = position;
    });
  } catch (error) {}
  const known = rows
    .filter((row) => rank[row.dataset.tri] != null)
    .sort((first, second) => rank[first.dataset.tri] - rank[second.dataset.tri]);
  const sorted = rows.map((row) => (rank[row.dataset.tri] != null ? known[next++] : row));
  const doneRows = sorted.filter(tasksIsDone);
  const addRow = [].find.call(list.ul.children, (row) =>
    row.classList.contains(TASKS_ADD_ROW_CLASS)
  );
  sorted
    .filter((row) => !tasksIsDone(row))
    .forEach((row) => {
      list.ul.insertBefore(row, addRow || null);
    });
  doneRows.forEach((row) => {
    list.ul.insertBefore(row, null);
  });
  /* handled rows at the very bottom, grouped */
  if (!doneRows.length) {
    if (list.doneGroup) {
      list.doneGroup.remove();
      list.doneGroup = null;
    }
    return;
  }
  if (!list.doneGroup) list.doneGroup = el('li', 'rk-faites');
  list.doneGroup.textContent = 'Traitées · ' + doneRows.length;
  list.ul.insertBefore(list.doneGroup, doneRows[0]);
}
/**
 * Re-sorts after a row was ticked or unticked, sliding the rows to their new place.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksRegroup(list) {
  if (list.dragged) return;
  const before = tasksRows(list)
    .filter((row) => row.offsetHeight > 0)
    .map((row) => ({ row, top: row.offsetTop }));
  tasksOrder(list);
  tasksFold(list);
  before.forEach(({ row, top }) => {
    const shift = top - row.offsetTop;
    if (shift && row.offsetHeight && row.animate)
      row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
        duration: TASKS_SETTLE_ANIMATION_MS,
        easing: 'ease-out',
      });
  });
}
/**
 * Shows the first rows of the card, unticked first, and a line that opens the whole list; in its
 * sheet the list shows every row. A row just added stays on view.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksFold(list) {
  const rows = tasksRows(list);
  const ranked = rows.filter((row) => !tasksIsDone(row)).concat(rows.filter(tasksIsDone));
  const isWhole = list.standIn || rows.length <= list.visibleRows;
  const seen = isWhole ? rows : ranked.slice(0, list.visibleRows);
  if (rows.includes(list.latest) && !seen.includes(list.latest)) seen.splice(-1, 1, list.latest);
  rows.forEach((row) => {
    row.classList.toggle('plie', !seen.includes(row));
  });
  if (list.doneGroup) list.doneGroup.classList.toggle('plie', !seen.some(tasksIsDone));
  if (list.more) list.more.remove();
  list.more = null;
  if (isWhole) return;
  list.more = rkMoreList({
    label: 'Tout voir',
    value: String(rows.length),
    title: list.title,
    fill: (area) => tasksOpen(list, area),
    onClose: () => tasksClose(list),
  });
  list.ul.after(list.more);
}
/**
 * Moves the list itself into its sheet, so that a tick, a drag or a new row work as in the card; a
 * copy holds its place behind.
 * @param {object} list - see rkSetupTaskList
 * @param {HTMLElement} area - the content of the sheet
 * @returns {void}
 */
function tasksOpen(list, area) {
  const { ul, frames } = list;
  list.standIn = ul.cloneNode(true);
  ul.replaceWith(list.standIn);
  const inner = frames.reduce((parent, className) => {
    const frame = el('div', className);
    parent.appendChild(frame);
    return frame;
  }, area);
  inner.appendChild(ul);
  const { more } = list;
  tasksFold(list);
  /* the line stays under the copy: the card keeps its height */
  list.standIn.after(more);
  list.more = more;
}
/**
 * Puts the list back in its card once the sheet is closed.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksClose(list) {
  if (!list.standIn) return;
  list.standIn.replaceWith(list.ul);
  list.standIn = null;
  tasksFold(list);
}
/**
 * Finds the draggable row under a touch or mouse target, unless it is a control.
 * @param {object} list - see rkSetupTaskList
 * @param {Node} node - the event target
 * @returns {HTMLElement|null}
 */
function tasksTarget(list, node) {
  if (node.nodeType !== 1) node = node.parentNode;
  if (node.closest('input,button,a,label,select,textarea')) return null;
  const row = node.closest('li[data-tri]');
  return row && row.parentNode === list.ul && !tasksIsDone(row) ? row : null;
}
/**
 * Keeps the dragged row under the pointer, swapping places with the rows it passes.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksFollow(list) {
  const { ul, dragged } = list;
  list.overDays = Boolean(list.dayDrag?.move(list.pointerX, list.pointerY));
  if (list.overDays) return;
  const others = tasksRows(list).filter(
    (row) => row !== dragged && row.offsetHeight > 0 && !tasksIsDone(row)
  );
  const pointerPage = list.pointerY + window.scrollY;
  list.offsetY = pointerPage - list.baseY;
  const middle = dragged.offsetTop + list.offsetY + dragged.offsetHeight / 2;
  let before = null;
  let index;
  for (index = 0; index < others.length; index++) {
    if (middle < others[index].offsetTop + others[index].offsetHeight / 2) {
      before = others[index];
      break;
    }
  }
  let following = dragged.nextElementSibling;
  while (following && (!following.dataset.tri || tasksIsDone(following) || !following.offsetHeight))
    following = following.nextElementSibling;
  if (before !== following && others.length) {
    const positions = others.map((row) => row.offsetTop);
    const topBefore = dragged.offsetTop;
    ul.insertBefore(dragged, before || others[others.length - 1].nextSibling);
    list.baseY += dragged.offsetTop - topBefore;
    list.offsetY = pointerPage - list.baseY;
    others.forEach((row, position) => {
      const shift = positions[position] - row.offsetTop;
      if (shift && row.animate)
        row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
          duration: TASKS_SWAP_ANIMATION_MS,
          easing: 'ease-out',
        });
    });
  }
  const all = others.concat(dragged);
  const top = Math.min.apply(
    null,
    all.map((row) => row.offsetTop)
  );
  const bottom = Math.max.apply(
    null,
    all.map((row) => row.offsetTop + row.offsetHeight)
  );
  list.offsetY = Math.max(
    top - dragged.offsetTop,
    Math.min(bottom - dragged.offsetTop - dragged.offsetHeight, list.offsetY)
  );
  dragged.style.transform = 'translateY(' + list.offsetY + 'px)';
}
/**
 * Scrolls the page while a row is dragged near the top or bottom edge of the screen.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksAutoScroll(list) {
  if (!list.dragged || list.standIn) return;
  const box = list.ul.getBoundingClientRect();
  const height = window.innerHeight;
  const direction =
    list.pointerY < TASKS_AUTOSCROLL_TOP_EDGE_PX && box.top < TASKS_AUTOSCROLL_TOP_EDGE_PX
      ? -1
      : list.pointerY > height - TASKS_AUTOSCROLL_BOTTOM_EDGE_PX &&
          box.bottom > height - TASKS_AUTOSCROLL_BOTTOM_LIST_MARGIN_PX
        ? 1
        : 0;
  if (direction && !list.overDays) {
    window.scrollBy(0, direction * TASKS_AUTOSCROLL_STEP_PX);
    tasksFollow(list);
  }
  list.frame = requestAnimationFrame(() => {
    tasksAutoScroll(list);
  });
}
/**
 * Picks a row up for dragging.
 * @param {object} list - see rkSetupTaskList
 * @param {HTMLElement} row
 * @param {number} pointerY - viewport Y of the pointer
 * @returns {void}
 */
function tasksTake(list, row, pointerY) {
  list.dragged = row;
  list.pointerY = pointerY;
  list.baseY = pointerY + window.scrollY;
  list.offsetY = 0;
  list.orderBefore = tasksKeys(list);
  list.nextBefore = row.nextSibling;
  const days = list.dayDrop?.daysOf(row.dataset.tri);
  if (days) list.dayDrag = rkDayDragStart({ label: row.querySelector('b').textContent, days });
  row.classList.add('rk-glisse');
  document.body.classList.add('rk-tri-en-cours');
  try {
    getSelection().removeAllRanges();
  } catch (error) {}
  list.frame = requestAnimationFrame(() => {
    tasksAutoScroll(list);
  });
}
/**
 * Drops the dragged row where it is and stores the new order when it changed.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksDrop(list) {
  if (!list.dragged) return;
  cancelAnimationFrame(list.frame);
  const row = list.dragged;
  const shift = list.offsetY;
  list.dragged = null;
  list.dragEndedAt = Date.now();
  row.style.transform = '';
  row.classList.remove('rk-glisse');
  document.body.classList.remove('rk-tri-en-cours');
  const date = list.dayDrag?.end();
  list.dayDrag = null;
  if (date) {
    list.ul.insertBefore(row, list.nextBefore);
    tasksFold(list);
    list.dayDrop.onDrop(row.dataset.tri, date);
    return;
  }
  if (shift && row.animate)
    row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
      duration: TASKS_DROP_ANIMATION_MS,
      easing: 'ease-out',
    });
  if (tasksKeys(list) !== list.orderBefore) writeStorage(list.storageKey, tasksKeys(list));
  tasksFold(list);
}
/**
 * Starts tracking a mouse press: a move beyond the threshold picks the row up, release drops it.
 * @param {object} list - see rkSetupTaskList
 * @param {MouseEvent} event - the mousedown
 * @returns {void}
 */
function tasksOnMouseDown(list, event) {
  if (event.button) return;
  const row = tasksTarget(list, event.target);
  if (!row) return;
  const startX = event.clientX;
  const startY = event.clientY;
  function moved(moveEvent) {
    list.pointerX = moveEvent.clientX;
    list.pointerY = moveEvent.clientY;
    if (list.dragged) {
      moveEvent.preventDefault();
      tasksFollow(list);
    } else if (
      Math.abs(moveEvent.clientY - startY) > TASKS_MOUSE_DRAG_THRESHOLD_PX ||
      Math.abs(moveEvent.clientX - startX) > TASKS_MOUSE_DRAG_THRESHOLD_PX
    ) {
      tasksTake(list, row, startY);
      list.pointerY = moveEvent.clientY;
      tasksFollow(list);
    }
  }
  function release() {
    document.removeEventListener('mousemove', moved);
    document.removeEventListener('mouseup', release);
    tasksDrop(list);
  }
  document.addEventListener('mousemove', moved);
  document.addEventListener('mouseup', release);
}
/**
 * Starts a long press on touch: after the delay the row is picked up.
 * @param {object} list - see rkSetupTaskList
 * @param {TouchEvent} event - the touchstart
 * @returns {void}
 */
function tasksOnTouchStart(list, event) {
  if (event.touches.length !== 1) return;
  const row = tasksTarget(list, event.target);
  if (!row) return;
  list.touchX = event.touches[0].clientX;
  list.touchY = event.touches[0].clientY;
  list.pressTimer = setTimeout(() => {
    list.pressTimer = null;
    tasksTake(list, row, list.touchY);
  }, TASKS_LONG_PRESS_MS);
}
/**
 * Follows a finger: drags the picked-up row, or cancels the long press if the finger moved first.
 * @param {object} list - see rkSetupTaskList
 * @param {TouchEvent} event - the touchmove
 * @returns {void}
 */
function tasksOnTouchMove(list, event) {
  const touch = event.touches[0];
  if (list.dragged) {
    event.preventDefault();
    list.pointerX = touch.clientX;
    list.pointerY = touch.clientY;
    tasksFollow(list);
  } else if (
    list.pressTimer &&
    (Math.abs(touch.clientX - list.touchX) > TASKS_TOUCH_CANCEL_THRESHOLD_PX ||
      Math.abs(touch.clientY - list.touchY) > TASKS_TOUCH_CANCEL_THRESHOLD_PX)
  ) {
    clearTimeout(list.pressTimer);
    list.pressTimer = null;
  }
}
/**
 * Ends a touch: cancels a pending long press or drops the dragged row.
 * @param {object} list - see rkSetupTaskList
 * @param {TouchEvent} event - the touchend or touchcancel
 * @returns {void}
 */
function tasksEndTouch(list, event) {
  if (list.pressTimer) {
    clearTimeout(list.pressTimer);
    list.pressTimer = null;
  }
  if (list.dragged) {
    if (event.cancelable) event.preventDefault();
    if (event.type === 'touchcancel') {
      list.dayDrag?.cancel();
      list.dayDrag = null;
    }
    tasksDrop(list);
  }
}
/**
 * Reacts to ticked and unticked rows: after a short delay the row moves to its place.
 * @param {object} list - see rkSetupTaskList
 * @param {MutationRecord[]} mutations - class changes inside the list
 * @returns {void}
 */
function tasksOnMutations(list, mutations) {
  if (
    mutations.some(
      (mutation) =>
        mutation.target.parentNode === list.ul &&
        mutation.target.dataset.tri &&
        /(^|\s)fait(\s|$)/.test(mutation.oldValue || '') !== tasksIsDone(mutation.target)
    )
  ) {
    clearTimeout(list.groupTimer);
    list.groupTimer = setTimeout(() => {
      tasksRegroup(list);
    }, TASKS_GROUP_REORDER_DELAY_MS);
  }
}
/**
 * Adds the listeners that make a task list foldable and reorderable by dragging.
 * @param {object} list - see rkSetupTaskList
 * @returns {void}
 */
function tasksBindEvents(list) {
  const { ul } = list;
  ul.addEventListener('dragstart', (event) => {
    event.preventDefault();
  });
  /* releasing a drag is not a click: neither tick nor page navigation */
  ul.addEventListener(
    'click',
    (event) => {
      if (Date.now() - list.dragEndedAt < TASKS_CLICK_SUPPRESS_MS) {
        event.stopPropagation();
        event.preventDefault();
      }
    },
    true
  );
  ul.addEventListener('mousedown', (event) => {
    tasksOnMouseDown(list, event);
  });
  ul.addEventListener(
    'touchstart',
    (event) => {
      tasksOnTouchStart(list, event);
    },
    { passive: true }
  );
  ul.addEventListener(
    'touchmove',
    (event) => {
      tasksOnTouchMove(list, event);
    },
    { passive: false }
  );
  ul.addEventListener('touchend', (event) => {
    tasksEndTouch(list, event);
  });
  ul.addEventListener('touchcancel', (event) => {
    tasksEndTouch(list, event);
  });
  ul.addEventListener('contextmenu', (event) => {
    if (list.pressTimer || list.dragged) event.preventDefault();
  });
}
/**
 * Cuts a task list after its first rows, the whole of it in a sheet, and lets one reorder it by
 * dragging (long press on touch), with the order stored under `storageKey`. Returns a function to
 * call after a row is added or removed on the spot; the row it is given stays on view.
 * When this page last made a change that it already shows (RK_LAST_SELF_EDIT_MS: a task added,
 * removed or ticked), the rebuilt page that this change brings back is applied when the tab is
 * hidden or idle, not after 45 s.
 * @param {HTMLElement} ul - the list, already in its card; each row holds its key in `data-tri`
 * @param {string} storageKey - where the order is stored
 * @param {{ title: string, frames: string[], visibleRows?: number, dayDrop?: DayDrop }} options -
 *   `title` of the sheet, `frames` the classes that surround the list, for its rules to apply in the
 *   sheet too, `dayDrop` for rows that can also be dragged to a day
 * @returns {(latest?: HTMLElement) => void}
 */
function rkSetupTaskList(
  ul,
  storageKey,
  { title, frames, visibleRows = TASKS_VISIBLE_ROWS, dayDrop = null }
) {
  const list = {
    ul,
    storageKey,
    title,
    frames,
    visibleRows,
    dayDrop,
    dayDrag: null,
    overDays: false,
    nextBefore: null,
    more: null,
    standIn: null,
    latest: null,
    doneGroup: null,
    groupTimer: 0,
    dragged: null,
    pointerX: 0,
    pointerY: 0,
    baseY: 0,
    offsetY: 0,
    frame: 0,
    pressTimer: null,
    touchX: 0,
    touchY: 0,
    dragEndedAt: 0,
    orderBefore: '',
  };
  tasksBindEvents(list);
  function onSync(event) {
    if (!ul.isConnected) {
      document.removeEventListener('perso:coche', onSync);
      return;
    }
    if (event.detail === storageKey && !list.dragged) {
      tasksOrder(list);
      tasksFold(list);
    }
  }
  new MutationObserver((mutations) => {
    tasksOnMutations(list, mutations);
  }).observe(ul, {
    attributes: true,
    attributeFilter: ['class'],
    attributeOldValue: true,
    subtree: true,
  });
  /* ticked or unticked, the row moves to its place after a short delay */
  document.addEventListener('perso:coche', onSync);
  tasksOrder(list);
  tasksFold(list);
  return (latest) => {
    if (latest) list.latest = latest;
    tasksOrder(list);
    tasksFold(list);
  };
}
/**
 * Counts what is left to handle in a theme (ticked items excluded).
 * @param {object} theme
 * @param {object} brief - the day
 * @returns {number|null} null when nothing is left
 */
function countThemeItems(theme, brief) {
  if (theme.id === 'tickets') return theme.questions || null;
  if (theme.id === 'notifications') return theme.problemes || null;
  let count = 0;
  (theme.blocs || []).forEach((block) => {
    if (block.type === 'items')
      block.items.forEach((item) => {
        const itemKey = item.cle || item.id;
        if (isItemDone(itemKey, brief.date)) return;
        if (readStorage('perso:' + brief.date + ':' + itemKey) !== '1') count++;
      });
  });
  return count || null;
}
/**
 * Refreshes the count under each tab. Home also counts items that have no link in the menu.
 * @returns {void}
 */
function updateTabCounts() {
  const brief = briefs[dayIndex];
  brief.themes.forEach((theme, index) => {
    const badge = document.querySelector('#onglets .onglet[data-i="' + index + '"] .compte');
    let count = countThemeItems(theme, brief);
    if (theme.accueil)
      brief.themes.forEach((other) => {
        if (RK_NO_LINK_TABS.indexOf(other.id) >= 0)
          count = (count || 0) + (countThemeItems(other, brief) || 0);
      });
    if (badge) badge.textContent = count || '';
  });
}
/**
 * Shows a theme (wrapping around), keeps the tab bar, the dots and the Home strips in sync and
 * resets the scroll to the top.
 * @param {number} target - theme index, may be -1 or past the end
 * @param {boolean} [noAnim] - keep the scroll position
 * @returns {void}
 */
function goToTheme(target, noAnim) {
  const brief = briefs[dayIndex];
  const count = brief.themes.length;
  target = (target + count) % count;
  const receding = target < themeIndex;
  themeIndex = target;
  writeStorage('perso:theme', brief.themes[target].id);
  try {
    sessionStorage.setItem('perso:onglet', brief.themes[target].id);
  } catch (error) {}
  document.querySelectorAll('.diapo').forEach((slide, position) => {
    slide.classList.toggle('active', position === target);
    slide.classList.toggle('recule', position === target && receding);
  });
  navHydrateSlide(brief, target);
  rkRememberPage();
  document.querySelectorAll('#onglets .onglet').forEach((tab, position) => {
    tab.setAttribute('aria-selected', position === target ? 'true' : 'false');
  });
  const isHome = !!brief.themes[target].accueil;
  document.getElementById('tuiles').classList.toggle('masque', !isHome);
  const journal = document.getElementById('journal');
  if (journal) journal.classList.toggle('masque', !isHome);
  const tabs = document.getElementById('onglets');
  tabs.classList.remove('ouvert');
  const more = tabs.querySelector('.onglet.plus');
  if (more) {
    const hidden = tabs.querySelector('.onglet[aria-selected="true"]:nth-child(n+6)');
    more.classList.toggle('actif', !!hidden);
    more.querySelector('.lib').textContent = hidden
      ? hidden.querySelector('.lib').textContent
      : 'Plus';
  }
  if (typeof rkUpdateActiveTab === 'function' && document.body.classList.contains('rk')) {
    try {
      if (RK_VIEW_STATE !== 'tableau') rkIsBoardView();
      rkUpdateActiveTab(target);
    } catch (error) {}
  }
  const shown = document.querySelector('#scene .diapo.active');
  if (shown && shown.rkRevealPart) shown.rkRevealPart();
  try {
    rkSyncAdminButtons(brief.themes[target].id);
  } catch (error) {}
  if (!noAnim) {
    rkShowScreenTop();
    requestAnimationFrame(rkShowScreenTop);
  }
}
