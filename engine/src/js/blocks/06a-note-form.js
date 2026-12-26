/* The notes written from the page, in a list kept around the program (`core/given_notes.py`): the
   sheet of one with its boxes to tick, and the form that adds, changes or removes it. The notes
   of Keep are only read, and nothing here is shown for them. */
const NOTE_FORM_ROWS = 10;
const NOTE_BOX_HELP = 'Commence une ligne par un tiret pour en faire une case à cocher.';
/** Reads the wall again; set by the block that shows it. */
let noteReadAgain = () => {};

/**
 * Sends one change; the sheet closes and the wall is read again.
 * @param {object} change
 * @param {HTMLElement} statusEl
 * @param {{ stays?: boolean, onError?: function(): void }} [options] - `stays`: the sheet stays open
 * @returns {void}
 */
function noteSend(change, statusEl, { stays, onError } = {}) {
  rkPostJson({
    url: '/notes',
    body: change,
    statusEl,
    onSuccess: () => {
      statusEl.textContent = '';
      if (!stays) document.getElementById('rk-lecteur')?.__close?.();
      noteReadAgain();
    },
    onError,
  });
}

/**
 * Makes a box of the sheet tick where it is.
 * @param {HTMLElement} line
 * @param {{ note: object, item: { c: boolean }, rank: number, statusEl: HTMLElement }} box - `rank`
 *   is its place in the note: the sheet shows what is left first
 * @returns {void}
 */
function noteMakeTickable(line, { note, item, rank, statusEl }) {
  const show = () => {
    line.setAttribute('aria-checked', String(item.c));
    line.classList.toggle('fait', item.c);
    line.querySelector('.nt-case').replaceChildren(...(item.c ? [createIcon('nt-coche')] : []));
  };
  const toggle = () => {
    item.c = !item.c;
    show();
  };
  rkMakeFocusableAction(line, () => {
    toggle();
    const change = { action: 'tick', id: note.id, item: rank, done: item.c };
    noteSend(change, statusEl, { stays: true, onError: toggle });
  });
  line.setAttribute('role', 'checkbox');
  show();
}

/**
 * The gestures of a note, at the bottom of its sheet.
 * @param {object} note
 * @param {HTMLElement} statusEl
 * @returns {DocumentFragment}
 */
function noteFooter(note, statusEl) {
  const footer = document.createDocumentFragment();
  const toggle = (label, action, isOn) =>
    rkButton(label, {
      onClick: () => noteSend({ action, id: note.id, on: !isOn }, statusEl),
    });
  if (!note.archive)
    footer.appendChild(toggle(note.epingle ? 'Ne plus épingler' : 'Épingler', 'pin', note.epingle));
  footer.append(
    toggle(note.archive ? 'Sortir de l’archive' : 'Archiver', 'archive', note.archive),
    rkButton('Modifier', { primary: true, onClick: () => openNoteForm(note) })
  );
  return footer;
}

/**
 * Opens a note that can be changed from here.
 * @param {object} note - note as sent by GET /notes, with `saisie`
 * @returns {void}
 */
function openWrittenNote(note) {
  const statusEl = el('span', 'st');
  rkOpenSheetModal({
    title: note.titre || 'Note',
    subtitle: note.archive ? 'Archive' : note.epingle ? 'Épinglée' : '',
    footer: noteFooter(note, statusEl),
    fill: (panel) => {
      panel.append(noteRenderContent(note, true), statusEl);
      const boxes = (note.items || []).map((item, rank) => ({ note, item, rank, statusEl }));
      const shown = [...boxes.filter(({ item }) => !item.c), ...boxes.filter(({ item }) => item.c)];
      panel.querySelectorAll('.nt-cases li').forEach((line, place) => {
        noteMakeTickable(line, shown[place]);
      });
    },
  });
}

/**
 * Opens the form.
 * @param {object|null} note - the note to change, null to add one
 * @param {Array<{ id: string, nom: string }>} [lists] - the lists a new note can go in
 * @returns {void}
 */
function openNoteForm(note, lists = []) {
  const title = Object.assign(el('input'), { type: 'text', autocomplete: 'off' });
  const text = Object.assign(el('textarea'), { rows: NOTE_FORM_ROWS });
  const choices = lists.map((list) => ({ value: list.id, label: list.nom }));
  const list = choices.length > 1 ? rkFormSelect(choices, choices[0].value) : null;
  const statusEl = el('span', 'st');
  const form = el('form', 'rk-form');
  title.value = note?.titre || '';
  text.value = note?.saisie || '';
  form.id = 'rk-note-form';
  const textField = rkFormField('Texte', text, NOTE_BOX_HELP);
  textField.classList.add('rk-form-wide');
  form.append(rkFormField('Titre (facultatif)', title));
  if (list) form.appendChild(rkFormField('Dans', list));
  form.append(textField, statusEl);
  form.onsubmit = (event) => {
    event.preventDefault();
    noteSend(
      {
        action: 'save',
        id: note?.id,
        list: list?.value || lists[0]?.id,
        note: { title: title.value, text: text.value },
      },
      statusEl
    );
  };
  const footer = document.createDocumentFragment();
  if (note)
    footer.appendChild(rkRemoveButton(() => noteSend({ action: 'remove', id: note.id }, statusEl)));
  const save = rkButton('Enregistrer', { primary: true, type: 'submit' });
  save.setAttribute('form', form.id);
  footer.appendChild(save);
  rkOpenSheetModal({
    title: note ? 'Modifier la note' : 'Nouvelle note',
    subtitle: '',
    fill: (area) => area.appendChild(form),
    footer,
  });
}
