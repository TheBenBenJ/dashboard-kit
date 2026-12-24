/** The tabs. Each one reads the data of a capability; none of them knows which service it comes from. */

import { change, connectionsOf, store } from './api.js';
import { actionButton, el } from './dom.js';
import {
  addDays,
  dayName,
  dayOf,
  degrees,
  euros,
  fullToday,
  hour,
  plural,
  shortDay,
  today,
  when,
} from './format.js';
import { skyIcon, skyName } from './weather.js';

const HOME_ROWS = 5;
const AGENDA_DAYS_SHOWN = 21;
const CATEGORIES_SHOWN = 8;
const KINDS = { current: 'Comptes courants', savings: 'Épargne', debt: 'Crédits' };

const data = (id) => store.state.data[id];

function card(title, ...content) {
  return el('section', { class: 'card' }, title && el('h2', {}, title), content);
}

/** What a tab says while it has nothing to show, and where to go. */
function empty(id) {
  const [connection] = connectionsOf(id);
  const text = connection ? 'Rien à afficher pour l’instant.' : 'Aucun service branché.';
  const link = el('a', { class: 'button plain', href: '#reglages' }, 'Ouvrir les réglages');
  return card('', el('p', {}, text), el('div', { class: 'actions' }, link));
}

/* ---- agenda ---- */

/** Days are written YYYY-MM-DD: their alphabetical order is the order of time. */
const latest = (...days) => days.sort().at(-1);

/** The days an event covers, from today on; the end of a whole day is excluded. */
function eventDays(event) {
  const first = dayOf(event.start);
  // An evening that ends at midnight does not touch the next day.
  const last = event.all_day ? addDays(event.end, -1) : dayOf(new Date(event.end).getTime() - 1);
  const days = [];
  for (let day = latest(first, today()); day <= latest(first, last); day = addDays(day, 1))
    days.push(day);
  return days;
}

function eventsByDay() {
  const days = new Map();
  for (const event of data('calendar')?.events || [])
    for (const day of eventDays(event)) days.set(day, [...(days.get(day) || []), event]);
  return new Map([...days].sort(([a], [b]) => a.localeCompare(b)));
}

function eventRow(event, day) {
  const starts = !event.all_day && dayOf(event.start) === day;
  return el(
    'li',
    { class: 'row event' },
    el('time', {}, starts ? hour(event.start) : 'Journée'),
    el('div', {}, el('strong', {}, event.title), event.place && el('small', {}, event.place)),
    el('small', {}, event.calendar),
  );
}

const dayBlock = (day, events) =>
  el(
    'div',
    { class: 'day' },
    el('h3', {}, dayName(day)),
    el(
      'ul',
      { class: 'rows' },
      events.map((event) => eventRow(event, day)),
    ),
  );

export function calendarScreen() {
  const last = addDays(today(), AGENDA_DAYS_SHOWN);
  const days = [...eventsByDay()].filter(([day]) => day <= last);
  if (!days.length) return empty('calendar');
  return card(
    '',
    days.map(([day, events]) => dayBlock(day, events)),
  );
}

/* ---- mails ---- */

const mailRow = (mail) =>
  el(
    'li',
    { class: 'row' },
    el('div', {}, el('strong', {}, mail.sender), el('span', {}, mail.subject)),
    el('time', {}, when(mail.received)),
  );

export function mailScreen() {
  const mails = data('mail');
  if (!mails) return empty('mail');
  if (!mails.unread) return card('', el('p', {}, 'Tout est lu.'));
  return card(
    plural(mails.unread, 'mail non lu', 'mails non lus'),
    el('ul', { class: 'rows' }, mails.mails.map(mailRow)),
  );
}

/* ---- bank ---- */

function totals(accounts) {
  return Object.entries(KINDS)
    .map(([kind, label]) => [label, accounts.filter((account) => account.kind === kind)])
    .filter(([, found]) => found.length)
    .map(([label, found]) => [label, found.reduce((sum, account) => sum + account.balance, 0)]);
}

const figures = (pairs) =>
  el(
    'dl',
    { class: 'figures' },
    pairs.map(([label, value]) => el('div', {}, el('dt', {}, label), el('dd', {}, euros(value)))),
  );

const accountRow = (account) =>
  el(
    'li',
    { class: 'row' },
    el(
      'div',
      {},
      el('strong', {}, account.name),
      account.bank !== account.name && el('small', {}, account.bank),
    ),
    el('b', {}, euros(account.balance)),
  );

const operationRow = (operation) =>
  el(
    'li',
    { class: 'row' },
    el(
      'div',
      {},
      el('strong', {}, operation.label),
      el('small', {}, operation.category || operation.account),
    ),
    el('b', { class: operation.amount > 0 ? 'gain' : '' }, euros(operation.amount, { sign: true })),
  );

function spendingCard(transactions) {
  const month = today().slice(0, 7);
  const sums = new Map();
  for (const { day, amount, category } of transactions)
    if (day.startsWith(month) && amount < 0)
      sums.set(
        category || 'Sans catégorie',
        (sums.get(category || 'Sans catégorie') || 0) - amount,
      );
  const sorted = [...sums].sort(([, a], [, b]) => b - a);
  if (!sorted.length) return null;
  const total = sorted.reduce((sum, [, value]) => sum + value, 0);
  const bars = sorted
    .slice(0, CATEGORIES_SHOWN)
    .map(([label, value]) =>
      el(
        'li',
        {},
        el('span', {}, label),
        el('b', {}, euros(value)),
        el('i', { style: `width:${(value / sorted[0][1]) * 100}%` }),
      ),
    );
  return card('Dépenses du mois', figures([['Total', total]]), el('ul', { class: 'bars' }, bars));
}

