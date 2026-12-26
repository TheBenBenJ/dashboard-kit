/*
 * Fichiers: one search and one source switch, the shortcuts as sheets of paper, what arrived last,
 * then every folder of iCloud Drive and Google Drive as a coloured pocket that opens in a sheet.
 * Exports: layoutFiles(section, theme, wrappers), called by core/04-ranketta.js once the blocks are
 * in the page, and renderFilesBlock for 00-registry.js. Depends on 01c-budget.js (cards).
 */
/** Results shown at once: beyond, a longer query is faster than scrolling. */
const FILES_MAX_RESULTS = 30;
/** Files of « Derniers arrivés ». */
const FILES_LATEST = 6;
/** Files from which the sheet of a folder gets its own filter. */
const FILES_FILTER_FROM = 10;
/** Length of « 2026-12 », a date without its day. */
const FILES_MONTH_LENGTH = 7;
const FILES_ALL = 'tout';
/** The sources, by the `source` of their block (none for iCloud Drive). */
const FILES_SOURCES = {
  icloud: { name: 'iCloud Drive', short: 'iCloud' },
  drive: { name: 'Google Drive', short: 'Google Drive' },
};
/**
 * How a source is named: the two known here, or the drive the person named themselves.
 * @param {string} key - `source` of its block
 * @returns {{ name: string, short: string }}
 */
function filesSource(key) {
  return FILES_SOURCES[key] || { name: key, short: key };
}
const FILES_FOLDER_STYLES = [
  { pattern: /santé|médic/i, icon: 'sante', color: '--d-coeur' },
  { pattern: /finance|banque|impôt/i, icon: 'finances', color: '--rk-vert' },
  { pattern: /identit/i, icon: 'rk-bouclier', color: '--rk-c-cyan' },
  { pattern: /assur|véhicule|voiture/i, icon: 'voiture', color: '--rk-c-indigo' },
  { pattern: /travail|freelance|compta/i, icon: 'freelance', color: '--rk-bleu' },
  { pattern: /sport|loisir/i, icon: 'activite', color: '--rk-c-orange' },
  { pattern: /à trier|trier/i, icon: 'a-traiter', color: '--rk-ambre-p' },
  { pattern: /administratif/i, icon: 'papiers', color: '--rk-c-violet' },
  { pattern: /capture|photo/i, icon: 'rk-etoile', color: '--rk-c-rose' },
  { pattern: /download|preview|pièce/i, icon: 'rk-colis', color: '--rk-c-ardoise' },
];

/**
 * The block of a source draws nothing by itself: layoutFiles gathers the sources in one screen.
 * @returns {HTMLElement}
 */
function renderFilesBlock() {
  return el('div', 'fi-source');
}

/**
 * The picture and colour of a folder, from the words of its name; a plain blue folder otherwise.
 * @param {string} name
 * @returns {{ icon: string, color: string }}
 */
function filesFolderStyle(name) {
  const normalized = (name || '').normalize('NFC');
  const style = FILES_FOLDER_STYLES.find((entry) => entry.pattern.test(normalized));
  return style || { icon: 'papiers', color: '--rk-bleu' };
}

/**
 * Lowercases and strips accents so « impot » matches « impôt ».
 * @param {string} text
 * @returns {string}
 */
function filesFold(text) {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();
}

/**
 * « 38 fichiers », « 1 fichier ».
 * @param {number} count
 * @returns {string}
 */
function filesCount(count) {
  return formatNumber(count) + ' fichier' + (count > 1 ? 's' : '');
}

/**
 * Every folder of the sources, each with the key of its source.
 * @param {Array<Object>} blocks - the `papiers` blocks
 * @returns {Array<{ source: string, name: string, files: Array<Object> }>}
 */
function filesFolders(blocks) {
  return blocks.flatMap((block) =>
    (block.dossiers || []).map((folder) => ({
      source: block.source || 'icloud',
      name: folder.nom,
      files: folder.fichiers || [],
    }))
  );
}

/**
 * The files of some folders, each with its folder and source, which a row then names.
 * @param {Array<Object>} folders - see filesFolders
 * @returns {Array<{ file: Object, folder: string, source: string }>}
 */
function filesEntries(folders) {
  return folders.flatMap(({ files, name, source }) =>
    files.map((file) => ({ file, folder: name, source }))
  );
}

/**
 * The files whose name, path or folder contains the text.
 * @param {Array<Object>} entries - see filesEntries
 * @param {string} text - as typed
 * @returns {Array<Object>}
 */
function filesMatching(entries, text) {
  const query = filesFold(text.trim());
  return entries.filter(({ file, folder }) =>
    filesFold([file.nom, file.chemin, folder].filter(Boolean).join(' ')).includes(query)
  );
}

/**
 * When a file was changed: to the second when its source says it, else the day.
 * @param {Object} file
 * @returns {string}
 */
function filesMoment(file) {
  return String(file.moment || file.modifie || '');
}

/**
 * The files changed last, all folders together.
 * @param {Array<Object>} entries - see filesEntries
 * @returns {Array<Object>}
 */
