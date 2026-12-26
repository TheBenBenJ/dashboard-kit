/* Weekly programme in three tiers: the days of the week, the selected session, its body map. */
function rkProgramStartingKey(ctx, planned) {
  const { week, stateOf, byName } = ctx;
  const today = week.find((day) => day.auj);
  if (today && rkProgramDayHasRecap(today)) return rkProgramDayKey(today);
  if (stateOf[planned] && byName[planned]) {
    const day = week.find((entry) => entry.date === stateOf[planned].date);
    return day && rkProgramDayHasRecap(day) ? rkProgramDayKey(day) : planned;
  }
  return rkProgramLatestDayKey(week) || (byName[planned] ? planned : null);
}

const RK_PROGRAM_REST_LABEL = 'Repos';
const RK_PROGRAM_REST_KEY_PREFIX = 'repos:';

/** Whether a day opens something: a lived day, or its own programme session (never agenda-only). */
function rkProgramDaySelectable(ctx, day) {
  if (rkProgramDayHasRecap(day)) return true;
  if (day.agenda || !ctx.byName[day.seance]) return false;
  return ctx.stateOf[day.seance]?.date === day.date;
}

/**
 * First tier: every day of the week, so the card keeps one shape whatever the plan holds. Rest and
 * agenda-only days stay visible but inert.
 */
function rkProgramDayItems(ctx) {
  return ctx.week.map((day) => {
    const dayLabel = day.jour.charAt(0).toUpperCase() + day.jour.slice(1) + '.';
    // A pictogram per day gives each row a shape on desktop, where the tall list looked empty
    // (it fills the room left): rest or walk, run, strength.
    // A rest day wears the footsteps: a walk is what fits it.
    const icon = rkProgramDayIcon(day);
    // football is cardio too, but its ball keeps the club colours on the football screens
    const iconClass = icon === 'ballon' ? 'ico-cardio' : '';
    const base = { day: dayLabel, num: String(day.num), icon, iconClass, today: Boolean(day.auj) };
    if (!rkProgramDaySelectable(ctx, day)) {
      const label = day.agenda && day.seance ? day.seance : RK_PROGRAM_REST_LABEL;
      return { ...base, value: RK_PROGRAM_REST_KEY_PREFIX + day.date, label, disabled: true };
    }
    const recap = rkProgramDayHasRecap(day);
    const title = recap ? rkProgramDayActivities(day)[0].title : day.seance;
    const walking = !recap && !day.passe && day.adapte?.forme === 'marche';
    const label = walking ? 'Marche' : title.replace(/^Séance /, '');
    return { ...base, value: recap ? rkProgramDayKey(day) : day.seance, label };
  });
}

function rkProgramDays(ctx, selected, show) {
  const items = rkProgramDayItems(ctx);
  if (!items.length) return null;
  const days = rkMiniSegments(items, selected, show, {
    className: 'rk-program-days',
    label: 'Jours de la semaine',
  });
  return rkFillWeekDays(days, items);
}

/** Sheet of the sessions out of the week; the live nodes keep the latest selection. */
function rkProgramPicker(title, content) {
  rkOpenSheetModal({
    title,
    fill(area, dismiss) {
      area.classList.add('rk-prog-sport');
      const picker = el('div', 'rk-program-week');
      picker.appendChild(content);
      picker.onclick = (event) => {
        if (event.target.closest('button, .ouvrable')) dismiss();
      };
      area.appendChild(picker);
    },
  });
}

/** Keep the original plan accessible without presenting its targets as today's activity. */
function rkProgramHeading(session, category, state, status) {
  const adjusted = state?.adapte;
  const walking = adjusted?.forme === 'marche';
  const title = walking ? 'Marche douce' : adjusted ? adjusted.etat : session.nom;
  const duration = session.plan?.total_min || session.duree_type;
  const subtitle = adjusted ? '' : rkProgramSubtitle(session, category);
  const badge = adjusted ? null : rkProgramBadge(status, null);
  const header = rkSessionHeader({ date: null, title, subtitle, badge });
  if (duration && !adjusted) {
    const time = el('b', 'rk-program-duration', rkMinutes(duration));
    time.prepend(createIcon('rk-chrono'));
    if (!session.plan?.total_min) time.title = 'Durée habituelle';
    header.appendChild(time);
  }
  return header;
}

