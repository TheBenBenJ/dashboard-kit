/*
 * The refraction of the phone tab bar.
 *
 * Safari cannot bend what lies behind an element (backdrop-filter ignores SVG filters), so the bar
 * carries copies of the part of the page that passes under it, each one bent as thick glass would:
 * along the straight edges, bands squeezed, stretched or turned over; at the two round ends, rings
 * drawn towards the centre of the end. The middle of the bar has no copy: the real page shows
 * through there.
 *
 * Plain CSS transforms only, no SVG displacement filter: WebKit places that filter differently
 * according to how the page is composited, and reads black where nothing is painted.
 *
 * The copies live in a shadow tree, so that no `document.querySelector` of the page ever meets them;
 * the page's style sheet is given to that tree with `:root` and `body` renamed to its own two
 * wrappers. Only what is near the bar is copied; the rest is replaced by empty boxes of the same
 * size, which keep the layout.
 *
 * That sheet is a file of its own in production, a `<style>` in the single-file page: both are
 * read. Reading the `<style>` alone left the copies without any rule on the iPhone, where they
 * covered the whole bar in black, and every capture was right. Without its rules the lens is not
 * shown at all: the plain glass stays.
 *
 * Nothing here gets a graphics layer of its own (no 3D transform, no filter): the bar is painted
 * with the page, at no cost when it scrolls.
 *
 * No copy is put in place while a finger is down, nor until its click has come: it holds links and
 * buttons of the page, and iOS drops the click of a tap when one appears meanwhile.
 *
 * Declares: rkAttachGlassLens. Depends on el, RK_VIEWPORT_SLACK_PX.
 */
/** Width of the bent rim, and how far its outer edge fetches the picture, in CSS px. */
const LENS_RIM_PX = 20;
const LENS_BEND_PX = 26;
/** Depths between which a band bends evenly, from the edge of the bar to the inside, in px. */
const LENS_DEPTHS_PX = [0, 3, 10, LENS_RIM_PX];
/** Depths where a ring of the round ends starts, in px; the last one is the still middle. */
const LENS_RINGS_PX = [0, 1.5, 3.5, 5, 6.5, 8, 9.5, 11, 13, 15.5, 18];
/** What is copied above and below the bar, and how far the page may scroll on that copy, in px. */
const LENS_REACH_PX = 600;
const LENS_REFRESH_PX = 300;
/** Room added to a pinned element: rounded down, its text would go to the next line. */
const LENS_WRAP_PX = 0.1;
/** Time given in one frame to the copies being taken again. */
const LENS_TURN_MS = 6;
/** The copy is taken again this long after the last change or scroll. */
const LENS_SETTLE_MS = 350;
/** Two copies made because the page changed are at least this far apart. */
const LENS_CHANGE_MIN_MS = 4000;
/** The position keeps being followed this long after the last scroll event. */
const LENS_FOLLOW_MS = 250;
/** The bars fixed at the top: they never pass under the tab bar, nor move with the page. */
const LENS_FIXED = 'header.tete, .rk-barre, .rk-onglets';
/** A finger down longer than this is no tap; and the time its click may take once it lifts, in ms. */
const LENS_TAP_MS = 1500;
const LENS_CLICK_MS = 400;
/** Elements that must not exist twice: they load, play or run something. */
const LENS_NEVER_COPIED = 'iframe, video, audio, script';
/**
 * What a still picture does without: its glass has no page behind it, nothing in it moves, and none
 * of its parts needs a graphics layer of its own.
 */
const LENS_STILL = [
  'backdrop-filter',
  'animation',
  'transition',
  'will-change',
  'perspective',
  'transform-style',
  'backface-visibility',
];
/** The bar only exists up to this width (92-tab-bar.css). */
const LENS_SCREEN = '(max-width: 860px)';

/** The lens of the page, one at most: the bar is built again on each render. */
let glassLens = null;
/** Until when a tap may be under way (`performance.now()`): no copy is put in place before. */
let lensTapUntil = 0;

