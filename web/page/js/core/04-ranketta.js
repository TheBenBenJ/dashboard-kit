const RK_READING_ICON = 'livre';
const RK_BRAND_MARK =
  '<svg viewBox="11 11 42 42" aria-hidden="true">' +
  '<rect x="11" y="11" width="17" height="42" rx="2.8"/>' +
  '<path d="M34.4 11H37.5A15.5 15.5 0 0 1 53 26.5V27.4Q53 30.2 50.2 30.2H34.4Q31.6 30.2 31.6' +
  ' 27.4V13.8Q31.6 11 34.4 11Z"/>' +
  '<path d="M34.4 33.8H50.2Q53 33.8 53 36.6V37.5A15.5 15.5 0 0 1 37.5 53H34.4Q31.6 53 31.6' +
  ' 50.2V36.6Q31.6 33.8 34.4 33.8Z"/></svg>';
const RK_FILLED_VIEWBOX_SIZE = 256;
const RK_OUTLINE_VIEWBOX_SIZE = 24;
let RK_VIEW_STATE = (() => {
  try {
    return sessionStorage.getItem('rk:vue') || 'tableau';
  } catch (error) {
    return 'tableau';
  }
})();
let RK_QUIET_REFRESH = false;
const RK_GLYPHS = {
  magnifier: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M9 4v16"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  arrowUp: '<path d="M7 17 17 7M8 7h9v9"/>',
  arrowDown: '<path d="M7 7l10 10M17 8v9H8"/>',
  cross: '<path d="M18 6 6 18M6 6l12 12"/>',
  dots:
    '<circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/>' +
    '<circle cx="19" cy="12" r="1.7"/>',
  sliders:
    '<path d="M4 7h8M16 7h4M4 17h4M12 17h8"/><circle cx="14" cy="7" r="2"/>' +
    '<circle cx="10" cy="17" r="2"/>',
};
function rkSvg(path, className) {
  const filledName = Object.keys(RK_FILLED_GLYPHS).filter((name) => RK_GLYPHS[name] === path)[0];
  if (filledName)
    return (
      '<svg viewBox="0 0 ' +
      RK_FILLED_VIEWBOX_SIZE +
      ' ' +
      RK_FILLED_VIEWBOX_SIZE +
      '" aria-hidden="true" class="plein' +
      (className ? ' ' + className : '') +
      '">' +
      RK_FILLED_GLYPHS[filledName] +
      '</svg>'
    );
  return (
    '<svg viewBox="0 0 ' +
    RK_OUTLINE_VIEWBOX_SIZE +
    ' ' +
    RK_OUTLINE_VIEWBOX_SIZE +
    '" aria-hidden="true"' +
    (className ? ' class="' + className + '"' : '') +
    '>' +
    path +
    '</svg>'
  );
}
function rkGlyphIcon(text, sectionId) {
  const lowered = (text || '').toLowerCase();
  const rule = RK_GLYPH_ICON_RULES.find(({ pattern }) => pattern.test(lowered));
  if (rule) return rule.icon;
  return ICONS[sectionId] ? sectionId : 'activite';
}
function rkBulletDot(item) {
  const found = String(item.note || '').match(/([+\-−]\s?\d[\d  ]*(?:[,.]\d+)?\s?%)/);
  if (!found) return null;
  const falling = /^[\-−]/.test(found[1]);
  const chip = el('span', 'rk-puce' + (falling ? ' bas' : ''));
  chip.innerHTML = rkSvg(falling ? RK_GLYPHS.arrowDown : RK_GLYPHS.arrowUp);
  chip.appendChild(document.createTextNode(found[1].replace(/^[+\-−]\s?/, '')));
  return chip;
}
function rkTrendArrow(value) {
  const text = String(value || '').trim();
  if (!/^[+\-−]\s?\d[\d  ]*(?:,\d+)?\s?%$/.test(text)) return null;
  const falling = /^[\-−]/.test(text);
  const arrow = el('span', 'rk-puce' + (falling ? ' bas' : ''));
  arrow.innerHTML = rkSvg(falling ? RK_GLYPHS.arrowDown : RK_GLYPHS.arrowUp);
  return arrow;
}
const RK_NBSP_UNIT_SOURCE =
  '(\\d) (?=(?:h|min|minutes?|s|Mo|Go|€|%|°C?|km|bpm|ms|W|kWh|jours?|semaines?|mois|ans?|fois|janv\\.|févr\\.|mars|' +
  'avr\\.|avril|mai|juin|juil\\.|' +
  'août|sept\\.|oct\\.|nov\\.|déc\\.)(?![\\wà-ÿ]))';
