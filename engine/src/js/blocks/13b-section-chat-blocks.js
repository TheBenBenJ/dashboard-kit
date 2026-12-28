/**
 * What an answer of the « Discuter » panel draws besides text: key figures, a small chart, and the
 * questions to go on with. The model writes them as `:::kind … :::` blocks
 * (prompts/section-chat.md) and the page draws them with its own components; a block it cannot read
 * stays out.
 */

const CHAT_BLOCK_START = /^\s*:::\s*(chiffres|barres|courbe|suites|proposition)\b\s*(.*)$/;
const CHAT_BLOCK_END = /^\s*:::\s*$/;
/** Drawn after the text, whatever their place in it. */
const CHAT_BLOCKS_AFTER = ['suites', 'proposition'];
const CHAT_FIGURES_MAX = 4;
const CHAT_FIGURES_PER_ROW = 2;
const CHAT_POINTS_MIN = 2;
const CHAT_POINTS_MAX = 31;
/** A longer label does not fit under a column of the panel. */
const CHAT_COLUMN_LABEL_MAX_CHARS = 8;
const CHAT_FOLLOW_UPS_MAX = 3;
const CHAT_CHART_COLOR = 'serie-1';

/**
 * Cuts an answer into plain text and drawn blocks. A block still being written has no end yet.
 * @param {string} text
 * @returns {Array<ChatAnswerPart>}
 */
function chatAnswerParts(text) {
  /** @type {Array<ChatAnswerPart>} */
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

/**
 * The parts of a `a | b | c` line; the bold marks have no use in a drawn block.
 * @param {string} line
 * @returns {Array<string>}
 */
function chatCells(line) {
  return line
    .replace(/^\||\|$/g, '')
    .split('|')
    .map((cell) => cell.replace(/\*\*/g, '').trim());
}

/**
 * A number as the model writes it: « 6 200 », « 3,5 », « −2 ».
 * @param {string|undefined} text
 * @returns {number} NaN when it is not one
 */
function chatNumber(text) {
  const plain = String(text || '')
    .replace(/[\s\u00a0\u202f]/g, '')
    .replace('\u2212', '-')
    .replace(',', '.');
  return plain ? Number(plain) : NaN;
}

/**
 * The points of a chart block; none when a line is not a label and a number, rather than a chart
 * with a hole the reader would not know of.
 * @param {Array<string>} lines
 * @returns {Array<{label: string, value: number}>}
 */
function chatPoints(lines) {
  const points = lines.map((line) => {
    const [label, value] = chatCells(line);
    return { label, value: chatNumber(value) };
  });
  const isReadable = points.every(({ label, value }) => label && Number.isFinite(value));
  const isSized = points.length >= CHAT_POINTS_MIN && points.length <= CHAT_POINTS_MAX;
  return isReadable && isSized ? points : [];
}

/**
 * The key figures, in the tiles of the page's own indicator strips.
 * @param {Array<string>} lines
 * @returns {HTMLElement|null}
 */
function chatFigures(lines) {
  const items = lines
    .map(chatCells)
    .filter(([label, value]) => label && value)
    .slice(0, CHAT_FIGURES_MAX)
    .map(([label, value, note]) => ({
      libelle: label,
      valeur: value,
      note: note || null,
      sans_icone: true,
      sans_visuel: true,
    }));
  if (!items.length) return null;
  const strip = el('div', 'cx-figures');
  const banner = rkKpiBanner(items, '', Math.min(CHAT_FIGURES_PER_ROW, items.length));
  banner.classList.add('plat');
  strip.appendChild(banner);
  return strip;
}

/**
 * The page's own block for a chart of the model: a line, columns for short labels such as days,
 * horizontal bars for words, which columns would cut.
 * @param {string} kind - `barres` or `courbe`
 * @param {{titre: string, unite: string}} common
 * @param {Array<{label: string, value: number}>} points
 * @returns {HTMLElement}
 */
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

/**
 * A small chart, drawn by the page's own bars or line.
 * @param {ChatAnswerPart} part
 * @returns {HTMLElement|null}
 */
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

/**
 * Draws an answer: its text, and its blocks once they are complete. The proposals come from the
 * server, which reads them itself (13c-section-chat-actions.js).
 * @param {HTMLElement} parent
 * @param {string} text
 */
function chatRenderAnswer(parent, text) {
  chatAnswerParts(text).forEach((part) => {
    if (part.kind === 'texte') chatRenderText(parent, part.lines.join('\n'));
    else if (part.isClosed && !CHAT_BLOCKS_AFTER.includes(part.kind)) {
      const drawn = part.kind === 'chiffres' ? chatFigures(part.lines) : chatChart(part);
      if (drawn) parent.appendChild(drawn);
    }
  });
}

/**
 * The questions the model offers to go on with.
 * @param {string} text
 * @returns {Array<string>}
 */
function chatFollowUps(text) {
  return chatAnswerParts(text)
    .filter((part) => part.kind === 'suites' && part.isClosed)
    .flatMap((part) => part.lines.map((line) => line.replace(CHAT_LIST_LINE, '')))
    .slice(0, CHAT_FOLLOW_UPS_MAX);
}
