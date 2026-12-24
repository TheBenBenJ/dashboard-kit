/** The synchronisation: how often each service is read, all of them at a glance. */

import { capability, change, connectionsOf, provider, store } from './api.js';
import { actionButton, actions, button, el, heading, list, notify, row, sentence } from './dom.js';
import { pictureOf } from './looks.js';
import { history, Panel, passes } from './passes.js';
import { detailOf, rhythmSelect, scheduleForm } from './schedule.js';

/** The services that are read again and again: all of them, or those of one capability. A phone sends by itself. */
export const readServices = (only) =>
  store.state.capabilities
    .filter((item) => item.data && (!only || item.id === only))
    .flatMap((item) => connectionsOf(item.id))
    .filter((item) => !provider(item.provider).receives);

const NOTHING_TO_READ = 'Aucun service branché.';
const SENT_BY_ITSELF =
  'Ton téléphone envoie ses mesures lui-même : la fréquence se règle dans son app.';

const changeRhythm = (services, schedule) =>
  change('/api/schedule', { ids: services.map((item) => item.id), schedule });

function stateOf(item) {
  if (!item.authorised) return 'À autoriser dans Services.';
  return item.muted ? 'Coupé dans Services : il n’est pas relu.' : passes(item);
}

/** A field at the end of a line, with the look of those of the forms. */
const inLine = (select) => el('div', { class: 'rk-ch' }, select);

/** The rhythm of each service on its own line, and the whole form behind it. */
export class SyncPanel extends Panel {
  constructor(only = '') {
    super();
    this.only = only;
    this.show('list');
  }

  list() {
    const services = readServices(this.only);
    if (!services.length) {
      const isSent = this.only && connectionsOf(this.only).length > 0;
      return [el('p', { class: 'note' }, isSent ? SENT_BY_ITSELF : NOTHING_TO_READ)];
    }
    const rows = services.map((item) => this.serviceRow(item));
    if (services.length > 1) rows.unshift(this.togetherRow(services));
    const now = actionButton('Tout synchroniser', () => change('/api/refresh'), {
      busy: 'Synchronisation…',
    });
    return [list(rows), !this.only && actions(now.control), now.message];
  }

  async plan(services, schedule) {
    await changeRhythm(services, schedule).catch((error) => notify(error.message));
    this.show('list');
  }

  /** The same rhythm for all, or the one each service advises. */
  togetherRow(services) {
    const select = rhythmSelect({
      label: 'Fréquence de tous les services',
      onPick: (schedule) => this.plan(services, schedule),
    });
    return row({
      picture: 'refresh',
      title: 'Tous les services',
      texts: ['La même fréquence pour tous.'],
      trailing: inLine(select),
      className: 'kit-synced',
    });
  }

  serviceRow(item) {
    const { schedule, advised } = item;
    const { label } = capability(item.capability);
    const select = rhythmSelect({
      label: `Fréquence de ${item.name}`,
      schedule,
      advised,
      onPick: (values) => this.plan([item], { ...schedule, ...values }),
      onCompose: () => this.show('form', item),
    });
    return row({
      ...pictureOf(provider(item.provider)),
      title: item.name,
      texts: [label, detailOf(schedule, advised), stateOf(item)],
      failure: item.error && !item.muted ? sentence(item.error) : '',
      trailing: inLine(select),
      onOpen: () => this.show('form', item),
      className: 'kit-synced',
    });
  }

  form(item) {
    const schedule = structuredClone(item.schedule);
    const save = actionButton(
      'Enregistrer',
      async () => {
        await changeRhythm([item], schedule);
        this.back('Enregistré.');
      },
      { kind: 'main' },
    );
    const now = actionButton(
      'Synchroniser maintenant',
      async () => {
        await change('/api/run', { id: item.id });
        return 'C’est fait.';
      },
      { busy: 'Synchronisation…' },
    );
    return [
      heading(item.name),
      scheduleForm(schedule),
      actions(
        save.control,
        now.control,
        button('Retour', () => this.back()),
      ),
      save.message,
      now.message,
      history(item.runs),
    ];
  }
}
