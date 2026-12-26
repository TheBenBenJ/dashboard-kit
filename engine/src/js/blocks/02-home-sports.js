/*
 * Sport blocks and the Agenda panel of the Home screen: Bleus, Formula 1, MMA and Ligue 1. Exports
 * renderAgendaPanel, sportRenderRing, tileMarketLogo (01k-investments) and the sport renderers
 * (registered in BLOCK_RENDERERS); depends on core/ and the other block files.
 */
/** A ratio times this is a percentage (basket change, standings bar, rain). */
const HOME_PERCENT_SCALE = 100;

/**
 * Builds the logo cell of a price row: the asset logo, or the picto of its kind when it has none
 * or the image fails (an index or a currency has no logo, never a letter in a square).
 * @param {object} market Price item (wire shape).
 * @returns {HTMLElement}
 */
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

/*
 * Sport blocks (Bleus, MMA, Ligue 1): one row per event; ESPN flags, text dates (« Dates » charter), no
 * calendar sheet. Data: bloc_bleus, bloc_f1, bloc_mma, bloc_ligue1 from build/
 * (sport-agenda.json: ESPN and Jolpica).
 */
const SPORT_FLAG_FALLBACK_LETTERS = 3;
/* the Budget ring's proportions (rkRenderDonut: a 20-unit band on a 46 radius), at 84 px */
const SPORT_RING = { size: 84, centre: 42, radius: 34, stroke: 13, labelY: 43, noSubY: 42 };
const SPORT_RING_SUBLABEL_Y = 56;
/* under this gap the arc is drawn as a full turn, its round ends would overlap */
const SPORT_RING_CLOSE_GAP = 12;
/* A dedicated variable avoids inheriting the neutral outline colour used elsewhere. */
const SPORT_RING_DEFAULT_COLOR = 'var(--sport-ring-color, var(--rk-bleu))';
const SPORT_ISO_DATE_LENGTH = 10; /* characters of `YYYY-MM-DD` at the start of a date-time */

/**
 * Builds a flag or shield badge; without an image, the first letters of the name, never an empty
 * square.
 * @param {string|undefined} url Image URL.
 * @param {string} name Country or club name (tooltip and fallback letters).
 * @param {string} [cls] Extra class.
 * @returns {HTMLElement}
 */
