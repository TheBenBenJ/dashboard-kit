/* The day and the week share scores, but their latest observations can be on different dates. */
const PACING_WEEK_LENGTH = 7;
const PACING_LOAD_DAYS = 14;
const PACING_SCORE_MAX = 100;
const PACING_PLOT_STEP = 48;
const PACING_PLOT_BASE = 110;

/** Join the two histories by calendar date, retaining missing nights as gaps. */
function pacingRecoveryWeek(light, recovery) {
  const lights = light.visuel;
  const scores = recovery?.visuel;
  if (!scores?.dates?.length || !lights?.dates?.length) return [];
  const tones = new Map(lights.dates.map((date, index) => [date, lights.tons?.[index]]));
  return scores.dates.slice(-PACING_WEEK_LENGTH).map((date, index, dates) => {
    const source = scores.dates.length - dates.length + index;
    return {
      date,
      score: scores.vals[source] ?? null,
      tone: tones.get(date) || null,
      detail: scores.titres[source],
    };
  });
}

/** Use the timeline's actual reading, including zero, when today's counter is unavailable. */
function pacingHeartFigure(heart, days) {
  const previous = days[days.length - 2]?.min_plafond;
  if (heart.valeur !== '—') return heart.valeur;
  return previous == null ? 'Non relevé' : previous + ' min hier';
}

/** Keep the original explanations, including the end of the post-effort window, in the sheet. */
function pacingOverviewSheet(items) {
  rkOpenSheetModal({
    title: 'Aujourd’hui',
    fill: (body) => {
      const rows = items.map((item) => ({
        label: item.libelle,
        value: [item.valeur === '—' ? 'Non relevé' : item.valeur, item.note, item.visuel?.cause]
          .filter(Boolean)
          .join(' · '),
      }));
      rkSheetRows(body, rows);
    },
  });
}

/** Keep the SVG numeric so even a three-digit score clears the inner edge. */
function pacingScoreRing(score, date) {
  if (score == null) return null;
  return sportRenderRing({
    done: score,
    total: PACING_SCORE_MAX,
    label: String(score),
    ariaLabel: 'Récupération du ' + rkShortDate(date) + ' : ' + score + ' sur 100',
    className: 'pc-score',
    color: 'rk-c-sarcelle',
  });
}

/**
 * Frame of the Récupération card on the neutral glass surface: its white Garmin backdrop went to «
 * Lecture du pacing ».
 */
function pacingSourceFrame(card, title, period) {
  const className = 'pc-source';
  return rkCard({ title, side: period, sky: 'rk-sky-night', className, content: card });
}

/** Render one neutral grey variation bar (height and opacity reflect level, dash if missing). */
function pacingLightMark(tone) {
  const mark = el('i', 'pc-light-mark');
  if (tone) mark.dataset.level = tone;
  return mark;
}

/** The light history runs through today even when no recovery curve is available. */
function pacingLightStrip(history) {
  const strip = el('div', 'pc-lights');
  const dates = history.dates.slice(-PACING_WEEK_LENGTH);
  dates.forEach((date, index) => {
    const tone = history.tons?.[history.dates.length - dates.length + index];
    const label = rkShortDate(date);
    const day = el('div', 'pc-light-day', label.slice(0, 1).toUpperCase());
    day.title = label + ' · ' + (tone ? 'Feu ' + tone : 'Non relevé');
    day.setAttribute('aria-label', day.title);
    day.setAttribute('role', 'img');
    day.appendChild(pacingLightMark(tone));
    strip.appendChild(day);
  });
  return strip;
}

/** Render the days-without-malaise row inside the merged recovery card. */
function pacingStreakRow(items, openSheet) {
  const streak = items.find((item) => item.ico === 'rk-bouclier');
  if (!streak) return null;
  const row = el('div', 'pc-streak');
  const text = el('span');
  const unit = streak.valeur.includes('/') ? ' jours' : '';
  text.append(el('b', null, streak.valeur + unit), ' sans malaise');
  row.append(createIcon('rk-bouclier'), text, createIcon('chevron', 'pc-chevron'));
  if (openSheet) rkMakeFocusableAction(row, openSheet);
  return row;
}

/** Build the label and context line for the selected day in the merged recovery header. */
function pacingRecoveryStatus(day, light) {
  const dates = light.visuel?.dates || [];
  const isToday = day.date === dates.at(-1);
  const isYesterday = day.date === dates.at(-2);
  const tone = day.tone || (isToday ? light.valeur?.toLowerCase() : null);
  const title = tone ? 'Feu ' + tone : day.score == null ? 'Non relevé' : 'Feu indisponible';
  const reason = isToday && light.note ? light.note.split(' · ')[0] : '';
  const suffix = reason ? ' · ' + reason : isYesterday && !isToday ? ' · hier' : '';
  return {
    title,
    subtitle: rkShortDate(day.date) + suffix,
  };
}

