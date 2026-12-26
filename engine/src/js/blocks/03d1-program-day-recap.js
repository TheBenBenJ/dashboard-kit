/*
 * Weekly programme: what a past day held. A day already lived opens on what was actually done
 * (activity, distance and pace or duration) rather than on the plan, and the detail column opens on
 * the latest activity when the week has no programme session.
 */

/* key of a day recap in the programme's selection, beside the session names */
const RK_PROGRAM_DAY_KEY_PREFIX = 'jour:';
const RK_PROGRAM_EMPTY_WEEK_TEXT = 'Rien de prévu cette semaine.';
const RK_PROGRAM_AGENDA_DETAIL = 'Noté dans ton agenda';

/**
 * Whether a day of the week has something done to tell: a past or current day with an activity.
 * @param {ProgramDay} day Day of the week.
 * @returns {boolean} True when the day opens on its recap.
 */
function rkProgramDayHasRecap(day) {
  if (!day.passe && !(day.auj && day.fait)) return false;
  const activities = (day.faits || []).length + (day.details || []).length;
  return activities > 0 || Boolean(day.agenda && day.fait);
}

/**
 * Selection key of a day recap.
 * @param {ProgramDay} day Day of the week.
 * @returns {string} The key.
 */
function rkProgramDayKey(day) {
  return RK_PROGRAM_DAY_KEY_PREFIX + day.date;
}

/**
 * The day a selection key names, or null for a session name.
 * @param {Array<ProgramDay>} week Days of the week.
 * @param {string} name Selection key or session name.
 * @returns {ProgramDay|null} The day.
 */
function rkProgramDayOfKey(week, name) {
  if (!name || !name.startsWith(RK_PROGRAM_DAY_KEY_PREFIX)) return null;
  const date = name.slice(RK_PROGRAM_DAY_KEY_PREFIX.length);
  return week.find((day) => day.date === date) || null;
}

/**
 * The latest lived day with a recap, opened when no programme session can be shown.
 * @param {Array<ProgramDay>} week Days of the week.
 * @returns {string|null} Its selection key.
 */
function rkProgramLatestDayKey(week) {
  const lived = week.filter(rkProgramDayHasRecap);
  return lived.length ? rkProgramDayKey(lived[lived.length - 1]) : null;
}

/* figures of the day recap, in reading order, with their label, data color token and formatter */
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

/**
 * One row per activity of the day: its name and its figures, from `activites` when the build sent
 * them, else from the older `faits` and `details` lines.
 * @param {ProgramDay} day Day of the week.
 * @returns {Array<{title: string, detail: string, activity: (DayActivity|null)}>} Rows in order.
 */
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

/**
 * The recorded figures of an activity, each with its label and data color, in reading order.
 * @param {DayActivity} activity The activity.
 * @returns {Array<{label: string, icon: string, tint: string, value: string}>} Figures it recorded.
 */
function rkProgramActivityFigures(activity) {
  return RK_PROGRAM_DAY_FIGURES.filter((figure) => activity[figure.key]).map((figure) => ({
    label: figure.label,
    icon: figure.icon,
    tint: figure.tint,
    value: figure.format(activity[figure.key]),
  }));
}

/**
 * One grey line of an activity's figures, for a day with several activities.
 * @param {DayActivity} activity The activity.
 * @returns {string} The figures, joined.
 */
function rkProgramActivityLine(activity) {
  return rkProgramActivityFigures(activity)
    .map((figure) => figure.value)
    .join(' · ');
}

/**
 * Pictogram of a day of the programme: its activity or, on a rest day or when a walk replaces the
 * run, the footsteps.
 * @param {ProgramDay} day Day of the week.
 * @returns {string} Icon name.
 */
function rkProgramDayIcon(day) {
  if (day.agenda) return 'ballon';
  const recap = rkProgramDayHasRecap(day);
  if (!day.seance && !recap) return 'rk-pas';
  if (!recap && day.adapte?.forme === 'marche') return 'rk-pas';
  return rkSportIcon(day.cat || 'muscu', (recap && day.faits?.[0]) || day.seance);
}

/**
 * List of a lived day: one row per figure (value, then its label), like the steps of a session to
 * come, so nothing covers the body map, then one row per activity when the day held several.
 * @param {ProgramDay} day The day.
 * @param {Array<{title: string, detail: string, activity: (DayActivity|null)}>} rows Its activities.
 * @returns {HTMLUListElement} The list.
 */
function rkProgramDayList(day, rows) {
  const list = el('ul', 'rk-liste rk-sc-l rk-program-steps rk-program-figures');
  const figures = rows[0].activity ? rkProgramActivityFigures(rows[0].activity) : [];
  rkProgramAppendMarkers(
    list,
    figures.map(({ value, label, icon, tint }) => ({ groupe: value, sous: label, icon, tint }))
  );
  /* a lone activity is already said by the title and its figures; several get one row each */
  if (rows.length > 1 || !figures.length) {
    rows.forEach(({ title, detail }) => {
      list.appendChild(rkListRow({ picture: rkProgramDayIcon(day), title, subtitle: detail }));
    });
  }
  return list;
}

/**
 * Show what a lived day held: the figures of its activity, and the body chart.
 * @param {object} ctx Programme context (see rkWorkoutProgram).
 * @param {ProgramDay} day The day.
 */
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

/**
 * Body map of a lived day in the third tier: the session's muscles, or heart and legs for a run.
 * @param {object} ctx Programme context.
 * @param {ProgramDay} day The day.
 */
function rkProgramShowDayBody(ctx, day) {
  const planned = day.seance ? ctx.byName[day.seance] : null;
  const category = day.cat === 'muscu' ? 'muscu' : 'cardio';
  const session = { ...planned, nom: rkProgramDayActivities(day)[0].title };
  const actions = el('div', 'rk-sc-act');
  ctx.mapEl.textContent = '';
  rkProgramBodyView({ session, category, mapHost: ctx.mapEl, actions });
  rkProgramActionBar(ctx, actions);
}

/**
 * Detail column of a week with nothing done nor planned: one short line, no empty frame.
 * @param {object} ctx Programme context.
 */
function rkProgramShowEmptyWeek(ctx) {
  ctx.groupEl.textContent = '';
  ctx.mapEl.textContent = '';
  ctx.groupEl.appendChild(el('p', 'rk-program-empty', RK_PROGRAM_EMPTY_WEEK_TEXT));
  rkProgramActionBar(ctx, el('div', 'rk-sc-act'));
}
