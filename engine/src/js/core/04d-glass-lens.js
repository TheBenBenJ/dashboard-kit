const LENS_RIM_PX = 20;
const LENS_BEND_PX = 26;
const LENS_DEPTHS_PX = [0, 3, 10, LENS_RIM_PX];
const LENS_RINGS_PX = [0, 1.5, 3.5, 5, 6.5, 8, 9.5, 11, 13, 15.5, 18];
const LENS_REACH_PX = 600;
const LENS_REFRESH_PX = 300;
const LENS_WRAP_PX = 0.1;
const LENS_TURN_MS = 6;
const LENS_SETTLE_MS = 350;
const LENS_CHANGE_MIN_MS = 4000;
const LENS_FOLLOW_MS = 250;
const LENS_FIXED = 'header.tete, .rk-barre, .rk-onglets';
const LENS_TAP_MS = 1500;
const LENS_CLICK_MS = 400;
const LENS_NEVER_COPIED = 'iframe, video, audio, script';
const LENS_STILL = [
  'backdrop-filter',
  'animation',
  'transition',
  'will-change',
  'perspective',
  'transform-style',
  'backface-visibility',
];
const LENS_SCREEN = '(max-width: 860px)';
let glassLens = null;
let lensTapUntil = 0;
function lensLooksAt(depth) {
  const position = Math.max(0, Math.min(1, 1 - depth / LENS_RIM_PX));
  return depth + LENS_BEND_PX * (1 - Math.sqrt(1 - position * position));
}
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
function lensBandsLookAt(depth) {
  const next = LENS_DEPTHS_PX.findIndex((bound) => bound >= depth) || 1;
  const [outer, inner] = [LENS_DEPTHS_PX[next - 1], LENS_DEPTHS_PX[next]];
  const [from, to] = [lensLooksAt(outer), lensLooksAt(inner)];
  return from + ((to - from) * (depth - outer)) / (inner - outer);
}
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
function lensKeepScrolls(source, copy) {
  const copies = [copy, ...copy.querySelectorAll('*')];
  [source, ...source.querySelectorAll('*')].forEach(({ scrollLeft }, index) => {
    if (scrollLeft) copies[index].dataset.lensScroll = String(scrollLeft);
  });
}
function lensIsBeside(source, reach) {
  const { left, right, width, height } = source.getBoundingClientRect();
  if (!width && !height) return [...source.children].every((child) => lensIsBeside(child, reach));
  return right < reach.left || left > reach.right;
}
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
      'grid-area': 'auto',
    });
  });
  return copy;
}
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
function lensLayAmbient(ambient, bar) {
  const { width, height, left, top } = getComputedStyle(document.body, '::before');
  const x = parseFloat(left) - bar.left;
  const y = parseFloat(top) - bar.top;
  Object.assign(ambient.style, { width, height, left: x + 'px', top: y + 'px' });
}
function lensLay(part, take) {
  const { ambient, sheet } = part;
  sheet.style.width = take.width;
  sheet.replaceChildren(take.copy);
  lensLayAmbient(ambient, take.bar);
  part.take = take;
}
function lensScrollRows({ sheet }) {
  sheet.querySelectorAll('[data-lens-scroll]').forEach((row) => {
    row.scrollLeft = Number(row.dataset.lensScroll);
  });
}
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
  const { source, copy: twin } = reach.anchor || { source: page, copy };
  const [first] = pane.parts;
  const take = { copy, bar, source, width: page.offsetWidth + 'px', scroll: window.scrollY };
  lensLay(first, take);
  lensFlatten(first.sheet);
  lensScrollRows(first);
  const bend = first.plane.style.transform;
  first.plane.style.transform = 'none';
  const from = first.sheet.getBoundingClientRect();
  const to = twin.getBoundingClientRect();
  first.plane.style.transform = bend;
  take.offset = { x: to.left - from.left, y: to.top - from.top };
}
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
      part.sheet.getBoundingClientRect();
    };
    return [() => lensTake(lens, pane), ...others.map(next)];
  });
  lensWork(lens);
}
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
function lensScreenShifted() {
  return (window.visualViewport?.offsetTop || 0) > RK_VIEWPORT_SLACK_PX;
}
function lensPlaceOf(take) {
  const box = take?.source.getBoundingClientRect();
  const moved = Math.abs(window.scrollY - take?.scroll);
  if (!box?.height || moved > LENS_REACH_PX - LENS_BEND_PX) return null;
  const x = box.left - take.bar.left - take.offset.x;
  const y = box.top - take.bar.top - take.offset.y;
  return 'translate(' + x + 'px,' + y + 'px)';
}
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
function lensWatchTaps() {
  const waits = { pointerdown: LENS_TAP_MS, pointerup: LENS_CLICK_MS, pointercancel: 0 };
  Object.entries(waits).forEach(([name, wait]) => {
    const note = () => {
      lensTapUntil = performance.now() + wait;
    };
    window.addEventListener(name, note, { passive: true, capture: true });
  });
}
function lensBindPage() {
  if (window.__rkLens) return;
  window.__rkLens = true;
  lensWatchTaps();
  const screen = window.matchMedia(LENS_SCREEN);
  const when = (action) => () => {
    if (glassLens && screen.matches) action(glassLens);
  };
  window.addEventListener('scroll', when(lensFollow), { passive: true });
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
let lensSheet = null;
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
async function lensReadSheet() {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(lensStyles(await lensPageRules()));
  return sheet;
}
function lensPart(shape) {
  const frame = el('div', shape);
  const plane = frame.appendChild(el('div', 'rk-lens-plane'));
  const ambient = plane.appendChild(el('div', 'rk-lens-ambient'));
  const sheet = plane.appendChild(el('div', 'rk-lens-sheet'));
  return { frame, plane, ambient, sheet };
}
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
async function rkAttachGlassLens(capsule) {
  if (!capsule.attachShadow || !('replaceSync' in CSSStyleSheet.prototype)) return;
  lensSheet ??= lensReadSheet();
  try {
    const sheet = await lensSheet;
    if (capsule.isConnected) lensAttach(capsule, sheet);
  } catch (error) {
    lensSheet = null;
    console.error(error);
  }
}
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
    host.remove();
    throw new Error('The glass of the tab bar has no style sheet');
  }
  glassLens = { capsule, host, root, body, panes, steps: [], takenAt: 0, takenScroll: 0 };
  lensBindPage();
  if (!window.matchMedia(LENS_SCREEN).matches) return;
  lensFit(glassLens);
  lensSchedule(glassLens);
}
