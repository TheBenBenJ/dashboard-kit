/*
 * Reminders and tasks on the days of the home page: drag one onto a day, open it, plan the shopping
 * with its list. A dated task is a one-off task with a due date (`echeance`), followed by Google
 * Tasks; a line of « Rappels » comes from the page itself, so moving it only hides it until its
 * day, on every device (`perso:report:<key>`).
 */

const REMINDER_POSTPONED_PREFIX = 'perso:report:';
const REMINDER_SHOPPING_LABEL = 'Courses';
const REMINDER_DAYS_PER_WEEK = 7;
const REMINDER_LIST_ROWS = 10; // height of the field that holds the products

/**
 * The seven days ahead in the page's data; none on a page without any calendar.
 * @param {Brief} brief
 * @returns {Array<object>}
 */
function reminderWeekDays(brief) {
  return (brief.semaine || {}).jours || [];
}

/**
 * The seven days ahead, as drop targets.
 * @param {Brief} brief
 * @param {string|null} [current] - the day it is already on
 * @returns {Array<DayTarget>}
 */
function reminderDays(brief, current) {
  return reminderWeekDays(brief).map((day) => ({
    date: day.date,
    day: day.jour,
    num: String(day.num),
    today: Boolean(day.auj),
    disabled: day.date === current,
  }));
}

/**
 * The days a row can be dropped on, or null on a page that cannot save.
 * @param {Brief} brief
 * @param {string|null} current
 * @returns {Array<DayTarget>|null}
 */
function reminderDropDays(brief, current) {
  const days = SYNC_ENABLED ? reminderDays(brief, current) : [];
  return days.length ? days : null;
}

/** Redraws the home page after a change of its data, its open sheet closed first. */
function reminderRedraw() {
  document.getElementById('rk-lecteur')?.__close?.();
  navRedraw(currentTabId());
}

/**
 * The mark of a dated task on its day, as `_add_week_task_markers` (build/calendar/week.py) sends it.
 * @param {WeekTask} task
 * @returns {Object}
 */
function reminderTaskMark(task) {
  const count = (task.liste || []).length;
  return {
    cat: 'tache',
    ico: count ? 'courses' : 'checks',
    heure: '',
    titre: task.libelle,
    detail: count ? count + (count > 1 ? ' produits' : ' produit') : '',
    fait: task.fait,
    tache: task,
    theme: 'accueil',
  };
}

/**
 * Puts a task on a day in the page's data: its mark in the week, and its line in « Tâches », which
 * only holds this week's.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @param {string|null} date - null for no day
 * @returns {void}
 */
function reminderSetDay(brief, task, date) {
  const moved = {
    ...task,
    echeance: date,
    sous: date ? 'pour le ' + rkShortDate(date, 'court') : '',
  };
  reminderWeekDays(brief).forEach((day) => {
    day.marques = day.marques.filter((mark) => mark.tache?.cle !== task.cle);
    if (day.date === date) day.marques.push(reminderTaskMark(moved));
  });
  const { items } = brief.taches_semaine;
  const position = items.findIndex((item) => item.cle === task.cle);
  const isThisWeek = !date || date <= reminderSunday(brief.date);
  if (position >= 0) items.splice(position, 1, ...(isThisWeek ? [moved] : []));
  else if (isThisWeek) items.push(moved);
}

/**
 * The Sunday of a day's week.
 * @param {string} isoDate
 * @returns {string}
 */
function reminderSunday(isoDate) {
  const day = new Date(isoDate + 'T12:00:00');
  day.setDate(day.getDate() + ((REMINDER_DAYS_PER_WEEK - day.getDay()) % REMINDER_DAYS_PER_WEEK));
  return rkShortDateFromInstant(day).slice(0, isoDate.length);
}

/**
 * Moves a dated task: shown at once, then sent; a refusal puts it back.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @param {string|null} date
 * @returns {void}
 */
function reminderMoveTask(brief, task, date) {
  const before = task.echeance || null;
  reminderSetDay(brief, task, date);
  reminderRedraw();
  navTaskSend('/tasks', { action: 'deplacer', cle: task.cle, vers: date })
    .then(() => {
      const moved = { ...task, echeance: date };
      rkUndoBar(task.libelle + ' : ' + (date ? rkShortDate(date) : 'sans date'), () =>
        reminderMoveTask(brief, moved, before)
      );
    })
    .catch((error) => {
      reminderSetDay(brief, task, before);
      reminderRedraw();
      rkUndoBar('« ' + task.libelle + ' » pas déplacé : ' + error.message + '.');
    });
}

/**
 * Lets the one-off tasks of « Tâches » be dragged to a day.
 * @param {Brief} brief
 * @param {Array<WeekTask>} tasks
 * @returns {DayDrop}
 */
