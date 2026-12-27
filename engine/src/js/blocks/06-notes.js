/*
 * Notes block: a read-only copy of Google Keep, or the notes plugged in around the program, read
 * live from GET /notes. Nothing of it is in the published page. Exports: renderNotesBlock(block), used by 00-registry.js.
 * Depends on: 00-dom-utils.js, 02-components.js, car formatting (04-car.js), 06a-note-form.js
 * (a note written from the page).
 */

/* A sensitive note (codes, passwords) arrives without its content: the « Afficher » button fetches
   it from GET /notes/<id>, and it leaves the screen again after NOTE_REVEAL_MS, so it is not left
   open on a shared screen. */
const NOTE_REVEAL_MS = 60000;
/* Checklist items shown on a tile before the rest is folded into "+ N autres". */
const NOTE_PREVIEW_ITEMS = 8;
/* Column count of the masonry wall follows the window width (CSS pixels). */
const NOTE_WIDE_WINDOW_PX = 1280;
const NOTE_MEDIUM_WINDOW_PX = 760;
/* Characters per line used to estimate a note's height, for a 2-column and a wider layout. */
const NOTE_CHARS_PER_LINE_NARROW = 20;
const NOTE_CHARS_PER_LINE_WIDE = 34;
/* Height estimates, in lines. */
const NOTE_TITLE_CHARS_RATIO = 0.75;
const NOTE_IMAGE_LINES = 8;
const NOTE_LINK_LINES = 3;
const NOTE_SENSITIVE_LINES = 5;
const NOTE_TEXT_MAX_LINES = 16;
const NOTE_CHECKLIST_MAX_LINES = 8;
const NOTE_CARD_BASE_LINES = 2;
/* Masonry column counts for a wide, a medium and a narrow window. */
const NOTE_WIDE_COLUMNS = 4;
const NOTE_MEDIUM_COLUMNS = 3;
const NOTE_NARROW_COLUMNS = 2;

/**
 * Lower-cases a text and removes its accents, so that a search matches « été » with « ete ».
 * @param {string | null | undefined} text
 * @returns {string}
 */
function noteFlattenText(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase();
}

/**
 * Appends a text to a node, turning every web address into a link that does not open the tile.
 * @param {HTMLElement} parent
 * @param {string} text
 * @returns {HTMLElement} the parent, for chaining
 */
