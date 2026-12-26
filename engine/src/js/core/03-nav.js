const WEATHER_CHART_WIDTH = 480;
const WEATHER_CHART_HEIGHT = 96;
const WEATHER_CHART_TOP = 26;
const WEATHER_CHART_BOTTOM = 4;
const WEATHER_CHART_INSET = 12;
const WEATHER_SMOOTH_SELF = 2;
const WEATHER_SMOOTH_TOTAL = 4;
const WEATHER_MIN_SPAN_DEGREES = 2;
const RAIN_BAR_MIN_PERCENT = 10;
const RAIN_BAR_MIN_HEIGHT = 3;
const RAIN_BAR_MAX_HEIGHT = 30;
const PRICE_POLL_MS = 60000;
const RETRY_TICK_MS = 5000;
const PROBE_POLL_MS = 15000;
const STALE_AFTER_MS = 600000;
const NAV_NIGHT_UNTIL_HOUR = 7;
const NAV_NIGHT_FROM_HOUR = 20;
const NAV_SKY_RAIN_PERCENT = 45;
const NAV_SKY_CLOUD_PERCENT = 25;
const NAV_RAIN_LABEL_PERCENT = 20;
const NAV_HEAVY_RAIN_PERCENT = 50;
const NAV_CURVE_MIN_HOURS = 3;
const NAV_HOUR_LABEL_STEP_HOURS = 3;
const NAV_NOW_CLEARANCE_HOURS = 1;
const NAV_DAY_RAIN_PERCENT = 30;
const NAV_DAY_DOTS_MAX = 3;
const NAV_TEMP_LABEL_LIFT = 7;
const NAV_MINUTES_PER_HOUR = 60;
const NAV_WIDE_WINDOW_MIN_PX = 860;
const NAV_WIDE_CHART_WIDTH_PX = 980;
const NAV_REVEAL_FALLBACK_MS = 600;
const NAV_CRYPTO_FIRST_READ_MS = 800;
const NAV_CRYPTO_AFTER_CLICK_MS = 300;
const NAV_PERCENT = 100;
const NAV_CLOCK_HOURS_END_INDEX = 2;
const NAV_CLOCK_MINUTES_START_INDEX = 3;
const NAV_TV_MATCH_MIN_WORD_CHARS = 4;
const NAV_TASKS_SHOWN = 4;
const NAV_TASK_MAX_CHARS = 80;
const NAV_SCROLL_RESTORE_DELAY_MS = 50;
const NAV_BUSY_AFTER_INPUT_MS = 45000;
const NAV_RETRY_BACKOFF_STEP_MS = 60000;
const NAV_RETRY_BACKOFF_MAX_STEPS = 10;
const NAV_SELF_EDIT_WINDOW_MS = 120000;
const NAV_REFRESH_CLICK_WINDOW_MS = 90000;
const NAV_TODO_RUBRIC_ICONS = {
  freelance: 'freelance',
  finances: 'finances',
  cours: 'finances',
  courses: 'courses',
  sante: 'sante',
  forme: 'forme',
};
const NAV_AGENDA_ICONS = {
  pacing: 'pacing',
  agenda: 'agenda',
  sport: 'foot',
  cardio: 'rk-course',
  muscu: 'rk-halt',
  courses: 'courses',
  budget: 'budget',
};
const NAV_SELF_TITLED_BLOCK_TYPES = [
  'barres',
  'ligne',
  'lignes',
  'aires',
  'tv',
  'papiers',
  'journee',
  'calendrier',
  'allure',
  'anneau',
  'repartition',
  'fourchettes',
  'analyse',
  'match',
  'programme',
  'repas',
  'liste',
  'frise',
  'sortie',
  'activite',
  'records',
  'indice',
  'barres_mois',
  'muscu',
];
const NAV_CRYPTO_IDS = {
  'BTC-EUR': 'bitcoin',
  'ETH-EUR': 'ethereum',
  'LINK-EUR': 'chainlink',
  'SOL-EUR': 'solana',
  'RENDER-USD': 'render-token',
};
function renderTodoSection(brief, tiles) {
  const card = el('section', 'carte afaire');
  const head = el('header');
  const list = el('ul');
  const counter = el('span', 'compte');
  const heading = el('h3');
  heading.appendChild(createIcon('checks'));
  heading.appendChild(document.createTextNode('Rappels'));
  head.appendChild(heading);
  head.appendChild(counter);
  card.appendChild(head);
  card.appendChild(list);
  const progress = el('div', 'afaire-prog');
  progress.appendChild(el('i'));
  head.appendChild(progress);
  const todo = { brief, list, counter, progress };
  (brief.tuiles || []).forEach((tile) => {
    const li = navBuildTodoRow(todo, tile);
    if (li) list.appendChild(li);
  });
  rkSetupTaskList(list, 'perso:ordre:afaire', {
    title: 'Rappels',
    frames: ['afaire'],
    dayDrop: reminderTileDrop(brief),
  });
  navTodoRecount(todo);
  tiles.appendChild(card);
}
function navTodoItemKey(brief, tile) {
  let key = null;
  brief.themes.forEach((themeEntry) => {
    (themeEntry.blocs || []).forEach((block) => {
      if (block.type === 'items')
        block.items.forEach((item) => {
          if (item.id === tile.ref) key = item.cle || item.id;
        });
    });
  });
  return key;
}
function navTodoStorageKey(brief, tile) {
  const key = navTodoItemKey(brief, tile);
  return key ? 'perso:' + brief.date + ':' + key : null;
}
function navTodoRecount(todo) {
  const { list, counter, progress } = todo;
  const total = list.querySelectorAll('li[data-tri]').length;
  const doneCount = list.querySelectorAll('li[data-tri].fait').length;
  counter.textContent = '';
  counter.appendChild(el('b', null, String(doneCount)));
  counter.appendChild(
    document.createTextNode(
      ' / ' + total + (doneCount === total && total ? ' · tout est fait' : '')
    )
  );
  progress.querySelector('i').style.width = (total ? (doneCount / total) * NAV_PERCENT : 0) + '%';
}
const NAV_TODO_PRIORITIES = {
  haute: { label: 'Urgent', tone: 'rouge' },
  moyenne: { label: 'Cette semaine', tone: 'ambre' },
};
function navBuildTodoRow(todo, tile) {
  const { brief } = todo;
  const itemKey = tile.ref ? navTodoItemKey(brief, tile) : null;
  if (itemKey && isItemDone(itemKey, brief.date)) return null;
  if (reminderIsPostponed(brief, tile)) return null;
  const li = el('li', tile.priorite || 'basse');
  const storageKey = tile.ref ? navTodoStorageKey(brief, tile) : null;
  let checkbox = null;
  let picto = null;
  if (storageKey) {
    checkbox = navTodoAddStoredCheckbox(todo, { li, storageKey, itemKey });
  } else {
    picto = navTodoAddPicto(li, tile);
    if (tile.rappel && SYNC_ENABLED) checkbox = navTodoAddReminderCheckbox(todo, li, tile);
    else checkbox = navTodoAddStandaloneCheckbox(todo, li, tile);
  }
  navTodoApplyLogo(brief, { li, tile, storageKey, checkbox, picto });
  li.appendChild(navTodoRowBody(tile));
  const priority = NAV_TODO_PRIORITIES[tile.priorite];
  if (priority) {
    const status = rkStatusBadge(priority.label, priority.tone);
    status.classList.add('af-prio');
    li.appendChild(status);
  }
  li.onclick = () => navTodoOpen(brief, tile);
  li.dataset.tri = reminderTileKey(brief, tile);
  return li;
}
function navTodoAddStandaloneCheckbox(todo, li, tile) {
  const key =
    'perso:' +
    todo.brief.date +
    ':afaire:' +
    (tile.ref || tile.rappel || tile.cle || tile.titre).slice(0, 160);
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  checkbox.checked = readStorage(key) === '1';
  checkbox.setAttribute('aria-label', 'Marquer comme fait');
  checkbox.onclick = (event) => event.stopPropagation();
  checkbox.onchange = () => {
    writeStorage(key, checkbox.checked ? '1' : null);
    li.classList.toggle('fait', checkbox.checked);
    navTodoRecount(todo);
    document.dispatchEvent(new CustomEvent('perso:coche', { detail: key }));
  };
  function sync() {
    if (!li.isConnected) {
      document.removeEventListener('perso:synchro', sync);
      return;
    }
    checkbox.checked = readStorage(key) === '1';
    li.classList.toggle('fait', checkbox.checked);
    navTodoRecount(todo);
  }
  document.addEventListener('perso:synchro', sync);
  li.classList.toggle('fait', checkbox.checked);
  li.appendChild(checkbox);
  return checkbox;
}
function navTodoAddStoredCheckbox(todo, { li, storageKey, itemKey }) {
  const { brief } = todo;
  const labelEl = el('label');
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  checkbox.checked = readStorage(storageKey) === '1';
  checkbox.setAttribute('aria-label', 'Marquer comme fait');
  labelEl.appendChild(checkbox);
  labelEl.onclick = (event) => {
    event.stopPropagation();
  };
  li.appendChild(labelEl);
  checkbox.onchange = () => {
    writeStorage(storageKey, checkbox.checked ? '1' : null);
    markItemDone(itemKey, checkbox.checked, brief.date);
    li.classList.toggle('fait', checkbox.checked);
    navTodoRecount(todo);
    if (typeof updateTabCounts === 'function') updateTabCounts();
    document.dispatchEvent(new CustomEvent('perso:coche', { detail: storageKey }));
  };
  document.addEventListener('perso:coche', (event) => {
    if (event.detail === storageKey) {
      checkbox.checked = readStorage(storageKey) === '1';
      li.classList.toggle('fait', checkbox.checked);
      navTodoRecount(todo);
    }
  });
  if (checkbox.checked) li.classList.add('fait');
  return checkbox;
}
function navTodoAddPicto(li, tile) {
  const picto = el('i', 'p');
  picto.appendChild(
    createIcon(
      tile.ico ||
        NAV_TODO_RUBRIC_ICONS[(tile.rubrique || '').toLowerCase()] ||
        tile.theme ||
        'activite'
    )
  );
  li.appendChild(picto);
  if (tile.fait) li.classList.add('fait');
  return picto;
}
function navTodoAddReminderCheckbox(todo, li, tile) {
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  checkbox.checked = !!tile.fait;
  checkbox.setAttribute('aria-label', 'Marquer comme fait');
  checkbox.onclick = (event) => {
    event.stopPropagation();
  };
  li.appendChild(checkbox);
  checkbox.onchange = () => {
    navTodoSendReminder(todo, { li, checkbox, tile });
  };
  return checkbox;
}
function navTodoSendReminder(todo, { li, checkbox, tile }) {
  const isDone = checkbox.checked;
  li.classList.toggle('fait', isDone);
  navTodoRecount(todo);
  fetch('/treatments', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rappel: tile.rappel, fait: isDone }),
  })
    .then((response) => {
      if (!response.ok) throw response;
    })
    .catch(() => {
      checkbox.checked = !isDone;
      li.classList.toggle('fait', !isDone);
      navTodoRecount(todo);
    });
}
function navTodoSourceItem(brief, ref) {
  let sourceItem = null;
  brief.themes.forEach((themeEntry) => {
    (themeEntry.blocs || []).forEach((block) => {
      if (block.type === 'items')
        block.items.forEach((item) => {
          if (item.id === ref) sourceItem = item;
        });
    });
  });
  return sourceItem;
}
function navTodoApplyLogo(brief, { li, tile, storageKey, checkbox, picto }) {
  if (typeof rkExtractDomain !== 'function') return;
  const sourceItem = tile.ref ? navTodoSourceItem(brief, tile.ref) : null;
  const logoDomain = sourceItem ? rkExtractDomain(sourceItem) : null;
  li.classList.add('avec-logo');
  if (storageKey) {
    if (logoDomain)
      li.appendChild(rkLogo(logoDomain, (sourceItem && sourceItem.expediteur) || '', 'af'));
    else {
      const fallbackPicto = el('i', 'p');
      fallbackPicto.appendChild(
        createIcon(
          (tile.rubrique || '').toLowerCase() === 'mail' ? 'mail' : tile.theme || 'activite'
        )
      );
      li.appendChild(fallbackPicto);
    }
  } else {
    if (!checkbox) li.insertBefore(el('span', 'rk-af-vide'), picto);
    if (tile.marque) rkApplyBrandBadge(picto, '', { domain: tile.marque });
    else if (!tile.ico)
      rkApplyBrandBadge(picto, (tile.titre || '') + ' ' + (tile.motif || ''), {
        category: /sport/i.test(tile.rubrique || '') ? 'sport' : '',
      });
  }
}
function navTodoRowBody(tile) {
  const textColumn = el('div', 'c');
  textColumn.appendChild(el('b', null, tile.titre));
  const reason = el('span');
  const rubricEm = el('em');
  if ((tile.rubrique || '').toLowerCase() === 'mail') rubricEm.appendChild(createIcon('mail'));
  rubricEm.appendChild(document.createTextNode(tile.rubrique || ''));
  reason.appendChild(rubricEm);
  reason.appendChild(document.createTextNode(tile.motif || ''));
  textColumn.appendChild(reason);
  return textColumn;
}
function navTodoOpen(brief, tile) {
  if (tile.fiche) return openTodoModal(tile);
  const url = tile.ref ? null : safeUrl(tile.lien);
  if (url && !PUBLIE) return window.open(url, '_blank', 'noopener');
  const themePosition = brief.themes.findIndex((themeEntry) => themeEntry.id === tile.theme);
  if (themePosition >= 0) goToTheme(themePosition);
  if (tile.ref) {
    const target = document.getElementById('item-' + tile.ref);
    if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
  } else rkShowScreenTop();
}
function renderBrief(keepTab) {
  const brief = briefs[dayIndex];
  const tabBar = document.getElementById('onglets');
  const scene = document.getElementById('scene');
  const tiles = document.getElementById('tuiles');
  tabBar.textContent = '';
  scene.textContent = '';
  tiles.textContent = '';
  tiles.classList.toggle('liste', !!(brief.tuiles || []).length);
  if ((brief.tuiles || []).length) {
    renderTodoSection(brief, tiles);
  }
  navRenderJournal(brief, tiles);
  navRenderTabBar(brief, tabBar);
  brief.themes.forEach((themeEntry) => {
    navRenderThemeSlide({ theme: themeEntry, scene });
  });
  navShowKeptTab(brief, keepTab);
  navRevealPage();
  navInstallCheckboxPop();
  rkPrepareScreens(brief);
}
function navEnsureJournal() {
  let journal = document.getElementById('journal');
  if (!journal) {
    journal = el('section', 'journal');
    journal.id = 'journal';
    const sceneEl = document.getElementById('scene');
    sceneEl.parentNode.insertBefore(journal, sceneEl);
  }
  return journal;
}
function navRenderJournal(brief, tiles) {
  const journal = navEnsureJournal();
  const tilesEl = document.getElementById('tuiles');
  journal.textContent = '';
  const weekData = brief.semaine || { jours: [] };
  const column = el('div', 'journee hero');
  const day = navDayContext(brief, weekData);
  const weather = weekData.meteo;
  column.dataset.ciel = navSkyOf(weather, day);
  if (weather) column.appendChild(navBuildWeatherCard(weather, weekData, day));
  reminderMarkPostponed(brief);
  const strip = el('div', 'sem');
  const detail = el('div', 'sem-jour');
  let selected = weekData.jours.findIndex((weekDay) => weekDay.auj);
  if (selected < 0) selected = 0;
  const week = { days: weekData.jours, strip, detail, day };
  navFillWeekStrip(week);
  column.appendChild(strip);
  const agenda = el('div', 'carte journee jour-agenda');
  agenda.appendChild(detail);
  navShowDay(week, selected);
  const left = el('div', 'journal-gauche');
  left.appendChild(column);
  journal.appendChild(left);
  const right = el('div', 'journal-droite');
  const tileList = tilesEl || tiles;
  right.appendChild(tileList);
  const weekTasks = brief.taches_semaine;
  if (weekTasks && weekTasks.items && weekTasks.items.length)
    right.appendChild(navBuildWeeklyTasks(brief, weekTasks));
  const hasTasks = right.childElementCount > 1 || tileList.childElementCount > 0;
  (hasTasks ? left : right).appendChild(agenda);
  journal.appendChild(right);
}
function navDayContext(brief, weekData) {
  const now = new Date();
  const clock = ('0' + now.getHours()).slice(-2) + ':' + ('0' + now.getMinutes()).slice(-2);
  const isToday = !!(
    weekData.jours[0] &&
    weekData.jours[0].date ===
      [
        now.getFullYear(),
        ('0' + (now.getMonth() + 1)).slice(-2),
        ('0' + now.getDate()).slice(-2),
      ].join('-')
  );
  const weather = weekData.meteo;
  let current = null;
  const hour = now.getHours();
  const isNight = navIsNight(weather, clock);
  if (weather && isToday && weather.heures && weather.heures.length)
    current = weather.heures.reduce((closest, candidate) =>
      Math.abs(parseInt(candidate.h) - hour) < Math.abs(parseInt(closest.h) - hour)
        ? candidate
        : closest
    );
  return { brief, now, clock, isToday, current, isNight };
}
function navSkyOf(weather, { current, isNight, isToday }) {
  if (!weather) return 'nuage';
  if (isNight && isToday) return 'nuit';
  if (Number.isFinite(current?.p))
    return current.p >= NAV_SKY_RAIN_PERCENT
      ? 'pluie'
      : current.p >= NAV_SKY_CLOUD_PERCENT
        ? 'nuage'
        : 'soleil';
  return /pluie|bruine|averse|orage/.test(weather.libelle)
    ? 'pluie'
    : /couvert|nuageux|brouillard/.test(weather.libelle)
      ? 'nuage'
      : 'soleil';
}
function navIsNight(weather, clock) {
  if (weather && weather.lever && weather.coucher)
    return clock < weather.lever || clock >= weather.coucher;
  const hour = parseInt(clock);
  return hour < NAV_NIGHT_UNTIL_HOUR || hour >= NAV_NIGHT_FROM_HOUR;
}
function navIsDarkHour(weather, hour) {
  if (!weather.lever || !weather.coucher)
    return hour < NAV_NIGHT_UNTIL_HOUR || hour >= NAV_NIGHT_FROM_HOUR;
  return hour < parseInt(weather.lever) || hour > parseInt(weather.coucher);
}
function navBuildWeatherCard(weather, weekData, { current, isNight }) {
  const weatherBox = el('div', 'hm');
  const nowBox = el('div', 'hm-g');
  const iconBox = el('i', 'hm-ico');
  const dark = !!current && isNight;
  const rainy = !!current && current.p >= NAV_SKY_RAIN_PERCENT;
  const labelKind = weatherKindOfLabel(weather.libelle);
  const codeKind = rainy ? weatherKindOfCode(current.code) : null;
  iconBox.appendChild(createWeatherGlyph(codeKind || labelKind, dark));
  nowBox.appendChild(iconBox);
  const textBox = el('div', 'hm-txt');
  textBox.appendChild(navTemperature('b', current ? current.t : weather.tmax));
  const label = weather.libelle.charAt(0).toUpperCase() + weather.libelle.slice(1);
  textBox.appendChild(
    el(
      'strong',
      null,
      label +
        (current && current.p >= NAV_RAIN_LABEL_PERCENT ? ' · ' + current.p + ' % de pluie' : '')
    )
  );
  textBox.appendChild(navBuildPlaceLine(weather));
  nowBox.appendChild(textBox);
  weatherBox.appendChild(nowBox);
  weatherBox.appendChild(navBuildWeatherChips(weather, weekData));
  if (weather.heures && weather.heures.length > NAV_CURVE_MIN_HOURS)
    weatherBox.appendChild(navBuildWeatherChart(weather, current));
  return weatherBox;
}
function navTemperature(tag, value) {
  const box = el(tag, null, String(value));
  box.appendChild(el('sup', null, '°'));
  return box;
}
function navBuildPlaceLine(weather) {
  const line = el('small');
  line.appendChild(el('span', null, weather.ville));
  line.appendChild(el('span', 'hm-max', weather.tmax + '°')).title = 'Maximum du jour';
  line.appendChild(el('span', 'hm-min', weather.tmin + '°')).title = 'Minimum du jour';
  if (weather.mm)
    line.appendChild(el('span', null, String(weather.mm).replace('.', ',') + ' mm attendus'));
  (weather.mentions || []).forEach(({ nom, lien }) => {
    const source = line.appendChild(el('a', null, nom));
    Object.assign(source, { href: safeUrl(lien), target: '_blank', rel: 'noopener' });
  });
  return line;
}
function navWeatherChip(glyph, label, value) {
  const chip = el('span');
  chip.appendChild(glyph);
  chip.appendChild(el('em', null, label));
  chip.appendChild(el('b', null, value));
  return chip;
}
function navBuildWeatherChips(weather, weekData) {
  const chips = el('div', 'hm-chips');
  if (weather.lever) {
    const sunrise = rkShortDate(weather.lever, 'heure');
    const sunset = rkShortDate(weather.coucher, 'heure');
    chips.appendChild(navWeatherChip(createHorizonGlyph(true), 'Lever', sunrise));
    chips.appendChild(navWeatherChip(createHorizonGlyph(false), 'Coucher', sunset));
  }
  const tomorrow = weekData.jours[1] && weekData.jours[1].meteo;
  if (tomorrow)
    chips.appendChild(
      navWeatherChip(
        createWeatherGlyph(weatherKindOfLabel(tomorrow.libelle)),
        'Demain',
        tomorrow.tmax + '°, ' + tomorrow.libelle
      )
    );
  return chips;
}
function navExactTemperature(hour) {
  return hour.t_exact ?? hour.t;
}
function navSmoothTemperature(hours, index) {
  const own = navExactTemperature(hours[index]);
  const before = index ? navExactTemperature(hours[index - 1]) : own;
  const after = index < hours.length - 1 ? navExactTemperature(hours[index + 1]) : own;
  return (before + WEATHER_SMOOTH_SELF * own + after) / WEATHER_SMOOTH_TOTAL;
}
function navWeatherScale(hours) {
  const chartWidth = WEATHER_CHART_WIDTH;
  const chartHeight = WEATHER_CHART_HEIGHT;
  const topPad = WEATHER_CHART_TOP;
  const bottom = WEATHER_CHART_BOTTOM;
  const hourCount = hours.length;
  const temps = hours.map((_, index) => navSmoothTemperature(hours, index));
  const tmin = Math.min(...temps);
  const tmax = Math.max(...temps);
  const middle = (tmin + tmax) / 2;
  const span = Math.max(tmax - tmin, WEATHER_MIN_SPAN_DEGREES);
  return {
    x: (hourIndex) => (hourIndex / (hourCount - 1)) * chartWidth,
    y: (temperature) =>
      topPad +
      (1 / 2 - (temperature - middle) / span) *
        (chartHeight - topPad - bottom - WEATHER_CHART_INSET),
  };
}
function navPercentX(value) {
  return (value / WEATHER_CHART_WIDTH) * NAV_PERCENT + '%';
}
function navPercentY(value) {
  return (value / WEATHER_CHART_HEIGHT) * NAV_PERCENT + '%';
}
function navWeatherCurveDefs() {
  const defs = svg('defs', {});
  const place = {
    gradientUnits: 'userSpaceOnUse',
    x1: 0,
    x2: 0,
    y1: WEATHER_CHART_TOP,
    y2: WEATHER_CHART_HEIGHT - WEATHER_CHART_BOTTOM,
  };
  const add = (id, from, to) =>
    defs.appendChild(weatherGradient({ id, type: 'linearGradient', from, to, place }));
  add('hm-chaud', 'var(--mt-chaud)', 'var(--mt-froid)');
  add('hm-voile', 'rgba(255, 255, 255, 0.34)', 'rgba(255, 255, 255, 0)');
  return defs;
}
function navWeatherCurveSvg(hours, scale, currentIndex) {
  const floor = WEATHER_CHART_HEIGHT - WEATHER_CHART_BOTTOM;
  const svgEl = svg('svg', {
    viewBox: '0 0 ' + WEATHER_CHART_WIDTH + ' ' + WEATHER_CHART_HEIGHT,
    class: 'hm-courbe',
    preserveAspectRatio: 'none',
  });
  svgEl.appendChild(navWeatherCurveDefs());
  const points = hours.map((_, i) => ({
    x: scale.x(i),
    y: scale.y(navSmoothTemperature(hours, i)),
  }));
  const curve = rkSmoothPath(points);
  const area = curve + ' L' + WEATHER_CHART_WIDTH + ',' + floor + ' L0,' + floor + 'Z';
  svgEl.appendChild(svg('path', { d: area, class: 'aire' }));
  const past = currentIndex > 0 ? scale.x(currentIndex) : 0;
  const addLine = (cls, from, to) => {
    const clip = svg('clipPath', { id: 'hm-' + cls });
    clip.appendChild(
      svg('rect', { x: from, width: Math.max(0, to - from), y: 0, height: WEATHER_CHART_HEIGHT })
    );
    svgEl.appendChild(clip);
    const attrs = { d: curve, class: 'trait ' + cls, 'clip-path': 'url(#hm-' + cls + ')' };
    svgEl.appendChild(svg('path', attrs));
  };
  addLine('passe', 0, past);
  addLine('suite', past, WEATHER_CHART_WIDTH);
  return svgEl;
}
function navAddRainBar(graph, hour, hourX) {
  const height =
    hour.p >= RAIN_BAR_MIN_PERCENT
      ? Math.max(RAIN_BAR_MIN_HEIGHT, (hour.p / NAV_PERCENT) * RAIN_BAR_MAX_HEIGHT)
      : 0;
  if (!height) return;
  const rainBar = el('i', 'hm-pluie' + (hour.p >= NAV_HEAVY_RAIN_PERCENT ? ' forte' : ''));
  rainBar.style.left = navPercentX(hourX);
  rainBar.style.bottom = navPercentY(WEATHER_CHART_BOTTOM);
  rainBar.style.height = navPercentY(height);
  graph.appendChild(rainBar);
}
function navAddHourLabels(graph, hour, { hourX, tempY, cls, showTemp, dark }) {
  const hourBox = el('span', 'hm-h ' + cls);
  hourBox.style.left = navPercentX(hourX);
  const kind = weatherKindOfCode(hour.code);
  if (kind) hourBox.appendChild(createWeatherGlyph(kind, dark));
  hourBox.appendChild(el('small', null, parseInt(hour.h) + ' h'));
  graph.appendChild(hourBox);
  if (!showTemp) return;
  const tempLabel = el('b', 'hm-t ' + cls, hour.t + '°');
  tempLabel.style.left = navPercentX(hourX);
  tempLabel.style.top = navPercentY(tempY - NAV_TEMP_LABEL_LIFT);
  graph.appendChild(tempLabel);
}
function navAddWeatherHourMarks(graph, weather, scale, currentIndex) {
  const hours = weather.heures;
  const lastIndex = hours.length - 1;
  hours.forEach((hour, i) => {
    navAddRainBar(graph, hour, scale.x(i));
    const hourNumber = parseInt(hour.h);
    const isStep = hourNumber % NAV_HOUR_LABEL_STEP_HOURS === 0;
    if (!isStep && i !== lastIndex) return;
    const edge = i === 0 ? 'debut' : i === lastIndex ? 'fin' : '';
    const isMinor = !edge && hourNumber % (2 * NAV_HOUR_LABEL_STEP_HOURS) !== 0;
    navAddHourLabels(graph, hour, {
      hourX: scale.x(i),
      tempY: scale.y(navSmoothTemperature(hours, i)),
      cls: edge + (isMinor ? ' mi' : '') + (i < currentIndex ? ' passe' : ''),
      showTemp: currentIndex < 0 || Math.abs(i - currentIndex) > NAV_NOW_CLEARANCE_HOURS,
      dark: navIsDarkHour(weather, hourNumber),
    });
  });
}
function navAddNowMark(graph, { x, y, temperature }) {
  const line = el('i', 'hm-fil');
  line.style.left = navPercentX(x);
  line.style.top = navPercentY(y);
  line.style.bottom = navPercentY(WEATHER_CHART_BOTTOM);
  const dot = el('i', 'hm-point');
  const bubble = el('b', 'hm-bulle', temperature + '°');
  [dot, bubble].forEach((mark) => {
    mark.style.left = navPercentX(x);
    mark.style.top = navPercentY(y);
  });
  graph.append(line, dot, bubble);
}
function navBuildWeatherChart(weather, current) {
  const hours = weather.heures;
  const scale = navWeatherScale(hours);
  const currentIndex = current ? hours.indexOf(current) : -1;
  const box = el('div', 'hm-graph');
  const plot = el('div', 'hm-trace');
  plot.appendChild(navWeatherCurveSvg(hours, scale, currentIndex));
  navAddWeatherHourMarks(plot, weather, scale, currentIndex);
  if (current)
    navAddNowMark(plot, {
      x: scale.x(currentIndex),
      y: scale.y(navSmoothTemperature(hours, currentIndex)),
      temperature: current.t,
    });
  box.appendChild(plot);
  return box;
}
function navDayForecast(forecast) {
  const box = el('span', 'jm');
  box.appendChild(createWeatherGlyph(weatherKindOfLabel(forecast.libelle)));
  const temperatures = el('span', 'jm-t');
  temperatures.appendChild(el('strong', null, forecast.tmax + '°'));
  temperatures.appendChild(el('em', null, forecast.tmin + '°'));
  box.appendChild(temperatures);
  const rainText = forecast.pluie >= NAV_DAY_RAIN_PERCENT ? forecast.pluie + ' %' : '';
  box.appendChild(el('span', 'jm-p', rainText));
  return box;
}
function navFillWeekStrip(week) {
  week.days.forEach((weekDay, k) => {
    const button = el('button', 'jd' + (weekDay.auj ? ' auj' : ''));
    button.appendChild(el('small', null, weekDay.auj ? 'auj.' : weekDay.jour));
    button.appendChild(el('b', null, String(weekDay.num)));
    if (weekDay.meteo) button.appendChild(navDayForecast(weekDay.meteo));
    const dots = el('span', 'jd-pts');
    weekDay.marques.slice(0, NAV_DAY_DOTS_MAX).forEach(() => {
      dots.appendChild(el('i'));
    });
    button.appendChild(dots);
    button.title = weekDay.marques.length
      ? weekDay.marques.map((agendaMark) => agendaMark.titre).join(' · ')
      : 'Rien de prévu';
    button.onclick = () => {
      navShowDay(week, k);
    };
    week.strip.appendChild(button);
  });
}
function navPickMarks(weekDay) {
  return (weekDay.marques || []).filter((agendaMark, i) => {
    if (!/^📺/.test(agendaMark.titre || '')) return true;
    const words = (agendaMark.titre || '')
      .toLowerCase()
      .replace(/^📺\s*/, '')
      .split(/[^a-zà-ÿ0-9]+/)
      .filter((word) => word.length >= NAV_TV_MATCH_MIN_WORD_CHARS);
    return !(weekDay.marques || []).some(
      (other, otherIndex) =>
        otherIndex !== i &&
        !/^📺/.test(other.titre || '') &&
        other.heure === agendaMark.heure &&
        words.some((word) => (other.titre || '').toLowerCase().indexOf(word) >= 0)
    );
  });
}
function navShowDay(week, position) {
  const { days, strip, detail, day } = week;
  strip.querySelectorAll('.jd').forEach((button, i) => {
    button.setAttribute('aria-pressed', i === position ? 'true' : 'false');
  });
  detail.textContent = '';
  const weekDay = days[position];
  if (!weekDay) return;
  const marks = navPickMarks(weekDay);
  const rest = navUpcomingRows(days, position, day);
  const upcoming = el('ol', 'ja-suite');
  if (marks.length) navRenderDayMarks(week, { weekDay, position, marks, rest, upcoming });
  else navRenderEmptyDay(detail, { weekDay, rest, upcoming });
  rest.forEach((li) => {
    upcoming.appendChild(li);
  });
  detail.appendChild(upcoming);
}
function navUpcomingRows(days, position, day) {
  const rest = [];
  days.slice(position + 1).forEach((nextDay) => {
    navPickMarks(nextDay).forEach((agendaMark) => {
      rest.push(
        navBuildAgendaRow({
          agendaMark,
          weekDay: nextDay,
          prefix: nextDay === days[1] ? 'Demain' : pacingUpdate(rkShortDate(nextDay.date)),
          day,
        })
      );
    });
  });
  return rest;
}
function navMarkCount(count) {
  const markCount = el('em');
  markCount.appendChild(el('b', null, String(count)));
  markCount.appendChild(document.createTextNode(count > 1 ? ' repères' : ' repère'));
  return markCount;
}
function navRenderDayMarks(week, { weekDay, position, marks, rest, upcoming }) {
  const { detail, day } = week;
  const ol = el('ol');
  const h3 = el('h3');
  h3.appendChild(
    el(
      'span',
      null,
      rkShortDate(weekDay.date, 'jour') +
        (weekDay.auj ? ' · aujourd’hui' : position === 1 ? ' · demain' : '')
    )
  );
  h3.appendChild(navMarkCount(marks.length));
  detail.appendChild(h3);
  marks.forEach((agendaMark) => {
    const rowEl = navBuildAgendaRow({ agendaMark, weekDay, day });
    rowEl.dataset.tri = agendaMark.titre;
    ol.appendChild(rowEl);
  });
  detail.appendChild(ol);
  rkSetupTaskList(ol, 'perso:ordre:jour:' + weekDay.date, {
    title: rkShortDate(weekDay.date, 'jour'),
    frames: ['jour-agenda', 'sem-jour'],
    dayDrop: reminderMarkDrop(day.brief, marks),
  });
  if (rest.length) {
    const restItem = el('li', 'ja-tete');
    const restHeading = el('h3');
    const restList = el('ol');
    restHeading.appendChild(el('span', null, 'À venir'));
    restHeading.appendChild(navMarkCount(rest.length));
    restItem.appendChild(restHeading);
    restList.appendChild(rest.shift());
    restItem.appendChild(restList);
    upcoming.appendChild(restItem);
  }
}
function navRenderEmptyDay(detail, { weekDay, rest, upcoming }) {
  detail.appendChild(
    el(
      'h3',
      null,
      (weekDay.auj
        ? "Rien de fixé aujourd'hui"
        : 'Rien de fixé ' + weekDay.nom + ' ' + weekDay.num) + ' · à venir'
    )
  );
  upcoming.classList.add('seule');
  if (!rest.length) upcoming.appendChild(rkEmptyState('Semaine libre.', 'li'));
}
function navBuildAgendaRow({ agendaMark, weekDay, prefix, day }) {
  const { now, clock, isToday } = day;
  const tv = /^📺\s*/.test(agendaMark.titre || '');
  const mark = tv
    ? Object.assign({}, agendaMark, {
        titre: (agendaMark.titre || '').replace(/^📺\s*/, ''),
        cat: agendaMark.cat || 'sport',
      })
    : agendaMark;
  const past =
    weekDay.auj && isToday && mark.heure && mark.heure < clock && !(mark.fin && mark.fin > clock);
  const timeText = mark.heure ? rkShortDate(mark.heure, 'heure') : '';
  const labelText = prefix ? prefix + (timeText ? ' · ' + timeText : '') : timeText;
  const li = el(
    'li',
    'pt ' +
      (mark.cat || '') +
      (past ? ' passe' : '') +
      (mark.fait ? ' fait' : '') +
      (labelText ? '' : ' sans-h') +
      (tv ? ' tele' : '')
  );
  const timeEl = el('time', null, labelText);
  li.appendChild(timeEl);
  const picEl = el('i', 'pic');
  picEl.appendChild(
    createIcon(tv ? 'rk-tele' : mark.ico || NAV_AGENDA_ICONS[mark.cat] || 'activite')
  );
  li.appendChild(picEl);
  if (typeof rkApplyBrandBadge === 'function')
    rkApplyBrandBadge(picEl, (mark.titre || '') + ' ' + (mark.detail || ''), {
      category: mark.cat,
    });
  const textColumn = el('div');
  textColumn.appendChild(el('b', null, mark.titre));
  if (tv && !mark.detail) textColumn.appendChild(el('span', null, 'À la télé, dans ton agenda'));
  if (mark.detail) textColumn.appendChild(el('span', null, mark.detail));
  if (mark.heure && weekDay.auj && isToday && mark.heure > clock) {
    const minutes =
      parseInt(mark.heure.slice(0, NAV_CLOCK_HOURS_END_INDEX)) * NAV_MINUTES_PER_HOUR +
      parseInt(mark.heure.slice(NAV_CLOCK_MINUTES_START_INDEX)) -
      (now.getHours() * NAV_MINUTES_PER_HOUR + now.getMinutes());
    timeEl.appendChild(el('em', 'dans', 'dans ' + rkMinutes(minutes)));
  }
  li.appendChild(textColumn);
  navBindAgendaRowLink({ li, agendaMark: mark, brief: day.brief });
  return li;
}
function navBindAgendaRowLink({ li, agendaMark, brief }) {
  if (agendaMark.tache) {
    li.classList.add('lien');
    rkMakeFocusableAction(li, () => reminderOpenSheet(brief, agendaMark.tache));
  } else if (agendaMark.lien) {
    li.classList.add('lien');
    const routeLink = el('span', 'itin');
    routeLink.appendChild(createIcon('navigation'));
    routeLink.appendChild(document.createTextNode('Itinéraire'));
    li.querySelector('time').appendChild(routeLink);
    rkMakeFocusableAction(li, () => {
      window.open(agendaMark.lien, '_blank', 'noopener');
    });
    li.setAttribute('aria-label', (agendaMark.titre || '') + ' : itinéraire');
  } else if (agendaMark.theme) {
    li.classList.add('lien');
    rkMakeFocusableAction(li, () => {
      const themePosition = brief.themes.findIndex(
        (themeEntry) => themeEntry.id === agendaMark.theme
      );
      if (themePosition >= 0) {
        goToTheme(themePosition);
        rkShowScreenTop();
      }
    });
  }
}
function navBuildWeeklyTasks(brief, weekTasks) {
  const tasksCard = el('div', 'carte afaire taches');
  const header = el('header');
  header.appendChild(el('h3', null, 'Tâches'));
  const counter = el('span', 'compte');
  header.appendChild(counter);
  tasksCard.appendChild(header);
  tasksCard.appendChild(el('div', 'sous-sem', weekTasks.libelle));
  const list = el('ul');
  const tasks = {
    brief,
    week: weekTasks,
    card: tasksCard,
    counter,
    list,
    sortTasks: null,
    noteText: null,
  };
  weekTasks.items.forEach((task) => {
    list.appendChild(navTaskRow(tasks, task));
  });
  if (SYNC_ENABLED) list.appendChild(navTaskAddRow(tasks));
  tasksCard.appendChild(list);
  tasks.sortTasks = rkSetupTaskList(list, 'perso:ordre:semaine', {
    title: 'Tâches',
    frames: ['afaire taches'],
    visibleRows: NAV_TASKS_SHOWN,
    dayDrop: reminderTaskDrop(brief, weekTasks.items),
  });
  navTasksUpdateCount(tasks);
  return tasksCard;
}
function navTasksUpdateCount(tasks) {
  const { week: weekTasks, counter } = tasks;
  let tickedCount = 0;
  weekTasks.items.forEach((task) => {
    if (task.fait || readStorage('perso:tache:' + weekTasks.semaine + ':' + task.cle) === '1')
      tickedCount++;
  });
  counter.textContent = '';
  counter.appendChild(el('b', null, String(tickedCount)));
  counter.appendChild(document.createTextNode(' / ' + weekTasks.items.length));
}
function navTaskNote(tasks, message) {
  if (!tasks.noteText) {
    if (!message) return;
    tasks.noteText = el('div', 'note');
    tasks.noteText.setAttribute('role', 'status');
    tasks.card.appendChild(tasks.noteText);
  }
  tasks.noteText.textContent = message;
  tasks.noteText.hidden = !message;
}
function navTaskSend(url, body) {
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then(
    (response) =>
      response
        .json()
        .catch(() => ({}))
        .then((answer) => {
          if (!response.ok) throw new Error(answer.erreur || 'refusé par le serveur');
          RK_LAST_SELF_EDIT_MS = Date.now();
          return answer;
        }),
    () => {
      throw new Error('serveur injoignable');
    }
  );
}
function navTaskSubtitle(task, done) {
  if (task.auto) return task.note || '';
  return done ? '' : task.sous || '';
}
function navTaskRow(tasks, task) {
  const weekTasks = tasks.week;
  const li = el('li');
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  const taskKey = 'perso:tache:' + weekTasks.semaine + ':' + task.cle;
  checkbox.checked = !!task.fait || readStorage(taskKey) === '1';
  if (task.auto || task.pending) {
    checkbox.disabled = true;
  }
  li.classList.toggle('fait', checkbox.checked);
  const textColumn = el('div', 'c');
  const subtitleEl = el('em', null, navTaskSubtitle(task, checkbox.checked));
  checkbox.onchange = () => {
    navTaskToggle(tasks, { task, li, checkbox, subtitleEl, storageKey: taskKey });
  };
  li.appendChild(checkbox);
  textColumn.appendChild(el('b', null, task.libelle));
  textColumn.appendChild(subtitleEl);
  li.appendChild(textColumn);
  if (task.liste) li.appendChild(reminderListButton(tasks.brief, task));
  if (task.supprimable && SYNC_ENABLED && !task.pending) {
    const removed = rkCrossButton('Supprimer ' + task.libelle, (event) => {
      navTaskRemove(tasks, { task, li }, event);
    });
    li.appendChild(removed);
  }
  li.onclick = (event) => {
    if (event.target !== checkbox && !checkbox.disabled) {
      checkbox.checked = !checkbox.checked;
      checkbox.onchange();
    }
  };
  li.dataset.tri = task.cle || 'nouvelle';
  return li;
}
function navTaskToggle(tasks, { task, li, checkbox, subtitleEl, storageKey: taskKey }) {
  const { brief, week: weekTasks } = tasks;
  const done = checkbox.checked;
  writeStorage(taskKey, done ? '1' : null);
  li.classList.toggle('fait', done);
  subtitleEl.textContent = navTaskSubtitle(task, done);
  navTasksUpdateCount(tasks);
  navTaskNote(tasks, '');
  if (SYNC_ENABLED)
    navTaskSend('/tick', {
      cle: 'tache:' + weekTasks.semaine + ':' + task.cle,
      date: brief.date,
      fait: done,
    }).catch((error) => {
      if (checkbox.checked !== done) return;
      checkbox.checked = !done;
      writeStorage(taskKey, done ? null : '1');
      li.classList.toggle('fait', !done);
      subtitleEl.textContent = navTaskSubtitle(task, !done);
      navTasksUpdateCount(tasks);
      navTaskNote(tasks, 'Coche pas enregistrée : ' + error.message + '.');
    });
}
function navTaskRemove(tasks, { task, li }, event) {
  const { week: weekTasks, list } = tasks;
  event.stopPropagation();
  const position = weekTasks.items.indexOf(task);
  const after = li.nextSibling;
  if (position >= 0) weekTasks.items.splice(position, 1);
  li.remove();
  navTasksUpdateCount(tasks);
  navTaskNote(tasks, '');
  if (tasks.sortTasks) tasks.sortTasks();
  navTaskSend('/tasks', { action: 'supprimer', cle: task.cle }).catch((error) => {
    if (weekTasks.items.indexOf(task) < 0)
      weekTasks.items.splice(Math.max(0, Math.min(position, weekTasks.items.length)), 0, task);
    list.insertBefore(li, after && after.parentNode === list ? after : null);
    navTasksUpdateCount(tasks);
    if (tasks.sortTasks) tasks.sortTasks();
    navTaskNote(tasks, '« ' + task.libelle + ' » pas supprimée : ' + error.message + '.');
  });
}
function navTaskAddRow(tasks) {
  const row = el('li', TASKS_ADD_ROW_CLASS);
  const form = el('form');
  const sign = el('span', 'signe', '+');
  sign.setAttribute('aria-hidden', 'true');
  const input = el('input');
  input.type = 'text';
  input.placeholder = 'Nouvelle tâche';
  input.maxLength = NAV_TASK_MAX_CHARS;
  input.autocomplete = 'off';
  input.setAttribute('aria-label', 'Nouvelle tâche');
  const recurring = { checked: false };
  const options = el('div', 'options');
  options.appendChild(
    rkMiniSegments(
      [
        { value: 'non', label: 'Cette semaine' },
        { value: 'oui', label: 'Chaque semaine' },
      ],
      'non',
      (choice) => {
        recurring.checked = choice === 'oui';
      },
      { label: 'Fréquence' }
    )
  );
  options.appendChild(rkButton('Ajouter', { primary: true, type: 'submit' }));
  form.onsubmit = (event) => {
    navTaskSubmit(tasks, { input, recurring }, event);
  };
  [sign, input, options].forEach((part) => {
    form.appendChild(part);
  });
  row.appendChild(form);
  navTaskAddBindOpening({ row, input, options });
  return row;
}
function navTaskAddBindOpening({ row, input, options }) {
  const setOpen = (open) => {
    options.hidden = !open;
    document.removeEventListener('pointerdown', closeIfLeft);
    if (open) document.addEventListener('pointerdown', closeIfLeft);
  };
  function closeIfLeft(event) {
    if (!row.contains(event.target) && !input.value.trim()) setOpen(false);
  }
  options.hidden = true;
  input.onfocus = () => setOpen(true);
  row.onclick = (event) => {
    if (!options.contains(event.target)) input.focus();
  };
  row.addEventListener('focusout', (event) => {
    if (event.relatedTarget) closeIfLeft({ target: event.relatedTarget });
  });
  row.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    input.value = '';
    input.blur();
    setOpen(false);
  });
}
function navTaskSubmit(tasks, { input, recurring }, event) {
  const { week: weekTasks, list } = tasks;
  event.preventDefault();
  const typedLabel = input.value.trim();
  if (!typedLabel) return;
  const task = {
    cle: '',
    libelle: typedLabel.slice(0, NAV_TASK_MAX_CHARS),
    fait: false,
    auto: false,
    supprimable: false,
    ponctuelle: !recurring.checked,
    pending: true,
  };
  const li = navTaskRow(tasks, task);
  weekTasks.items.push(task);
  list.appendChild(li);
  input.value = '';
  navTaskNote(tasks, '');
  navTasksUpdateCount(tasks);
  if (tasks.sortTasks) tasks.sortTasks(li);
  navTaskSend('/tasks', {
    action: 'ajouter',
    libelle: typedLabel,
    chaque_semaine: recurring.checked,
    semaine: weekTasks.semaine,
  })
    .then((answer) => {
      navTaskAdded(tasks, { task, li }, answer);
    })
    .catch((error) => {
      const position = weekTasks.items.indexOf(task);
      if (position >= 0) weekTasks.items.splice(position, 1);
      li.remove();
      navTasksUpdateCount(tasks);
      if (tasks.sortTasks) tasks.sortTasks();
      if (!input.value) input.value = typedLabel;
      navTaskNote(tasks, '« ' + typedLabel + ' » pas ajoutée : ' + error.message + '.');
    });
}
function navTaskAdded(tasks, { task, li }, answer) {
  const { list } = tasks;
  const saved = answer.tache || {};
  if (!(saved.cle || answer.cle)) {
    location.reload();
    return;
  }
  task.cle = saved.cle || answer.cle;
  task.libelle = saved.libelle || task.libelle;
  task.ponctuelle = !!saved.ponctuelle;
  if (task.ponctuelle) task.echeance = null;
  task.supprimable = saved.supprimable !== false;
  delete task.pending;
  if (li.parentNode === list) {
    const row = navTaskRow(tasks, task);
    list.replaceChild(row, li);
    if (tasks.sortTasks) tasks.sortTasks(row);
  }
}
function navRenderTabBar(brief, tabBar) {
  const brandMark = el('div', 'marque');
  brandMark.appendChild(el('b', null, 'Dashboard perso'));
  brandMark.appendChild(el('span', null, brief.jour_libelle || brief.date));
  tabBar.appendChild(brandMark);
  window.BRIEF_COURANT = brief;
  brief._betIndex = null;
  brief._tvMatchIndex = null;
  brief.themes.forEach((themeEntry, i) => {
    const tab = el('button', 'onglet');
    tab.appendChild(createIcon(themeEntry.id === 'maison' ? 'telecommande' : themeEntry.id));
    tab.appendChild(el('span', 'lib', themeEntry.titre));
    tab.dataset.i = i;
    tab.setAttribute('role', 'tab');
    tab.appendChild(el('span', 'compte'));
    tab.onclick = () => {
      goToTheme(i);
    };
    tabBar.appendChild(tab);
  });
  navAddMoreTab(tabBar);
}
function navAddMoreTab(tabBar) {
  const plus = el('button', 'onglet plus');
  plus.appendChild(createIcon('plus'));
  plus.appendChild(el('span', 'lib', 'Plus'));
  plus.setAttribute('aria-haspopup', 'true');
  plus.onclick = () => {
    tabBar.classList.toggle('ouvert');
  };
  tabBar.appendChild(plus);
  document.addEventListener('click', (clickEvent) => {
    if (!tabBar.contains(clickEvent.target)) tabBar.classList.remove('ouvert');
  });
}
function navRenderThemeSlide({ theme: themeEntry, scene }) {
  const slide = el('section', 'diapo');
  if (!themeEntry.accueil) slide.dataset.rub = themeEntry.id;
  scene.appendChild(slide);
}
function navBuildSlideBlock(brief, block) {
  const wrapper = el('div', 'bloc');
  wrapper.dataset.type = block.type;
  if (block.masque_rubrique) {
    wrapper.classList.add('masque');
    return wrapper;
  }
  if (block.titre && NAV_SELF_TITLED_BLOCK_TYPES.indexOf(block.type) < 0 && !block.defilement)
    wrapper.appendChild(el('h3', null, block.titre));
  const renderer = BLOCK_RENDERERS[block.type];
  if (renderer) {
    CHART_FULL_WIDTH =
      block.type !== 'deux' && window.innerWidth > NAV_WIDE_WINDOW_MIN_PX
        ? NAV_WIDE_CHART_WIDTH_PX
        : 0;
    try {
      wrapper.appendChild(renderer(block, brief));
    } catch (error) {
      wrapper.appendChild(el('div', 'carte vide', 'Bloc illisible : ' + error.message));
    }
    CHART_FULL_WIDTH = 0;
  }
  return wrapper;
}
function navShowKeptTab(brief, keepTab) {
  const keptIndex = keepTab
    ? brief.themes.findIndex((themeEntry) => themeEntry.id === keepTab)
    : -1;
  goToTheme(keptIndex >= 0 ? keptIndex : 0, true);
  updateTabCounts();
  try {
    rkPostRender(brief);
  } catch (hookError) {
    console.error(hookError);
    if (!document.documentElement.classList.contains('rk-pret')) {
      if (window.__rkReportBootError) window.__rkReportBootError(hookError, 'rkPostRender');
      throw hookError;
    }
  }
}
function navRevealPage() {
  const htmlRoot = document.documentElement;
  if (htmlRoot.classList.contains('rk-pret')) return;
  let done = false;
  function show() {
    if (done) return;
    done = true;
    htmlRoot.classList.add('rk-pret');
  }
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(show);
    setTimeout(show, NAV_REVEAL_FALLBACK_MS);
  } else show();
}
function navInstallCheckboxPop() {
  if (window.__rkPop) return;
  window.__rkPop = 1;
  document.addEventListener(
    'change',
    (event) => {
      const target = event.target;
      if (!target || target.type !== 'checkbox') return;
      target.classList.remove('rk-pop');
      void target.offsetWidth;
      target.classList.add('rk-pop');
    },
    true
  );
}
function currentTabId() {
  return ((briefs[dayIndex] || { themes: [] }).themes[themeIndex] || {}).id;
}
function initLiveSync() {
  navRestoreSavedScroll();
  if (SYNC_ENABLED) navStartLiveRefresh();
  navStartCryptoPrices();
}
function navRestoreSavedScroll() {
  try {
    const savedScrollY = sessionStorage.getItem('perso:scroll');
    if (savedScrollY) {
      sessionStorage.removeItem('perso:scroll');
      setTimeout(() => {
        window.scrollTo(0, +savedScrollY);
      }, NAV_SCROLL_RESTORE_DELAY_MS);
    }
  } catch (storageError) {}
}
function navStartLiveRefresh() {
  const live = {
    version: null,
    waiting: false,
    inProgress: false,
    last: Date.now(),
    failures: 0,
    nextTry: 0,
    templateVersion: (document.querySelector('meta[name="gabarit"]') || {}).content || '',
  };
  navTrackActivity(live);
  const probe = () => {
    navLiveProbe(live);
  };
  window.rkProbe = probe;
  probe();
  setInterval(probe, PROBE_POLL_MS);
  setInterval(() => {
    if (
      live.waiting &&
      Date.now() >= live.nextTry &&
      !navLiveIsBusy(live) &&
      (live.waiting === true || document.hidden || Date.now() - live.last > STALE_AFTER_MS)
    )
      navLiveApply(live);
  }, RETRY_TICK_MS);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && live.waiting) navLiveApply(live);
  });
}
function navTrackActivity(live) {
  ['pointerdown', 'keydown', 'touchstart', 'wheel'].forEach((eventType) => {
    document.addEventListener(
      eventType,
      () => {
        live.last = Date.now();
      },
      { passive: true, capture: true }
    );
  });
  window.addEventListener(
    'scroll',
    () => {
      live.last = Date.now();
    },
    { passive: true }
  );
}
function navLiveIsBusy(live) {
  const focused = document.activeElement;
  if (focused && /^(INPUT|TEXTAREA|SELECT)$/.test(focused.tagName)) return true;
  if (
    document.querySelector(
      '.rk-menu.ouvert,.carte.lien.ouvert,details[open],#rk-feuille,#rk-lecteur'
    )
  )
    return true;
  return !document.hidden && Date.now() - live.last < NAV_BUSY_AFTER_INPUT_MS;
}
function navLiveRemember() {
  try {
    sessionStorage.setItem('perso:scroll', String(window.scrollY));
  } catch (storageError) {}
}
function navLiveApply(live) {
  if (live.inProgress) return;
  live.inProgress = true;
  const isShell = document.documentElement.dataset.shell === '1';
  const request = isShell
    ? fetch('/brief-data.json', { cache: 'no-store' })
        .then((dataResponse) => {
          if (!dataResponse.ok) throw new Error('HTTP ' + dataResponse.status);
          return dataResponse.json();
        })
        .then((data) => {
          navLiveApplyData(live, data);
        })
    : fetch('/', { cache: 'no-store' })
        .then((pageResponse) => pageResponse.text())
        .then((html) => {
          navLiveApplyPage(live, html);
        });
  request
    .catch(() => {
      live.failures += 1;
      live.nextTry =
        Date.now() +
        NAV_RETRY_BACKOFF_STEP_MS * Math.min(live.failures, NAV_RETRY_BACKOFF_MAX_STEPS);
    })
    .then(() => {
      live.inProgress = false;
    });
}
function navLiveApplyPage(live, html) {
  const fetchedTemplateVersion =
    (html.match(/<meta name="gabarit" content="([^"]*)"/) || [])[1] || '';
  if (
    fetchedTemplateVersion &&
    live.templateVersion &&
    live.templateVersion.indexOf('__') < 0 &&
    fetchedTemplateVersion !== live.templateVersion
  ) {
    navLiveRemember();
    location.reload();
    return;
  }
  const dataOpenTag = '<script type="application/json" id="data">';
  const dataStart = html.indexOf(dataOpenTag);
  const dataEnd = dataStart < 0 ? -1 : html.indexOf('</' + 'script>', dataStart);
  if (dataStart < 0 || dataEnd < 0) throw new Error('données introuvables');
  navLiveApplyData(live, JSON.parse(html.slice(dataStart + dataOpenTag.length, dataEnd)));
}
function navRedraw(tabId) {
  const previousScrollY = window.scrollY;
  RK_QUIET_REFRESH = true;
  try {
    renderBrief(tabId);
  } finally {
    RK_QUIET_REFRESH = false;
  }
  window.scrollTo(0, previousScrollY);
}
function navLiveApplyData(live, data) {
  const keptTab = currentTabId();
  const shownDate = (briefs[dayIndex] || {}).date;
  const alreadyThere = data.briefs.find((fetchedBrief) => fetchedBrief.date === shownDate) ||
    data.briefs[0] || { themes: [] };
  if (
    keptTab &&
    keptTab !== 'accueil' &&
    !alreadyThere.themes.some((fetchedTheme) => fetchedTheme.id === keptTab)
  ) {
    live.waiting = false;
    return;
  }
  data.briefs.forEach((fetchedBrief) => {
    fetchedBrief.themes.unshift({ id: 'accueil', titre: 'Accueil', accueil: true, blocs: [] });
  });
  const wasLast = dayIndex === 0;
  briefs = data.briefs;
  const sameDayIndex = briefs.findIndex((fetchedBrief) => fetchedBrief.date === shownDate);
  dayIndex = wasLast || sameDayIndex < 0 ? 0 : sameDayIndex;
  navRedraw(keptTab);
  live.waiting = false;
  live.failures = 0;
}
function navLiveProbe(live) {
  fetch('/status', { cache: 'no-store' })
    .then((stateResponse) => stateResponse.json())
    .then((serverState) => {
      if (
        serverState.gabarit &&
        live.templateVersion &&
        live.templateVersion.indexOf('__') < 0 &&
        serverState.gabarit !== live.templateVersion &&
        !navLiveIsBusy(live)
      ) {
        navLiveRemember();
        location.reload();
        return;
      }
      if (live.version == null) live.version = serverState.version;
      else if (serverState.version !== live.version) {
        live.version = serverState.version;
        live.waiting =
          live.waiting === true || Date.now() - RK_LAST_SELF_EDIT_MS > NAV_SELF_EDIT_WINDOW_MS
            ? true
            : 'self';
        if (
          window.RK_AWAIT_UPDATE &&
          Date.now() - window.RK_AWAIT_UPDATE < NAV_REFRESH_CLICK_WINDOW_MS
        ) {
          window.RK_AWAIT_UPDATE = 0;
          live.waiting = true;
          navLiveApply(live);
        }
      }
    })
    .catch(() => {});
}
function navStartCryptoPrices() {
  setTimeout(navRefreshCryptoPrices, NAV_CRYPTO_FIRST_READ_MS);
  setInterval(navRefreshCryptoPrices, PRICE_POLL_MS);
  document.addEventListener(
    'click',
    () => {
      setTimeout(navRefreshCryptoPrices, NAV_CRYPTO_AFTER_CLICK_MS);
    },
    true
  );
}
function navRefreshCryptoPrices() {
  const cards = [].slice
    .call(document.querySelectorAll('.cote[data-sym], .cote-ligne[data-sym]'))
    .filter((quoteCard) => NAV_CRYPTO_IDS[quoteCard.dataset.sym]);
  if (!cards.length) return;
  const ids = Object.keys(NAV_CRYPTO_IDS)
    .map((symbol) => NAV_CRYPTO_IDS[symbol])
    .join(',');
  fetch(
    'https://api.coingecko.com/api/v3/simple/price?ids=' +
      ids +
      '&vs_currencies=eur,usd&include_24hr_change=true'
  )
    .then((response) => response.json())
    .then((data) => {
      cards.forEach((quoteCard) => {
        navUpdateCryptoCard(quoteCard, data);
      });
    })
    .catch(() => {});
}
function navUpdateCryptoCard(quoteCard, data) {
  const quote = data[NAV_CRYPTO_IDS[quoteCard.dataset.sym]];
  if (!quote) return;
  const usd = quoteCard.dataset.devise === 'USD';
  const price = usd ? quote.usd : quote.eur;
  const change = usd ? quote.usd_24h_change : quote.eur_24h_change;
  if (price == null) return;
  const priceEl = quoteCard.querySelector('.prix');
  if (priceEl) {
    const text = formatPrice(price, usd ? 'USD' : 'EUR');
    if (priceEl.textContent !== text) {
      priceEl.textContent = text;
      priceEl.classList.remove('flash');
      void priceEl.offsetWidth;
      priceEl.classList.add('flash');
    }
  }
  const dayRow = quoteCard.querySelector('.lignes.ligne-jour');
  if (dayRow && change != null) {
    const oldVariation = dayRow.querySelector('.var');
    if (oldVariation) oldVariation.replaceWith(formatVariation(change));
    const label = dayRow.querySelector('span:not(.var)');
    if (label) label.textContent = '24 h';
  }
  const nameEl = quoteCard.querySelector('.nom');
  if (nameEl && !nameEl.querySelector('.live')) {
    const live = rkStatusBadge('direct');
    live.classList.add('live');
    nameEl.appendChild(live);
  }
  quoteCard.classList.add('en-direct');
  quoteCard.title = 'Cours CoinGecko en direct, mis à jour chaque minute';
}
