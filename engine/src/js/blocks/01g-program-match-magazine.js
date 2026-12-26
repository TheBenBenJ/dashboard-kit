/*
 * Training programme, range chart, match, lineups, deadlines and magazine blocks of the Dashboard.
 * Each renderer turns one block from build/ (French wire keys, read into English locals) into a
 * card element. Shared helpers come from core/ (el, svg, rkStatusBadge, rkListRow...).
 * Sizes ending in _PX are in the SVG units of each chart's view box.
 */

const PROGRAM_RING_SIZE_PX = 56; // SVG viewBox side of the week ring
const PROGRAM_RING_CENTER_PX = 28; // half of PROGRAM_RING_SIZE_PX
const PROGRAM_RING_RIM_RADIUS_PX = 18;
const PROGRAM_RING_RADIUS_PX = 23.5;
const PROGRAM_RING_STROKE_PX = 4.8; // stroke width of the progress arc, SVG units
const PROGRAM_RING_RIM_STROKE_PX = 1;
const PROGRAM_HERO_EXERCISES = 6;
const PROGRAM_CARDIO_STATS = 3;
const PROGRAM_MUSCLE_GROUPS = 3; // muscle groups named in the hero meta line

const RANGE_DEFAULT_WIDTH_PX = 560;
const RANGE_ROW_HEIGHT_PX = 30;
const RANGE_HEADER_HEIGHT_PX = 26;
const RANGE_LABEL_WIDTH_PX = 210; // left column with the item names
const RANGE_RIGHT_MARGIN_PX = 60;
const RANGE_MAX_HEADROOM = 1.05; // the axis ends 5 % above the highest value
const RANGE_MIN_FLOOR = 0.9; // and 10 % below the lowest one
const RANGE_NAME_MAX_CHARS = 34; // longer names are cut to RANGE_NAME_MAX_CHARS - 1 characters
const RANGE_NO_REFERENCE_MIN = 1e9; // lower bound used when there is no reference line
const RANGE_BAR_HEIGHT_PX = 12; // SVG units; rx is half of it so both ends are fully round
const RANGE_BAR_MIN_WIDTH_PX = 4; // a point range stays visible
const RANGE_BELOW_REF_OPACITY = 0.45; // ranges that do not reach the reference line are faded

const LINEUP_WIDTH_PX = 300;
const LINEUP_HEIGHT_PX = 440;
const LINEUP_BANDS = 8;
const LINEUP_CENTER_RADIUS_PX = 34;
const LINEUP_PLAYER_RADIUS_PX = 11;

const PROGRAM_DAY_LABELS = [
  'lundi',
  'mardi',
  'mercredi',
  'jeudi',
  'vendredi',
  'samedi',
  'dimanche',
];
const PROGRAM_ORDER_DONE = 100; // done sessions go last in the scrolling rail
const PROGRAM_ORDER_MISSED = -1; // missed sessions go first
const PROGRAM_ORDER_UNPLANNED = 50;
const PROGRAM_RAIL_MIN_SCROLL_PX = 280;
const PROGRAM_RAIL_SCROLL_RATIO = 0.8;
const PROGRAM_LEGEND = [
  { cat: 'muscu', label: 'Musculation' },
  { cat: 'cardio', label: 'Course' },
];
/**
 * Draws the ring of sessions done over sessions planned this week.
 * @param {number} done Sessions done.
 * @param {number} planned Sessions planned.
 * @returns {HTMLElement}
 */
function programWeekRing(done, planned) {
  const ring = el('div', 'pv-anneau');
  const chart = svg('svg', { viewBox: `0 0 ${PROGRAM_RING_SIZE_PX} ${PROGRAM_RING_SIZE_PX}` });
  const center = PROGRAM_RING_CENTER_PX;
  const circumference = 2 * Math.PI * PROGRAM_RING_RADIUS_PX;
  chart.appendChild(
    svg('circle', {
      cx: center,
      cy: center,
      r: PROGRAM_RING_RIM_RADIUS_PX,
      fill: 'var(--rk-cadre)',
      stroke: 'var(--rk-bord-2)',
      'stroke-width': PROGRAM_RING_RIM_STROKE_PX,
    })
  );
  chart.appendChild(
    svg('circle', {
      cx: center,
      cy: center,
      r: PROGRAM_RING_RADIUS_PX,
      fill: 'none',
      stroke: 'var(--surface-2)',
      'stroke-width': PROGRAM_RING_STROKE_PX,
    })
  );
  chart.appendChild(
    svg('circle', {
      cx: center,
      cy: center,
      r: PROGRAM_RING_RADIUS_PX,
      fill: 'none',
      stroke: 'var(--accent)',
      'stroke-width': PROGRAM_RING_STROKE_PX,
      'stroke-linecap': 'round',
      'stroke-dasharray': circumference,
      'stroke-dashoffset': circumference * (1 - (planned ? done / planned : 0)),
      transform: `rotate(-90 ${center} ${center})`,
    })
  );
  ring.appendChild(chart);
  ring.appendChild(el('b', null, done + '/' + planned));
  ring.appendChild(el('small', null, 'séances'));
  return ring;
}

/**
 * Builds the week header: title, subtitle and the done/planned ring.
 * @param {string} subtitle Block subtitle.
 * @param {object[]} week Days of the week (wire shape).
 * @returns {HTMLElement}
 */
function programWeekHeader(subtitle, week) {
  const planned = week.filter((day) => day.seance).length;
  const done = week.filter((day) => day.fait).length;
  const header = el('div', 'pv-entete');
  const titleBox = el('div');
  titleBox.appendChild(el('h4', null, 'Ta semaine'));
  titleBox.appendChild(el('div', 'sous', subtitle || ''));
  header.appendChild(titleBox);
  header.appendChild(programWeekRing(done, planned));
  return header;
}

/**
 * Finds the first session still ahead this week.
 * @param {object[]} week Days of the week (wire shape).
 * @returns {{day: object, weekday: number}|null} The day and its index in the week.
 */
function programNextDay(week) {
  let next = null;
  week.forEach((day, weekday) => {
    if (!next && day.seance && !day.passe && !day.auj && !day.fait) next = { day, weekday };
  });
  return next;
}

/**
 * Names the state of the day shown in the hero chip.
 * @param {object} today Today's entry (wire shape: etat).
 * @param {{day: object, weekday: number}|null} next Next session ahead, if any.
 * @returns {string}
 */
