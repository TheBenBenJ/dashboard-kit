// TV schedule and betting links: match TV programmes with the bets, draw the channel badges.
// Exports renderTvBlock, renderKpisBlock, navigateToItem, indexBets, indexTvMatches, tvExtractTeams.
// Depends on el, createIcon, rkListRow, rkShortDate, rkRenderCrest (04-ranketta.js) and on
// window.BRIEF_COURANT set by 03-nav.js.

/** Length of the team-name prefix kept to compare two teams (e.g. "Paris SG" -> "par"). */
const NAME_KEY_LENGTH = 3;
/** Highlight time of a jumped-to item, in ms (matches the CSS transition of the target). */
const HIGHLIGHT_MS = 1800;
/** Start of the evening, as an "HH:MM" string: a programme from then on is "tonight". */
const EVENING_START = '18:00';
/** Order of the sports in the TV guide; a sport left out comes after them, by name. */
const TV_SPORT_ORDER = [
  'Football',
  'Formule 1',
  'Moto GP',
  'MMA',
  'Boxe',
  'Rugby',
  'Tennis',
  'Basket-ball',
  'Football américain',
  'Hockey sur glace',
  'Baseball',
];
/** Where this device keeps the sports folded or unfolded by hand in the TV guide, as JSON. */
const TV_FOLD_KEY = 'rk:tv-sports';
/** The only sport of the TV guide that is open until the reader chooses. */
const TV_OPEN_SPORT = 'Football';
/** Hash multiplier of the channel tint (a small polynomial hash of the name). */
const TINT_HASH_MULTIPLIER = 31;
/** Hue circle, in degrees. */
const HUE_DEGREES = 360;
/** Saturation and lightness of a channel tint, as an hsl() tail. */
const TINT_SATURATION_LIGHTNESS = ' 55% 46%';
/** Number of words of a channel name kept in its badge. */
const BADGE_MAX_WORDS = 3;
/** Club and articles dropped from a team name before it is matched (no case rule). */
const MATCH_STOP_WORD =
  /^(fc|as|sc|cf|ac|sv|rc|us|ca|club|stade|olympique|athletic|de|du|des|la|le|les|et|the|of)$/;
/** Club and articles dropped from a channel name, case-insensitive. */
const BADGE_STOP_WORD = /^(fc|as|sc|cf|ac|sv|rc|us|club|de|du|des|la|le|les|et)$/i;

/**
 * Comparable key of a team name: accents, case and the usual club words removed, each word cut to
 * NAME_KEY_LENGTH letters, so that "Paris SG" and "PSG" can be matched across sources.
 * @param {string} [name]
 * @returns {string}
 */
function tvMatchKey(name) {
  const normalizedName = (name || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/paris[\s-]*(sg|saint[\s-]*germain)|\bpsg\b/, 'psg')
    .replace(/[^a-z0-9 ]/g, ' ');
  const words = normalizedName.split(/\s+/).filter((word) => word && !MATCH_STOP_WORD.test(word));
  return words.map((word) => word.slice(0, NAME_KEY_LENGTH)).join(' ');
}
/**
 * True when two matches (each the home and away team names) are the same game, whatever the
 * order of the teams: the first word of each team key must match.
 * @param {MatchTeams} teamsA
 * @param {MatchTeams} teamsB
 * @returns {boolean}
 */
function tvIsSameMatch(teamsA, teamsB) {
  if (!teamsA || !teamsB) return false;
  const keysA = { home: tvMatchKey(teamsA.home), away: tvMatchKey(teamsA.away) };
  const keysB = { home: tvMatchKey(teamsB.home), away: tvMatchKey(teamsB.away) };
  const sameWord = (first, second) => {
    const [firstWord] = first.split(' ');
    const [secondWord] = second.split(' ');
    return first === second || (firstWord === secondWord && firstWord.length >= NAME_KEY_LENGTH);
  };
  return (
    (sameWord(keysA.home, keysB.home) && sameWord(keysA.away, keysB.away)) ||
    (sameWord(keysA.home, keysB.away) && sameWord(keysA.away, keysB.home))
  );
}
/**
 * True for the block of the evening bets.
 * @param {object} block a wire block
 * @returns {boolean}
 */
