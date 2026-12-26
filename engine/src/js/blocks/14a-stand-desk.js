/*
 * The desk face of the stand: one card at a time (Journée, Bourse, Actu, Musique, Maison), the
 * chosen ones taking turns; what just happened passes over the bar for a few seconds.
 *
 * Declares: buildStandDesk. Depends on 14-stand.js, 14c-stand-rules.js and the cards it borrows.
 */
const STAND_ROUND_MS = 30000;
/** A card touched stays that long before the round goes on. */
const STAND_ROUND_REST_MS = 120000;
const STAND_ALERTS_POLL_MS = 60000;
const STAND_ALERT_SHOWN_MS = 9000;
const STAND_BREAK_AFTER_MS = 50 * 60000;
const STAND_BREAK_SHOWN_MS = 5 * 60000;
/** Away from the desk that long: the count of the break starts again. */
const STAND_AWAY_MS = 5 * 60000;
const STAND_ALERT_LABELS = { notification: 'Notification', bourse: 'Bourse', depeche: 'Dépêche' };
/** What each card is made of. */
const STAND_DESK_PAGES = {
  jour: (page, desk) => standBuildDay(page, desk),
  bourse: (page) => buildLiveMarkets(page),
  actu: (page) => buildLiveNews(page),
  musique: (page, desk) => standBuildMusic(page, desk),
  maison: (page) => standBuildHome(page),
};

/**
 * What the day card says beside the clock.
 * @param {Brief} brief
 * @param {Date} now
 * @returns {Array<{ label: string, text: string, note?: string }>}
 */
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

/** @returns {Array<{ date: string, evenements: Array<CalendarEvent> }>} the days of the agenda */
function standAgenda(brief) {
  const blocks = brief.themes.flatMap((theme) => theme.blocs || []);
  return blocks.find((block) => block.type === 'agenda')?.calendrier || [];
}

/**
 * The day at a glance: a clock for the whole room, and what comes next.
 * @param {HTMLElement} page
 * @param {StandDesk} desk
 */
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

/** @returns {Array<Node>} the sky in words, with its small drawing */
function standDescribeSky(sky) {
  if (!sky) return [];
  return [
    createWeatherGlyph(sky.kind, sky.light === 'night'),
    el('b', null, sky.degrees + '°'),
    el('span', null, sky.label),
  ];
}

/** The sky is behind the day card only: the figures of the others need a quiet background. */
function standShowSky({ view, card, sky }) {
  if (card === 'jour' && sky) standPaintSky(view, sky);
  else standHideSky(view);
}

/** The remote, on the whole card. */
function standBuildMusic(page, desk) {
  const card = el('div', 'carte mq-lecteur');
  page.appendChild(rkCard({ className: 'sk-music', noMenu: true, content: card }));
  desk.player = musicStartPlayer(card);
}

/**
 * The room: the lamps of the configuration, the computer and the music, in four large buttons.
 * @param {HTMLElement} page
 */
function standBuildHome(page) {
  const grid = el('div', 'maison-accs sk-home');
  const game = renderGameModeBlock({});
  page.appendChild(grid);
  const settle = rkHoldLoading(grid, { key: 'socle:maison', guess: [{ rows: 2 }] });
  standLoadHome()
    .catch(() => null) // the Mac does not answer: the computer and the music remain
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

/** @returns {HTMLElement} play or pause, without leaving the room's card */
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

/**
 * The accessories of the house, by the shortcuts that drive them.
 * @returns {Promise<StandHouse>}
 */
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

/**
 * The accessories of a list of the configuration, in its order; the unknown ones are left out.
 * @param {StandHouse} house
 * @param {'bureau'|'retour'} list
 * @returns {Array<object>}
 */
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

/**
 * Shows a card, built the first time; the hidden ones stop reading by themselves.
 * @param {StandDesk} desk
 * @param {string} key
 */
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

/** The round of the chosen cards; music only takes its turn while it plays. */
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

/**
 * How an alert is worded.
 * @param {LiveAlert} alert
 * @returns {{ label: string, text: string, note: string }}
 */
function standAlertWords({ genre: kind, titre: title, detail, evenement: event }) {
  const label = STAND_ALERT_LABELS[kind];
  if (!event) return { label, text: title, note: detail };
  const price = event.prix ? formatPrice(event.prix, event.devise) : '';
  return { label, text: liveEventTitle(event), note: price };
}

/** Reads what just happened, once a minute, and queues what is new. */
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
    .catch(() => {}); // no network: the next minute tries again
}

/** Passes the queue, one alert at a time. */
function standPassAlerts(desk) {
  if (Date.now() < desk.alertUntil) return;
  const words = desk.queue.shift();
  desk.banner.hidden = !words;
  if (!words) return;
  desk.banner.replaceChildren(standCreatePoint(words));
  desk.alertUntil = Date.now() + STAND_ALERT_SHOWN_MS;
}

/** After fifty minutes at the desk, suggests a break: one alert, then a line on the day card. */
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
  desk.minute = null; // the day card says it too
}

/**
 * @param {StandView} view
 * @returns {StandFace}
 */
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
  if (cards.includes('musique')) standShowCard(desk, 'musique'); // it says when it plays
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