function programHeroState(today, next) {
  if (today.etat === 'fait') return 'Faite ✓';
  if (today.etat === 'rattrapage') return 'À rattraper';
  if (today.etat !== 'repos') return 'Aujourd’hui';
  return next
    ? 'Repos · prochaine séance ' + PROGRAM_DAY_LABELS[next.weekday] + ' ' + next.day.num
    : 'Repos';
}

/**
 * Builds the right side of the hero: run figures for a cardio session, exercise list otherwise.
 * @param {object} session Session (wire shape: cat, exercices).
 * @returns {HTMLElement}
 */
function programHeroBody(session) {
  if (session.cat === 'cardio') {
    const stats = el('div', 'pv-stats');
    session.exercices.slice(0, PROGRAM_CARDIO_STATS).forEach((exercise) => {
      const stat = el('div', 'pv-stat');
      stat.appendChild(el('small', null, exercise.groupe || ''));
      stat.appendChild(el('b', null, exercise.nom));
      stats.appendChild(stat);
    });
    return stats;
  }
  const list = el('ol', 'pv-exos');
  session.exercices.slice(0, PROGRAM_HERO_EXERCISES).forEach((exercise) => {
    const item = el('li');
    item.appendChild(el('b', null, exercise.nom));
    item.appendChild(el('small', null, exercise.groupe || ''));
    list.appendChild(item);
  });
  return list;
}

/**
 * Builds the hero of the day: state chip, session name, detail, muscle groups, exercises.
 * On a rest day it shows the next session of the week.
 * @param {object} programBlock The programme block (wire shape).
 * @param {Object<string, object>} byName Sessions by name.
 * @returns {{hero: HTMLElement, name: string}} The hero and the session name it shows.
 */
function programHero(programBlock, byName) {
  const today = programBlock.aujourdhui || {};
  const week = programBlock.semaine || [];
  let name = (today.libelle || 'Repos').replace(/^Rattrapage : /, '');
  let session = byName[name];
  let cat = today.etat === 'repos' ? 'repos' : today.cat || 'muscu';
  const next = programNextDay(week);
  if (today.etat === 'repos' && next) {
    name = next.day.seance;
    session = byName[name];
    cat = next.day.cat || 'muscu';
  }
  const hero = el('div', 'pv-hero ' + cat);
  const heroText = el('div', 'pv-hero-g');
  heroText.appendChild(el('span', 'pv-chip', programHeroState(today, next)));
  heroText.appendChild(el('h3', null, name));
  if (session && session.detail) heroText.appendChild(el('p', null, session.detail));
  else if (today.texte) heroText.appendChild(el('p', null, today.texte));
  if (session && session.exercices && session.cat !== 'cardio') {
    const groups = {};
    session.exercices.forEach((exercise) => {
      if (exercise.groupe) groups[exercise.groupe] = 1;
    });
    const keys = Object.keys(groups);
    if (keys.length) {
      heroText.appendChild(
        el(
          'div',
          'pv-meta',
          session.exercices.length +
            ' exercices · ' +
            keys.slice(0, PROGRAM_MUSCLE_GROUPS).join(', ')
        )
      );
    }
  }
  hero.appendChild(heroText);
  if (session && session.exercices && session.exercices.length) {
    hero.appendChild(programHeroBody(session));
  }
  return { hero, name };
}

/**
 * Builds one day tile of the week strip.
 * @param {object} day Day (wire shape: jour, num, seance, cat, fait, passe, auj, faits).
 * @returns {HTMLElement}
 */
function programDayTile(day) {
  const missing = day.seance && day.passe && !day.fait;
  const tile = el(
    'div',
    'pv-jour ' +
      (day.cat || 'repos') +
      (day.auj ? ' auj' : '') +
      (day.fait ? ' fait' : '') +
      (missing ? ' manque' : '') +
      (!day.seance ? ' libre' : '')
  );
  tile.appendChild(el('small', null, day.jour));
  tile.appendChild(el('b', null, String(day.num)));
  const label = day.seance
    ? day.seance.replace(/^Séance /, '')
    : day.faits && day.faits.length
      ? day.faits[0]
      : 'Repos';
  tile.appendChild(el('span', 'pv-nom', label));
  tile.appendChild(
    el(
      'em',
      null,
      day.fait ? '✓ fait' : missing ? 'manqué' : day.auj && day.seance ? 'aujourd’hui' : ''
    )
  );
  tile.title =
    (day.seance ? 'Prévu : ' + day.seance : 'Rien de prévu') +
    (day.faits && day.faits.length ? ' · Strava : ' + day.faits.join(', ') : '');
  return tile;
}

/**
 * Builds one scrolling session card: header with its day, then its exercises or run figures.
 * @param {object} session Session (wire shape: nom, cat, detail, exercices).
 * @param {object|undefined} entry Day it is planned on (text, missed, done).
 * @returns {HTMLElement}
 */
function programSessionCard(session, entry) {
  const card = el('div', 'pv-carte ' + session.cat);
  const head = el('div', 'pv-carte-tete');
  const icon = el('i', 'pic');
  icon.appendChild(createIcon(rkSportIcon(session.cat, session.nom)));
  head.appendChild(icon);
  const nameBlock = el('div');
  nameBlock.appendChild(el('b', null, session.nom));
  if (session.detail) nameBlock.appendChild(el('small', null, session.detail));
  head.appendChild(nameBlock);
  if (entry) {
    head.appendChild(
      el('span', 'pv-quand' + (entry.manque ? ' manque' : entry.fait ? ' fait' : ''), entry.txt)
    );
  }
  card.appendChild(head);
  if (session.cat === 'cardio') {
    const figures = el('div', 'pv-kv');
    (session.exercices || []).forEach((exercise) => {
      const figure = el('div');
      figure.appendChild(el('small', null, exercise.groupe || ''));
      figure.appendChild(el('b', null, exercise.nom));
      figures.appendChild(figure);
    });
    card.appendChild(figures);
  } else {
    const list = el('ul', 'pv-liste');
    (session.exercices || []).forEach((exercise, index) => {
      const item = el('li');
      item.appendChild(el('span', 'n', String(index + 1)));
      item.appendChild(el('b', null, exercise.nom));
      item.appendChild(el('small', null, exercise.groupe || ''));
      list.appendChild(item);
    });
    card.appendChild(list);
  }
  return card;
}

