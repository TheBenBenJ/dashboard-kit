// Navigation and the brief screen: renderBrief paints the selected brief (header, to-do card,
// weather, week strip, tiles, tabs), currentTabId reads the open tab, initLiveSync polls the local
// data and the crypto prices. Exports (globals): renderBrief, renderTodoSection, currentTabId,
// initLiveSync. Depends on the page template (briefs, dayIndex, themeIndex), on
// core/00-dom-utils.js (el, createIcon, readStorage, writeStorage, markItemDone) and on
// core/02-components.js.

/** Viewbox width of the weather curve (units of the SVG, not pixels). */
const WEATHER_CHART_WIDTH = 480;
/** Viewbox height of the weather curve. */
const WEATHER_CHART_HEIGHT = 96;
/** Empty band above the weather curve, where the temperature labels sit, in viewbox units. */
const WEATHER_CHART_TOP = 26;
/** Empty band below the weather curve, in viewbox units: the rain bars stand on its top. */
const WEATHER_CHART_BOTTOM = 4;
/** Space between the lowest temperature and the chart baseline, in viewbox units. */
const WEATHER_CHART_INSET = 12;
/** Weights of an hour and of its neighbours in the drawn curve, which irons out the forecast's jitter. */
const WEATHER_SMOOTH_SELF = 2;
const WEATHER_SMOOTH_TOTAL = 4;
/** Least range of temperatures filling the band, in °C: a day that hardly changes stays calm. */
const WEATHER_MIN_SPAN_DEGREES = 2;
/** Rain bars appear from this probability of rain, in percent. */
const RAIN_BAR_MIN_PERCENT = 10;
/** Smallest and tallest rain bar, in viewbox units; the tallest is for 100 %. */
const RAIN_BAR_MIN_HEIGHT = 3;
const RAIN_BAR_MAX_HEIGHT = 30;
/** Delay between two crypto price reads, in milliseconds (the source updates each minute). */
const PRICE_POLL_MS = 60000;
/** A refresh that is still waiting after this delay is retried, in milliseconds. */
const RETRY_TICK_MS = 5000;
/** Delay between two polls of the server's state (`/status`), in milliseconds. */
const PROBE_POLL_MS = 15000;
/** After this delay without a read, the data counts as stale, in milliseconds. */
const STALE_AFTER_MS = 600000;