/** Until the first sync of the day the brief can omit the step KPI entirely. */
function pacingStepsFigure(steps, days) {
  const today = days.at(-1)?.pas;
  const previous = days.at(-2)?.pas;
  const usePrevious = !steps && today == null && previous != null;
  const count = usePrevious ? previous : today;
  const history = usePrevious ? days.slice(0, -1) : days;
  const values = steps?.visuel?.vals ?? history.slice(-PACING_LOAD_DAYS).map((day) => day.pas);
  return {
    libelle: usePrevious ? 'Pas d’hier' : 'Pas du jour',
    valeur: steps?.valeur ?? (count == null ? 'Non relevé' : formatNumber(count)),
    ico: 'rk-pas',
    teinte: 'rk-c-sarcelle',
    glow: 'steps',
    viz: rkMiniSparkline(values),
    sans_visuel: true,
  };
}

/** Reuse the two shared miniature charts, leaving secondary notes in the summary sheet. */
function pacingOverviewFigures(items, days) {
  const heart = items.find((item) => item.ico === 'rk-coeur');
  const steps = items.find((item) => item.libelle.startsWith('Pas '));
  const figures = [];
  if (heart) {
    const end = heart.valeur === '—' ? days.length - 1 : days.length;
    const samples = days.slice(0, end).slice(-PACING_LOAD_DAYS);
    figures.push({
      libelle: heart.libelle.replace(/^Au-dessus de /, '> '),
      valeur: pacingHeartFigure(heart, days),
      ico: heart.ico,
      teinte: 'rk-c-orange',
      glow: 'effort',
      viz: rkMiniBars(
        samples.map((day) => day.min_plafond),
        {
          count: samples.length,
          strong: samples.map((day) => day.lourd),
        }
      ),
      sans_visuel: true,
    });
  }
  figures.push(pacingStepsFigure(steps, days));
  return figures;
}

/** Break paths at missing samples. Single readings are dots, never interpolated lines. */
function pacingScoreRuns(week) {
  const runs = [];
  let run = [];
  week.forEach(({ score }, index) => {
    if (score == null) {
      run = [];
      return;
    }
    if (!run.length) runs.push(run);
    const x = (index + 0.5) * PACING_PLOT_STEP;
    run.push(x + ',' + (PACING_PLOT_BASE - score));
  });
  return runs;
}

/** The horizontal positions use the same seven equal cells as the day controls. */
function pacingScorePlot(week) {
  const width = week.length * PACING_PLOT_STEP;
  const chart = svg('svg', {
    class: 'pc-plot',
    viewBox: '0 0 ' + width + ' ' + PACING_PLOT_BASE,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });
  const fill = chartAppendAreaGradient(chart, 'var(--rk-c-sarcelle)');
  for (const y of [20, 60, 100]) {
    chart.appendChild(svg('line', { x1: 0, x2: width, y1: y, y2: y, class: 'pc-gridline' }));
  }
  for (const run of pacingScoreRuns(week)) {
    if (run.length === 1) continue;
    chartAppendRunArea(chart, run, { baseY: PACING_PLOT_BASE, fill });
    chart.appendChild(svg('path', { d: chartRunPath(run), class: 'pc-curve' }));
  }
  return chart;
}

/** Each keyboard-accessible column aligns the curve dot, grey variation bar and day label. */
function pacingWeekButton(day) {
  const button = el('button', 'pc-day');
  button.type = 'button';
  const date = rkShortDate(day.date);
  const label = day.tone ? 'feu ' + day.tone : 'feu indisponible';
  button.title = [day.detail || date, label].join(' · ');
  button.setAttribute('aria-label', button.title);
  if (day.score != null) {
    const point = el('i', 'pc-point');
    point.style.top = ((PACING_PLOT_BASE - day.score) / PACING_PLOT_BASE) * 100 + '%';
    button.appendChild(point);
  }
  const barSlot = el('span', 'pc-bar-slot');
  barSlot.appendChild(pacingLightMark(day.tone));
  button.append(barSlot, el('span', 'pc-day-label', date.slice(0, 3)));
  return button;
}

/** Fill the merged recovery header with the compact score ring and day verdict. */
function pacingUpdateRecoveryHeader(header, day, light) {
  const { title, subtitle } = pacingRecoveryStatus(day, light);
  const ring = pacingScoreRing(day.score, day.date);
  const status = el('div', 'pc-status');
  status.append(el('b', null, title), el('span', null, subtitle));
  if (ring) header.replaceChildren(ring, status);
  else header.replaceChildren(status);
}