function rkProgramRenderSession(ctx, name) {
  const session = ctx.byName[name];
  if (!session) return;
  ctx.groupEl.textContent = '';
  ctx.mapEl.textContent = '';
  const state = ctx.stateOf[name];
  const status = rkProgramStatusLabel(ctx.stateOf, name);
  const category = session.cat || 'muscu';
  const actions = el('div', 'rk-sc-act');
  const list = el('ul', 'rk-liste rk-sc-l rk-program-steps');
  const layout = el('div', 'rk-program-anatomy');
  const content = el('div', 'rk-program-content');
  layout.appendChild(content);
  ctx.groupEl.appendChild(rkProgramHeading(session, category, state, status));
  content.appendChild(list);
  const view = { session, category, list, mapHost: ctx.mapEl, actions };
  if (category === 'cardio') rkProgramCardioContent(view, state);
  else rkProgramStrengthContent(view);
  ctx.groupEl.appendChild(layout);
  rkProgramActionBar(ctx, actions);
}

/** Measure every selectable day and session at the current card width so switching never jumps. */
function rkProgramSyncHeight(ctx, card) {
  const width = Math.round(ctx.groupEl.getBoundingClientRect().width);
  if (!width) return;
  const selectable = rkProgramDayItems(ctx).filter((item) => !item.disabled);
  const keys = new Set(selectable.map((item) => item.value));
  ctx.outsideSegment?.querySelectorAll('button').forEach((button) => {
    keys.add(button.dataset.v);
  });
  if (keys.size < 2) {
    ctx.groupEl.style.minHeight = '';
    return;
  }
  const host = el('div', 'rk-program-measure');
  host.setAttribute('aria-hidden', 'true');
  host.style.width = width + 'px';
  const probe = el('div', 'rk-sc-g');
  host.appendChild(probe);
  card.appendChild(host);
  const probeCtx = { ...ctx, groupEl: probe, mapEl: el('div'), strip: null, measuring: true };
  let maxHeight = 0;
  try {
    keys.forEach((key) => {
      probe.textContent = '';
      const day = rkProgramDayOfKey(ctx.week, key);
      if (day) rkProgramShowDay(probeCtx, day);
      else rkProgramRenderSession(probeCtx, key);
      maxHeight = Math.max(maxHeight, probe.getBoundingClientRect().height);
    });
  } finally {
    card.removeChild(host);
  }
  ctx.groupEl.style.minHeight = maxHeight > 0 ? Math.ceil(maxHeight) + 'px' : '';
}

function rkProgramObserveHeight(ctx, card) {
  if (typeof ResizeObserver === 'undefined') return;
  let lastWidth = 0;
  const observer = new ResizeObserver(() => {
    const width = Math.round(ctx.groupEl.getBoundingClientRect().width);
    if (!width || width === lastWidth) return;
    lastWidth = width;
    rkProgramSyncHeight(ctx, card);
  });
  observer.observe(card);
}

function rkProgramActionBar(ctx, actions) {
  if (ctx.outsideSegment) {
    actions.appendChild(
      rkButton('', {
        icon: 'plus',
        round: true,
        ariaLabel: 'Autres séances',
        onClick: () => rkProgramPicker('Hors semaine', ctx.outsideSegment),
      })
    );
  }
  programAppendActions(ctx, actions);
  if (actions.children.length) ctx.groupEl.appendChild(actions);
}

/** Use exercise keys from the catalogue, never translated labels or inferred muscle groups. */
function rkProgramExerciseMap(exercise) {
  const primary = exercise.cles || [];
  const secondary = exercise.cles_secondaires || [];
  if (![...primary, ...secondary].some((key) => RK_BODY_MUSCLE_MAP[key])) return null;
  return { principaux: primary, secondaires: secondary };
}