/**
 * Builds the previous/next arrows that scroll the session rail.
 * @param {HTMLElement} rail The scrolling rail.
 * @returns {HTMLElement}
 */
function programRailArrows(rail) {
  const arrows = el('span', 'pv-fleches');
  arrows.append(
    ...rkStepButtons({
      labels: ['Séances précédentes', 'Séances suivantes'],
      onStep: (step) =>
        rail.scrollBy({
          left:
            step *
            Math.max(PROGRAM_RAIL_MIN_SCROLL_PX, rail.clientWidth * PROGRAM_RAIL_SCROLL_RATIO),
          behavior: 'smooth',
        }),
    })
  );
  return arrows;
}

/**
 * Appends « Tes séances »: the title with its legend and arrows, then the scrolling cards.
 * @param {HTMLElement} card Programme card to fill.
 * @param {object} programBlock The programme block (wire shape).
 * @param {string} heroName Name of the session shown in the hero (highlighted in the rail).
 * @returns {void}
 */
function programAppendSessions(card, programBlock, heroName) {
  const week = programBlock.semaine || [];
  const today = programBlock.aujourdhui || {};
  const dayByName = {};
  week.forEach((day, k) => {
    if (day.seance) {
      dayByName[day.seance] = {
        txt: (day.fait ? '✓ ' : day.passe ? 'manqué ' : '') + PROGRAM_DAY_LABELS[k],
        manque: day.passe && !day.fait,
        fait: day.fait,
      };
    }
  });
  const orderByName = {};
  week.forEach((day, k) => {
    if (day.seance && orderByName[day.seance] == null) {
      orderByName[day.seance] = day.fait
        ? PROGRAM_ORDER_DONE
        : day.passe
          ? PROGRAM_ORDER_MISSED
          : k;
    }
  });
  const sessions = (programBlock.seances || []).slice().sort((sessionA, sessionB) => {
    const orderA = orderByName[sessionA.nom];
    const orderB = orderByName[sessionB.nom];
    return (
      (orderA == null ? PROGRAM_ORDER_UNPLANNED : orderA) -
      (orderB == null ? PROGRAM_ORDER_UNPLANNED : orderB)
    );
  });
  if (!sessions.length) return;
  const sectionHead = el('div', 'pv-titre');
  sectionHead.appendChild(el('h5', null, 'Tes séances'));
  const legend = el('span', 'pv-leg');
  PROGRAM_LEGEND.forEach(({ cat, label }) => {
    const entry = el('span');
    const swatch = el('i');
    swatch.style.background = 'var(--' + cat + ')';
    entry.appendChild(swatch);
    entry.appendChild(document.createTextNode(label));
    legend.appendChild(entry);
  });
  sectionHead.appendChild(legend);
  card.appendChild(sectionHead);
  const rail = el('div', 'pv-rail');
  sessions.forEach((session) => {
    const sessionCard = programSessionCard(session, dayByName[session.nom]);
    if (today.etat !== 'repos' && session.nom === heroName) sessionCard.classList.add('du-jour');
    rail.appendChild(sessionCard);
  });
  sectionHead.appendChild(programRailArrows(rail));
  card.appendChild(rail);
}

/**
 * Renders the training week of the programme block: ring, hero of the day, week tiles and the
 * scrolling session cards.
 * @param {object} programBlock the programme block (`aujourdhui`, `semaine`, `seances`,
 *   `sous_titre`)
 * @param {object} brief the whole brief, unused by the card itself
 * @returns {HTMLElement} the card
 */
function renderProgramBlock(programBlock, brief) {
  const card = el('div', 'carte programme v2');
  const week = programBlock.semaine || [];
  const byName = {};
  (programBlock.seances || []).forEach((programSession) => {
    byName[programSession.nom] = programSession;
  });
  card.appendChild(programWeekHeader(programBlock.sous_titre, week));
  const { hero, name } = programHero(programBlock, byName);
  card.appendChild(hero);
  const weekTiles = el('div', 'pv-semaine');
  week.forEach((day) => {
    weekTiles.appendChild(programDayTile(day));
  });
  card.appendChild(weekTiles);
  programAppendSessions(card, programBlock, name);
  return card;
}
const RANGE_TOP_PADDING_PX = 14; // top of the reference line
const RANGE_BOTTOM_PADDING_PX = 2;
const RANGE_REF_LABEL_Y_PX = 10;
const RANGE_REF_DASH = '3 3';
const RANGE_FIRST_ROW_Y_PX = 22;
const RANGE_NAME_GAP_PX = 10;
const RANGE_NAME_BASELINE_PX = 11;
const RANGE_BAR_OFFSET_Y_PX = 2;
const RANGE_VALUE_GAP_PX = 7;
const RANGE_VALUE_BASELINE_PX = 12;

/**
 * Draws the dashed reference line of a range chart and its label.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} rangesBlock Ranges block (wire shape: repere, repere_libelle, unite).
 * @param {{scaleX: Function, height: number}} scale Value to x mapping, and the chart height.
 * @returns {void}
 */
function rangesAppendReference(chart, rangesBlock, { scaleX, height }) {
  chart.appendChild(
    svg('line', {
      x1: scaleX(rangesBlock.repere),
      x2: scaleX(rangesBlock.repere),
      y1: RANGE_TOP_PADDING_PX,
      y2: height - RANGE_BOTTOM_PADDING_PX,
      stroke: 'var(--texte-3)',
      'stroke-dasharray': RANGE_REF_DASH,
    })
  );
  const label = svg('text', {
    x: scaleX(rangesBlock.repere),
    y: RANGE_REF_LABEL_Y_PX,
    'text-anchor': 'middle',
    class: 'val',
  });
  label.textContent =
    (rangesBlock.repere_libelle || 'Repère') +
    ' ' +
    formatNumber(rangesBlock.repere) +
    ' ' +
    (rangesBlock.unite || '');
  chart.appendChild(label);
}

/**
 * Draws one row of a range chart: name, bar from min to max, value label, hover tooltip.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} rangesBlock Ranges block (wire shape: repere, unite).
 * @param {{item: object, index: number, scaleX: Function, bubble: object}} row Row to draw.
 * @returns {void}
 */