function filesLatest(entries) {
  return entries
    .slice()
    .sort((first, second) => filesMoment(second.file).localeCompare(filesMoment(first.file)))
    .slice(0, FILES_LATEST);
}

/**
 * The date of a document: the one in its name (« 2026-09 » reads « septembre »), else its last
 * change.
 * @param {Object} file
 * @returns {string}
 */
function filesDate(file) {
  const date = file.date_nom || file.modifie || '';
  return date.length > FILES_MONTH_LENGTH || !date
    ? rkShortDate(date)
    : rkShortDate(date + '-01', 'mois');
}

/**
 * Puts the picture of a file in its box: the product's logo (Google Docs, Sheets…), the logo of
 * who issued it, else a sheet or an image.
 * @param {HTMLElement} box
 * @param {Object} file
 * @param {string} [label] - the name of the shortcut, which may name the brand
 * @returns {void}
 */
function filesPaintPicture(box, file, label) {
  box.textContent = '';
  box.appendChild(createIcon(file.type === 'image' ? 'image' : 'fichier'));
  if (!file.marque) {
    if (file.type !== 'image')
      rkApplyBrandBadge(box, [file.emetteur, file.nom, label].filter(Boolean).join(' '));
    return;
  }
  const fallback = box.firstChild;
  const logo = el('img');
  logo.alt = '';
  logo.loading = 'lazy';
  logo.referrerPolicy = 'no-referrer';
  logo.src = file.marque;
  logo.onerror = () => {
    box.classList.remove('rk-a-logo');
    logo.replaceWith(fallback);
  };
  box.classList.add('rk-a-logo');
  fallback.replaceWith(logo);
}

/**
 * Whether a file opens from here: a Google document always does, a local one only when the page
 * comes from the server, and one without an address never.
 * @param {Object} file
 * @returns {boolean}
 */
function filesCanOpen(file) {
  return Boolean(file.lien && (file.marque || /^https?:$/.test(location.protocol)));
}

/**
 * The row of a file, which opens it.
 * @param {{ file: Object, folder: string, source: string }} entry
 * @param {{ note: string, date: string }} texts - under the title, and on the right
 * @returns {HTMLElement}
 */
function filesBuildRow({ file }, { note, date }) {
  const row = rkListRow({
    picture: 'fichier',
    title: file.titre || file.nom,
    subtitle: note,
    trailing: el('span', 'fi-date', date),
    onOpen: filesCanOpen(file) ? () => window.open(file.lien, '_blank', 'noopener') : null,
  });
  filesPaintPicture(row.querySelector('.rk-li-pic'), file);
  row.title = [file.nom, file.taille].filter(Boolean).join(' · ');
  return row;
}

/**
 * A row that says where the file is: search results and last arrivals mix every folder.
 * @param {{ file: Object, folder: string, source: string }} entry
 * @param {string} date
 * @returns {HTMLElement}
 */
function filesBuildPlacedRow(entry, date) {
  const note = entry.folder + ' · ' + filesSource(entry.source).short;
  return filesBuildRow(entry, { note, date });
}

/**
 * A list of rows.
 * @param {Array<HTMLElement>} rows
 * @returns {HTMLElement}
 */
function filesList(rows) {
  const list = el('ul', 'rk-liste');
  list.append(...rows);
  return list;
}

/**
 * Opens a folder: its files, most recent first, with a filter when they are many.
 * @param {{ source: string, name: string, files: Array<Object> }} folder
 * @returns {void}
 */
function filesOpenFolder(folder) {
  const entries = filesEntries([folder]);
  rkOpenSheetModal({
    title: folder.name,
    subtitle: filesSource(folder.source).name + ' · ' + filesCount(entries.length),
    className: 'fi-fiche',
    fill: (body) => {
      const area = el('div');
      const draw = (query) => {
        const shown = filesMatching(entries, query);
        const rows = shown.map((entry) => {
          const { emetteur, chemin } = entry.file;
          const path = chemin === folder.name ? '' : chemin;
          const note = [emetteur, path].filter(Boolean).join(' · ');
          return filesBuildRow(entry, { note, date: filesDate(entry.file) });
        });
        area.replaceChildren(
          rows.length ? filesList(rows) : rkEmptyState('Aucun fichier ne correspond.')
        );
      };
      if (entries.length > FILES_FILTER_FROM)
        body.appendChild(rkSearchField({ label: 'Filtrer ce dossier', onInput: draw }));
      body.appendChild(area);
      draw('');
    },
  });
}

/**
 * A shortcut as a sheet of paper with its corner folded.
 * @param {Object} file - a pinned file, `libelle` being the name of the shortcut
 * @returns {HTMLElement} a link when the file can be opened
 */
function filesBuildShortcut(file) {
  const linked = filesCanOpen(file);
  const sheet = el(linked ? 'a' : 'div', 'fi-page');
  if (linked) {
    sheet.href = file.lien;
    sheet.target = '_blank';
    sheet.rel = 'noopener';
  }
  sheet.title = file.nom;
  const picture = el('i');
  filesPaintPicture(picture, file, file.libelle);
  const text = el('span');
  text.append(el('b', null, file.libelle || file.titre), el('small', null, filesDate(file)));
  sheet.append(picture, text);
  return sheet;
}