/** Build the merged Récupération card: compact ring, verdict, curve, grey bars and streak. */
function pacingRecoveryCard(week, items, light) {
  const card = el('div', 'carte pc-week pc-today');
  const openSheet = () => pacingOverviewSheet(items);
  const header = el('div', 'pc-reading');
  header.setAttribute('aria-live', 'polite');
  rkMakeFocusableAction(header, openSheet);
  card.appendChild(header);
  const hasScores = week.some((day) => day.score != null);
  let period = '';
  if (hasScores) {
    const plot = el('div', 'pc-plot-area');
    plot.appendChild(pacingScorePlot(week));
    const buttons = week.map(pacingWeekButton);
    const select = (index) => {
      pacingUpdateRecoveryHeader(header, week[index], light);
      buttons.forEach((button, pos) => button.setAttribute('aria-pressed', String(pos === index)));
    };
    buttons.forEach((button, index) => {
      button.onclick = () => select(index);
      plot.appendChild(button);
    });
    select(week.length - 1);
    card.appendChild(plot);
    period =
      week.length > 1
        ? rkShortDate(week[0].date, 'axe') + ' – ' + rkShortDate(week.at(-1).date, 'axe')
        : rkShortDate(week[0].date);
  } else {
    const date = light.visuel?.dates?.at(-1);
    pacingUpdateRecoveryHeader(header, { date, score: null, tone: null }, light);
    if (light.visuel?.dates?.length > 1) card.appendChild(pacingLightStrip(light.visuel));
    period = date ? rkShortDate(date) : '';
  }
  const streak = pacingStreakRow(items, openSheet);
  if (streak) card.appendChild(streak);
  return pacingSourceFrame(card, 'Récupération', period);
}

/**
 * One row of the Traitement page. A row whose neighbour is missing keeps the card alone, in full
 * width; an empty row is not drawn.
 * @param {Array<HTMLElement|null|undefined>} cards the cards of the row, left to right
 * @param {string} [variant] extra class of a pair with its own proportions
 * @returns {HTMLElement|null} the row
 */
function pacingRow(cards, variant) {
  const present = cards.filter(Boolean);
  if (!present.length) return null;
  const isPair = present.length > 1;
  const row = el(
    'div',
    'pc-row' + (isPair ? ' pair' : '') + (isPair && variant ? ' ' + variant : '')
  );
  row.append(...present);
  return row;
}

/**
 * One part of Traitement or Santé: its title, then its rows; nothing when it has no row.
 * @param {string} title
 * @param {Array<HTMLElement|null>} rows
 * @returns {Array<HTMLElement>}
 */
function overviewPart(title, rows) {
  const present = rows.filter(Boolean);
  return present.length ? [el('h2', 'hl-title', title), ...present] : [];
}

/**
 * Layout of Traitement: the reading in full width, then Ton énergie | Récupération, Ton cœur | the
 * two figures, Pharmacie | Journal, the programme, and the doctor dossier at the very end of the
 * page.
 * @param {HTMLElement} section
 * @param {Theme} theme
 */
function pacingOverview(section, theme) {
  const band = section.querySelector(':scope > .bloc[data-type="kpis"]');
  const items = theme.blocs.find((block) => block.type === 'kpis')?.items || [];
  const light = items.find((item) => item.ico === 'rk-batterie');
  if (!band || !light) return;
  const recovery = items.find((item) => item.ico === 'rk-lever');
  const week = pacingRecoveryWeek(light, recovery);
  const days = rkFindBlockByType(briefs[dayIndex], 'pacing_frise')?.jours || [];
  const figures = pacingOverviewFigures(items, days);
  const daily = el('div', 'pc-daily-kpis');
  daily.appendChild(rkKpiBanner(figures, 'pacing', figures.length));
  const wrappers = new Set();
  const take = (type) => {
    const frame = section.querySelector('.rk-cadre[data-type="' + type + '"]');
    if (frame) wrappers.add(frame.closest('.bloc'));
    return frame;
  };
  const recoveryCard = pacingRecoveryCard(week, items, light);
  recoveryCard.classList.add('rk-sky-night');
  const rows = [
    pacingRow([take('analyse')]),
    ...overviewPart('Aujourd’hui', [
      pacingRow([take('pacing_jour'), recoveryCard]),
      pacingRow([take('pacing_journee'), daily], 'heart'),
    ]),
    ...overviewPart('Ton programme', [pacingRow([take('pacing_palier')])]),
    ...overviewPart('Ton suivi', [
      pacingRow([take('pacing_traitements'), take('pacing_frise')]),
      pacingRow([take('pacing_dossier')]),
    ]),
  ];
  band.classList.add('pc-overview');
  band.replaceChildren(...rows.filter(Boolean));
  section.prepend(band);
  for (const wrapper of wrappers) {
    if (wrapper !== band && !wrapper.querySelector('.rk-cadre')) wrapper.remove();
  }
}