function rangesAppendRow(chart, rangesBlock, row) {
  const { item, index, scaleX, bubble } = row;
  const y = index * RANGE_ROW_HEIGHT_PX + RANGE_FIRST_ROW_Y_PX;
  const name = svg('text', {
    x: RANGE_LABEL_WIDTH_PX - RANGE_NAME_GAP_PX,
    y: y + RANGE_NAME_BASELINE_PX,
    'text-anchor': 'end',
  });
  name.textContent =
    item.nom.length > RANGE_NAME_MAX_CHARS
      ? item.nom.slice(0, RANGE_NAME_MAX_CHARS - 1) + '…'
      : item.nom;
  chart.appendChild(name);
  const aboveRef = rangesBlock.repere == null || item.max > rangesBlock.repere;
  const bar = svg('rect', {
    x: scaleX(item.min),
    y: y + RANGE_BAR_OFFSET_Y_PX,
    width: Math.max(scaleX(item.max) - scaleX(item.min), RANGE_BAR_MIN_WIDTH_PX),
    height: RANGE_BAR_HEIGHT_PX,
    rx: RANGE_BAR_HEIGHT_PX / 2,
    fill: 'var(--serie-1)',
    opacity: aboveRef ? 1 : RANGE_BELOW_REF_OPACITY,
  });
  chart.appendChild(bar);
  const valueLabel = svg('text', {
    x: scaleX(item.max) + RANGE_VALUE_GAP_PX,
    y: y + RANGE_VALUE_BASELINE_PX,
    class: 'val',
  });
  valueLabel.textContent =
    (item.min === item.max ? '' : formatNumber(item.min) + ' à ') + formatNumber(item.max);
  chart.appendChild(valueLabel);
  bar.addEventListener('mousemove', (event) => {
    bubble.show(
      event,
      item.nom +
        ' : ' +
        formatNumber(item.min) +
        ' à ' +
        formatNumber(item.max) +
        ' ' +
        (rangesBlock.unite || '') +
        (item.info ? ' · ' + item.info : '')
    );
  });
  bar.addEventListener('mouseleave', bubble.hide);
}

/**
 * Renders a range chart: one min-to-max bar per item against an optional reference line.
 * @param {object} rangesBlock Ranges block (wire shape: titre, sous_titre, items, repere, unite).
 * @returns {HTMLElement}
 */
function renderRangesBlock(rangesBlock) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, rangesBlock.titre));
  const width = CHART_FULL_WIDTH || RANGE_DEFAULT_WIDTH_PX;
  const height = rangesBlock.items.length * RANGE_ROW_HEIGHT_PX + RANGE_HEADER_HEIGHT_PX;
  const plotWidth = width - RANGE_LABEL_WIDTH_PX - RANGE_RIGHT_MARGIN_PX;
  const bubble = attachTooltip(card);
  const maxValue =
    Math.max.apply(
      null,
      rangesBlock.items.map((rangeItem) => rangeItem.max).concat([rangesBlock.repere || 0])
    ) * RANGE_MAX_HEADROOM;
  const minValue =
    Math.min.apply(
      null,
      rangesBlock.items
        .map((rangeItem) => rangeItem.min)
        .concat([rangesBlock.repere || RANGE_NO_REFERENCE_MIN])
    ) * RANGE_MIN_FLOOR;
  const scaleX = (value) =>
    RANGE_LABEL_WIDTH_PX + ((value - minValue) / (maxValue - minValue)) * plotWidth;
  const chart = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    role: 'img',
    'aria-label': rangesBlock.titre,
  });
  if (rangesBlock.repere != null) rangesAppendReference(chart, rangesBlock, { scaleX, height });
  rangesBlock.items.forEach((item, index) => {
    rangesAppendRow(chart, rangesBlock, { item, index, scaleX, bubble });
  });
  card.appendChild(chart);
  return card;
}

/** Crest initials keep at most this many letters. */
const MATCH_INITIALS_MAX_LETTERS = 3;
/** Words this short (« de », « la ») give no initial, unless they are in capitals (« OM »). */
const MATCH_INITIALS_SHORT_WORD_CHARS = 2;

/**
 * Builds the initials of a club or country name (up to three letters), for a crest placeholder.
 * @param {string} name
 * @returns {string}
 */
function getInitials(name) {
  return name
    .split(/[\s-]+/)
    .filter((word) => word.length > MATCH_INITIALS_SHORT_WORD_CHARS || /[A-Z]{2}/.test(word))
    .map((word) => word[0])
    .join('')
    .slice(0, MATCH_INITIALS_MAX_LETTERS)
    .toUpperCase();
}

/**
 * Picks the blurred backdrop of a match card: its stadium photo when known, else the followed
 * club's own stadium for its matches, else the competition logo.
 * @param {object} matchBlock Match block (wire shape).
 * @returns {{ url: string, logo: boolean }|null}
 */
function matchBackdrop(matchBlock) {
  if (safeUrl(matchBlock.image)) return { url: matchBlock.image, logo: false };
  const teams = [matchBlock.domicile, matchBlock.exterieur, matchBlock.suivie].join(' ');
  if (RK_OWNER.club.photo && rkOwnerClubIn(teams)) return { url: RK_OWNER.club.photo, logo: false };
  const domain =
    typeof rkResolveCompetition === 'function'
      ? rkResolveCompetition(matchBlock.competition)
      : null;
  return domain ? { url: rkRenderBrandIcon(domain), logo: true } : null;
}

/**
 * Renders the next-match poster: the two crests, date, venue, channel, countdown and form.
 * With lineups available the lineups card follows.
 * @param {object} matchBlock Match block (wire shape: domicile, exterieur, logos, quand,
 *   compos...).
 * @returns {HTMLElement}
 */