/**
 * A folder as a pocket of its colour.
 * @param {{ source: string, name: string, files: Array<Object> }} folder
 * @param {boolean} named - whether to say which drive it is on (several are shown)
 * @returns {HTMLElement}
 */
function filesBuildPocket(folder, named) {
  const { icon, color } = filesFolderStyle(folder.name);
  const pocket = el('button', 'fi-pochette');
  pocket.type = 'button';
  pocket.style.setProperty('--fi-c', 'var(' + color + ')');
  pocket.appendChild(createIcon(icon));
  const text = el('span');
  const count = folder.files.length;
  const note =
    named && folder.source !== 'icloud'
      ? formatNumber(count) + ' · ' + filesSource(folder.source).short.replace(/ /g, '\u00a0')
      : filesCount(count);
  text.append(el('b', null, folder.name), el('small', null, note));
  pocket.appendChild(text);
  pocket.onclick = () => {
    filesOpenFolder(folder);
  };
  return pocket;
}

/**
 * The cards of the chosen source: shortcuts, last arrivals, folders.
 * @param {{ blocks: Array<Object>, folders: Array<Object>, entries: Array<Object>,
 *   named: boolean }} shown
 * @returns {Array<HTMLElement>}
 */
function filesBuildCards({ blocks, folders, entries, named }) {
  const pinned = blocks.flatMap((block) => block.epingles || []);
  const cards = [];
  if (pinned.length) {
    const grid = el('div', 'fi-pages');
    grid.append(...pinned.map(filesBuildShortcut));
    cards.push(
      rkCard({ part: 'raccourcis', title: 'À portée de main', noMenu: true, content: grid })
    );
  }
  const latest = filesLatest(entries).map((entry) =>
    filesBuildPlacedRow(entry, rkShortDate(entry.file.modifie))
  );
  cards.push(
    rkCard({
      part: 'recents',
      title: 'Derniers arrivés',
      noMenu: true,
      content: filesList(latest),
    })
  );
  const pockets = el('div', 'fi-pochettes');
  pockets.append(...folders.map((folder) => filesBuildPocket(folder, named)));
  const side = filesCount(entries.length);
  // the settings of the screen are about its folders: one ⋯, there
  cards.push(rkCard({ part: 'dossiers', title: 'Tes dossiers', side, content: pockets }));
  return cards;
}

/**
 * The results of a search, in place of the cards.
 * @param {Array<Object>} entries - see filesEntries
 * @param {string} query - as typed
 * @returns {HTMLElement}
 */
function filesBuildResults(entries, query) {
  const found = filesMatching(entries, query);
  const title = found.length
    ? formatNumber(found.length) + ' résultat' + (found.length > 1 ? 's' : '')
    : 'Aucun fichier ne correspond';
  const shown = found.slice(0, FILES_MAX_RESULTS);
  const side = found.length > shown.length ? 'les ' + shown.length + ' premiers' : '';
  const rows = shown.map((entry) => filesBuildPlacedRow(entry, filesDate(entry.file)));
  return rkCard({
    part: 'resultats',
    title,
    side,
    noMenu: true,
    content: rows.length ? filesList(rows) : null,
  });
}

/**
 * Lays out the Fichiers screen in place of its blocks.
 * @param {HTMLElement} section - the `.diapo` of the theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 * @returns {void}
 */
function layoutFiles(section, theme, wrappers) {
  const sources = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => wrapper && block.type === 'papiers');
  if (!sources.length) return;
  const page = el('div', 'fi-ecran');
  const bar = el('div', 'fi-barre');
  const body = el('div', 'fi-grille');
  const state = { source: FILES_ALL, query: '' };
  const draw = () => {
    const blocks = sources
      .map(({ block }) => block)
      .filter(({ source }) => [FILES_ALL, source || 'icloud'].includes(state.source));
    const folders = filesFolders(blocks);
    const entries = filesEntries(folders);
    body.replaceChildren(
      ...(state.query.trim()
        ? [filesBuildResults(entries, state.query)]
        : filesBuildCards({ blocks, folders, entries, named: blocks.length > 1 }))
    );
  };
  const total = filesEntries(filesFolders(sources.map(({ block }) => block))).length;
  bar.appendChild(
    rkSearchField({
      label: 'Chercher parmi ' + filesCount(total),
      onInput: (query) => {
        state.query = query;
        draw();
      },
    })
  );
  if (sources.length > 1) {
    const choices = sources.map(({ block }) => {
      const value = block.source || 'icloud';
      return { value, label: filesSource(value).short };
    });
    const choose = (value) => {
      state.source = value;
      draw();
    };
    const items = [{ value: FILES_ALL, label: 'Tout' }, ...choices];
    bar.appendChild(rkMiniSegments(items, FILES_ALL, choose, { label: 'Où chercher' }));
  }
  draw();
  page.append(bar, body);
  section.insertBefore(page, sources[0].wrapper);
  sources.forEach(({ wrapper }) => {
    wrapper.remove();
  });
}
