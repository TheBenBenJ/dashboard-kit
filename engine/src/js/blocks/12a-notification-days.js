const NOTIF_DAYS_SHOWN = 3;
const NOTIF_TINTS = {
  problems: 'rk-o-lampe-t',
  server: 'rk-o-ciel-t',
  deploy: 'rk-o-nuit-t',
  tickets: 'rk-o-rose-t',
  routines: 'rk-bleu',
};
const NOTIF_FREE_TINT = 'rk-t3';
const NOTIF_DAY_SKIES = ['rk-sky-horizon', 'rk-sky-night', 'rk-sky-stage', 'rk-sky-aurora'];
const NOTIF_SETTINGS_CARD = { title: 'Sur ton téléphone', sky: 'rk-sky-horizon' };
function notifTint(section) {
  return 'var(--' + (NOTIF_TINTS[section] || NOTIF_FREE_TINT) + ')';
}
function notifDays(data) {
  const days = new Map();
  (data.recent || []).forEach((entry) => {
    const key = new Date(entry.time * NOTIF_MS_PER_SECOND).toDateString();
    if (!days.has(key)) days.set(key, { time: entry.time, count: 0, byGroup: new Map() });
    const day = days.get(key);
    day.count += 1;
    if (!day.byGroup.has(entry.group)) day.byGroup.set(entry.group, []);
    day.byGroup.get(entry.group).push(entry);
  });
  const list = [...days.values()].map(({ time, count, byGroup }) => ({
    time,
    count,
    groups: [...byGroup].map(([id, entries]) => ({ id, entries })),
  }));
  return data.recent_cut && list.length > 1 ? list.slice(0, -1) : list;
}
function notifDayTitle(timestamp) {
  const [date, near] = rkDayTitle(timestamp).split(' · ');
  return near ? rkCapitalize(near) : date;
}
function notifGroupedText(entries) {
  const muted = entries.filter((entry) => entry.state === 'muted').length;
  const words = entries.length > 1 && muted ? notifFormatNumber(muted, 'retenue', 'retenues') : '';
  return [rkFormatNbsp(entries[0].message), muted ? words || 'retenue' : '']
    .filter(Boolean)
    .join(' · ');
}
function openNotifDayModal({ id, entries }, data) {
  const group = notifRenderGroup(data, id);
  rkOpenSheetModal({
    title: group ? group.label : entries[0].title,
    subtitle: notifDayTitle(entries[0].time) + ' · ' + entries.length,
    footer: group ? rkButton('Voir le groupe', { onClick: () => openNotifModal(id) }) : null,
    fill: (panel) => {
      const list = el('ul', 'rk-liste rk-jl nf-journal');
      list.style.setProperty('--rk-sujet', notifTint((group || {}).section));
      list.append(...entries.map((entry) => notifRenderLogRow(entry, data)));
      panel.appendChild(list);
    },
  });
}
function notifDayRow(line, data) {
  const { id, entries } = line;
  const group = notifRenderGroup(data, id) || {};
  const latest = entries[0];
  const failed = entries.filter((entry) => entry.state === 'failed').length;
  const time = rkShortDate(latest.time, 'heure');
  const isAlone = entries.length === 1;
  const row = rkListRow({
    picture: NOTIF_ICONS[id] || 'notifications',
    title: isAlone
      ? latest.title
      : (group.label || latest.title) + '\u00a0·\u00a0' + entries.length,
    subtitle: notifGroupedText(entries),
    trailing: [
      failed
        ? rkStatusBadge(isAlone ? 'Échec' : notifFormatNumber(failed, 'échec', 'échecs'), 'rouge')
        : null,
      el('span', 'rt-next', time),
    ],
    className: 'rt-li',
    onOpen: () => (isAlone ? openNotifSendModal(latest) : openNotifDayModal(line, data)),
  });
  row.style.setProperty('--rk-sujet', notifTint(group.section));
  return row;
}
function notifDayCard(day, index, data) {
  const list = el('ul', 'rk-liste');
  list.append(...day.groups.map((line) => notifDayRow(line, data)));
  const sky = NOTIF_DAY_SKIES[index % NOTIF_DAY_SKIES.length];
  return rkCard({ title: notifDayTitle(day.time), sky, count: day.count, content: list });
}
function notifDrawDays(view, data) {
  const signature = JSON.stringify([
    view.shown,
    new Date().toDateString(),
    data.recent,
    (data.groups || []).map((group) => group.label),
  ]);
  if (signature === view.drawn) return;
  view.drawn = signature;
  const days = notifDays(data);
  const cards = days.slice(0, view.shown).map((day, index) => notifDayCard(day, index, data));
  if (!cards.length) cards.push(rkEmptyState('Aucune notification pour l’instant.'));
  if (days.length > view.shown) {
    const footer = el('div', 'nf-pied');
    footer.appendChild(
      rkButton('Plus anciennes', {
        onClick: () => {
          view.shown += NOTIF_DAYS_SHOWN;
          notifDrawDays(view, NOTIF_STATE.d || data);
        },
      })
    );
    cards.push(footer);
  }
  view.days.replaceChildren(...cards);
}
function notifDrawSettings(view, data) {
  const { rowsByKey, note } = view;
  sysReconcileChildren(
    view.settings,
    notifSectionsWithGroups(data).map((entry) => {
      const section = notifSectionNode({ rowsByKey, entry, data, note });
      section.style.setProperty('--rk-sujet', notifTint(entry.section.id));
      return section;
    })
  );
  if (!data.writable) note.textContent = NOTIF_READ_ONLY;
  else if (note.textContent === NOTIF_READ_ONLY) note.textContent = '';
}
function renderNotifScreen() {
  const view = {
    days: el('div', 'rt-col'),
    settings: el('div', 'nf-groupes'),
    note: el('p', 'note nf-note'),
    rowsByKey: {},
    shown: NOTIF_DAYS_SHOWN,
    drawn: '',
  };
  const draw = (root, data) => {
    if (!root.firstChild) {
      const content = el('div');
      content.append(view.settings, view.note);
      const right = el('div', 'rt-col');
      right.appendChild(rkCard({ ...NOTIF_SETTINGS_CARD, content }));
      const cards = el('div', 'rt-cards');
      cards.append(view.days, right);
      root.appendChild(cards);
    }
    notifDrawDays(view, data);
    notifDrawSettings(view, data);
  };
  return notifCreateBlock('rt nf-screen', draw, {
    key: 'notifications',
    guess: [{ cards: [[4, 5, 2], [16]] }],
  });
}