function isBetsBlock(block) {
  return block.type === 'liens' && block.titre === 'Paris du soir';
}
/**
 * Lists the evening bets of the brief as `{ teamPair, item, id }` (teams, the link, its anchor
 * id), ids assigned on the links so a TV row can jump to its bet; memoised on the brief.
 * @param {object} brief the whole brief
 * @returns {Array<{ teamPair: MatchTeams, item: object, id: string }>} the bets with teams
 */
function indexBets(brief) {
  if (brief._betIndex) return brief._betIndex;
  const out = [];
  (brief.themes || []).forEach((theme) => {
    (theme.blocs || []).forEach((block) => {
      if (isBetsBlock(block))
        block.items.forEach((item, i) => {
          const title = (item.titre || '').split(/\s*:\s*/)[0];
          const teams = tvExtractTeams(title);
          item._id = 'pari-' + i;
          if (teams) out.push({ teamPair: teams, item: item, id: item._id });
        });
    });
  });
  brief._betIndex = out;
  return out;
}

/**
 * Whether a block is the TV guide of every sport: the football one repeats its rows, which must
 * not take the same ids.
 * @param {object} block the block (wire keys `type`, `sport`)
 * @returns {boolean} true for the whole guide
 */
function isFullTvGuide(block) {
  return block.type === 'tv' && !block.sport;
}

/**
 * Lists the TV programmes that are matches as `{ teamPair, item, programmeDay, id }`, ids
 * assigned on the rows so a bet can jump to its programme; memoised on the brief.
 * @param {object} brief the whole brief
 * @returns {Array<{ teamPair: MatchTeams, item: object, programmeDay: object, id: string }>}
 *   the programmes with teams
 */
function indexTvMatches(brief) {
  if (brief._tvMatchIndex) return brief._tvMatchIndex;
  const out = [];
  (brief.themes || []).forEach((theme) => {
    (theme.blocs || []).forEach((block) => {
      if (isFullTvGuide(block))
        (block.jours || []).forEach((day, dayPos) => {
          day.items.forEach((item, i) => {
            const teams = tvExtractTeams(item.titre);
            item._id = 'tv-' + dayPos + '-' + i;
            if (teams) out.push({ teamPair: teams, item: item, programmeDay: day, id: item._id });
          });
        });
    });
  });
  brief._tvMatchIndex = out;
  return out;
}

/**
 * Opens the section of a bet or a programme (both are in Sport, in two parts),
 * scrolls to its row and highlights it for a moment, so that they point at each other.
 * @param {string} id the row's id, given by indexBets or indexTvMatches
 * @param {(block: object) => boolean} isSource recognises the block that holds the row
 */
function navigateToItem(id, isSource) {
  const { themes } = window.BRIEF_COURANT;
  const position = themes.findIndex((theme) => (theme.blocs || []).some(isSource));
  if (position < 0) return;
  rkScrollToSection(position, themes[position].blocs.find(isSource).partie);
  const target = document.getElementById(id);
  if (!target) return;
  ['.tv-jour.replie', '.tv-bloc.replie'].forEach((selector) => {
    const folded = target.closest(selector);
    if (folded) tvSetFolded(folded, false);
  });
  target.scrollIntoView({ block: 'center', behavior: 'smooth' });
  target.classList.add('cible');
  setTimeout(() => {
    target.classList.remove('cible');
  }, HIGHLIGHT_MS);
}

/**
 * Reads the two teams out of a match title (« Lens - PSG »).
 * @param {string} matchTitle the programme or bet title (wire key)
 * @returns {MatchTeams|null} the teams, or null when it is not a two-team match
 */
function tvExtractTeams(matchTitle) {
  const parts = matchTitle.match(/^(.{2,40}?)\s+[\/\-–]\s+(.{2,40})$/);
  if (!parts || /multiplex/i.test(matchTitle)) return null;
  return { home: parts[1].trim(), away: parts[2].trim() };
}