function renderMatchBlock(matchBlock) {
  const hasRealPhoto = safeUrl(matchBlock.image) && !matchBlock.stade_repli;
  const card = el('div', 'carte affiche' + (hasRealPhoto ? ' photo' : ''));
  if (hasRealPhoto)
    card.style.backgroundImage = 'url("' + matchBlock.image.replace(/"/g, '%22') + '")';
  else {
    const backdrop = matchBackdrop(matchBlock);
    if (backdrop) rkPaintBackdrop(card, backdrop.url, { logo: backdrop.logo });
  }
  const competitionLabel = matchBlock.competition || 'Prochain match';
  const heading = el('small', 'affiche-compet');
  const competitionDomain = rkResolveCompetition(competitionLabel);
  if (competitionDomain) heading.appendChild(rkLogo(competitionDomain, competitionLabel));
  heading.appendChild(document.createTextNode(competitionLabel));
  card.appendChild(heading);
  const duel = el('div', 'duel');
  [matchBlock.domicile, matchBlock.exterieur].forEach((name, index) => {
    const team = el('div', 'eq' + (name === matchBlock.suivie ? ' suivie' : ''));
    const crest = el('div', 'blason', getInitials(name));
    team.appendChild(crest);
    if (typeof rkRenderCrest === 'function')
      rkRenderCrest(crest, name, (matchBlock.logos || [])[index]);
    team.appendChild(document.createTextNode(name));
    duel.appendChild(team);
    if (index === 0) duel.appendChild(el('div', 'vs', 'vs'));
  });
  card.appendChild(duel);
  card.appendChild(el('div', 'quand', matchBlock.quand));
  if (matchBlock.lieu) card.appendChild(el('div', 'ou', matchBlock.lieu));
  if (matchBlock.chaine) card.appendChild(el('div', 'ou', 'Sur ' + matchBlock.chaine));
  if (matchBlock.rebours) card.appendChild(el('div', 'rebours', matchBlock.rebours));
  if (matchBlock.forme && matchBlock.forme.length) {
    const form = el('div', 'forme');
    matchBlock.forme.forEach((pastMatch) => {
      const result = el('span', pastMatch.issue);
      result.appendChild(el('b', null, pastMatch.issue));
      result.appendChild(document.createTextNode(pastMatch.texte));
      form.appendChild(result);
    });
    card.appendChild(form);
  }
  if (matchBlock.credit && hasRealPhoto) card.appendChild(el('span', 'credit', matchBlock.credit));
  if (!matchBlock.compos) return card;
  const lineupsCard = renderLineupsBlock(matchBlock);
  if (!lineupsCard) return card;
  const wrap = el('div');
  wrap.appendChild(card);
  wrap.appendChild(lineupsCard);
  return wrap;
}

const LINEUP_MARGIN_PX = 10;
const LINEUP_CORNER_RADIUS_PX = 14;
const LINEUP_BIG_BOX = { halfWidth: 70, width: 140, height: 64 };
const LINEUP_SMALL_BOX = { halfWidth: 30, width: 60, height: 24 };
const LINEUP_KEEPER_OFFSET_PX = 34; // distance from the goal line to the goalkeeper's row
const LINEUP_ROWS_RESERVED_PX = 70; // pitch height kept free around the rows of one half
const LINEUP_NUMBER_BASELINE_PX = 4;
const LINEUP_NAME_BASELINE_PX = 24;
const LINEUP_DEFAULT_SYSTEM = '4-3-3';
/** The numbers of a system (« 4-3-3 ») are read in base ten. */
const LINEUP_SYSTEM_RADIX = 10;
/** A player listed without a number shows at most this many initials on his disc. */
const LINEUP_PLAYER_INITIALS_MAX_LETTERS = 2;

/**
 * Draws the penalty box and the goal area in front of one goal.
 * @param {SVGElement} pitch Pitch SVG.
 * @param {number} goalY Y of the goal line.
 * @param {number} direction 1 when the pitch extends downwards from the goal line, -1 upwards.
 * @returns {void}
 */
function lineupAppendGoalBoxes(pitch, goalY, direction) {
  const centerX = LINEUP_WIDTH_PX / 2;
  [LINEUP_BIG_BOX, LINEUP_SMALL_BOX].forEach((box) => {
    pitch.appendChild(
      svg('rect', {
        x: centerX - box.halfWidth,
        y: direction > 0 ? goalY : goalY - box.height,
        width: box.width,
        height: box.height,
        class: 'ligne',
      })
    );
  });
}

/**
 * Draws the pitch: grass, stripes, outline, halfway line, centre circle and both boxes.
 * @param {SVGElement} pitch Pitch SVG.
 * @returns {void}
 */
function lineupAppendPitch(pitch) {
  const pitchWidth = LINEUP_WIDTH_PX;
  const pitchHeight = LINEUP_HEIGHT_PX;
  pitch.appendChild(
    svg('rect', {
      x: 0,
      y: 0,
      width: pitchWidth,
      height: pitchHeight,
      rx: LINEUP_CORNER_RADIUS_PX,
      class: 'gazon',
    })
  );
  for (let band = 0; band < LINEUP_BANDS; band++) {
    pitch.appendChild(
      svg('rect', {
        x: 0,
        y: (band * pitchHeight) / LINEUP_BANDS,
        width: pitchWidth,
        height: pitchHeight / LINEUP_BANDS,
        class: 'bande' + (band % 2 ? ' b' : ''),
      })
    );
  }
  const edge = LINEUP_MARGIN_PX;
  pitch.appendChild(
    svg('rect', {
      x: edge,
      y: edge,
      width: pitchWidth - 2 * edge,
      height: pitchHeight - 2 * edge,
      class: 'ligne',
    })
  );
  pitch.appendChild(
    svg('line', {
      x1: edge,
      x2: pitchWidth - edge,
      y1: pitchHeight / 2,
      y2: pitchHeight / 2,
      class: 'ligne',
    })
  );
  pitch.appendChild(
    svg('circle', {
      cx: pitchWidth / 2,
      cy: pitchHeight / 2,
      r: LINEUP_CENTER_RADIUS_PX,
      class: 'ligne',
    })
  );
  lineupAppendGoalBoxes(pitch, edge, 1);
  lineupAppendGoalBoxes(pitch, pitchHeight - edge, -1);
}

/**
 * Draws one player: a disc with his number (or initials) and his surname under it.
 * @param {SVGElement} pitch Pitch SVG.
 * @param {{name: string, x: number, y: number, isHome: boolean, isKeeper: boolean}} player
 * @returns {void}
 */
