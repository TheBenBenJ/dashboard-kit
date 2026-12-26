/*
 * Items list and agenda of the Dashboard: the items block (tasks, reminders, deadlines of the day)
 * and the agenda calendar (month, week and day views) shared with the analysis charts.
 * Helpers come from core/ (el, rkListRow, rkStatusBadge...); core/03-nav reads weatherIconName.
 */

/* the priorities worth a word; plain information (`basse`) says nothing */
const ITEMS_PRIORITY_LABELS = { haute: 'Urgent', moyenne: 'Cette semaine', basse: '' };
const ITEMS_PRIORITY_TONES = { haute: 'rouge', moyenne: 'ambre' };
/* the picture of a row whose sender has no logo, by its lowercased `app`: a person's message, a call */
const ITEMS_APP_PICTURES = { whatsapp: 'whatsapp.com', messages: 'apple-messages' };
/* the apps whose items are conversations, not mails (the mute's question names them) */
/* a missed call's item (key `call:…`), and the number it dials (`tel:`, the only non-web link) */
const ITEMS_CALL_KEY = /^call:/;
const ITEMS_PHONE_LINK = /^tel:\+?[0-9]+$/;
/* a sender's name that takes « d’ »; h and y are left out, their elision depends on the name */
const ITEMS_ELIDED_START = /^[aeiouàâäéèêëîïôöùûü]/i;

/**
 * Where an item's open action leads: a web address, or for a missed call the number to dial.
 * @param {object} item the item (wire key `lien`)
 * @returns {string|null} the link, or null when there is none or it is unsafe
 */
function itemsLink(item) {
  return safeUrl(item.lien) || (ITEMS_PHONE_LINK.test(item.lien || '') ? item.lien : null);
}

/**
 * What an item asks for, without « Rien à faire » (its Info tag already says so).
 * @param {object} item the item (wire key `action`)
 * @returns {string} the action, or an empty string
 */
function itemsAction(item) {
  return item.action && !/^rien à faire/i.test(item.action) ? item.action : '';
}

/**
 * The label of the button that takes an item off the list, or puts it back: « C’est fait » only
 * makes sense when there was something to do. Plain information (`basse`) is never a task, even
 * with an action such as « Suivre l’envoi ».
 * @param {object} item the item (wire keys `action`, `priorite`)
 * @param {boolean} isDone whether the item is already off the list
 * @returns {string} the button's label
 */
function itemsDoneLabel(item, isDone) {
  const isTask = Boolean(itemsAction(item)) && item.priorite !== 'basse';
  if (isTask) return isDone ? 'Remettre à faire' : 'C’est fait';
  return isDone ? 'Remettre dans la liste' : 'Masquer';
}

/**
 * The sender an item can be muted by: its `expediteur`, else the start of its meta line.
 * @param {object} item the item (wire keys `expediteur`, `meta`)
 * @returns {string} the sender, or an empty string
 */
function itemsSender(item) {
  return (item.expediteur || String(item.meta || '').split('·')[0]).trim();
}

/**
 * Marks an item done or to do: in the browser storage and in the day's done list; every copy of
 * the item on the page follows it through the `perso:coche` event.
 * @param {{ itemKey: string, storageKey: string, date: string }} done the item's key, its
 *   storage key and the brief's date
 * @param {boolean} isDone the new state
 */
function itemsSetDone(done, isDone) {
  writeStorage(done.storageKey, isDone ? '1' : null);
  markItemDone(done.itemKey, isDone, done.date);
  updateTabCounts();
  document.dispatchEvent(new CustomEvent('perso:coche', { detail: done.storageKey }));
}

/**
 * Asks the server never to raise this sender's mails again.
 * @param {string} sender the sender to mute
 * @param {{ itemKey: string, date: string }} done the item's key and the brief's date
 */
function itemsMuteSender(sender, done) {
  fetch('/tick', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      cle: done.itemKey,
      date: done.date,
      fait: true,
      ignorer: true,
      expediteur: sender.toLowerCase(),
    }),
  }).catch(() => {});
}

/**
 * The label of the mute button, with the French elision (« d’Estelle », « de Marie »).
 * @param {string} sender the sender to mute
 * @returns {string} the button's label
 */
function itemsMuteLabel(sender) {
  return 'Ne plus me parler ' + (ITEMS_ELIDED_START.test(sender) ? 'd’' : 'de ') + sender;
}

/**
 * The footer actions of an item's sheet: open the mail or the conversation (or call back a missed
 * call), mute the sender (page server only), and mark it done.
 * @param {{ item: object, row: HTMLElement, done: object, dismiss: Function }} options the item,
 *   its row in the list, its done keys and the sheet's close function
 * @returns {DocumentFragment} the footer buttons
 */
function itemsBuildSheetActions(options) {
  const { item, row, done, dismiss } = options;
  const actions = document.createDocumentFragment();
  const sender = itemsSender(item);
  let mute = null;
  if (sender && SYNC_ENABLED) {
    mute = rkButton(itemsMuteLabel(sender), {
      confirm: true,
      onClick: () => {
        itemsMuteSender(sender, done);
        row.hidden = true;
        document.dispatchEvent(new CustomEvent('perso:coche', { detail: done.storageKey }));
        dismiss();
      },
    });
  }
  const url = itemsLink(item);
  if (url) {
    const dials = url.startsWith('tel:');
    actions.appendChild(
      rkButton(dials ? 'Appeler ' + sender : 'Ouvrir dans ' + (item.app || 'le navigateur'), {
        href: url,
        target: dials ? undefined : '_blank',
      })
    );
  }
  if (mute) actions.appendChild(mute);
  const isDone = readStorage(done.storageKey) === '1';
  actions.appendChild(
    rkButton(itemsDoneLabel(item, isDone), {
      primary: !isDone,
      onClick: () => {
        itemsSetDone(done, !isDone);
        dismiss();
      },
    })
  );
  return actions;
}

/**
 * The tile of an item: the logo of its sender, else of its app, else a pictogram.
 * @param {object} item the item (wire keys `cle`, `id`, `app`, `expediteur`)
 * @returns {HTMLElement}
 */