function reminderTaskDrop(brief, tasks) {
  const find = (key) => tasks.find((task) => task.cle === key);
  return {
    daysOf(key) {
      const task = find(key);
      // only a one-off task has a day, null until it gets one
      return task && 'echeance' in task ? reminderDropDays(brief, task.echeance) : null;
    },
    onDrop: (key, date) => reminderMoveTask(brief, find(key), date),
  };
}

/**
 * Lets the reminders of the day shown under the week be dragged to another one.
 * @param {Brief} brief
 * @param {Array<Object>} marks - the marks shown, whose title is the row's key
 * @returns {DayDrop}
 */
function reminderMarkDrop(brief, marks) {
  const find = (key) => marks.find((mark) => mark.titre === key && (mark.tache || mark.reporte));
  return {
    daysOf(key) {
      const mark = find(key);
      if (!mark) return null;
      return reminderDropDays(brief, mark.tache ? mark.tache.echeance : mark.jourReporte);
    },
    onDrop(key, date) {
      const { tache: task, reporte: tile } = find(key);
      if (task) reminderMoveTask(brief, task, date);
      else reminderPostpone(brief, tile, date);
    },
  };
}

/**
 * The key of a « Rappels » line, the same on every device and from one day to the next.
 * @param {Brief} brief
 * @param {Object} tile - the line (`tuiles` entry)
 * @returns {string}
 */
function reminderTileKey(brief, tile) {
  const itemKey = tile.ref ? navTodoItemKey(brief, tile) : null;
  return itemKey || tile.rappel || tile.cle || tile.titre;
}

/**
 * The day a « Rappels » line was moved to, when it is still ahead.
 * @param {Brief} brief
 * @param {Object} tile
 * @returns {string|null}
 */
function reminderIsPostponed(brief, tile) {
  const date = readStorage(REMINDER_POSTPONED_PREFIX + reminderTileKey(brief, tile));
  return date && date > brief.date ? date : null;
}

/**
 * Shows the moved « Rappels » lines on their day of the week. Safe to call again.
 * @param {Brief} brief
 * @returns {void}
 */
function reminderMarkPostponed(brief) {
  const days = reminderWeekDays(brief);
  days.forEach((day) => {
    day.marques = day.marques.filter((mark) => !mark.reporte);
  });
  (brief.tuiles || []).forEach((tile) => {
    const date = reminderIsPostponed(brief, tile);
    const day = days.find((entry) => entry.date === date);
    if (!day) return;
    day.marques.push({
      cat: 'tache',
      ico: tile.ico || 'checks',
      heure: '',
      titre: tile.titre,
      detail: tile.motif || '',
      theme: tile.theme,
      reporte: tile,
      jourReporte: date,
    });
  });
}

/**
 * Moves a « Rappels » line to a day; today brings it back to its card.
 * @param {Brief} brief
 * @param {Object} tile
 * @param {string|null} date
 * @returns {void}
 */
function reminderPostpone(brief, tile, date) {
  const key = REMINDER_POSTPONED_PREFIX + reminderTileKey(brief, tile);
  const before = readStorage(key);
  writeStorage(key, date > brief.date ? date : null);
  reminderRedraw();
  rkUndoBar(tile.titre + ' : ' + rkShortDate(date || brief.date), () =>
    reminderPostpone(brief, tile, before)
  );
}

/**
 * Lets the lines of « Rappels » be dragged to a day. A treatment reminder stays on its day.
 * @param {Brief} brief
 * @returns {DayDrop}
 */
function reminderTileDrop(brief) {
  const find = (key) => brief.tuiles.find((tile) => reminderTileKey(brief, tile) === key);
  return {
    daysOf: (key) => (find(key).rappel ? null : reminderDropDays(brief, brief.date)),
    onDrop: (key, date) => reminderPostpone(brief, find(key), date),
  };
}

/**
 * The button of a task that opens its list.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @returns {HTMLElement}
 */
function reminderListButton(brief, task) {
  return rkButton('Liste', {
    mini: true,
    onClick: (_button, event) => {
      event.stopPropagation(); // the line itself ticks the task
      reminderOpenSheet(brief, task);
    },
  });
}

/**
 * The sheet of a dated task: its day, its products to tick, and how to remove it.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @returns {void}
 */
function reminderOpenSheet(brief, task) {
  rkOpenSheetModal({
    title: task.libelle,
    subtitle: task.echeance ? rkShortDate(task.echeance) : '',
    footer: SYNC_ENABLED
      ? (dismiss) =>
          rkButton('Supprimer le rappel', {
            confirm: true,
            onClick: () => {
              dismiss();
              reminderRemove(brief, task);
            },
          })
      : null,
    fill(area) {
      if (SYNC_ENABLED)
        area.appendChild(
          rkDayChoices(reminderDays(brief), task.echeance, (date) => {
            if (date !== task.echeance) reminderMoveTask(brief, task, date);
          })
        );
      const products = task.liste || [];
      if (products.length) {
        const zone = area.appendChild(el('div', 'liste rk-reminder-list'));
        products.forEach((product) => {
          zone.appendChild(reminderProductRow(task, product));
        });
      }
    },
  });
}

