/* The notes screen: the wall of the program, whose notes come from the services, or are written here. */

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

/** A note written here opens with what changes it (`web/js/notes.js`); the others are only read. */
const openWrittenNote = (note) => KIT.openNote(note);
function openNoteForm() {}

/** The folder of a note, unless it is pinned or put away. */
const noteStatus = (note) => (note.archive ? 'Archive' : note.epingle ? 'Épinglée' : note.dossier);

/** The server only gives addresses of applications it knows: « obsidian: » opens one. */
const noteAddress = (note) => note.lien;