/** Without sunrise and sunset: night before this hour, and from NAV_NIGHT_FROM_HOUR on. */
const NAV_NIGHT_UNTIL_HOUR = 7;
const NAV_NIGHT_FROM_HOUR = 20;
/** Rain probability (percent) of the current hour from which the sky is rainy, then cloudy. */
const NAV_SKY_RAIN_PERCENT = 45;
const NAV_SKY_CLOUD_PERCENT = 25;
/** Rain probability (percent) from which the weather label names it. */
const NAV_RAIN_LABEL_PERCENT = 20;
/** Rain probability (percent) from which a rain bar is drawn as heavy. */
const NAV_HEAVY_RAIN_PERCENT = 50;
/** The weather curve is drawn only with more hours than this. */
const NAV_CURVE_MIN_HOURS = 3;
/** One hour mark every this many hours; on a phone, the stylesheet keeps one in two. */
const NAV_HOUR_LABEL_STEP_HOURS = 3;
/** No temperature label this close to the current hour, whose bubble takes the place (hours). */
const NAV_NOW_CLEARANCE_HOURS = 1;
/** Rain probability (percent) from which a day of the strip shows it. */
const NAV_DAY_RAIN_PERCENT = 30;
/** At most this many dots for the events of a day of the strip. */
const NAV_DAY_DOTS_MAX = 3;
/** Lift of a temperature label above its point, in viewbox units. */
const NAV_TEMP_LABEL_LIFT = 7;
/** Minutes in an hour, for the « dans 1 h 05 » countdown. */
const NAV_MINUTES_PER_HOUR = 60;
/** Charts take the full slide width from this window width on, in pixels. */
const NAV_WIDE_WINDOW_MIN_PX = 860;
/** Width given to the full-width charts on a wide window, in pixels. */
const NAV_WIDE_CHART_WIDTH_PX = 980;
/** The page is revealed after this delay at the latest, even if the fonts still load (ms). */
const NAV_REVEAL_FALLBACK_MS = 600;
/** First crypto price read after the start, in milliseconds. */
const NAV_CRYPTO_FIRST_READ_MS = 800;
/** Crypto price read after any click (a tab switch can show quote cards), in milliseconds. */
const NAV_CRYPTO_AFTER_CLICK_MS = 300;
/** Factor that turns a ratio into a CSS percentage. */
const NAV_PERCENT = 100;
/** End of the hours and start of the minutes inside an `HH:MM` clock time, in characters. */
const NAV_CLOCK_HOURS_END_INDEX = 2;
const NAV_CLOCK_MINUTES_START_INDEX = 3;
/** A TV watchlist mark repeats a match card when they share a word of this many letters or more. */
const NAV_TV_MATCH_MIN_WORD_CHARS = 4;
/** Tasks of the week shown in their card; the whole list opens in a sheet. */
const NAV_TASKS_SHOWN = 4;
/** Longest weekly task label, in characters: the field's limit and the cut of the sent text. */
const NAV_TASK_MAX_CHARS = 80;
/** Delay before the scroll position saved for a reload is put back, in milliseconds. */
const NAV_SCROLL_RESTORE_DELAY_MS = 50;
/** The user counts as busy for this long after an interaction, in milliseconds. */
const NAV_BUSY_AFTER_INPUT_MS = 45000;
/** A failed refresh retries after this delay times the number of failures, in milliseconds. */
const NAV_RETRY_BACKOFF_STEP_MS = 60000;
/** The retry delay stops growing after this many failures. */
const NAV_RETRY_BACKOFF_MAX_STEPS = 10;
/** A new version this long after the page's own last edit is not that edit's, in milliseconds. */
const NAV_SELF_EDIT_WINDOW_MS = 120000;
/** A new version within this delay of an « Actualiser » click is applied at once, in ms. */
const NAV_REFRESH_CLICK_WINDOW_MS = 90000;
/** Icon of a to-do line that has none of its own, by lower-cased rubric (`rubrique`). */
const NAV_TODO_RUBRIC_ICONS = {
  freelance: 'freelance',
  finances: 'finances',
  cours: 'finances',
  courses: 'courses',
  sante: 'sante',
  forme: 'forme',
};
/** Icon of an agenda line that has none of its own, by category (`cat`). */
const NAV_AGENDA_ICONS = {
  pacing: 'pacing',
  agenda: 'agenda',
  sport: 'foot',
  cardio: 'rk-course',
  muscu: 'rk-halt',
  courses: 'courses',
  budget: 'budget',
};
/** Block types that draw their own title: the slide does not add an h3 above them. */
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
/** CoinGecko ids of the quote cards priced live, by card symbol (`data-sym`). */
const NAV_CRYPTO_IDS = {
  'BTC-EUR': 'bitcoin',
  'ETH-EUR': 'ethereum',
  'LINK-EUR': 'chainlink',
  'SOL-EUR': 'solana',
  'RENDER-USD': 'render-token',
};

/**
 * The « Rappels » card: the items that wait for the user, ticked from here and counted on the
 * card header. Items already done on this brief are left out.
 *
 * @param {Brief} brief
 * @param {HTMLElement} tiles - the tiles container the card is appended to
 */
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

/**
 * The key (`cle`, else `id`) of the brief item a to-do line points to (`ref`), so that a tick
 * here and a tick in the item's block are the same memory.
 *
 * @param {Brief} brief
 * @param {Object} tile - the to-do line (`tuiles` entry)
 * @returns {string|null} the last matching item's key, or null
 */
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

/**
 * The localStorage key of a to-do line's tick, scoped to the brief's day.
 *
 * @param {Brief} brief
 * @param {Object} tile - the to-do line
 * @returns {string|null} null when the line points to no known item
 */
function navTodoStorageKey(brief, tile) {
  const key = navTodoItemKey(brief, tile);
  return key ? 'perso:' + brief.date + ':' + key : null;
}

/**
 * Rewrites the « n / total » counter and the progress bar of the card, after any tick.
 *
 * @param {{list: HTMLElement, counter: HTMLElement, progress: HTMLElement}} todo
 */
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

/* the priorities worth a word; plain information says nothing */
const NAV_TODO_PRIORITIES = {
  haute: { label: 'Urgent', tone: 'rouge' },
  moyenne: { label: 'Cette semaine', tone: 'ambre' },
};
/**
 * One line of the « Rappels » card, or null when its item was already done on an earlier brief.
 * The pieces go in the order the stylesheet expects: tick or picto, logo, text, priority.
 *
 * @param {{brief: Brief, list: HTMLElement}} todo
 * @param {Object} tile - the to-do line (`tuiles` entry)
 * @returns {HTMLLIElement|null}
 */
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

/** A standalone alert has its own daily tick, shared with the user's other devices. */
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

/**
 * The tick of a line that points to a brief item: kept in localStorage and on the server, and
 * redrawn when the same item is ticked elsewhere (event `perso:coche`).
 *
 * @param {{brief: Brief, list: HTMLElement}} todo
 * @param {{li: HTMLLIElement, storageKey: string, itemKey: string}} row
 * @returns {HTMLInputElement}
 */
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

