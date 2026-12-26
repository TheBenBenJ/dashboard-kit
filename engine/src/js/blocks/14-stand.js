/*
 * The stand: a phone lying on its stand and left alone for a minute becomes one large screen, read
 * from afar. Two faces, one swipe apart: Bureau (14a-stand-desk.js) and Voiture (14b-stand-car.js).
 * The profile menu opens it at once, on a computer too. What it decides is in 14c-stand-rules.js.
 *
 * Declares: rkBindStand, rkOpenStand, standKeepsScreenLit, standCreatePoint.
 */
const STAND_STORAGE_KEY = 'rk:socle';
/** Tells a page that reloads by itself (new version) that the stand was up. */
const STAND_OPEN_KEY = 'rk:socle-ouvert';
const STAND_SCREEN = '(orientation: landscape)';
const STAND_IDLE_MS = 60000;
const STAND_TICK_MS = 1000;
/** Left alone longer than that, the phone may sleep. */
const STAND_LIT_MS = 4 * 3600000;
/** A swipe between the faces: at least that long, and twice as wide as it is high. */
const STAND_SWIPE_PX = 70;
/** Steps, in px, of the slow walk that spares the screen a mark. */
const STAND_WALK = [
  [0, 0],
  [3, 1],
  [2, 3],
  [-1, 2],
  [-3, 0],
  [-1, -2],
];
/** What is in front of the page, or being typed in: the stand waits. */
const STAND_BUSY =
  '#rk-lecteur, #rk-feuille, .rk-menu.ouvert, input:focus, textarea:focus, [contenteditable]:focus';
/** Each face by its key; `build` gives what is shown and what each second changes. */
const STAND_FACES = {
  bureau: { label: 'Bureau', build: (view) => buildStandDesk(view) },
  voiture: { label: 'Voiture', build: (view) => buildStandCar(view) },
};
/** The cards of the desk, in the order of the round. */
const STAND_CARDS = [
  { key: 'jour', label: 'Journée' },
  { key: 'bourse', label: 'Bourse' },
  { key: 'actu', label: 'Actu' },
  { key: 'musique', label: 'Musique' },
  { key: 'maison', label: 'Maison' },
];
/** `view` is the open stand, null when it is down. */
const STAND = { isBound: false, lastInput: 0, settings: null, view: null };

/** @returns {StandSettings} the choices of this device */
function standSettings() {
  STAND.settings ||= standReadSettings(
    readStorage(STAND_STORAGE_KEY),
    STAND_CARDS.map((card) => card.key)
  );
  return STAND.settings;
}

/**
 * Changes some choices, for the next visits too.
 * @param {Partial<StandSettings>} changes
 */
function standKeepSettings(changes) {
  Object.assign(standSettings(), changes);
  writeLocalStorage(STAND_STORAGE_KEY, JSON.stringify(STAND.settings));
}

/** Remembers for this visit whether the stand is up. */
function standRememberOpen(isOpen) {
  try {
    if (isOpen) sessionStorage.setItem(STAND_OPEN_KEY, '1');
    else sessionStorage.removeItem(STAND_OPEN_KEY);
  } catch {
    // storage blocked: after a reload, the stand comes back a minute later
  }
}

/** @returns {boolean} whether the stand was up when the page reloaded */
function standWasOpen() {
  try {
    return sessionStorage.getItem(STAND_OPEN_KEY) === '1';
  } catch {
    return false;
  }
}

/** @returns {boolean} whether the stand would come up by itself on this screen */
function standCanOpen() {
  if (document.hidden || !matchMedia(STAGE_SCREEN).matches) return false;
  if (!standSettings().isAutomatic || document.querySelector(STAND_BUSY)) return false;
  return !liveIsWatched();
}

/** Whether the phone must stay lit: the stand is up, or about to be. */
function standKeepsScreenLit() {
  if (!STAND.isBound || Date.now() - STAND.lastInput > STAND_LIT_MS) return false;
  return !!STAND.view || standCanOpen();
}

/**
 * One subject in large print: what it is, what it says, what goes with it.
 * @param {{ label: string, text: string, note?: string }} point
 * @returns {HTMLElement}
 */
