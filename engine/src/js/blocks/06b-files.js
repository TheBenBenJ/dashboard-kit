const FILES_MAX_RESULTS = 30;
const FILES_LATEST = 6;
const FILES_FILTER_FROM = 10;
const FILES_MONTH_LENGTH = 7;
const FILES_ALL = 'tout';
const FILES_SOURCES = {
  icloud: { name: 'iCloud Drive', short: 'iCloud' },
  drive: { name: 'Google Drive', short: 'Google Drive' },
};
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
function renderFilesBlock() {
  return el('div', 'fi-source');
}
function filesFolderStyle(name) {
  const normalized = (name || '').normalize('NFC');
  const style = FILES_FOLDER_STYLES.find((entry) => entry.pattern.test(normalized));
  return style || { icon: 'papiers', color: '--rk-bleu' };
}
function filesFold(text) {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();
}
function filesCount(count) {
  return formatNumber(count) + ' fichier' + (count > 1 ? 's' : '');
}
function filesFolders(blocks) {
  return blocks.flatMap((block) =>
    (block.dossiers || []).map((folder) => ({
      source: block.source || 'icloud',
      name: folder.nom,
      files: folder.fichiers || [],
    }))
  );
}
function filesEntries(folders) {
  return folders.flatMap(({ files, name, source }) =>
    files.map((file) => ({ file, folder: name, source }))
  );
}
function filesMatching(entries, text) {
  const query = filesFold(text.trim());
  return entries.filter(({ file, folder }) =>
    filesFold([file.nom, file.chemin, folder].filter(Boolean).join(' ')).includes(query)
  );
}
function filesMoment(file) {
  return String(file.moment || file.modifie || '');
}
function filesLatest(entries) {
  return entries
    .slice()
    .sort((first, second) => filesMoment(second.file).localeCompare(filesMoment(first.file)))
    .slice(0, FILES_LATEST);
}
function filesDate(file) {
  const date = file.date_nom || file.modifie || '';
  return date.length > FILES_MONTH_LENGTH || !date
    ? rkShortDate(date)
    : rkShortDate(date + '-01', 'mois');
}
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
function filesCanOpen(file) {
  return Boolean(file.lien && (file.marque || /^https?:$/.test(location.protocol)));
}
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
function filesBuildPlacedRow(entry, date) {
  const note = entry.folder + ' · ' + filesSource(entry.source).short;
  return filesBuildRow(entry, { note, date });
}
function filesList(rows) {
  const list = el('ul', 'rk-liste');
  list.append(...rows);
  return list;
}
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
  cards.push(rkCard({ part: 'dossiers', title: 'Tes dossiers', side, content: pockets }));
  return cards;
}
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
