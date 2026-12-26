const HOME_PERCENT_SCALE = 100;
function tileMarketLogo(market) {
  const logo = el('span', 'vgc-logo');
  const appendKindIcon = () => {
    logo.appendChild(createIcon(/devise/i.test(market.classe || '') ? 'euro' : 'finances'));
  };
  if (!safeUrl(market.logo)) {
    appendKindIcon();
    return logo;
  }
  const image = el('img');
  image.alt = '';
  image.loading = 'lazy';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  image.src = market.logo;
  image.onerror = () => {
    image.remove();
    appendKindIcon();
  };
  logo.appendChild(image);
  return logo;
}
const SPORT_FLAG_FALLBACK_LETTERS = 3;
const SPORT_RING = { size: 84, centre: 42, radius: 34, stroke: 13, labelY: 43, noSubY: 42 };
const SPORT_RING_SUBLABEL_Y = 56;
const SPORT_RING_CLOSE_GAP = 12;
const SPORT_RING_DEFAULT_COLOR = 'var(--sport-ring-color, var(--rk-bleu))';
const SPORT_ISO_DATE_LENGTH = 10;
function sportFlag(url, name, cls) {
  const isCrest = url && !/\/countries\//.test(url);
  const badge = el('span', 'sp-drap' + (isCrest ? ' ecu' : '') + (cls ? ' ' + cls : ''));
  const showLetters = () => {
    badge.textContent = '';
    badge.classList.add('sans');
    badge.appendChild(
      el(
        'b',
        null,
        String(name || '?')
          .slice(0, SPORT_FLAG_FALLBACK_LETTERS)
          .toUpperCase()
      )
    );
  };
  badge.title = name || '';
  if (!url) {
    showLetters();
    return badge;
  }
  const image = el('img');
  image.alt = '';
  image.loading = 'lazy';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  image.onerror = showLetters;
  image.src = url;
  badge.appendChild(image);
  return badge;
}
function sportRenderRing(options) {
  const { label, sublabel, ariaLabel } = options;
  const { size, centre, labelY, noSubY } = SPORT_RING;
  const hasSublabel = sublabel != null && sublabel !== '';
  const ring = svg('svg', {
    viewBox: '0 0 ' + size + ' ' + size,
    class: (options.className || 'sp-anneau') + ' sp-ring',
    role: 'img',
    'aria-label': ariaLabel || '',
  });
  ring.appendChild(sportRingCircle('fond'));
  sportRingAppendArc(ring, options);
  const figure = svg('text', {
    x: centre,
    y: hasSublabel ? labelY : noSubY,
    'text-anchor': 'middle',
    class: 'v',
  });
  if (options.centred || !hasSublabel) figure.setAttribute('dominant-baseline', 'central');
  figure.textContent = label;
  ring.appendChild(figure);
  if (hasSublabel) {
    const sub = svg('text', {
      x: centre,
      y: SPORT_RING_SUBLABEL_Y,
      'text-anchor': 'middle',
      class: 's',
    });
    sub.textContent = sublabel;
    ring.appendChild(sub);
  }
  return ring;
}
function sportRingCircle(className) {
  const { centre, radius, stroke } = SPORT_RING;
  return svg('circle', {
    cx: centre,
    cy: centre,
    r: radius,
    class: className,
    fill: 'none',
    'stroke-width': stroke,
  });
}
function sportRingAppendArc(ring, options) {
  const { done, total } = options;
  const share = total ? Math.max(options.minShare || 0, Math.min(1, done / total)) : 0;
  if (share <= 0) return;
  const { size, centre, radius } = SPORT_RING;
  const circumference = 2 * Math.PI * radius;
  const closed = circumference * (1 - share) <= SPORT_RING_CLOSE_GAP;
  const glass = ringGlassLayer(ring, size);
  const color = options.color ? 'var(--' + options.color + ')' : SPORT_RING_DEFAULT_COLOR;
  const arcShape = sportRingCircle(closed ? 'arc arc-closed' : 'arc');
  arcShape.setAttribute('stroke', glass.paint(color));
  arcShape.setAttribute('stroke-linecap', closed ? 'butt' : 'round');
  arcShape.setAttribute(
    'stroke-dasharray',
    (circumference * (closed ? 1 : share)).toFixed(1) + ' ' + circumference.toFixed(1)
  );
  arcShape.setAttribute('transform', 'rotate(-90 ' + centre + ' ' + centre + ')');
  glass.layer.appendChild(arcShape);
}
function sportMatchNames(match) {
  return match.domicile + ' – ' + match.exterieur;
}
function sportBleusRecord(last) {
  const wins = last.filter((match) => match.issue === 'Victoire').length;
  const draws = last.filter((match) => match.issue === 'Nul').length;
  const losses = last.length - wins - draws;
  return [
    wins ? wins + (wins > 1 ? ' victoires' : ' victoire') : '',
    draws ? draws + (draws > 1 ? ' nuls' : ' nul') : '',
    losses ? losses + (losses > 1 ? ' défaites' : ' défaite') : '',
  ]
    .filter(Boolean)
    .join(', ');
}
function sportBleusResultRow(match) {
  const subtitleText = rkFormatNbsp(
    [match.competition, match.issue, rkShortDate(match.quand.slice(0, SPORT_ISO_DATE_LENGTH))]
      .filter(Boolean)
      .join(' · ')
  );
  return sportEventRow({
    sides: [
      { name: match.domicile, logo: (match.logos || [])[0] },
      { name: match.exterieur, logo: (match.logos || [])[1] },
    ],
    home: match.domicile,
    away: match.exterieur,
    subtitle: subtitleText,
    right: match.score ? match.score[0] + ' – ' + match.score[1] : '',
  });
}
function sportBleusAppendResults(card, last) {
  const heading = el('div', 'rk-col-t sp-col-t');
  heading.appendChild(el('b', null, 'Derniers matchs'));
  heading.appendChild(el('span', null, sportBleusRecord(last)));
  card.appendChild(heading);
  const list = el('ul', 'rk-liste sp-res');
  last.forEach((match) => {
    list.appendChild(sportBleusResultRow(match));
  });
  card.appendChild(list);
}
function sportSameTeams(first, second) {
  const teams = (match) => [...sportMatchNames(match).split(' – ')].sort().join('|');
  return teams(first) === teams(second);
}
function sportUniqueFixtures(matches) {
  const seen = new Set();
  return matches.filter((match) => {
    const key = [match.quand, match.domicile, match.exterieur].join('|').toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
function sportBleusUpcomingRow(match, next) {
  const isReturn = match !== next && sportSameTeams(match, next);
  return sportEventRow({
    sides: [
      { name: match.domicile, logo: (match.logos || [])[0] },
      { name: match.exterieur, logo: (match.logos || [])[1] },
    ],
    home: match.domicile,
    away: match.exterieur,
    subtitle: rkFormatNbsp(
      [
        match.competition,
        isReturn ? 'Match retour' : '',
        rkShortDate(match.quand.slice(0, SPORT_ISO_DATE_LENGTH)),
      ]
        .filter(Boolean)
        .join(' · ')
    ),
    chips: [match.chaine ? tvRenderChannel(match.chaine) : null],
    right: rkShortDate(match.quand, 'heure'),
  });
}
function renderBleusBlock(bleusBlock) {
  const card = el('div', 'carte sp sp-bleus');
  const upcoming = sportUniqueFixtures(bleusBlock.prochains || []);
  const last = bleusBlock.derniers || [];
  if (upcoming.length) {
    const list = el('ul', 'rk-liste');
    upcoming.forEach((match) => list.appendChild(sportBleusUpcomingRow(match, upcoming[0])));
    card.appendChild(list);
  }
  if (last.length) sportBleusAppendResults(card, last);
  return card;
}
function sportFormatPoints(value) {
  return formatNumber(value || 0, (value || 0) % 1 ? 1 : 0);
}
function sportFightSubtitle(fight) {
  const weightClass = fight.categorie
    ? fight.categorie.charAt(0).toUpperCase() + fight.categorie.slice(1)
    : '';
  return [
    weightClass + (fight.titre ? (weightClass ? ', ' : '') + 'titre en jeu' : ''),
    fight.principal ? 'combat principal' : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
function sportRenderFight(fight) {
  const [first, second] = fight.combattants;
  return sportEventRow({
    sides: fight.combattants.map((fighter) => ({ name: fighter.nom, logo: fighter.drapeau })),
    home: first.nom,
    away: second.nom,
    subtitle: sportFightSubtitle(fight),
    right: rkShortDate(fight.quand, 'heure'),
    className: first.francais || second.francais ? 'vedette' : '',
  });
}
function sportRenderFightsList(fightNight) {
  const listEl = el('ul', 'rk-liste sp-duels');
  fightNight.combats.forEach((fight) => {
    listEl.appendChild(sportRenderFight(fight));
  });
  if (fightNight.autres) {
    const others = fightNight.autres > 1 ? ' autres combats retenus' : ' autre combat retenu';
    listEl.appendChild(rkListRow({ title: 'Et ' + fightNight.autres + others }));
  }
  return listEl;
}
function openFightNightModal(fightNight) {
  rkOpenSheetModal({
    title: fightNight.nom,
    subtitle: 'MMA · ' + fightNight.org,
    fill: (sheet) => {
      rkSheetRows(sheet, [
        {
          label: 'Quand',
          value: rkShortDate(fightNight.quand) + ' · ' + rkShortDate(fightNight.quand, 'rel'),
        },
        { label: 'Où', value: fightNight.lieu },
        { label: 'Chaîne', value: fightNight.chaine || '' },
      ]);
      sheet.appendChild(sportRenderFightsList(fightNight));
    },
  });
}
function sportShortMethod(method) {
  return /^d[ée]cision/i.test(method)
    ? 'Déc.'
    : /^soumission/i.test(method)
      ? 'Soum.'
      : /^KO/.test(method)
        ? 'KO'
        : /nul/i.test(method)
          ? 'Nul'
          : '';
}
function sportFightMethodText(fightResult) {
  let methodText = fightResult.methode
    ? fightResult.methode.charAt(0).toUpperCase() + fightResult.methode.slice(1)
    : '';
  if (methodText && fightResult.reprise && !/^d[ée]cision/i.test(fightResult.methode))
    methodText +=
      ', ' +
      fightResult.reprise +
      'e reprise' +
      (fightResult.temps && fightResult.temps !== '-' ? ', ' + fightResult.temps : '');
  return methodText;
}
function sportFightResult(fightResult) {
  const [firstFighter, secondFighter] = fightResult.combattants;
  const firstName = firstFighter.court || firstFighter.nom;
  const secondName = secondFighter.court || secondFighter.nom;
  const row = sportEventRow({
    sides: [
      { name: firstFighter.nom, logo: firstFighter.drapeau },
      { name: secondFighter.nom, logo: secondFighter.drapeau, faded: !!fightResult.gagnant },
    ],
    home: firstName,
    away: secondName,
    subtitle: rkFormatNbsp(
      [
        fightResult.soiree,
        fightResult.gagnant ? firstName + ' gagne' : 'Match nul',
        sportFightMethodText(fightResult),
        rkShortDate(fightResult.quand.slice(0, SPORT_ISO_DATE_LENGTH)),
      ]
        .filter(Boolean)
        .join(' · ')
    ),
    right: sportShortMethod(fightResult.methode) || '–',
  });
  row.title =
    firstFighter.nom +
    (fightResult.gagnant ? ' bat ' : ' et ') +
    secondFighter.nom +
    (sportFightMethodText(fightResult) ? ' : ' + sportFightMethodText(fightResult) : '');
  return row;
}
function sportRenderLigue1Match(match, league) {
  const upcomingOrLive = match.etat === 'a_venir' || match.etat === 'direct';
  const item = sportEventRow({
    sides: [
      { name: match.domicile, logo: (match.logos || [])[0] },
      { name: match.exterieur, logo: (match.logos || [])[1] },
    ],
    home: match.domicile,
    away: match.exterieur,
    subtitle: [league, match.score && !upcomingOrLive ? 'Terminé' : ''].filter(Boolean).join(' · '),
    chips: [
      match.etat === 'direct' ? rkStatusBadge(match.minute || 'En direct', 'vert') : null,
      upcomingOrLive && match.chaine ? tvRenderChannel(match.chaine) : null,
    ],
    right: match.score
      ? match.score[0] + ' – ' + match.score[1]
      : rkShortDate(match.quand, 'heure'),
    className: match.suivi ? 'vedette suivi' : '',
  });
  item.title =
    match.domicile +
    (match.score ? ' ' + match.score[0] + ' – ' + match.score[1] + ' ' : ' – ') +
    match.exterieur;
  return item;
}
const SPORT_L1_LAST_CHAMPIONS_RANK = 3;
const SPORT_L1_CHAMPIONS_PLAYOFF_RANK = 4;
const SPORT_L1_RELEGATION_PLAYOFF_RANK = 16;
const SPORT_L1_RELEGATION_RANK = 17;
const SPORT_L1_LEGEND = [
  { zone: 'ldc', label: 'Ligue des champions' },
  { zone: 'bar', label: 'Barrage' },
  { zone: 'rel', label: 'Relégation' },
];
function sportL1ZoneLabel(rank) {
  if (rank <= SPORT_L1_LAST_CHAMPIONS_RANK) return 'Ligue des champions';
  if (rank === SPORT_L1_CHAMPIONS_PLAYOFF_RANK) return 'Barrage de la Ligue des champions';
  if (rank === SPORT_L1_RELEGATION_PLAYOFF_RANK) return 'Barrage de relégation';
  if (rank >= SPORT_L1_RELEGATION_RANK) return 'Relégation';
  return '';
}
function sportL1ZoneKey(rank) {
  if (rank <= SPORT_L1_LAST_CHAMPIONS_RANK) return 'ldc';
  if (rank === SPORT_L1_CHAMPIONS_PLAYOFF_RANK) return 'bar';
  if (rank >= SPORT_L1_RELEGATION_PLAYOFF_RANK) return 'rel';
  return '';
}
function sportL1Signed(value) {
  return (value > 0 ? '+' : '') + value;
}
function sportL1HeaderRow(filled) {
  const row = el('li', 'entete');
  [
    el('span', 'sp-cl-r', '#'),
    el('span'),
    el('span', 'sp-cl-n', 'Club'),
    el('span', 'sp-cl-s', 'J'),
    el('span', 'sp-cl-s sp-cl-wdl', filled ? 'V' : ''),
    el('span', 'sp-cl-s sp-cl-wdl', filled ? 'N' : ''),
    el('span', 'sp-cl-s sp-cl-wdl', filled ? 'D' : ''),
    el('span', 'sp-cl-s sp-cl-bt', 'Buts'),
    el('span', 'sp-cl-s', '+/-'),
    el('span', 'sp-cl-s sp-cl-fo', 'Forme'),
    el('span', 'sp-cl-s', 'Pts'),
  ].forEach((cell) => {
    row.appendChild(cell);
  });
  row.setAttribute('aria-hidden', 'true');
  return row;
}
function sportL1RowTitle(standingLine, goals) {
  return (
    standingLine.rang +
    '. ' +
    standingLine.nom +
    ' : ' +
    standingLine.points +
    ' pts en ' +
    standingLine.joues +
    ' matchs' +
    (standingLine.v != null
      ? ' (' + standingLine.v + ' V, ' + standingLine.n + ' N, ' + standingLine.d + ' D)'
      : '') +
    (goals ? ', buts ' + standingLine.bp + ' pour ' + standingLine.bc + ' contre' : '') +
    ', différence ' +
    sportL1Signed(standingLine.diff) +
    (standingLine.forme && standingLine.forme.length
      ? ' · forme ' + standingLine.forme.join(' ')
      : '') +
    (sportL1ZoneLabel(standingLine.rang) ? ' · ' + sportL1ZoneLabel(standingLine.rang) : '')
  );
}
function sportL1Row(standingLine, previous) {
  const row = el(
    'li',
    (standingLine.suivi ? 'suivi' : '') +
      (previous && standingLine.rang > previous.rang + 1 ? ' saut' : '') +
      (standingLine.rang >= SPORT_L1_RELEGATION_RANK ? ' bas' : '')
  );
  const form = el('span', 'sp-forme');
  const zone = sportL1ZoneKey(standingLine.rang);
  const rank = el('span', 'sp-cl-r', String(standingLine.rang));
  if (zone) rank.dataset.z = zone;
  const goals = standingLine.bp != null ? standingLine.bp + ':' + standingLine.bc : '';
  (standingLine.forme || []).forEach((result) => {
    const dot = el('i');
    dot.dataset.r = result;
    form.appendChild(dot);
  });
  form.className = 'sp-forme sp-cl-fo';
  [
    rank,
    sportFlag(standingLine.logo, standingLine.nom, 'sp-club'),
    el('span', 'sp-cl-n', standingLine.nom),
    el('span', 'sp-cl-s', String(standingLine.joues)),
    el('span', 'sp-cl-s sp-cl-wdl', standingLine.v != null ? String(standingLine.v) : ''),
    el('span', 'sp-cl-s sp-cl-wdl', standingLine.n != null ? String(standingLine.n) : ''),
    el('span', 'sp-cl-s sp-cl-wdl', standingLine.d != null ? String(standingLine.d) : ''),
    el('span', 'sp-cl-s sp-cl-bt', goals),
    el('span', 'sp-cl-s sp-cl-d', sportL1Signed(standingLine.diff)),
    form,
    el('b', null, String(standingLine.points)),
  ].forEach((cell) => {
    row.appendChild(cell);
  });
  row.title = sportL1RowTitle(standingLine, goals);
  return row;
}
function sportRenderLigue1Table(standings) {
  const table = el('ol', 'sp-cl sp-cl-l1');
  const lines = standings.lignes || [];
  const filled = lines.some((standingLine) => standingLine.v != null);
  table.appendChild(sportL1HeaderRow(filled));
  lines.forEach((standingLine, index) => {
    table.appendChild(sportL1Row(standingLine, index ? lines[index - 1] : undefined));
  });
  const legend = el('p', 'sp-cl-leg');
  SPORT_L1_LEGEND.forEach(({ zone, label }) => {
    const entry = el('span');
    entry.appendChild(el('i'));
    entry.firstChild.dataset.z = zone;
    entry.appendChild(document.createTextNode(label));
    legend.appendChild(entry);
  });
  const wrap = el('div');
  wrap.appendChild(table);
  wrap.appendChild(legend);
  return wrap;
}
function sportRenderLigue1Standings(ligue1Block) {
  const card = el('div', 'carte sp sp-l1');
  const standings = ligue1Block.classement || { lignes: [] };
  const heading = el('div', 'rk-col-t sp-col-t');
  heading.appendChild(el('b', null, ligue1Block.ligue || 'Ligue 1'));
  heading.appendChild(
    el(
      'span',
      null,
      'après ' +
        standings.apres +
        ' match' +
        (standings.apres > 1 ? 's' : '') +
        ' · journée ' +
        ligue1Block.journee
    )
  );
  card.appendChild(heading);
  card.appendChild(sportRenderLigue1Table(standings));
  return card;
}
function sportL1MatchdayHeader(ligue1Block) {
  const { journee: matchday, journees: total, joues: played } = ligue1Block;
  const matches = ligue1Block.matchs || [];
  const live = matches.filter((match) => match.etat === 'direct').length;
  const heading = el('div', 'rk-col-t sp-col-t sp-l1-day');
  heading.append(
    el('b', null, 'Journée ' + matchday + (total ? ' sur ' + total : '')),
    el(
      'span',
      null,
      played +
        (played > 1 ? ' matchs joués' : ' match joué') +
        ' sur ' +
        matches.length +
        (live ? ' · ' + live + ' en direct' : '')
    )
  );
  return heading;
}
function renderLigue1Block(ligue1Block) {
  if (ligue1Block.vue === 'classement') return sportRenderLigue1Standings(ligue1Block);
  const card = el('div', 'carte sp sp-l1');
  const matches = ligue1Block.matchs || [];
  const days = [];
  const byDay = {};
  card.appendChild(sportL1MatchdayHeader(ligue1Block));
  matches.forEach((match) => {
    const day = match.quand.slice(0, SPORT_ISO_DATE_LENGTH);
    if (!byDay[day]) {
      byDay[day] = [];
      days.push(day);
    }
    byDay[day].push(match);
  });
  days.forEach((day) => {
    const heading = el('div', 'rk-col-t sp-col-t');
    const relative = rkShortDate(day, 'rel');
    heading.appendChild(el('b', null, rkShortDate(day)));
    if (/^(aujourd|demain|hier)/.test(relative)) heading.appendChild(el('span', null, relative));
    card.appendChild(heading);
    const list = el('ul', 'rk-liste sp-duels');
    byDay[day].forEach((match) => {
      list.appendChild(sportRenderLigue1Match(match, ligue1Block.titre));
    });
    card.appendChild(list);
  });
  return card;
}
BLOCK_RENDERERS.bleus = renderBleusBlock;
BLOCK_RENDERERS.ligue1 = renderLigue1Block;
const AGENDA_WEEK_DAYS = 7;
const AGENDA_DAY_MS = 864e5;
const AGENDA_NOON_ISO_SUFFIX = 'T12:00:00';
const AGENDA_UPCOMING_LIMIT = 8;
const AGENDA_RAIN_CHART = {
  viewBox: '0 0 120 30',
  step: 10,
  barInset: 1.5,
  barWidth: 7,
  barRadius: 1.5,
  baseline: 22,
  maxBarHeight: 20,
  minBarHeight: 2,
  labelY: 29.5,
  labelEvery: 3,
  heavyRainPercent: 50,
  lightRainPercent: 25,
};
function agendaFindBlock(brief) {
  let block = null;
  brief.themes.forEach((theme) => {
    (theme.blocs || []).forEach((themeBlock) => {
      if (themeBlock.type === 'agenda') block = themeBlock;
    });
  });
  return block;
}
function agendaRainBar(hour, x) {
  const cfg = AGENDA_RAIN_CHART;
  const barHeight = Math.max(cfg.minBarHeight, (hour.p / HOME_PERCENT_SCALE) * cfg.maxBarHeight);
  const bar = svg('rect', {
    x: x + cfg.barInset,
    y: cfg.baseline - barHeight,
    width: cfg.barWidth,
    height: barHeight,
    rx: cfg.barRadius,
    fill:
      hour.p >= cfg.heavyRainPercent
        ? 'var(--serie-3)'
        : hour.p >= cfg.lightRainPercent
          ? 'color-mix(in srgb,var(--serie-3) 45%,var(--trait))'
          : 'var(--trait)',
  });
  const tooltip = document.createElementNS('http://www.w3.org/2000/svg', 'title');
  const chance = Number.isFinite(hour.p) ? ', pluie ' + hour.p + ' %' : '';
  tooltip.textContent = hour.h + ' h : ' + hour.t + '°' + chance;
  bar.appendChild(tooltip);
  return bar;
}
function agendaRainChart(hours) {
  const cfg = AGENDA_RAIN_CHART;
  const chart = svg('svg', {
    viewBox: cfg.viewBox,
    class: 'mh',
    role: 'img',
    'aria-label': 'Probabilité de pluie heure par heure',
  });
  hours.forEach((hour, index) => {
    const x = index * cfg.step;
    chart.appendChild(agendaRainBar(hour, x));
    if (index % cfg.labelEvery === 0) {
      const label = svg('text', {
        x: x + cfg.step / 2,
        y: cfg.labelY,
        'font-size': '6',
        'text-anchor': 'middle',
      });
      label.textContent = hour.h + ' h';
      chart.appendChild(label);
    }
  });
  return chart;
}
function agendaWeatherBand(weather) {
  const { aujourdhui: today, demain: tomorrow } = weather;
  const band = el('div', 'meteo-bande');
  const temperatures = el('div', 'mg');
  temperatures.appendChild(el('b', null, today.tmax + '°'));
  temperatures.appendChild(el('small', null, today.tmin + '° au plus bas'));
  band.appendChild(temperatures);
  const text = el('div', 'mt');
  text.appendChild(el('b', null, weather.ville + ' · ' + today.libelle + (today.moment || '')));
  text.appendChild(
    el(
      'span',
      null,
      [
        Number.isFinite(today.pluie_pct) && 'pluie ' + today.pluie_pct + ' %',
        today.lever && 'soleil ' + today.lever + ' à ' + today.coucher,
        tomorrow && `demain ${tomorrow.tmin}° à ${tomorrow.tmax}°, ${tomorrow.libelle}`,
      ]
        .filter(Boolean)
        .join(' · ')
    )
  );
  band.appendChild(text);
  band.appendChild(agendaRainChart(today.heures || []));
  return band;
}
function agendaWeekStrip(brief, block) {
  const byDate = {};
  ((block && block.jours) || []).forEach((agendaDay) => {
    if (agendaDay.date) byDate[agendaDay.date] = agendaDay;
  });
  const week = el('div', 'semaine');
  const start = new Date(brief.date + AGENDA_NOON_ISO_SUFFIX);
  const following = [];
  for (let offset = 0; offset < AGENDA_WEEK_DAYS; offset++) {
    const date = new Date(start.getTime() + offset * AGENDA_DAY_MS);
    const day = byDate[rkIsoDay(date)];
    const cell = el('div', 'jour' + (offset === 0 ? ' auj' : ''));
    cell.appendChild(el('small', null, RK_DAYS_SHORT[date.getDay()]));
    cell.appendChild(el('b', null, String(date.getDate())));
    const dots = el('div', 'pastilles');
    ((day && day.evenements) || []).forEach((agendaEvent) => {
      dots.appendChild(el('i', agendaEvent.sport ? 'sport' : null));
      following.push({
        when:
          (offset === 0 ? 'Auj.' : RK_DAYS_SHORT[date.getDay()] + ' ' + date.getDate()) +
          (agendaEvent.heure ? ' ' + agendaEvent.heure : ''),
        event: agendaEvent,
      });
    });
    cell.appendChild(dots);
    cell.title = day
      ? day.evenements
          .map((agendaEvent) => (agendaEvent.heure || 'Journée') + ' ' + agendaEvent.titre)
          .join('\n')
      : '';
    week.appendChild(cell);
  }
  return { week, following };
}
function agendaUpcomingList(block, following) {
  const list = el('div', 'prochains');
  if (!block || !block.jours || !block.jours.length) {
    list.appendChild(el('div', 'vg-texte', (block && block.vide) || 'Agenda non collecté.'));
  } else if (!following.length) {
    list.appendChild(el('div', 'vg-texte', 'Rien de prévu sur 7 jours.'));
  }
  following.slice(0, AGENDA_UPCOMING_LIMIT).forEach((entry) => {
    const row = el('div', 'evt');
    row.appendChild(el('time', null, entry.when));
    const text = el('div');
    text.appendChild(document.createTextNode(entry.event.titre));
    if (entry.event.lieu) text.appendChild(el('small', null, entry.event.lieu));
    row.appendChild(text);
    list.appendChild(row);
  });
  return list;
}
function renderAgendaPanel(brief) {
  const block = agendaFindBlock(brief);
  const panel = el('section', 'carte panneau');
  const header = el('header');
  const title = el('h3');
  title.appendChild(createIcon('agenda'));
  title.appendChild(document.createTextNode('Agenda'));
  header.appendChild(title);
  const refresh = createRefreshButton();
  if (refresh) header.appendChild(refresh);
  panel.appendChild(header);
  const weather = brief.meteo_du_lieu;
  if (weather && weather.aujourdhui && !PUBLIE) panel.appendChild(agendaWeatherBand(weather));
  const { week, following } = agendaWeekStrip(brief, block);
  panel.appendChild(week);
  panel.appendChild(agendaUpcomingList(block, following));
  if (following.some((entry) => entry.event.sport)) {
    const legend = el('div', 'vg-meta', 'Rond : rendez-vous · carré : sport');
    legend.style.cssText = 'padding:0 14px 8px;margin:0';
    panel.appendChild(legend);
  }
  return panel;
}
