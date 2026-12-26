const REMOTE_HOME_PART = 'maison';
const REMOTE_ROOMS_TITLE = 'Tes pièces';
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
