/* The files screen: that of the program, whose sources are the services the person plugged in. */

/** The picture and colour of a folder, from the words of its name. */
const FILES_FOLDER_STYLES = [
  { pattern: /partagé/i, icon: 'tk-moi', color: '--rk-c-cyan' },
  { pattern: /photo|image|capture|vidéo/i, icon: 'image', color: '--rk-c-rose' },
  { pattern: /musique|audio/i, icon: 'musique', color: '--rk-c-violet' },
  { pattern: /santé|médic|ordonnance/i, icon: 'sante', color: '--d-coeur' },
  { pattern: /banque|impôt|finance|facture|budget|compta/i, icon: 'budget', color: '--rk-vert' },
  {
    pattern: /identit|administratif|contrat|assurance/i,
    icon: 'rk-bouclier',
    color: '--rk-c-violet',
  },
  { pattern: /travail|projet|école|cours|étude/i, icon: 'agenda', color: '--rk-bleu' },
  { pattern: /voyage|vacances|sport|loisir/i, icon: 'activite', color: '--rk-c-orange' },
  { pattern: /télécharge|download|trier|scan/i, icon: 'rk-colis', color: '--rk-c-ardoise' },
];

/** How many services the screen shows files of. */
let kitFilesSources = 0;

/** The logo of the service of a document (Google Docs…) or of the company it names, else a sheet or an image. */
function filesPaintPicture(box, file, label) {
  const isImage = file.type === 'image';
  box.replaceChildren(createIcon(isImage ? 'image' : 'fichier'));
  const words = [file.nom, label].filter(Boolean).join(' ');
  if (!isImage) rkApplyBrandBadge(box, words, { domain: file.marque });
}

/** The page knows the day of a file; the hour tells which one came last. */
function filesLatest(entries) {
  return [...entries]
    .sort((one, other) => other.file.moment.localeCompare(one.file.moment))
    .slice(0, FILES_LATEST);
}

/** Where a file is; which service has it is said only when there are several. */
function filesBuildPlacedRow(entry, date) {
  const isOnlyOne = kitFilesSources < 2;
  const note = isOnlyOne ? entry.folder : `${entry.folder} · ${entry.source}`;
  return filesBuildRow(entry, { note, date });
}

function filesCanOpen(file) {
  return Boolean(file.lien);
}

/** A search or another source draws the cards again: the menu of the folders comes back with them. */
function kitLayoutFiles(section, theme, wrappers) {
  kitFilesSources = theme.blocs.filter(({ type }) => type === 'papiers').length;
  layoutFiles(section, theme, wrappers);
  const cards = section.querySelector('.fi-grille');
  if (!cards) return;
  new MutationObserver(() => rkRenderContextPanel(section)).observe(cards, { childList: true });
}