/**
 * Depth of the page seen at a depth of the rim: further inside than where one looks, all the more
 * near the edge, along the profile of a rounded piece of glass.
 *
 * @param {number} depth - distance to the edge of the bar, in px
 * @returns {number} in px
 */
function lensLooksAt(depth) {
  const position = Math.max(0, Math.min(1, 1 - depth / LENS_RIM_PX));
  return depth + LENS_BEND_PX * (1 - Math.sqrt(1 - position * position));
}

/**
 * The bands of the rim, along the top then along the bottom. Each one shows the page scaled by
 * `scale` (negative: turned over) then moved by `shift`; two neighbours meet on the same line of
 * the page, and the innermost one meets the real page.
 *
 * @param {number} height - of the bar, in px
 * @returns {{top: number, height: number, scale: number, shift: number}[]} in px of the bar
 */
function lensBands(height) {
  const pairs = LENS_DEPTHS_PX.slice(1).map((inner, index) => [LENS_DEPTHS_PX[index], inner]);
  const upper = pairs.map(([outer, inner]) => {
    const scale = (inner - outer) / (lensLooksAt(inner) - lensLooksAt(outer));
    return { top: outer, height: inner - outer, scale, shift: outer - scale * lensLooksAt(outer) };
  });
  const lower = upper.map((band) => ({
    top: height - band.top - band.height,
    height: band.height,
    scale: band.scale,
    shift: height * (1 - band.scale) - band.shift,
  }));
  return [...upper, ...lower];
}

/**
 * Depth of the page that the bands show at a depth of the rim: `lensLooksAt`, in straight lines
 * between LENS_DEPTHS_PX. The rings follow it too: a third of a pixel apart, the picture stretched
 * along the rim broke where a round end begins.
 *
 * @param {number} depth - in px, within the rim
 * @returns {number} in px
 */
function lensBandsLookAt(depth) {
  const next = LENS_DEPTHS_PX.findIndex((bound) => bound >= depth) || 1;
  const [outer, inner] = [LENS_DEPTHS_PX[next - 1], LENS_DEPTHS_PX[next]];
  const [from, to] = [lensLooksAt(outer), lensLooksAt(inner)];
  return from + ((to - from) * (depth - outer)) / (inner - outer);
}

/**
 * The rings of a round end, from the outside in; each one covers the middle of the previous one.
 * A ring shows the page scaled around the centre of the end, so that its middle line shows the
 * depth that the straight bands show there: the bend turns with the edge, without facets. It never
 * shows anything nearer to the edge than they do, or that would stop short where the end begins.
 *
 * @param {number} height - of the bar, in px: twice the radius of the end
 * @returns {{inset: number, scale: number}[]} the inset in px
 */
function lensRings(height) {
  const radius = height / 2;
  const nearest = Math.min(...LENS_DEPTHS_PX.map(lensLooksAt));
  return LENS_RINGS_PX.map((inset, index) => {
    const next = LENS_RINGS_PX[index + 1];
    if (next === undefined) return { inset, scale: 1 };
    const middle = (inset + next) / 2;
    const scale = (radius - middle) / (radius - lensBandsLookAt(middle));
    return { inset, scale: Math.max(scale, (radius - inset) / (radius - nearest)) };
  });
}

/**
 * The page's style sheet for the shadow tree, where `html` and `body` do not exist: they become
 * the wrappers `.rk-lens-root` and `<rk-lens-body>`, of the same weight in a selector. The fonts
 * are left out: a shadow tree uses those of the page, and their files weigh more than the rules.
 *
 * @param {string} css
 * @returns {string}
 */
