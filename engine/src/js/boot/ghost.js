/*
 * Grey shapes shown before the contents. Inlined at the top of the page by build/assemble.py,
 * before the stylesheet's screens and the application: it paints the whole page at once, and
 * core/02d-loading.js uses the same `window.rkGhost` for each card.
 *
 * A shape is `[isCard, left, top, width, height, radius]`: left and width in thousandths of the
 * host, the rest in px. The shapes drawn last on this device are kept in localStorage (sizes only,
 * never a text); without a memory, `guess` draws a plausible layout.
 */
(() => {
  const STORAGE_PREFIX = 'rk:forme:';
  const PHONE_MAX_PX = 520;
  const TABLET_MAX_PX = 960;
  const FULL = 1000;
  /* beyond this change of window width, a remembered page would not fall where it stood */
  const PAGE_WIDTH_TOLERANCE = 0.08;
  const CARD_RADIUS_PX = 28;
  const CARD_HEAD_PX = 74;
  const CARD_FOOT_PX = 18;
  const ROW_PX = 58;
  const TILE_PX = 118;
  const GAP_PX = 18;
  const LINE_RADIUS_PX = 5;
  /* usual width of the contents, to turn a length in px into thousandths before any layout */
  const CONTENT_PX = { s: 366, m: 700, l: 1124 };
  const PICTURE_PX = 36;
  const PICTURE_GAP_PX = 12;
  const MARGIN_PX = 22;
  /* a diagram or a map: a paler grey, or it would weigh more than all the rest */
  const LARGE_PX = 160;

  /** Phone, tablet or desktop: a shape is only valid for the layout it was seen in. */
  function bucket() {
    const width = window.innerWidth || 0;
    if (width <= PHONE_MAX_PX) return 's';
    return width <= TABLET_MAX_PX ? 'm' : 'l';
  }

  function stored(key) {
    try {
      const value = JSON.parse(localStorage.getItem(STORAGE_PREFIX + key) || '{}');
      return value && typeof value === 'object' ? value : {};
    } catch (storageError) {
      return {};
    }
  }

  /** What `key` looked like in this layout: `{ height, view, shapes }`, or null. */
  function read(key) {
    const memory = stored(key)[bucket()];
    return memory && Array.isArray(memory.shapes) ? memory : null;
  }

  function write(key, memory) {
    try {
      const layouts = { ...stored(key), [bucket()]: { ...memory, view: window.innerWidth } };
      localStorage.setItem(STORAGE_PREFIX + key, JSON.stringify(layouts));
    } catch (storageError) {
      /* a blocked or full storage only loses the memory of the shapes */
    }
  }

  function thousandths(px) {
    return (px * FULL) / CONTENT_PX[bucket()];
  }

  /** The grey lines of `count` rows, from `top`, inside a column. */
  function rows(count, { left, width, top }) {
    const picture = left + thousandths(MARGIN_PX);
    const text = picture + thousandths(PICTURE_PX + PICTURE_GAP_PX);
    return Array.from({ length: count }, (_, index) => {
      const y = top + index * ROW_PX;
      return [
        [0, picture, y + 11, thousandths(PICTURE_PX), PICTURE_PX, PICTURE_PX / 2],
        [0, text, y + 14, width * 0.34, 11, LINE_RADIUS_PX],
        [0, text, y + 33, width * 0.5, 9, LINE_RADIUS_PX],
      ];
    }).flat();
  }

  /** One card holding `count` rows. */
  function card(count, { left, width, top }) {
    const height = CARD_HEAD_PX + count * ROW_PX + CARD_FOOT_PX;
    const shapes = [
      [1, left, top, width, height, CARD_RADIUS_PX],
      [0, left + thousandths(MARGIN_PX), top + 26, width * 0.3, 13, LINE_RADIUS_PX],
      ...rows(count, { left, width, top: top + CARD_HEAD_PX }),
    ];
    return { height, shapes };
  }

  /** `tiles` cells of the same size, `perRow` at most on a wide screen, two on a phone. */
  function tiles({ tiles: count, perRow = 5 }, isNarrow, top) {
    const columns = isNarrow ? 2 : Math.min(count, perRow);
    const gap = isNarrow ? 40 : 14;
    const width = (FULL - gap * (columns - 1)) / columns;
    const shapes = Array.from({ length: count }, (_, index) => {
      const left = (index % columns) * (width + gap);
      const y = top + Math.floor(index / columns) * (TILE_PX + GAP_PX);
      return [
        [1, left, y, width, TILE_PX, CARD_RADIUS_PX],
        [0, left + width * 0.1, y + 24, width * 0.5, 11, LINE_RADIUS_PX],
        [0, left + width * 0.1, y + 54, width * 0.36, 26, LINE_RADIUS_PX],
      ];
    }).flat();
    return { height: Math.ceil(count / columns) * (TILE_PX + GAP_PX) - GAP_PX, shapes };
  }

  /** Columns of cards, given by their number of rows: `[[6, 4], [11]]`; one column on a phone. */
  function cards(columns, isNarrow, top) {
    const placed = isNarrow ? [columns.flat()] : columns;
    const gap = 16;
    const width = (FULL - gap * (placed.length - 1)) / placed.length;
    const shapes = [];
    let bottom = top;
    placed.forEach((counts, index) => {
      let y = top;
      counts.forEach((count) => {
        const drawn = card(count, { left: index * (width + gap), width, top: y });
        shapes.push(...drawn.shapes);
        y += drawn.height + GAP_PX;
      });
      bottom = Math.max(bottom, y - GAP_PX);
    });
    return { height: bottom - top, shapes };
  }

  /**
   * A plausible layout for a first visit: sections one under the other, each `{ rows }` (inside a
   * card), `{ tiles, perRow }` or `{ cards }`.
   */
  function guess(sections) {
    const isNarrow = bucket() !== 'l';
    const shapes = [];
    let height = 0;
    sections.forEach((section) => {
      const top = height ? height + GAP_PX : 0;
      let drawn;
      if (section.rows)
        drawn = {
          height: section.rows * ROW_PX,
          shapes: rows(section.rows, { left: 0, width: FULL, top }),
        };
      else if (section.tiles) drawn = tiles(section, isNarrow, top);
      else drawn = cards(section.cards, isNarrow, top);
      shapes.push(...drawn.shapes);
      height = top + drawn.height;
    });
    return { height, shapes };
  }

  /** Builds the layer that draws the shapes; numbers only, whatever the storage holds. */
  function paint(shapes) {
    const layer = document.createElement('div');
    layer.className = 'rk-ghost';
    layer.setAttribute('aria-hidden', 'true');
    shapes.forEach((shape) => {
      const [isCard, left, top, width, height, radius] = shape.map(Number);
      const node = document.createElement('i');
      if (isCard) node.className = 'rk-ghost-card';
      else if (height > LARGE_PX) node.className = 'rk-ghost-large';
      node.style.cssText =
        `left:${left / 10}%;top:${top}px;width:${width / 10}%;` +
        `height:${height}px;border-radius:${radius}px`;
      layer.appendChild(node);
    });
    return layer;
  }

  /** The screen the page is about to open, as 04k-admin-mode.js decides it (`rkInitialTabId`). */
  function openingTab() {
    const fromHash = /^#([a-z0-9-]+)/.exec(location.hash || '');
    if (fromHash) return fromHash[1];
    try {
      return (
        sessionStorage.getItem('perso:onglet') ||
        (localStorage.getItem('rk:admin') === '1' && localStorage.getItem('rk:admin-onglet')) ||
        'accueil'
      );
    } catch (storageError) {
      return 'accueil';
    }
  }

  /** First visit: the side menu, the top bar, then cards. */
  function guessPage() {
    const isNarrow = bucket() !== 'l';
    const left = isNarrow ? 31 : 197;
    const width = isNarrow ? 938 : 781;
    const top = isNarrow ? 117 : 141;
    const inside = guess([
      { tiles: 4, perRow: 4 },
      {
        cards: [
          [4, 3],
          [3, 4],
        ],
      },
    ]);
    const shapes = inside.shapes.map(([isCard, x, y, w, ...rest]) => [
      isCard,
      left + (x * width) / FULL,
      top + y,
      (w * width) / FULL,
      ...rest,
    ]);
    shapes.push([0, left, 28, isNarrow ? 380 : 120, 16, LINE_RADIUS_PX]);
    if (!isNarrow) shapes.push([1, 9, 14, 166, window.innerHeight - 28, CARD_RADIUS_PX]);
    return { shapes };
  }

  function paintPage(host) {
    const memory = read('page:' + openingTab());
    const isSameWidth =
      memory && Math.abs(memory.view / window.innerWidth - 1) <= PAGE_WIDTH_TOLERANCE;
    host.appendChild(paint((isSameWidth ? memory : guessPage()).shapes));
  }

  window.rkGhost = { read, write, guess, paint };
  const host = document.getElementById('rk-boot');
  if (host) paintPage(host);
})();
