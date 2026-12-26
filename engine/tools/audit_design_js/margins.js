(zone) => {
  const isTransparent = c => c === 'transparent' || /, 0\)$/.test(c);
  const bgOf = el => { for (let x = el.parentElement; x; x = x.parentElement) { const c = getComputedStyle(x).backgroundColor; if (!isTransparent(c)) return c; } return ''; };
  const seen = new Map();
  const isFrame = el => { if (seen.has(el)) return seen.get(el); const s = getComputedStyle(el), b = el.getBoundingClientRect();
    const borders = ['Top', 'Right', 'Bottom', 'Left'].filter(c => parseFloat(s['border' + c + 'Width']) > 0 && s['border' + c + 'Style'] !== 'none' && !isTransparent(s['border' + c + 'Color'])).length;
    const shadow = s.boxShadow.split(/,(?![^(]*\))/).some(x => x !== 'none' && !x.includes('inset'));
    const ok = !el.matches('button,a.rk-btn,a.btn,label,td,th,tr,table,svg') && b.width >= 90 && b.height >= 44 && (borders >= 3 || (parseFloat(s.borderTopLeftRadius) >= 6 && (shadow || (!isTransparent(s.backgroundColor) && s.backgroundColor !== bgOf(el)))));
    seen.set(el, ok); return ok; };
  const tight = new Map(), root = document.querySelector(zone); if (!root) return [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) { const node = walker.currentNode, pe = node.parentElement;
    if (!node.nodeValue.trim() || pe.closest('svg,script,style,button,input,select') || (pe.closest('details:not([open])') && !pe.closest('summary')) || getComputedStyle(pe).visibility === 'hidden') continue;
    let frame = pe; while (frame && !isFrame(frame)) frame = frame.parentElement; if (!frame) continue;
    const range = document.createRange(); range.selectNodeContents(node); const s = getComputedStyle(frame), b = frame.getBoundingClientRect();
    for (let {top, bottom, left, right} of range.getClientRects()) { let hidden = false;
      for (let x = pe; x !== frame; x = x.parentElement) { const o = getComputedStyle(x), v = x.getBoundingClientRect(); if (parseFloat(o.opacity) === 0) hidden = true; if (o.overflowX !== 'visible') { left = Math.max(left, v.left); right = Math.min(right, v.right); } if (o.overflowY !== 'visible') { top = Math.max(top, v.top); bottom = Math.min(bottom, v.bottom); } }
      if (hidden || right - left < 1 || bottom - top < 1) continue;
      const gap = {top: top - b.top - parseFloat(s.borderTopWidth), bottom: b.bottom - parseFloat(s.borderBottomWidth) - bottom, left: left - b.left - parseFloat(s.borderLeftWidth), right: b.right - parseFloat(s.borderRightWidth) - right};
      if (/auto|scroll/.test(s.overflowX)) delete gap.left, delete gap.right;
      if (/auto|scroll/.test(s.overflowY) || frame.classList.contains('coupe')) delete gap.bottom;
      for (const [side, px] of Object.entries(gap)) if (px < 6) { const key = (frame.className || frame.tagName) + ', ' + side; if (!(tight.get(key) <= px)) tight.set(key, px); } } }
  return [...tight].map(([key, px]) => 'text too close to edge: ' + key + ' ' + Math.round(px) + ' px'); }