function itemsPicture(item) {
  const isCall = ITEMS_CALL_KEY.test(item.cle || item.id);
  const tile = el('i', 'rk-li-pic');
  const domain =
    (typeof rkExtractDomain === 'function' ? rkExtractDomain(item) : null) ||
    (isCall ? null : ITEMS_APP_PICTURES[String(item.app || '').toLowerCase()]);
  tile.appendChild(createIcon(isCall ? 'telephone' : 'mail'));
  if (domain) rkApplyBrandBadge(tile, item.expediteur || '', { domain });
  return tile;
}

/**
 * Opens an item's sheet: what to do, the mail's summary, and its actions in the sheet footer.
 * @param {object} item the item (wire keys `titre`, `meta`, `detail`, `lien`, `app`)
 * @param {HTMLElement} row its row in the list
 * @param {{ itemKey: string, storageKey: string, date: string }} done its done keys
 */
function openItemSheet(item, row, done) {
  rkOpenSheetModal({
    title: item.titre,
    subtitle: item.meta || 'Mails qui demandent un geste',
    picture: itemsPicture(item),
    halo: 'rappels',
    footer: (dismiss) => itemsBuildSheetActions({ item, row, done, dismiss }),
    fill: (panel) => {
      const action = itemsAction(item);
      if (action) panel.appendChild(el('p', 'rk-f-lead', action));
      if (item.detail) panel.appendChild(el('p', null, item.detail));
    },
  });
}

/**
 * The detail of a row: what to do on its first line, then who asks and when.
 * @param {object} item the item (wire keys `action`, `meta`)
 * @returns {HTMLElement|null} the lines, or null when there is nothing to say
 */
function itemsBuildDetail(item) {
  const lines = [itemsAction(item).replace(/\.$/, ''), item.meta].filter(Boolean);
  if (!lines.length) return null;
  const detail = el('small', 'it-detail');
  lines.forEach((line) => {
    detail.appendChild(el('span', null, line));
  });
  return detail;
}

/**
 * Builds one row of the items block, like every list of the Dashboard: the logo of the sender or of
 * the app, the title, the detail (what to do, sender, date), the priority on the right and a
 * chevron; the summary and the actions are in its sheet.
 * @param {object} item the item (wire keys read into English locals)
 * @param {object} brief the whole brief (its date keys the done state)
 * @returns {HTMLElement} the row
 */
function itemsBuildRow(item, brief) {
  const itemKey = item.cle || item.id;
  const done = { itemKey, storageKey: 'perso:' + brief.date + ':' + itemKey, date: brief.date };
  let priority = null;
  if (ITEMS_PRIORITY_LABELS[item.priorite]) {
    priority = el('span', 'ag-lh');
    priority.appendChild(
      rkStatusBadge(
        ITEMS_PRIORITY_LABELS[item.priorite],
        ITEMS_PRIORITY_TONES[item.priorite] || null
      )
    );
  }
  const row = rkListRow({
    title: item.titre,
    subtitle: itemsBuildDetail(item),
    trailing: priority,
    onOpen: () => {
      openItemSheet(item, row, done);
    },
    className: 'it-li',
  });
  row.id = 'item-' + item.id;
  row.dataset.priority = item.priorite || '';
  row.prepend(itemsPicture(item));
  const paintDone = () => {
    row.classList.toggle('fait', readStorage(done.storageKey) === '1');
  };
  paintDone();
  document.addEventListener('perso:coche', (event) => {
    if (event.detail === done.storageKey) paintDone();
  });
  return row;
}

/**
 * Renders the items block: its rows, read from the wire keys of the block built by build/.
 * @param {object} block the items block (wire keys read into English locals)
 * @param {object} brief the whole brief, for the themes the rows link to
 * @returns {HTMLElement} the card
 */
function renderItemsBlock(block, brief) {
  const card = el('div', 'carte items-liste');
  const list = el('ul', 'rk-liste rk-jl it-liste');
  block.items.forEach((item) => {
    if (!isItemDone(item.cle || item.id, brief.date)) list.appendChild(itemsBuildRow(item, brief));
  });
  /* every mail already done reads like an empty list, not like a blank card */
  card.appendChild(list.children.length ? list : rkEmptyState('Rien à traiter.'));
  return card;
}

/*
 * Agenda: a real calendar grid, by month or by week, with the selected day's details alongside;
 * displayed month and selected day survive background refreshes
 */
const AGENDA_STATE = {};
const AGENDA_VIEWS = [
  { value: 'mois', label: 'Mois' },
  { value: 'semaine', label: 'Semaine' },
];
const AGENDA_MAX_CHIPS = 3;
const AGENDA_UPCOMING_MAX = 5;
const AGENDA_MS_PER_DAY = 864e5;
const AGENDA_DAYS_PER_WEEK = 7;
const AGENDA_NOON_HOUR = 12;
const AGENDA_WIDE_SCREEN_PX = 860;
const AGENDA_HOUR_HEIGHT_WIDE_PX = 40;
const AGENDA_HOUR_HEIGHT_NARROW_PX = 32;
const AGENDA_BLOCK_TEXT_ROW_PX = 14;
const AGENDA_BLOCK_PADDING_PX = 6;
const AGENDA_MIN_EVENT_HOURS = 0.55;
const AGENDA_DEFAULT_EVENT_HOURS = 1;
/** Up to this many text rows, a timed block shows its title alone (no logo, no time). */
const AGENDA_TITLE_ONLY_MAX_ROWS = 2;
const AGENDA_DEFAULT_FIRST_HOUR = 8;
const AGENDA_DEFAULT_LAST_HOUR = 21;
const AGENDA_HOURS_PER_DAY = 24;
const AGENDA_NOW_REFRESH_MS = 60000;
const AGENDA_RAIN_CHANCE_PERCENT = 45;
const AGENDA_CLOUD_CHANCE_PERCENT = 25;
const AGENDA_ISO_THURSDAY_OFFSET = 3;
const AGENDA_JAN_FOURTH = 4;
const AGENDA_MONDAY_SHIFT = 6;
const AGENDA_MINUTES_PER_HOUR = 60;
const AGENDA_MONTHS_PER_YEAR = 12;
const AGENDA_PERCENT = 100;
const AGENDA_MONTH_ABBREVIATION_LENGTH = 3;

/**
 * Picks the weather pictogram for an agenda day, from its label and its precipitation chance.
 * Used by core/03-nav too, so its name stays.
 * @param {string} label the forecast text (e.g. "Ensoleillé")
 * @param {number|null} rainChance the precipitation chance in percent, or null when unknown
 * @param {boolean} night true for the night pictogram
 * @returns {string} the pictogram name
 */
