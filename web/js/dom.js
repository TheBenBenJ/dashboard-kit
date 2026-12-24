/** Builds the page's elements. Texts always go through text nodes: nothing a service sends is read as HTML. */

import { typeset } from './format.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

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

/** A filled pictogram from its path, in the current colour. */
export function icon(path, label = '') {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  if (label) {
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', label);
  } else svg.setAttribute('aria-hidden', 'true');
  const shape = document.createElementNS(SVG_NS, 'path');
  shape.setAttribute('d', path);
  svg.append(shape);
  return svg;
}

/** A button. `kind` is `main` for the action of the screen, `plain` for the others, `link` for a discreet one. */
export function button(label, onclick, { kind = 'plain', disabled = false } = {}) {
  return el('button', { type: 'button', class: `button ${kind}`, onclick, disabled }, label);
}

/** A button that waits for its action: it is disabled meanwhile, and a failure is written next to it. */
export function actionButton(label, action, { kind = 'plain', busy = 'Un instant…' } = {}) {
  const message = el('p', { class: 'message', role: 'status' });
  const control = button(
    label,
    async () => {
      control.disabled = true;
      control.textContent = busy;
      message.className = 'message';
      message.textContent = '';
      try {
        message.textContent = (await action()) || '';
      } catch (error) {
        message.className = 'message failed';
        message.textContent = sentence(error.message);
      }
      control.disabled = false;
      control.textContent = label;
    },
    { kind },
  );
  return { control, message };
}

/** A server's message as a sentence: capital letter and full stop. */
export function sentence(text) {
  if (!text) return '';
  const capital = typeset(text[0].toUpperCase() + text.slice(1));
  return /[.!?…]$/.test(capital) ? capital : `${capital}.`;
}

let noticeTimer = 0;

/** A short message at the bottom of the screen. */
export function notify(text) {
  const notice = document.getElementById('notice');
  notice.textContent = text;
  notice.classList.add('shown');
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => notice.classList.remove('shown'), 4000);
}

/** Two columns side by side, one under the other on a phone; an empty one leaves its place to the other. */
export function columns(...sides) {
  const filled = sides.map((cards) => cards.filter(Boolean)).filter((cards) => cards.length);
  return el(
    'div',
    { class: 'columns' },
    filled.map((cards) => el('div', { class: 'stack' }, cards)),
  );
}