function rkFormatNbsp(text) {
  return String(text == null ? '' : text)
    .replace(/(\d) (?=\d{3}(?!\d))/g, '$1 ')
    .replace(new RegExp(RK_NBSP_UNIT_SOURCE, 'g'), '$1 ')
    .replace(/\bh (?=\d)/g, 'h ');
}
function rkSplitDuelNote(note) {
  const text = String(note || '');
  const cut = text.lastIndexOf(', ');
  const title = cut < 0 ? text : text.slice(0, cut);
  const detail = cut < 0 ? '' : text.slice(cut + 2);
  const pair = title.match(/^(.+?) - (.+)$/);
  return {
    title: pair ? pair[1] + ' – ' + pair[2] : title,
    detail,
    teams: pair ? [pair[1], pair[2]] : null,
  };
}
function rkBuildEmblem(source, name) {
  const isFlag = /\/countries\//.test(source);
  const wrapper = el('span', 'rk-ecu-w ' + (isFlag ? 'flag' : 'club'));
  const image = rkImg(source);
  image.onerror = () => wrapper.remove();
  wrapper.title = name;
  wrapper.appendChild(image);
  return wrapper;
}
function rkBuildDuelBand(item) {
  const { title, detail, teams } = rkSplitDuelNote(item.note);
  const band = el('div', 'rk-duel');
  const emblems = el('span', 'rk-duel-ic');
  (teams || [title]).forEach((name, index) => {
    const source = (item.logos && item.logos[index]) || (teams && rkResolveClub(name));
    if (source) emblems.appendChild(rkBuildEmblem(source, name));
  });
  if (emblems.children.length) band.appendChild(emblems);
  const meta = el('span', 'rk-duel-t');
  meta.title = item.note;
  meta.appendChild(el('b', null, title));
  if (detail) meta.appendChild(el('span', null, rkFormatNbsp(detail)));
  band.appendChild(meta);
  return band;
}
const RK_KPI_LONG_VALUE_LENGTH = 9;
const RK_KPI_VERY_LONG_VALUE_LENGTH = 13;
const RK_KPI_SINGLE_ROW_MAX = 5;
function rkKpiIconName(item, themeId, taken) {
  const iconName = item.ico ? item.ico : rkPickIcon(item, item.theme || themeId, taken).icon;
  return item.ico || iconName;
}
function rkKpiApplyTint(cell, item) {
  const subject = rkApplyAllIcons(item.libelle + ' ' + item.valeur)[0];
  cell.style.setProperty('--t', (subject && RK_COLORS[subject.tone]) || RK_COLORS.bleu);
  if (item.teinte) cell.style.setProperty('--t', 'var(--' + item.teinte + ')');
}
function rkKpiLeadIcon(domain, iconName, onFail) {
  const icon = el('i', 'rk-kpi-ic');
  if (!domain) {
    icon.appendChild(createIcon(iconName));
    return icon;
  }
  icon.classList.add('rk-a-logo');
  const image = rkImg(domain);
  image.onerror = () => {
    image.remove();
    icon.classList.remove('rk-a-logo');
    icon.insertBefore(createIcon(iconName), icon.firstChild);
    if (onFail) onFail();
  };
  icon.appendChild(image);
  return icon;
}
function rkKpiValueRow(item, themeId) {
  const row = el('div', 'rk-kpi-v');
  const figure = el('b', null, item.valeur);
  const valueLength = String(item.valeur || '').length;
  if (valueLength > RK_KPI_LONG_VALUE_LENGTH)
    figure.className = valueLength > RK_KPI_VERY_LONG_VALUE_LENGTH ? 'long tlong' : 'long';
  row.appendChild(figure);
  if (item.badge) row.appendChild(item.badge);
  const trend = rkBulletDot(item) || (themeId === 'finances' ? rkTrendArrow(item.valeur) : null);
  if (trend) row.appendChild(trend);
  return row;
}
function rkKpiAppendDetails(cell, item, { duel, quote }) {
  if (duel && item.note) cell.appendChild(rkBuildDuelBand(item));
  else if (item.note) {
    const note = el('span', null, rkFormatNbsp(quote ? item.note + ' · courbe 3 mois' : item.note));
    note.title = item.note;
    cell.appendChild(note);
  }
  if (item.viz) cell.appendChild(item.viz);
  else if (!item.sans_visuel)
    try {
      const visual = rkBuildKpiVisual(item, briefs[dayIndex]);
      if (visual) cell.appendChild(visual);
    } catch (error) {
    }
}
function rkKpiCell(item, { index, columns, count, themeId, duel, taken }) {
  const cell = el(
    item.theme ? 'button' : 'div',
    'rk-kpi' + (index >= columns ? ' r2' : '') + (index % columns === 0 ? ' d' : '')
  );
  if (item.theme) {
    cell.type = 'button';
    cell.onclick = () => {
      const target = briefs[dayIndex].themes.findIndex((theme) => theme.id === item.theme);
      if (target >= 0) {
        goToTheme(target);
        rkShowScreenTop();
      }
    };
  }
  const iconName = rkKpiIconName(item, themeId, taken);
  rkKpiApplyTint(cell, item);
  const quote = /meilleure|moins bonne/i.test(item.libelle)
    ? rkFindMarketQuote(briefs[dayIndex], item.note)
    : null;
  const brandDomain = rkKpiBrandDomain(item, themeId, quote);
  if (!brandDomain) rkKpiApplyScene(cell, item, themeId);
  else
    rkPaintBackdrop(cell, rkRenderBrandIcon(brandDomain), { logo: true });
  if (!item.sans_icone)
    cell.appendChild(
      rkKpiLeadIcon(brandDomain, iconName, () => {
        rkPaintBackdrop(cell, null);
      })
    );
  if (item.bulle) cell.title = item.bulle;
  cell.appendChild(el('small', null, rkFormatNbsp(item.libelle)));
  cell.appendChild(rkKpiValueRow(item, themeId));
  rkKpiAppendDetails(cell, item, { duel, quote });
  rkObserveAnimations(cell);
  if (index === count - 1 && count % columns)
    cell.style.gridColumn = 'span ' + (columns - (count % columns) + 1);
  return cell;
}
function rkKpiBanner(items, bandSectionId, fixedColumns) {
  const duel = bandSectionId === 'foot';
  const band = el(
    'div',
    'rk-kpis' + (fixedColumns ? ' rk-kpis-fixe' : '') + (duel ? ' rk-kpis-duel' : '')
  );
  const inner = el('div', 'rk-kpis-in');
  const count = items.length;
  const columns = fixedColumns || (count <= RK_KPI_SINGLE_ROW_MAX ? count : Math.ceil(count / 2));
  const taken = {};
  inner.style.setProperty('--n', columns);
  items.forEach((item, index) => {
    inner.appendChild(
      rkKpiCell(item, { index, columns, count, themeId: bandSectionId, duel, taken })
    );
  });
  band.appendChild(inner);
  return band;
}
const RK_FRAME_HEADLESS_PADDING_PX = 6;
function rkFindFrameHeading(node, block) {
  if (!node.querySelector) return { heading: null, subtitle: null };
  let heading = node.querySelector(
    ':scope > h4, :scope > .liste-tete h4, :scope > .tv-tete h4, :scope > .pap-tete h4'
  );
  if (
    heading &&
    block.titre &&
    heading.textContent.trim() !== String(block.titre).trim() &&
    !node.matches('.graphe,.repas')
  )
    heading = null;
  const next = heading && heading.nextElementSibling;
  const subtitle = next && next.classList.contains('sous') ? next : null;
  return { heading, subtitle };
}
function rkRemoveFrameHeading(node, heading, subtitle) {
  let parent = heading.parentNode;
  heading.remove();
  if (subtitle) subtitle.remove();
  while (parent && parent !== node && !parent.children.length && !parent.textContent.trim()) {
    const grandParent = parent.parentNode;
    parent.remove();
    parent = grandParent;
  }
}
function rkBuildFrameHeader(block, title, { hint, live } = {}) {
  const mark = block.type === 'analyse' ? createIcon(RK_READING_ICON, 'rk-ia') : null;
  const meta = typeof rkChartHeaderMeta === 'function' ? rkChartHeaderMeta(block) : null;
  const isChart = Boolean(meta && (meta.figure || meta.pill));
  const header = rkBuildCardHeader({ title, mark, description: isChart ? null : live });
  if (isChart) {
    header.classList.add('rk-ch-ent');
    header.appendChild(el('span', 'rk-ch-val', meta.figure || ''));
    header.title = meta.subtitle || hint || '';
    if (meta.pill) {
      const pill = el('span', 'rk-ch-pil');
      if (meta.pillDot) {
        const dot = el('i');
        dot.style.background = meta.pillDot;
        pill.appendChild(dot);
      }
      pill.appendChild(document.createTextNode(meta.pill));
      header.appendChild(pill);
    }
    return header;
  }
  if (hint) header.title = hint;
  return header;
}
function rkPaintSky(frame, block) {
  const sky =
    block.type === 'analyse' ? RK_READING_VEILS[block.sur_titre] : RK_CARD_SKIES[block.type];
  if (sky) frame.classList.add(sky);
}
const RK_TITLED_FRAME_TYPES = ['indice', 'barres_mois', 'muscu', 'enveloppes'];
const RK_READING_TITLE = 'Lecture du jour';
function rkKpiBandItems(items) {
  return (items || []).map((item) => ({
    libelle: item.libelle,
    valeur: item.valeur,
    note: item.note,
    serie: item.serie,
    detail: item.detail,
    logos: item.logos,
    ico: item.ico,
    teinte: item.teinte,
    marque: item.marque,
    visuel: item.visuel,
  }));
}
function rkReplaceWithFrame(wrapper, render, { block, title, description } = {}) {
  wrapper.textContent = '';
  wrapper.appendChild(rkCardFrame(render(), { block, title, description }));
}
function rkWrapKpisBlock(wrapper, block, theme) {
  const strip = wrapper.querySelector('.kpis');
  if (strip) wrapper.replaceChild(rkKpiBanner(rkKpiBandItems(block.items), theme.id), strip);
}
function rkWrapTwoColumnsBlock(wrapper, block) {
  const columns = wrapper.querySelector(':scope > .deux');
  if (!columns) return;
  [].slice.call(columns.children).forEach((child, index) => {
    const childBlock = (block.blocs || [])[index] || {};
    if (childBlock.type === 'kpis') return;
    const nextSibling = child.nextSibling;
    const title = childBlock.type === 'analyse' ? childBlock.sur_titre || RK_READING_TITLE : null;
    const frame = rkCardFrame(child, { block: childBlock, title });
    columns.insertBefore(frame, nextSibling);
  });
}
const RK_PATH_DECIMALS = 1;
const RK_SMOOTH_MIN_POINTS = 3;
const RK_BEZIER_HANDLE_DIVISOR = 3;
const RK_MONOTONE_MAX_TANGENT = 3;
function rkMonotoneTangents(slopes, count) {
  const tangents = [slopes[0]];
  tangents[count - 1] = slopes[count - 2];
  for (let index = 1; index < count - 1; index++)
    tangents[index] =
      slopes[index - 1] * slopes[index] <= 0 ? 0 : (slopes[index - 1] + slopes[index]) / 2;
  for (let index = 0; index < count - 1; index++) {
    if (!slopes[index]) {
      tangents[index] = 0;
      tangents[index + 1] = 0;
      continue;
    }
    const alpha = tangents[index] / slopes[index];
    const beta = tangents[index + 1] / slopes[index];
    const sumSquares = alpha * alpha + beta * beta;
    if (sumSquares > RK_MONOTONE_MAX_TANGENT * RK_MONOTONE_MAX_TANGENT) {
      const scale = RK_MONOTONE_MAX_TANGENT / Math.sqrt(sumSquares);
      tangents[index] = scale * alpha * slopes[index];
      tangents[index + 1] = scale * beta * slopes[index];
    }
  }
  return tangents;
}
function rkSmoothPath(points) {
  const count = points.length;
  const widths = [];
  const slopes = [];
  for (let index = 0; index < count - 1; index++) {
    widths[index] = points[index + 1].x - points[index].x;
    slopes[index] = widths[index] ? (points[index + 1].y - points[index].y) / widths[index] : 0;
  }
  const tangents = rkMonotoneTangents(slopes, count);
  const fixed = (number) => number.toFixed(RK_PATH_DECIMALS);
  let path = 'M' + fixed(points[0].x) + ',' + fixed(points[0].y);
  for (let index = 0; index < count - 1; index++) {
    const handle = widths[index] / RK_BEZIER_HANDLE_DIVISOR;
    const from = points[index];
    const to = points[index + 1];
    path +=
      ' C' +
      fixed(from.x + handle) +
      ',' +
      fixed(from.y + tangents[index] * handle) +
      ' ' +
      fixed(to.x - handle) +
      ',' +
      fixed(to.y - tangents[index + 1] * handle) +
      ' ' +
      fixed(to.x) +
      ',' +
      fixed(to.y);
  }
  return path;
}
function rkSmoothPolyline(line) {
  const points = (line.getAttribute('points') || '')
    .trim()
    .split(/\s+/)
    .map((pair) => {
      const [x, y] = pair.split(',');
      return { x: parseFloat(x), y: parseFloat(y) };
    })
    .filter(({ x, y }) => !isNaN(x) && !isNaN(y));
  const goesBack = points.some((point, index) => index && point.x < points[index - 1].x);
  if (points.length < RK_SMOOTH_MIN_POINTS || goesBack) return;
  const path = document.createElementNS(SVG_NAMESPACE, 'path');
  for (let index = 0; index < line.attributes.length; index++) {
    const attribute = line.attributes[index];
    if (attribute.name !== 'points') path.setAttribute(attribute.name, attribute.value);
  }
  path.setAttribute('d', rkSmoothPath(points));
  path.setAttribute('fill', 'none');
  path.setAttribute('class', ((line.getAttribute('class') || '') + ' rk-lisse').trim());
  line.parentNode.replaceChild(path, line);
}
function rkSmoothCharts(root) {
  root.querySelectorAll('.graphe svg polyline, .cote svg polyline').forEach(rkSmoothPolyline);
}
function rkBuildSectionTab(brief, tabIndex, activeIndex) {
  const theme = brief.themes[tabIndex];
  const button = el('button');
  button.type = 'button';
  button.setAttribute('role', 'tab');
  button.setAttribute('aria-selected', tabIndex === activeIndex ? 'true' : 'false');
  button.appendChild(document.createTextNode(theme.accueil ? 'Vue d’ensemble' : theme.titre));
  const itemCount = countThemeItems(theme, brief);
  if (itemCount) button.appendChild(el('span', 'rk-badge', String(itemCount)));
  button.onclick = () => {
    goToTheme(tabIndex);
    rkShowScreenTop();
  };
  return button;
}
function rkBuildSections(section, theme) {
  if (!theme.parties) return;
  const storageKey = 'rk-partie-' + theme.id;
  let active = theme.parties[0].id;
  try {
    const saved = localStorage.getItem(storageKey);
    if (theme.parties.some((part) => part.id === saved)) active = saved;
  } catch (error) {
  }
  const bar = el('div', 'rk-parties');
  const buttons = {};
  bar.setAttribute('role', 'group');
  function choose(id) {
    active = id;
    section.dataset.partieActive = id;
    const summary = section.querySelector(':scope > p.meteo');
    const part = theme.parties.filter((entry) => entry.id === id)[0];
    if (summary) summary.textContent = part.resume || theme.resume || '';
    [].slice.call(section.children).forEach((child) => {
      if (child.dataset && child.dataset.partie) {
        const parts = child.dataset.partie.split(/\s+/);
        child.hidden = !parts.includes(id) && !parts.includes('all');
      }
    });
    theme.parties.forEach((entry) => {
      buttons[entry.id].setAttribute('aria-pressed', entry.id === id ? 'true' : 'false');
    });
    try {
      localStorage.setItem(storageKey, id);
    } catch (error) {
    }
  }
  theme.parties.forEach((part) => {
    const button = el('button', null, part.titre);
    button.type = 'button';
    button.onclick = () => {
      choose(part.id);
      section.rkRevealPart();
    };
    buttons[part.id] = button;
    bar.appendChild(button);
  });
  section.insertBefore(bar, section.firstChild);
  section.rkRevealPart = () => {
    if (section.classList.contains('active')) rkRevealInBar(bar, buttons[active]);
  };
  section.rkPartie = (wanted) => {
    const id = rkPickSectionPart(theme.parties, wanted, active);
    if (!id) return;
    choose(id);
    section.rkRevealPart();
  };
  choose(active);
}
function rkRevealInBar(bar, button) {
  const frame = bar.getBoundingClientRect();
  const box = button.getBoundingClientRect();
  if (box.right > frame.right) bar.scrollLeft += box.right - frame.right;
  else if (box.left < frame.left) bar.scrollLeft -= frame.left - box.left;
}
function rkPickSectionPart(parts, wanted, active) {
  const known = parts.map((part) => part.id);
  const asked = String(wanted || '')
    .split(/\s+/)
    .filter((id) => known.includes(id));
  if (!asked.length) return null;
  return asked.includes(active) ? active : asked[0];
}
function rkScrollToSection(themeIndex, partId) {
  goToTheme(themeIndex);
  const section = document.querySelectorAll('#scene .diapo')[themeIndex];
  if (partId && section && section.rkPartie) section.rkPartie(partId);
}
const RK_CHECKERBOARD_MIN_WIDTH_PX = 1100;
const RK_PHONE_MAX_WIDTH_PX = 860;
const RK_CHECKERBOARD_HEAD_COUNT = 4;
const RK_CHECKERBOARD_COLUMNS = 2;
function rkFrameSectionBlocks(section, theme) {
  const wrappers = [].slice.call(section.querySelectorAll(':scope > .bloc'));
  wrappers.forEach((wrapper, index) => {
    const block = (theme.blocs || [])[index];
    if (block && block.partie) {
      wrapper.dataset.partie = Array.isArray(block.partie) ? block.partie.join(' ') : block.partie;
    }
    if (!block) return;
    try {
      rkWrapBlock(wrapper, block, theme);
    } catch (error) {
      console.error(error);
    }
  });
  return wrappers;
}
function rkMoveKpisToTop(section) {
  const kpiBlock = section.querySelector(':scope > .bloc[data-type="kpis"]');
  const first = section.querySelector(':scope > .bloc');
  if (!kpiBlock || !first || kpiBlock === first) return;
  const after = first.dataset.type === 'analyse' ? first.nextSibling : first;
  if (after !== kpiBlock) section.insertBefore(kpiBlock, after);
}
function rkBuildCheckerboardPair(section, theme, { reading, figures, items, pairIndex }) {
  const head = items.slice(0, RK_CHECKERBOARD_HEAD_COUNT);
  const rest = items.slice(RK_CHECKERBOARD_HEAD_COUNT);
  const grid = el('div', 'rk-damier' + (pairIndex % 2 === 1 ? ' inverse' : ''));
  if (reading.dataset.partie) grid.dataset.partie = reading.dataset.partie;
  section.insertBefore(grid, reading);
  grid.appendChild(reading);
  grid.appendChild(figures);
  const source = figures.querySelector('.rk-kpis');
  const cols = head.length <= 2 ? 1 : RK_CHECKERBOARD_COLUMNS;
  const banner = rkKpiBanner(head, theme.id, cols);
  if (source) figures.replaceChild(banner, source);
  else figures.appendChild(banner);
  if (!rest.length) return;
  const extra = el('div', 'bloc');
  extra.dataset.type = 'kpis';
  if (reading.dataset.partie) extra.dataset.partie = reading.dataset.partie;
  extra.appendChild(rkKpiBanner(rest, theme.id));
  section.insertBefore(extra, grid.nextSibling);
}
function rkBuildCheckerboard(section, theme, wrappers) {
  if (window.innerWidth <= RK_CHECKERBOARD_MIN_WIDTH_PX || theme.id === 'budget') return;
  const children = [].slice.call(section.children);
  let pairIndex = 0;
  for (let index = 0; index < children.length - 1; index++) {
    const reading = children[index];
    const figures = children[index + 1];
    const isPair =
      reading.dataset &&
      reading.dataset.type === 'analyse' &&
      figures.dataset &&
      figures.dataset.type === 'kpis' &&
      !reading.closest('.rk-damier');
    if (!isPair) continue;
    const figuresBlock = (theme.blocs || [])[wrappers.indexOf(figures)];
    if (!figuresBlock || !(figuresBlock.items || []).length) continue;
    const items = rkKpiBandItems(figuresBlock.items);
    rkBuildCheckerboardPair(section, theme, { reading, figures, items, pairIndex });
    pairIndex++;
    index++;
  }
}
function rkPlaceHomeFigures(brief) {
  const journal = document.getElementById('journal');
  const hero = document.querySelector('.journee.hero');
  if (!journal || !(brief.chiffres || []).length) return;
  document.querySelectorAll('.rk-kpis.accueil').forEach((strip) => {
    strip.remove();
  });
  const band = rkKpiBanner(brief.chiffres, 'accueil');
  band.classList.add('accueil');
  if (window.innerWidth > RK_PHONE_MAX_WIDTH_PX || !hero || !hero.parentNode) {
    journal.appendChild(band);
    return;
  }
  const next = hero.nextSibling;
  const after = next && next.classList && next.classList.contains('jour-agenda') ? next : hero;
  after.parentNode.insertBefore(band, after.nextSibling);
}
const RK_BUDGET_ROW_CARDS = ['.mvb', '.bk-remb', '.rk-alim-carte'];
function rkLayoutBudgetTop(section) {
  const root = section.querySelector(':scope > .bloc[data-type="budget_mois"] .bk');
  if (!root) return;
  const row = el('div', 'bk-trio');
  RK_BUDGET_ROW_CARDS.forEach((selector) => {
    const card = section.querySelector(':scope > .bloc ' + selector);
    if (card) row.appendChild(card.closest('.bloc'));
  });
  if (row.children.length) root.appendChild(row);
}
function rkDecoratePage(brief) {
  document.querySelectorAll('#scene .diapo').forEach((section, index) => {
    const theme = brief.themes[index];
    if (!theme || theme.accueil || section.dataset.hydrated !== '1') return;
    rkDecorateSlide(section, theme);
  });
  rkPlaceHomeFigures(brief);
  homePaintTopHalos();
  rkRenderContextPanel();
}
function rkReadingSubtabs(view) {
  try {
    sessionStorage.setItem('rk:lect', view);
  } catch (error) {
  }
  const page = document.getElementById('rk-lecture');
  if (page) page.classList.toggle('savoir', view === 'savoir');
  document.querySelectorAll('#rk-onglets button').forEach((button) => {
    button.setAttribute('aria-selected', button.dataset.sous === view ? 'true' : 'false');
  });
  window.scrollTo(0, 0);
}
function rkRememberViewMode(mode) {
  RK_VIEW_STATE = mode;
  try {
    sessionStorage.setItem('rk:vue', mode);
  } catch (error) {
  }
  document.querySelectorAll('.rk-bascule button').forEach((button) => {
    button.setAttribute('aria-pressed', button.dataset.vue === mode ? 'true' : 'false');
  });
}
function rkIsBoardView() {
  rkRememberViewMode('tableau');
  const page = document.getElementById('rk-lecture');
  if (page) page.classList.remove('active');
}
function rkBuildReadingTabs(strip) {
  strip.textContent = '';
  const selected = (() => {
    try {
      return sessionStorage.getItem('rk:lect') || 'lectures';
    } catch (error) {
      return 'lectures';
    }
  })();
  RK_READING_TABS.forEach(({ id, icon, label }) => {
    const button = el('button');
    button.type = 'button';
    button.dataset.sous = id;
    button.setAttribute('aria-selected', selected === id ? 'true' : 'false');
    button.appendChild(createIcon(icon));
    button.appendChild(document.createTextNode(label));
    button.onclick = () => {
      rkReadingSubtabs(id);
    };
    strip.appendChild(button);
  });
  rkReadingSubtabs(selected);
}
function rkSetViewMode(mode) {
  if (mode === 'tableau') {
    rkIsBoardView();
    goToTheme(themeIndex);
    return;
  }
  rkRememberViewMode('lecture');
  document.querySelectorAll('.diapo').forEach((section) => {
    section.classList.remove('active');
  });
  ['journal', 'tuiles'].forEach((id) => {
    const element = document.getElementById(id);
    if (element) element.classList.add('masque');
  });
  let page = document.getElementById('rk-lecture');
  if (!page) {
    rkRenderReadingView(briefs[dayIndex]);
    page = document.getElementById('rk-lecture');
  }
  if (page) page.classList.add('active');
  const strip = document.getElementById('rk-onglets');
  if (strip) rkBuildReadingTabs(strip);
  document.querySelectorAll('#onglets .onglet').forEach((tab) => {
    tab.setAttribute('aria-selected', 'false');
  });
  rkUpdateTabBar(null);
  chatUpdateEntry(null);
  window.scrollTo(0, 0);
}
const RK_REFRESH_COOLDOWN_MS = 25000;
function rkCloseContextModal() {
  const overlay = document.getElementById('rk-lecteur');
  if (overlay && overlay.classList.contains('rk-ctx') && overlay.__close) overlay.__close();
}
const RK_NAV_GROUP_ORDER_BASE = 10;
const RK_NAV_GROUP_ORDER_STEP = 100;
const RK_NAV_ADMIN_ORDER_BASE = 701;
const RK_NAV_UNGROUPED_ORDER_BASE = 900;
const RK_NAV_MORE_ORDER = 998;
const RK_NAV_FOOTER_ORDER = 999;
const RK_NAV_ADMIN_TITLE_ORDER = 700;
const RK_NAV_BACK_ORDER = 3;
function rkBuildViewSwitch() {
  const wrapper = el('div', 'rk-bascule');
  [
    { mode: 'tableau', label: 'Tableau' },
    { mode: 'lecture', label: 'Lecture' },
  ].forEach(({ mode, label }) => {
    const button = el('button', null, label);
    button.type = 'button';
    button.dataset.vue = mode;
    button.setAttribute('aria-pressed', RK_VIEW_STATE === mode ? 'true' : 'false');
    button.title =
      mode === 'lecture' ? 'Toutes les lectures du jour sur une page' : 'Les rubriques';
    button.onclick = () => {
      rkSetViewMode(mode);
    };
    wrapper.appendChild(button);
  });
  wrapper.style.order = 2;
  return wrapper;
}
function rkOrderSidebarTabs(nav, ids) {
  const orders = {};
  RK_NAV_GROUPS.forEach(({ ids: groupIds }, groupIndex) => {
    groupIds.forEach((id, position) => {
      orders[id] = RK_NAV_GROUP_ORDER_BASE + groupIndex * RK_NAV_GROUP_ORDER_STEP + 2 * position;
    });
  });
  RK_ADMIN.forEach((id, position) => {
    orders[id] = RK_NAV_ADMIN_ORDER_BASE + 2 * position;
  });
  nav.querySelectorAll('.onglet[data-i]').forEach((tab) => {
    const pageIndex = parseInt(tab.dataset.i, 10);
    const id = ids[pageIndex];
    tab.style.order =
      orders[id] !== undefined ? orders[id] : RK_NAV_UNGROUPED_ORDER_BASE + 2 * pageIndex;
    if (RK_NO_LINK_TABS.indexOf(id) >= 0) tab.classList.add('rk-sans-lien');
    if (rkIsAdminTab(id)) tab.classList.add('rk-adm');
  });
  const moreTab = nav.querySelector('.onglet.plus');
  if (moreTab) moreTab.style.order = RK_NAV_MORE_ORDER;
}
function rkBuildSidebarGroupTitles(nav, ids) {
  RK_NAV_GROUPS.forEach(({ title: groupTitle, ids: groupIds }, groupIndex) => {
    const hasTab = groupIds.some((id) => ids.indexOf(id) >= 0);
    const onlyOneLink = groupIds.slice(1).every((id) => RK_NO_LINK_TABS.indexOf(id) >= 0);
    if (!hasTab || onlyOneLink) return;
    const title = el('div', 'rk-groupe', groupTitle);
    title.style.order = RK_NAV_GROUP_ORDER_BASE - 1 + groupIndex * RK_NAV_GROUP_ORDER_STEP;
    nav.appendChild(title);
  });
}
function rkBuildSidebarAdminGroup(nav) {
  const title = el('div', 'rk-groupe rk-adm', 'Administration');
  const back = el('button', 'onglet rk-retour');
  title.style.order = RK_NAV_ADMIN_TITLE_ORDER;
  nav.appendChild(title);
  back.type = 'button';
  back.appendChild(createIcon('tk-retour'));
  back.appendChild(el('span', 'lib', 'Retour au Dashboard'));
  back.style.order = RK_NAV_BACK_ORDER;
  back.onclick = (event) => {
    event.stopPropagation();
    rkSetAdminMode(false);
  };
  nav.appendChild(back);
}
function rkBuildSidebar(brief) {
  const nav = document.getElementById('onglets');
  const reminder = el('div', 'rk-rappel');
  reminder.innerHTML = RK_BRAND_MARK;
  reminder.style.order = 1;
  nav.appendChild(reminder);
  nav.appendChild(rkBuildViewSwitch());
  const ids = brief.themes.map((theme) => theme.id);
  rkOrderSidebarTabs(nav, ids);
  rkBuildSidebarGroupTitles(nav, ids);
  if (RK_ADMIN.some((id) => ids.indexOf(id) >= 0)) rkBuildSidebarAdminGroup(nav);
  const footer = el('div', 'rk-bas');
  const profile = el('div', 'rk-moi');
  const portrait = el('i');
  portrait.appendChild(rkProfilePicture(''));
  profile.appendChild(portrait);
  profile.appendChild(el('span', null, KIT.profile.name));
  profile.appendChild(el('small', null, KIT.profile.place));
  footer.appendChild(profile);
  footer.style.order = RK_NAV_FOOTER_ORDER;
  nav.appendChild(footer);
}
function rkEnsureHeaderBar() {
  const page = document.querySelector('.page');
  const head = page.querySelector('header.tete');
  let bar = document.getElementById('rk-barre');
  if (!bar) {
    bar = el('div', 'rk-barre');
    bar.id = 'rk-barre';
    page.insertBefore(bar, head.nextSibling);
  }
  let tabs = document.getElementById('rk-onglets');
  if (!tabs) {
    tabs = el('div', 'rk-onglets');
    tabs.id = 'rk-onglets';
    tabs.setAttribute('role', 'tablist');
    rkOpenOnLift(tabs);
    page.insertBefore(tabs, bar.nextSibling);
  }
  bar.textContent = '';
  return bar;
}
function rkBuildSidebarToggle() {
  const button = el('button', 'rk-panneau-btn');
  button.type = 'button';
  button.setAttribute('aria-label', 'Replier ou déplier la barre latérale');
  button.title = 'Replier la barre latérale';
  button.innerHTML = rkSvg(RK_GLYPHS.panel, 'rk-ic-desk');
  button.setAttribute(
    'aria-expanded',
    document.body.classList.contains('rk-replie') ? 'false' : 'true'
  );
  button.onclick = () => {
    const folded = !document.body.classList.contains('rk-replie');
    document.body.classList.toggle('rk-replie', folded);
    button.setAttribute('aria-expanded', folded ? 'false' : 'true');
    writeLocalStorage('rk:replie', folded ? '1' : null);
  };
  return button;
}
function rkBuildSpaceButton() {
  const space = el('button', 'rk-espace');
  space.type = 'button';
  const logo = el('span', 'rk-logo');
  logo.innerHTML = RK_BRAND_MARK;
  space.appendChild(logo);
  const name = el('b', null, 'dashboard ');
  name.appendChild(el('span', 'rk-nom-perso', KIT.profile.title));
  space.appendChild(name);
  space.title = 'Vue d’ensemble';
  space.onclick = () => {
    rkIsBoardView();
    goToTheme(0);
    rkShowScreenTop();
  };
  return space;
}
function rkBuildWeatherPill(brief) {
  const weather = (brief.semaine || {}).meteo;
  if (!weather) return null;
  const pill = el('span', 'rk-pil rk-meteo');
  pill.appendChild(el('b', null, weather.tmax + '°'));
  pill.title =
    weather.ville + ' · ' + weather.libelle + ' · ' + weather.tmin + '° à ' + weather.tmax + '°';
  return pill;
}
const RK_ISO_HOURS_START_INDEX = 11;
const RK_ISO_MINUTES_END_INDEX = 16;
function rkBuildUpdatePill(brief) {
  const pill = el('span', 'rk-pil rk-maj');
  const text = el('span');
  pill.appendChild(el('i', 'pt' + (dayIndex > 0 ? ' vieux' : '')));
  text.appendChild(el('span', 'rk-maj-l', 'Mis à jour à '));
  const time = String(brief.genere_a || '').substring(
    RK_ISO_HOURS_START_INDEX,
    RK_ISO_MINUTES_END_INDEX
  );
  text.appendChild(document.createTextNode(rkShortDate(time, 'heure')));
  pill.appendChild(text);
  pill.title =
    'Mis à jour à ' +
    time +
    (dayIndex > 0 ? ' · Archive · ' + rkShortDate(brief.date, 'date+rel') : '');
  return pill;
}
function rkSyncThemeColor() {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  meta.content = getComputedStyle(document.documentElement).backgroundColor;
}
function rkToggleThemeMode() {
  const root = document.documentElement;
  const next = (root.dataset.theme || 'light') === 'dark' ? 'light' : 'dark';
  root.dataset.theme = next;
  writeStorage('perso:mode', next);
  rkSyncThemeColor();
}
function rkBuildProfilePill(brief, sidebarToggle) {
  const wrapper = el('div', 'rk-moi-w');
  const pill = el('button', 'rk-pil rk-moi-pil');
  pill.type = 'button';
  pill.setAttribute('aria-label', 'Menu');
  pill.appendChild(rkProfilePicture('Photo de profil'));
  const { menu, onOpen } = rkBuildProfileMenu(brief, sidebarToggle);
  rkAttachMenu(wrapper, pill, menu, onOpen);
  return wrapper;
}
function rkBuildHeader(brief) {
  const bar = rkEnsureHeaderBar();
  const sidebarToggle = rkBuildSidebarToggle();
  bar.appendChild(sidebarToggle);
  bar.appendChild(rkBuildSpaceButton());
  const filters = el('div', 'rk-filtres');
  const weather = rkBuildWeatherPill(brief);
  filters.appendChild(rkBuildUpdatePill(brief));
  if (weather) filters.appendChild(weather);
  filters.appendChild(rkBuildProfilePill(brief, sidebarToggle));
  bar.appendChild(filters);
  rkBindMenuDismiss();
}
function rkUpdateActiveTab(index) {
  if (!document.body.classList.contains('rk')) return;
  const brief = briefs[dayIndex];
  const theme = brief.themes[index];
  if (!theme) return;
  rkUpdateTabBar(theme.id);
  if (RK_NO_LINK_TABS.indexOf(theme.id) >= 0) {
    const home = document.querySelector(
      '#onglets .onglet[data-i="' + brief.themes.findIndex((entry) => entry.accueil) + '"]'
    );
    if (home) home.setAttribute('aria-selected', 'true');
  }
  const strip = document.getElementById('rk-onglets');
  if (!strip) return;
  strip.textContent = '';
  const group = RK_NAV_GROUPS.concat([{ title: 'Administration', ids: RK_ADMIN }]).find((entry) =>
    entry.ids.includes(theme.id)
  ) || { title: theme.titre, ids: [theme.id] };
  group.ids.forEach((id) => {
    const tabIndex = brief.themes.findIndex((entry) => entry.id === id);
    if (tabIndex < 0) return;
    strip.appendChild(rkBuildSectionTab(brief, tabIndex, index));
  });
  const selected = strip.querySelector('[aria-selected="true"]');
  if (selected)
    strip.scrollLeft +=
      selected.getBoundingClientRect().left -
      strip.getBoundingClientRect().left -
      (strip.clientWidth - selected.offsetWidth) / 2;
  chatUpdateEntry(theme.id);
}
const RK_HEADER_SCROLL_ENTER_PX = 20;
const RK_HEADER_SCROLL_EXIT_PX = 6;
let rkCompactHeaderBound = false;
function rkBindCompactHeader() {
  if (rkCompactHeaderBound) return;
  rkCompactHeaderBound = true;
  const sync = () => {
    const top = window.scrollY || 0;
    const { body } = document;
    if (top > RK_HEADER_SCROLL_ENTER_PX) body.classList.add('rk-defile');
    else if (top <= RK_HEADER_SCROLL_EXIT_PX) body.classList.remove('rk-defile');
  };
  window.addEventListener('scroll', sync, { passive: true });
  sync();
}