function weatherIconName(label, rainChance, night) {
  label = (label || '').toLowerCase();
  if (
    rainChance != null
      ? rainChance >= AGENDA_RAIN_CHANCE_PERCENT
      : /pluie|bruine|averse|orage|neige/.test(label)
  )
    return 'rain';
  if (/brouillard/.test(label)) return 'fog';
  if (
    rainChance != null ? rainChance >= AGENDA_CLOUD_CHANCE_PERCENT : /couvert|nuageux/.test(label)
  )
    return 'cloud';
  return night ? 'moon' : 'sun';
}

/**
 * True for Saturday and Sunday.
 * @param {Date} date the date
 * @returns {boolean} whether it falls on a weekend
 */
function agendaIsWeekend(date) {
  return date.getDay() % AGENDA_MONDAY_SHIFT === 0;
}

/**
 * Left-pads a number to two digits.
 * @param {number} value the number
 * @returns {string} e.g. "07"
 */
function agendaTwoDigits(value) {
  return ('0' + value).slice(-2);
}

/**
 * The date of a `YYYY-MM-DD` key, at noon so daylight saving never shifts the day.
 * @param {string} key the day key
 * @returns {Date} the date
 */
function agendaDateOf(key) {
  return new Date(key + 'T12:00:00');
}

/**
 * A copy of a date moved by a number of days.
 * @param {Date} date the date
 * @param {number} days the offset, negative to go back
 * @returns {Date} the new date
 */
function agendaAddDays(date, days) {
  const moved = new Date(date.getTime());
  moved.setDate(moved.getDate() + days);
  return moved;
}

/**
 * The Monday of the week of a date.
 * @param {Date} date the date
 * @returns {Date} the Monday
 */
function agendaMonday(date) {
  return agendaAddDays(date, -((date.getDay() + AGENDA_MONDAY_SHIFT) % AGENDA_DAYS_PER_WEEK));
}

/**
 * A wire time as a decimal number of hours.
 * @param {string} hhmm the time, `HH:MM`
 * @returns {number} e.g. 13.5 for 13:30
 */
function agendaDecimalHours(hhmm) {
  const [hours, minutes] = hhmm.split(':');
  return +hours + +minutes / AGENDA_MINUTES_PER_HOUR;
}

/**
 * The ISO week number of a date.
 * @param {Date} date the date
 * @returns {number} the week number, 1 to 53
 */
function agendaWeekNumber(date) {
  const thursday = agendaAddDays(
    date,
    AGENDA_ISO_THURSDAY_OFFSET - ((date.getDay() + AGENDA_MONDAY_SHIFT) % AGENDA_DAYS_PER_WEEK)
  );
  const firstWeek = new Date(thursday.getFullYear(), 0, AGENDA_JAN_FOURTH, AGENDA_NOON_HOUR);
  return (
    1 +
    Math.round(
      ((thursday - firstWeek) / AGENDA_MS_PER_DAY -
        AGENDA_ISO_THURSDAY_OFFSET +
        ((firstWeek.getDay() + AGENDA_MONDAY_SHIFT) % AGENDA_DAYS_PER_WEEK)) /
        AGENDA_DAYS_PER_WEEK
    )
  );
}

/** A title that names a health appointment (doctor, dentist, physio, pharmacy...). */
const AGENDA_HEALTH_TITLE =
  /\bdr\b|docteur|médecin|medecin|dentiste|kiné|kine\b|infirmi|pharmacie|ophtalmo|hôpital/i;
/** A title that names a car appointment (garage, roadworthiness test). */
const AGENDA_CAR_TITLE = /garage|voiture|contrôle technique/i;

/**
 * The pictogram of an agenda event: its own, its category's, or a guess from its title (doctor,
 * garage).
 * @param {object} event the agenda event
 * @returns {string} the pictogram name
 */
function agendaPictogram(event) {
  if (event.ico) return event.ico;
  if (event.cat === 'anniv') return 'rk-gateau';
  if (event.cat === 'ferie') return 'rk-drapeau';
  if (event.cat === 'budget') return 'euro';
  if (event.cat === 'tv') return 'tv';
  if (event.cat === 'sport') return rkGlyphIcon(event.titre, 'forme');
  return AGENDA_HEALTH_TITLE.test(event.titre)
    ? 'rk-stetho'
    : AGENDA_CAR_TITLE.test(event.titre)
      ? 'voiture'
      : 'agenda';
}

/**
 * The logo images of an agenda event: its own logos, or the brand of a budget deadline.
 * @param {object} event the agenda event
 * @returns {HTMLElement[]} the images (removed on load error)
 */
function agendaImages(event) {
  const images = [];
  (event.logos || []).forEach((url) => {
    if (!url) return;
    const image = el('img', 'ag-lg');
    image.alt = '';
    image.loading = 'lazy';
    image.decoding = 'async';
    image.referrerPolicy = 'no-referrer';
    image.src = url;
    image.onerror = () => {
      image.remove();
    };
    images.push(image);
  });
  if (!images.length && event.cat === 'budget') {
    const brand = rkResolveBrand(event.organisme || event.court || event.titre);
    if (brand) {
      const image = rkImg(brand);
      image.classList.add('ag-lg');
      image.onerror = () => {
        image.remove();
      };
      images.push(image);
    }
  }
  return images;
}

/**
 * Builds the chip of an event in a month or week cell; the continuation of a multi-day event is
 * an empty chip.
 * @param {object} event the agenda event
 * @param {boolean} isStart true for the first day of a multi-day event
 * @returns {HTMLElement} the chip
 */
function agendaDot(event, isStart) {
  const chip = el(
    'span',
    'ag-ev ' + event.cat + (event.avant ? ' avant' : '') + (event.apres ? ' apres' : '')
  );
  chip.title = event.titre;
  if (event.avant && !isStart) {
    chip.appendChild(el('span', null, '\u00a0'));
    return chip;
  }
  const images = agendaImages(event);
  images.forEach((image) => {
    chip.appendChild(image);
  });
  if (!images.length && event.cat !== 'agenda' && event.cat !== 'ferie')
    chip.appendChild(createIcon(agendaPictogram(event)));
  if (event.score || (event.heure && !event.avant)) {
    chip.appendChild(el('time', null, event.score || rkShortDate(event.heure, 'heure')));
    chip.appendChild(document.createTextNode(' '));
  }
  chip.appendChild(el('span', null, event.court || event.titre));
  return chip;
}

