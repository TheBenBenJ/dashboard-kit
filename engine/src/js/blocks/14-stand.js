const STAND_STORAGE_KEY = 'rk:socle';
const STAND_OPEN_KEY = 'rk:socle-ouvert';
const STAND_SCREEN = '(orientation: landscape)';
const STAND_IDLE_MS = 60000;
const STAND_TICK_MS = 1000;
const STAND_LIT_MS = 4 * 3600000;
const STAND_SWIPE_PX = 70;
const STAND_WALK = [
  [0, 0],
  [3, 1],
  [2, 3],
  [-1, 2],
  [-3, 0],
  [-1, -2],
];
const STAND_BUSY =
  '#rk-lecteur, #rk-feuille, .rk-menu.ouvert, input:focus, textarea:focus, [contenteditable]:focus';
const STAND_FACES = {
  bureau: { label: 'Bureau', build: (view) => buildStandDesk(view) },
  voiture: { label: 'Voiture', build: (view) => buildStandCar(view) },
};
const STAND_CARDS = [
  { key: 'jour', label: 'Journée' },
  { key: 'bourse', label: 'Bourse' },
  { key: 'actu', label: 'Actu' },
  { key: 'musique', label: 'Musique' },
  { key: 'maison', label: 'Maison' },
];
const STAND = { isBound: false, lastInput: 0, settings: null, view: null };
function standSettings() {
  STAND.settings ||= standReadSettings(
    readStorage(STAND_STORAGE_KEY),
    STAND_CARDS.map((card) => card.key)
  );
  return STAND.settings;
}
function standKeepSettings(changes) {
  Object.assign(standSettings(), changes);
  writeLocalStorage(STAND_STORAGE_KEY, JSON.stringify(STAND.settings));
}
function standRememberOpen(isOpen) {
  try {
    if (isOpen) sessionStorage.setItem(STAND_OPEN_KEY, '1');
    else sessionStorage.removeItem(STAND_OPEN_KEY);
  } catch {
  }
}
function standWasOpen() {
  try {
    return sessionStorage.getItem(STAND_OPEN_KEY) === '1';
  } catch {
    return false;
  }
}
function standCanOpen() {
  if (document.hidden || !matchMedia(STAGE_SCREEN).matches) return false;
  if (!standSettings().isAutomatic || document.querySelector(STAND_BUSY)) return false;
  return !liveIsWatched();
}
function standKeepsScreenLit() {
  if (!STAND.isBound || Date.now() - STAND.lastInput > STAND_LIT_MS) return false;
  return !!STAND.view || standCanOpen();
}
function standCreatePoint({ label, text, note }) {
  const point = el('div', 'sk-point');
  point.append(el('span', null, label), el('b', null, text));
  if (note) point.appendChild(el('small', null, note));
  return point;
}
function standSun() {
  return briefs[0]?.meteo_du_lieu?.aujourdhui || {};
}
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
function standClockText(now) {
  return [now.getHours(), now.getMinutes()].map((part) => String(part).padStart(2, '0')).join(':');
}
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
function standOnKey(event) {
  event.stopPropagation();
  if (event.key === 'Escape') standClose();
}
function standChoiceRow({ title, isOn, onChange }) {
  const toggle = rkMiniSwitch({ label: title, on: isOn });
  toggle.onclick = () => {
    const next = !toggle.classList.contains('on');
    toggle.setOn(next);
    onChange(next);
  };
  return rkListRow({ title, trailing: toggle });
}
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