function operationsCard(transactions) {
  if (!transactions.length) return null;
  const days = [...new Set(transactions.map((operation) => operation.day))];
  const blocks = days.map((day) =>
    el(
      'div',
      { class: 'day' },
      el('h3', {}, dayName(day)),
      el(
        'ul',
        { class: 'rows' },
        transactions.filter((item) => item.day === day).map(operationRow),
      ),
    ),
  );
  return card('Opérations', blocks);
}

export function bankScreen() {
  const bank = data('bank');
  if (!bank) return empty('bank');
  const accounts =
    bank.accounts.length > 0 &&
    card(
      `Comptes${bank.balances_day ? `, ${dayName(bank.balances_day).toLowerCase()}` : ''}`,
      figures(totals(bank.accounts)),
      el('ul', { class: 'rows' }, bank.accounts.map(accountRow)),
    );
  const side = [accounts, spendingCard(bank.transactions)].filter(Boolean);
  return el('div', { class: 'columns' }, side, operationsCard(bank.transactions));
}

/* ---- news ---- */

const articleRow = (article) =>
  el(
    'li',
    {},
    el(
      'a',
      { class: 'article', href: article.url, target: '_blank', rel: 'noopener noreferrer' },
      el('strong', {}, article.title),
      article.summary && el('span', {}, article.summary),
      el('small', {}, [article.source, when(article.published)].filter(Boolean).join(' · ')),
    ),
  );

export function newsScreen() {
  const articles = data('news')?.articles || [];
  if (!articles.length) return empty('news');
  return el('ul', { class: 'articles' }, articles.map(articleRow));
}

/* ---- home ---- */

function weatherCard() {
  const weather = data('weather');
  if (!weather) return null;
  const days = weather.days.filter((day) => day.day >= today());
  return card(
    '',
    el(
      'div',
      { class: 'weather' },
      el(
        'div',
        { class: 'now' },
        skyIcon(weather.code),
        el('strong', {}, degrees(weather.temperature)),
        el('span', {}, weather.place, el('small', {}, skyName(weather.code))),
      ),
      el(
        'ol',
        { class: 'forecast' },
        days.map((day) =>
          el(
            'li',
            {},
            el('span', {}, shortDay(day.day)),
            skyIcon(day.code),
            el('b', {}, degrees(day.high)),
            el('small', {}, degrees(day.low)),
          ),
        ),
      ),
    ),
  );
}

function summaryCard(redraw) {
  if (!connectionsOf('ai').length) return null;
  const { text, written } = store.state.summary;
  const write = actionButton(
    text ? 'Réécrire' : 'Résumer ma journée',
    async () => {
      await change('/api/summary');
      redraw();
    },
    { busy: 'L’IA lit ta journée…' },
  );
  return card(
    'En bref',
    text && el('p', { class: 'summary' }, text),
    el('div', { class: 'actions' }, write.control, written && el('small', {}, when(written))),
    write.message,
  );
}

function homeCard(id, title, rows, list = 'rows') {
  if (!rows.length || !store.state.preferences.tabs.includes(id)) return null;
  return card(el('a', { href: `#${id}` }, title), el('ul', { class: list }, rows));
}

function agendaCard() {
  const days = [...eventsByDay()].filter(([day]) => day <= addDays(today(), 7)).slice(0, 3);
  if (!days.length || !store.state.preferences.tabs.includes('calendar')) return null;
  return card(
    el('a', { href: '#calendar' }, 'Agenda'),
    days.map(([day, events]) => dayBlock(day, events.slice(0, HOME_ROWS))),
  );
}

function bankCard() {
  const bank = data('bank');
  if (!bank || !store.state.preferences.tabs.includes('bank')) return null;
  return card(
    el('a', { href: '#bank' }, 'Banque'),
    bank.accounts.length > 0 && figures(totals(bank.accounts)),
    el('ul', { class: 'rows' }, bank.transactions.slice(0, HOME_ROWS).map(operationRow)),
  );
}

export function homeScreen(redraw) {
  const { name } = store.state.preferences;
  const mails = data('mail');
  const cards = [
    summaryCard(redraw),
    agendaCard(),
    bankCard(),
    homeCard(
      'mail',
      plural(mails?.unread || 0, 'mail non lu', 'mails non lus'),
      (mails?.mails || []).slice(0, HOME_ROWS).map(mailRow),
    ),
    homeCard(
      'news',
      'Actu',
      (data('news')?.articles || []).slice(0, HOME_ROWS).map(articleRow),
      'articles short',
    ),
  ].filter(Boolean);
  const greeting = el(
    'header',
    { class: 'greeting' },
    el('h1', {}, name ? `Bonjour ${name}` : 'Bonjour'),
    el('p', {}, fullToday()),
  );
  const nothing = !cards.length && !weatherCard();
  return el(
    'div',
    { class: 'stack wide' },
    greeting,
    weatherCard(),
    nothing ? empty('calendar') : el('div', { class: 'columns' }, cards),
  );
}
