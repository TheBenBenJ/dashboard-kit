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
const HOME_FETCH_DEFAULT_TRIES = 3;
const HOME_FULL_PERCENT = 100;
const HOME_SCENES_PER_ROW = 6;
const HOME_SCENES_TWO_ABREAST = 4;
const HOME_BATTERIES_ONE_COLUMN = 4;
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
const HOME_OBJECTS = {
  lampe: 'lampe',
  télé: 'tele',
  prise: 'son',
  interrupteur: 'son',
  ventilateur: 'ciel',
  serrure: 'son',
};
const HOME_IDLE_LINE = '';
const HOME_UNREAD_LINE = 'Pas de réponse';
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
function homeComparableName(text) {
  return String(text || '')
    .normalize('NFC')
    .toLowerCase();
}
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
function homeRoomPicto(name) {
  const label = homeComparableName(name);
  return /séjour|salon/.test(label) ? 'rk-canape' : /chambre/.test(label) ? 'rk-lit' : 'accueil';
}
const HOME_ACCESSORY_PICTOS = [
  { pattern: /^lampe/, picto: 'rk-lampadaire' },
  { pattern: /^apple tv/, picto: 'telecommande' },
  { pattern: /^ambilight modes/, picto: 'sparkles' },
  { pattern: /ambilight/, picto: 'rk-aura' },
  { pattern: /chromecast/, picto: 'rk-cast' },
  { pattern: /^clim/, picto: 'vt-clim' },
  { pattern: /^charge/, picto: 'rk-eclair' },
];
function homeAccessoryIcon(accessory) {
  const label = homeComparableName(accessory.libelle || accessory.nom);
  const match = HOME_ACCESSORY_PICTOS.find((entry) => entry.pattern.test(label));
  return match ? match.picto : accessory.picto || 'maison';
}
let RK_BATTERY_STATE = null;
const HOME_LOW_BATTERIES_KEY = 'rk:batteries-faibles';
const HOME_LOW_BATTERIES_SHAPE = 'accueil-batteries';
function rkFetchJson(url, tries) {
  tries = tries || HOME_FETCH_DEFAULT_TRIES;
  return fetch(url, { cache: 'no-store' }).catch((error) => {
    if (tries <= 1) throw error;
    return new Promise((resolve) => {
      setTimeout(resolve, HOME_FETCH_RETRY_DELAY_MS);
    }).then(() => rkFetchJson(url, tries - 1));
  });
}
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
function rkClearBatteryAlerts() {
  document.querySelectorAll('.rk-batt, #rk-batt-carte').forEach((node) => node.remove());
}
function rkPlaceBatteryCard(card) {
  const reference = document.querySelector('.carte.afaire');
  const host = reference ? reference.parentNode : document.getElementById('tuiles');
  if (host) host.insertBefore(card, reference || host.firstChild);
}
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
function batteryIcon(device) {
  return device.type === 'rk-eclair' ? 'rk-batterie12' : device.type;
}
function batterySubtitle(device) {
  let detail = device.detail || '';
  if (device.boitier != null) detail = detail.replace(/^.*?(Boîtier)/, '$1');
  return detail
    .replace(/ · relevé le .*$/, '')
    .replace(/ · relevé /, ' · ')
    .replace(/^Relevé à /, 'À ')
    .replace(/^À la fin de la séance du /, 'Le ');
}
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
function batteryGlowLevel(device) {
  if (device.niveau == null || device.perime) return 0;
  return Math.max(0, Math.min(HOME_FULL_PERCENT, device.niveau)) / HOME_FULL_PERCENT;
}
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
function homeNormalize(text) {
  try {
    return String(text || '').normalize('NFC');
  } catch (error) {
    return String(text || '');
  }
}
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
    reading: null,
    remembered,
    blue: (typeof RK_COLORS !== 'undefined' && RK_COLORS.bleu) || 'var(--rk-bleu)',
  };
}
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
function homeShowUnread(home) {
  Object.keys(home.deviceStates).forEach((name) => {
    home.deviceStates[name](null);
  });
  home.sceneListeners.forEach((listener) => {
    listener(null);
  });
}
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
function homeReadStatesSoon(home) {
  setTimeout(() => {
    homeReadStates(home);
  }, HOME_STATE_REREAD_DELAY_MS);
}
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
function homeSectionTitle(picto, text) {
  const title = el('div', 'maison-titre');
  const icon = el('i');
  icon.appendChild(createIcon(picto));
  title.appendChild(icon);
  title.appendChild(el('b', null, text));
  return title;
}
function homeLaunchButton(label) {
  const button = el('button', 'maison-lancer');
  button.type = 'button';
  button.setAttribute('aria-label', label);
  return button;
}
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
function homeRemember(home, key, state) {
  home.remembered[key] = state;
  try {
    localStorage.setItem('perso:maison:etats', JSON.stringify(home.remembered));
  } catch (error) {}
}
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
  if (pair.suit)
    home.sceneListeners.push((accessories) => {
      if (!accessories && (sw.disabled || home.remembered[key])) return;
      card.classList.toggle('muet', !accessories);
      line.textContent = accessories ? HOME_IDLE_LINE : HOME_UNREAD_LINE;
      if (!accessories) return;
      const names = Object.keys(pair.suit);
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
  if (accessory.redemarrage && accessory.on && accessory.off)
    card.appendChild(homeBuildRebootButton(home, { accessory, key, sw, line: subtitle }));
  card.appendChild(sw);
  home.deviceStates[homeNormalize(accessory.nom)] = (reading) => {
    if (sw.disabled) return;
    if (!reading && (!accessory.hasReader || home.remembered[key])) return;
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
function homeMarkRead(rooms, shortcuts) {
  const readers = shortcuts.filter((meta) => meta.genre === 'etat');
  const read = new Set(readers.map((meta) => homeNormalize(meta.accessoire)));
  Object.values(rooms)
    .flatMap(Object.values)
    .forEach((accessory) => {
      accessory.hasReader = read.has(homeNormalize(accessory.nom));
    });
}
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
  homeMarkRead(grouped.rooms, Object.values(index));
  return grouped;
}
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
function homeShowShortcuts(home, data) {
  home.scenes.textContent = '';
  home.body.textContent = '';
  home.deviceStates = {};
  home.sceneListeners = [];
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
  const settles = [
    rkHoldLoading(scenes, { key: 'maison-raccourcis', guess: [{ tiles: 9 }] }),
    rkHoldLoading(body, { key: 'maison-pieces', guess: [{ tiles: 9, perRow: 3 }] }),
  ];
  const home = homeCreateContext({ scenes, body, info });
  homeLoad(home, false, (isLoaded) => {
    settles.forEach((settle) => settle(isLoaded));
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && card.isConnected && Object.keys(home.deviceStates).length)
      homeReadStates(home);
  });
  return card;
}
const TASKS_VISIBLE_ROWS = 5;
const TASKS_GROUP_REORDER_DELAY_MS = 450;
const TASKS_SETTLE_ANIMATION_MS = 220;
const TASKS_SWAP_ANIMATION_MS = 130;
const TASKS_DROP_ANIMATION_MS = 140;
const TASKS_CLICK_SUPPRESS_MS = 300;
const TASKS_LONG_PRESS_MS = 300;
const TASKS_MOUSE_DRAG_THRESHOLD_PX = 5;
const TASKS_TOUCH_CANCEL_THRESHOLD_PX = 8;
const TASKS_AUTOSCROLL_TOP_EDGE_PX = 130;
const TASKS_AUTOSCROLL_BOTTOM_EDGE_PX = 70;
const TASKS_AUTOSCROLL_BOTTOM_LIST_MARGIN_PX = 20;
const TASKS_AUTOSCROLL_STEP_PX = 7;
const TASKS_ADD_ROW_CLASS = 'tache-nouvelle';
let RK_LAST_SELF_EDIT_MS = 0;
function tasksRows(list) {
  return [].slice.call(list.ul.children).filter((row) => row.dataset.tri);
}
function tasksIsDone(row) {
  return row.classList.contains('fait');
}
function tasksKeys(list) {
  return JSON.stringify(tasksRows(list).map((row) => row.dataset.tri));
}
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
  list.standIn.after(more);
  list.more = more;
}
function tasksClose(list) {
  if (!list.standIn) return;
  list.standIn.replaceWith(list.ul);
  list.standIn = null;
  tasksFold(list);
}
function tasksTarget(list, node) {
  if (node.nodeType !== 1) node = node.parentNode;
  if (node.closest('input,button,a,label,select,textarea')) return null;
  const row = node.closest('li[data-tri]');
  return row && row.parentNode === list.ul && !tasksIsDone(row) ? row : null;
}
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
function tasksBindEvents(list) {
  const { ul } = list;
  ul.addEventListener('dragstart', (event) => {
    event.preventDefault();
  });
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
  document.addEventListener('perso:coche', onSync);
  tasksOrder(list);
  tasksFold(list);
  return (latest) => {
    if (latest) list.latest = latest;
    tasksOrder(list);
    tasksFold(list);
  };
}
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
