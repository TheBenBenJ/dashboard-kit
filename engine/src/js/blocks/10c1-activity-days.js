const ACTIVITY_DEFAULT_SUBJECT = 'Serveur et ménage';
const ACTIVITY_SUBJECTS = [
  {
    title: 'Tickets',
    sky: 'rk-sky-stage',
    tint: 'rk-o-rose-t',
    ids: ['ticket-watch.service', 'tickets'],
  },
  {
    title: 'Mise en production',
    sky: 'rk-sky-horizon',
    tint: 'rk-o-nuit-t',
    ids: ['deploy-watch.service'],
  },
  {
    title: 'Mails et agenda',
    sky: 'rk-sky-aurora',
    tint: 'rk-o-ciel-t',
    ids: [
      'mail-sorting.service',
      'outlook-sorting.service',
      'mail-attachments.service',
      'mail-bookings.service',
    ],
  },
  {
    title: 'Fichiers et musique',
    sky: 'rk-sky-table',
    tint: 'rk-o-tele-t',
    ids: ['file-sorting.service', 'vat-check.service', 'spotify-sorting.service'],
  },
  { title: ACTIVITY_DEFAULT_SUBJECT, sky: 'rk-sky-night', tint: 'rk-o-son-t', ids: [] },
];
const ACTIVITY_CARD_ROWS = 8;
const ACTIVITY_WAITING = ['question', 'bloqué', 'bloqué revue auto', 'à valider'];
const ACTIVITY_NOUNS = {
  commenté: ['commentaire', 'commentaires'],
  'pièce jointe': ['pièce jointe', 'pièces jointes'],
  'règle apprise': ['règle apprise', 'règles apprises'],
  'alerte levée': ['alerte levée', 'alertes levées'],
  'passage terminé': ['passage terminé', 'passages terminés'],
  'spam supprimé': ['spam supprimé', 'spams supprimés'],
  'ticket dépendance': ['ticket de dépendance', 'tickets de dépendance'],
  déployé: ['mise en production', 'mises en production'],
};
const ACTIVITY_PLURAL_WORD = /^(\S*é|libellé|doublon|échec|alerte|question|sorti)(?= |$)/;
function activityCount({ action, count }) {
  const noun = ACTIVITY_NOUNS[action];
  if (noun) return count + '\u00a0' + noun[count > 1 ? 1 : 0];
  return count + '\u00a0' + (count > 1 ? action.replace(ACTIVITY_PLURAL_WORD, '$1s') : action);
}
function activityIsTicket(group) {
  return ACTIVITY_SUBJECTS[0].ids.includes(group.routine) && !!group.key;
}
function activitySubtitle(group) {
  const { actions, status, version } = group;
  if (activityIsTicket(group)) {
    const extras = actions.filter(({ action }) => /^(pièce jointe|commenté)$/.test(action));
    const isWaiting = ACTIVITY_WAITING.includes(status);
    return ['Ticket ' + group.key, isWaiting ? '' : status, ...extras.map(activityCount)]
      .filter(Boolean)
      .join(' · ');
  }
  if (group.count === 1 && !group.key)
    return rkCapitalize(actions[0].action) + ' · ' + group.sample;
  const done = actions.map(activityCount).join(', ');
  return done + (group.key && version ? ' · version ' + version : '');
}
function activityBadge({ failed, status }) {
  if (failed) return rkStatusBadge(failed + (failed > 1 ? ' échecs' : ' échec'), 'rouge');
  if (ACTIVITY_WAITING.includes(status)) return rkStatusBadge(rkCapitalize(status), 'ambre');
  return null;
}
function activityShift(iso, days) {
  const date = new Date(iso + 'T12:00:00');
  date.setDate(date.getDate() + days);
  const pad = (number) => String(number).padStart(2, '0');
  return [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-');
}
function activityEventRow(group, event) {
  const state = sysActivityState(event.action);
  const time = rkShortDate(event.t, 'heure');
  const path = event.from && event.to ? event.from + ' → ' + event.to : event.to || event.from;
  const title = rkCapitalize(event.action);
  return rkListRow({
    picture: SYS_ACTIVITY_ICONS[event.action] || SYS_ROUTINE_ICONS[event.routine] || 'activite',
    title: activityIsTicket(group) ? title : title + ' · ' + event.object,
    subtitle: [path, event.detail].filter(Boolean).join(' · '),
    trailing: [state && rkStatusBadge(state.label, state.tone), el('span', 'rt-next', time)],
    className: 'rt-li',
    onOpen: () => openSystemActivityModal(event, group.label),
  });
}
function activityOpenGroup(group, search) {
  const list = activitySheetList(group);
  const note = el('p', 'note');
  const settle = rkHoldLoading(list, { key: 'fiche-activite', guess: [{ rows: 5 }] });
  const query = new URLSearchParams({
    jour: group.day,
    routine: group.routine,
    cle: group.key,
    q: search,
  });
  const day = rkShortDate(group.day, 'jour');
  rkOpenSheetModal({
    title: group.title,
    subtitle: group.title === group.label ? day : day + ' · ' + group.label,
    footer: activityIsTicket(group) ? (close) => sysUpdateTicketButton(group.key, close) : null,
    fill: (panel) => panel.append(list, note),
  });
  fetch('/system/activity/group?' + query, { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then(({ events, total }) => {
      settle(true);
      list.append(...events.map((event) => activityEventRow(group, event)));
      note.textContent =
        total > events.length
          ? 'Les ' + events.length + ' dernières actions sur ' + total + '.'
          : '';
    })
    .catch(() => {
      settle(false);
      note.textContent = 'Journal injoignable, réessaie.';
    });
}
function activityGroupRow(group, search) {
  const moment = new Date(group.last * SYS_UI_MS_PER_SECOND);
  return rkListRow({
    picture: SYS_REPO_INFO[group.key] || SYS_ROUTINE_ICONS[group.routine] || 'activite',
    title: group.title,
    subtitle: activitySubtitle(group),
    trailing: [
      activityBadge(group),
      el('span', 'rt-next', search ? rkShortDate(group.day) : rkShortDate(moment, 'heure')),
    ],
    className: 'rt-li',
    onOpen: () => activityOpenGroup(group, search),
  });
}
function activityBySubject(groups) {
  const known = ACTIVITY_SUBJECTS.flatMap((subject) => subject.ids);
  return ACTIVITY_SUBJECTS.map((subject) => ({
    subject,
    services: groups.filter((group) =>
      known.includes(group.routine)
        ? subject.ids.includes(group.routine)
        : subject.title === ACTIVITY_DEFAULT_SUBJECT
    ),
  })).filter((entry) => entry.services.length);
}
function activitySheetList(group) {
  const list = el('ul', 'rk-liste');
  const [{ subject }] = activityBySubject([group]);
  list.style.setProperty('--rk-sujet', 'var(--' + subject.tint + ')');
  return list;
}
function activityTotal(count) {
  return formatNumber(count) + (count > 1 ? ' actions' : ' action');
}
function activityDayButton(view, day, result) {
  const { date, count, failed } = day;
  const button = el('button', 'jr-day');
  const [name, number] = rkShortDate(date).split(/\s/);
  const isToday = date === result.today;
  button.type = 'button';
  button.disabled = !count && !isToday;
  button.title = activityDayText(day);
  if (isToday) button.setAttribute('aria-current', 'date');
  button.setAttribute('aria-pressed', String(!view.search.value.trim() && date === result.day));
  const figure = el('b', null, number);
  if (failed) figure.appendChild(el('i', 'jr-failed'));
  button.append(el('span', null, isToday ? 'Auj.' : rkCapitalize(name)), figure);
  button.onclick = () => {
    view.day = isToday ? '' : date;
    view.search.value = '';
    activityRead(view);
  };
  return button;
}
function activityDayText({ count, failed }) {
  if (count == null) return '';
  const total = count ? activityTotal(count) : 'Aucune action';
  return total + (failed ? ', ' + failed + (failed > 1 ? ' échecs' : ' échec') : '');
}
function activityHeading({ day, days, total }, query) {
  const shown = days.find(({ date }) => date === day);
  const heading = el('div', 'jr-title');
  const found = total > 1 ? formatNumber(total) + ' résultats' : total + ' résultat';
  heading.append(
    el('b', null, query ? 'Tous les jours' : rkShortDate(day, 'jour')),
    el('span', null, query ? found : shown ? activityDayText(shown) : '')
  );
  return heading;
}
function activityDrawWeek(view, result) {
  const { days, first, today } = result;
  const start = days[0].date;
  const end = days[days.length - 1].date;
  const [before, after] = rkStepButtons({
    labels: ['Semaine précédente', 'Semaine suivante'],
    onStep: (step) => {
      const day = activityShift(end, step * days.length);
      view.end = day >= today ? '' : day;
      view.day = view.end;
      view.search.value = '';
      activityRead(view);
    },
  });
  before.disabled = !first || start <= first;
  after.disabled = end >= today;
  const strip = el('div', 'jr-days');
  strip.append(before, ...days.map((day) => activityDayButton(view, day, result)), after);
  view.week.replaceChildren(strip, activityHeading(result, view.search.value.trim()));
}
function activityDraw(view, result) {
  const query = view.search.value.trim();
  const drawn = JSON.stringify([query, result]);
  if (view.drawn === drawn) return;
  view.drawn = drawn;
  activityDrawWeek(view, result);
  view.cards.replaceChildren(
    ...routineColumns(activityBySubject(result.groups), {
      row: (group) => activityGroupRow(group, query),
      limit: ACTIVITY_CARD_ROWS,
      empty: query ? 'Rien à ce nom dans le journal.' : 'Rien ce jour-là.',
    })
  );
  const isCut = result.total > result.groups.length;
  view.note.textContent = isCut
    ? 'Les ' + result.groups.length + ' résultats les plus récents sur ' + result.total + '.'
    : '';
}
function activityRead(view) {
  const query = new URLSearchParams({
    jour: view.day,
    fin: view.end,
    q: view.search.value.trim(),
  }).toString();
  view.asked = query;
  view.lastRead = Date.now();
  return fetch('/system/activity/day?' + query, { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then((result) => {
      if (query === view.asked) activityDraw(view, result);
    })
    .catch(() => {
      if (!view.drawn) view.note.textContent = 'Journal injoignable, réessaie.';
    });
}
function renderActivityScreen() {
  const view = {
    day: '',
    end: '',
    search: rkSearchField({
      label: 'Chercher un ticket, un fichier, un mail',
      onInput: () => {
        clearTimeout(view.debounce);
        view.debounce = setTimeout(() => activityRead(view), SEARCH_DEBOUNCE_MS);
      },
    }),
    week: el('div', 'jr-week'),
    note: el('p', 'note sy-retour'),
    cards: el('div', 'rt-cards'),
    drawn: '',
    asked: '',
    lastRead: 0,
  };
  const root = sysCreateBlock(
    'rt',
    (screen, data, settle) => {
      if (!screen.contains(view.search))
        screen.append(view.search, view.week, view.note, view.cards);
      if (Date.now() - view.lastRead > SYS_RELOAD_STALE_MS)
        activityRead(view).then(() => settle(!!view.drawn));
    },
    {
      key: 'activite',
      guess: [{ rows: 1 }, { cards: [[9], [6, 3]] }],
      isDrawnLater: true,
    }
  );
  root.classList.remove('carte');
  return root;
}