function lineupAppendPlayer(pitch, player) {
  const { name, x, y, isHome, isKeeper } = player;
  const group = svg('g', {
    class: 'joueur' + (isHome ? ' dom' : ' ext') + (isKeeper ? ' gardien' : ''),
  });
  group.appendChild(svg('circle', { cx: x, cy: y, r: LINEUP_PLAYER_RADIUS_PX }));
  const number = svg('text', {
    x: x,
    y: y + LINEUP_NUMBER_BASELINE_PX,
    'text-anchor': 'middle',
    class: 'num',
  });
  number.textContent =
    String(name).replace(/^.*?(\d+).*$/, '$1') === String(name)
      ? getInitials(String(name)).slice(0, LINEUP_PLAYER_INITIALS_MAX_LETTERS)
      : String(name).replace(/^.*?(\d+).*$/, '$1');
  group.appendChild(number);
  const surname = svg('text', {
    x: x,
    y: y + LINEUP_NAME_BASELINE_PX,
    'text-anchor': 'middle',
    class: 'nom',
  });
  surname.textContent = String(name)
    .replace(/^\d+\s*/, '')
    .split(' ')
    .slice(-1)[0];
  group.appendChild(surname);
  pitch.appendChild(group);
}

/**
 * Places a team on its half of the pitch following its system (4-3-3...), goalkeeper first.
 * @param {SVGElement} pitch Pitch SVG.
 * @param {object|undefined} team Team lineup (wire shape: joueurs, systeme).
 * @param {boolean} isHome True for the home team (top half).
 * @returns {void}
 */
function lineupPlaceTeam(pitch, team, isHome) {
  if (!team || !team.joueurs || !team.joueurs.length) return;
  const pitchWidth = LINEUP_WIDTH_PX;
  const pitchHeight = LINEUP_HEIGHT_PX;
  const players = team.joueurs.slice();
  const formation = String(team.systeme || LINEUP_DEFAULT_SYSTEM)
    .split('-')
    .map((count) => parseInt(count, LINEUP_SYSTEM_RADIX) || 0);
  const lineRows = [[players.shift()]];
  formation.forEach((count) => {
    lineRows.push(players.splice(0, count));
  });
  if (players.length) lineRows[lineRows.length - 1] = lineRows[lineRows.length - 1].concat(players);
  const rowCount = lineRows.length;
  lineRows.forEach((row, rowIndex) => {
    const depth = (rowIndex * (pitchHeight / 2 - LINEUP_ROWS_RESERVED_PX)) / (rowCount - 1);
    const y = isHome
      ? LINEUP_KEEPER_OFFSET_PX + depth
      : pitchHeight - LINEUP_KEEPER_OFFSET_PX - depth;
    row.forEach((name, index) => {
      let x = (pitchWidth / (row.length + 1)) * (index + 1);
      if (!isHome) x = pitchWidth - x;
      lineupAppendPlayer(pitch, { name, x, y, isHome, isKeeper: rowIndex === 0 });
    });
  });
}

/**
 * Tells whether a team has players to draw on the pitch.
 * @param {object|undefined} team Team lineup (wire shape: joueurs).
 * @returns {boolean}
 */
function lineupHasPlayers(team) {
  return Boolean(team && team.joueurs && team.joueurs.length);
}

/**
 * Tells whether a team has a called-up squad to list.
 * @param {object|undefined} team Team lineup (wire shape: groupe).
 * @returns {boolean}
 */
function lineupHasSquad(team) {
  return Boolean(team && team.groupe && team.groupe.length);
}

/**
 * The default title of the card: the elevens, else the club squad.
 * @param {object} lineups Lineups (wire shape: domicile, exterieur, fiabilite).
 * @returns {string}
 */
function lineupDefaultTitle(lineups) {
  const teams = [lineups.domicile, lineups.exterieur];
  if (teams.some(lineupHasPlayers))
    return lineups.fiabilite === 'officielle'
      ? 'Compositions officielles'
      : 'Compositions probables';
  return 'Groupe de ' + RK_OWNER.club.ville;
}

/**
 * Builds the card header: title (official or probable lineups) and the source, linked if safe.
 * @param {object} lineups Lineups (wire shape: titre, fiabilite, source, lien).
 * @returns {HTMLElement}
 */
function lineupHeader(lineups) {
  const head = el('div', 'compos-tete');
  const box = el('div');
  box.appendChild(el('h4', null, lineups.titre || lineupDefaultTitle(lineups)));
  const subtitle = el('div', 'sous');
  if (lineups.source) {
    const safeHref = safeUrl(lineups.lien);
    if (safeHref) {
      const sourceLink = el('a', null, lineups.source);
      sourceLink.href = safeHref;
      sourceLink.target = '_blank';
      sourceLink.rel = 'noopener';
      subtitle.appendChild(sourceLink);
    } else subtitle.textContent = lineups.source;
  }
  box.appendChild(subtitle);
  head.appendChild(box);
  return head;
}

/**
 * Builds a line of chips under a label (absentees, substitutes).
 * @param {string} classes Box classes.
 * @param {string} label Box label.
 * @param {string[]} names Chip texts.
 * @returns {HTMLElement}
 */
function lineupChipBox(classes, label, names) {
  const box = el('div', classes);
  box.appendChild(el('span', 'lib', label));
  names.forEach((name) => {
    box.appendChild(el('span', 'puce', name));
  });
  return box;
}

/**
 * Builds the text block of one team: name and system, squad, absentees, substitutes, note.
 * @param {object} team Team lineup (wire shape: systeme, groupe, absents, remplacants, note).
 * @param {string} name Team name.
 * @param {string} side `dom` or `ext`.
 * @returns {HTMLElement}
 */
function lineupTeamText(team, name, side) {
  const block = el('div', 'compos-eq ' + side);
  const title = el('b');
  title.appendChild(el('i', 'pt'));
  title.appendChild(
    document.createTextNode((name || '') + (team.systeme ? ' · ' + team.systeme : ''))
  );
  block.appendChild(title);
  (team.groupe || []).forEach((line) => {
    block.appendChild(lineupChipBox('absents banc', line.libelle, line.joueurs));
  });
  if (team.absents && team.absents.length) {
    block.appendChild(lineupChipBox('absents', 'Absents', team.absents));
  }
  if (team.remplacants && team.remplacants.length) {
    block.appendChild(lineupChipBox('absents banc', 'Remplaçants', team.remplacants));
  }
  if (team.note) block.appendChild(el('span', 'note-eq', team.note));
  return block;
}

/**
 * Builds the link to one article, or null when its URL is not safe.
 * @param {object} article Article (wire shape: titre, source, date, lien).
 * @returns {HTMLElement|null}
 */
function lineupArticleLink(article) {
  const href = safeUrl(article.lien);
  if (!href) return null;
  return rkListRow({
    href,
    title: article.titre,
    subtitle: [article.source, article.date].filter(Boolean).join(' · '),
  });
}