/**
 * The picto of a line without a stored tick: its own icon, else its rubric's, else its theme's.
 *
 * @param {HTMLLIElement} li
 * @param {Object} tile - the to-do line
 * @returns {HTMLElement} the picto, which the brand badge may restyle afterwards
 */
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

/**
 * The tick of a treatment reminder: it writes to traitements.json through the server, and can be
 * unticked the same day.
 *
 * @param {{list: HTMLElement}} todo
 * @param {HTMLLIElement} li
 * @param {Object} tile - the to-do line, with its `rappel` key
 * @returns {HTMLInputElement}
 */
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

/**
 * Sends a reminder tick to the server; a refusal puts the tick back as it was.
 *
 * @param {{list: HTMLElement}} todo
 * @param {{li: HTMLLIElement, checkbox: HTMLInputElement, tile: Object}} row
 */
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

/**
 * The last brief item whose id is `ref`, the source of a to-do line (for its sender's logo).
 *
 * @param {Brief} brief
 * @param {string} ref
 * @returns {Object|null}
 */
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

/**
 * The brand logo of a line: the sender's logo for an item line, else a brand badge on the picto.
 * Skipped when the brand helpers of the blocks are not loaded.
 *
 * @param {Brief} brief
 * @param {{li: HTMLLIElement, tile: Object, storageKey: string|null,
 *   checkbox: HTMLInputElement|null, picto: HTMLElement|null}} row
 */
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

/**
 * The text of a line: its title, then its rubric (with a mail icon for mails) and its reason.
 *
 * @param {Object} tile - the to-do line
 * @returns {HTMLDivElement}
 */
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

/**
 * Opens what a line is about: its sheet when it has one, else the outside page where it is dealt
 * with (`lien`, e.g. Gmail's spam folder) when it points to no item of the brief, else its theme,
 * scrolled to its item.
 *
 * @param {Brief} brief
 * @param {Object} tile - the to-do line
 * @returns {*} what openTodoModal returns, for a line with a sheet
 */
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

/**
 * Paints the whole brief screen for the selected day (`briefs[dayIndex]`): the to-do card, the
 * journal, the tab bar, the slides and the home view. Everything is rebuilt from the data on each
 * call, so a tab switch or a refresh is one call.
 *
 * @param {string} [keepTab] - id of a theme to stay on, when it still exists in the new data
 */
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

/**
 * The `#journal` section above the slides, created on the first render and reused after.
 *
 * @returns {HTMLElement}
 */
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

/**
 * Whether the card of the week's tasks is shown: here, once there is one to do.
 *
 * @param {Object} [weekTasks] - the week's tasks (`taches_semaine`)
 * @returns {boolean}
 */
function navShowsWeeklyTasks(weekTasks) {
  return Boolean(weekTasks?.items?.length);
}

/**
 * The home journal: on the left the weather and week card, the day's agenda and the key figures;
 * on the right the tiles and the week's tasks, or the agenda when there are none.
 *
 * @param {Brief} brief
 * @param {HTMLElement} tiles - the tiles container, the fallback when `#tuiles` is missing
 */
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
  // today's agenda in its own box, outside the weather card
  navShowDay(week, selected);
  const left = el('div', 'journal-gauche');
  left.appendChild(column);
  journal.appendChild(left);
  const right = el('div', 'journal-droite');
  const tileList = tilesEl || tiles;
  right.appendChild(tileList);
  const weekTasks = brief.taches_semaine;
  if (navShowsWeeklyTasks(weekTasks)) right.appendChild(navBuildWeeklyTasks(brief, weekTasks));
  // with nothing to do, the agenda sits beside the weather: no empty column
  const hasTasks = right.childElementCount > 1 || tileList.childElementCount > 0;
  (hasTasks ? left : right).appendChild(agenda);
  journal.appendChild(right);
}

/**
 * The clock facts the journal reads: now, whether the week starts today, the forecast hour
 * closest to now and whether it is night.
 *
 * @param {Brief} brief
 * @param {Object} weekData - the brief's week (`semaine`)
 * @returns {{brief: Brief, now: Date, clock: string, isToday: boolean, current: Object|null,
 *   isNight: boolean}}
 */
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
      Math.abs(parseInt(candidate.h, 10) - hour) < Math.abs(parseInt(closest.h, 10) - hour)
        ? candidate
        : closest
    );
  return { brief, now, clock, isToday, current, isNight };
}

/**
 * The sky of the weather card (`data-ciel`, read by the stylesheet): night, else the current
 * hour's rain, else the day's label (some services give no chance of rain).
 *
 * @param {Object} [weather] - the week's weather (`meteo`)
 * @param {{current: Object|null, isNight: boolean, isToday: boolean}} day
 * @returns {string} `nuit`, `pluie`, `nuage` or `soleil`
 */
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

