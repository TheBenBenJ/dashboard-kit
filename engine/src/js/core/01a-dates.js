const RK_DAYS_SHORT = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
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
const RK_TENTHS_BELOW_SECONDS = 10;
const RK_TENTHS = 10;
const RK_NBSP = '\u00a0';
const RK_DATE_SECONDS_TIMESTAMP_LIMIT = 1e11;
const RK_DATE_MS_PER_SECOND = 1000;
const RK_DATE_MS_PER_DAY = 864e5;
const RK_DATE_ISO_DAY_LENGTH = 10;
const RK_DATE_ISO_MINUTE_LENGTH = 16;
const RK_DATE_MONTHS_FROM_DAYS = 45;
const RK_DATE_YEARS_FROM_DAYS = 730;
const RK_DATE_DAYS_PER_MONTH = 30.44;
const RK_DATE_DAYS_PER_YEAR = 365.25;
function rkShortDateFromInstant(instant) {
  const date =
    typeof instant === 'number'
      ? new Date(
          instant < RK_DATE_SECONDS_TIMESTAMP_LIMIT ? instant * RK_DATE_MS_PER_SECOND : instant
        )
      : instant;
  if (isNaN(date)) return '';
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
function rkShortDateParse(isoDate, hasTime) {
  if (!hasTime) return new Date(isoDate.slice(0, RK_DATE_ISO_DAY_LENGTH) + 'T12:00:00');
  return new Date(
    /[Zz]|[+-]\d{2}:?\d{2}$/.test(isoDate) ? isoDate : isoDate.slice(0, RK_DATE_ISO_MINUTE_LENGTH)
  );
}
function rkShortDateHourText(hours, minutes) {
  return +hours + RK_NBSP + 'h' + (+minutes ? RK_NBSP + ('0' + +minutes).slice(-2) : '');
}
function rkShortDateYearText(date) {
  return date.getFullYear() !== new Date().getFullYear() ? RK_NBSP + date.getFullYear() : '';
}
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
function rkShortDate(isoDate, shape) {
  if (isoDate == null || isoDate === '') return '';
  if (typeof isoDate === 'number' || isoDate instanceof Date) {
    isoDate = rkShortDateFromInstant(isoDate);
    if (!isoDate) return '';
  }
  isoDate = String(isoDate);
  const match = /^\d{1,2}:\d{2}/.test(isoDate) ? isoDate.match(/^(\d{1,2}):(\d{2})/) : null;
  const hasTime = /T\d{2}:\d{2}/.test(isoDate);
  const parsedDate = match ? null : rkShortDateParse(isoDate, hasTime);
  if (parsedDate && isNaN(parsedDate)) return '';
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
function rkIsoDay(date) {
  return rkShortDateFromInstant(date).slice(0, RK_DATE_ISO_DAY_LENGTH);
}
function rkMonthName(short) {
  const text = String(short || '').trim();
  const key = text.toLowerCase().replace('.', '');
  const index = RK_MONTHS_SHORT.findIndex((month) => month.replace('.', '') === key);
  return index < 0 ? text : RK_MONTHS[index];
}
function rkDayTitle(instant) {
  const near = rkShortDate(instant, 'rel');
  const title = rkShortDate(instant, 'jour');
  return near === 'aujourd’hui' || near === 'hier' ? title + ' · ' + near : title;
}
function rkWhen(instant) {
  if (!instant) return '';
  const near = rkShortDate(instant, 'rel');
  const clock = 'à ' + rkShortDate(instant, 'heure');
  if (near === 'aujourd’hui') return clock;
  if (near === 'hier' || near === 'demain') return near + ' ' + clock;
  return 'le ' + rkShortDate(instant, 'date');
}
function rkDayWhen(instant) {
  const when = rkWhen(instant);
  return when.startsWith('à ') ? 'aujourd’hui ' + when : when;
}
function rkAgo(timestamp) {
  if (!timestamp) return '';
  const elapsed = Date.now() / RK_DATE_MS_PER_SECOND - timestamp;
  if (elapsed < RK_SECONDS_PER_MINUTE) return 'à l’instant';
  if (elapsed < RK_SECONDS_PER_HOUR) return 'il y a ' + rkDuration(elapsed, { short: true });
  return rkWhen(timestamp);
}
function rkClock(minuteOfDay) {
  const total = Math.round(minuteOfDay);
  return rkShortDateHourText(
    Math.floor(total / RK_MINUTES_PER_HOUR) % RK_HOURS_PER_DAY,
    total % RK_MINUTES_PER_HOUR
  );
}
function rkDurationParts(whole, unit, rest) {
  return whole + RK_NBSP + unit + (rest ? RK_NBSP + rest : '');
}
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
function rkMinutes(minutes) {
  if (minutes == null) return '';
  const whole = Math.round(minutes);
  return whole ? rkDuration(whole * RK_SECONDS_PER_MINUTE) : '0' + RK_NBSP + 'min';
}
function rkMmss(seconds) {
  const total = Math.round(seconds || 0);
  return (
    Math.floor(total / RK_SECONDS_PER_MINUTE) +
    ':' +
    String(total % RK_SECONDS_PER_MINUTE).padStart(2, '0')
  );
}
function rkChrono(seconds) {
  const total = Math.round(seconds || 0);
  const hours = Math.floor(total / RK_SECONDS_PER_HOUR);
  if (!hours) return rkMmss(total);
  return hours + RK_NBSP + 'h' + RK_NBSP + rkMmss(total % RK_SECONDS_PER_HOUR).padStart(5, '0');
}
