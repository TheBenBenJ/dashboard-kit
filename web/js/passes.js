/** What passes by itself, a reading or a routine: when it did, when it will, and the panel that shows it. */

import { store } from './api.js';
import { el, folded, list, notify, reveal, row } from './dom.js';
import { capital, dayOf, hour, moment, today, typeset } from './format.js';

const STATES = { done: 'Fait', nothing: 'Rien à signaler', failed: 'Échec' };

const near = (text) => (dayOf(text) === today() ? hour(text) : moment(text));

/** When an item last passed and when it will again. */
export function passes(item) {
  if (item.running) return 'En cours…';
  const [last] = item.runs;
  const isNow = item.next && Date.parse(item.next) <= Date.now();
  const coming = isNow ? 'dans un instant' : item.next && near(item.next);
  return [
    last && `Dernier\u00a0: ${near(last.at)}.`,
    coming && !store.state.preferences.paused && `Prochain\u00a0: ${coming}.`,
  ]
    .filter(Boolean)
    .join(' ');
}

/** The last passes, behind a line to open. */
export function history(runs) {
  if (!runs.length) return null;
  const rows = runs.map((run) => {
    const isFailed = run.state === 'failed';
    return row({
      title: capital(moment(run.at)),
      texts: [isFailed ? '' : STATES[run.state]],
      failure: isFailed ? typeset([STATES.failed, run.detail].filter(Boolean).join(' : ')) : '',
      trailing: el('small', {}, `${Math.max(1, Math.round(run.seconds))}\u00a0s`),
    });
  });
  return folded('Derniers passages', list(rows));
}

/** A panel that shows either its list or one form; the screen is not drawn again while a form is open. */
export class Panel {
  constructor() {
    this.node = el('div', { class: 'kit-stack' });
  }

  show(view, detail) {
    this.node.toggleAttribute('data-open', view !== 'list');
    this.node.replaceChildren(...this[view](detail).filter(Boolean));
    reveal(this.node);
  }

  back(text) {
    if (text) notify(text);
    this.show('list');
  }
}