/**
 * Whether a time of today falls between sunset and sunrise, to the minute.
 *
 * @param {Object} [weather] - the week's weather (`meteo`), with `lever` and `coucher` (HH:MM)
 * @param {string} clock - HH:MM
 * @returns {boolean}
 */
function navIsNight(weather, clock) {
  if (weather && weather.lever && weather.coucher)
    return clock < weather.lever || clock >= weather.coucher;
  const hour = parseInt(clock, 10);
  return hour < NAV_NIGHT_UNTIL_HOUR || hour >= NAV_NIGHT_FROM_HOUR;
}

/**
 * Whether an hour of today falls between sunset and sunrise.
 *
 * @param {Object} weather - the week's weather (`meteo`), with `lever` and `coucher`
 * @param {number} hour - 0 to 23
 * @returns {boolean}
 */
function navIsDarkHour(weather, hour) {
  if (!weather.lever || !weather.coucher)
    return hour < NAV_NIGHT_UNTIL_HOUR || hour >= NAV_NIGHT_FROM_HOUR;
  return hour < parseInt(weather.lever, 10) || hour > parseInt(weather.coucher, 10);
}

/**
 * The weather card: the current temperature and label, the sun and tomorrow chips, and the
 * hourly curve when there are enough hours.
 *
 * @param {Object} weather - the week's weather (`meteo`)
 * @param {Object} weekData - the brief's week (`semaine`)
 * @param {{current: Object|null, isNight: boolean}} day
 * @returns {HTMLDivElement}
 */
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

/**
 * A temperature whose degree sign is its own element, so that the stylesheet lightens it.
 *
 * @param {string} tag
 * @param {number} value - in °C
 * @returns {HTMLElement}
 */
function navTemperature(tag, value) {
  const box = el(tag, null, String(value));
  box.appendChild(el('sup', null, '°'));
  return box;
}

/**
 * The line under the label: city, highest and lowest temperatures, expected rain, then the
 * service when it asks to be named.
 *
 * @param {Object} weather - the week's weather (`meteo`)
 * @returns {HTMLElement}
 */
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

/**
 * One line of the chips column: a drawing, a quiet label and a value.
 *
 * @param {Element} glyph
 * @param {string} label
 * @param {string} value
 * @returns {HTMLElement}
 */
function navWeatherChip(glyph, label, value) {
  const chip = el('span');
  chip.appendChild(glyph);
  chip.appendChild(el('em', null, label));
  chip.appendChild(el('b', null, value));
  return chip;
}

/**
 * The chips beside the weather: sunrise and sunset, then tomorrow's forecast.
 *
 * @param {Object} weather - the week's weather (`meteo`)
 * @param {Object} weekData - the brief's week (`semaine`)
 * @returns {HTMLDivElement}
 */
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

/**
 * The temperature of an hour to the tenth: whole degrees alone would draw steps. A forecast kept
 * from before the tenths only has whole degrees.
 *
 * @param {Object} hour - one forecast hour (`heures` entry)
 * @returns {number} in °C
 */
function navExactTemperature(hour) {
  return hour.t_exact ?? hour.t;
}

/**
 * The temperature drawn for an hour, averaged with its neighbours for an even curve (the labels
 * keep the forecast value, in whole degrees).
 *
 * @param {Object[]} hours - the forecast hours (`heures`)
 * @param {number} index
 * @returns {number} in °C
 */
function navSmoothTemperature(hours, index) {
  const own = navExactTemperature(hours[index]);
  const before = index ? navExactTemperature(hours[index - 1]) : own;
  const after = index < hours.length - 1 ? navExactTemperature(hours[index + 1]) : own;
  return (before + WEATHER_SMOOTH_SELF * own + after) / WEATHER_SMOOTH_TOTAL;
}

/**
 * The viewbox position of an hour (x, by index) and of a temperature (y) on the weather curve; a
 * flat day sits in the middle of the band.
 *
 * @param {Object[]} hours - the forecast hours (`heures`)
 * @returns {{x: function(number): number, y: function(number): number}}
 */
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

/**
 * A viewbox abscissa as a percentage of the chart width, so that the HTML overlays follow the SVG
 * when it stretches.
 *
 * @param {number} value - an abscissa, in viewbox units
 * @returns {string} a CSS percentage
 */
function navPercentX(value) {
  return (value / WEATHER_CHART_WIDTH) * NAV_PERCENT + '%';
}

/**
 * A viewbox ordinate as a percentage of the chart height, so that the HTML overlays follow the SVG
 * when it stretches.
 *
 * @param {number} value - an ordinate, in viewbox units
 * @returns {string} a CSS percentage
 */
function navPercentY(value) {
  return (value / WEATHER_CHART_HEIGHT) * NAV_PERCENT + '%';
}

