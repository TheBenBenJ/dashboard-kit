/* Dates, times and durations: every screen reads them from here, so that a moment and a length are
   written one way (« Dates » charter). A date: rkShortDate, rkDayTitle, rkWhen, rkDayWhen, rkAgo,
   rkClock. A length: rkDuration, rkMinutes, rkMmss, rkChrono. A key: rkIsoDay. The Python side is
   core/dates_fr.py. Depends on nothing. */
const RK_DAYS_SHORT = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
/* the week as a calendar shows it, Monday first */
const RK_WEEK_SHORT = [...RK_DAYS_SHORT.slice(1), RK_DAYS_SHORT[0]];
const RK_DAYS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
const RK_MONTHS_SHORT = [
  'janv.',
  'févr.',
  'mars',
  'avr.',
  'mai',
  'juin',
  'juil.',
  'août',
  'sept.',
  'oct.',
  'nov.',
  'déc.',
];
const RK_MONTHS = [
  'janvier',
  'février',
  'mars',
  'avril',
  'mai',
  'juin',
  'juillet',
  'août',
  'septembre',
  'octobre',
  'novembre',
  'décembre',
];
const RK_SECONDS_PER_MINUTE = 60;
const RK_MINUTES_PER_HOUR = 60;
const RK_SECONDS_PER_HOUR = 3600;
const RK_HOURS_PER_DAY = 24;
/* a measured length shows its tenths while they still say something */
const RK_TENTHS_BELOW_SECONDS = 10;
const RK_TENTHS = 10;
/* non-breaking space: a date or time never wraps across a line break (charter,
   « Écran vertical ») */
const RK_NBSP = '\u00a0';
/* a numeric timestamp below this is in seconds, at or above it in milliseconds */
const RK_DATE_SECONDS_TIMESTAMP_LIMIT = 1e11;
const RK_DATE_MS_PER_SECOND = 1000;
const RK_DATE_MS_PER_DAY = 864e5;
const RK_DATE_ISO_DAY_LENGTH = 10;
const RK_DATE_ISO_MINUTE_LENGTH = 16;
/* « dans 44 jours », then « dans 2 mois » from 45 days, then years from 730 days */
const RK_DATE_MONTHS_FROM_DAYS = 45;
const RK_DATE_YEARS_FROM_DAYS = 730;
const RK_DATE_DAYS_PER_MONTH = 30.44;
const RK_DATE_DAYS_PER_YEAR = 365.25;

/**
 * ISO text of a Date or a timestamp, so that every input goes through the same string parser.
 * @param {number|Date} instant Timestamp in seconds or milliseconds, or a Date.
 * @returns {string} « YYYY-MM-DDTHH:MM », or empty when the value is not a valid date.
 */
function rkShortDateFromInstant(instant) {
  const date =
    typeof instant === 'number'
      ? new Date(
          instant < RK_DATE_SECONDS_TIMESTAMP_LIMIT ? instant * RK_DATE_MS_PER_SECOND : instant
        )
      : instant;
  if (Number.isNaN(date.getTime())) return '';
  return (
    date.getFullYear() +
    '-' +
    ('0' + (date.getMonth() + 1)).slice(-2) +
    '-' +
    ('0' + date.getDate()).slice(-2) +
    'T' +
    ('0' + date.getHours()).slice(-2) +
    ':' +
    ('0' + date.getMinutes()).slice(-2)
  );
}

/**
 * Date of an ISO text: as written when it carries a time zone, in local time otherwise, and at
 * noon when it has no time, so that no time zone can move it to the previous or next day.
 * @param {string} isoDate ISO date, with or without a time.
 * @param {boolean} hasTime The text carries a time.
 * @returns {Date} The parsed date (an invalid Date when the text is not a date).
 */
function rkShortDateParse(isoDate, hasTime) {
  if (!hasTime) return new Date(isoDate.slice(0, RK_DATE_ISO_DAY_LENGTH) + 'T12:00:00');
  return new Date(
    /[Zz]|[+-]\d{2}:?\d{2}$/.test(isoDate) ? isoDate : isoDate.slice(0, RK_DATE_ISO_MINUTE_LENGTH)
  );
}

/**
 * Clock time in the charter's French form, without the minutes on the hour.
 * @param {number|string} hours Hours.
 * @param {number|string} minutes Minutes.
 * @returns {string} « 19 h 51 » or « 19 h », with non-breaking spaces.
 */