function lensStyles(css) {
  const moving = LENS_STILL.join('|');
  const left = new RegExp(`([;{\\s])(?:-webkit-)?(?:${moving})(?:-[a-z]+)*\\s*:[^;}]*`, 'g');
  return css
    .replace(/@font-face\s*\{[^}]*\}/g, '')
    .replace(left, '$1')
    .replace(/:root\b/g, '.rk-lens-root')
    .replace(/(^|[\s,}(>])html(?=[.:[\s{,)])/g, '$1.rk-lens-root')
    .replace(/(^|[\s,}(>])body(?=[.:[\s{,)])/g, '$1rk-lens-body');
}

/**
 * An empty box in place of an element far from the bar: same classes, same size.
 *
 * @param {Element} source
 * @param {DOMRect} box
 * @returns {Element}
 */
function lensPlaceholder(source, box) {
  const empty = source.cloneNode(false);
  if (!empty.style) return empty;
  const size = { width: box.width + 'px', height: box.height + 'px' };
  Object.assign(empty.style, size, {
    minHeight: '0',
    maxHeight: 'none',
    boxSizing: 'border-box',
    flex: 'none',
    visibility: 'hidden',
  });
  return empty;
}

/**
 * Notes on a copy how far its rows were scrolled sideways: `cloneNode` forgets it.
 *
 * @param {Element} source
 * @param {Element} copy - its whole copy, still identical
 */
function lensKeepScrolls(source, copy) {
  const copies = [copy, ...copy.querySelectorAll('*')];
  [source, ...source.querySelectorAll('*')].forEach(({ scrollLeft }, index) => {
    if (scrollLeft) copies[index].dataset.lensScroll = String(scrollLeft);
  });
}

/**
 * Whether an element lies left or right of what a round end looks at.
 *
 * @param {Element} source
 * @param {{left: number, right: number}} reach
 * @returns {boolean}
 */
function lensIsBeside(source, reach) {
  const { left, right, width, height } = source.getBoundingClientRect();
  // `display: contents` has no box of its own
  if (!width && !height) return [...source.children].every((child) => lensIsBeside(child, reach));
  return right < reach.left || left > reach.right;
}

/**
 * Whether the children of an element can be pinned one by one where they are on the screen: not
 * when it holds text of its own, nor, in reach, words, table parts or anything turned or scaled.
 *
 * @param {Element} source
 * @param {{left: number, right: number}} reach
 * @returns {boolean}
 */
function lensCanPin(source, reach) {
  if (!source.children.length || source instanceof SVGElement) return false;
  const nodes = [...source.childNodes];
  if (nodes.some((node) => node.nodeType === Node.TEXT_NODE && node.data.trim())) return false;
  const drawn = ['::before', '::after'].some((name) => {
    const { content, position } = getComputedStyle(source, name);
    return content !== 'none' && content !== 'normal' && position !== 'absolute';
  });
  if (drawn) return false;
  return [...source.children].every((child) => {
    if (lensIsBeside(child, reach)) return true;
    const { display, transform } = getComputedStyle(child);
    return transform === 'none' && !/^(inline|contents|table-.*)$/.test(display);
  });
}

/**
 * Gives an element of the copy the size it has on the screen, whatever its style sheet says.
 *
 * @param {HTMLElement} part
 * @param {DOMRect} box
 * @param {Object<string, string>} place - where it goes
 */
function lensPin(part, box, place) {
  const pins = {
    width: box.width + LENS_WRAP_PX + 'px',
    height: box.height + 'px',
    'min-width': '0',
    'max-width': 'none',
    'min-height': '0',
    'max-height': 'none',
    'box-sizing': 'border-box',
    ...place,
  };
  Object.entries(pins).forEach(([name, value]) => {
    part.style.setProperty(name, value, 'important');
  });
}

/**
 * Copies an element with each of its children pinned at its place on the screen, so that those out
 * of reach can go without moving the others. They stay as empty hidden elements: a rule of the
 * style sheet may count them.
 *
 * @param {Element} source
 * @param {DOMRect} box
 * @param {object} reach - see lensCopy
 * @returns {Element}
 */
function lensPinned(source, box, reach) {
  const copy = source.cloneNode(false);
  lensPin(copy, box, { position: 'relative' });
  const left = box.left + source.clientLeft;
  const top = box.top + source.clientTop;
  [...source.children].forEach((child) => {
    const part = lensCopy(child, reach);
    if (!part) return;
    copy.appendChild(part);
    if (!part.style || part.style.display === 'none') return;
    const spot = child.getBoundingClientRect();
    lensPin(part, spot, {
      position: 'absolute',
      inset: 'auto',
      left: spot.left - left + 'px',
      top: spot.top - top + 'px',
      margin: '0',
      // in a grid, a pinned element would start from its cell
      'grid-area': 'auto',
    });
  });
  return copy;
}

/**
 * Copies an element: whole when it is small, level by level when it is taller than the reach, as
 * an empty box when it is out of reach. For a round end, only what passes under it (lensPinned).
 *
 * @param {Element} source
 * @param {{top: number, bottom: number, left: number, right: number, middle: number,
 *   anchor: (object|null)}} reach - the anchor is the element copied whole nearest to the bar, with
 *   its copy: it gives the copy's position
 * @returns {Element|null}
 */
function lensCopy(source, reach) {
  if (source.matches(LENS_NEVER_COPIED)) return null;
  const box = source.getBoundingClientRect();
  if (!box.height && !box.width) return source.cloneNode(false);
  if (lensIsBeside(source, reach)) {
    const hidden = source.cloneNode(false);
    hidden.style.setProperty('display', 'none', 'important');
    return hidden;
  }
  const outOfReach = box.bottom < reach.top || box.top > reach.bottom;
  if (outOfReach || source.matches(LENS_FIXED)) return lensPlaceholder(source, box);
  const wide = box.left < reach.left || box.right > reach.right;
  if (wide && lensCanPin(source, reach)) return lensPinned(source, box, reach);
  if (box.height <= LENS_REACH_PX || !source.children.length) {
    const whole = source.cloneNode(true);
    lensKeepScrolls(source, whole);
    whole.querySelectorAll(LENS_NEVER_COPIED).forEach((node) => node.remove());
    const distance = Math.abs((box.top + box.bottom) / 2 - reach.middle);
    if (box.height && !(reach.anchor?.distance <= distance))
      reach.anchor = { source, copy: whole, distance };
    return whole;
  }
  const copy = source.cloneNode(false);
  source.childNodes.forEach((child) => {
    const part = child.nodeType === Node.ELEMENT_NODE ? lensCopy(child, reach) : child.cloneNode();
    if (part) copy.appendChild(part);
  });
  return copy;
}

/**
 * Takes away from the copy what gives an element a graphics layer of its own (what scrolls by
 * itself, what is pinned, what is turned in space), so that a band is painted in one go. The rest
 * is left out of its style sheet (LENS_STILL).
 *
 * @param {HTMLElement} sheet - the copy, laid out
 */
function lensFlatten(sheet) {
  const found = [...sheet.querySelectorAll('*')].map((node) => {
    const { position, overflowX, overflowY, transform } = getComputedStyle(node);
    return {
      style: node.style,
      pinned: position === 'fixed' || position === 'sticky',
      scrolls: [overflowX, overflowY].some((value) => value === 'auto' || value === 'scroll'),
      inSpace: transform.startsWith('matrix3d'),
    };
  });
  found.forEach(({ style, pinned, scrolls, inSpace }) => {
    if (pinned) style?.setProperty('position', 'relative', 'important');
    if (scrolls) style?.setProperty('overflow', 'hidden', 'important');
    if (inSpace) style?.setProperty('transform', 'none', 'important');
  });
}

/**
 * Lays the page's background in a band: the fixed layer behind the page, larger than the screen
 * (95-verre.css).
 *
 * @param {HTMLElement} ambient
 * @param {DOMRect} bar
 */
function lensLayAmbient(ambient, bar) {
  const { width, height, left, top } = getComputedStyle(document.body, '::before');
  const x = parseFloat(left) - bar.left;
  const y = parseFloat(top) - bar.top;
  Object.assign(ambient.style, { width, height, left: x + 'px', top: y + 'px' });
}

/**
 * Lays a copy of the page in a part of the glass, with the place it was taken at.
 *
 * @param {object} part
 * @param {{copy: Element, width: string, bar: DOMRect}} take
 */
function lensLay(part, take) {
  const { ambient, sheet } = part;
  sheet.style.width = take.width;
  sheet.replaceChildren(take.copy);
  lensLayAmbient(ambient, take.bar);
  part.take = take;
}

/** Scrolls the rows of a copy sideways as they are in the page. */
function lensScrollRows({ sheet }) {
  sheet.querySelectorAll('[data-lens-scroll]').forEach((row) => {
    row.scrollLeft = Number(row.dataset.lensScroll);
  });
}

/**
 * Takes the copy of the page that a pane shows, and lays it in the first part of that pane.
 *
 * @param {object} lens
 * @param {{parts: object[], span: function(DOMRect): object}} pane
 */
function lensTake(lens, pane) {
  const page = document.querySelector('.page');
  const bar = lens.host.getBoundingClientRect();
  const reach = {
    top: bar.top - LENS_REACH_PX,
    bottom: bar.bottom + LENS_REACH_PX,
    ...pane.span(bar),
    middle: (bar.top + bar.bottom) / 2,
    anchor: null,
  };
  const copy = lensCopy(page, reach);
  // under a round end there may be nothing but the background of a card
  const { source, copy: twin } = reach.anchor || { source: page, copy };
  const [first] = pane.parts;
  const take = { copy, bar, source, width: page.offsetWidth + 'px', scroll: window.scrollY };
  lensLay(first, take);
  lensFlatten(first.sheet);
  lensScrollRows(first);
  // measured without the bend of its part
  const bend = first.plane.style.transform;
  first.plane.style.transform = 'none';
  const from = first.sheet.getBoundingClientRect();
  const to = twin.getBoundingClientRect();
  first.plane.style.transform = bend;
  take.offset = { x: to.left - from.left, y: to.top - from.top };
}

/**
 * Takes the copies again: what is around the bar now, in the colours of the current mode. One part
 * after the other, over a few frames: a part keeps its previous copy, still at its place, until
 * its turn comes.
 *
 * @param {object} lens
 */
function lensRefresh(lens) {
  if (document.hidden || !lens.host.clientWidth || !document.querySelector('.page')) return;
  lens.root.className = 'rk-lens-root ' + document.documentElement.className;
  lens.root.dataset.theme = document.documentElement.dataset.theme || 'light';
  lens.body.className = document.body.className;
  lens.takenAt = performance.now();
  lens.takenScroll = window.scrollY;
  lens.steps = lens.panes.flatMap((pane) => {
    const [first, ...others] = pane.parts;
    const next = (part) => () => {
      lensLay(part, { ...first.take, copy: first.take.copy.cloneNode(true) });
      lensScrollRows(part);
      // its layout is part of its turn
      part.sheet.getBoundingClientRect();
    };
    return [() => lensTake(lens, pane), ...others.map(next)];
  });
  lensWork(lens);
}

/**
 * Goes through the steps of a refresh, a few milliseconds per frame, never while the page scrolls
 * nor during a tap.
 *
 * @param {object} lens
 */
function lensWork(lens) {
  if (lens.working) return;
  lens.working = true;
  const turn = () => {
    if (lens !== glassLens || !lens.steps.length) {
      lens.working = false;
      return;
    }
    if (!lens.following && performance.now() > lensTapUntil) {
      const until = performance.now() + LENS_TURN_MS;
      do lens.steps.shift()();
      while (lens.steps.length && performance.now() < until);
      lensPlace(lens);
    }
    requestAnimationFrame(turn);
  };
  requestAnimationFrame(turn);
}

/**
 * Whether iOS shows the page shifted under its fixed elements: keyboard open, or left so once it
 * closed (04j-screen-follow.js). What lies under the bar is not what the page says.
 *
 * @returns {boolean}
 */
function lensScreenShifted() {
  return (window.visualViewport?.offsetTop || 0) > RK_VIEWPORT_SLACK_PX;
}

/**
 * Where a copy must be now, in px of the bar; null with nothing to show there (another section, or
 * a scroll beyond what was copied).
 *
 * @param {object|undefined} take
 * @returns {string|null} a CSS transform
 */
function lensPlaceOf(take) {
  const box = take?.source.getBoundingClientRect();
  const moved = Math.abs(window.scrollY - take?.scroll);
  if (!box?.height || moved > LENS_REACH_PX - LENS_BEND_PX) return null;
  const x = box.left - take.bar.left - take.offset.x;
  const y = box.top - take.bar.top - take.offset.y;
  return 'translate(' + x + 'px,' + y + 'px)';
}

/**
 * Puts the copies where the page is now, under the bar. As long as a part of a pane has nothing to
 * show, the bar is plain glass there, over the real page.
 *
 * @param {object} lens
 */
function lensPlace(lens) {
  const places = lens.panes.map(({ parts }) => parts.map(({ take }) => lensPlaceOf(take)));
  const shifted = lensScreenShifted();
  lens.away = shifted || places.flat().includes(null);
  lens.panes.forEach(({ frame, parts }, index) => {
    const away = shifted || places[index].includes(null);
    frame.style.visibility = away ? 'hidden' : '';
    if (away) return;
    parts.forEach(({ sheet }, rank) => {
      sheet.style.transform = places[index][rank];
    });
  });
}

/**
 * Empties the glass when the app goes to the background: iOS may drop what was drawn, and the
 * copies are out of date on the way back anyway.
 *
 * @param {object} lens
 */
function lensEmpty(lens) {
  lens.steps = [];
  lens.panes.forEach(({ parts }) => {
    parts.forEach((part) => {
      part.take = null;
      part.sheet.replaceChildren();
    });
  });
  lensPlace(lens);
}

/**
 * Follows the page frame by frame while it scrolls, then takes the copy again once it has moved
 * far enough. No copy is made during the movement, which stays smooth.
 *
 * @param {object} lens
 */
function lensFollow(lens) {
  lens.followUntil = performance.now() + LENS_FOLLOW_MS;
  if (lens.following) return;
  lens.following = true;
  const step = (now) => {
    lensPlace(lens);
    if (now < lens.followUntil) {
      requestAnimationFrame(step);
      return;
    }
    lens.following = false;
    const moved = Math.abs(window.scrollY - lens.takenScroll);
    if (lens.away || moved > LENS_REFRESH_PX) lensRefresh(lens);
  };
  requestAnimationFrame(step);
}

/**
 * Takes the copy again a little later, once for a burst of changes.
 *
 * @param {object} lens
 * @param {number} [minimumGap] - least time since the previous copy, in ms; not waited for when
 *   that copy has nothing left to show (another section)
 */
function lensSchedule(lens, minimumGap = 0) {
  if (lens.timer) return;
  if (minimumGap) lensPlace(lens);
  const gap = lens.away ? 0 : minimumGap;
  const wait = Math.max(LENS_SETTLE_MS, lens.takenAt + gap - performance.now());
  lens.timer = setTimeout(() => {
    lens.timer = 0;
    if (lens !== glassLens) return;
    if (lens.following) lensSchedule(lens);
    else lensRefresh(lens);
  }, wait);
}

/**
 * Fits the rings of a round end: discs of the same centre, each one inside the previous one.
 *
 * @param {{frame: HTMLElement, parts: object[]}} pane
 * @param {number} centre - of the end, in px from the left of the bar
 * @param {number} height - of the bar
 */
function lensFitEnd({ frame: end, parts }, centre, height) {
  const radius = height / 2;
  const endLeft = centre > radius ? centre : 0;
  Object.assign(end.style, { left: endLeft + 'px', width: radius + 'px' });
  lensRings(height).forEach(({ inset, scale }, index) => {
    const { frame, plane } = parts[index];
    const size = height - 2 * inset + 'px';
    const left = centre - radius + inset;
    const spot = { left: left - endLeft + 'px', top: inset + 'px', width: size, height: size };
    Object.assign(frame.style, spot);
    const x = centre * (1 - scale) - left;
    const y = radius * (1 - scale) - inset;
    plane.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
  });
}

/**
 * Fits the bands and the rings to the size of the bar.
 *
 * @param {object} lens
 */
function lensFit(lens) {
  const { clientHeight: height, clientWidth: width } = lens.host;
  if (!height || (height === lens.height && width === lens.width)) return;
  Object.assign(lens, { height, width });
  const radius = height / 2;
  const [edges, left, right] = lens.panes;
  Object.assign(edges.frame.style, { left: radius + 'px', right: radius + 'px' });
  lensBands(height).forEach((band, index) => {
    const { frame, plane } = edges.parts[index];
    const spot = { left: '0', right: '0', top: band.top + 'px', height: band.height + 'px' };
    Object.assign(frame.style, spot);
    const move = 'translate(' + -radius + 'px,' + (band.shift - band.top) + 'px)';
    plane.style.transform = move + ' scaleY(' + band.scale + ')';
  });
  lensFitEnd(left, radius, height);
  lensFitEnd(right, width - radius, height);
}

/** Notes the taps on the page, so that no copy is put in place meanwhile. */
function lensWatchTaps() {
  const waits = { pointerdown: LENS_TAP_MS, pointerup: LENS_CLICK_MS, pointercancel: 0 };
  Object.entries(waits).forEach(([name, wait]) => {
    const note = () => {
      lensTapUntil = performance.now() + wait;
    };
    window.addEventListener(name, note, { passive: true, capture: true });
  });
}

/** Listens, once for the page, to what moves or changes the picture under the bar. */
function lensBindPage() {
  if (window.__rkLens) return;
  window.__rkLens = true;
  lensWatchTaps();
  const screen = window.matchMedia(LENS_SCREEN);
  const when = (action) => () => {
    if (glassLens && screen.matches) action(glassLens);
  };
  window.addEventListener('scroll', when(lensFollow), { passive: true });
  // a row that scrolls sideways: its event does not bubble up to the window
  document.querySelector('.page').addEventListener('scroll', when(lensSchedule), {
    passive: true,
    capture: true,
  });
  window.addEventListener(
    'resize',
    when((lens) => {
      lensFit(lens);
      lensSchedule(lens);
    })
  );
  window.visualViewport?.addEventListener('scroll', when(lensFollow));
  document.addEventListener(
    'visibilitychange',
    when((lens) => (document.hidden ? lensEmpty(lens) : lensSchedule(lens)))
  );
  const changed = when((lens) => lensSchedule(lens, LENS_CHANGE_MIN_MS));
  new MutationObserver(changed).observe(document.querySelector('.page'), {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['class', 'hidden', 'open', 'src'],
  });
  new MutationObserver(when(lensSchedule)).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme'],
  });
}