/**
 * The gradients of the curve: the line from warm (top) to cold (bottom), the area fading out.
 *
 * @returns {SVGElement}
 */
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

/**
 * The SVG of the weather curve: the filled area and the smooth line, quieter before the current
 * hour.
 *
 * @param {Object[]} hours - the forecast hours (`heures`)
 * @param {{x: function(number): number, y: function(number): number}} scale
 * @param {number} currentIndex - index of the current hour, -1 when the day is not today
 * @returns {SVGSVGElement}
 */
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

/**
 * The rain bar of one forecast hour, drawn from RAIN_BAR_MIN_PERCENT on so that a dry hour stays
 * blank; heavy rain gets its own class.
 *
 * @param {HTMLElement} graph - the chart container
 * @param {Object} hour - one forecast hour (`heures` entry)
 * @param {number} hourX - the hour's abscissa, in viewbox units
 */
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

/**
 * The marks of one forecast hour: its temperature over the curve, its glyph and its time below.
 * The first and last carry an edge class (`debut`, `fin`) so that the stylesheet keeps them inside
 * the chart; `mi` marks the ones a phone hides.
 *
 * @param {HTMLElement} graph - the chart container
 * @param {Object} hour - one forecast hour (`heures` entry)
 * @param {{hourX: number, tempY: number, cls: string, showTemp: boolean, dark: boolean}} place -
 *   viewbox abscissa of the hour, viewbox ordinate of its temperature, and how to draw it
 */
function navAddHourLabels(graph, hour, { hourX, tempY, cls, showTemp, dark }) {
  const hourBox = el('span', 'hm-h ' + cls);
  hourBox.style.left = navPercentX(hourX);
  const kind = weatherKindOfCode(hour.code);
  if (kind) hourBox.appendChild(createWeatherGlyph(kind, dark));
  hourBox.appendChild(el('small', null, parseInt(hour.h, 10) + ' h'));
  graph.appendChild(hourBox);
  if (!showTemp) return;
  const tempLabel = el('b', 'hm-t ' + cls, hour.t + '°');
  tempLabel.style.left = navPercentX(hourX);
  tempLabel.style.top = navPercentY(tempY - NAV_TEMP_LABEL_LIFT);
  graph.appendChild(tempLabel);
}

/**
 * The rain bars and the marks of the hours, around the curve.
 *
 * @param {HTMLElement} graph - the chart container
 * @param {Object} weather - the week's weather (`meteo`), with its `heures`
 * @param {{x: function(number): number, y: function(number): number}} scale
 * @param {number} currentIndex - index of the current hour, -1 when the day is not today
 */