/**
 * One product of the list, ticked once in the basket.
 * @param {WeekTask} task
 * @param {string} product
 * @returns {HTMLElement}
 */
function reminderProductRow(task, product) {
  const row = el('label', 'liste-item');
  const key = 'perso:liste:' + task.cle + ':' + product;
  const checkbox = row.appendChild(el('input'));
  checkbox.type = 'checkbox';
  checkbox.checked = readStorage(key) === '1';
  row.classList.toggle('off', checkbox.checked);
  checkbox.onchange = () => {
    writeStorage(key, checkbox.checked ? '1' : null);
    row.classList.toggle('off', checkbox.checked);
  };
  row.appendChild(el('span', 'n', product));
  return row;
}

/**
 * Removes a dated task from the page, then on the server; a refusal puts it back.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @returns {void}
 */
function reminderRemove(brief, task) {
  reminderForget(brief, task);
  reminderRedraw();
  navTaskSend('/tasks', { action: 'supprimer', cle: task.cle })
    .then(() =>
      rkUndoBar(task.libelle + ' supprimé', () =>
        reminderAdd(brief, task.libelle, task.echeance, task.liste)
      )
    )
    .catch((error) => {
      reminderSetDay(brief, task, task.echeance);
      reminderRedraw();
      rkUndoBar('« ' + task.libelle + ' » pas supprimé : ' + error.message + '.');
    });
}

/**
 * Takes a task out of the page's data.
 * @param {Brief} brief
 * @param {WeekTask} task
 * @returns {void}
 */
function reminderForget(brief, task) {
  const { taches_semaine: week, semaine } = brief;
  week.items = week.items.filter((item) => item.cle !== task.cle);
  semaine.jours.forEach((day) => {
    day.marques = day.marques.filter((mark) => mark.tache?.cle !== task.cle);
  });
}

/**
 * Adds a dated task, with its list when it has one; the server gives its key.
 * @param {Brief} brief
 * @param {string} label
 * @param {string} date
 * @param {string[]} [products]
 * @returns {Promise<void>} rejects with a message to show
 */
function reminderAdd(brief, label, date, products) {
  const body = { action: 'ajouter', libelle: label, echeance: date, liste: products };
  return navTaskSend('/tasks', body).then(({ tache }) => {
    const task = products ? { ...tache, liste: products } : tache;
    reminderSetDay(brief, task, date);
    reminderRedraw();
    rkUndoBar(label + ' : ' + rkShortDate(date), () =>
      reminderRemove(brief, { ...task, echeance: date })
    );
  });
}

/**
 * « Planifier », on the shopping list: a reminder on a day, with the ticked products.
 * @param {Brief} brief
 * @param {function(): string[]} productsOf - the products ticked now
 * @returns {HTMLElement}
 */
function groceryPlanButton(brief, productsOf) {
  return rkButton('Planifier', {
    onClick: (_button, event) => {
      event.stopPropagation();
      groceryOpenPlanning(brief, productsOf());
    },
  });
}

/**
 * The sheet that plans the shopping: its day, and the products, one a line, to correct freely.
 * @param {Brief} brief
 * @param {string[]} products
 * @returns {void}
 */
function groceryOpenPlanning(brief, products) {
  const days = reminderDays(brief);
  let { date } = days[1] || days[0];
  let input;
  const status = el('div', 'note');
  status.setAttribute('role', 'status');
  rkOpenSheetModal({
    title: 'Planifier les courses',
    footer: (dismiss) =>
      rkButton('Planifier', {
        primary: true,
        onClick: () => {
          const lines = input.value.split('\n').map((line) => line.trim());
          return reminderAdd(brief, REMINDER_SHOPPING_LABEL, date, lines.filter(Boolean)).then(
            dismiss,
            (error) => {
              status.textContent = 'Pas planifiées : ' + error.message + '.';
            }
          );
        },
      }),
    fill(area) {
      area.appendChild(
        rkDayChoices(days, date, (chosen) => {
          date = chosen;
        })
      );
      const field = area.appendChild(el('label', 'rk-ch'));
      field.appendChild(el('span', 'rk-ch-l', 'Ta liste, un produit par ligne'));
      input = field.appendChild(el('textarea'));
      input.rows = REMINDER_LIST_ROWS;
      input.value = products.join('\n');
      area.appendChild(status);
    },
  });
}