function standCreatePoint({ label, text, note }) {
  const point = el('div', 'sk-point');
  point.append(el('span', null, label), el('b', null, text));
  if (note) point.appendChild(el('small', null, note));
  return point;
}

/** @returns {{ lever?: string, coucher?: string }} the sun of today */
function standSun() {
  return briefs[0]?.meteo_du_lieu?.aujourdhui || {};
}

/**
 * What changes with the minute: the clock, the light, the place of the picture.
 * @param {StandView} view
 * @param {Date} now
 */
function standPaintMinute(view, now) {
  const minute = now.getHours() * 60 + now.getMinutes();
  if (view.minute === minute) return;
  view.minute = minute;
  liveSetText(view.clock, standClockText(now));
  const { isDark, isFaded } = standLight(minute, standSun(), standSettings().face);
  const root = document.documentElement;
  const theme = isDark ? 'dark' : view.theme;
  if (root.dataset.theme !== theme) {
    root.dataset.theme = theme;
    rkSyncThemeColor();
  }
  view.overlay.classList.toggle('sk-faded', isFaded);
  const [x, y] = STAND_WALK[minute % STAND_WALK.length];
  view.stage.style.translate = x + 'px ' + y + 'px';
}

/** @returns {string} « 14:32 », the clock of a screen read from afar */
function standClockText(now) {
  return [now.getHours(), now.getMinutes()].map((part) => String(part).padStart(2, '0')).join(':');
}

/** One second of the stand. */
function standTick() {
  const { view } = STAND;
  if (!view) {
    if (Date.now() - STAND.lastInput >= STAND_IDLE_MS && standCanOpen()) rkOpenStand();
    return;
  }
  if (document.hidden) return;
  const now = new Date();
  standPaintMinute(view, now);
  view.face.tick(now);
}

/**
 * Shows a face; the other one leaves the page, and with it all that it was reading.
 * @param {StandView} view
 * @param {string} key
 */
function standShowFace(view, key) {
  standKeepSettings({ face: key });
  view.faces.update(key);
  view.overlay.dataset.face = key;
  view.choice.replaceChildren();
  view.bar.querySelector('.sk-alert')?.remove();
  view.stage.replaceChildren();
  standHideSky(view);
  view.minute = null;
  view.clock.hidden = false;
  view.face = STAND_FACES[key].build(view);
  standTick();
  view.overlay.focus({ preventScroll: true });
}

/** Left and right go from a face to the other. */
function standBindSwipe(view) {
  let start = null;
  const place = ({ clientX, clientY }) => ({ x: clientX, y: clientY });
  const onStart = ({ touches }) => {
    start = touches.length === 1 ? place(touches[0]) : null;
  };
  const onEnd = ({ changedTouches }) => {
    if (!start) return;
    const end = place(changedTouches[0]);
    const across = end.x - start.x;
    const along = Math.abs(end.y - start.y);
    start = null;
    if (Math.abs(across) < Math.max(STAND_SWIPE_PX, 2 * along)) return;
    const key = across < 0 ? 'voiture' : 'bureau';
    if (key !== standSettings().face) standShowFace(view, key);
  };
  view.overlay.addEventListener('touchstart', onStart, { passive: true });
  view.overlay.addEventListener('touchend', onEnd, { passive: true });
}

/** The keys of the stand never reach the page behind it. */
function standOnKey(event) {
  event.stopPropagation();
  if (event.key === 'Escape') standClose();
}

/**
 * One choice of the sheet.
 * @param {{ title: string, isOn: boolean, onChange: function(boolean): void }} choice
 * @returns {HTMLElement}
 */
function standChoiceRow({ title, isOn, onChange }) {
  const toggle = rkMiniSwitch({ label: title, on: isOn });
  toggle.onclick = () => {
    const next = !toggle.classList.contains('on');
    toggle.setOn(next);
    onChange(next);
  };
  return rkListRow({ title, trailing: toggle });
}

/**
 * The choices of the stand: they belong to this device.
 * @param {HTMLElement} body
 */