/**
 * The short badge text of a team or channel: initials of its first words.
 * @param {string} name the team or channel name
 * @returns {string} e.g. "PSG", "OM"
 */
function tvChannelBadge(name) {
  if (/paris-?sg|psg/i.test(name)) return 'PSG';
  let words = name
    .replace(/[()]/g, '')
    .split(/\s+/)
    .filter((word) => !BADGE_STOP_WORD.test(word));
  if (!words.length) words = name.split(/\s+/);
  if (words.length >= 2)
    return words
      .slice(0, BADGE_MAX_WORDS)
      .map((word) => word.charAt(0))
      .join('')
      .toUpperCase();
  return words[0].slice(0, BADGE_MAX_WORDS).toUpperCase();
}

/**
 * A stable colour for a name, from a small hash, so each team keeps its badge colour.
 * @param {string} name the team or channel name
 * @returns {string} an hsl() colour
 */
function tvChannelTint(name) {
  let hash = 0;
  for (let k = 0; k < name.length; k++)
    hash = (hash * TINT_HASH_MULTIPLIER + name.charCodeAt(k)) >>> 0;
  return 'hsl(' + (hash % HUE_DEGREES) + TINT_SATURATION_LIGHTNESS + ')';
}

/**
 * Builds the channel label of a programme, with the long Canal+ name shortened.
 * @param {string} name the channel name
 * @returns {HTMLElement} the label
 */
function tvRenderChannel(name) {
  const label = name.replace('CANAL+ Ligue 1 Uber Eats', 'Canal+ Ligue 1');
  const badge = el('em', 'chaine', label);
  badge.title = label;
  return badge;
}

/**
 * The pictogram of a sport, a football by default.
 * @param {string} sport the sport name (wire value)
 * @returns {SVGElement} the icon
 */
function tvSportIcon(sport) {
  const iconName =
    {
      Football: 'ballon',
      Rugby: 'rugby',
      'Formule 1': 'volant',
      'Moto GP': 'volant',
      Cyclisme: 'velo',
      Tennis: 'tennis',
      'Basket-ball': 'basket',
      Basket: 'basket',
      'Football américain': 'rugby',
      'Hockey sur glace': 'palet',
      Baseball: 'tennis',
      MMA: 'rk-eclair',
      Boxe: 'rk-eclair',
      Judo: 'rk-eclair',
    }[sport] || 'foot';
  return createIcon(iconName);
}

/**
 * The local date and time as the TV days are keyed: `YYYY-MM-DD` and `HH:MM`.
 * @returns {{ today: string, nowHm: string }} the day key and the time
 */
function tvNow() {
  const now = new Date();
  return {
    nowHm: ('0' + now.getHours()).slice(-2) + ':' + ('0' + now.getMinutes()).slice(-2),
    today: [
      now.getFullYear(),
      ('0' + (now.getMonth() + 1)).slice(-2),
      ('0' + now.getDate()).slice(-2),
    ].join('-'),
  };
}

/**
 * The calendar date of a programme: its own after midnight, else the day it is listed under.
 * @param {object} day the evening (wire key `date`)
 * @param {object} item the programme (wire key `date` only after midnight)
 * @returns {string} YYYY-MM-DD
 */
function tvItemDate(day, item) {
  return item.date || day.date;
}

/**
 * Where a programme stands at the current time; one that ends after midnight ends the next day.
 * @param {object} day the evening
 * @param {object} item the programme (wire keys `heure`, `fin`)
 * @param {{ today: string, nowHm: string }} clock the current time
 * @returns {{ live: boolean, past: boolean, coming: boolean }} past needs a known end
 */
function tvAiring(day, item, clock) {
  const date = tvItemDate(day, item);
  const now = clock.today + 'T' + clock.nowHm;
  const start = date + 'T' + item.heure;
  let end = '';
  if (item.fin) {
    const endDay = new Date(date + 'T00:00Z');
    if (item.fin <= item.heure) endDay.setUTCDate(endDay.getUTCDate() + 1);
    end = endDay.toISOString().slice(0, date.length) + 'T' + item.fin;
  }
  return {
    live: start <= now && end > now,
    past: end !== '' && end <= now,
    coming: start > now,
  };
}

