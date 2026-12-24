/** The home page: one card per routine and per thing followed, in the order the person chose. */

import { change, connectionsOf, provider, store } from './api.js';
import { linesOf, ordered, spread } from './arrange.js';
import { actionButton, el } from './dom.js';
import { addDays, degrees, fullToday, plural, shortDay, today, typeset, when } from './format.js';
import { playsShown } from './music.js';
import {
  articleRow,
  card,
  data,
  dayBlock,
  empty,
  eventsByDay,
  figures,
  mailRow,
  operationRow,
  totals,
} from './screens.js';
import { skyIcon, skyName } from './weather.js';

const AGENDA_DAYS = 7;
const AGENDA_BLOCKS = 3;
const WEATHER = 'weather';

/** Whether two columns fit next to the menu. */
export const wide = window.matchMedia('(min-width: 1020px)');

const rowsShown = () => store.state.preferences.home_rows;

/** The title of a card, which opens its tab when there is one. */
const opens = (id, title) =>
  store.state.preferences.tabs.includes(id) ? el('a', { href: `#${id}` }, title) : title;

const forecastDay = (day) =>
  el(
    'li',
    {},
    el('span', {}, shortDay(day.day)),
    skyIcon(day.code),
    el('b', {}, degrees(day.high)),
    el('small', {}, degrees(day.low)),
  );

function weatherCard() {
  const weather = data(WEATHER);
  if (!weather) return null;
  const days = weather.days.filter((day) => day.day >= today());
  const now = el(
    'div',
    { class: 'now' },
    skyIcon(weather.code),
    el('strong', {}, degrees(weather.temperature)),
    el('span', {}, weather.place, el('small', {}, skyName(weather.code))),
  );
  const forecast = el('ol', { class: 'forecast' }, days.map(forecastDay));
  return card('', el('div', { class: 'weather' }, now, forecast));
}

function agendaCard() {
  const limit = addDays(today(), AGENDA_DAYS);
  const days = [...eventsByDay()].filter(([day]) => day <= limit).slice(0, AGENDA_BLOCKS);
  if (!days.length) return null;
  return card(
    opens('calendar', 'Agenda'),
    days.map(([day, events]) => dayBlock(day, events.slice(0, rowsShown()))),
  );
}

function mailCard() {
  const box = data('mail');
  if (!box?.mails.length) return null;
  return card(
    opens('mail', plural(box.unread, 'mail non lu', 'mails non lus')),
    el('ul', { class: 'rows' }, box.mails.slice(0, rowsShown()).map(mailRow)),
  );
}

function bankCard() {
  const bank = data('bank');
  if (!bank) return null;
  return card(
    opens('bank', 'Banque'),
    bank.accounts.length > 0 && figures(totals(bank.accounts)),
    el('ul', { class: 'rows' }, bank.transactions.slice(0, rowsShown()).map(operationRow)),
  );
}

function newsCard() {
  const articles = data('news')?.articles || [];
  if (!articles.length) return null;
  const rows = articles.slice(0, rowsShown()).map(articleRow);
  return card(opens('news', 'Actu'), el('ul', { class: 'articles short' }, rows));
}

function musicCard() {
  const plays = playsShown(rowsShown());
  return plays && card(opens('music', 'Musique'), plays);
}

/** What the AI wrote last for a routine, and the way to ask it again. */
function routineCard(routine, redraw) {
  if (!connectionsOf('ai').length) return null;
  const [last] = routine.runs;
  const isQuiet = last?.state === 'nothing';
  const run = actionButton(
    last ? 'Relancer' : 'Lancer',
    async () => {
      await change('/api/run', { id: routine.id });
      redraw();
    },
    { busy: 'L’IA écrit…' },
  );
  const written = isQuiet ? last.at : routine.written;
  if (routine.running) run.control.disabled = true;
  return card(
    routine.name,
    isQuiet && el('p', {}, 'Rien à signaler.'),
    routine.text && el('p', { class: 'summary' }, typeset(routine.text)),
    el(
      'div',
      { class: 'actions' },
      run.control,
      el('small', {}, routine.running ? 'L’IA écrit…' : when(written)),
    ),
    run.message,
  );
}

/** What an agent prepared and only the person can finish: a password, an authorisation. */
function toCompleteCard() {
  const { prepared } = store.state;
  if (!prepared.length) return null;
  const rows = prepared.map((item) =>
    el(
      'li',
      { class: 'row' },
      el(
        'div',
        {},
        el('strong', {}, item.name),
        el('small', {}, typeset(item.missing.join(', ') || provider(item.provider).name)),
      ),
    ),
  );
  const link = el('a', { class: 'button main', href: '#reglages' }, 'Compléter');
  return card(
    'À compléter',
    el('ul', { class: 'rows' }, rows),
    el('div', { class: 'actions' }, link),
  );
}

const CARDS = {
  weather: weatherCard,
  calendar: agendaCard,
  mail: mailCard,
  bank: bankCard,
  news: newsCard,
  music: musicCard,
};

/** Everything that can have a card, in the usual order. */
export function homeCards() {
  const label = (id) => store.state.capabilities.find((item) => item.id === id).label;
  const [first, ...others] = Object.keys(CARDS).map((id) => ({ id, label: label(id) }));
  return [first, ...store.state.routines.map(({ id, name }) => ({ id, label: name })), ...others];
}

/** The home page. `redraw` is called once a routine has passed. */
export function homeScreen(redraw) {
  const { name, home_order: order, home_hidden: hidden } = store.state.preferences;
  const known = homeCards().map((item) => item.id);
  const cards = ordered(known, order)
    .filter((id) => !hidden.includes(id))
    .map((id) => {
      const routine = store.state.routines.find((item) => item.id === id);
      return { id, node: routine ? routineCard(routine, redraw) : CARDS[id]() };
    })
    .filter((item) => item.node);
  const banner = cards[0]?.id === WEATHER ? cards.shift().node : null;
  const stacks = spread(
    [toCompleteCard(), ...cards.map((item) => item.node)].filter(Boolean),
    wide.matches,
    linesOf,
  )
    .filter((column) => column.length)
    .map((column) => el('div', { class: 'stack' }, column));
  return el(
    'div',
    { class: 'stack' },
    el(
      'header',
      { class: 'greeting' },
      el('h1', {}, name ? `Bonjour ${name}` : 'Bonjour'),
      el('p', {}, fullToday()),
    ),
    banner,
    stacks.length ? el('div', { class: 'columns' }, stacks) : !banner && empty('calendar'),
  );
}
