const CHAT_LIST_LINE = /^\s*[-*•]\s+/;
const CHAT_TABLE_LINE = /^\s*\|.*\|\s*$/;
const CHAT_TABLE_RULE = /^\s*\|[\s:|-]+\|\s*$/;
const CHAT_HEADING_MARK = /^#{1,6}\s+/;
const CHAT_SPACED_MARK = / (?=[?!:;»])/g;
function chatKeepMarks(text) {
  return text.replace(CHAT_SPACED_MARK, '\u00a0');
}
function chatAppendInline(parent, text) {
  chatKeepMarks(text)
    .replace(CHAT_HEADING_MARK, '')
    .split(/(\*\*[^*]+\*\*)/)
    .forEach((part) => {
      const isBold = part.length > 4 && part.startsWith('**') && part.endsWith('**');
      if (isBold) parent.appendChild(el('b', null, part.slice(2, -2)));
      else if (part) parent.appendChild(document.createTextNode(part));
    });
  return parent;
}
function chatLineKind(line) {
  if (!line.trim()) return 'vide';
  if (CHAT_TABLE_LINE.test(line)) return 'table';
  if (CHAT_HEADING_MARK.test(line)) return 'titre';
  return CHAT_LIST_LINE.test(line) ? 'liste' : 'texte';
}
function chatLineGroups(text) {
  const groups = [];
  let previous = 'vide';
  text.split('\n').forEach((line) => {
    const kind = chatLineKind(line);
    if (kind !== 'vide') {
      if (kind !== previous) groups.push({ kind, lines: [] });
      groups[groups.length - 1].lines.push(line);
    }
    previous = kind;
  });
  return groups;
}
function chatTable(lines) {
  const frame = el('div', 'cx-table');
  const table = frame.appendChild(el('table'));
  lines
    .filter((line) => !CHAT_TABLE_RULE.test(line))
    .forEach((line, rowIndex) => {
      const row = table.appendChild(el('tr'));
      const cells = line.trim().slice(1, -1).split('|');
      cells.forEach((cell) => {
        chatAppendInline(row.appendChild(el(rowIndex ? 'td' : 'th')), cell.trim());
      });
    });
  return frame;
}
function chatRenderText(parent, text) {
  chatLineGroups(text).forEach(({ kind, lines }) => {
    if (kind === 'table') {
      parent.appendChild(chatTable(lines));
      return;
    }
    if (kind === 'liste') {
      const list = parent.appendChild(el('ul'));
      lines.forEach((line) => {
        chatAppendInline(list.appendChild(el('li')), line.replace(CHAT_LIST_LINE, ''));
      });
      return;
    }
    if (kind === 'titre') {
      lines.forEach((line) => {
        chatAppendInline(parent.appendChild(el('h3')), line);
      });
      return;
    }
    const paragraph = parent.appendChild(el('p'));
    lines.forEach((line, lineIndex) => {
      if (lineIndex) paragraph.appendChild(el('br'));
      chatAppendInline(paragraph, line);
    });
  });
}
