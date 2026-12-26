/*
 * The next events of Sport and the poster of a match on its day: the photo of the stadium, the two
 * crests, the time. It opens the wall of photos (`02b3-sport-wall.js`) the day before and the day of the
 * match; until then the match is a countdown among the tiles.
 * Exports (globals): sportPoster, sportNextEvents, sportShortDay, sportShortWhen.
 */

/** An event closer than this shows its weekday and time, a later one its date. */
const SPORT_NEAR_DAYS = 7;
const SPORT_FORM_MAX = 5;
/** Between two sides; the dash stays with the first when the title wraps. */
const SPORT_VERSUS = '\u00a0– ';

/**
 * The day of an event, in a few characters: « ce soir », « dim. », « 25 mars 2027 ».
 * @param {string} when ISO date, or date-time
 * @param {string} today ISO date
 * @returns {string}
 */
function sportShortDay(when, today) {
  const day = when.slice(0, SPORT_ISO_DATE_LENGTH);
  const days = Math.round((Date.parse(day) - Date.parse(today)) / AGENDA_DAY_MS);
  if (days === 0)
    return when.slice(SPORT_ISO_DATE_LENGTH + 1) >= EVENING_START ? 'ce soir' : 'aujourd’hui';
  if (days > 0 && days < SPORT_NEAR_DAYS)
    return RK_DAYS_SHORT[new Date(day + AGENDA_NOON_ISO_SUFFIX).getDay()];
  return rkShortDate(day).replace(/^\S+\s/, '');
}

/**
 * The day of an event, with its time when it is near: « ce soir 21 h », « 25 mars 2027 ».
 * @param {string} when ISO date-time
 * @param {string} today ISO date
 * @returns {string}
 */
function sportShortWhen(when, today) {
  const day = sportShortDay(when, today);
  return /\d/.test(day) ? day : day + ' ' + rkShortDate(when, 'heure');
}

/**
 * The bout a fight night is known by: its main event, else its first bout.
 * @param {object} night wire shape: `combats`
 * @returns {object|null}
 */
function sportMainBout(night) {
  const bouts = night.combats || [];
  return bouts.find((bout) => bout.principal) || bouts[0] || null;
}

/**
 * The name of a night without its fighters, who are in the title of the poster: « PFL Lyon : Lapilus
 * – McKee » gives « PFL Lyon ».
 * @param {object} night wire shape: `org`, `nom`
 * @returns {string}
 */
function sportNightName(night) {
  const name = String(night.nom || '')
    .split(':')[0]
    .trim();
  return name.includes(night.org || '') ? name : [night.org, name].filter(Boolean).join(' · ');
}

/**
 * The next event of each sport other than the club: Formula 1, MMA, the Bleus.
 * @param {object[]} blocks
 * @returns {Array<{ tone: string, label: string, title: string, when: string, subtitle: string,
 *   sides: Array<{name: string, logo?: string}>, part: string }>}
 */
function sportNextEvents(blocks) {
  const ofType = (type) => blocks.find((block) => block.type === type) || {};
  const race = ofType('f1').prochain;
  const night = (ofType('mma').soirees || [])[0];
  const france = (ofType('bleus').prochains || [])[0];
  const bout = night && sportMainBout(night);
  const fighters = (bout && bout.combattants) || [];
  const line = (...texts) => texts.filter(Boolean).join(' · ');
  return [
    race && {
      tone: 'f1',
      part: 'f1',
      label: 'Formule 1',
      title: race.nom,
      when: race.quand,
      subtitle: line(race.lieu, race.manche && 'manche ' + race.manche),
      sides: [{ name: race.nom, logo: race.drapeau }],
    },
    night && {
      tone: 'mma',
      part: 'omnisports',
      label: 'MMA',
      title:
        fighters.map((fighter) => fighter.court || fighter.nom).join(SPORT_VERSUS) || night.nom,
      when: night.quand,
      subtitle: line(sportNightName(night), night.chaine),
      sides: fighters.map((fighter) => ({ name: fighter.nom, logo: fighter.drapeau })),
    },
    france && {
      tone: 'bleus',
      part: 'foot',
      label: 'Les Bleus',
      title: france.domicile + SPORT_VERSUS + france.exterieur,
      when: france.quand,
      subtitle: line(france.competition, france.chaine),
      sides: [
        { name: france.domicile, logo: (france.logos || [])[0] },
        { name: france.exterieur, logo: (france.logos || [])[1] },
      ],
    },
  ].filter(Boolean);
}

/**
 * One team of the poster: its crest above its name.
 * @param {string} name
 * @param {string|null|undefined} logo
 * @returns {HTMLElement}
 */
function sportPosterTeam(name, logo) {
  const team = el('div', 'so-team');
  team.appendChild(sportEventCrest({ name, logo }));
  team.appendChild(el('b', null, name));
  return team;
}

/**
 * The last results of the followed club, one letter each.
 * @param {object[]} form wire shape: `issue` (V, N, D), `texte`
 * @returns {string}
 */
function sportPosterForm(form) {
  const letters = form
    .slice(0, SPORT_FORM_MAX)
    .map((result) => String(result.issue || '')[0] || '');
  return letters.length ? 'Forme ' + letters.join(' ') : '';
}

/**
 * The poster of the next match, on the photo of its stadium.
 * @param {object} match the `match` block
 * @param {{ today: string, odds?: number|null, onOpen?: () => void }} options `odds`: the odds of
 *   the evening's bet; `onOpen` makes the poster a button
 * @returns {HTMLElement}
 */
function sportPoster(match, { today, odds, onOpen }) {
  const poster = el('section', 'so-poster');
  const backdrop = matchBackdrop(match);
  const top = el('div', 'so-top');
  const duel = el('div', 'so-duel');
  const kickoff = el('div', 'so-when');
  const facts = el('div', 'so-facts');
  const [homeLogo, awayLogo] = match.logos || [];
  if (backdrop && !backdrop.logo)
    poster.style.setProperty('--so-photo', 'url(' + JSON.stringify(backdrop.url) + ')');
  [match.competition || 'Prochain match', match.chaine].forEach((text) => {
    if (text) top.appendChild(el('span', null, text));
  });
  if (match.heure) kickoff.appendChild(el('strong', null, rkShortDate(match.heure, 'heure')));
  const moment = match.date ? match.date + 'T' + (match.heure || '') : '';
  kickoff.appendChild(el('small', null, moment ? sportShortDay(moment, today) : match.quand || ''));
  duel.append(
    sportPosterTeam(match.domicile, homeLogo),
    kickoff,
    sportPosterTeam(match.exterieur, awayLogo)
  );
  [
    match.lieu,
    sportPosterForm(match.forme || []),
    odds ? 'Cote ' + betFormatNumber(odds) : '',
  ].forEach((text) => {
    if (text) facts.appendChild(el('span', null, text));
  });
  poster.append(top, duel, facts);
  if (match.credit && !match.stade_repli) poster.appendChild(el('em', null, match.credit));
  return onOpen ? rkMakeFocusableAction(poster, onOpen) : poster;
}