/**
 * Follows a multi-day event across the following days of a row.
 * @param {object[][]} lists the events of each day of the row
 * @param {object} options
 * @param {number} options.startIndex the day where the event starts
 * @param {object} options.event the first part of the event
 * @param {object[]} options.taken the events already placed in a bar, updated in place
 * @returns {object[]} the part of the event on each day it spans
 */
function agendaFollowBar(lists, { startIndex, event, taken }) {
  const run = [event];
  let current = event;
  let dayIndex;
  taken.push(event);
  for (dayIndex = startIndex + 1; current.apres && dayIndex < lists.length; dayIndex++) {
    const title = current.titre;
    current = lists[dayIndex].filter(
      (other) => other.avant && other.titre === title && taken.indexOf(other) < 0
    )[0];
    if (!current) break;
    run.push(current);
    taken.push(current);
  }
  return run;
}

/**
 * Lays out the events of a row of days in lanes: multi-day events: on a grid row, a bar keeps its
 * height from end to end; bars first, each at the first free height across all its days (longest
 * first), leaving a gap if needed, then the rest of the day in order.
 * @param {object} ctx the agenda context
 * @param {string[]} keys the day keys of the row
 * @param {(event: object) => boolean} [keep] keeps only the events that pass
 * @returns {Array<Array<{ event: object, isStart: boolean }|null>>} the lanes of each day
 */
function agendaLanes(ctx, keys, keep) {
  const lists = keys.map((key) => (ctx.byDay[key] || []).filter(keep || Boolean));
  const taken = [];
  const bars = [];
  const cells = keys.map(() => []);
  lists.forEach((list, startIndex) => {
    list.forEach((event) => {
      if (!(event.avant || event.apres) || taken.indexOf(event) >= 0) return;
      const events = agendaFollowBar(lists, { startIndex, event, taken });
      bars.push({ startIndex, events, order: bars.length });
    });
  });
  bars
    .sort(
      (first, second) =>
        first.startIndex - second.startIndex ||
        second.events.length - first.events.length ||
        first.order - second.order
    )
    .forEach((bar) => {
      let lane = 0;
      while (bar.events.some((event, i) => cells[bar.startIndex + i][lane])) lane++;
      bar.events.forEach((event, i) => {
        cells[bar.startIndex + i][lane] = { event, isStart: !i };
      });
    });
  return cells.map((day, dayIndex) => {
    const out = [];
    for (let lane = 0; lane < day.length; lane++) out.push(day[lane] || null);
    lists[dayIndex].forEach((event) => {
      if (taken.indexOf(event) < 0) out.push({ event, isStart: true });
    });
    return out;
  });
}

/**
 * Builds the stack of event chips of a day cell, with « +n » when there are more than fit.
 * @param {Array<{ event: object, isStart: boolean }|null>} lanes the day's lanes
 * @returns {HTMLElement} the stack
 */
function agendaStack(lanes) {
  const stack = el('span', 'ag-evs');
  const shown = lanes.length > AGENDA_MAX_CHIPS ? AGENDA_MAX_CHIPS - 1 : AGENDA_MAX_CHIPS;
  lanes.slice(0, shown).forEach((cell) => {
    if (cell) {
      stack.appendChild(agendaDot(cell.event, cell.isStart));
      return;
    }
    const gap = el('span', 'ag-ev ag-vide');
    gap.setAttribute('aria-hidden', 'true');
    gap.appendChild(el('span', null, '\u00a0'));
    stack.appendChild(gap);
  });
  if (lanes.length > AGENDA_MAX_CHIPS)
    stack.appendChild(el('span', 'ag-plus', '+' + lanes.slice(shown).filter(Boolean).length));
  return stack;
}

/**
 * Builds the weather badge of a day: icon and maximum temperature, the forecast in the tooltip.
 * @param {object} forecast the day's forecast (wire keys `libelle`, `tmax`)
 * @returns {HTMLElement} the badge
 */
function agendaWeatherBadge(forecast) {
  const badge = el('span', 'ag-met');
  badge.appendChild(createIcon(weatherIconName(forecast.libelle)));
  badge.appendChild(document.createTextNode(forecast.tmax + '°'));
  badge.title = forecast.libelle;
  return badge;
}

/**
 * Switches to a day and redraws.
 * @param {object} ctx the agenda context
 * @param {string} key the day key
 */
function agendaGoTo(ctx, key) {
  ctx.state.selectedDayKey = ctx.state.viewedDayKey = key;
  agendaRenderAll(ctx);
}

/**
 * Selects a day of the displayed grid without leaving it, and redraws the day panel.
 * @param {object} ctx the agenda context
 * @param {string} key the day key
 */
function agendaChoose(ctx, key) {
  ctx.state.selectedDayKey = key;
  ctx.grid.querySelectorAll('[data-j]').forEach((cell) => {
    const chosen = cell.dataset.j === key;
    cell.classList.toggle('choisi', chosen);
    if (cell.tagName === 'BUTTON') cell.setAttribute('aria-pressed', chosen ? 'true' : 'false');
  });
  agendaRenderDay(ctx);
}

/**
 * Moves the displayed month or week; the panel then shows today if present, otherwise the first
 * appointment.
 * @param {object} ctx the agenda context
 * @param {number} step -1 for the previous period, 1 for the next
 */
function agendaShift(ctx, step) {
  const { state, view, dates, byDay, today } = ctx;
  const viewed = agendaDateOf(state.viewedDayKey);
  const from =
    view === 'mois'
      ? new Date(viewed.getFullYear(), viewed.getMonth() + step, 1, AGENDA_NOON_HOUR)
      : agendaMonday(agendaAddDays(viewed, AGENDA_DAYS_PER_WEEK * step));
  const to =
    view === 'mois'
      ? new Date(viewed.getFullYear(), viewed.getMonth() + step + 1, 0, AGENDA_NOON_HOUR)
      : agendaAddDays(from, AGENDA_DAYS_PER_WEEK - 1);
  const first = rkIsoDay(from);
  const last = rkIsoDay(to);
  state.viewedDayKey = first;
  state.selectedDayKey =
    today >= first && today <= last
      ? today
      : dates.filter(
          (candidateKey) =>
            candidateKey >= first &&
            candidateKey <= last &&
            byDay[candidateKey].some((event) => event.cat === 'agenda')
        )[0] ||
        dates.filter((candidateKey) => candidateKey >= first && candidateKey <= last)[0] ||
        first;
  agendaRenderAll(ctx);
}

