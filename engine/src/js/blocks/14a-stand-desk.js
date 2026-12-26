const STAND_ROUND_MS = 30000;
const STAND_ROUND_REST_MS = 120000;
const STAND_ALERTS_POLL_MS = 60000;
const STAND_ALERT_SHOWN_MS = 9000;
const STAND_BREAK_AFTER_MS = 50 * 60000;
const STAND_BREAK_SHOWN_MS = 5 * 60000;
const STAND_AWAY_MS = 5 * 60000;
const STAND_ALERT_LABELS = { notification: 'Notification', bourse: 'Bourse', depeche: 'Dépêche' };
const STAND_DESK_PAGES = {
  jour: (page, desk) => standBuildDay(page, desk),
  bourse: (page) => buildLiveMarkets(page),
  actu: (page) => buildLiveNews(page),
  musique: (page, desk) => standBuildMusic(page, desk),
  maison: (page) => standBuildHome(page),
};
function standDayPoints(brief, now) {
  const points = [];
  const next = standNextAppointment(standAgenda(brief), now);
  if (next)
    points.push({
      label: standWhen(next, now),
      text: next.event.titre,
      note: next.event.depart
        ? 'Départ à ' + rkShortDate(next.event.depart, 'heure')
        : next.event.lieu,
    });
  const task = standNextTask(brief);
  if (task) points.push({ label: 'À faire', text: task.title, note: task.note });
  const energy = (brief.chiffres || []).find((figure) => figure.theme === 'pacing');
  if (energy) points.push({ label: energy.libelle, text: energy.valeur, note: energy.note });
  return points;
}
function standAgenda(brief) {
  const blocks = brief.themes.flatMap((theme) => theme.blocs || []);
  return blocks.find((block) => block.type === 'agenda')?.calendrier || [];
}
function standBuildDay(page, desk) {
  const clock = el('time', 'sk-clock');
  const date = el('p', 'sk-date');
  const sky = el('div', 'sk-sky');
  const side = el('div', 'sk-points');
  const now = el('div', 'sk-now');
  now.append(clock, date, sky);
  page.appendChild(rkCard({ className: 'sk-day', noMenu: true, bare: true, content: [now, side] }));
  desk.drawDay = (moment) => {
    const brief = briefs[0];
    liveSetText(clock, standClockText(moment));
    liveSetText(date, rkShortDate(moment, 'jour'));
    desk.sky = standSkyNow(brief, moment);
    sky.replaceChildren(...standDescribeSky(desk.sky));
    standShowSky(desk);
    const points = standDayPoints(brief, moment);
    if (moment.getTime() < desk.breakUntil) points.splice(2, 1, desk.breakPoint);
    side.replaceChildren(...points.map(standCreatePoint));
    if (!points.length) side.appendChild(rkEmptyState('Rien d’autre aujourd’hui'));
  };
}
function standDescribeSky(sky) {
  if (!sky) return [];
  return [
    createWeatherGlyph(sky.kind, sky.light === 'night'),
    el('b', null, sky.degrees + '°'),
    el('span', null, sky.label),
  ];
}
function standShowSky({ view, card, sky }) {
  if (card === 'jour' && sky) standPaintSky(view, sky);
  else standHideSky(view);
}
function standBuildMusic(page, desk) {
  const card = el('div', 'carte mq-lecteur');
  page.appendChild(rkCard({ className: 'sk-music', noMenu: true, content: card }));
  desk.player = musicStartPlayer(card);
}
function standBuildHome(page) {
  const grid = el('div', 'maison-accs sk-home');
  const game = renderGameModeBlock({});
  page.appendChild(grid);
  const settle = rkHoldLoading(grid, { key: 'socle:maison', guess: [{ rows: 2 }] });
  standLoadHome()
    .catch(() => null)
    .then((house) => {
      settle(!!house);
      const lamps = house ? standFindAccessories(house, 'bureau') : [];
      grid.append(
        ...lamps.map((lamp) => homeBuildAccessoryCard(house.home, lamp)),
        game.querySelector('.maison-acc-carte'),
        standBuildMusicTile()
      );
      page.appendChild(game.querySelector('.note'));
      if (house) homeReadStates(house.home);
    });
}
function standBuildMusicTile() {
  const { card, line } = homeBuildTile({
    picto: 'musique',
    tone: 'son',
    title: 'Musique',
    line: HOME_IDLE_LINE,
  });
  const button = homeLaunchButton('Lecture ou pause');
  const show = (state) => {
    card.classList.toggle('on', !!state?.joue);
    line.textContent = state?.actif ? state.titre : 'Rien en lecture';
  };
  const read = () => musicNowPlaying(false).then(show);
  button.onclick = () => {
    button.disabled = true;
    const action = card.classList.contains('on') ? 'pause' : 'reprendre';
    musicPostAction('command', { action, appareil: musicTargetDevice() })
      .then((answer) => {
        if (!answer.ok) line.textContent = answer.erreur || 'Refusé';
        else setTimeout(read, MUSIC_SETTLED_MS);
        if (answer.ok) card.classList.toggle('on', action === 'reprendre');
      })
      .then(() => {
        button.disabled = false;
      });
  };
  card.appendChild(button);
  read();
  return card;
}
function standLoadHome() {
  return rkFetchJson('/home')
    .then((response) => response.json())
    .then((data) => {
      const { rooms } = homeGroupShortcuts(data);
      const home = homeCreateContext({ scenes: el('div'), body: el('div'), info: el('p') });
      home.read = homeReadNames(data);
      return {
        home,
        accessories: Object.values(rooms).flatMap(Object.values),
        chosen: data.socle || {},
      };
    });
}
function standFindAccessories({ accessories, chosen }, list) {
  return (chosen[list] || [])
    .map((name) => {
      const wanted = homeComparableName(name);
      return accessories.find((accessory) =>
        [accessory.nom, accessory.libelle].map(homeComparableName).includes(wanted)
      );
    })
    .filter(Boolean);
}
function standShowCard(desk, key) {
  if (!desk.pages.has(key)) {
    const page = el('div');
    desk.pages.set(key, page);
    desk.view.stage.appendChild(page);
    STAND_DESK_PAGES[key](page, desk);
    page.classList.add('sk-page');
  }
  desk.pages.forEach((page, other) => {
    page.hidden = other !== key;
  });
  desk.card = key;
  desk.shownAt = Date.now();
  desk.choice.update(key);
  desk.view.clock.hidden = key === 'jour';
  standShowSky(desk);
}
function standTurnRound(desk) {
  const rested = Date.now() - STAND.lastInput > STAND_ROUND_REST_MS;
  const isTouched = STAND.lastInput > desk.view.openedAt && !rested;
  if (isTouched || Date.now() - desk.shownAt < STAND_ROUND_MS) return;
  if (document.getElementById('rk-lecteur')) return;
  const cards = standSettings().cards.filter(
    (key) => key !== 'musique' || desk.player?.current?.joue
  );
  const next = standNextCard(cards, desk.card);
  if (next !== desk.card) standShowCard(desk, next);
}
function standAlertWords({ genre: kind, titre: title, detail, evenement: event }) {
  const label = STAND_ALERT_LABELS[kind];
  if (!event) return { label, text: title, note: detail };
  const price = event.prix ? formatPrice(event.prix, event.devise) : '';
  return { label, text: liveEventTitle(event), note: price };
}
function standReadAlerts(desk) {
  if (!standSettings().hasAlerts || Date.now() - desk.alertsReadAt < STAND_ALERTS_POLL_MS) return;
  desk.alertsReadAt = Date.now();
  fetch('/live/alerts', { cache: 'no-store' })
    .then((response) => (response.ok ? response.json() : { alertes: [] }))
    .then(({ alertes: alerts }) => {
      const since = desk.since / 1000 - RK_SECONDS_PER_MINUTE;
      const fresh = standNewAlerts(alerts, desk.seen, since);
      alerts.forEach((alert) => desk.seen.add(alert.id));
      desk.queue.push(...fresh.map(standAlertWords));
    })
    .catch(() => {});
}
function standPassAlerts(desk) {
  if (Date.now() < desk.alertUntil) return;
  const words = desk.queue.shift();
  desk.banner.hidden = !words;
  if (!words) return;
  desk.banner.replaceChildren(standCreatePoint(words));
  desk.alertUntil = Date.now() + STAND_ALERT_SHOWN_MS;
}
function standWatchBreak(desk) {
  const now = Date.now();
  if (now - desk.tickedAt > STAND_AWAY_MS) desk.breakFrom = now;
  desk.tickedAt = now;
  if (now - desk.breakFrom < STAND_BREAK_AFTER_MS) return;
  desk.breakPoint = {
    label: 'Pause',
    text: 'Un moment de repos ?',
    note: rkDuration((now - desk.breakFrom) / 1000) + ' au bureau',
  };
  desk.queue.push(desk.breakPoint);
  desk.breakUntil = now + STAND_BREAK_SHOWN_MS;
  desk.breakFrom = desk.breakUntil;
  desk.minute = null;
}
function buildStandDesk(view) {
  const desk = {
    view,
    pages: new Map(),
    card: null,
    shownAt: 0,
    since: Date.now(),
    seen: new Set(),
    queue: [],
    alertsReadAt: 0,
    alertUntil: 0,
    breakFrom: Date.now(),
    breakUntil: 0,
    tickedAt: Date.now(),
    minute: null,
    sky: null,
    banner: el('div', 'sk-alert'),
  };
  desk.banner.hidden = true;
  desk.banner.setAttribute('role', 'status');
  desk.banner.onclick = () => {
    desk.alertUntil = 0;
  };
  const choices = STAND_CARDS.map(({ key, label }) => ({ value: key, label }));
  desk.choice = rkMiniSegments(choices, null, (key) => standShowCard(desk, key), {
    label: 'Carte affichée',
  });
  view.choice.appendChild(desk.choice);
  view.bar.appendChild(desk.banner);
  const { cards } = standSettings();
  if (cards.includes('musique')) standShowCard(desk, 'musique');
  standShowCard(desk, cards[0]);
  return {
    tick: (now) => {
      standWatchBreak(desk);
      if (desk.drawDay && desk.minute !== standClockText(now)) {
        desk.minute = standClockText(now);
        desk.drawDay(now);
      }
      standTurnRound(desk);
      standReadAlerts(desk);
      standPassAlerts(desk);
    },
  };
}