/**
 * Groups the programmes of an evening by sport, the most followed first, the others by name.
 * @param {object[]} items the programmes, in time order
 * @returns {Array<{ sport: string, items: object[] }>} the groups, each in time order
 */
function tvSportGroups(items) {
  const groups = new Map();
  items.forEach((item) => {
    const sport = item.sport === 'Basket' ? 'Basket-ball' : item.sport || 'Autres';
    if (!groups.has(sport)) groups.set(sport, []);
    groups.get(sport).push(item);
  });
  const rank = (sport) => {
    const position = TV_SPORT_ORDER.indexOf(sport);
    return position < 0 ? TV_SPORT_ORDER.length : position;
  };
  return [...groups]
    .map(([sport, programmes]) => ({ sport, items: programmes }))
    .sort((a, b) => rank(a.sport) - rank(b.sport) || a.sport.localeCompare(b.sport, 'fr'));
}

/**
 * Folds or unfolds a box of the guide (an evening or a sport), whose first child is its header.
 * @param {HTMLElement} box the evening or the sport
 * @param {boolean} folded whether only its header stays
 */
function tvSetFolded(box, folded) {
  box.classList.toggle('replie', folded);
  box.firstElementChild.setAttribute('aria-expanded', String(!folded));
}

/**
 * Makes a header act as the button that folds its box, by touch, mouse or keyboard.
 * @param {HTMLElement} header the header
 * @param {() => void} onToggle what a press does
 */
function tvMakeFoldHeader(header, onToggle) {
  header.classList.add('bascule');
  header.setAttribute('role', 'button');
  header.tabIndex = 0;
  header.onclick = onToggle;
  header.onkeydown = (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onToggle();
    }
  };
}

/**
 * The sports folded or unfolded by hand on this device.
 * @returns {Object<string, boolean>} whether each is folded, by name
 */
function tvFoldChoices() {
  try {
    return JSON.parse(readStorage(TV_FOLD_KEY)) || {};
  } catch (parseError) {
    return {}; // an unreadable memory: the default state
  }
}

/**
 * Whether a sport shows only its header: the choice made on this device, else every sport but
 * football.
 * @param {string} sport the sport name
 * @returns {boolean} true when folded
 */
function tvIsSportFolded(sport) {
  return tvFoldChoices()[sport] ?? sport !== TV_OPEN_SPORT;
}

/**
 * Folds or unfolds a sport in every evening of the guide, and remembers it on this device: a sport
 * that is of no interest tonight is of none tomorrow.
 * @param {HTMLElement} card the guide
 * @param {string} sport the sport name
 * @param {boolean} folded whether its programmes are hidden
 */
function tvFoldSport(card, sport, folded) {
  writeLocalStorage(TV_FOLD_KEY, JSON.stringify({ ...tvFoldChoices(), [sport]: folded }));
  [...card.querySelectorAll('.tv-bloc')]
    .filter((box) => box.dataset.sport === sport)
    .forEach((box) => {
      tvSetFolded(box, folded);
    });
}

/**
 * Builds the rows of some programmes of an evening.
 * @param {object[]} items the programmes
 * @param {{ day: object, clock: object }} context the evening and the current time
 * @returns {HTMLElement} the list
 */
function tvBuildList(items, { day, clock }) {
  const list = el('ul');
  items.forEach((item) => {
    list.appendChild(tvBuildRow({ day, item, clock }));
  });
  return list;
}

/**
 * Builds a sport of an evening: its header, which folds it, and its programmes.
 * @param {{ sport: string, items: object[] }} group the group
 * @param {{ card: HTMLElement, day: object, clock: object }} context the guide, the evening and
 *   the current time
 * @returns {HTMLElement} the sport
 */
function tvBuildSport(group, { card, day, clock }) {
  const box = el('div', 'tv-bloc');
  box.dataset.sport = group.sport;
  const header = tvBuildSportHeader(group);
  tvMakeFoldHeader(header, () => {
    tvFoldSport(card, group.sport, !box.classList.contains('replie'));
  });
  box.appendChild(header);
  box.appendChild(tvBuildList(group.items, { day, clock }));
  tvSetFolded(box, tvIsSportFolded(group.sport));
  return box;
}

