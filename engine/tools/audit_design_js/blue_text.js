(zone) => {
  const toRgba = c => { const m = c.match(/[\d.]+/g); if (!m) return null; const v = m.map(Number); return c.startsWith('color(') ? [v[0] * 255, v[1] * 255, v[2] * 255, v[3] ?? 1] : [v[0], v[1], v[2], v[3] ?? 1]; };
  const isAccentBlue = c => { const m = toRgba(c); if (!m || m[3] < .5) return false; const [r, g, b] = m, hi = Math.max(r, g, b), lo = Math.min(r, g, b); if (hi !== b || hi < 100 || hi === lo) return false;
    const hue = 60 * (r - g) / (hi - lo) + 240; return (hi - lo) / hi > .42 && hue >= 219 && hue <= 233; };
  const found = new Set();
  for (const root of document.querySelectorAll(zone + ', .rk-onglets')) { const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) { const node = walker.currentNode, pe = node.parentElement; if (!node.nodeValue.trim() || !pe || pe.closest('svg,script,style,option,.rk-viz')) continue;
      const s = getComputedStyle(pe), b = pe.getBoundingClientRect(); if (!isAccentBlue(s.color) || s.visibility === 'hidden' || !b.width || !b.height) continue;
      found.add('accent-blue text: ' + (pe.className || pe.tagName.toLowerCase() + ' in ' + pe.parentElement.className) + ' "' + node.nodeValue.trim().slice(0, 28) + '"'); } }
  return [...found]; }