/** The promise of the page's rules, read once and shared by every lens. */
let lensSheet = null;

/**
 * The page's rules as text, wherever they are: in the page, or in the file that production links to
 * (already in the browser's cache).
 *
 * @returns {Promise<string>} in the order of the page
 */
async function lensPageRules() {
  const sheets = [...document.querySelectorAll('style, link[rel="stylesheet"]')];
  const read = async (sheet) => {
    if (!sheet.href) return sheet.textContent;
    const answer = await fetch(sheet.href);
    if (!answer.ok) throw new Error(`${sheet.href}: HTTP ${answer.status}`);
    return answer.text();
  };
  return (await Promise.all(sheets.map(read))).join('\n');
}

/** @returns {Promise<CSSStyleSheet>} the page's rules, made for the shadow tree */
async function lensReadSheet() {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(lensStyles(await lensPageRules()));
  return sheet;
}

/**
 * An empty part of the glass: the frame that cuts it, the plane that bends it, the background and
 * the copy.
 *
 * @param {string} shape - class of its frame
 * @returns {{frame: HTMLElement, plane: HTMLElement, ambient: HTMLElement, sheet: HTMLElement}}
 */
function lensPart(shape) {
  const frame = el('div', shape);
  const plane = frame.appendChild(el('div', 'rk-lens-plane'));
  const ambient = plane.appendChild(el('div', 'rk-lens-ambient'));
  const sheet = plane.appendChild(el('div', 'rk-lens-sheet'));
  return { frame, plane, ambient, sheet };
}

