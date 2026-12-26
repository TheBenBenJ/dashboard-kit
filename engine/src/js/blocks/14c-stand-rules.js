/*
 * What the stand (« Socle », 14-stand.js) decides: which appointment comes next, what is said of
 * it, which card follows, when the screen goes dark. Pure: the moment is always an argument.
 */
const STAND_DEFAULT_CARDS = ['jour', 'bourse', 'actu', 'musique'];
const STAND_MS_PER_MINUTE = 60000;
const STAND_MINUTES_PER_DAY = 1440;
/** An appointment without an end is over after that long. */
const STAND_USUAL_LENGTH_MIN = 60;
/** Nearer than this, the time left says more than the hour. */
const STAND_COUNTDOWN_MIN = 720;
/** On a desk the lamps are on: the screen only fades late in the evening. */
const STAND_DESK_FADES_AT_MIN = 1320;
/** Around sunrise and sunset, the sky has their colours. */
const STAND_TWILIGHT_MIN = 40;
/** Without the hours of the sun: a sun rather high. */
const STAND_USUAL_SUN_HEIGHT = 0.7;
/** What is said of the sky of the hour, by kind of weather glyph. */
const STAND_SKY_WORDS = {
  clear: 'Ciel dégagé',
  partly: 'Éclaircies',
  cloud: 'Couvert',
  drizzle: 'Bruine',
  rain: 'Pluie',
  heavy: 'Forte pluie',
  storm: 'Orage',
  snow: 'Neige',
  fog: 'Brouillard',
};
/** Places nobody drives to. */
const STAND_ONLINE_PLACE = /visio|teams|zoom|google meet|téléphone|https?:/i;
/** What stays off a screen that is read from afar (treatments), or that would push to exercise. */
const STAND_QUIET_TASKS = ['pacing', 'sante', 'muscu', 'course', 'agenda', 'courses'];

/**
 * The choices kept on this device, completed when some are missing or no longer exist.
 * @param {string|null} raw what localStorage holds
 * @param {Array<string>} known the keys of the cards
 * @returns {StandSettings}
 */
function standReadSettings(raw, known) {
  let saved = {};
  try {
    saved = JSON.parse(raw) || {};
  } catch {
    saved = {}; // unreadable: the usual choices
  }
  const chosen = Array.isArray(saved.cards) ? saved.cards : STAND_DEFAULT_CARDS;
  const cards = known.filter((key) => chosen.includes(key));
  return {
    face: saved.face === 'voiture' ? 'voiture' : 'bureau',
    cards: cards.length ? cards : [known[0]],
    isAutomatic: saved.isAutomatic !== false,
    hasAlerts: saved.hasAlerts !== false,
  };
}

/**
 * @param {string|null|undefined} clock « 08:20 »
 * @returns {number|null} the minute of the day
 */