/**
 * The « À lire avant le match » line, which opens its links in a sheet; null when no link is safe.
 * @param {object[]} links Articles (wire shape: titre, source, date, lien).
 * @returns {HTMLElement|null}
 */
function lineupLinks(links) {
  const rows = links.map(lineupArticleLink).filter(Boolean);
  if (!rows.length) return null;
  const list = el('ul', 'rk-liste');
  list.append(...rows);
  return rkMoreList({
    label: 'À lire avant le match',
    value: String(rows.length),
    title: 'À lire avant le match',
    content: list,
  });
}

/**
 * Tells whether a team has anything to say beside its name.
 * @param {object|undefined} team Team lineup (wire shape).
 * @returns {boolean}
 */
function lineupHasText(team) {
  if (!team) return false;
  const lists = [team.joueurs, team.groupe, team.absents, team.remplacants];
  return Boolean(team.note) || lists.some((list) => list && list.length);
}

/**
 * Builds the right column: team texts, reading of the match, key points, links.
 * @param {object} matchBlock Match block (wire shape: compos, domicile, exterieur).
 * @returns {HTMLElement}
 */
function lineupTextColumn(matchBlock) {
  const lineups = matchBlock.compos;
  const right = el('div', 'compos-texte');
  [
    { team: lineups.domicile, name: matchBlock.domicile, side: 'dom' },
    { team: lineups.exterieur, name: matchBlock.exterieur, side: 'ext' },
  ].forEach(({ team, name, side }) => {
    if (lineupHasText(team)) right.appendChild(lineupTeamText(team, name, side));
  });
  if (lineups.analyse) {
    const analysis = el('div', 'compos-analyse');
    analysis.appendChild(el('h5', null, 'Lecture du match'));
    String(lineups.analyse)
      .split(/\n\s*\n/)
      .forEach((paragraph) => {
        if (paragraph.trim()) analysis.appendChild(el('p', null, paragraph.trim()));
      });
    right.appendChild(analysis);
  }
  if (lineups.cles && lineups.cles.length) {
    const keys = el('ul', 'compos-cles');
    lineups.cles.forEach((keyPoint) => {
      keys.appendChild(el('li', null, keyPoint));
    });
    right.appendChild(keys);
  }
  if (lineups.liens && lineups.liens.length) {
    const links = lineupLinks(lineups.liens);
    if (links) right.appendChild(links);
  }
  return right;
}

/**
 * Draws the pitch with the known elevens; with a single one, only its half of the pitch.
 * @param {object} lineups Lineups (wire shape: domicile, exterieur).
 * @returns {SVGElement}
 */
function lineupPitch(lineups) {
  const homeKnown = lineupHasPlayers(lineups.domicile);
  const bothKnown = homeKnown && lineupHasPlayers(lineups.exterieur);
  const half = LINEUP_HEIGHT_PX / 2;
  const top = bothKnown || homeKnown ? 0 : half;
  const pitch = svg('svg', {
    viewBox: [0, top, LINEUP_WIDTH_PX, bothKnown ? LINEUP_HEIGHT_PX : half].join(' '),
    class: 'terrain',
    role: 'img',
    'aria-label': 'Compositions',
  });
  lineupAppendPitch(pitch);
  lineupPlaceTeam(pitch, lineups.domicile, true);
  lineupPlaceTeam(pitch, lineups.exterieur, false);
  return pitch;
}

/**
 * Renders the lineups card: the pitch when an eleven is known, texts (or the club squad) beside it.
 * Without an eleven or a squad there is no card: the match poster alone fills its frame.
 * @param {object} matchBlock Match block (wire shape: compos, domicile, exterieur).
 * @returns {HTMLElement|null} null without an eleven or a squad
 */
function renderLineupsBlock(matchBlock) {
  const lineups = matchBlock.compos;
  const teams = [lineups.domicile, lineups.exterieur];
  const hasPitch = teams.some(lineupHasPlayers);
  if (!hasPitch && !teams.some(lineupHasSquad)) return null;
  const card = el('div', 'carte compos');
  card.appendChild(lineupHeader(lineups));
  const body = el('div', 'compos-corps' + (hasPitch ? '' : ' sans-terrain'));
  if (hasPitch) {
    const left = el('div', 'compos-terrain');
    left.appendChild(lineupPitch(lineups));
    body.appendChild(left);
  }
  body.appendChild(lineupTextColumn(matchBlock));
  card.appendChild(body);
  return card;
}

/**
 * Renders the list of deadlines: brand badge, text date with relative time, amount.
 * @param {object} deadlinesBlock Deadlines block (wire shape: items with libelle, date, montant).
 * @returns {HTMLElement}
 */
function renderDeadlinesBlock(deadlinesBlock) {
  const card = el('div', 'carte rk-ech');
  const list = el('ul', 'rk-liste rk-jl');
  deadlinesBlock.items.forEach((deadline) => {
    const amountBox = el('span', 'ag-lh');
    amountBox.appendChild(el('b', null, deadline.montant));
    const row = rkListRow({
      picture: 'euro',
      title: deadline.libelle,
      subtitle: deadline.date ? rkShortDate(deadline.date, 'date+rel') : deadline.date_libelle,
      trailing: amountBox,
    });
    rkApplyBrandBadge(row.querySelector('.rk-li-pic'), deadline.libelle);
    list.appendChild(row);
  });
  card.appendChild(list);
  return card;
}

/**
 * Lays the cards of a grid out in the fewest whole rows: columns split as evenly as possible
 * (5 cards: 3 + 2, not 4 + 1), then the last cards widen across whole columns to fill their row.
 * Cards already full-width (grid-column 1/-1) are left out.
 * @param {HTMLElement} grid The card grid.
 * @returns {void}
 */
function packLayoutRows(grid) {
  const cards = Array.prototype.filter.call(
    grid.children,
    (card) => getComputedStyle(card).gridColumnEnd !== '-1'
  );
  const count = cards.length;
  grid.style.gridTemplateColumns = '';
  cards.forEach((card) => {
    card.style.gridColumn = '';
    card.style.removeProperty('--span');
    card.classList.remove('large');
  });
  if (!count) return;
  const maxColumns = Math.max(
    1,
    getComputedStyle(grid)
      .gridTemplateColumns.split(' ')
      .filter((track) => parseFloat(track) > 0).length
  );
  const rowCount = Math.ceil(count / maxColumns);
  const columns = Math.ceil(count / rowCount);
  const rest = count - (rowCount - 1) * columns;
  grid.style.gridTemplateColumns = 'repeat(' + columns + ',minmax(0,1fr))';
  if (rest >= columns) return;
  for (let index = 0; index < rest; index++) {
    const span = Math.floor(columns / rest) + (index < columns % rest ? 1 : 0);
    const card = cards[count - rest + index];
    if (span > 1) {
      card.style.gridColumn = 'span ' + span;
      card.style.setProperty('--span', span);
      card.classList.add('large');
    }
  }
}

