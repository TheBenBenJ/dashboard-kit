ICONS.notifications =
  '<path d="M10.268 21a2 2 0 0 0 3.464 0"/>' +
  '<path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 ' +
  '8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>';
const NOTIF_ICONS = {
  'problems-new': 'rk-oeil',
  'problems-daily': 'sun',
  'server-problems': 'rk-alerte',
  'server-recovered': 'nt-coche',
  'server-boot': 'rk-lever',
  'game-mode': 'manette',
  'vps-watch': 'rk-coeur',
  beszel: 'rk-jauge',
  'deploy-attention': 'tk-admin',
  'deploy-ok': 'rk-camion',
  'tickets-waiting': 'tk-question',
  'tickets-progress': 'tickets',
  mail: 'mail',
  files: 'papiers',
  home: 'maison',
  backups: 'cloud',
  other: 'notifications',
};
const NOTIF_PRIORITIES = {
  1: 'Minimale',
  2: 'Basse, sans son',
  3: 'Normale',
  4: 'Haute',
  5: 'Urgente',
};
const STATE_POLL_MS = 15000;
const STATE_WATCH_MS = 3000;
const NOTIF_RECENT_COUNT = 6;
const NOTIF_MS_PER_SECOND = 1000;
const NOTIF_READ_ONLY =
  'Réglage indisponible : le Dashboard ne peut pas écrire le fichier des groupes coupés ' +
  '(installé avec notifier sur le serveur).';