function standMinute(clock) {
  const match = /^(\d{1,2}):(\d{2})/.exec(clock || '');
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

/**
 * How the screen shows at a time of the day: dark after sunset, faded when the dark is around it.
 * @param {number} minute of the day
 * @param {{ lever?: string, coucher?: string }} sun
 * @param {string} face
 * @returns {{ isDark: boolean, isFaded: boolean }}
 */
function standLight(minute, sun, face) {
  const rise = standMinute(sun.lever);
  const set = standMinute(sun.coucher);
  if (rise === null || set === null) return { isDark: false, isFaded: false };
  const isDark = minute < rise || minute >= set;
  const isLate = minute < rise || minute >= STAND_DESK_FADES_AT_MIN;
  return { isDark, isFaded: isDark && (face === 'voiture' || isLate) };
}

/**
 * When an event of the agenda starts and ends.
 * @param {string} day « 2026-12-24 »
 * @param {CalendarEvent} event with an hour
 * @returns {{ start: Date, end: Date }}
 */
function standSpan(day, event) {
  const start = new Date(day + 'T' + event.heure);
  const first = standMinute(event.heure);
  const last = standMinute(event.fin);
  const length =
    last === null
      ? STAND_USUAL_LENGTH_MIN
      : (last - first + STAND_MINUTES_PER_DAY) % STAND_MINUTES_PER_DAY;
  return { start, end: new Date(start.getTime() + length * STAND_MS_PER_MINUTE) };
}

/**
 * The appointment under way, or the next one.
 * @param {Array<{ date: string, evenements: Array<CalendarEvent> }>} days of the agenda
 * @param {Date} now
 * @param {function(CalendarEvent): boolean} [isWanted]
 * @returns {StandAppointment|null}
 */
function standNextAppointment(days, now, isWanted = () => true) {
  const ahead = days
    .flatMap(({ date, evenements: events }) =>
      events
        .filter((event) => event.cat === 'agenda' && standMinute(event.heure) !== null)
        .filter((event) => !event.avant && isWanted(event))
        .map((event) => ({ event, ...standSpan(date, event) }))
    )
    .filter(({ end }) => end > now)
    .sort((a, b) => a.start - b.start);
  return ahead[0] || null;
}

/** Whether an appointment is somewhere to drive to. */
function standHasPlace(event) {
  if (event.itineraire) return true;
  return !!event.lieu && !STAND_ONLINE_PLACE.test(event.lieu);
}

/**
 * How far an appointment is.
 * @param {StandAppointment} appointment
 * @param {Date} now
 * @returns {string} « Dans 1 h 05 », « Jusqu’à 11 h », « Demain à 9 h »
 */
function standWhen({ start, end }, now) {
  if (start <= now) return 'Jusqu’à ' + rkShortDate(end, 'heure');
  const minutes = Math.ceil((start - now) / STAND_MS_PER_MINUTE);
  if (minutes <= STAND_COUNTDOWN_MIN) return 'Dans ' + rkDuration(minutes * 60);
  const near = rkShortDate(start, 'rel');
  const isNear = near === 'aujourd’hui' || near === 'demain';
  const day = isNear ? near : rkShortDate(start, 'date');
  return rkCapitalize(day) + ' à ' + rkShortDate(start, 'heure');
}

/**
 * The next thing to do: a priority of the day, else a task of the week.
 * @param {Brief} brief
 * @returns {{ title: string, note: string }|null}
 */
function standNextTask(brief) {
  const priorities = brief.journee?.priorites || [];
  const first = priorities.find((priority) => !STAND_QUIET_TASKS.includes(priority.cat));
  if (first) return { title: first.titre, note: first.detail || '' };
  const task = (brief.taches_semaine?.items || []).find((item) => !item.fait);
  return task ? { title: task.libelle, note: 'Cette semaine' } : null;
}

/**
 * The forecast for a moment of today or tomorrow.
 * @param {PlaceWeather|undefined} weather
 * @param {Date} moment
 * @param {Date} now
 * @returns {{ degrees: number, label: string, isToday: boolean }|null} null past tomorrow
 */
function standForecast(weather, moment, now) {
  if (!weather) return null;
  const day = rkIsoDay(moment);
  const { aujourdhui: today, demain: tomorrow } = weather;
  if (day === rkIsoDay(now) && today) {
    const past = (today.heures || []).filter((hour) => Number(hour.h) <= moment.getHours());
    const degrees = past.length ? past[past.length - 1].t : today.tmax;
    return { degrees, label: today.libelle, isToday: true };
  }
  const next = new Date(now);
  next.setDate(next.getDate() + 1);
  if (day !== rkIsoDay(next) || !tomorrow) return null;
  return { degrees: tomorrow.tmax, label: tomorrow.libelle, isToday: false };
}

/**
 * The light of a minute of the day, and how high its sun (or its moon) is.
 * @param {number} minute
 * @param {{ lever?: string, coucher?: string }} sun
 * @returns {{ light: string, height: number }} `dawn`, `day`, `dusk` or `night`; 0 on the horizon,
 *   1 at the top
 */
function standSkyLight(minute, sun) {
  const rise = standMinute(sun.lever);
  const set = standMinute(sun.coucher);
  if (rise === null || set === null) return { light: 'day', height: STAND_USUAL_SUN_HEIGHT };
  const isUp = minute >= rise && minute < set;
  const span = isUp ? set - rise : STAND_MINUTES_PER_DAY - (set - rise);
  const since = (minute - (isUp ? rise : set) + STAND_MINUTES_PER_DAY) % STAND_MINUTES_PER_DAY;
  const height = Math.round(Math.sin((since / span) * Math.PI) * 100) / 100;
  if (Math.abs(minute - rise) <= STAND_TWILIGHT_MIN) return { light: 'dawn', height };
  if (Math.abs(minute - set) <= STAND_TWILIGHT_MIN) return { light: 'dusk', height };
  return { light: isUp ? 'day' : 'night', height };
}

/**
 * The sky of the moment: the forecast of the nearest hour, else the words of the day.
 * @param {Brief} brief
 * @param {Date} now
 * @returns {StandSky|null} null without a forecast
 */
function standSkyNow(brief, now) {
  const forecast = standForecast(brief.meteo_du_lieu, now, now);
  if (!forecast) return null;
  const minute = now.getHours() * 60 + now.getMinutes();
  const today = (brief.semaine?.jours || []).find((day) => day.auj);
  const hours = today?.date === rkIsoDay(now) ? brief.semaine.meteo?.heures || [] : [];
  const gap = ({ h: hour }) => Math.abs(parseInt(hour, 10) * 60 - minute);
  const nearest = hours.reduce(
    (best, hour) => (!best || gap(hour) < gap(best) ? hour : best),
    null
  );
  const isNear = !!nearest && gap(nearest) <= STAND_USUAL_LENGTH_MIN;
  const kind = isNear ? weatherKindOfCode(nearest.code) : null;
  return {
    kind: kind || weatherKindOfLabel(forecast.label),
    label: kind ? STAND_SKY_WORDS[kind] : rkCapitalize(forecast.label),
    degrees: Math.round(kind ? nearest.t : forecast.degrees),
    ...standSkyLight(minute, brief.meteo_du_lieu.aujourdhui || {}),
  };
}

/**
 * The card after this one in the round.
 * @param {Array<string>} cards
 * @param {string} current
 * @returns {string}
 */
function standNextCard(cards, current) {
  return cards[(cards.indexOf(current) + 1) % cards.length] || current;
}

/**
 * The alerts to show: those that came in since the stand is up, oldest first.
 * @param {Array<LiveAlert>} alerts the newest first
 * @param {Set<string>} seen
 * @param {number} since in seconds
 * @returns {Array<LiveAlert>}
 */
function standNewAlerts(alerts, seen, since) {
  return alerts.filter((alert) => alert.publie >= since && !seen.has(alert.id)).reverse();
}

/**
 * The way to an appointment, in the two map apps.
 * @param {CalendarEvent} event
 * @returns {{ plans: string|null, waze: string|null }}
 */
function standRoutes({ itineraire: route, lieu: place }) {
  const target = place ? encodeURIComponent(place) : '';
  const plans = target ? 'https://maps.apple.com/?daddr=' + target + '&dirflg=d' : null;
  return {
    plans: safeUrl(route) || plans,
    waze: target ? 'https://waze.com/ul?q=' + target + '&navigate=yes' : null,
  };
}