/**
 * The three panes of the glass: along the straight edges, then at the left and right
 * ends. An end only looks at the page under it, so its many rings hold a narrow, light copy.
 *
 * @param {HTMLElement} body - the wrapper that receives them
 * @returns {{frame: HTMLElement, parts: object[], span: function(DOMRect): object}[]} `span`: the
 *   sides of the page that the pane looks at
 */
function lensPanes(body) {
  const pane = (shapes, count, span) => {
    const frame = body.appendChild(el('div', shapes.pane));
    const parts = Array.from({ length: count }, () => lensPart(shapes.part));
    frame.append(...parts.map((part) => part.frame));
    return { frame, parts, span };
  };
  const edges = { pane: 'rk-lens-edges', part: 'rk-lens-band' };
  const end = { pane: 'rk-lens-end', part: 'rk-lens-ring' };
  const rings = LENS_RINGS_PX.length;
  return [
    pane(edges, lensBands(0).length, () => ({ left: -Infinity, right: Infinity })),
    pane(end, rings, ({ left, height }) => ({ left, right: left + height / 2 })),
    pane(end, rings, ({ right, height }) => ({ left: right - height / 2, right })),
  ];
}

/**
 * Puts the bent copies of the page at the bottom of the tab bar's glass, once their rules are read.
 *
 * @param {HTMLElement} capsule - the bar's glass
 */