/**
 * Builds the header of a sport: its pictogram, its name and its number of programmes.
 * @param {{ sport: string, items: object[] }} group the group
 * @returns {HTMLElement} the header
 */
function tvBuildSportHeader(group) {
  const header = el('h6', 'tv-groupe');
  header.appendChild(tvSportIcon(group.sport));
  header.appendChild(el('span', null, group.sport));
  header.appendChild(el('em', null, String(group.items.length)));
  return header;
}

/**
 * Builds the header of a TV day: its label (folds the other days when tapped), and a summary
 * (live now, next programme or count).
 * @param {{ day: object, dayPos: number, section: HTMLElement, clock: object }} context the day,
 *   its position, its section and the current time
 * @returns {HTMLElement} the header
 */
function tvBuildDayHeader(context) {
  const { day, dayPos, section, clock } = context;
  const { today } = clock;
  const header = el('h5');
  if (dayPos > 0 && day.date > today) {
    header.setAttribute('aria-expanded', 'false');
    tvMakeFoldHeader(header, () => {
      tvSetFolded(section, !section.classList.contains('replie'));
    });
  }
  const evening =
    day.date === today && day.items.some((entry) => entry.date || entry.heure >= EVENING_START);
  header.appendChild(
    el('span', null, day.date === today ? (evening ? 'Ce soir' : "Aujourd'hui") : day.libelle)
  );
  const airing = day.items.filter((entry) => tvAiring(day, entry, clock).live).length;
  const upcoming =
    day.date <= today ? day.items.find((entry) => tvAiring(day, entry, clock).coming) : null;
  header.appendChild(
    el(
      'em',
      null,
      airing
        ? airing + ' en direct maintenant'
        : upcoming
          ? 'prochain à ' + rkShortDate(upcoming.heure, 'heure')
          : day.items.length + ' direct' + (day.items.length > 1 ? 's' : '')
    )
  );
  return header;
}

/**
 * Builds the picto of a TV row: the two team badges (with crests when known), or the sport icon.
 * @param {object} item the programme
 * @param {MatchTeams|null} teams the teams of the match
 * @returns {HTMLElement} the visual
 */
function tvBuildVisual(item, teams) {
  const visual = el('div', 'tv-vis');
  if (teams) {
    const badgeA = el('span', 'blason');
    badgeA.textContent = tvChannelBadge(teams.home);
    badgeA.style.background = tvChannelTint(teams.home);
    const badgeB = el('span', 'blason');
    badgeB.textContent = tvChannelBadge(teams.away);
    badgeB.style.background = tvChannelTint(teams.away);
    if (typeof rkRenderCrest === 'function') {
      const logos = item.logos || [];
      const isFootball = /^football$/i.test(item.sport || '');
      if (logos[0] || isFootball) rkRenderCrest(badgeA, teams.home, logos[0]);
      if (logos[1] || isFootball) rkRenderCrest(badgeB, teams.away, logos[1]);
    }
    visual.appendChild(badgeA);
    visual.appendChild(badgeB);
  } else {
    const sportEl = el('span', 'blason sport');
    sportEl.appendChild(tvSportIcon(item.sport));
    visual.appendChild(sportEl);
  }
  return visual;
}

/**
 * Sets the tooltip and the accessible name of the agenda star together, so both always say what
 * the next tap does.
 * @param {HTMLButtonElement} button the star button
 * @param {string} text the label
 */
function tvSetWishLabel(button, text) {
  button.title = text;
  button.setAttribute('aria-label', text);
}

/**
 * The body of a `/tv-wish` request: the key alone to remove a wish, the whole programme to
 * add one, since the server writes the agenda event from it.
 * @param {boolean} already true when the programme is already in the agenda
 * @param {{ day: object, item: object, key: string }} programme the day, the programme and its
 *   wish key
 * @returns {object} the request body (wire keys)
 */
