const CHAT_BLOCK_START = /^\s*:::\s*(chiffres|barres|courbe|suites|proposition)\b\s*(.*)$/;
const CHAT_BLOCK_END = /^\s*:::\s*$/;
const CHAT_BLOCKS_AFTER = ['suites', 'proposition'];
const CHAT_FIGURES_MAX = 4;
const CHAT_FIGURES_PER_ROW = 2;
const CHAT_POINTS_MIN = 2;
const CHAT_POINTS_MAX = 31;
const CHAT_COLUMN_LABEL_MAX_CHARS = 8;
const CHAT_FOLLOW_UPS_MAX = 3;
const CHAT_CHART_COLOR = 'serie-1';
function chatAnswerParts(text) {
  const parts = [];
  let open = null;
  text.split('\n').forEach((line) => {
    const start = line.match(CHAT_BLOCK_START);
    if (start) {
      open = { kind: start[1], head: start[2].trim(), lines: [], isClosed: false };
      parts.push(open);
    } else if (CHAT_BLOCK_END.test(line)) {
      if (open) open.isClosed = true;
      open = null;
    } else if (open) {
      if (line.trim()) open.lines.push(line.trim());
    } else {
      const last = parts[parts.length - 1];
      if (last && last.kind === 'texte') last.lines.push(line);
      else parts.push({ kind: 'texte', head: '', lines: [line], isClosed: true });
    }
  });
  return parts;
}
function chatCells(line) {
  return line
    .replace(/^\||\|$/g, '')
    .split('|')
    .map((cell) => cell.replace(/\*\*/g, '').trim());
}
function chatNumber(text) {
  const plain = String(text || '')
    .replace(/[\s\u00a0\u202f]/g, '')
    .replace('\u2212', '-')
    .replace(',', '.');
  return plain ? Number(plain) : NaN;
}
function chatPoints(lines) {
  const points = lines.map((line) => {
    const [label, value] = chatCells(line);
    return { label, value: chatNumber(value) };
  });
  const isReadable = points.every(({ label, value }) => label && Number.isFinite(value));
  const isSized = points.length >= CHAT_POINTS_MIN && points.length <= CHAT_POINTS_MAX;
  return isReadable && isSized ? points : [];
}
function chatFigures(lines) {
  const items = lines
    .map(chatCells)
    .filter(([label, value]) => label && value)
    .slice(0, CHAT_FIGURES_MAX)
    .map(([label, value, note]) => ({
      libelle: label,
      valeur: value,
      note: note || null,
      sans_visuel: true,
    }));
  if (!items.length) return null;
  const strip = el('div', 'cx-figures');
  strip.appendChild(rkKpiBanner(items, '', Math.min(CHAT_FIGURES_PER_ROW, items.length)));
  return strip;
}
function chatChartBlock(kind, common, points) {
  if (kind === 'courbe')
    return renderLineBlock({ ...common, points: points.map(({ label, value }) => [label, value]) });
  const categories = points.map(({ label }) => label);
  const values = points.map(({ value }) => value);
  if (categories.some((label) => label.length > CHAT_COLUMN_LABEL_MAX_CHARS))
    return renderBarsBlock({
      ...common,
      orientation: 'horizontale',
      decimales: values.every(Number.isInteger) ? 0 : 1,
      categories,
      valeurs: values,
    });
  const series = [{ nom: common.titre, couleur: CHAT_CHART_COLOR, valeurs: values }];
  return renderBarsBlock({ ...common, categories, series });
}
function chatChart({ kind, head, lines }) {
  const points = chatPoints(lines);
  if (!points.length) return null;
  const [title, unit] = chatCells(head);
  const frame = el('div', 'cx-chart');
  frame.appendChild(
    chatChartBlock(kind, { titre: title || 'Évolution', unite: unit || '' }, points)
  );
  return frame;
}
function chatRenderAnswer(parent, text) {
  chatAnswerParts(text).forEach((part) => {
    if (part.kind === 'texte') chatRenderText(parent, part.lines.join('\n'));
    else if (part.isClosed && !CHAT_BLOCKS_AFTER.includes(part.kind)) {
      const drawn = part.kind === 'chiffres' ? chatFigures(part.lines) : chatChart(part);
      if (drawn) parent.appendChild(drawn);
    }
  });
}
function chatFollowUps(text) {
  return chatAnswerParts(text)
    .filter((part) => part.kind === 'suites' && part.isClosed)
    .flatMap((part) => part.lines.map((line) => line.replace(CHAT_LIST_LINE, '')))
    .slice(0, CHAT_FOLLOW_UPS_MAX);
}