function navAddWeatherHourMarks(graph, weather, scale, currentIndex) {
  const hours = weather.heures;
  const lastIndex = hours.length - 1;
  hours.forEach((hour, i) => {
    navAddRainBar(graph, hour, scale.x(i));
    const hourNumber = parseInt(hour.h, 10);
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

/**
 * The mark of the current hour: a line down to the hours, the dot on the curve and its bubble.
 *
 * @param {HTMLElement} graph - the chart container
 * @param {{x: number, y: number, temperature: number}} point - in viewbox units, and in °C
 */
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

/**
 * The hourly weather chart. Labels, rain and the current dot are HTML over the SVG: the SVG
 * stretches horizontally without distorting text or bars.
 *
 * @param {Object} weather - the week's weather (`meteo`), with its `heures`
 * @param {Object|null} current - the forecast hour closest to now, today only
 * @returns {HTMLDivElement}
 */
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

/**
 * The forecast of a day of the strip: glyph, highest and lowest temperatures, rain when likely.
 *
 * @param {Object} forecast - the day's weather (`meteo`)
 * @returns {HTMLElement}
 */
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

/**
 * The day buttons of the week strip; a click shows that day's agenda.
 *
 * @param {{days: Object[], strip: HTMLElement, detail: HTMLElement, day: Object}} week
 */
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

/**
 * The marks of a day, minus the TV watchlist items the match card already shows (same time, a
 * word of 4 letters or more in common).
 *
 * @param {Object} weekDay - a day of the week (`jours` entry)
 * @returns {Object[]}
 */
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

/**
 * The agenda of one day of the strip: its marks, then the rest of the week. The rest fills the card
 * next to the right column instead of a big empty gap.
 *
 * @param {{days: Object[], strip: HTMLElement, detail: HTMLElement, day: Object}} week
 * @param {number} position - index of the day in the week
 */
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

/**
 * The agenda lines of the days after day `position`, prefixed with « Demain » or their date.
 *
 * @param {Object[]} days - the week's days (`jours`)
 * @param {number} position
 * @param {Object} day - the clock facts (navDayContext)
 * @returns {HTMLLIElement[]}
 */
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

/**
 * The « n repère(s) » count of an agenda heading.
 *
 * @param {number} count
 * @returns {HTMLElement}
 */
function navMarkCount(count) {
  const markCount = el('em');
  markCount.appendChild(el('b', null, String(count)));
  markCount.appendChild(document.createTextNode(count > 1 ? ' repères' : ' repère'));
  return markCount;
}

/**
 * A day with marks: its dated heading (« Dates » charter), its sortable lines, and the head of
 * the « À venir » list. The title and the first line share one element: never a lone title at
 * the bottom of a card.
 *
 * @param {{detail: HTMLElement, day: Object}} week
 * @param {{weekDay: Object, position: number, marks: Object[], rest: HTMLLIElement[],
 *   upcoming: HTMLOListElement}} shown
 */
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

/**
 * A day without marks: a « Rien de fixé » heading, and « Semaine libre. » when the rest of the
 * week is empty too.
 *
 * @param {HTMLElement} detail
 * @param {{weekDay: Object, rest: HTMLLIElement[], upcoming: HTMLOListElement}} shown
 */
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

/**
 * One agenda line: time (with a countdown when it is later today), picto, title and detail. A TV
 * watchlist item (📺) loses its emoji and gets the TV picto.
 *
 * @param {{agendaMark: Object, weekDay: Object, prefix?: string, day: {brief: Brief, now: Date, clock: string, isToday: boolean}}} options
 * @param {Object} options.agendaMark - the mark
 * @param {Object} options.weekDay - its day (`jours` entry)
 * @param {string} [options.prefix] - « Demain » or a date, for the lines of the rest of the week
 * @param {{brief: Brief, now: Date, clock: string, isToday: boolean}} options.day
 * @returns {HTMLLIElement}
 */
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
      parseInt(mark.heure.slice(0, NAV_CLOCK_HOURS_END_INDEX), 10) * NAV_MINUTES_PER_HOUR +
      parseInt(mark.heure.slice(NAV_CLOCK_MINUTES_START_INDEX), 10) -
      (now.getHours() * NAV_MINUTES_PER_HOUR + now.getMinutes());
    timeEl.appendChild(el('em', 'dans', 'dans ' + rkMinutes(minutes)));
  }
  li.appendChild(textColumn);
  navBindAgendaRowLink({ li, agendaMark: mark, brief: day.brief });
  return li;
}

/**
 * Makes an agenda line openable: its route when it has a link, else its theme. Reachable and
 * activable from the keyboard (Enter, Space), like the other openable lines.
 *
 * @param {{li: HTMLLIElement, agendaMark: Object, brief: Brief}} options
 * @param {HTMLLIElement} options.li
 * @param {Object} options.agendaMark - the mark
 * @param {Brief} options.brief
 */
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

/**
 * The « Tâches » card of the week's tasks. A change shows at once: the line is added, removed or
 * ticked on the spot, the server answers right after its write and rebuilds the page in the
 * background, no reload; if refused or out of reach, the line reverts and a .note says so.
 *
 * @param {Brief} brief
 * @param {Object} weekTasks - the week's tasks (`taches_semaine`)
 * @returns {HTMLDivElement}
 */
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

/**
 * Rewrites the « n / total » count of the week's tasks (done on the server or ticked here).
 *
 * @param {{week: Object, counter: HTMLElement}} tasks
 */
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

/**
 * Shows (or hides, with an empty text) the status note at the bottom of the card; the note is
 * created on the first message only.
 *
 * @param {{card: HTMLElement, noteText: HTMLElement|null}} tasks
 * @param {string} message
 */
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

/**
 * Posts a task change; resolves with the server's answer, rejects with a message to show. A
 * success marks the edit as the page's own, so the live refresh does not redraw at once.
 *
 * @param {string} url
 * @param {Object} body - request body
 * @returns {Promise<Object>}
 */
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

/**
 * The grey line under a task's label, only when it says more than the tick: what ticked an
 * automatic task, or the due date.
 *
 * @param {Object} task - the task
 * @param {boolean} done
 * @returns {string}
 */
function navTaskSubtitle(task, done) {
  if (task.auto) return task.note || '';
  return done ? '' : task.sous || '';
}

/**
 * One task line: its tick, label, subtitle and, for the user's own tasks, a remove button. A
 * click anywhere on the line toggles the tick.
 *
 * @param {{week: Object, list: HTMLElement}} tasks
 * @param {Object} task - the task
 * @returns {HTMLLIElement}
 */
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

/**
 * A tick of a task: shown at once, then sent; a refusal unticks it and says why.
 *
 * @param {{brief: Brief, week: Object}} tasks
 * @param {{task: Object, li: HTMLLIElement, checkbox: HTMLInputElement, subtitleEl: HTMLElement,
 *   storageKey: string}} row
 */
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

/**
 * Removes a task at once, then asks the server; a refusal puts the line back where it was.
 *
 * @param {{week: Object, list: HTMLElement, sortTasks: Function|null}} tasks
 * @param {{task: Object, li: HTMLLIElement}} row
 * @param {MouseEvent} event
 */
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

/**
 * The « + Nouvelle tâche » row between the open tasks and the handled ones, discreet at rest. The
 * row is the field itself: entering it shows the frequency and « Ajouter » below (see
 * navTaskAddBindOpening).
 *
 * @param {Object} tasks - the card's state (see navBuildWeeklyTasks)
 * @returns {HTMLLIElement} no `data-tri`: rkSetupTaskList neither sorts, folds nor drags it
 */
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

/**
 * Opens the add row when its field takes the focus. It stays open after an addition, to chain
 * several; Escape closes it, and so does leaving it empty by a click or the Tab key (a click is
 * watched on the document: Safari gives no focus to a clicked button, so a blur proves nothing).
 *
 * @param {{row: HTMLLIElement, input: HTMLInputElement, options: HTMLElement}} parts
 */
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

/**
 * Adds the typed task at the end of the open list at once, waiting (no tick, no remove) until
 * the server has given its key; a refusal removes it and gives the text back to the field.
 *
 * @param {{week: Object, list: HTMLElement, sortTasks: Function|null}} tasks
 * @param {{input: HTMLInputElement, recurring: {checked: boolean}}} form
 * @param {SubmitEvent} event
 */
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

/**
 * The server accepted a new task: the waiting line becomes a real one with its key. A server not
 * yet restarted answers once the page is rebuilt, without the key: the page then reloads.
 *
 * @param {{list: HTMLElement, sortTasks: Function|null}} tasks
 * @param {{task: Object, li: HTMLLIElement}} row
 * @param {Object} answer - the server's answer
 */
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
  if (task.ponctuelle) task.echeance = null; // it can be dragged to a day at once
  task.supprimable = saved.supprimable !== false;
  delete task.pending;
  if (li.parentNode === list) {
    const row = navTaskRow(tasks, task);
    list.replaceChild(row, li);
    if (tasks.sortTasks) tasks.sortTasks(row);
  }
}