/**
 * Writes the title of the calendar: the period, then its year (or week) and the optional balance.
 * @param {object} ctx the agenda context
 * @param {string} period the month name(s)
 * @param {string} detail the year, or year and week
 */
function agendaSetTitle(ctx, period, detail) {
  const { title, options, state } = ctx;
  title.textContent = '';
  title.appendChild(el('b', null, rkCapitalize(period)));
  title.appendChild(
    el(
      'span',
      null,
      detail +
        (options.periodSummary ? options.periodSummary(agendaDateOf(state.viewedDayKey)) : '')
    )
  );
}

/**
 * Disables the arrows at the first and last period that have data.
 * @param {object} ctx the agenda context
 */
function agendaUpdateBounds(ctx) {
  const { state, dates, today, view } = ctx;
  const viewed = agendaDateOf(state.viewedDayKey);
  const first = agendaDateOf(dates[0] || today);
  const last = agendaDateOf(dates[dates.length - 1] || today);
  const rank = (date) => date.getFullYear() * AGENDA_MONTHS_PER_YEAR + date.getMonth();
  ctx.previousButton.disabled =
    view === 'mois'
      ? rank(viewed) <= rank(first)
      : rkIsoDay(agendaMonday(viewed)) <= rkIsoDay(agendaMonday(first));
  ctx.nextButton.disabled =
    view === 'mois'
      ? rank(viewed) >= rank(last)
      : rkIsoDay(agendaMonday(viewed)) >= rkIsoDay(agendaMonday(last));
}

/**
 * Builds the cell of a day in the month grid.
 * @param {object} ctx the agenda context
 * @param {{ date: Date, inside: boolean, lanes: Array }} cell the date, whether it belongs to
 *   the displayed month, and its event lanes
 * @returns {HTMLButtonElement} the cell
 */
function agendaMonthCell(ctx, cell) {
  const { byDay, today, state, weather } = ctx;
  const { date, inside, lanes } = cell;
  const key = rkIsoDay(date);
  const events = byDay[key] || [];
  const button = el(
    'button',
    'ag-j' +
      (inside ? '' : ' hors') +
      (key < today ? ' passe' : '') +
      (key === today ? ' auj' : '') +
      (agendaIsWeekend(date) ? ' we' : '') +
      (key === state.selectedDayKey ? ' choisi' : '')
  );
  const head = el('span', 'ag-jh');
  const forecast = weather[key];
  button.type = 'button';
  button.dataset.j = key;
  button.setAttribute('aria-pressed', key === state.selectedDayKey ? 'true' : 'false');
  head.appendChild(el('span', 'ag-num', String(date.getDate())));
  if (forecast) head.appendChild(agendaWeatherBadge(forecast));
  button.appendChild(head);
  button.appendChild(agendaStack(lanes));
  const points = el('span', 'ag-pts');
  const seen = events.filter((event) => event.cat !== 'budget' && event.cat !== 'ferie');
  seen.slice(0, AGENDA_MAX_CHIPS).forEach((event) => {
    points.appendChild(el('i', event.cat === 'agenda' ? 'bleu' : event.pt || null));
  });
  button.appendChild(points);
  button.setAttribute(
    'aria-label',
    rkShortDate(key, 'jour') +
      (events.length ? ', ' + events.map((event) => event.titre).join(', ') : '')
  );
  button.onclick = () => {
    if (inside) agendaChoose(ctx, key);
    else agendaGoTo(ctx, key);
  };
  return button;
}

/**
 * Draws the month view: the weekday header and the weeks of the displayed month.
 * @param {object} ctx the agenda context
 */
function agendaRenderMonth(ctx) {
  const viewed = agendaDateOf(ctx.state.viewedDayKey);
  const firstOfMonth = new Date(viewed.getFullYear(), viewed.getMonth(), 1, AGENDA_NOON_HOUR);
  const start = agendaMonday(firstOfMonth);
  const daysInMonth = new Date(viewed.getFullYear(), viewed.getMonth() + 1, 0).getDate();
  const weeks = Math.ceil(
    (((firstOfMonth.getDay() + AGENDA_MONDAY_SHIFT) % AGENDA_DAYS_PER_WEEK) + daysInMonth) /
      AGENDA_DAYS_PER_WEEK
  );
  const header = el('div', 'ag-ent');
  const month = el('div', 'ag-mois');
  agendaSetTitle(ctx, RK_MONTHS[viewed.getMonth()], String(viewed.getFullYear()));
  RK_WEEK_SHORT.forEach((abbreviation) => {
    header.appendChild(el('span', null, abbreviation));
  });
  for (let i = 0; i < weeks * AGENDA_DAYS_PER_WEEK; i += AGENDA_DAYS_PER_WEEK)
    agendaLanes(
      ctx,
      Array.from({ length: AGENDA_DAYS_PER_WEEK }, (_, j) => rkIsoDay(agendaAddDays(start, i + j)))
    ).forEach((lanes, j) => {
      const date = agendaAddDays(start, i + j);
      month.appendChild(
        agendaMonthCell(ctx, { date, inside: date.getMonth() === viewed.getMonth(), lanes })
      );
    });
  ctx.grid.appendChild(header);
  ctx.grid.appendChild(month);
}

/**
 * The span of a timed event, in decimal hours; an event with no end lasts an hour, one that runs
 * past midnight ends at 24.
 * @param {object} event the agenda event (with `heure`)
 * @returns {{ event: object, start: number, end: number, visibleEnd: number }} the span
 */
function agendaEventHours(event) {
  const start = agendaDecimalHours(event.heure);
  let end = event.fin ? agendaDecimalHours(event.fin) : start + AGENDA_DEFAULT_EVENT_HOURS;
  if (event.apres || end <= start) end = AGENDA_HOURS_PER_DAY;
  return { event, start, end, visibleEnd: Math.max(end, start + AGENDA_MIN_EVENT_HOURS) };
}

/**
 * Splits a group of overlapping events into columns: each gets its column and the group's width.
 * @param {object[]} group the overlapping spans, updated in place
 */
function agendaCloseGroup(group) {
  const ends = [];
  group.forEach((slot) => {
    let column = 0;
    while (ends[column] > slot.start) column++;
    ends[column] = slot.visibleEnd;
    slot.column = column;
  });
  group.forEach((slot) => {
    slot.columns = ends.length;
  });
}