function sportFlag(url, name, cls) {
  /* a club's crest has no outline, only a country's flag keeps its frame */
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

/**
 * Draws the app's progress ring in the look of the Budget ring (`rkRenderDonut`): a thick band, the
 * arc lit and glowing in its colour (`ringGlassLayer`), the figure large, no grey disc inside. Used
 * by the cardio, pacing and treatment headers.
 * @param {SportRingOptions} options The progress, the texts and the look of the ring.
 * @returns {SVGElement}
 */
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

/**
 * A circle on the ring's band: the track, or the arc before its dashes.
 * @param {string} className `fond` (track) or `arc`.
 * @returns {SVGElement}
 */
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

/**
 * Draws the lit arc of the progress in the glass layer of the ring; nothing when there is none.
 * A share close to a full turn closes the ring, square, rather than letting two round ends meet.
 * @param {SVGElement} ring The ring's svg.
 * @param {SportRingOptions} options The progress and the colour.
 */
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

/**
 * Names the two sides of a match.
 * @param {object} match Match (wire shape).
 * @returns {string}
 */
function sportMatchNames(match) {
  return match.domicile + ' – ' + match.exterieur;
}

/**
 * Summarises the last matches as « 2 victoires, 1 nul ».
 * @param {object[]} last Last matches (wire shape).
 * @returns {string}
 */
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

/**
 * Builds one finished-match row in the layout of the sport events: both flags, « A vs B », the
 * outcome, date, competition and venue under it, the score alone at the right edge.
 * @param {object} match Finished match (wire shape).
 * @returns {HTMLElement}
 */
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

/**
 * Builds the « Derniers matchs » heading and its rows.
 * @param {HTMLElement} card Card to fill.
 * @param {object[]} last Last matches (wire shape).
 * @returns {void}
 */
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

/**
 * Whether two matches oppose the same two teams (the two legs of a tie).
 * @param {object} first Match (wire shape).
 * @param {object} second Match (wire shape).
 * @returns {boolean}
 */
function sportSameTeams(first, second) {
  const teams = (match) => [...sportMatchNames(match).split(' – ')].sort().join('|');
  return teams(first) === teams(second);
}

/** Removes repeated fixtures while keeping the return leg on a different date. */
function sportUniqueFixtures(matches) {
  const seen = new Set();
  return matches.filter((match) => {
    const key = [match.quand, match.domicile, match.exterieur].join('|').toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/**
 * One match to come of the Bleus: both flags, the competition and the date, the channel.
 * @param {object} match Match to come (wire shape).
 * @param {object} next The next match, to name its return leg.
 * @returns {HTMLElement}
 */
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

/**
 * Renders « Les Bleus »: the matches to come, then the last results, one row each.
 * @param {object} bleusBlock Bleus block (wire shape: prochains, derniers, titre, note).
 * @returns {HTMLElement}
 */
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
/**
 * Formats championship points, with a decimal only when the figure has one.
 * @param {number|undefined} value
 * @returns {string}
 */
function sportFormatPoints(value) {
  return formatNumber(value || 0, (value || 0) % 1 ? 1 : 0);
}

/*
 * MMA: the rows of the bouts and of the results; the cards are in 02b2-sport-cards.js. Data:
 * bloc_mma from build/ (sport-agenda.json: ESPN).
 */
/**
 * Describes a bout: weight class, title on the line, main event.
 * @param {object} fight Bout (wire shape).
 * @returns {string}
 */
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
/**
 * Renders a bout row in the layout of the TV programme: the two fighters' flags as the picture,
 * « A vs B », Paris time alone at the right edge; a bout with a French fighter carries the dot.
 * @param {object} fight Bout (wire shape: combattants, quand).
 * @returns {HTMLElement}
 */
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
/* the two fighters with their flag, no pictogram square: one fight, two countries */
/**
 * Renders the selected bouts of an event night, with a count of the others.
 * @param {object} fightNight Night (wire shape: combats, autres).
 * @returns {HTMLElement}
 */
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
/**
 * Opens a night's fights in a sheet.
 * @param {object} fightNight Night (wire shape: nom, org, quand, lieu, chaine, combats).
 * @returns {void}
 */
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
/**
 * Shortens how a bout ended to fit between the two flags (« Déc. », « Soum. », « KO »).
 * @param {string} method How the bout ended (wire value, French).
 * @returns {string} The short form, empty when the method is not a known one.
 */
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

/**
 * Writes how a bout ended, with its round and time unless it went to a decision.
 * @param {object} fightResult Result (wire shape: methode, reprise, temps).
 * @returns {string} Empty when the method is unknown.
 */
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

/**
 * Renders a result row in the layout of the sport events: both flags, the winner first and the
 * loser's flag faded, « A vs B », the outcome, method, night, weight class and date under it, the
 * short method (« KO », « Déc. ») alone at the right edge where an upcoming bout has its time.
 * tests/test_wire_keys.py checks that the wire key `soiree` is read through this parameter name:
 * rename both together.
 * @param {object} fightResult Result (wire shape: combattants, gagnant, methode, reprise, temps,
 *   soiree, quand).
 * @returns {HTMLElement}
 */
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
/*
 * Ligue 1: the matchday, its matches day by day (score or live minute, upcoming kickoff time and TV
 * channel, followed club in bold with a dot), then the standings: top five, followed club, playoff
 * and relegation, a points bar and five-dot form. Data: bloc_ligue1 from build/.
 */
/**
 * Renders one Ligue 1 match row in the layout of the TV programme: the two crests as the picture,
 * « A vs B », the channel and the live minute as chips, the kickoff time or the score alone at the
 * right edge; the followed club's match carries the dot.
 * @param {object} match Match (wire shape).
 * @param {string} league - « Ligue 1 », or the league of the followed club
 * @returns {HTMLElement}
 */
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

/**
 * Names the qualification or relegation zone of a rank, for the row tooltip.
 * @param {number} rank League rank.
 * @returns {string} Empty outside the zones.
 */
function sportL1ZoneLabel(rank) {
  if (rank <= SPORT_L1_LAST_CHAMPIONS_RANK) return 'Ligue des champions';
  if (rank === SPORT_L1_CHAMPIONS_PLAYOFF_RANK) return 'Barrage de la Ligue des champions';
  if (rank === SPORT_L1_RELEGATION_PLAYOFF_RANK) return 'Barrage de relégation';
  if (rank >= SPORT_L1_RELEGATION_RANK) return 'Relégation';
  return '';
}

/**
 * Gives the legend key (dataset value) of a rank's zone.
 * @param {number} rank League rank.
 * @returns {string} Empty outside the zones.
 */
function sportL1ZoneKey(rank) {
  if (rank <= SPORT_L1_LAST_CHAMPIONS_RANK) return 'ldc';
  if (rank === SPORT_L1_CHAMPIONS_PLAYOFF_RANK) return 'bar';
  if (rank >= SPORT_L1_RELEGATION_PLAYOFF_RANK) return 'rel';
  return '';
}

/**
 * Formats a goal difference with an explicit plus sign.
 * @param {number} value
 * @returns {string}
 */
function sportL1Signed(value) {
  return (value > 0 ? '+' : '') + value;
}

/**
 * Builds the hidden header row of the standings table.
 * @param {boolean} filled True when the W/D/L columns are filled.
 * @returns {HTMLElement}
 */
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

/**
 * Writes the tooltip of a standings row: record, goals, goal difference, form and zone.
 * @param {object} standingLine Standings line (wire shape).
 * @param {string} goals Goals as « for:against », empty when unknown.
 * @returns {string}
 */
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

/**
 * Builds one standings row: rank (zone-coloured), shield, club, record, goals, form dots, points.
 * @param {object} standingLine Standings line (wire shape).
 * @param {object|undefined} previous Line above, to mark a rank jump.
 * @returns {HTMLElement}
 */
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

/**
 * Renders the full standings: points, W/D/L, goals, goal difference, form and rank zones.
 * @param {object} standings Standings (wire shape: lignes).
 * @returns {HTMLElement}
 */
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

/**
 * Renders the standings view of the Ligue 1 block.
 * @param {object} ligue1Block Ligue 1 block (wire shape).
 * @returns {HTMLElement}
 */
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

/**
 * Builds the line above the matches: the matchday, then how many are played and live.
 * @param {object} ligue1Block Ligue 1 block (wire shape).
 * @returns {HTMLElement}
 */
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

/**
 * Renders Ligue 1: the matchday (header and matches day by day) or the standings view.
 * @param {object} ligue1Block Ligue 1 block (wire shape).
 * @returns {HTMLElement}
 */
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

/**
 * Picks the Agenda block of the brief, the last one when several themes carry one.
 * @param {object} brief Current day brief.
 * @returns {object|null}
 */
function agendaFindBlock(brief) {
  let block = null;
  brief.themes.forEach((theme) => {
    (theme.blocs || []).forEach((themeBlock) => {
      if (themeBlock.type === 'agenda') block = themeBlock;
    });
  });
  return block;
}

/**
 * Draws one hour of the rain chart: a bar tinted by the chance of rain, with its tooltip.
 * @param {{h: number, t: number, p: number}} hour Hour (wire shape).
 * @param {number} x Left edge of the hour's slot.
 * @returns {SVGElement}
 */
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

/**
 * Draws the hour-by-hour chance of rain of the day as small bars with a label every third hour.
 * @param {object[]} hours Hours (wire shape: h, t, p).
 * @returns {SVGElement}
 */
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

/**
 * Builds the weather strip: today's highs and lows, rain and sun, tomorrow, rain bars.
 * @param {object} weather Weather (wire shape: ville, aujourdhui, demain).
 * @returns {HTMLElement}
 */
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

/**
 * Builds the 7-day strip (dots for appointments and sport) and lists the events it holds.
 * @param {object} brief Current day brief.
 * @param {object|null} block Agenda block (wire shape: jours).
 * @returns {{week: HTMLElement, following: {when: string, event: object}[]}}
 */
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

/**
 * Builds the list of the next events, or the reason there are none.
 * @param {object|null} block Agenda block (wire shape: jours, vide).
 * @param {{when: string, event: object}[]} following Events of the week.
 * @returns {HTMLElement}
 */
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

/**
 * Renders the Home Agenda panel: weather strip, 7-day dots, next events.
 * @param {object} brief Current day brief.
 * @returns {HTMLElement}
 */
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