/**
 * Keeps a card grid without an orphan row, re-laid out whenever its width changes. The number
 * of available columns comes from the grid's CSS rule.
 * @param {HTMLElement} grid The card grid.
 * @returns {HTMLElement} The same grid.
 */
function packFullRows(grid) {
  let lastWidth = 0;
  const align = () => {
    const width = grid.clientWidth;
    if (!width || width === lastWidth) return;
    lastWidth = width;
    packLayoutRows(grid);
  };
  /* outside the reminder: offsetting changes the grid height */
  if (window.ResizeObserver) {
    new ResizeObserver(() => {
      requestAnimationFrame(align);
    }).observe(grid);
  } else {
    window.addEventListener('resize', align);
    setTimeout(align, 0);
  }
  return grid;
}

/**
 * Builds one magazine card: photo, title, summary, source and date.
 * @param {object} article Article (wire shape: titre, resume, image, lien, source, date).
 * @param {boolean} isFront True for the front page card.
 * @returns {HTMLElement}
 */
function magazineCard(article, isFront) {
  const card = el('a', 'carte' + (isFront ? ' une' : '') + (safeUrl(article.image) ? '' : ' sans'));
  if (safeUrl(article.lien)) {
    card.href = article.lien;
    card.target = '_blank';
    card.rel = 'noopener';
  }
  if (safeUrl(article.image)) {
    const photo = el('div', 'ph');
    photo.style.backgroundImage = 'url("' + article.image.replace(/"/g, '%22') + '")';
    if (!isFront) {
      card.classList.add('mag-fond');
      card.style.setProperty(
        '--mag-fond-img',
        'url(' + JSON.stringify(String(article.image)) + ')'
      );
    }
    card.appendChild(photo);
  }
  const textBox = el('div', 'tx');
  textBox.appendChild(el('b', null, article.titre));
  if (article.resume) textBox.appendChild(el('p', null, article.resume));
  textBox.appendChild(
    el('small', null, [article.source, rkFormatNbsp(article.date)].filter(Boolean).join(' · '))
  );
  card.appendChild(textBox);
  return card;
}

/**
 * Creates a decorative photo container with graceful fallback if the image fails to load.
 * @param {string|undefined} url Safe image URL candidate.
 * @returns {HTMLElement}
 */
function magazineHeroPhoto(url) {
  const frame = el('div', 'ph');
  if (safeUrl(url)) {
    const img = document.createElement('img');
    img.src = url;
    img.alt = '';
    img.decoding = 'async';
    img.onerror = () => {
      img.remove();
    };
    frame.appendChild(img);
  }
  return frame;
}

/**
 * Links an anchor to an external article when its URL is safe.
 * @param {HTMLAnchorElement} card
 * @param {string|undefined} url
 */
function magazineApplyLink(card, url) {
  if (!safeUrl(url)) return;
  card.href = url;
  card.target = '_blank';
  card.rel = 'noopener';
}

/**
 * Builds the featured lead card of the editorial hero block.
 * @param {object} article Article (wire shape: titre, resume, image, lien, source, date).
 * @returns {HTMLElement}
 */
function magazineHeroLead(article) {
  const card = el('a', 'hero-une' + (safeUrl(article.image) ? '' : ' sans'));
  magazineApplyLink(card, article.lien);
  card.appendChild(magazineHeroPhoto(article.image));
  const textBox = el('div', 'tx');
  if (article.source || article.date) {
    const meta = el('div', 'hero-meta');
    if (article.source) meta.appendChild(el('span', 'hero-src', article.source));
    if (article.date) meta.appendChild(el('time', null, rkFormatNbsp(article.date)));
    textBox.appendChild(meta);
  }
  textBox.appendChild(el('b', null, article.titre));
  if (article.resume) textBox.appendChild(el('p', null, article.resume));
  card.appendChild(textBox);
  return card;
}

/**
 * Builds one compact side row for the editorial hero block.
 * @param {object} article Article (wire shape: titre, image, lien, source, date).
 * @returns {HTMLElement}
 */
function magazineHeroSideItem(article) {
  const { image, titre, source, date } = article;
  return rkListRow({
    href: safeUrl(article.lien),
    photo: safeUrl(image) ? magazineHeroPhoto(image) : null,
    title: titre,
    subtitle: [source, rkFormatNbsp(date)].filter(Boolean).join(' · '),
  });
}

/**
 * Renders the editorial hero layout: one large lead story beside stacked compact stories.
 * @param {object} magazineBlock Magazine block (wire shape: items).
 * @returns {HTMLElement}
 */
function renderMagazineHeroBlock(magazineBlock) {
  const items = magazineBlock.items || [];
  const grid = el('div', 'magazine hero' + (items.length <= 1 ? ' solo' : ''));
  if (!items.length) return grid;
  grid.appendChild(magazineHeroLead(items[0]));
  if (items.length > 1) {
    const list = el('ul', 'rk-liste hero-liste');
    items.slice(1).forEach((article) => {
      list.appendChild(magazineHeroSideItem(article));
    });
    grid.appendChild(list);
  }
  return grid;
}

/**
 * Renders the magazine grid: hero split for `format: "hero"`, or cards with the first one as
 * the front page when it has an image.
 * @param {object} magazineBlock Magazine block (wire shape: items, format).
 * @returns {HTMLElement}
 */
function renderMagazineBlock(magazineBlock) {
  if (magazineBlock.format === 'hero') return renderMagazineHeroBlock(magazineBlock);
  const grid = el('div', 'magazine' + (magazineBlock.format === 'ligne' ? ' ligne' : ''));
  magazineBlock.items.forEach((article, index) => {
    grid.appendChild(
      magazineCard(article, index === 0 && article.image && magazineBlock.format !== 'ligne')
    );
  });
  return packFullRows(grid);
}