function noteFormatText(parent, text) {
  String(text)
    .split(/(https?:\/\/[^\s<>"']+)/)
    .forEach((segment, position) => {
      // odd indexes of a split with a capturing group are the captured addresses
      if (!(position % 2)) {
        if (segment) parent.appendChild(document.createTextNode(segment));
        return;
      }
      const anchor = el('a', null, segment);
      anchor.href = segment;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      anchor.onclick = (event) => {
        event.stopPropagation();
      };
      parent.appendChild(anchor);
    });
  return parent;
}

/**
 * Appends the checklist of a note: unchecked items (the first eight on a tile), the count of the
 * hidden ones and, on a tile, the count of the checked ones.
 * @param {DocumentFragment} fragment
 * @param {object} note - note as sent by GET /notes
 * @param {boolean} whole - true for the full sheet, false for the tile preview
 * @returns {void}
 */
function noteAppendChecklist(fragment, note, whole) {
  const list = el('ul', 'nt-cases');
  const unchecked = note.items.filter((entry) => !entry.c);
  const checked = note.items.filter((entry) => entry.c);
  const hiddenCount = whole ? 0 : unchecked.length - NOTE_PREVIEW_ITEMS;
  unchecked
    .slice(0, whole ? unchecked.length : NOTE_PREVIEW_ITEMS)
    .concat(whole ? checked : [])
    .forEach((entry) => {
      const item = el('li', entry.c ? 'fait' : null);
      const box = el('i', 'nt-case');
      if (entry.c) box.appendChild(createIcon('nt-coche'));
      item.appendChild(box);
      item.appendChild(noteFormatText(el('span'), entry.t));
      list.appendChild(item);
    });
  fragment.appendChild(list);
  if (hiddenCount > 0)
    fragment.appendChild(
      el('small', 'nt-plus', '+ ' + hiddenCount + ' autre' + (hiddenCount > 1 ? 's' : ''))
    );
  if (!whole && checked.length)
    fragment.appendChild(
      el(
        'small',
        'nt-plus',
        checked.length +
          ' élément' +
          (checked.length > 1 ? 's' : '') +
          ' terminé' +
          (checked.length > 1 ? 's' : '')
      )
    );
}

/**
 * Builds the link of a note, showing its title and its host.
 * @param {{ url: string, titre?: string }} entry - a link of the note
 * @returns {HTMLElement|null} null when the address is not a safe URL
 */
function noteBuildLink(entry) {
  const href = safeUrl(entry.url);
  let host = '';
  if (!href) return null;
  try {
    host = new URL(href).hostname.replace(/^www\./, '');
  } catch {
    // keep the empty host: the link is still shown with its title
  }
  const anchor = el('a', 'nt-lien');
  anchor.href = href;
  anchor.target = '_blank';
  anchor.rel = 'noopener noreferrer';
  anchor.onclick = (event) => {
    event.stopPropagation();
  };
  anchor.appendChild(el('b', null, entry.titre || host));
  if (entry.titre) anchor.appendChild(el('small', null, host));
  return anchor;
}

/**
 * Builds the body of a note: images, text, checklist and links. The tile shows the start only, like
 * Keep; the sheet shows everything.
 * @param {object} note - note as sent by GET /notes
 * @param {boolean} whole - true for the full sheet, false for the tile preview
 * @returns {DocumentFragment}
 */
function noteRenderContent(note, whole) {
  const fragment = document.createDocumentFragment();
  (note.images || []).forEach((src) => {
    const image = el('img', 'nt-img');
    image.src = src;
    image.alt = '';
    fragment.appendChild(image);
  });
  if (note.texte)
    fragment.appendChild(
      noteFormatText(el('div', 'nt-texte' + (whole ? '' : ' court')), note.texte)
    );
  if (note.items) noteAppendChecklist(fragment, note, whole);
  (note.liens || []).forEach((entry) => {
    const anchor = noteBuildLink(entry);
    if (anchor) fragment.appendChild(anchor);
  });
  return fragment;
}

/** What is said of a note under its title. */
function noteStatus(note) {
  return note.archive ? 'Archive' : note.epingle ? 'Épinglée' : '';
}

/** Where a note opens in the application it was written in. */
function noteAddress(note) {
  return safeUrl(note.lien);
}

/**
 * Opens the full note in a sheet, with its dates and a link back to where it was written.
 * @param {object} note - note as sent by GET /notes
 * @returns {void}
 */
function openNoteModal(note) {
  if (note.saisie !== undefined) return openWrittenNote(note);
  const keepUrl = noteAddress(note);
  rkOpenSheetModal({
    title: note.titre || 'Note',
    subtitle: noteStatus(note),
    footer: keepUrl
      ? rkButton('Ouvrir dans ' + (note.source || 'Keep'), {
          href: keepUrl,
          target: '_blank',
        })
      : null,
    fill: (panel) => {
      panel.appendChild(noteRenderContent(note, true));
      rkSheetRows(panel, [
        { label: 'Modifiée le', value: carFormatDate(note.maj) },
        { label: 'Créée le', value: note.cree && carFormatDate(note.cree) },
        { label: 'Dossier', value: note.dossier },
      ]);
    },
  });
}

/**
 * Draws a note tile: its title and either its content, a « Afficher » button (sensitive note not
 * yet fetched) or a « Masquer » button (sensitive note shown).
 * @param {{ note: object, tile: HTMLElement, revealed: object|null, timer: number|null }} state
 * @returns {void}
 */
function noteDrawTile(state) {
  const { note, tile } = state;
  tile.textContent = '';
  if (note.titre) tile.appendChild(el('b', 'nt-titre', note.titre));
  if (note.sensible && !state.revealed) {
    const masked = el('div', 'nt-masque');
    masked.appendChild(createIcon('vt-cadenas'));
    masked.appendChild(el('span', null, '••••••••'));
    tile.appendChild(masked);
    tile.appendChild(
      rkButton('Afficher', {
        onClick: (button, event) => {
          event.stopPropagation();
          noteRevealTile(state);
        },
      })
    );
    return;
  }
  const source = state.revealed || note;
  const empty =
    !note.titre && !source.texte && !(source.items || []).length && !(source.images || []).length;
  tile.appendChild(empty ? el('small', 'nt-plus', 'Note vide') : noteRenderContent(source, false));
  if (state.revealed)
    tile.appendChild(
      rkButton('Masquer', {
        onClick: (button, event) => {
          event.stopPropagation();
          noteHideTile(state);
        },
      })
    );
}

/**
 * Hides a revealed sensitive note again.
 * @param {object} state - see noteDrawTile
 * @returns {void}
 */
function noteHideTile(state) {
  state.revealed = null;
  clearTimeout(state.timer);
  noteDrawTile(state);
}

/**
 * Fetches the content of a sensitive note and shows it until NOTE_REVEAL_MS has passed.
 * @param {object} state - see noteDrawTile
 * @returns {void}
 */
function noteRevealTile(state) {
  const button = state.tile.querySelector('.rk-btn');
  button.disabled = true;
  fetch('/notes/' + encodeURIComponent(state.note.id), {
    cache: 'no-store',
    headers: { 'X-Dashboard': '1' },
  })
    .then((response) => {
      if (!response.ok) throw response.status;
      return response.json();
    })
    .then((data) => {
      state.revealed = data;
      state.timer = setTimeout(() => {
        noteHideTile(state);
      }, NOTE_REVEAL_MS);
      noteDrawTile(state);
    })
    .catch(() => {
      button.disabled = false;
      button.textContent = 'Échec';
    });
}

/**
 * Builds one note tile. A sensitive note shows a « Afficher » button until its content is fetched;
 * the tile then carries a timer that hides it again.
 * @param {object} note - note as sent by GET /notes
 * @returns {HTMLElement}
 */
function noteRenderTile(note) {
  const state = { note, tile: el('article', 'nt-carte'), revealed: null, timer: null };
  const { tile } = state;
  tile.tabIndex = 0;
  tile.setAttribute('role', 'button');
  const activate = () => {
    if (note.sensible && !state.revealed) noteRevealTile(state);
    else openNoteModal(state.revealed || note);
  };
  tile.onclick = activate;
  tile.onkeydown = (event) => {
    if (event.target === tile && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      activate();
    }
  };
  noteDrawTile(state);
  return tile;
}

/**
 * Number of masonry columns for the current window width.
 * @returns {number}
 */
function noteColumnCount() {
  const width = window.innerWidth;
  if (width >= NOTE_WIDE_WINDOW_PX) return NOTE_WIDE_COLUMNS;
  if (width >= NOTE_MEDIUM_WINDOW_PX) return NOTE_MEDIUM_COLUMNS;
  return NOTE_NARROW_COLUMNS;
}

/**
 * Estimates a note's height in lines. The section lays itself out while hidden, so nothing can be
 * measured: each note goes into the shortest column, like the masonry wall of Keep.
 * @param {object} note - note as sent by GET /notes
 * @param {number} cols - number of columns on screen
 * @returns {number} estimated height, in lines
 */
function noteEstimateHeight(note, cols) {
  const charsPerLine =
    cols === NOTE_NARROW_COLUMNS ? NOTE_CHARS_PER_LINE_NARROW : NOTE_CHARS_PER_LINE_WIDE;
  let height = note.titre
    ? Math.ceil(note.titre.length / (charsPerLine * NOTE_TITLE_CHARS_RATIO)) + 1
    : 0;
  if (note.sensible) return height + NOTE_SENSITIVE_LINES;
  height += (note.images || []).length * NOTE_IMAGE_LINES;
  if (note.texte)
    height += Math.min(
      NOTE_TEXT_MAX_LINES,
      note.texte
        .split('\n')
        .reduce(
          (sum, paragraph) => sum + Math.max(1, Math.ceil(paragraph.length / charsPerLine)),
          0
        )
    );
  if (note.items)
    height += Math.min(NOTE_CHECKLIST_MAX_LINES, note.items.filter((entry) => !entry.c).length) + 1;
  return height + (note.liens || []).length * NOTE_LINK_LINES + NOTE_CARD_BASE_LINES;
}

/**
 * Lays notes out in a masonry wall: each note goes into the shortest column.
 * @param {object[]} matching - notes to show, in order
 * @returns {HTMLElement}
 */
function noteRenderMasonry(matching) {
  const cols = noteColumnCount();
  const wall = el('div', 'nt-mur');
  const heights = [];
  let column;
  for (column = 0; column < cols; column++) {
    wall.appendChild(el('div', 'nt-col'));
    heights.push(0);
  }
  matching.forEach((note) => {
    column = heights.indexOf(Math.min.apply(null, heights));
    wall.children[column].appendChild(noteRenderTile(note));
    heights[column] += noteEstimateHeight(note, cols);
  });
  return wall;
}

/**
 * The card of the pinned notes, above the wall.
 * @param {object[]} pinned - notes to show, in order
 * @returns {HTMLElement}
 */
function noteBuildPinned(pinned) {
  return rkCard({
    part: 'epingles',
    title: 'Épinglées',
    noMenu: true,
    content: pinned.map(noteRenderTile),
  });
}

/**
 * Whether a note belongs to the selected segment (regular notes, sensitive vault or archive).
 * @param {object} note - note entry from GET /notes
 * @param {string} view - 'notes' | 'coffre' | 'archive'
 * @param {boolean} hasQuery - search includes active sensitive notes so matches are never hidden
 * @returns {boolean}
 */
function noteMatchesView(note, view, hasQuery) {
  if (view === 'archive') return Boolean(note.archive);
  if (view === 'coffre') return !note.archive && Boolean(note.sensible);
  return !note.archive && (hasQuery || !note.sensible);
}

/**
 * Redraws the notes wall from the notes, the search text and the notes / vault / archive switch.
 * @param {{ notes: object[], view: string, field: HTMLInputElement, segments: HTMLElement,
 *   body: HTMLElement }} state - the block's elements and what it shows
 * @returns {void}
 */
function noteDrawWall(state) {
  const { notes, view, field, segments, body } = state;
  segments.update(view);
  body.textContent = '';
  const query = noteFlattenText(field.value).trim();
  const matching = notes.filter(
    (note) =>
      noteMatchesView(note, view, Boolean(query)) &&
      (!query ||
        noteFlattenText(
          [note.titre, note.texte].concat((note.items || []).map((entry) => entry.t)).join(' ')
        ).indexOf(query) >= 0)
  );
  const pinned = matching.filter((note) => note.epingle);
  const others = matching.filter((note) => !note.epingle);
  if (!matching.length) {
    if (notes.length) body.appendChild(rkEmptyState('Aucune note.'));
    return;
  }
  if (pinned.length && view === 'notes') {
    body.appendChild(noteBuildPinned(pinned));
    if (others.length) body.appendChild(noteRenderMasonry(others));
  } else body.appendChild(noteRenderMasonry(matching));
}

/**
 * Rebuilds the segmented control with the live count of sensitive notes in the vault.
 * @param {object} state - block state
 * @param {() => void} draw - wall redraw callback
 * @returns {void}
 */
function noteSyncSegments(state, draw) {
  const vaultCount = state.notes.filter((note) => !note.archive && note.sensible).length;
  const items = [{ value: 'notes', label: 'Notes' }];
  if (vaultCount) items.push({ value: 'coffre', label: 'Coffre-fort · ' + vaultCount });
  items.push({ value: 'archive', label: 'Archive' });
  if (state.view === 'coffre' && !vaultCount) state.view = 'notes';
  state.segments.textContent = '';
  rkMiniSegments(
    items,
    state.view,
    (value) => {
      state.view = value;
      draw();
    },
    { into: state.segments, label: 'Notes, coffre-fort ou archive' }
  );
}

/**
 * Fills the toolbar: search field, notes / vault / archive switch and the reading date.
 * @param {{ state: object, bar: HTMLElement, readAt: HTMLElement, draw: () => void }} options
 * @returns {void}
 */
function noteFillBar(options) {
  const { state, bar, readAt, draw } = options;
  const { field, segments } = state;
  noteSyncSegments(state, draw);
  bar.appendChild(field);
  bar.appendChild(segments);
  bar.appendChild(readAt);
}

/**
 * Builds the notes block: search field, notes/archive switch, masonry wall. Notes are fetched once
 * and filtered on screen, without another request.
 * @param {{ listes?: Array<{ id: string, nom: string }> }} block - the lists the page may write in,
 *   absent for Keep; the notes themselves come from GET /notes
 * @returns {HTMLElement}
 */
function renderNotesBlock(block) {
  const wrapper = el('div', 'nt');
  if (!SYNC_ENABLED) {
    wrapper.appendChild(
      rkEmptyState(
        'Les notes se lisent depuis le serveur (adresse en :8765), ' +
          'sur le Mac ou sur l’iPhone par Tailscale.'
      )
    );
    return wrapper;
  }
  const bar = el('div', 'nt-barre');
  const readAt = el('span', 'nt-lu');
  let cols = noteColumnCount();
  const state = {
    notes: [],
    view: 'notes',
    field: rkSearchField({ label: 'Rechercher dans tes notes', onInput: () => draw() }),
    segments: el('div', 'rk-seg'),
    body: el('div'),
  };
  const { body } = state;
  const draw = () => {
    noteDrawWall(state);
  };
  noteFillBar({ state, bar, readAt, draw });
  if (block.listes?.length)
    bar.appendChild(rkButton('Nouvelle note', { onClick: () => openNoteForm(null, block.listes) }));
  wrapper.appendChild(bar);
  wrapper.appendChild(body);
  // the wall is rebuilt only when the column count changes; the listener stops once the block
  // leaves the page
  function onResize() {
    if (!document.contains(wrapper)) {
      window.removeEventListener('resize', onResize);
      return;
    }
    if (noteColumnCount() !== cols) {
      cols = noteColumnCount();
      draw();
    }
  }
  window.addEventListener('resize', onResize);
  draw();
  const settle = rkHoldLoading(body, {
    key: 'notes',
    guess: [{ tiles: 2 }, { tiles: 8, perRow: 4 }],
  });
  const read = () =>
    fetch('/notes', { cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      })
      .then((data) => {
        settle(true);
        state.notes = data.notes || [];
        if (data.lu_a) readAt.textContent = 'Relevé le ' + carFormatReading(data.lu_a);
        noteSyncSegments(state, draw);
        draw();
        if (!state.notes.length && block.listes)
          body.replaceChildren(rkEmptyState('Tu n’as pas encore de note.'));
      })
      .catch(() => {
        settle(false);
        if (!state.notes.length)
          body.replaceChildren(rkEmptyState('Les notes ne répondent pas pour l’instant.'));
      });
  noteReadAgain = read;
  read();
  return wrapper;
}