async function rkAttachGlassLens(capsule) {
  if (!capsule.attachShadow || !('replaceSync' in CSSStyleSheet.prototype)) return;
  lensSheet ??= lensReadSheet();
  try {
    const sheet = await lensSheet;
    // the bar may have been built again in the meantime
    if (capsule.isConnected) lensAttach(capsule, sheet);
  } catch (error) {
    // the plain glass stays; the next bar tries again
    lensSheet = null;
    console.error(error);
  }
}

/**
 * @param {HTMLElement} capsule - the bar's glass
 * @param {CSSStyleSheet} sheet - the page's rules
 */
function lensAttach(capsule, sheet) {
  const host = el('div', 'rk-tb-lens');
  host.setAttribute('aria-hidden', 'true');
  host.inert = true;
  const shadow = host.attachShadow({ mode: 'open' });
  shadow.adoptedStyleSheets = [sheet];
  const root = el('div', 'rk-lens-root');
  const body = root.appendChild(el('rk-lens-body'));
  shadow.appendChild(root);
  const panes = lensPanes(body);
  capsule.prepend(host);
  if (getComputedStyle(panes[0].frame).position !== 'absolute') {
    // copies without their rules would cover the whole bar
    host.remove();
    throw new Error('The glass of the tab bar has no style sheet');
  }
  glassLens = { capsule, host, root, body, panes, steps: [], takenAt: 0, takenScroll: 0 };
  lensBindPage();
  if (!window.matchMedia(LENS_SCREEN).matches) return;
  lensFit(glassLens);
  lensSchedule(glassLens);
}
