const RK_PROGRAM_DAY_KEY_PREFIX = 'jour:';
const RK_PROGRAM_EMPTY_WEEK_TEXT = 'Rien de prévu cette semaine.';
const RK_PROGRAM_AGENDA_DETAIL = 'Noté dans ton agenda';
function rkProgramDayHasRecap(day) {
  if (!day.passe && !(day.auj && day.fait)) return false;
  const activities = (day.faits || []).length + (day.details || []).length;
  return activities > 0 || Boolean(day.agenda && day.fait);
}
function rkProgramDayKey(day) {
  return RK_PROGRAM_DAY_KEY_PREFIX + day.date;
}
function rkProgramDayOfKey(week, name) {
  if (!name || !name.startsWith(RK_PROGRAM_DAY_KEY_PREFIX)) return null;
  const date = name.slice(RK_PROGRAM_DAY_KEY_PREFIX.length);
  return week.find((day) => day.date === date) || null;
}
function rkProgramLatestDayKey(week) {
  const lived = week.filter(rkProgramDayHasRecap);
  return lived.length ? rkProgramDayKey(lived[lived.length - 1]) : null;
}
const RK_PROGRAM_DAY_FIGURES = [
  {
    key: 'duree_min',
    label: 'Durée',
    icon: 'rk-chrono',
    tint: 'd-duree',
    format: (minutes) => rkMinutes(minutes),
  },
  {
    key: 'distance_km',
    label: 'Distance',
    icon: 'rk-route',
    tint: 'd-distance',
    format: (km) => rkKm(km),
  },
  {
    key: 'allure_s',
    label: 'Allure',
    icon: 'rk-course',
    tint: 'd-allure',
    format: (seconds) => rkMmss(seconds) + '/km',
  },
  {
    key: 'fc_moy',
    label: 'Cœur moyen',
    icon: 'rk-coeur',
    tint: 'd-coeur',
    format: (bpm) => bpm + ' bpm',
  },
  {
    key: 'fc_max',
    label: 'Cœur max',
    icon: 'rk-hausse',
    tint: 'd-charge',
    format: (bpm) => bpm + ' bpm',
  },
  {
    key: 'denivele_m',
    label: 'Dénivelé',
    icon: 'rk-montagne',
    tint: 'd-vfc',
    format: (metres) => metres + ' m',
  },
];
function rkProgramDayActivities(day) {
  if (day.activites && day.activites.length)
    return day.activites.map((activity) => ({
      title: activity.nom,
      detail: rkProgramActivityLine(activity),
      activity,
    }));
  const names = day.faits || [];
  const details = day.details || [];
  const count = Math.max(names.length, details.length, 1);
  const rows = [];
  for (let index = 0; index < count; index += 1) {
    rows.push({
      title: names[index] || names[0] || day.seance || 'Activité',
      detail: details[index] || (day.agenda ? RK_PROGRAM_AGENDA_DETAIL : ''),
      activity: null,
    });
  }
  return rows;
}
function rkProgramActivityFigures(activity) {
  return RK_PROGRAM_DAY_FIGURES.filter((figure) => activity[figure.key]).map((figure) => ({
    label: figure.label,
    icon: figure.icon,
    tint: figure.tint,
    value: figure.format(activity[figure.key]),
  }));
}
function rkProgramActivityLine(activity) {
  return rkProgramActivityFigures(activity)
    .map((figure) => figure.value)
    .join(' · ');
}
function rkProgramDayIcon(day) {
  if (day.agenda) return 'ballon';
  const recap = rkProgramDayHasRecap(day);
  if (!day.seance && !recap) return 'rk-pas';
  if (!recap && day.adapte?.forme === 'marche') return 'rk-pas';
  return rkSportIcon(day.cat || 'muscu', (recap && day.faits?.[0]) || day.seance);
}
function rkProgramDayList(day, rows) {
  const list = el('ul', 'rk-liste rk-sc-l rk-program-steps rk-program-figures');
  const figures = rows[0].activity ? rkProgramActivityFigures(rows[0].activity) : [];
  rkProgramAppendMarkers(
    list,
    figures.map(({ value, label, icon, tint }) => ({ groupe: value, sous: label, icon, tint }))
  );
  if (rows.length > 1 || !figures.length) {
    rows.forEach(({ title, detail }) => {
      list.appendChild(rkListRow({ picture: rkProgramDayIcon(day), title, subtitle: detail }));
    });
  }
  return list;
}
function rkProgramShowDay(ctx, day) {
  ctx.selectedName = rkProgramDayKey(day);
  rkProgramMarkSelected(ctx, ctx.selectedName);
  ctx.groupEl.textContent = '';
  const dayName = RK_PROGRAM_DAY_NAMES[day.jour] || day.jour;
  const rows = rkProgramDayActivities(day);
  const badge = rkStatusBadge('Fait ' + dayName, 'vert');
  const subtitle = day.seance && day.seance !== rows[0].title ? 'Prévu : ' + day.seance : '';
  ctx.groupEl.appendChild(rkSessionHeader({ date: null, title: rows[0].title, subtitle, badge }));
  ctx.groupEl.appendChild(rkProgramDayList(day, rows));
  rkProgramShowDayBody(ctx, day);
}
function rkProgramShowDayBody(ctx, day) {
  const planned = day.seance ? ctx.byName[day.seance] : null;
  const category = day.cat === 'muscu' ? 'muscu' : 'cardio';
  const session = { ...planned, nom: rkProgramDayActivities(day)[0].title };
  const actions = el('div', 'rk-sc-act');
  ctx.mapEl.textContent = '';
  rkProgramBodyView({ session, category, mapHost: ctx.mapEl, actions });
  rkProgramActionBar(ctx, actions);
}
function rkProgramShowEmptyWeek(ctx) {
  ctx.groupEl.textContent = '';
  ctx.mapEl.textContent = '';
  ctx.groupEl.appendChild(el('p', 'rk-program-empty', RK_PROGRAM_EMPTY_WEEK_TEXT));
  rkProgramActionBar(ctx, el('div', 'rk-sc-act'));
}