/** The name of the page, for a reader that hears it instead of seeing its logo. */
function navPageName() {
  return 'Dashboard perso';
}

/**
 * The tab bar: the brand mark, one tab per theme, then « Plus ». It also publishes the brief as
 * BRIEF_COURANT and clears its memoised bets and TV data before the slides read them.
 *
 * @param {Brief} brief
 * @param {HTMLElement} tabBar
 */
function navRenderTabBar(brief, tabBar) {
  const brandMark = el('div', 'marque');
  brandMark.appendChild(el('b', null, navPageName()));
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

/**
 * The « Plus » tab, which opens the tabs that do not fit; a click elsewhere closes them.
 *
 * @param {HTMLElement} tabBar
 */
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

/**
 * Creates one empty theme slide placeholder so slide indices match `brief.themes` from boot.
 * Blocks are built lazily on first open by `navHydrateSlide`.
 *
 * @param {{theme: Object, scene: HTMLElement}} view
 */
function navRenderThemeSlide({ theme: themeEntry, scene }) {
  const slide = el('section', 'diapo');
  if (!themeEntry.accueil) slide.dataset.rub = themeEntry.id;
  scene.appendChild(slide);
}

/**
 * One block of a slide, drawn by its BLOCK_RENDERERS entry; a block that throws shows « Bloc
 * illisible » instead of breaking the page. A block hidden from the section (`masque_rubrique`)
 * stays empty, kept for Home and the Reading view (Bankin'-style Budget).
 *
 * @param {Brief} brief
 * @param {Object} block - the block (`blocs` entry)
 * @returns {HTMLDivElement}
 */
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

/**
 * Opens the theme the user was on (`keepTab`), else Home, without animation, then counts the
 * tabs and runs the blocks' post-render hooks (whose failure must not break the page).
 *
 * @param {Brief} brief
 * @param {string} [keepTab]
 */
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

/**
 * Reveals the page (class `rk-pret`) once the fonts are ready, or after NAV_REVEAL_FALLBACK_MS,
 * so the first paint does not flash the fallback font. Only the first render does it.
 */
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

/**
 * Installs once the small pop of a checkbox when it is ticked (class `rk-pop`, restarted on each
 * change by forcing a reflow).
 */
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

/**
 * The id of the theme whose tab is open, or undefined before the first render.
 *
 * @returns {string|undefined}
 */
function currentTabId() {
  return ((briefs[dayIndex] || { themes: [] }).themes[themeIndex] || {}).id;
}

/* === Live refresh polling and CoinGecko crypto prices === */
/**
 * Starts the live part of the page: the local badges are polled, and the crypto prices are read
 * again every minute, so that the screen follows the data without a reload. Called once by the
 * page template, after the first render.
 */
function initLiveSync() {
  /* ---- Live: without AI, the page tracks local data and crypto prices in real time ---- */
  navRestoreSavedScroll();
  // fresh data: the page updates in place, on the same section and scroll position, when idle; a
  // new template reloads, preserving section and scroll
  if (SYNC_ENABLED) navStartLiveRefresh();
  navStartCryptoPrices();
}

/** Puts back the scroll position saved before a reload for a new template (navLiveRemember). */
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

/**
 * The live refresh: polls the server's version and redraws the page in place when it changes and
 * the user is idle. A version following a local change, which the page already shows
 * (RK_LAST_SELF_EDIT_MS: an added, removed, or ticked task), waits as 'self': applied when the tab
 * is hidden or after STALE_AFTER_MS (10 min) without interaction, never fetching 12 MB and
 * redrawing the page while the user is active; any other version, including the phone's, waits for
 * NAV_BUSY_AFTER_INPUT_MS (45 s) of idleness.
 */
function navStartLiveRefresh() {
  const live = {
    version: null,
    waiting: false,
    inProgress: false,
    last: Date.now(),
    // consecutive failed refreshes: they retry later, they never reload the page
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
  // the first reading is right away: a page rebuilt in the first seconds after the load is not
  // missed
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

/**
 * Remembers the time of the user's last interaction, which delays the live refresh.
 *
 * @param {{last: number}} live
 */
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

/**
 * Whether the user is busy: typing, an open menu, sheet or reader, or active in the last 45 s.
 *
 * @param {{last: number}} live
 * @returns {boolean}
 */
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

/** Saves the scroll position for the reload that follows a new template. */
function navLiveRemember() {
  try {
    sessionStorage.setItem('perso:scroll', String(window.scrollY));
  } catch (storageError) {}
}

/**
 * Fetches fresh data and applies it in place. In shell mode (`data-shell="1"`), fetches only
 * `/brief-data.json` (today's brief); in standalone HTML mode, falls back to fetching `'/'`. A
 * failed refresh never reloads the page and retries later with a growing delay.
 *
 * @param {Object} live - the live refresh state (see navStartLiveRefresh)
 */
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

/**
 * Applies a fetched standalone page: a new template reloads (scroll saved); otherwise extracts
 * the embedded JSON and hands it to `navLiveApplyData`.
 *
 * @param {Object} live - the live refresh state (see navStartLiveRefresh)
 * @param {string} html - the page's HTML
 */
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

/**
 * Redraws the page from its data, without entrance motion, at the same scroll position.
 *
 * @param {string} tabId - the tab to stay on
 */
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

/**
 * Replaces `briefs` and redraws the active screen on the same day, tab and scroll position. When
 * the open tab is not in the new data, the page stays as it is rather than jump to Home.
 *
 * @param {Object} live - the live refresh state (see navStartLiveRefresh)
 * @param {{briefs: Array<Brief>}} data - parsed brief-data payload
 */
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
    fetchedBrief.themes.unshift({
      id: 'accueil',
      titre: 'Accueil',
      accueil: true,
      blocs: fetchedBrief.lectures || [],
    });
  });
  const wasLast = dayIndex === 0;
  briefs = data.briefs;
  const sameDayIndex = briefs.findIndex((fetchedBrief) => fetchedBrief.date === shownDate);
  dayIndex = wasLast || sameDayIndex < 0 ? 0 : sameDayIndex;
  navRedraw(keptTab);
  live.waiting = false;
  live.failures = 0;
}

/**
 * Reads the server's version (`/status`). A new `gabarit` reloads cleanly; a data version change
 * marks the data as waiting (or applies immediately right after an « Actualiser » click).
 *
 * @param {Object} live - the live refresh state (see navStartLiveRefresh)
 */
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

/**
 * Prices the crypto quote cards live: soon after the start, every PRICE_POLL_MS, and shortly
 * after any click (a tab switch can show new cards).
 */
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

/** Reads the CoinGecko prices of the crypto cards on screen; a failure keeps the build's prices. */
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

/**
 * Writes a live price on one quote card: the price (flashed when it changes), the 24 h variation
 * and the « DIRECT » mark.
 *
 * @param {HTMLElement} quoteCard - the quote card or row (`.cote`, `.cote-ligne`)
 * @param {Object} data - CoinGecko's answer, by coin id
 */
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
    /* « direct » in the canonical badge, not a green « ● DIRECT » in small capitals (rules 3 and 6) */
    const live = rkStatusBadge('direct');
    live.classList.add('live');
    nameEl.appendChild(live);
  }
  quoteCard.classList.add('en-direct');
  quoteCard.title = 'Cours CoinGecko en direct, mis à jour chaque minute';
}
