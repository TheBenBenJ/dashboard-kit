/** The notes written in the page: the sheet of each one, and the form that adds or changes it. */

import { change, connectionsOf, provider } from './api.js';
import { actionButton, actions, button, el, notify } from './dom.js';
import { field } from './form.js';
import { typeset } from './format.js';
import { sheetPicture } from './looks.js';
import { ui } from './ui.js';

const CAPABILITY = 'notes';
const ADDRESS = '/notes';
const TEXT_ROWS = 10;
const BOX_HELP = 'Commence une ligne par un tiret pour en faire une case à cocher.';

/** The services the page may write in. */
const books = () =>
  connectionsOf(CAPABILITY).filter((item) => provider(item.provider).feed === 'written');

const openSheet = (title, subtitle, fill) =>
  ui().rkOpenSheetModal({
    title,
    subtitle,
    picture: sheetPicture(CAPABILITY),
    halo: CAPABILITY,
    fill: (area, close) => {
      const content = el('div', { class: 'kit-stack' });
      area.append(content);
      fill(content, close);
    },
  });

/** One gesture: it is sent, then the sheet closes and says what was done. */
const gesture = (label, close, { body, done, kind }) =>
  actionButton(
    label,
    async () => {
      await change(ADDRESS, body());
      close();
      notify(done);
    },
    { kind, busy: 'Enregistrement…' },
  );

/** A box of the sheet is ticked where it is. The page shows what is left first: `rank` is that of the note. */
function makeTickable(line, { note, item, rank }) {
  let isDone = item.c;
  const show = () => {
    line.setAttribute('aria-checked', String(isDone));
    line.classList.toggle('fait', isDone);
    line
      .querySelector('.nt-case')
      .replaceChildren(...(isDone ? [ui().createIcon('nt-coche')] : []));
  };
  const tick = async () => {
    isDone = !isDone;
    show();
    try {
      await change(ADDRESS, { action: 'tick', id: note.id, item: rank, done: isDone });
    } catch (error) {
      isDone = !isDone;
      show();
      notify(error.message);
    }
  };
  line.tabIndex = 0;
  line.setAttribute('role', 'checkbox');
  line.addEventListener('click', tick);
  line.addEventListener('keydown', (event) => {
    if (event.key !== ' ' && event.key !== 'Enter') return;
    event.preventDefault();
    tick();
  });
  show();
}

function tickable(content, note) {
  const items = (note.items || []).map((item, rank) => ({ note, item, rank }));
  const shown = [...items.filter(({ item }) => !item.c), ...items.filter(({ item }) => item.c)];
  content.querySelectorAll('.nt-cases li').forEach((line, place) => {
    makeTickable(line, shown[place]);
  });
}

/** What a note says, its boxes to tick, and what can be done with it. */
export function openNote(note) {
  const state = note.archive ? 'Archive' : note.epingle ? 'Épinglée' : '';
  openSheet(note.titre || 'Note', state, (area, close) => {
    const content = el('div', {});
    content.append(ui().noteRenderContent(note, true));
    tickable(content, note);
    const pin = gesture(note.epingle ? 'Ne plus épingler' : 'Épingler', close, {
      body: () => ({ action: 'pin', id: note.id, on: !note.epingle }),
      done: note.epingle ? 'Note rangée avec les autres.' : 'Note épinglée.',
    });
    const archive = gesture(note.archive ? 'Sortir de l’archive' : 'Archiver', close, {
      body: () => ({ action: 'archive', id: note.id, on: !note.archive }),
      done: note.archive ? 'Note sortie de l’archive.' : 'Note archivée.',
    });
    area.append(
      content,
      actions(
        button('Modifier', () => editNote(note), { kind: 'main' }),
        !note.archive && pin.control,
        archive.control,
      ),
      pin.message,
      archive.message,
    );
  });
}

function removal(note, close) {
  return actionButton('Supprimer', async () => {
    if (!window.confirm(typeset('Supprimer cette note ?'))) return;
    await change(ADDRESS, { action: 'remove', id: note.id });
    close();
    notify('Supprimée.');
  });
}

/** Adds a note, or changes one. */
export function editNote(note = null) {
  openSheet(note ? 'Modifier la note' : 'Nouvelle note', '', (area, close) => {
    const title = el('input', { id: 'note-title', value: note?.titre ?? '', autocomplete: 'off' });
    const text = el('textarea', { id: 'note-text', rows: TEXT_ROWS, value: note?.saisie ?? '' });
    const owners = books().map((item) => el('option', { value: item.id }, item.name));
    const book = el('select', { id: 'note-book' }, owners);
    const save = gesture('Enregistrer', close, {
      body: () => ({
        action: 'save',
        id: note?.id,
        list: book.value,
        note: { title: title.value, text: text.value },
      }),
      done: note ? 'Enregistrée.' : 'Note ajoutée.',
      kind: 'main',
    });
    const remove = note && removal(note, close);
    area.append(
      el(
        'div',
        { class: 'kit-fields' },
        field(title.id, 'Titre', title, { isOptional: true }),
        field(text.id, 'Texte', text, { help: BOX_HELP }),
        ...(!note && owners.length > 1 ? [field(book.id, 'Dans', book)] : []),
      ),
      ...[actions(save.control, remove?.control), save.message, remove?.message].filter(Boolean),
    );
  });
}