/**
 * Builds the block of a timed event in a day column: title, logo and time as the height allows.
 * @param {object} slot the span with its `column` and `columns`
 * @param {number} firstHour the hour at the top of the column
 * @returns {HTMLElement} the block
 */
function agendaEventBlock(slot, firstHour) {
  const event = slot.event;
  const block = el('span', 'ag-bl ' + event.cat);
  block.style.top = 'calc(' + (slot.start - firstHour) + ' * var(--ag-h) + 1px)';
  block.style.height = 'calc(' + (slot.end - slot.start) + ' * var(--ag-h) - 2px)';
  block.style.left = 'calc(' + (slot.column / slot.columns) * AGENDA_PERCENT + '% + 2px)';
  block.style.width = 'calc(' + AGENDA_PERCENT / slot.columns + '% - 4px)';
  block.title = event.titre;
  const hourHeight =
    window.innerWidth > AGENDA_WIDE_SCREEN_PX
      ? AGENDA_HOUR_HEIGHT_WIDE_PX
      : AGENDA_HOUR_HEIGHT_NARROW_PX;
  const height = (slot.end - slot.start) * hourHeight;
  let rows = Math.max(1, Math.floor((height - AGENDA_BLOCK_PADDING_PX) / AGENDA_BLOCK_TEXT_ROW_PX));
  const images = agendaImages(event);
  const name = el('b', null, event.court || event.titre);
  if (images.length && rows > AGENDA_TITLE_ONLY_MAX_ROWS) {
    const logos = el('span', 'ag-bl-lg');
    images.forEach((image) => {
      logos.appendChild(image);
    });
    block.appendChild(logos);
    rows--;
  }
  name.style.webkitLineClamp = rows > AGENDA_TITLE_ONLY_MAX_ROWS ? rows - 1 : rows;
  block.appendChild(name);
  if (rows > AGENDA_TITLE_ONLY_MAX_ROWS)
    block.appendChild(el('time', null, event.score || rkShortDate(event.heure, 'heure')));
  return block;
}

/**
 * Builds the « now » line of today's column, moved every minute and dropped when its column
 * leaves the page.
 * @param {{ min: number, max: number }} hours the first and last hour of the column
 * @returns {HTMLElement} the line
 */
function agendaNowMarker(hours) {
  const marker = el('i', 'ag-maint');
  const moveMarker = () => {
    const now = new Date();
    const hour = now.getHours() + now.getMinutes() / AGENDA_MINUTES_PER_HOUR;
    marker.style.display = hour < hours.min || hour > hours.max ? 'none' : '';
    marker.style.top = 'calc(' + (hour - hours.min) + ' * var(--ag-h))';
  };
  const timer = setInterval(() => {
    if (!document.contains(marker)) clearInterval(timer);
    else moveMarker();
  }, AGENDA_NOW_REFRESH_MS);
  moveMarker();
  return marker;
}

/**
 * Builds the column of a day in the week view: its timed events, overlapping ones side by side,
 * and the « now » line when it is today.
 * @param {object} ctx the agenda context
 * @param {string} key the day key
 * @param {{ min: number, max: number }} hours the first and last hour of the grid
 * @returns {HTMLElement} the column
 */
function agendaColumn(ctx, key, hours) {
  const { byDay, today } = ctx;
  const column = el(
    'div',
    'ag-col' + (key < today ? ' passe' : '') + (agendaIsWeekend(agendaDateOf(key)) ? ' we' : '')
  );
  let group = [];
  let groupEnd = 0;
  column.onclick = () => {
    agendaChoose(ctx, key);
  };
  /* overlapping ones, side by side */
  const slots = (byDay[key] || [])
    .filter((event) => event.heure)
    .map(agendaEventHours)
    .sort((first, second) => first.start - second.start);
  slots.forEach((slot) => {
    if (slot.start >= groupEnd && group.length) {
      agendaCloseGroup(group);
      group = [];
    }
    group.push(slot);
    groupEnd = Math.max(groupEnd, slot.visibleEnd);
  });
  agendaCloseGroup(group);
  slots.forEach((slot) => {
    column.appendChild(agendaEventBlock(slot, hours.min));
  });
  if (key === today) column.appendChild(agendaNowMarker(hours));
  return column;
}

/**
 * The first and last hour of the week grid: 8 to 21, widened to every timed event of the week.
 * @param {object} ctx the agenda context
 * @param {Date[]} days the seven days of the week
 * @returns {{ min: number, max: number }} the hour range
 */
function agendaWeekHours(ctx, days) {
  const hours = { min: AGENDA_DEFAULT_FIRST_HOUR, max: AGENDA_DEFAULT_LAST_HOUR };
  days.forEach((date) => {
    (ctx.byDay[rkIsoDay(date)] || []).forEach((event) => {
      if (event.heure) {
        const span = agendaEventHours(event);
        hours.min = Math.min(hours.min, Math.floor(span.start));
        hours.max = Math.max(hours.max, Math.ceil(span.end));
      }
    });
  });
  return hours;
}

/**
 * Builds the header cell of a day in the week view: weekday, number and weather.
 * @param {object} ctx the agenda context
 * @param {Date} date the day
 * @param {number} index the day's position in the week (0 = Monday)
 * @returns {HTMLButtonElement} the cell
 */
function agendaWeekHeadCell(ctx, date, index) {
  const { today, state, weather } = ctx;
  const key = rkIsoDay(date);
  const button = el(
    'button',
    'ag-j ag-sj' +
      (key < today ? ' passe' : '') +
      (key === today ? ' auj' : '') +
      (agendaIsWeekend(date) ? ' we' : '') +
      (key === state.selectedDayKey ? ' choisi' : '')
  );
  const forecast = weather[key];
  const label = el('span', 'ag-sj-l');
  button.type = 'button';
  button.dataset.j = key;
  button.setAttribute('aria-pressed', key === state.selectedDayKey ? 'true' : 'false');
  button.setAttribute('aria-label', rkShortDate(key, 'jour'));
  button.onclick = () => {
    agendaChoose(ctx, key);
  };
  label.appendChild(el('small', null, RK_WEEK_SHORT[index]));
  label.appendChild(el('span', 'ag-num', String(date.getDate())));
  button.appendChild(label);
  if (forecast) button.appendChild(agendaWeatherBadge(forecast));
  return button;
}