const NOTIF_STATE = {
  d: null,
  p: null,
  subscribers: [],
  t: null,
  lastRead: 0,
  busy: 0,
};
function notifFetchState(state, url, update) {
  if (state.p) return state.p;
  state.lastRead = Date.now();
  state.p = fetch(url, { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then(update)
    .catch(() => {})
    .then(() => {
      state.p = null;
    });
  return state.p;
}
function notifRedrawSubscribers(state, data) {
  state.subscribers = state.subscribers.filter((subscriber) => document.contains(subscriber.node));
  if (state.busy) return;
  state.subscribers.forEach((subscriber) => {
    try {
      subscriber.redraw(data);
    } catch (error) {
      console.error(error);
    }
  });
}
function notifSubscribeTo({ state, load, node, redraw }) {
  state.subscribers.push({ node: node, redraw: redraw });
  if (state.d) redraw(state.d);
  else load();
  if (state.t) return;
  state.t = setInterval(() => {
    if (!state.subscribers.some((subscriber) => document.contains(subscriber.node))) {
      clearInterval(state.t);
      state.t = null;
      return;
    }
    if (notifIsVisible() && Date.now() - state.lastRead > STATE_POLL_MS) load();
  }, STATE_WATCH_MS);
}
function notifLoadState() {
  return notifFetchState(NOTIF_STATE, '/notifications', notifUpdateState);
}
function notifUpdateState(data) {
  NOTIF_STATE.d = data;
  notifRedrawSubscribers(NOTIF_STATE, data);
}
function notifIsVisible() {
  return (
    !document.hidden && !!document.querySelector('#scene .diapo.active[data-rub="notifications"]')
  );
}
function notifSubscribe(blockRoot, redrawBlock) {
  notifSubscribeTo({
    state: NOTIF_STATE,
    load: notifLoadState,
    node: blockRoot,
    redraw: redrawBlock,
  });
}
function notifCreateBlock(cls, fill, loading) {
  const card = el('div', cls);
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  const settle = rkHoldLoading(card, loading);
  notifSubscribe(card, (data) => {
    settle(data.available);
    hideEnclosingBlock(card, !data.available);
    if (data.available) fill(card, data);
  });
  return card;
}
function notifRenderGroup(data, id) {
  return ((data || {}).groups || []).filter((group) => group.id === id)[0] || null;
}
function notifFormatNumber(quantity, one, many) {
  return quantity + '\u00a0' + (quantity > 1 ? many : one);
}
function notifRenderWeekChart(week) {
  if (!week) return '';
  const sentCount = (week.sent || 0) + (week.failed || 0);
  const muted = week.muted || 0;
  const segments = [];
  if (sentCount) segments.push(notifFormatNumber(sentCount, 'envoyée', 'envoyées'));
  if (muted) segments.push(notifFormatNumber(muted, 'retenue', 'retenues'));
  return segments.length ? segments.join(', ') + ' en 7\u00a0jours' : '';
}
function notifPostJson(url, body) {
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then((response) =>
    response
      .json()
      .catch(() => ({ ok: false, erreur: 'réponse illisible (' + response.status + ')' }))
      .then((reply) => {
        if (!response.ok || !reply.ok)
          throw new Error(reply.erreur || 'refusé (' + response.status + ')');
        return reply;
      })
  );
}
function notifSaveErrorText(error) {
  return (
    'Pas enregistré : ' +
    (error instanceof TypeError ? 'serveur injoignable, réessaie' : error.message)
  );
}
function notifPlaceSwitch(sw, on) {
  sw.classList.toggle('on', on);
  sw.setAttribute('aria-checked', String(on));
  sw.title = on ? 'Reçues sur le téléphone' : 'Coupées : notées ici, rien sur le téléphone';
}
function notifFinishSwitch(sw) {
  NOTIF_STATE.busy--;
  sw.classList.remove('en-cours');
  sw.disabled = false;
}
function notifToggleGroup(sw, group, note) {
  const wanted = !sw.classList.contains('on');
  sw.disabled = true;
  sw.classList.add('en-cours');
  notifPlaceSwitch(sw, wanted);
  NOTIF_STATE.busy++;
  if (note) note.textContent = '';
  notifPostJson('/notifications/group', { id: group.id, on: wanted })
    .then((reply) => {
      notifFinishSwitch(sw);
      notifUpdateState(reply.etat);
    })
    .catch((error) => {
      notifFinishSwitch(sw);
      notifPlaceSwitch(sw, !wanted);
      if (note) note.textContent = notifSaveErrorText(error);
    });
}
function notifRenderSwitch(group, note) {
  const sw = rkMiniSwitch({ label: 'Recevoir sur le téléphone : ' + group.label });
  notifPlaceSwitch(sw, !!group.on);
  if (!(NOTIF_STATE.d || {}).writable) {
    sw.disabled = true;
    sw.title = 'Réglable quand le serveur a le fichier des groupes coupés';
  }
  sw.onclick = (event) => {
    event.stopPropagation();
    notifToggleGroup(sw, group, note);
  };
  return sw;
}
function notifGroupRow({ rowsByKey, group, data, note }) {
  const signature = JSON.stringify([group.label, group.on, group.fixed, !!data.writable]);
  const existing = rowsByKey[group.id];
  if (existing && existing.sig === signature) return existing.n;
  const item = rkListRow({
    picture: NOTIF_ICONS[group.id] || 'notifications',
    title: group.label,
    trailing: group.fixed ? rkStatusBadge('Toujours') : notifRenderSwitch(group, note),
    onOpen: () => {
      openNotifModal(group.id);
    },
  });
  rowsByKey[group.id] = { n: item, sig: signature };
  return item;
}
function notifSectionNode({ rowsByKey, entry, data, note }) {
  const sectionKey = 's:' + entry.section.id;
  let sectionEntry = rowsByKey[sectionKey];
  if (!sectionEntry) {
    const sectionEl = el('div', 'nf-sec');
    const header = el('div', 'rk-col-t');
    const ul = el('ul', 'rk-liste');
    header.appendChild(el('b', null, entry.section.label));
    sectionEl.appendChild(header);
    sectionEl.appendChild(ul);
    sectionEntry = rowsByKey[sectionKey] = { n: sectionEl, ul: ul };
  }
  sysReconcileChildren(
    sectionEntry.ul,
    entry.groups.map((group) => notifGroupRow({ rowsByKey, group, data, note }))
  );
  return sectionEntry.n;
}
function notifSectionsWithGroups(data) {
  return (data.sections || [])
    .map((section) => ({
      section: section,
      groups: (data.groups || []).filter((group) => group.section === section.id),
    }))
    .filter((entry) => entry.groups.length);
}
function notifSheetSwitchRow(panel, group) {
  if (group.fixed) return;
  const noteEl = el('p', 'note nf-note');
  const switchRow = el('div', 'nf-fiche-sw');
  switchRow.appendChild(el('b', null, 'Sur ton téléphone'));
  switchRow.appendChild(notifRenderSwitch(group, noteEl));
  panel.appendChild(switchRow);
  panel.appendChild(noteEl);
}
function notifSheetExamples(panel, group) {
  const examplesHead = el('div', 'rk-col-t');
  examplesHead.appendChild(el('b', null, 'Ce qu’elles disent'));
  panel.appendChild(examplesHead);
  const examples = el('ul', 'rk-liste rk-jl');
  (group.examples || []).forEach((example) => {
    examples.appendChild(
      rkListRow({
        picture: NOTIF_ICONS[group.id] || 'notifications',
        title: example.title,
        subtitle: rkFormatNbsp(example.message),
      })
    );
  });
  panel.appendChild(examples);
}
function notifSheetRecent(panel, data, group) {
  const recent = (data.recent || [])
    .filter((entry) => entry.group === group.id)
    .slice(0, NOTIF_RECENT_COUNT);
  if (!recent.length) return;
  const recentHead = el('div', 'rk-col-t');
  recentHead.appendChild(el('b', null, 'Les dernières'));
  panel.appendChild(recentHead);
  const ul = el('ul', 'rk-liste rk-jl nf-journal');
  recent.forEach((entry) => {
    ul.appendChild(notifRenderLogRow(entry, data, true));
  });
  panel.appendChild(ul);
}
function openNotifModal(id) {
  const data = NOTIF_STATE.d || {};
  const group = notifRenderGroup(data, id);
  if (!group) return;
  const sectionName = (
    (data.sections || []).filter((candidate) => candidate.id === group.section)[0] || {}
  ).label;
  rkOpenSheetModal({
    title: group.label,
    subtitle: 'Notifications' + (sectionName ? ' · ' + sectionName : ''),
    fill: (panel) => {
      panel.classList.add('nf-fiche');
      notifSheetSwitchRow(panel, group);
      rkSheetRows(panel, [
        { label: 'Quand', value: rkFormatNbsp(group.summary) },
        {
          label: 'Sur le téléphone',
          value: group.fixed ? rkFormatNbsp('Toujours. ' + group.why) : '',
        },
        { label: 'Envoyées par', value: rkFormatNbsp(group.sender) },
        {
          label: 'En 7 jours',
          value: group.fixed
            ? ''
            : notifRenderWeekChart(group.week).replace(/ en 7\u00a0jours$/, '') || 'Aucune',
        },
      ]);
      notifSheetExamples(panel, group);
      notifSheetRecent(panel, data, group);
    },
  });
}
function notifRenderLogRow(entry, data, withDay) {
  const group = notifRenderGroup(data, entry.group);
  const timeEl = el('span', 'ag-lh');
  const badges = [];
  const subtitle = [withDay ? rkDayTitle(entry.time) : '', entry.state === 'muted' ? 'retenue' : '']
    .filter(Boolean)
    .join(' · ');
  timeEl.appendChild(el('b', null, rkShortDate(entry.time, 'heure')));
  if (subtitle) timeEl.appendChild(el('small', null, subtitle));
  if (entry.state === 'failed') badges.push(rkStatusBadge('Échec', 'rouge'));
  badges.push(timeEl);
  return rkListRow({
    picture: NOTIF_ICONS[entry.group] || 'notifications',
    title: entry.title,
    subtitle: rkFormatNbsp(entry.message),
    trailing: badges,
    onOpen: () => {
      openNotifSendModal(entry);
    },
  });
}
function notifSendSheetRows(entry, group) {
  return [
    { label: 'Texte', value: rkFormatNbsp(entry.message) || '(sans texte)' },
    { label: 'Quand', value: rkDayWhen(entry.time) },
    { label: 'Groupe', value: group ? group.label : 'Autres' },
    { label: 'Priorité', value: NOTIF_PRIORITIES[entry.priority] || String(entry.priority) },
    {
      label: 'Sur le téléphone',
      value:
        entry.state === 'muted'
          ? 'Retenue : son groupe était coupé'
          : entry.state === 'failed'
            ? 'Pas arrivée : ntfy.sh n’a pas répondu'
            : 'Envoyée',
    },
  ];
}
function openNotifSendModal(entry) {
  const data = NOTIF_STATE.d || {};
  const group = notifRenderGroup(data, entry.group);
  rkOpenSheetModal({
    title: entry.title,
    subtitle: 'Notification' + (group ? ' · ' + group.label : ''),
    footer: group
      ? rkButton('Voir le groupe', {
          onClick: () => {
            openNotifModal(group.id);
          },
        })
      : null,
    fill: (panel) => {
      panel.classList.add('nf-fiche');
      rkSheetRows(panel, notifSendSheetRows(entry, group));
    },
  });
}
const ISSUES_STATE = {
  d: null,
  p: null,
  subscribers: [],
  t: null,
  lastRead: 0,
  busy: 0,
};
const ISSUE_FAMILIES = [
  { id: 'technical', label: 'Problèmes techniques' },
  { id: 'off', label: 'Services arrêtés ou en retard' },
  { id: 'forgotten', label: 'Oublis' },
];
const ISSUE_ICONS = {
  monitor: 'rk-alerte',
  systemd: 'sy-serveur',
  status: 'sy-serveur',
  deploy: 'tk-admin',
  tickets: 'tickets',
  host: 'mac',
  updates: 'rk-lever',
  launchd: 'mac',
  'time-machine': 'cloud',
  incidents: 'refresh',
  garmin: 'montre',
  strava: 'forme',
  bank: 'euro',
  agenda: 'agenda',
  'mail-sorting': 'mail',
  morning: 'sun',
  grants: 'vt-cle',
  watch: 'rk-info',
};
const ISSUE_FAMILY_ICONS = {
  technical: 'rk-alerte',
  off: 'rk-horloge',
  forgotten: 'rk-epingle',
};
function issueIcon(issue) {
  return ISSUE_ICONS[issue.source] || ISSUE_FAMILY_ICONS[issue.family] || 'rk-alerte';
}
function issueCountLabel(unseenCount) {
  return unseenCount ? unseenCount + '\u00a0problème' + (unseenCount > 1 ? 's' : '') : '';
}
function issueLoadState() {
  return notifFetchState(ISSUES_STATE, '/problems', issueUpdateState);
}
function issueUpdateState(data) {
  ISSUES_STATE.d = data;
  issueCountActive(data);
  notifRedrawSubscribers(ISSUES_STATE, data);
}
function issueCountActive(data) {
  const count = data && data.available ? (data.counts || {}).new || 0 : 0;
  (briefs || []).forEach((brief) => {
    (brief.themes || []).forEach((theme) => {
      if (theme.id === 'notifications') theme.problemes = count;
    });
  });
  try {
    updateTabCounts();
  } catch (error) {}
  const badge = document.querySelector('.rk-menu .pb-menu-n');
  if (badge) badge.textContent = issueCountLabel(count);
}
function issueSubscribe(blockRoot, redrawBlock) {
  notifSubscribeTo({
    state: ISSUES_STATE,
    load: issueLoadState,
    node: blockRoot,
    redraw: redrawBlock,
  });
}
function issueReply(reply, button) {
  const { issue, action, note, close } = reply;
  button.disabled = true;
  ISSUES_STATE.busy++;
  if (note) note.textContent = '';
  notifPostJson('/problems', { id: issue.id, action: action })
    .then((answer) => {
      ISSUES_STATE.busy--;
      if (close) close();
      issueUpdateState(answer.etat);
    })
    .catch((error) => {
      ISSUES_STATE.busy--;
      button.disabled = false;
      if (note) note.textContent = notifSaveErrorText(error);
    });
}
function issueActionButton(label, reply) {
  return rkButton(label, {
    onClick: (button) => {
      issueReply(reply, button);
    },
  });
}
function issueSignInAgent(issue) {
  const link = String(issue.link || '');
  return link.indexOf('#systeme/') === 0 ? cloudLoginAgentOf(link.slice('#systeme/'.length)) : '';
}
function issueActionButtons(issue, note, close) {
  const reply = (action) => ({ issue: issue, action: action, note: note, close: close });
  if (issue.until) return [issueActionButton('Reprendre', reply('rouvrir'))];
  const buttons = [];
  const reconnectKey = rkReconnectKeyOf(issue.id) || issueSignInAgent(issue);
  if (reconnectKey)
    buttons.push(rkReconnectButton({ key: reconnectKey, title: issue.title, todo: issue.todo }));
  if (!issue.seen) buttons.push(issueActionButton('Vu', reply('vu')));
  const ignoreButton = issueActionButton('Ignorer 7 jours', reply('ignorer'));
  ignoreButton.dataset.pb = 'ignorer';
  buttons.push(ignoreButton);
  return buttons;
}
function issueSinceDate(issue) {
  const storeText = String(issue.since_text || '');
  if (!issue.since) return storeText.replace(/^depuis (le )?/, '');
  const day = rkShortDate(issue.since, 'date');
  if (!/ à \d/.test(storeText)) return day;
  return day + ', ' + rkShortDate(issue.since, 'heure');
}
function issueSubtitle(issue) {
  return [
    issue.since ? 'depuis le ' + issueSinceDate(issue) : issue.since_text || '',
    issue.where_label || '',
    issue.until ? 'ignoré jusqu’au ' + rkShortDate(issue.until, 'date') : issue.seen ? 'vu' : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
function issueStatusDot(li) {
  li.dataset.ton = 'alerte';
  return rkStatusDot(li);
}
function issueSheetRows(issue) {
  return [
    { label: 'Depuis', value: rkFormatNbsp(issueSinceDate(issue)) },
    { label: 'À faire', value: issue.todo },
    { label: 'Détail', value: issue.detail },
    { label: 'Repéré', value: issue.opened ? rkDayWhen(issue.opened) : '' },
    { label: 'Vu', value: issue.seen ? rkDayWhen(issue.seen) : '' },
    { label: 'Ignoré', value: issue.until ? 'jusqu’au ' + rkShortDate(issue.until, 'date') : '' },
    {
      label: 'Sur le téléphone',
      value: issue.monitor
        ? 'Déjà annoncé par la surveillance du serveur'
        : '« Nouveau problème : voir le Dashboard », sans détail',
    },
  ];
}
function openIssueModal(issue) {
  const noteEl = el('p', 'note pb-note');
  rkOpenSheetModal({
    title: issue.title,
    subtitle:
      (issue.family_label || 'Problème') + (issue.where_label ? ' · ' + issue.where_label : ''),
    footer: (close) => {
      const actions = document.createDocumentFragment();
      issueActionButtons(issue, noteEl, close).forEach((button) => {
        actions.appendChild(button);
      });
      return actions;
    },
    fill: (panel) => {
      panel.classList.add('pb-fiche');
      rkSheetRows(panel, issueSheetRows(issue));
      panel.appendChild(noteEl);
    },
  });
}
function issueRenderRow(issue, note) {
  const li = rkListRow({
    picture: issueIcon(issue),
    title: issue.title,
    subtitle: rkFormatNbsp(issueSubtitle(issue)),
    trailing: issueActionButtons(issue, note),
    onOpen: () => {
      openIssueModal(issue);
    },
  });
  return issue.new ? issueStatusDot(li) : li;
}
function issueStaleList(data) {
  const stale = el('ul', 'rk-liste pb-tard');
  stale.appendChild(
    issueStatusDot(
      rkListRow({
        picture: 'rk-horloge',
        title: 'La veille des problèmes ne passe plus',
        subtitle: 'dernier passage ' + rkDayWhen(data.time),
      })
    )
  );
  return stale;
}
function issueFamilySection(family, items, note) {
  const section = el('div', 'pb-sec');
  const header = el('div', 'rk-col-t');
  const ul = el('ul', 'rk-liste');
  header.appendChild(el('b', null, family.label));
  section.appendChild(header);
  items.forEach((issue) => {
    ul.appendChild(issueRenderRow(issue, note));
  });
  section.appendChild(ul);
  return section;
}
function issueDrawBody(body, note, data) {
  body.textContent = '';
  if (data.stale) body.appendChild(issueStaleList(data));
  ISSUE_FAMILIES.forEach((family) => {
    const items = (data.open || []).filter((issue) => issue.family === family.id);
    if (items.length) body.appendChild(issueFamilySection(family, items, note));
  });
  if (!(data.open || []).length && !data.stale) body.appendChild(rkEmptyState('Aucun problème'));
  [
    {
      title: 'Ignorés',
      items: data.ignored || [],
      buildRow: (issue) => issueRenderRow(issue, note),
    },
    {
      title: 'Réglés ces 7 derniers jours',
      items: data.resolved || [],
      buildRow: (resolved) =>
        rkListRow({
          picture: issueIcon(resolved),
          title: resolved.title,
          subtitle:
            'réglé ' +
            rkDayWhen(resolved.cleared) +
            (resolved.family_label ? ' · ' + resolved.family_label : ''),
        }),
    },
  ].forEach((list) => {
    if (!list.items.length) return;
    const rows = el('ul', 'rk-liste');
    rows.append(...list.items.map(list.buildRow));
    body.appendChild(
      rkMoreList({
        label: list.title,
        value: String(list.items.length),
        title: list.title,
        content: rows,
      })
    );
  });
}
function renderIssuesBlock(block) {
  const card = el('div', 'carte pb-bloc');
  const body = el('div', 'pb-corps');
  const note = el('p', 'note pb-note');
  let sig = '';
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  card.appendChild(body);
  card.appendChild(note);
  const settle = rkHoldLoading(body, { key: 'problemes', guess: [{ rows: 2 }] });
  issueSubscribe(card, (data) => {
    settle(data.available);
    hideEnclosingBlock(card, !data.available);
    if (!data.available) return;
    const signature = JSON.stringify([
      data.open,
      data.ignored,
      data.resolved,
      data.stale,
      data.time,
      new Date().toDateString(),
    ]);
    if (signature === sig) return;
    sig = signature;
    issueDrawBody(body, note, data);
  });
  return card;
}
const RK_LOG_PAGE = 30;
const RK_LOG_TICK_MS = 1000;
const RK_LOG_IDLE_TICKS = 2;
const RK_LOG_DEMAND_MS = 8000;
const RK_LOG_FAILURE_MS = 4000;
const RK_LOG_TIMELINE_WIDTH = 1440;
const RK_LOG_TIMELINE_HEIGHT = 34;
const RK_LOG_BAR_WIDTH = 5;
const RK_LOG_MIN_BAR = 5;
const RK_LOG_MS_PER_SECOND = 1000;
const RK_LOG_MINUTES_PER_HOUR = 60;
const RK_LOG_GAUGE_FULL_PERCENT = 100;
const RK_LOG_STATE = {
  'collectors/web.py': { name: 'Cours et actu', icon: 'actu' },
  'collectors/garmin.py': { name: 'Garmin', icon: 'rk-coeur', brand: 'garmin' },
  'collectors/health.py': { name: 'Santé', icon: 'sante' },
  'collectors/batteries.py': { name: 'Batteries', icon: 'rk-batterie' },
  'collectors/gmail.py': { name: 'Gmail', icon: 'mail' },
  'collectors/strava.py': { name: 'Strava', icon: 'activite', brand: 'strava' },
  'collectors/maps.py': { name: 'Cartes', icon: 'navigation' },
  'collectors/missions.py': { name: 'Missions', icon: 'missions', brand: 'free-work' },
  'collectors/groceries.py': { name: 'Courses', icon: 'courses' },
  'collectors/agenda.py': { name: 'Agenda', icon: 'agenda' },
  'collectors/calendar_workouts.py': { name: 'Séances de l’agenda', icon: 'forme' },
  'collectors/weekly_workouts.py': { name: 'Séances de la semaine', icon: 'forme' },
  'collectors/football.py': { name: 'Foot', icon: 'foot' },
  'collectors/knowledge.py': { name: 'Apprendre', icon: 'rk-etoile' },
  'collectors/exercises.py': { name: 'Exercices', icon: 'image' },
  'collectors/keep.py': { name: 'Notes', icon: 'fichier' },
  'collectors/lineups.py': { name: 'Compos', icon: 'ballon' },
  'collectors/betting.py': { name: 'Paris', icon: 'euro' },
  'collectors/freelance.py': { name: 'Freelance', icon: 'freelance' },
  'write_brief.py': { name: 'Rédaction', icon: 'sparkles' },
  'build_site.py': { name: 'Page', icon: 'accueil' },
  'collectors/daily_recap.py': { name: 'Récap du jour', icon: 'rk-tel' },
  'collecte-web.py': { name: 'Cours et actu', icon: 'actu' },
  'collecte-garmin.py': { name: 'Garmin', icon: 'rk-coeur', brand: 'garmin' },
  'collecte-sante.py': { name: 'Santé', icon: 'sante' },
  'collecte-batteries.py': { name: 'Batteries', icon: 'rk-batterie' },
  'collecte-gmail.py': { name: 'Gmail', icon: 'mail' },
  'collecte-strava.py': { name: 'Strava', icon: 'activite', brand: 'strava' },
  'collecte-cartes.py': { name: 'Cartes', icon: 'navigation' },
  'collecte-missions.py': { name: 'Missions', icon: 'missions', brand: 'free-work' },
  'collecte-courses.py': { name: 'Courses', icon: 'courses' },
  'collecte-agenda.py': { name: 'Agenda', icon: 'agenda' },
  'collecte-seances-agenda.py': { name: 'Séances de l’agenda', icon: 'forme' },
  'collecte-foot.py': { name: 'Foot', icon: 'foot' },
  'collecte-savoir.py': { name: 'Apprendre', icon: 'rk-etoile' },
  'collecte-exercices.py': { name: 'Exercices', icon: 'image' },
  'collecte-keep.py': { name: 'Notes', icon: 'fichier' },
  'collecte-compos.py': { name: 'Compos', icon: 'ballon' },
  'collecte-paris.py': { name: 'Paris', icon: 'euro' },
  'collecte-freelance.py': { name: 'Freelance', icon: 'freelance' },
  'rediger.py': { name: 'Rédaction', icon: 'sparkles' },
  'construire.py': { name: 'Page', icon: 'accueil' },
  'recap-du-jour.py': { name: 'Récap du jour', icon: 'rk-tel' },
};
function rkLogName(script) {
  const entry = RK_LOG_STATE[script];
  return entry
    ? entry.name
    : String(script)
        .replace(/^(?:collectors\/|collecte-)|\.py$/g, '')
        .replace(/^./, (letter) => letter.toUpperCase());
}
function rkLogSummary(step) {
  const text = String(step.resume || '');
  const match = text.match(/^([^:]{2,24}?)\s*:\s*/);
  return match && match[1].toLowerCase() === rkLogName(step.s).toLowerCase()
    ? text.slice(match[0].length)
    : text;
}
function rkLogOrigin(passage) {
  return passage.origine === 'auto'
    ? 'Automatique'
    : passage.origine === 'demande'
      ? 'À la demande'
      : passage.origine || '';
}
function rkLogTodo(step) {
  return step.etat === 'attente';
}
function rkLogIsRunning(step) {
  return step.etat !== 'sautee' && step.etat !== 'attente';
}
function rkLogUpdateMenu(status) {
  fetch('/refresh-runs?n=3', { cache: 'no-store' })
    .then((response) => response.json())
    .then((journal) => {
      status.textContent = (journal.passages || []).some((pass) => pass.etat === 'en_cours')
        ? 'en cours'
        : '';
    })
    .catch(() => {});
}
function rkLogTimelineBar(event, maxCount) {
  const hour = new Date(event.t * RK_LOG_MS_PER_SECOND);
  const height = Math.max(
    RK_LOG_MIN_BAR,
    Math.round(RK_LOG_TIMELINE_HEIGHT * Math.sqrt((event.d || 0) / maxCount))
  );
  const toneClass =
    event.e === 'echec'
      ? ' class="echec"'
      : event.e === 'ok' || event.e === 'en_cours'
        ? ''
        : ' class="autre"';
  return (
    '<rect x="' +
    (hour.getHours() * RK_LOG_MINUTES_PER_HOUR + hour.getMinutes()) +
    '" y="' +
    (RK_LOG_TIMELINE_HEIGHT - height) +
    '" width="' +
    RK_LOG_BAR_WIDTH +
    '" height="' +
    height +
    '"' +
    toneClass +
    '><title>' +
    rkShortDate(event.t, 'heure') +
    (event.d != null ? ' · ' + rkDuration(event.d, { precise: true }) : '') +
    '</title></rect>'
  );
}
function rkLogTimeline(frame, data) {
  const events = data.jour || [];
  const maxCount = Math.max.apply(null, events.map((dayEvent) => dayEvent.d || 0).concat(1));
  const real = events.filter((dayEvent) => dayEvent.e !== 'refus');
  const failures = events.filter((dayEvent) => dayEvent.e === 'echec').length;
  const bars = events.map((event) => rkLogTimelineBar(event, maxCount)).join('');
  frame.innerHTML =
    '<svg viewBox="0 0 ' +
    RK_LOG_TIMELINE_WIDTH +
    ' ' +
    RK_LOG_TIMELINE_HEIGHT +
    '" preserveAspectRatio="none" aria-hidden="true">' +
    bars +
    '</svg><div class="rk-jr-axe"><span>0 h</span><span>6 h</span><span>12 h</span><span>18 ' +
    'h</span><span>24 h</span></div><div class="rk-jr-recap">' +
    real.length +
    ' passage' +
    (real.length > 1 ? 's' : '') +
    ' aujourd’hui, ' +
    (failures ? failures + ' avec un échec' : 'aucun échec') +
    '</div>';
}
function rkLogCreateView(panel) {
  const head = el('div', 'rk-jr-tete');
  const statusEl = el('span');
  const textEl = el('span', 'rk-jr-tx');
  const view = {
    panel: panel,
    shown: RK_LOG_PAGE,
    version: '',
    data: null,
    clockSkew: 0,
    reading: false,
    requestedAt: 0,
    failedAt: 0,
    ticks: 0,
    openRows: {},
    cache: {},
    head: head,
    statusEl: statusEl,
    textEl: textEl,
    button: rkButton('Actualiser', {
      primary: true,
      onClick: () => {
        rkLogRequestRefresh(view);
      },
    }),
    gauge: el('div', 'vt-jauge'),
    gaugeFill: el('i'),
    timeline: el('div', 'rk-jr-frise'),
    body: el('div', 'rk-jr-corps'),
  };
  const gaugeBar = el('div', 'p');
  statusEl.setAttribute('aria-live', 'polite');
  gaugeBar.appendChild(view.gaugeFill);
  view.gauge.appendChild(gaugeBar);
  [statusEl, textEl, view.button, view.gauge].forEach((child) => {
    head.appendChild(child);
  });
  [head, view.timeline, view.body].forEach((child) => {
    panel.appendChild(child);
  });
  view.gauge.hidden = true;
  view.settle = rkHoldLoading(view.body, { key: 'fiche-actualisations', guess: [{ rows: 8 }] });
  return view;
}
function rkLogRequestRefresh(view) {
  view.requestedAt = Date.now();
  rkLogUpdateButton(view);
  fetch('/refresh', { method: 'POST' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      rkLogLoad(view);
    })
    .catch(() => {
      view.requestedAt = 0;
      view.failedAt = Date.now();
      rkLogUpdateButton(view);
    });
}
function rkLogUpdateButton(view) {
  const running = view.data && view.data.passages.some((pass) => pass.etat === 'en_cours');
  const now = Date.now();
  const label = running
    ? 'En cours'
    : now - view.requestedAt < RK_LOG_DEMAND_MS
      ? 'Demandé'
      : now - view.failedAt < RK_LOG_FAILURE_MS
        ? 'Échec'
        : 'Actualiser';
  if (view.button.textContent !== label) view.button.textContent = label;
  view.button.disabled = label === 'En cours' || label === 'Demandé';
}
function rkLogCachedNode({ view, key, signature, build }) {
  let entry = view.cache[key];
  if (!entry || entry.sig !== signature) {
    entry = { sig: signature, n: build() };
    view.cache[key] = entry;
  }
  return entry.n;
}
function rkLogElapsed(view, start) {
  return rkDuration(Math.floor(Date.now() / RK_LOG_MS_PER_SECOND + view.clockSkew - start), {
    precise: true,
  });
}
function rkLogStepRow(view, step) {
  const entry = RK_LOG_STATE[step.s] || {};
  let badge = null;
  let subtitle = '';
  if (step.etat === 'en_cours') {
    badge = rkStatusBadge(rkLogElapsed(view, step.debut), 'bleu');
    badge.dataset.debut = step.debut;
    subtitle = 'En cours';
  } else if (step.etat === 'attente') subtitle = 'À venir';
  else if (step.etat === 'interrompue') {
    badge = rkStatusBadge('Arrêtée', 'ambre');
  } else if (step.etat === 'echec') {
    badge = rkStatusBadge('Échec', 'rouge');
    subtitle = step.erreur || rkLogSummary(step);
  } else {
    badge = rkStatusBadge(rkDuration(step.duree, { precise: true }), 'vert');
    subtitle = rkLogSummary(step);
  }
  const li = rkListRow({
    picture: entry.icon || 'refresh',
    title: rkLogName(step.s),
    subtitle,
    trailing: badge,
  });
  li.classList.add('rk-jr-' + step.etat);
  li.dataset.jrS = step.s;
  if (entry.brand) rkApplyBrandBadge(li.querySelector('.rk-li-pic'), entry.brand);
  return li;
}
function rkLogStepRows(view, passage) {
  const steps = passage.etapes
    .filter((step) => step.etat !== 'sautee')
    .map((step) =>
      rkLogCachedNode({
        view,
        key: passage.id + ':' + step.s,
        signature: JSON.stringify(step),
        build: () => rkLogStepRow(view, step),
      })
    );
  const skipped = passage.etapes.filter((step) => step.etat === 'sautee');
  if (!skipped.length) return steps;
  const skippedText = skipped
    .map(
      (step) => rkLogName(step.s) + (step.depuis ? ' à ' + rkShortDate(step.depuis, 'heure') : '')
    )
    .join(', ');
  steps.push(
    rkLogCachedNode({
      view,
      key: passage.id + ':sautees',
      signature: skippedText,
      build: function () {
        const li = rkListRow({
          picture: 'rk-horloge',
          title: 'Encore frais, pas relus',
          subtitle: skippedText,
        });
        li.dataset.jrS = 'sautees';
        return li;
      },
    })
  );
  return steps;
}
function rkLogPassageBadge(passage, failedSteps) {
  if (passage.etat === 'en_cours') return rkStatusBadge('En cours', 'bleu');
  if (passage.etat === 'interrompu') return rkStatusBadge('Interrompu', 'ambre');
  if (failedSteps.length)
    return rkStatusBadge(
      failedSteps.length + ' échec' + (failedSteps.length > 1 ? 's' : ''),
      'rouge'
    );
  return rkStatusBadge(passage.etapes.filter(rkLogIsRunning).length + ' ok', 'vert');
}
function rkLogPassageRow(view, passage) {
  const failedSteps = passage.etapes.filter((step) => step.etat === 'echec');
  const timeEl = el('span', null, rkShortDate(passage.debut, 'heure'));
  let li;
  if (passage.etat === 'refus')
    li = rkListRow({
      picture: timeEl,
      title: rkLogOrigin(passage),
      subtitle: passage.raison,
      trailing: rkStatusBadge('Sans effet'),
    });
  else
    li = rkListRow({
      picture: timeEl,
      title: rkLogOrigin(passage),
      subtitle: failedSteps
        .map((step) => rkLogName(step.s))
        .concat(passage.duree != null ? [rkDuration(passage.duree, { precise: true })] : [])
        .join(' · '),
      trailing: rkLogPassageBadge(passage, failedSteps),
      onOpen: () => {
        view.openRows[passage.id] = !view.openRows[passage.id];
        rkLogPaint(view);
      },
    });
  li.classList.add('rk-jr-p');
  return li;
}
function rkLogSectionTitle({ view, key, heading, subtitle }) {
  return rkLogCachedNode({
    view,
    key: 't:' + key,
    signature: heading + '|' + subtitle,
    build: () => {
      const titleBox = el('div', 'rk-jr-t');
      titleBox.appendChild(el('h3', null, heading));
      if (subtitle) titleBox.appendChild(el('small', null, subtitle));
      return titleBox;
    },
  });
}
function rkLogShowStatus(view, label, tone) {
  const key = label + '|' + (tone || '');
  if (view.statusEl.dataset.sig === key) return;
  view.statusEl.dataset.sig = key;
  view.statusEl.textContent = '';
  if (label) view.statusEl.appendChild(rkStatusBadge(label, tone));
}
function rkLogRenderRunningHead(view, running) {
  const active = running.etapes.filter((step) => step.etat === 'en_cours')[0];
  const left = running.etapes.filter(rkLogTodo).length;
  const stepTotal = running.etapes.length;
  rkLogShowStatus(view, 'En cours', 'bleu');
  view.textEl.appendChild(
    document.createTextNode(active ? rkLogName(active.s) + ' · ' : 'Démarrage')
  );
  if (active) {
    const clock = el('span', null, rkLogElapsed(view, active.debut));
    clock.dataset.debut = active.debut;
    view.textEl.appendChild(clock);
  }
  view.gaugeFill.style.width =
    Math.round(
      (RK_LOG_GAUGE_FULL_PERCENT * (stepTotal - left - (active ? 1 : 0))) / Math.max(1, stepTotal)
    ) + '%';
}
function rkLogRenderHeader(view, running, last) {
  view.textEl.textContent = '';
  view.gauge.hidden = !running;
  if (running) {
    rkLogRenderRunningHead(view, running);
    return;
  }
  if (!last) {
    rkLogShowStatus(view, '');
    view.textEl.textContent = 'Aucun passage noté pour l’instant';
    return;
  }
  const failedSteps = last.etapes.filter((step) => step.etat === 'echec').length;
  if (last.etat === 'interrompu') rkLogShowStatus(view, 'Interrompu', 'ambre');
  else if (failedSteps)
    rkLogShowStatus(view, failedSteps + ' échec' + (failedSteps > 1 ? 's' : ''), 'rouge');
  else rkLogShowStatus(view, 'À jour', 'vert');
  const data = view.data;
  view.textEl.textContent =
    data.prochain && data.prochain > data.maintenant
      ? 'Prochain passage vers ' + rkShortDate(data.prochain, 'heure')
      : '';
}
function rkLogMeasure(view) {
  view.body.querySelectorAll('.rk-li[data-jr-s]:not([data-vu])').forEach((li) => {
    const small = li.querySelector('.rk-li-tx small');
    li.dataset.vu = '1';
    if (small && small.scrollHeight > small.clientHeight + 1)
      rkMakeFocusableAction(li, () => {
        li.classList.toggle('plein');
      });
  });
}
function rkLogLastSection(view, last, running) {
  const listEl = rkLogCachedNode({
    view,
    key: 'ul:der',
    signature: '',
    build: () => el('ul', 'rk-liste'),
  });
  sysReconcileChildren(listEl, rkLogStepRows(view, last));
  return [
    rkLogSectionTitle({
      view,
      key: 'der',
      heading: running ? 'En cours' : 'Dernier passage',
      subtitle:
        rkShortDate(last.debut, 'heure') +
        ' · ' +
        rkLogOrigin(last) +
        (last.duree != null ? ' · ' + rkDuration(last.duree, { precise: true }) : ''),
    }),
    listEl,
  ];
}
function rkLogGroupByDay(passages, last) {
  const days = [];
  const byDay = {};
  passages.forEach((passage) => {
    if (passage === last) return;
    const label = rkDayTitle(passage.debut);
    if (!byDay[label]) {
      byDay[label] = { label: label, passages: [] };
      days.push(byDay[label]);
    }
    byDay[label].passages.push(passage);
  });
  return days;
}
function rkLogDayRows(view, passages) {
  const rows = [];
  passages.forEach((passage) => {
    const li = rkLogCachedNode({
      view,
      key: 'p:' + passage.id,
      signature: JSON.stringify(passage),
      build: () => rkLogPassageRow(view, passage),
    });
    rows.push(li);
    if (passage.etat === 'refus') return;
    li.setAttribute('aria-expanded', view.openRows[passage.id] ? 'true' : 'false');
    if (!view.openRows[passage.id]) return;
    const detail = rkLogCachedNode({
      view,
      key: 'd:' + passage.id,
      signature: '',
      build: () => {
        const detailItem = el('li', 'rk-jr-det');
        detailItem.appendChild(el('ul', 'rk-liste'));
        return detailItem;
      },
    });
    sysReconcileChildren(detail.firstChild, rkLogStepRows(view, passage));
    rows.push(detail);
  });
  return rows;
}
function rkLogMoreNode(view) {
  return rkLogCachedNode({
    view,
    key: 'plus',
    signature: '',
    build: () => {
      const more = el('div', 'rk-jr-plus');
      more.appendChild(
        rkButton('Plus ancien', {
          onClick: () => {
            view.shown += RK_LOG_PAGE;
            view.version = '';
            rkLogLoad(view);
          },
        })
      );
      return more;
    },
  });
}
function rkLogPaint(view) {
  const passages = view.data.passages;
  const real = passages.filter((pass) => pass.etat !== 'refus');
  const running = real.filter((pass) => pass.etat === 'en_cours')[0];
  const last = running || real[0];
  const blocks = [];
  rkLogRenderHeader(view, running, last);
  rkLogTimeline(view.timeline, view.data);
  if (last) blocks.push(...rkLogLastSection(view, last, running));
  rkLogGroupByDay(passages, last).forEach((day) => {
    const listEl = rkLogCachedNode({
      view,
      key: 'ul:' + day.label,
      signature: '',
      build: () => el('ul', 'rk-liste'),
    });
    sysReconcileChildren(listEl, rkLogDayRows(view, day.passages));
    blocks.push(
      rkLogSectionTitle({ view, key: 'j:' + day.label, heading: day.label, subtitle: '' }),
      listEl
    );
  });
  if (view.data.total > passages.length) blocks.push(rkLogMoreNode(view));
  sysReconcileChildren(view.body, blocks);
  rkLogMeasure(view);
  rkLogUpdateButton(view);
}
function rkLogLoad(view) {
  if (view.reading || document.hidden) return;
  view.reading = true;
  fetch('/refresh-runs?n=' + view.shown + '&v=' + encodeURIComponent(view.version), {
    cache: 'no-store',
  })
    .then((response) => response.json())
    .then((journal) => {
      if (!journal.version) throw new Error('journal absent');
      view.version = journal.version;
      view.settle(true);
      if (journal.passages) {
        view.data = journal;
        view.clockSkew = journal.maintenant - Date.now() / RK_LOG_MS_PER_SECOND;
        rkLogPaint(view);
      }
    })
    .catch(() => {
      view.settle(false);
      if (!view.data) view.textEl.textContent = 'Journal indisponible pour l’instant';
    })
    .then(() => {
      view.reading = false;
    });
}
function rkLogTick(view, timer) {
  if (!document.contains(view.panel)) {
    clearInterval(timer);
    return;
  }
  view.panel.querySelectorAll('[data-debut]').forEach((clock) => {
    clock.textContent = rkLogElapsed(view, parseFloat(clock.dataset.debut));
  });
  rkLogUpdateButton(view);
  if (
    ++view.ticks % RK_LOG_IDLE_TICKS === 0 ||
    (view.data && view.data.passages.some((pass) => pass.etat === 'en_cours'))
  )
    rkLogLoad(view);
}
function rkOpenRefreshLogModal() {
  rkOpenSheetModal({
    title: 'Actualisations',
    subtitle: 'En direct',
    fill: (panel) => {
      const view = rkLogCreateView(panel);
      rkLogLoad(view);
      const timer = setInterval(() => {
        rkLogTick(view, timer);
      }, RK_LOG_TICK_MS);
    },
  });
}
