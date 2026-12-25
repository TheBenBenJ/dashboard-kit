/* The notes screen: the exported wall, whose notes come from the services, or are written here. */

/** A note written here opens with what changes it; the others are only read. */
function kitOpenNote(note) {
  if (note.saisie === undefined) openNoteModal(note);
  else KIT.openNote(note);
}

/** The wall asks for its notes by itself; the bar has what adds one, and the menu that says where they come from. */
BLOCK_RENDERERS.notes = (block) => {
  const screen = renderNotesBlock(block);
  const bar = screen.querySelector('.nt-barre');
  if (block.ecriture)
    bar.append(rkButton('Nouvelle note', { primary: block.vide, onClick: () => KIT.editNote() }));
  bar.append(rkBuildKebab('notes', 'tes notes'));
  if (block.vide) screen.append(rkEmptyState('Tu n’as pas encore de note.'));
  return screen;
};

/** The forms of the exported page: the kit has its own (`web/js/notes.js`). */
function openWrittenNote() {}
function openNoteForm() {}