function rkProgramBodyView(view) {
  const { session, category, mapHost, actions } = view;
  const visual = el('div', 'rk-program-map');
  /* a phone shows one view behind the session: the back when only back muscles work */
  const setBack = (back) => visual.classList.toggle('back', back);
  const update = (muscles, name) => {
    const primary = muscles?.principaux || [];
    const secondary = muscles?.secondaires || [];
    const states = rkBodyStates(primary.length ? primary : secondary, []);
    setBack(!Object.keys(states.f).length && Boolean(Object.keys(states.b).length));
    const diagram = rkBodyDiagram({ primary, secondary, heart: category === 'cardio' });
    diagram.setAttribute('role', 'img');
    diagram.setAttribute('aria-label', 'Muscles travaillés · ' + name);
    visual.replaceChildren(diagram);
    view.muscles = muscles;
    view.name = name;
  };
  mapHost.appendChild(visual);
  const sheet = rkButton('Face / dos', {
    onClick: () => rkProgramOpenBodySheet({ muscles: view.muscles }, category, view.name),
  });
  sheet.classList.add('rk-program-sheet');
  actions.appendChild(sheet);
  const muscles =
    category === 'cardio' ? { secondaires: RK_PROGRAM_RUN_LEG_MUSCLES } : session.muscles;
  update(muscles, session.nom);
  return update;
}

/** Toggle one exercise in place to preserve keyboard focus and the equipment display. */
function rkProgramStrengthContent(view) {
  const { session, actions, list } = view;
  const exercises = session.exercices || [];
  const update = session.muscles ? rkProgramBodyView(view) : null;
  const rows = exercises.map((exercise, index) => {
    const muscles = rkProgramExerciseMap(exercise);
    const label = (exercise.muscles || []).slice(0, RK_PROGRAM_MUSCLES_PER_ROW).join(', ');
    const subtitle = el('small', null, label || exercise.groupe || '');
    const select = () => {
      const active = row.getAttribute('aria-pressed') !== 'true';
      rows.forEach((item) => {
        if (item.row.hasAttribute('aria-pressed')) item.row.setAttribute('aria-pressed', 'false');
      });
      row.setAttribute('aria-pressed', String(active));
      if (active) update(muscles, exercise.nom);
      else update(session.muscles, session.nom);
    };
    const row = rkListRow({
      picture: el('b', 'sc-num', String(index + 1)),
      title: exercise.nom,
      subtitle,
      onOpen: update && muscles ? select : null,
    });
    if (update && muscles) row.setAttribute('aria-pressed', 'false');
    list.appendChild(row);
    return { row, subtitle, label: subtitle.textContent, gear: exercise.materiel };
  });
  if (!rows.some((item) => item.gear)) return;
  const gear = rkButton('Matériel', {
    onClick(button) {
      const visible = button.getAttribute('aria-pressed') !== 'true';
      button.setAttribute('aria-pressed', String(visible));
      button.textContent = visible ? 'Muscles' : 'Matériel';
      rows.forEach((item) => {
        item.subtitle.textContent = visible ? item.gear || 'Non renseigné' : item.label;
      });
    },
  });
  gear.setAttribute('aria-pressed', 'false');
  actions.prepend(gear);
}

function rkProgramRunSheet(session, adjusted) {
  rkOpenSheetModal({
    title: session.nom,
    subtitle: session.detail,
    fill(area) {
      area.classList.add('rk-prog-sport');
      if (adjusted) area.appendChild(rkProgramAdaptedRow(adjusted));
      const list = el('ul', 'rk-liste rk-sc-l rk-program-steps');
      const banner = rkProgramBuildSessionKpis(session);
      if (banner) area.appendChild(banner);
      rkProgramAppendMarkers(list, rkProgramRunSteps(session));
      area.appendChild(list);
    },
  });
}

function rkProgramCardioContent(view, state) {
  const { session, actions, list } = view;
  const adjusted = state?.adapte;
  if (adjusted) {
    if (adjusted.texte) {
      list.appendChild(
        rkListRow({
          picture: adjusted.forme === 'marche' ? 'rk-pas' : 'rk-batterie',
          title: 'Aujourd’hui',
          subtitle: adjusted.texte,
        })
      );
    }
    const duration = rkMinutes(session.plan?.total_min || session.duree_type);
    list.appendChild(
      rkListRow({
        picture: 'rk-chrono',
        title: 'Plan initial · ' + session.nom,
        subtitle: [session.detail, duration].filter(Boolean).join(' · '),
        onOpen: () => rkProgramRunSheet(session, adjusted),
      })
    );
  } else {
    rkProgramAppendMarkers(list, rkProgramRunSteps(session));
    actions.appendChild(rkButton('Détails', { onClick: () => rkProgramRunSheet(session) }));
  }
  rkProgramBodyView(view);
}
