const REMINDER_POSTPONED_PREFIX = 'perso:report:';
const REMINDER_SHOPPING_LABEL = 'Courses';
const REMINDER_DAYS_PER_WEEK = 7;
const REMINDER_LIST_ROWS = 10;
function reminderWeekDays(brief) {
  return (brief.semaine || {}).jours || [];
}
function reminderDays(brief, current) {
  return reminderWeekDays(brief).map((day) => ({
    date: day.date,
    day: day.jour,
    num: String(day.num),
    today: Boolean(day.auj),
    disabled: day.date === current,
  }));
}
function reminderDropDays(brief, current) {
  const days = SYNC_ENABLED ? reminderDays(brief, current) : [];
  return days.length ? days : null;
}
function reminderRedraw() {
  document.getElementById('rk-lecteur')?.__close?.();
  navRedraw(currentTabId());
}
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
function reminderSunday(isoDate) {
  const day = new Date(isoDate + 'T12:00:00');
  day.setDate(day.getDate() + ((REMINDER_DAYS_PER_WEEK - day.getDay()) % REMINDER_DAYS_PER_WEEK));
  return rkShortDateFromInstant(day).slice(0, isoDate.length);
}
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
function reminderTaskDrop(brief, tasks) {
  const find = (key) => tasks.find((task) => task.cle === key);
  return {
    daysOf(key) {
      const task = find(key);
      return task && 'echeance' in task ? reminderDropDays(brief, task.echeance) : null;
    },
    onDrop: (key, date) => reminderMoveTask(brief, find(key), date),
  };
}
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
function reminderTileKey(brief, tile) {
  const itemKey = tile.ref ? navTodoItemKey(brief, tile) : null;
  return itemKey || tile.rappel || tile.cle || tile.titre;
}
function reminderIsPostponed(brief, tile) {
  const date = readStorage(REMINDER_POSTPONED_PREFIX + reminderTileKey(brief, tile));
  return date && date > brief.date ? date : null;
}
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
function reminderPostpone(brief, tile, date) {
  const key = REMINDER_POSTPONED_PREFIX + reminderTileKey(brief, tile);
  const before = readStorage(key);
  writeStorage(key, date > brief.date ? date : null);
  reminderRedraw();
  rkUndoBar(tile.titre + ' : ' + rkShortDate(date || brief.date), () =>
    reminderPostpone(brief, tile, before)
  );
}
function reminderTileDrop(brief) {
  const find = (key) => brief.tuiles.find((tile) => reminderTileKey(brief, tile) === key);
  return {
    daysOf: (key) => (find(key).rappel ? null : reminderDropDays(brief, brief.date)),
    onDrop: (key, date) => reminderPostpone(brief, find(key), date),
  };
}
function reminderListButton(brief, task) {
  return rkButton('Liste', {
    mini: true,
    onClick: (_button, event) => {
      event.stopPropagation();
      reminderOpenSheet(brief, task);
    },
  });
}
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
function reminderForget(brief, task) {
  const { taches_semaine: week, semaine } = brief;
  week.items = week.items.filter((item) => item.cle !== task.cle);
  semaine.jours.forEach((day) => {
    day.marques = day.marques.filter((mark) => mark.tache?.cle !== task.cle);
  });
}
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
function groceryPlanButton(brief, productsOf) {
  return rkButton('Planifier', {
    onClick: (_button, event) => {
      event.stopPropagation();
      groceryOpenPlanning(brief, productsOf());
    },
  });
}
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