/**
 * Draws the week view: day headers, the all-day lanes and one hour column per day.
 * @param {object} ctx the agenda context
 */
function agendaRenderWeek(ctx) {
  const monday = agendaMonday(agendaDateOf(ctx.state.viewedDayKey));
  const days = [];
  const week = el('div', 'ag-sem');
  const headRow = el('div', 'ag-sl ag-sent');
  const lanesRow = el('div', 'ag-sl ag-sjr');
  const columnsRow = el('div', 'ag-sl ag-sco');
  const hoursLabels = el('div', 'ag-hs');
  for (let i = 0; i < AGENDA_DAYS_PER_WEEK; i++) days.push(agendaAddDays(monday, i));
  const lastDay = days[AGENDA_DAYS_PER_WEEK - 1];
  agendaSetTitle(
    ctx,
    days[0].getMonth() === lastDay.getMonth()
      ? RK_MONTHS[lastDay.getMonth()]
      : RK_MONTHS[days[0].getMonth()].slice(0, AGENDA_MONTH_ABBREVIATION_LENGTH) +
          '. – ' +
          RK_MONTHS[lastDay.getMonth()].slice(0, AGENDA_MONTH_ABBREVIATION_LENGTH) +
          '.',
    lastDay.getFullYear() + ' · semaine ' + agendaWeekNumber(monday)
  );
  const hours = agendaWeekHours(ctx, days);
  week.style.setProperty('--ag-n', hours.max - hours.min);
  headRow.appendChild(el('span'));
  lanesRow.appendChild(el('span'));
  for (let i = hours.min; i < hours.max; i++) hoursLabels.appendChild(el('span', null, i + ' h'));
  columnsRow.appendChild(hoursLabels);
  const lanes = agendaLanes(
    ctx,
    days.map((date) => rkIsoDay(date)),
    (event) => !event.heure
  );
  days.forEach((date, index) => {
    const key = rkIsoDay(date);
    const lanesCell = el('div', 'ag-sjc' + (agendaIsWeekend(date) ? ' we' : ''));
    headRow.appendChild(agendaWeekHeadCell(ctx, date, index));
    lanesCell.appendChild(agendaStack(lanes[index]));
    lanesRow.appendChild(lanesCell);
    columnsRow.appendChild(agendaColumn(ctx, key, hours));
  });
  week.appendChild(headRow);
  week.appendChild(lanesRow);
  week.appendChild(columnsRow);
  ctx.grid.appendChild(week);
}

/**
 * Swaps the pictogram of a list row for the event's logos, or its brand badge.
 * @param {HTMLElement} row the list row built by rkListRow
 * @param {object} event the agenda event
 * @returns {HTMLElement} the same row
 */
function agendaPlacePicto(row, event) {
  const icon = row.querySelector('.rk-li-pic');
  const images = agendaImages(event);
  if (images.length) {
    icon.textContent = '';
    icon.classList.add('rk-a-logo');
    if (images.length > 1) icon.classList.add('ag-duo');
    images.forEach((image) => {
      icon.appendChild(image);
    });
  } else if (event.cat === 'agenda') rkApplyBrandBadge(icon, event.titre, { category: event.cat });
  return row;
}

/**
 * Builds the list row of an event in the day panel, with its route link for upcoming events.
 * @param {object} ctx the agenda context
 * @param {object} event the agenda event
 * @param {string} key the day key
 * @returns {HTMLElement} the row
 */
function agendaDayRow(ctx, event, key) {
  const when = el('span', 'ag-lh');
  if (event.score) when.appendChild(el('b', null, event.score));
  else if (event.heure) {
    when.appendChild(el('b', null, rkShortDate(event.heure, 'heure')));
    if (event.fin) when.appendChild(el('small', null, rkShortDate(event.fin, 'heure')));
  } else if (event.cat === 'agenda' || event.cat === 'sport')
    when.appendChild(el('small', null, 'Journée'));
  const route =
    event.itineraire && key >= ctx.today
      ? rkRowAction('Itinéraire', { icon: 'navigation', href: event.itineraire })
      : null;
  return agendaPlacePicto(
    rkListRow({
      picture: agendaPictogram(event),
      title: event.titre,
      subtitle: [
        event.trajet_min ? 'Partir à ' + rkShortDate(event.depart, 'heure') : '',
        event.lieu,
        event.detail,
        event.trajet_min ? event.trajet_min + ' min de route' : '',
      ]
        .filter(Boolean)
        .join(' · '),
      trailing: [route, when],
    }),
    event
  );
}

/**
 * Lists the next events after the selected day, each with its day key.
 * @param {object} ctx the agenda context
 * @param {string} key the selected day key
 * @returns {Array<{ dayKey: string, event: object }>} up to five upcoming events
 */
function agendaUpcoming(ctx, key) {
  const { dates, byDay, today } = ctx;
  const from = key < today ? today : key;
  const upcoming = [];
  dates.forEach((dayKey) => {
    if (dayKey < from || (dayKey === from && key >= today)) return;
    byDay[dayKey].forEach((event) => {
      if (
        upcoming.length < AGENDA_UPCOMING_MAX &&
        !event.avant &&
        event.cat !== 'budget' &&
        event.cat !== 'ferie'
      )
        upcoming.push({ dayKey, event });
    });
  });
  return upcoming;
}

/**
 * Draws the « À venir » list under the day panel. The date opens the second line: on the right it
 * cut the titles on a phone.
 * @param {object} ctx the agenda context
 * @param {Array<{ dayKey: string, event: object }>} upcoming the upcoming events
 */
function agendaAppendUpcoming(ctx, upcoming) {
  const columnTitle = el('div', 'rk-col-t');
  const list = el('ul', 'rk-liste');
  columnTitle.appendChild(el('b', null, 'À venir'));
  ctx.panel.appendChild(columnTitle);
  upcoming.forEach(({ dayKey, event }) => {
    list.appendChild(
      agendaPlacePicto(
        rkListRow({
          picture: agendaPictogram(event),
          title: event.cat === 'anniv' ? event.titre : event.court || event.titre,
          subtitle: [
            rkShortDate(dayKey),
            event.heure ? rkShortDate(event.heure, 'heure') : '',
            event.lieu,
          ]
            .filter(Boolean)
            .join(' · '),
          onOpen: () => {
            agendaGoTo(ctx, dayKey);
          },
        }),
        event
      )
    );
  });
  ctx.panel.appendChild(list);
}

