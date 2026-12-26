const RK_SHAPE_RECORD_DELAY_MS = 1800;
const RK_LOADING_GIVE_UP_MS = 15000;
const RK_LOADING_GIVE_UP_TEXT = 'Pas de réponse pour l’instant.';
const RK_SHAPE_LIMIT = 260;
const RK_SHAPE_CARDS =
  'nav.themes,.rk-cadre,.rk-kpi,.carte.afaire,.carte.journee,.journee.hero,.nt-carte,' +
  '.maison-acc-carte,.bt-an,.jr-day';
const RK_SHAPE_SOLIDS = 'img,svg,canvas,iframe,input,select,textarea,button,.rk-li-pic,.vt-carte';
const RK_SHAPE_BUTTON_MAX_PX = 56;
const RK_SHAPE_CLEAR = 'rgba(0, 0, 0, 0)';
const RK_SHAPE_TEXT_RATIO = 0.55;
const RK_SHAPE_TEXT_LINES = 3;
const RK_SHAPE_TEXT_RADIUS_PX = 5;
const RK_SHAPE_FULL = 1000;
function rkCollectShapes(root, bottom) {
  const frame = root.getBoundingClientRect();
  const shapes = [];
  const add = (isCard, rect, radius) => {
    const left = Math.max(rect.left, frame.left);
    const right = Math.min(rect.right, frame.right);
    const top = rect.top - frame.top;
    if (right <= left || rect.height < 1 || top >= bottom) return;
    shapes.push(
      [
        isCard,
        ((left - frame.left) / frame.width) * RK_SHAPE_FULL,
        top,
        ((right - left) / frame.width) * RK_SHAPE_FULL,
        rect.height,
        Math.min(radius, rect.height / 2),
      ].map((value) => Math.round(value * 10) / 10)
    );
  };
  rkWalkShapes(root, add, () => shapes.length >= RK_SHAPE_LIMIT);
  return shapes;
}
function rkWalkShapes(parent, add, isFull) {
  parent.childNodes.forEach((node) => {
    if (isFull()) return;
    if (node.nodeType === Node.TEXT_NODE) rkAddTextShapes(node, add);
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const style = getComputedStyle(node);
    if (style.display === 'none' || style.visibility === 'hidden') return;
    const rect = node.getBoundingClientRect();
    const radius = parseFloat(style.borderTopLeftRadius) || 0;
    const isBare =
      node.matches('button') &&
      (rect.height > RK_SHAPE_BUTTON_MAX_PX ||
        (style.backgroundColor === RK_SHAPE_CLEAR && style.backgroundImage === 'none'));
    if (node.matches(RK_SHAPE_SOLIDS) && !isBare) {
      const isRound = style.borderTopLeftRadius.endsWith('%');
      add(0, rect, isRound ? rect.height / 2 : radius || RK_SHAPE_TEXT_RADIUS_PX);
      return;
    }
    if (node.matches(RK_SHAPE_CARDS)) add(1, rect, radius);
    rkWalkShapes(node, add, isFull);
  });
}
function rkAddTextShapes(text, add) {
  if (!text.data.trim()) return;
  const range = document.createRange();
  range.selectNodeContents(text);
  const box = text.parentElement.getBoundingClientRect();
  [...range.getClientRects()].slice(0, RK_SHAPE_TEXT_LINES).forEach((line) => {
    const { left, top, height } = line;
    const width = Math.min(line.right, box.right) - left;
    const bar = height * RK_SHAPE_TEXT_RATIO;
    add(0, new DOMRect(left, top + (height - bar) / 2, width, bar), RK_SHAPE_TEXT_RADIUS_PX);
  });
}
function rkRememberShape(host, key) {
  if (!host.isConnected || document.hidden || host.classList.contains('rk-attend')) return;
  const { width, height } = host.getBoundingClientRect();
  const block = host.closest('.bloc');
  const isAside = !!block && block.style.display === 'none' && !!block.closest('.diapo.active');
  if (width > 0)
    window.rkGhost.write(key, {
      height: Math.round(height),
      shapes: rkCollectShapes(host, height),
    });
  else if (isAside) window.rkGhost.write(key, { height: 0, shapes: [] });
}
function rkRememberSoon(host, key) {
  setTimeout(() => rkRememberShape(host, key), RK_SHAPE_RECORD_DELAY_MS);
}
function rkHoldLoading(host, { key, guess }) {
  const memory = window.rkGhost.read(key);
  const { height, shapes } = memory || window.rkGhost.guess(guess);
  const layer = window.rkGhost.paint(shapes);
  const stepsAside = !!memory && !height;
  host.classList.add('rk-attend');
  host.setAttribute('aria-busy', 'true');
  host.style.minHeight = height + 'px';
  host.appendChild(layer);
  if (stepsAside) hideEnclosingBlock(host, true);
  const giveUp = setTimeout(() => {
    layer.classList.add('rk-ghost-muet');
    layer.appendChild(el('span', 'rk-ghost-mot', RK_LOADING_GIVE_UP_TEXT));
  }, RK_LOADING_GIVE_UP_MS);
  let isSettled = false;
  return (isLoaded = true) => {
    if (isSettled) return;
    isSettled = true;
    clearTimeout(giveUp);
    layer.remove();
    host.classList.remove('rk-attend');
    host.removeAttribute('aria-busy');
    host.style.minHeight = '';
    if (stepsAside) hideEnclosingBlock(host, false);
    if (isLoaded) rkRememberSoon(host, key);
  };
}
let rkPageShapeTimer = 0;
function rkRememberPage() {
  clearTimeout(rkPageShapeTimer);
  rkPageShapeTimer = setTimeout(() => {
    const isCovered = document.querySelector('#rk-lecteur,#rk-feuille,.rk-menu.ouvert');
    const isWaiting = document.querySelector('.diapo.active .rk-attend');
    if (document.hidden || window.scrollY > 0 || isCovered || RK_VIEW_STATE !== 'tableau') return;
    if (isWaiting) {
      rkRememberPage();
      return;
    }
    window.rkGhost.write('page:' + currentTabId(), {
      shapes: rkCollectShapes(document.body, window.innerHeight),
    });
  }, RK_SHAPE_RECORD_DELAY_MS);
}
