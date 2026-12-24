/** Builds the elements of the kit's screens, from the components of the page. Nothing a service sends is read as HTML. */

import { typeset } from './format.js';
import { ui } from './ui.js';

const NOTICE_MS = 4000;

function setProperty(node, key, value) {
  if (value === undefined || value === null || value === false) return;
  if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
  else if (key === 'value' || key === 'checked' || key === 'disabled') node[key] = value;
  else node.setAttribute(key, value === true ? '' : value);
}

/** An element with its attributes, listeners (`onclick`…) and children; empty children are skipped. */
export function el(tag, properties = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(properties)) setProperty(node, key, value);
  node.append(...children.flat(3).filter((child) => child || child === 0));
  return node;
}

/** A button. `kind` is `main` for the action of the screen, `plain` for the others. */
export const button = (label, onClick, { kind = 'plain', disabled = false } = {}) =>
  ui().rkButton(label, { primary: kind === 'main', disabled, onClick: () => onClick() });

/** A button that waits for its action: it is disabled meanwhile, and a failure is written next to it. */
export function actionButton(label, action, { kind = 'plain', busy = 'Un instant…' } = {}) {
  const message = el('p', { class: 'note', role: 'status', hidden: true });
  const say = (text, isFailure) => {
    message.classList.toggle('kit-failed', isFailure);
    message.textContent = text;
    message.hidden = !text;
  };
  const run = async () => {
    control.textContent = busy;
    say('', false);
    try {
      say(typeset((await action()) || ''), false);
    } catch (error) {
      say(sentence(error.message), true);
    }
    control.textContent = label;
  };
  const control = button(label, run, { kind });
  return { control, message };
}

/** The name of a server stays as it is written. */
const STARTS_WITH_HOST = /^[\w-]+(\.[\w-]+)+/;

/** A server's message as a sentence: capital letter and full stop. */
export function sentence(text) {
  if (!text) return '';
  const first = STARTS_WITH_HOST.test(text) ? text[0] : text[0].toUpperCase();
  const capital = typeset(first + text.slice(1));
  return /[.!?…]$/.test(capital) ? capital : `${capital}.`;
}

let noticeTimer = 0;

/** A short message at the bottom of the screen. */
export function notify(text) {
  const notice = document.getElementById('notice');
  notice.textContent = text;
  notice.classList.add('shown');
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => notice.classList.remove('shown'), NOTICE_MS);
}

/** A card of the page, with its title. */
export const card = (title, content, { halo = 'agenda', mark } = {}) =>
  ui().rkCard({ title, halo, mark, content: el('div', { class: 'kit-stack' }, content) });

const HEADER_PX = 130; // as `scroll-margin-top` in kit.css

/** Brings the top of a panel that has just changed under the header of the page, when it is out of sight. */
export function reveal(panel) {
  const { top } = panel.getBoundingClientRect();
  if (top < HEADER_PX || top > window.innerHeight / 2) panel.scrollIntoView({ block: 'start' });
}

/** Cards in two columns, in a single one on a phone. */
export const columns = (...sides) =>
  el(
    'div',
    { class: 'kit-columns' },
    sides.map((cards) => el('div', { class: 'kit-stack' }, cards)),
  );

/** Lines under each other. */
export const list = (rows) => el('ul', { class: 'rk-liste' }, rows);

/** One line. A failure is written in its own words under the title. */
export function row({ title, texts = [], failure = '', ...options }) {
  const words = [...texts.filter(Boolean).map((text) => el('small', {}, typeset(text)))];
  if (failure) words.push(el('small', { class: 'kit-failed' }, failure));
  return ui().rkListRow({ ...options, title: typeset(title), body: words });
}

export const actions = (...controls) => el('div', { class: 'kit-actions' }, controls);

/** A title inside a card. */
export const heading = (text) => el('h4', { class: 'kit-heading' }, typeset(text));

/** What is behind a line to open. */
export const folded = (label, ...content) =>
  el('details', {}, el('summary', {}, label), el('div', { class: 'kit-stack' }, content));