/**
 * Draws the panel of the selected day: its date and weather, its events, then the upcoming ones
 * (or the caller's own continuation).
 * @param {object} ctx the agenda context
 * @returns {*} whatever the options' `afterDay` returns, when it is used
 */
function agendaRenderDay(ctx) {
  const { state, byDay, weather, panel, options } = ctx;
  const key = state.selectedDayKey;
  const events = byDay[key] || [];
  const forecast = weather[key];
  const heading = el('div', 'ag-jt');
  const headingText = el('div', 'ag-jt-tx');
  panel.textContent = '';
  const dayLabel = el('b', null, pacingUpdate(rkShortDate(key)));
  dayLabel.appendChild(el('span', 'ag-jt-rel', ' · ' + rkShortDate(key, 'rel')));
  headingText.appendChild(dayLabel);
  heading.appendChild(headingText);
  /* day header in text, relative time after it (« Dates » charter) */
  if (forecast) {
    const weatherBox = el('div', 'ag-jm');
    weatherBox.appendChild(createIcon(weatherIconName(forecast.libelle)));
    weatherBox.appendChild(el('b', null, forecast.tmax + '°'));
    weatherBox.appendChild(el('small', null, forecast.tmin + '°'));
    weatherBox.title = forecast.libelle;
    heading.appendChild(weatherBox);
  }
  panel.appendChild(heading);
  if (events.length) {
    const list = el('ul', 'rk-liste');
    (options.dayRows
      ? options.dayRows(events, key)
      : events.map((event) => agendaDayRow(ctx, event, key))
    ).forEach((row) => {
      list.appendChild(row);
    });
    panel.appendChild(list);
  } else panel.appendChild(el('div', 'ag-rien', options.emptyText || 'Rien de prévu'));
  if (options.afterDay) return options.afterDay(panel, (dayKey) => agendaGoTo(ctx, dayKey));
  const upcoming = agendaUpcoming(ctx, key);
  if (upcoming.length) agendaAppendUpcoming(ctx, upcoming);
}

/**
 * Redraws the whole calendar: view buttons, grid, arrows and day panel.
 * @param {object} ctx the agenda context
 */
function agendaRenderAll(ctx) {
  ctx.views.update(ctx.view);
  ctx.grid.textContent = '';
  if (ctx.view === 'mois') agendaRenderMonth(ctx);
  else agendaRenderWeek(ctx);
  agendaUpdateBounds(ctx);
  agendaRenderDay(ctx);
}

/**
 * Indexes the wire days by date and tags each event with its category.
 * @param {object} block the agenda block (`calendrier` or `jours`, `meteo`)
 * @returns {{ byDay: object, weather: object, dates: string[] }} events by day key, forecasts and
 *   the sorted day keys
 */
function agendaIndexDays(block) {
  const byDay = {};
  (block.calendrier || block.jours || []).forEach((day) => {
    byDay[day.date] = day.evenements || [];
    byDay[day.date].forEach((event) => {
      event.cat = event.cat || (event.sport ? 'sport' : 'agenda');
    });
  });
  return { byDay, weather: block.meteo || {}, dates: Object.keys(byDay).sort() };
}

/**
 * Builds the tools of the calendar header: the caller's legend, « Aujourd’hui » and the
 * month/week switch.
 * @param {object} ctx the agenda context
 * @returns {HTMLElement} the tools
 */
function agendaBuildTools(ctx) {
  const { options, today, state } = ctx;
  const tools = el('div', 'ag-outils');
  ctx.views = rkMiniSegments(AGENDA_VIEWS, ctx.view, (view) => {
    ctx.view = view;
    writeLocalStorage('perso:agenda:vue', ctx.view);
    state.viewedDayKey = state.selectedDayKey;
    agendaRenderAll(ctx);
  });
  if (options.legend) tools.appendChild(options.legend);
  tools.appendChild(
    rkButton('Aujourd’hui', {
      onClick: (_button, event) => {
        event.stopPropagation();
        agendaGoTo(ctx, today);
      },
    })
  );
  if (!options.hideViews) tools.appendChild(ctx.views);
  return tools;
}

/**
 * Builds the calendar's frame: header with title, arrows and tools, the grid and the day panel,
 * and stores the pieces the drawing steps need in the context.
 * @param {object} ctx the agenda context
 */
function agendaBuildShell(ctx) {
  const { options } = ctx;
  const header = el('div', 'ag-tete');
  const nav = el('div', 'ag-nav');
  ctx.title = el('div', 'ag-titre');
  [ctx.previousButton, ctx.nextButton] = rkStepButtons({
    labels: ['Précédent', 'Suivant'],
    onStep: (step) => agendaShift(ctx, step),
  });
  ctx.grid = el('div', 'ag-grille');
  ctx.panel = el('section', 'ag-jour');
  nav.append(ctx.previousButton, ctx.nextButton);
  header.appendChild(ctx.title);
  header.appendChild(nav);
  header.appendChild(agendaBuildTools(ctx));
  ctx.root.appendChild(header);
  ctx.root.appendChild(ctx.grid);
  if (options.hideDayPanel) ctx.root.classList.add('sans-jour');
  else ctx.root.appendChild(ctx.panel);
  if (options.className)
    options.className.split(' ').forEach((className) => {
      ctx.root.classList.add(className);
    });
}

/**
 * Renders the agenda calendar: month, week and day views of the agenda, the sessions and the
 * weather of each day. Also used by the analysis charts (sessions calendar), which pass options.
 * @param {{ calendrier: Array<object>, options?: AgendaOptions }} block `calendrier` (days with
 *   their events, wire shape) and `options` (view settings, created by the JS)
 * @returns {HTMLElement} the calendar card
 */
function renderAgendaBlock(block) {
  const options = block.options || {};
  const today = rkIsoDay(new Date());
  const state = options.state || AGENDA_STATE;
  const ctx = {
    options,
    today,
    state,
    ...agendaIndexDays(block),
    view: !options.hideViews && readStorage('perso:agenda:vue') === 'semaine' ? 'semaine' : 'mois',
  };
  if (state.lastTodayKey !== today) {
    state.lastTodayKey = today;
    state.selectedDayKey = state.viewedDayKey = options.openDay || today;
  }
  ctx.root = el('div', 'ag-cal');
  agendaBuildShell(ctx);
  agendaRenderAll(ctx);
  return ctx.root;
}
