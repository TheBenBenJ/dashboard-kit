/*
 * Layout of Télécommande > Maison: the scenes as large coloured tiles, every room in one card with
 * the PC under it, the batteries beside. The long list of batteries faces both cards, so that
 * neither column ends on a void. The blocks keep reading their data by themselves
 * (05-home-control.js); only their frames move.
 */
const REMOTE_HOME_PART = 'maison';
const REMOTE_ROOMS_TITLE = 'Tes pièces';

/**
 * Lays out the cards of the home; the page stays as it was when its block is missing.
 * @param {HTMLElement} section - the `.diapo` of Télécommande, its blocks already framed
 * @returns {void}
 */
function remoteOverview(section) {
  const wrapper = (type) => section.querySelector(':scope > .bloc[data-type="' + type + '"]');
  const frame = (type) => section.querySelector(':scope > .bloc[data-type="' + type + '"] > *');
  const rooms = frame('maison');
  if (!rooms) return;
  const page = el('div', 'tl-page');
  const grid = el('div', 'tl-grille');
  const column = el('div', 'tl-colonne');
  page.dataset.partie = REMOTE_HOME_PART;
  section.insertBefore(page, wrapper('maison'));
  const scenes = rooms.querySelector('.tl-scenes');
  if (scenes) page.appendChild(scenes);
  const title = rooms.querySelector('.rk-cadre-t > b');
  if (title) title.textContent = REMOTE_ROOMS_TITLE;
  rooms.classList.add('rk-halo');
  column.appendChild(rooms);
  grid.appendChild(column);
  [
    { type: 'mode_jeu', parent: column },
    { type: 'batteries', parent: grid },
  ].forEach(({ type, parent }) => {
    const card = frame(type);
    if (!card) return;
    card.classList.add('rk-halo');
    parent.appendChild(card);
  });
  page.appendChild(grid);
  ['maison', 'batteries', 'mode_jeu'].forEach((type) => {
    if (wrapper(type)) wrapper(type).remove();
  });
}