function tvWishRequestBody(already, programme) {
  const { day, item, key } = programme;
  return already
    ? { action: 'retirer', cle: key }
    : {
        action: 'ajouter',
        cle: key,
        titre: item.titre,
        sport: item.sport,
        sous_titre: item.sous_titre,
        chaine: item.chaine,
        date: tvItemDate(day, item),
        heure: item.heure,
        fin: item.fin,
      };
}

/**
 * Adds the programme to the agenda or removes it, then marks the row once the server agrees:
 * the button stays disabled meanwhile so a double tap cannot send two requests.
 * @param {HTMLButtonElement} button the star button
 * @param {HTMLElement} row the TV row, which gets the `souhait` class
 * @param {{ day: object, item: object, key: string }} programme the day, the programme and its
 *   wish key
 */
function tvToggleWish(button, row, programme) {
  const already = row.classList.contains('souhait');
  button.disabled = true;
  fetch('/tv-wish', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(tvWishRequestBody(already, programme)),
  })
    .then((response) => response.json())
    .then((reply) => {
      button.disabled = false;
      if (reply.ok) {
        tvMarkWish(row.dataset.cle, !already);
      } else tvSetWishLabel(button, reply.erreur || 'Échec');
    })
    .catch(() => {
      button.disabled = false;
      tvSetWishLabel(button, 'Hors ligne');
    });
}

/**
 * Shows on every row of a programme whether it is in the agenda: a football match is in the guide
 * and in the Football part.
 * @param {string} key the wish key of the programme
 * @param {boolean} wished whether it is in the agenda
 */
function tvMarkWish(key, wished) {
  document.querySelectorAll('.tv-li[data-cle]').forEach((row) => {
    if (row.dataset.cle !== key) return;
    row.classList.toggle('souhait', wished);
    const button = row.querySelector('.tv-souhait');
    if (!button) return;
    button.setAttribute('aria-pressed', String(wished));
    tvSetWishLabel(button, wished ? 'Retirer de mon agenda' : 'Ajouter à mon agenda');
  });
}

/**
 * Builds the star button that adds a programme to the agenda (or removes it) through the server, on
 * the right of the row, after time and channel.
 * @param {HTMLElement} row the TV row, which gets the `souhait` class
 * @param {{ day: object, item: object, key: string }} programme the day, the programme and its
 *   wish key
 * @returns {HTMLButtonElement} the button
 */
function tvBuildAgendaButton(row, programme) {
  const button = rkRowAction('Ajouter à mon agenda', {
    icon: 'rk-etoile',
    onClick: (_button, event) => {
      event.stopPropagation();
      event.preventDefault();
      tvToggleWish(button, row, programme);
    },
  });
  button.classList.add('tv-souhait');
  return button;
}

/**
 * Builds the row of one programme: a rkListRow whose badges are the picto, the match the title, the
 * sport and channel the subtitle, the time and the agenda star on the right; the « pari » link goes
 * under the row.
 * @param {{ day: object, item: object, clock: object }} programme the day, the programme and the
 *   current time
 * @returns {HTMLElement} the row
 */