function rkShortDateHourText(hours, minutes) {
  return +hours + RK_NBSP + 'h' + (+minutes ? RK_NBSP + ('0' + +minutes).slice(-2) : '');
}

/**
 * The year, only when it is not the current one: a date of this year needs no year to be read.
 * @param {Date} date Date shown.
 * @returns {string} A non-breaking space and the year, or empty.
 */
function rkShortDateYearText(date) {
  return date.getFullYear() !== new Date().getFullYear() ? RK_NBSP + date.getFullYear() : '';
}

/**
 * Distance from today in words, counted in calendar days so the time of day never changes it.
 * @param {Date} date Date shown.
 * @returns {string} « aujourd’hui », « demain », « dans 9 jours », « il y a 2 mois »…
 */
function rkShortDateRelative(date) {
  const now = new Date();
  const dayOffset = Math.round(
    (new Date(date.getFullYear(), date.getMonth(), date.getDate()) -
      new Date(now.getFullYear(), now.getMonth(), now.getDate())) /
      RK_DATE_MS_PER_DAY
  );
  const absoluteDays = Math.abs(dayOffset);
  if (dayOffset === 0) return 'aujourd’hui';
  if (dayOffset === 1) return 'demain';
  if (dayOffset === -1) return 'hier';
  const nbsp = RK_NBSP;
  return (
    (dayOffset > 0 ? 'dans ' : 'il y a ') +
    (absoluteDays < RK_DATE_MONTHS_FROM_DAYS
      ? absoluteDays + nbsp + 'jours'
      : absoluteDays < RK_DATE_YEARS_FROM_DAYS
        ? Math.round(absoluteDays / RK_DATE_DAYS_PER_MONTH) + nbsp + 'mois'
        : Math.round(absoluteDays / RK_DATE_DAYS_PER_YEAR) + nbsp + 'ans')
  );
}

/**
 * Calendar text of a day: « jeu. 26 nov. » (its time appended when asked), or « Jeudi 26 novembre »
 * as the header of a list grouped by day.
 * @param {Date} date Date shown.
 * @param {string} [shape] 'jour' for the list header, 'court' without the weekday, else the
 *   short form.
 * @param {boolean} withTime Append the time (« jeu. 26 nov., 19 h 51 »).
 * @returns {string} Text with non-breaking spaces between its parts.
 */
function rkShortDateDayText(date, shape, withTime) {
  const nbsp = RK_NBSP;
  const yearText = rkShortDateYearText(date);
  const dayOfMonth = date.getDate() === 1 ? '1er' : String(date.getDate());
  if (shape === 'jour') {
    const dayName = RK_DAYS[date.getDay()];
    return (
      dayName.charAt(0).toUpperCase() +
      dayName.slice(1) +
      ' ' +
      dayOfMonth +
      nbsp +
      RK_MONTHS[date.getMonth()] +
      yearText
    );
  }
  const dayAndMonth = dayOfMonth + nbsp + RK_MONTHS_SHORT[date.getMonth()] + yearText;
  if (shape === 'court') return dayAndMonth;
  return (
    RK_DAYS_SHORT[date.getDay()] +
    nbsp +
    dayAndMonth +
    (withTime ? ', ' + rkShortDateHourText(date.getHours(), date.getMinutes()) : '')
  );
}

/**
 * The template's single date formatter (« Dates » charter), matching date_fr in construire.py, so
 * that a date reads the same on every screen. Shapes: none « jeu. 26 nov. » (« dim. 1er nov. », the
 * year outside the current one; a time in the ISO text appends it: « jeu. 26 nov., 19 h 51 »);
 * 'jour' « Jeudi 26 novembre », header of a list grouped by day; 'rel' « aujourd'hui », « demain »,
 * « hier », « dans 9 jours », « il y a 3 jours », « dans 2 mois »; 'date+rel' « jeu. 26 nov. · dans
 * 9 jours » (the relative part always after the date); 'heure' « 19 h 51 », « 19 h » (ISO or «
 * HH:MM »); 'date' the date only, even when the input has a time; 'court' « 26 nov. », where a card
 * has no room for the weekday; 'mois' « novembre », « novembre 2025 »; 'axe' « 26/11 », chart axes
 * only.
 * @param {string|number|Date|null} isoDate An ISO date, « HH:MM », a Date, or a timestamp.
 * @param {string} [shape] One of the shapes above.
 * @returns {string} The text, empty when the input is empty or not a date.
 */
