/** Dates, amounts and weather as a French reader expects them, in the person's own time zone. */

import { store } from './api.js';

const LOCALE = 'fr-FR';
const DAY_CHARS = 10; // YYYY-MM-DD

const zone = () => store.state?.preferences.timezone || undefined;

function formatted(date, options) {
  try {
    return new Intl.DateTimeFormat(LOCALE, { timeZone: zone(), ...options }).format(date);
  } catch {
    return new Intl.DateTimeFormat(LOCALE, options).format(date);
  }
}

export const capital = (text) => text[0].toUpperCase() + text.slice(1);

/** The day (YYYY-MM-DD) of a moment, where the person is. */
export function dayOf(moment) {
  if (typeof moment === 'string' && moment.length === DAY_CHARS) return moment;
  const options = { timeZone: zone(), year: 'numeric', month: '2-digit', day: '2-digit' };
  return new Intl.DateTimeFormat('sv-SE', options).format(new Date(moment));
}

export const today = () => dayOf(new Date());

/** A day moved by some days. */
export function addDays(day, count) {
  const date = new Date(`${day}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, DAY_CHARS);
}

const noon = (day) => new Date(`${day}T12:00:00Z`);
const inUtc = (day, options) =>
  new Intl.DateTimeFormat(LOCALE, { timeZone: 'UTC', ...options }).format(noon(day));

/** « Aujourd'hui », « Demain », « Hier », else « Lundi 4 janvier ». */
export function dayName(day) {
  const near = { [today()]: 'Aujourd’hui', [addDays(today(), 1)]: 'Demain' };
  near[addDays(today(), -1)] = 'Hier';
  return near[day] || capital(inUtc(day, { weekday: 'long', day: 'numeric', month: 'long' }));
}

export const shortDay = (day) =>
  day === today() ? 'Auj.' : capital(inUtc(day, { weekday: 'short' })).replace('.', '');

export const fullToday = () =>
  capital(formatted(new Date(), { weekday: 'long', day: 'numeric', month: 'long' }));

/** « 9 h 30 », « 18 h », from « 09:30 ». */
export function clock(text) {
  const [hours, minutes] = text.split(':');
  return `${Number(hours)}\u00a0h${minutes === '00' ? '' : `\u00a0${minutes}`}`;
}

/** The hour of a moment, where the person is. */
export const hour = (moment) =>
  clock(formatted(new Date(moment), { hour: 'numeric', minute: '2-digit' }));

/** When something came: the hour today, else the day. */
export function when(moment) {
  if (!moment) return '';
  const day = dayOf(moment);
  if (day === today()) return hour(moment);
  return day === addDays(today(), -1) ? 'Hier' : inUtc(day, { day: 'numeric', month: 'short' });
}

/** « aujourd’hui à 7 h 30 », « demain à 18 h », « lundi 4 janvier à 9 h »: a pass, gone or to come. */
export const moment = (text) => {
  const name = dayName(dayOf(text));
  return `${name[0].toLowerCase()}${name.slice(1)} à ${hour(text)}`;
};

export function euros(amount, { sign = false } = {}) {
  const options = { style: 'currency', currency: 'EUR', signDisplay: sign ? 'exceptZero' : 'auto' };
  return new Intl.NumberFormat(LOCALE, options).format(amount);
}

/** « 1 234,50 € », without cents when there are none. */
export const money = (amount) => {
  const options = { style: 'currency', currency: 'EUR', trailingZeroDisplay: 'stripIfInteger' };
  return new Intl.NumberFormat(LOCALE, options).format(amount);
};

/** « 3 mars 2024 ». */
export const longDay = (day) => inUtc(day, { day: 'numeric', month: 'long', year: 'numeric' });

export const degrees = (value) => `${Math.round(value)}°`;

export const plural = (count, one, many) => `${count}\u00a0${count > 1 ? many : one}`;

/** French typography, for the manifests and the AI: no line starts with « ? », nor with « h ». */
export const typeset = (text) =>
  text
    .replaceAll("'", '\u2019')
    .replace(/« /g, '«\u00a0')
    .replace(/ (?=[»:;?!€])/g, '\u00a0')
    .replace(/(\d) (?=(?:h|min|km)\b|%)/g, '$1\u00a0');