function standFillSettings(body) {
  const settings = standSettings();
  const cards = el('ul', 'rk-liste');
  STAND_CARDS.forEach(({ key, label }) => {
    const onChange = (isOn) => {
      const kept = settings.cards.filter((card) => card !== key);
      const chosen = isOn ? [...kept, key] : kept;
      standKeepSettings({
        cards: STAND_CARDS.map((card) => card.key).filter((card) => chosen.includes(card)),
      });
    };
    cards.appendChild(
      standChoiceRow({ title: label, isOn: settings.cards.includes(key), onChange })
    );
  });
  const habits = el('ul', 'rk-liste');
  habits.append(
    standChoiceRow({
      title: 'Alertes de passage',
      isOn: settings.hasAlerts,
      onChange: (hasAlerts) => standKeepSettings({ hasAlerts }),
    }),
    standChoiceRow({
      title: 'S’ouvre après une minute',
      isOn: settings.isAutomatic,
      onChange: (isAutomatic) => standKeepSettings({ isAutomatic }),
    })
  );
  body.append(
    el('h3', 'rk-f-jour', 'Cartes du bureau'),
    el('p', 'note', 'Une autre toutes les 30\u00a0s'),
    cards,
    el('h3', 'rk-f-jour', 'Ouverture et alertes'),
    habits
  );
}

/**
 * The line above the face: which one, its cards, the hour, the choices and the way out.
 * @param {StandView} view
 */
function standBuildBar(view) {
  const choices = Object.entries(STAND_FACES).map(([value, { label }]) => ({ value, label }));
  view.faces = rkMiniSegments(choices, null, (key) => standShowFace(view, key), {
    label: 'Usage du socle',
  });
  view.choice = el('div', 'sk-choice');
  view.clock = el('time', 'sk-hour');
  const settings = rkButton('Régler', {
    onClick: () => {
      rkOpenSheetModal({ title: 'Socle', subtitle: 'Sur cet appareil', fill: standFillSettings });
    },
  });
  view.bar.append(
    view.faces,
    view.choice,
    view.clock,
    settings,
    rkCrossButton('Fermer le socle', standClose)
  );
}

/** Puts the stand over the page, which waits behind it as it was. */
function rkOpenStand() {
  if (STAND.view) return;
  rkCloseMenus();
  const overlay = el('div', 'sk');
  overlay.id = 'socle';
  overlay.tabIndex = -1;
  overlay.setAttribute('role', 'dialog');
  overlay.setAttribute('aria-modal', 'true');
  overlay.setAttribute('aria-label', 'Socle');
  const view = {
    overlay,
    bar: el('div', 'sk-bar'),
    stage: el('div', 'sk-stage'),
    sky: el('div', 'sk-scene'),
    theme: document.documentElement.dataset.theme || 'light',
    say: MUSIC_STATE.say,
    openedAt: Date.now(),
    minute: null,
  };
  STAND.view = view;
  standBuildBar(view);
  view.sky.setAttribute('aria-hidden', 'true');
  overlay.append(view.sky, view.bar, view.stage);
  overlay.addEventListener('keydown', standOnKey);
  standBindSwipe(view);
  document.body.appendChild(overlay);
  document.querySelector('.page').inert = true;
  standRememberOpen(true);
  standShowFace(view, standSettings().face);
}

/** Takes the stand down: the page comes back as it was left. */
function standClose() {
  const { view } = STAND;
  if (!view) return;
  STAND.view = null;
  STAND.lastInput = Date.now();
  view.overlay.remove();
  document.querySelector('.page').inert = false;
  document.documentElement.dataset.theme = view.theme;
  rkSyncThemeColor();
  MUSIC_STATE.say = view.say;
  standRememberOpen(false);
}

/** Watches for a phone left alone on its stand. Called at each drawing of the page, bound once. */
function rkBindStand() {
  if (STAND.isBound || !SYNC_ENABLED) return;
  STAND.isBound = true;
  const note = () => {
    STAND.lastInput = Date.now();
  };
  note();
  STAGE_INPUTS.forEach((name) => {
    window.addEventListener(name, note, { passive: true, capture: true });
  });
  document.addEventListener('visibilitychange', note);
  const screen = matchMedia(STAND_SCREEN);
  screen.addEventListener('change', () => {
    if (!screen.matches) standClose();
  });
  setInterval(standTick, STAND_TICK_MS);
  if (screen.matches && standWasOpen()) rkOpenStand();
}