function rkShortDate(isoDate, shape) {
  if (isoDate == null || isoDate === '') return '';
  /* a Date, or a timestamp in seconds or milliseconds */
  if (typeof isoDate === 'number' || isoDate instanceof Date) {
    isoDate = rkShortDateFromInstant(isoDate);
    if (!isoDate) return '';
  }
  isoDate = String(isoDate);
  const match = /^\d{1,2}:\d{2}/.test(isoDate) ? isoDate.match(/^(\d{1,2}):(\d{2})/) : null;
  const hasTime = /T\d{2}:\d{2}/.test(isoDate);
  const parsedDate = match ? null : rkShortDateParse(isoDate, hasTime);
  if (parsedDate && Number.isNaN(parsedDate.getTime())) return '';
  if (shape === 'heure')
    return match
      ? rkShortDateHourText(match[1], match[2])
      : hasTime
        ? rkShortDateHourText(parsedDate.getHours(), parsedDate.getMinutes())
        : '';
  if (match) return rkShortDateHourText(match[1], match[2]);
  if (shape === 'axe')
    return (
      ('0' + parsedDate.getDate()).slice(-2) + '/' + ('0' + (parsedDate.getMonth() + 1)).slice(-2)
    );
  if (shape === 'mois') return RK_MONTHS[parsedDate.getMonth()] + rkShortDateYearText(parsedDate);
  if (shape === 'rel' || shape === 'date+rel') {
    const relativeText = rkShortDateRelative(parsedDate);
    return shape === 'rel'
      ? relativeText
      : rkShortDate(isoDate.slice(0, RK_DATE_ISO_DAY_LENGTH)) + ' · ' + relativeText;
  }
  return rkShortDateDayText(parsedDate, shape, hasTime && shape !== 'date');
}

/**
 * Local calendar day of a date, the key of every list indexed by day (toISOString would give the
 * day before until 2 in the morning).
 * @param {Date} date
 * @returns {string} « 2026-12-23 »
 */
function rkIsoDay(date) {
  return rkShortDateFromInstant(date).slice(0, RK_DATE_ISO_DAY_LENGTH);
}

/**
 * Full name of a month the build wrote short, dotted or not.
 * @param {string|null} short « janv. », « janv », « mai »
 * @returns {string} « janvier », or the text as it came
 */
function rkMonthName(short) {
  const text = String(short || '').trim();
  const key = text.toLowerCase().replace('.', '');
  const index = RK_MONTHS_SHORT.findIndex((month) => month.replace('.', '') === key);
  return index < 0 ? text : RK_MONTHS[index];
}

/**
 * Title of a day in a list grouped by day, its nearness said when it helps.
 * @param {string|number|Date} instant
 * @returns {string} « Mercredi 23 décembre · aujourd’hui », « Lundi 7 décembre »
 */
function rkDayTitle(instant) {
  const near = rkShortDate(instant, 'rel');
  const title = rkShortDate(instant, 'jour');
  return near === 'aujourd’hui' || near === 'hier' ? title + ' · ' + near : title;
}

/**
 * When something happened or will, read after a verb: « vu à 14 h 05 », « vu hier à 9 h ».
 * @param {number|Date|null} instant timestamp or Date
 * @returns {string} « à 14 h 05 », « hier à 9 h », « demain à 9 h », « le lun. 7 déc. », or empty
 */
function rkWhen(instant) {
  if (!instant) return '';
  const near = rkShortDate(instant, 'rel');
  const clock = 'à ' + rkShortDate(instant, 'heure');
  if (near === 'aujourd’hui') return clock;
  if (near === 'hier' || near === 'demain') return near + ' ' + clock;
  return 'le ' + rkShortDate(instant, 'date');
}

/**
 * The same alone in its cell, where « à 14 h » would not say which day.
 * @param {number|Date|null} instant
 * @returns {string} « aujourd’hui à 14 h 05 », else as rkWhen
 */
function rkDayWhen(instant) {
  const when = rkWhen(instant);
  return when.startsWith('à ') ? 'aujourd’hui ' + when : when;
}

/**
 * The same for what is followed live: the last hour is counted in minutes.
 * @param {number|null} timestamp in seconds
 * @returns {string} « à l’instant », « il y a 7 min », else as rkWhen
 */
function rkAgo(timestamp) {
  if (!timestamp) return '';
  const elapsed = Date.now() / RK_DATE_MS_PER_SECOND - timestamp;
  if (elapsed < RK_SECONDS_PER_MINUTE) return 'à l’instant';
  if (elapsed < RK_SECONDS_PER_HOUR) return 'il y a ' + rkDuration(elapsed, { short: true });
  return rkWhen(timestamp);
}