function tvBuildRow(programme) {
  const { day, item, clock } = programme;
  const { live, past } = tvAiring(day, item, clock);
  const teams = tvExtractTeams(item.titre);
  /* the time is out of the trailing chips: on its own on the right, on the line of the teams */
  /* on air: a green dot before the time, the second line keeps only the channel and the star */
  const timeEl = el('time', 'tv-h' + (live ? ' direct' : ''));
  timeEl.appendChild(el('b', null, rkShortDate(item.heure, 'heure')));
  const row = rkListRow({
    picture: tvBuildVisual(item, teams),
    title: teams ? teams.home + ' vs ' + teams.away : item.titre,
    subtitle: item.sous_titre || null,
    trailing: [item.chaine ? tvRenderChannel(item.chaine) : null],
    className:
      'tv-li' +
      (item.vedette ? ' vedette' : '') +
      (live ? ' en-direct' : '') +
      (past ? ' passe' : ''),
  });
  if (teams) row.querySelector('.rk-li-tx b').replaceWith(sportEventTitle(teams));
  row.appendChild(timeEl);
  if (item._id) row.id = item._id;
  const bets = window.BRIEF_COURANT ? indexBets(window.BRIEF_COURANT) : [];
  const bet = teams ? bets.filter((entry) => tvIsSameMatch(entry.teamPair, teams))[0] : null;
  if (bet) {
    const betName = bet.item.titre.split(/\s*:\s*/)[1] || bet.item.titre;
    const betLink = rkRowAction('Pari : ' + betName, {
      icon: 'foot',
      onClick: () => navigateToItem(bet.id, isBetsBlock),
    });
    betLink.addEventListener('click', (event) => event.stopPropagation());
    row.querySelector('.rk-li-dr').prepend(betLink);
  }
  if (SYNC_ENABLED && !past) {
    const key = tvItemDate(day, item) + '|' + item.heure + '|' + item.titre;
    row.dataset.cle = key;
    row.querySelector('.rk-li-dr').appendChild(tvBuildAgendaButton(row, { day, item, key }));
  }
  return row;
}

/**
 * Marks the rows the user already starred, once the server has answered.
 * @param {HTMLElement} card the TV card
 */
function tvLoadWishes(card) {
  fetch('/tv-wishes', { cache: 'no-store' })
    .then((response) => response.json())
    .then((reply) => {
      const keys = {};
      (reply.items || []).forEach((wish) => {
        keys[wish.cle] = 1;
      });
      card.querySelectorAll('.tv-li[data-cle]').forEach((row) => {
        if (keys[row.dataset.cle]) tvMarkWish(row.dataset.cle, true);
      });
    })
    .catch(() => {});
}

/**
 * Renders the TV schedule: one section per evening (today open, the next ones folded), its
 * programmes grouped by sport, one row per programme, with its bet link and agenda star. Every
 * programme is shown, the list never scrolls on its own; a wide screen sets it in columns. The
 * guide of one sport (`sport`) has no sport headers.
 * @param {object} block the TV block (wire keys `jours`, `titre`, `sous_titre`, `sport`)
 * @returns {HTMLElement} the card
 */
function renderTvBlock(block) {
  const card = el('div', 'carte tv');
  const head = el('div', 'tv-tete');
  const titleBox = el('div');
  titleBox.appendChild(el('h4', null, block.titre));
  head.appendChild(titleBox);
  card.appendChild(head);
  const clock = tvNow();
  /* gives the rows their ids before any bet is drawn */
  if (window.BRIEF_COURANT) indexTvMatches(window.BRIEF_COURANT);
  (block.jours || []).forEach((originalDay, dayPos) => {
    const day = {
      ...originalDay,
      items: originalDay.items.filter((item) => !tvAiring(originalDay, item, clock).past),
    };
    if (!day.items.length) return;
    const section = el('div', 'tv-jour' + (dayPos > 0 && day.date > clock.today ? ' replie' : ''));
    section.appendChild(tvBuildDayHeader({ day, dayPos, section, clock }));
    // Today never collapses: only the days to come and the sports fold.
    if (block.sport) section.appendChild(tvBuildList(day.items, { day, clock }));
    else
      tvSportGroups(day.items).forEach((group) => {
        section.appendChild(tvBuildSport(group, { card, day, clock }));
      });
    card.appendChild(section);
  });
  if (SYNC_ENABLED) tvLoadWishes(card);
  return card;
}

/**
 * Renders a grid of figures (label, value, note), packed into full rows.
 * @param {object} block the KPI block (wire keys `items`, `libelle`, `valeur`, `note`)
 * @returns {HTMLElement} the grid
 */
function renderKpisBlock(block) {
  const kpiGrid = el('div', 'kpis');
  block.items.forEach((kpi) => {
    const card = el('div', 'carte kpi');
    card.appendChild(el('small', null, kpi.libelle));
    card.appendChild(el('b', null, kpi.valeur));
    if (kpi.note) card.appendChild(el('span', null, kpi.note));
    kpiGrid.appendChild(card);
  });
  return packFullRows(kpiGrid);
}