/**
 * Clock time of a minute of the day, as a chart of the day counts them.
 * @param {number} minuteOfDay
 * @returns {string} « 19 h 51 », « 19 h »
 */
function rkClock(minuteOfDay) {
  const total = Math.round(minuteOfDay);
  return rkShortDateHourText(
    Math.floor(total / RK_MINUTES_PER_HOUR) % RK_HOURS_PER_DAY,
    total % RK_MINUTES_PER_HOUR
  );
}

/**
 * Two units of a length, the second one left out when it is zero, as a clock time on the hour.
 * @param {number} whole count of the first unit
 * @param {string} unit the first unit
 * @param {string} rest the second one, already written, empty for none
 * @returns {string}
 */
function rkDurationParts(whole, unit, rest) {
  return whole + RK_NBSP + unit + (rest ? RK_NBSP + rest : '');
}

/**
 * How long something lasts, the one way to write it: two units at most, never « 7 h 00 ».
 * @param {number|null} seconds
 * @param {{ precise?: boolean, days?: boolean, short?: boolean }} [options] `precise` keeps the
 *   seconds under an hour (a run of a routine), `days` counts them past 24 h (an uptime), `short`
 *   keeps the largest unit alone, rounded down (an age)
 * @returns {string} « 45 s », « 42 min », « 1 h 05 », « 7 h », « 3 min 20 », « 3 j 4 h »
 */
function rkDuration(seconds, { precise = false, days = false, short = false } = {}) {
  const exact = Math.max(0, seconds || 0);
  if (precise && exact > 0 && exact < RK_TENTHS_BELOW_SECONDS) {
    const tenths = Math.max(1, Math.round(exact * RK_TENTHS)) / RK_TENTHS;
    return String(tenths).replace('.', ',') + RK_NBSP + 's';
  }
  const total = Math.round(exact);
  if (total < RK_SECONDS_PER_MINUTE) return total + RK_NBSP + 's';
  const two = (amount) => (amount && !short ? String(amount).padStart(2, '0') : '');
  if (precise && total < RK_SECONDS_PER_HOUR)
    return rkDurationParts(
      Math.floor(total / RK_SECONDS_PER_MINUTE),
      'min',
      two(total % RK_SECONDS_PER_MINUTE)
    );
  const minutes = short
    ? Math.floor(total / RK_SECONDS_PER_MINUTE)
    : Math.round(total / RK_SECONDS_PER_MINUTE);
  if (minutes < RK_MINUTES_PER_HOUR) return minutes + RK_NBSP + 'min';
  const hours = Math.floor(minutes / RK_MINUTES_PER_HOUR);
  if ((days || short) && hours >= RK_HOURS_PER_DAY) {
    const left = hours % RK_HOURS_PER_DAY;
    return rkDurationParts(
      Math.floor(hours / RK_HOURS_PER_DAY),
      'j',
      left && !short ? left + RK_NBSP + 'h' : ''
    );
  }
  return rkDurationParts(hours, 'h', two(minutes % RK_MINUTES_PER_HOUR));
}

/**
 * A length counted in minutes, as most of the data is.
 * @param {number|null} minutes
 * @returns {string} « 45 min », « 1 h 05 », « 0 min », or empty when there is none
 */
function rkMinutes(minutes) {
  if (minutes == null) return '';
  const whole = Math.round(minutes);
  return whole ? rkDuration(whole * RK_SECONDS_PER_MINUTE) : '0' + RK_NBSP + 'min';
}

/**
 * « m:ss », the one format of paces, laps and tracks, so they read the same on every card.
 * @param {number|null} seconds empty counts as zero
 * @returns {string} « 5:07 »
 */
function rkMmss(seconds) {
  const total = Math.round(seconds || 0);
  return (
    Math.floor(total / RK_SECONDS_PER_MINUTE) +
    ':' +
    String(total % RK_SECONDS_PER_MINUTE).padStart(2, '0')
  );
}

/**
 * A race time, to the second: hours only when there are any.
 * @param {number|null} seconds
 * @returns {string} « 42:10 », « 1 h 05:30 »
 */
function rkChrono(seconds) {
  const total = Math.round(seconds || 0);
  const hours = Math.floor(total / RK_SECONDS_PER_HOUR);
  if (!hours) return rkMmss(total);
  return hours + RK_NBSP + 'h' + RK_NBSP + rkMmss(total % RK_SECONDS_PER_HOUR).padStart(5, '0');
}
