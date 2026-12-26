ICONS['tk-question'] =
  '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/>' +
  '<path d="M12 17h.01"/>';
ICONS['tk-trombone'] =
  '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 ' +
  '8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>';
ICONS['tk-bulle'] = '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>';
ICONS['tk-moi'] =
  '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>';
ICONS['tk-branche'] =
  '<path d="M6 3v12"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/>' +
  '<path d="M18 9a9 9 0 0 1-9 9"/>';
ICONS['tk-ouvrir'] =
  '<path d="M15 3h6v6"/><path d="M10 14 21 3"/>' +
  '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>';
const TICKET_STATUSES = {
  draft: { label: 'Brouillon' },
  ready: { label: 'En attente' },
  in_progress: { label: 'En cours', tone: 'bleu' },
  testing: { label: 'Test', tone: 'bleu' },
  auto_review: { label: 'Revue auto', tone: 'bleu' },
  review: { label: 'À valider', tone: 'ambre' },
  approved: { label: 'Validé', tone: 'bleu' },
  deploying: { label: 'Déploiement', tone: 'bleu' },
  in_production: { label: 'En production', tone: 'vert' },
  done: { label: 'Fait', tone: 'vert' },
  blocked: { label: 'Question', tone: 'ambre' },
  cancelled: { label: 'Annulé' },
};
const TICKET_COLUMNS = [
  { id: 'draft', label: 'Brouillon' },
  { id: 'ready', label: 'En attente' },
  { id: 'in_progress', label: 'En cours' },
  { id: 'testing', label: 'Test' },
  { id: 'auto_review', label: 'Revue auto' },
  { id: 'review', label: 'À valider' },
  { id: 'deploying', label: 'Déploiement' },
  { id: 'in_production', label: 'En production' },
];
const TICKET_CANCELED_STATUS = { id: 'cancelled', label: 'Annulé' };
const TICKET_MAX_UPLOAD_BYTES = 25 * 1024 * 1024;
const TICKET_DEV_MODELS = [
  { id: 'qwen-35b', label: 'Qwen 35B', optionLabel: 'Qwen 35B (Mac · backend)' },
  { id: 'cloud-fast', label: 'Cloud léger', optionLabel: 'Agent cloud léger (UI / rapide)' },
  { id: 'cloud-pro', label: 'Cloud avancé', optionLabel: 'Agent cloud avancé (complexe)' },
  { id: 'qwen-9b', label: 'Qwen 9B', optionLabel: 'Qwen 9B (serveur · micro)' },
];
function ticketDevModelLabel(model) {
  if (!model) return TICKET_DEV_MODELS[0].label;
  if (typeof model === 'string') {
    const trimmed = model.trim();
    if (!trimmed) return TICKET_DEV_MODELS[0].label;
    const found = TICKET_DEV_MODELS.find((entry) => entry.id === trimmed);
    return found ? found.label : trimmed;
  }
  if (model.label && typeof model.label === 'string' && model.label.trim()) {
    return model.label.trim();
  }
  if (model.id && typeof model.id === 'string' && model.id.trim()) {
    const modelId = model.id.trim();
    const found = TICKET_DEV_MODELS.find((entry) => entry.id === modelId);
    return found ? found.label : modelId;
  }
  return TICKET_DEV_MODELS[0].label;
}
const TICKET_DEV_MODEL_WHO = {
  [RK_OWNER.compte]: 'ton choix',
  antigravity: "choisi par l'agent cloud",
  default: 'par défaut',
};
function ticketDevModelWho(model) {
  return TICKET_DEV_MODEL_WHO[(model || {}).by] || TICKET_DEV_MODEL_WHO.default;
}
const TK_IMG = /\.(png|jpe?g|gif|webp|avif|heic|heif|bmp)$/i;
const TICKET_POLL_MS = 10000;
const TICKET_HIDDEN_POLL_TICKS = 6;
const TICKET_SECONDS_PER_MINUTE = 60;
const TICKET_MS_PER_SECOND = 1000;
const TICKET_BYTES_PER_KB = 1024;
const TICKET_BYTES_PER_MB = 1048576;
const TICKET_FILENAME_SEQUENCE_MODULO = 100;
const TICKET_HTTP_NOT_FOUND = 404;
const TICKET_HTTP_PAYLOAD_TOO_LARGE = 413;
const TICKET_MD_MAX_HEADING_LEVEL = 6;
const TICKET_REPLY_ROWS = 3;
const TICKET_PILL_KEY = 'rk:pastille-tickets';
const TICKETS_STATE = {
  d: null,
  p: null,
  subscribers: [],
  t: null,
  tic: 0,
  showCanceled: false,
  pendingLink: null,
  n: null,
  seq: 0,
  gen: 0,
};
function ticketLoadState() {
  if (TICKETS_STATE.p) return TICKETS_STATE.p;
  TICKETS_STATE.p = fetch('/tickets', { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then((payload) => {
      TICKETS_STATE.d = payload;
      ticketCountOpen(payload);
      TICKETS_STATE.updateMode(payload);
      TICKETS_STATE.subscribers = TICKETS_STATE.subscribers.filter((subscriber) =>
        document.contains(subscriber.n)
      );
      TICKETS_STATE.subscribers.forEach((subscriber) => {
        try {
          subscriber.f(payload);
        } catch (error) {
          console.error(error);
        }
      });
      if (TICKETS_STATE.pendingLink) {
        const link = TICKETS_STATE.pendingLink;
        TICKETS_STATE.pendingLink = null;
        ticketOpenLink(link);
      }
    })
    .catch(() => {})
    .then(() => {
      TICKETS_STATE.p = null;
    });
  return TICKETS_STATE.p;
}
function ticketUpdateMode() {
}
TICKETS_STATE.updateMode = ticketUpdateMode;
function ticketIsVisible() {
  return !document.hidden && !!document.querySelector('#scene .diapo.active[data-rub="tickets"]');
}
function ticketSubscribe(owner, render) {
  TICKETS_STATE.subscribers.push({ n: owner, f: render });
  if (TICKETS_STATE.d) render(TICKETS_STATE.d);
  else ticketLoadState();
  if (!TICKETS_STATE.t) {
    TICKETS_STATE.t = setInterval(() => {
      if (
        !document.hidden &&
        (ticketIsVisible() || ++TICKETS_STATE.tic % TICKET_HIDDEN_POLL_TICKS === 0)
      )
        ticketLoadState();
    }, TICKET_POLL_MS);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) ticketLoadState();
    });
  }
}
function ticketPostJson(url, payload) {
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }).then((response) =>
    response
      .json()
      .catch(() => ({
        ok: false,
        erreur:
          response.status === TICKET_HTTP_PAYLOAD_TOO_LARGE
            ? '25 Mo au plus par fichier'
            : 'réponse illisible (' + response.status + ')',
      }))
      .then((body) => {
        if (!response.ok || !body.ok)
          throw new Error(body.erreur || 'refusé (' + response.status + ')');
        return body;
      })
  );
}
function ticketFindById(id) {
  return (
    ((TICKETS_STATE.d || {}).tickets || []).filter(
      (ticket) => String(ticket.id) === String(id)
    )[0] || null
  );
}
function ticketNumberLabel(id) {
  return /^\d+$/.test(String(id)) ? '#' + id : String(id);
}
function ticketAttachmentUrl(id, name) {
  return '/tickets/' + encodeURIComponent(id) + '/attachments/' + encodeURIComponent(name);
}
function ticketColumnOf(ticket) {
  const stage = ticket.status === 'blocked' ? ticket.stage : ticket.status;
  return stage === 'done' ? 'in_production' : stage === 'approved' ? 'deploying' : stage;
}
function ticketColumnIds(col) {
  return ((TICKETS_STATE.d || {}).tickets || [])
    .filter((ticket) => ticket.status !== 'cancelled' && ticketColumnOf(ticket) === col)
    .map((ticket) => String(ticket.id));
}
function ticketNextStatus(data) {
  const watch = data.watch || {};
  const queued = (data.tickets || [])
    .filter((ticket) => ticket.status === 'approved')
    .concat((data.tickets || []).filter((ticket) => ticket.status === 'ready'));
  return watch.next && ticketFindById(watch.next)
    ? String(watch.next)
    : queued.length
      ? String(queued[0].id)
      : null;
}
function ticketOrcaPath(ticket) {
  const orca = ticket.orca || {};
  return (
    'Orca › Ubuntu Orca Server › ' +
    (orca.project || ticket.repo || 'projects') +
    (orca.display_name || orca.worktree ? ' › ' + (orca.display_name || orca.worktree) : '')
  );
}
function ticketOrcaLink(orca, compact) {
  const link = el('a', 'rk-lien tk-orca');
  link.href = orca.link;
  link.appendChild(createIcon('tk-ouvrir'));
  link.appendChild(document.createTextNode(compact ? 'Orca' : 'Ouvrir dans Orca'));
  link.title = 'Ouvrir dans Orca';
  link.onclick = (event) => {
    event.stopPropagation();
  };
  return link;
}
function ticketCountOpen(data) {
  const count = data && data.available ? (data.questions || 0) + (data.validations || 0) : 0;
  (briefs || []).forEach((brief) => {
    (brief.themes || []).forEach((theme) => {
      if (theme.id === 'tickets') theme.questions = count;
    });
  });
  if (count !== TICKETS_STATE.n) {
    TICKETS_STATE.n = count;
    try {
      updateTabCounts();
      const th = briefs[dayIndex].themes[themeIndex];
      if (th && rkIsAdminTab(th.id)) rkUpdateActiveTab(themeIndex);
    } catch (error) {}
  }
  ticketStatusPill(count, data);
}
function ticketCountForUser(data, count) {
  if (!(data && data.available)) {
    const last = JSON.parse(readStorage(TICKET_PILL_KEY) || '{}');
    return last.count === count ? last.labels : [count + ' pour toi', count + ' pour toi'];
  }
  const questions = data.questions || 0;
  const validations = data.validations || 0;
  const plural = count > 1 ? 's' : '';
  return questions && validations
    ? [count + ' pour toi', count + ' tickets pour toi']
    : validations
      ? [count + ' à valider', count + ' ticket' + plural + ' à valider']
      : [count + ' question' + plural, count + ' question' + plural + ' pour toi'];
}
function ticketStatusPill(count, data) {
  const filters = document.querySelector('#rk-barre .rk-filtres');
  const existingPill = document.querySelector('.tk-pil');
  const mn = document.querySelector('.rk-menu .tk-menu-n');
  const labels = ticketCountForUser(data, count);
  const txt = labels[1];
  if (data && data.available) writeLocalStorage(TICKET_PILL_KEY, JSON.stringify({ count, labels }));
  if (mn) mn.textContent = count ? labels[0] : '';
  if (existingPill) existingPill.remove();
  if (!count || !filters) return;
  const pill = el('button', 'rk-pil tk-pil');
  const waiting = ((data || {}).tickets || []).filter(
    (ticket) => ticket.status === 'blocked' || ticket.status === 'review'
  );
  pill.type = 'button';
  pill.appendChild(createIcon('tk-question')).classList.add('rk-alerte-p');
  pill.appendChild(el('span', 'tk-pil-txt', txt));
  pill.appendChild(el('b', 'tk-pil-n', String(count)));
  pill.setAttribute('aria-label', txt);
  pill.title =
    waiting.map((ticket) => ticketNumberLabel(ticket.id) + ' ' + ticket.title).join('\n') || txt;
  pill.onclick = (event) => {
    event.stopPropagation();
    rkNavigateToTabId('tickets');
    if (waiting.length === 1) openTicketModal(waiting[0].id);
  };
  filters.insertBefore(
    pill,
    filters.querySelector('.rk-batt') || filters.querySelector('.rk-moi-w')
  );
}
function ticketOpenLink(hash) {
  const id = String(hash || '').split('/')[0];
  if (!id) return;
  if (!TICKETS_STATE.d) {
    TICKETS_STATE.pendingLink = id;
    if (SYNC_ENABLED) ticketLoadState();
    return;
  }
  if (ticketFindById(id)) openTicketModal(id);
}
function ticketShareUrl(id) {
  if (currentTabId() !== 'tickets') return;
  const hash = '#tickets' + (id ? '/' + encodeURIComponent(id) : '');
  if (location.hash !== hash)
    try {
      history.replaceState(null, '', location.pathname + location.search + hash);
    } catch (error) {}
}
function ticketMdIsBlank(line) {
  return !/\S/.test(line);
}
function ticketMdFenceOpen(line) {
  return /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line);
}
function ticketMdHeading(line) {
  return /^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$/.exec(line);
}
function ticketMdIsRule(line) {
  return /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/.test(line);
}
function ticketMdBullet(line) {
  return /^( *)([-*+]|\d{1,9}[.)])[ \t]+(.*)$/.exec(line);
}
function ticketMdBlockquote(line) {
  return /^ {0,3}> ?(.*)$/.exec(line);
}
function ticketMdIsSeparator(line) {
  return /^ *\|? *:?-{2,}:? *(\| *:?-{2,}:? *)*\|? *$/.test(line) && /\|/.test(line);
}
function ticketMdCells(line) {
  let text = line.trim();
  const out = [];
  let current = '';
  if (text.charAt(0) === '|') text = text.slice(1);
  if (text.slice(-1) === '|' && text.slice(-2) !== '\\|') text = text.slice(0, -1);
  for (let k = 0; k < text.length; k++) {
    const char = text.charAt(k);
    if (char === '\\' && text.charAt(k + 1) === '|') {
      current += '|';
      k++;
    } else if (char === '|') {
      out.push(current.trim());
      current = '';
    } else current += char;
  }
  out.push(current.trim());
  return out;
}
function ticketMdIsTable(lines, lineIndex) {
  return (
    lines[lineIndex].indexOf('|') >= 0 &&
    lineIndex + 1 < lines.length &&
    ticketMdIsSeparator(lines[lineIndex + 1])
  );
}
function ticketMdBlockStart(lines, lineIndex) {
  const line = lines[lineIndex];
  return (
    ticketMdIsBlank(line) ||
    ticketMdFenceOpen(line) ||
    ticketMdHeading(line) ||
    ticketMdIsRule(line) ||
    ticketMdBlockquote(line) ||
    ticketMdBullet(line) ||
    ticketMdIsTable(lines, lineIndex)
  );
}
function ticketMdResolveAttachment(ctx, target) {
  let name = String(target || '')
    .replace(/^\.?\//, '')
    .replace(/^attachments\//, '');
  try {
    name = decodeURIComponent(name);
  } catch (error) {}
  return ctx.files && ctx.files[name] ? name : null;
}
function ticketMdLink({ ctx, text, target, raw }) {
  const name = ticketMdResolveAttachment(ctx, target);
  if (!name && !/^(https?:\/\/|mailto:)/i.test(target)) {
    const span = el('span');
    ticketMdInline(ctx, text, span);
    return span;
  }
  const anchor = el('a');
  anchor.href = name ? ticketAttachmentUrl(ctx.id, name) : target;
  if (raw) anchor.textContent = text;
  else ticketMdInline(ctx, text, anchor);
  if (name && TK_IMG.test(name) && ctx.viewImage)
    anchor.onclick = (event) => {
      event.preventDefault();
      ctx.viewImage(name);
    };
  else {
    anchor.target = '_blank';
    anchor.rel = 'noopener noreferrer';
  }
  return anchor;
}
function ticketMdImage(ctx, alt, target) {
  const name = ticketMdResolveAttachment(ctx, target);
  if (!name || !TK_IMG.test(name))
    return document.createTextNode(alt ? '[' + alt + ']' : '[image]');
  const anchor = el('a', 'tk-md-img');
  const img = el('img');
  anchor.href = ctx.url ? ctx.url(name) : ticketAttachmentUrl(ctx.id, name);
  img.src = anchor.href;
  img.alt = alt || name;
  img.loading = 'lazy';
  anchor.appendChild(img);
  anchor.title = alt || name;
  anchor.onclick = (event) => {
    if (ctx.viewImage) {
      event.preventDefault();
      ctx.viewImage(name);
    }
  };
  return anchor;
}
function ticketMdFlushText(st) {
  if (st.buf) {
    st.parent.appendChild(document.createTextNode(st.buf));
    st.buf = '';
  }
}
function ticketMdEmphasis(ctx, st, delimiter) {
  const { s, i } = st;
  const before = s.charAt(i - 1);
  const after = s.charAt(i + delimiter.length);
  const wordChar = /[0-9A-Za-zÀ-ÖØ-öø-ÿ]/;
  if (!after || /\s/.test(after) || (delimiter.charAt(0) === '_' && wordChar.test(before)))
    return false;
  for (
    let closeIndex = s.indexOf(delimiter, i + delimiter.length + 1);
    closeIndex >= 0;
    closeIndex = s.indexOf(delimiter, closeIndex + 1)
  ) {
    if (/\s/.test(s.charAt(closeIndex - 1))) continue;
    if (delimiter.length === 1 && s.charAt(closeIndex + 1) === delimiter) {
      closeIndex++;
      continue;
    }
    if (delimiter.charAt(0) === '_' && wordChar.test(s.charAt(closeIndex + delimiter.length)))
      continue;
    ticketMdFlushText(st);
    const node = el(delimiter === '~~' ? 'del' : delimiter.length === 2 ? 'strong' : 'em');
    ticketMdInline(ctx, s.slice(i + delimiter.length, closeIndex), node);
    st.parent.appendChild(node);
    st.i = closeIndex + delimiter.length;
    return true;
  }
  return false;
}
function ticketMdInlineToken(ctx, st) {
  const { s, i, parent } = st;
  const char = s.charAt(i);
  const rest = s.slice(i);
  let match;
  if (char === '\\' && /[\\`*_{}\[\]()#+\-.!|~<>]/.test(s.charAt(i + 1))) {
    st.buf += s.charAt(i + 1);
    st.i += 2;
    return true;
  }
  if (char === '`' && (match = /^(`+)([\s\S]*?[^`])\1(?!`)/.exec(rest))) {
    ticketMdFlushText(st);
    parent.appendChild(el('code', null, match[2].replace(/^ ([\s\S]*) $/, '$1')));
    st.i += match[0].length;
    return true;
  }
  if (
    char === '!' &&
    (match = /^!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/.exec(rest))
  ) {
    ticketMdFlushText(st);
    parent.appendChild(ticketMdImage(ctx, match[1], match[2]));
    st.i += match[0].length;
    return true;
  }
  if (
    char === '[' &&
    (match = /^\[((?:[^\[\]]|\[[^\]]*\])+)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/.exec(rest))
  ) {
    ticketMdFlushText(st);
    parent.appendChild(ticketMdLink({ ctx, text: match[1], target: match[2] }));
    st.i += match[0].length;
    return true;
  }
  if (char === '<' && (match = /^<((?:https?:\/\/|mailto:)[^>\s]+)>/i.exec(rest))) {
    ticketMdFlushText(st);
    parent.appendChild(ticketMdLink({ ctx, text: match[1], target: match[1], raw: true }));
    st.i += match[0].length;
    return true;
  }
  if (
    (char === 'h' || char === 'H') &&
    !/[0-9A-Za-z\/]/.test(s.charAt(i - 1)) &&
    (match = /^https?:\/\/[^\s<]*[^\s<.,:;"'’)\]!?]/i.exec(rest))
  ) {
    ticketMdFlushText(st);
    parent.appendChild(ticketMdLink({ ctx, text: match[0], target: match[0], raw: true }));
    st.i += match[0].length;
    return true;
  }
  return (
    (char === '*' || char === '_' || char === '~') &&
    (s.slice(i, i + 2) === char + char
      ? ticketMdEmphasis(ctx, st, char + char)
      : char !== '~' && ticketMdEmphasis(ctx, st, char))
  );
}
function ticketMdInline(ctx, text, parent) {
  const st = { s: text, i: 0, buf: '', parent: parent };
  while (st.i < text.length) {
    if (ticketMdInlineToken(ctx, st)) continue;
    st.buf += text.charAt(st.i);
    st.i++;
  }
  ticketMdFlushText(st);
}
function ticketMdListItem({ ctx, lines, lineIndex, match, list }) {
  const li = el('li');
  let text = match[3];
  const task = /^\[([ xX])\]\s+(.*)$/.exec(text);
  if (task) {
    const box = el('input');
    box.type = 'checkbox';
    box.disabled = true;
    box.checked = task[1] !== ' ';
    li.appendChild(box);
    li.classList.add('tk-tache');
    text = task[2];
  }
  ticketMdInline(ctx, text, li);
  list.appendChild(li);
  let next = lineIndex + 1;
  while (
    next < lines.length &&
    !ticketMdIsBlank(lines[next]) &&
    !ticketMdBullet(lines[next]) &&
    /^ {2,}\S/.test(lines[next]) &&
    !ticketMdFenceOpen(lines[next])
  ) {
    li.appendChild(el('br'));
    ticketMdInline(ctx, lines[next].trim(), li);
    next++;
  }
  return next;
}
function ticketMdList({ ctx, lines, start, parent }) {
  let lineIndex = start;
  let match = ticketMdBullet(lines[lineIndex]);
  const base = match[1].length;
  const ordered = /\d/.test(match[2]);
  const list = el(ordered ? 'ol' : 'ul');
  if (ordered && parseInt(match[2], 10) !== 1) list.start = parseInt(match[2], 10);
  parent.appendChild(list);
  while (lineIndex < lines.length) {
    match = ticketMdBullet(lines[lineIndex]);
    if (
      !match ||
      match[1].length < base ||
      (match[1].length === base && /\d/.test(match[2]) !== ordered)
    )
      break;
    if (match[1].length > base + 1) {
      lineIndex = ticketMdList({ ctx, lines, start: lineIndex, parent: list.lastChild || list });
      continue;
    }
    lineIndex = ticketMdListItem({ ctx, lines, lineIndex, match, list });
    if (lineIndex < lines.length && ticketMdIsBlank(lines[lineIndex])) {
      let k = lineIndex;
      while (k < lines.length && ticketMdIsBlank(lines[k])) k++;
      const following = k < lines.length ? ticketMdBullet(lines[k]) : null;
      if (following && following[1].length >= base) lineIndex = k;
      else break;
    }
  }
  return lineIndex;
}
function ticketMdFence({ lines, start, match, parent }) {
  let lineIndex = start;
  const fence = match[1];
  const code = [];
  const closing = new RegExp(
    '^ {0,3}' + (fence.charAt(0) === '`' ? '`' : '~') + '{' + fence.length + ',}\\s*$'
  );
  lineIndex++;
  while (lineIndex < lines.length && !closing.test(lines[lineIndex])) {
    code.push(lines[lineIndex]);
    lineIndex++;
  }
  lineIndex++;
  const pre = el('pre');
  pre.appendChild(el('code', null, code.join('\n')));
  parent.appendChild(pre);
  return lineIndex;
}
function ticketMdTable({ ctx, lines, start, parent }) {
  let lineIndex = start;
  const headerCells = ticketMdCells(lines[lineIndex]);
  const alignments = ticketMdCells(lines[lineIndex + 1]).map((cellText) =>
    /^:-+:$/.test(cellText) ? 'center' : /-:$/.test(cellText) ? 'right' : ''
  );
  const table = el('table', 'tk-table');
  const head = el('thead');
  const headRow = el('tr');
  const body = el('tbody');
  lineIndex += 2;
  const cell = ({ tag, text, column, row }) => {
    const element = el(tag);
    if (alignments[column]) element.style.textAlign = alignments[column];
    ticketMdInline(ctx, text, element);
    row.appendChild(element);
  };
  headerCells.forEach((cellText, column) => {
    cell({ tag: 'th', text: cellText, column, row: headRow });
  });
  head.appendChild(headRow);
  table.appendChild(head);
  while (
    lineIndex < lines.length &&
    !ticketMdIsBlank(lines[lineIndex]) &&
    lines[lineIndex].indexOf('|') >= 0
  ) {
    const row = el('tr');
    ticketMdCells(lines[lineIndex])
      .slice(0, headerCells.length)
      .forEach((cellText, column) => {
        cell({ tag: 'td', text: cellText, column, row });
      });
    body.appendChild(row);
    lineIndex++;
  }
  table.appendChild(body);
  const wrap = el('div', 'tk-table-w');
  wrap.appendChild(table);
  parent.appendChild(wrap);
  return lineIndex;
}
function ticketMdBlock({ ctx, lines, lineIndex, parent }) {
  const line = lines[lineIndex];
  let match = ticketMdFenceOpen(line);
  if (match) return ticketMdFence({ lines, start: lineIndex, match, parent });
  if ((match = ticketMdHeading(line))) {
    const heading = el(
      'h' + Math.min(TICKET_MD_MAX_HEADING_LEVEL, match[1].length + 2),
      'tk-h' + match[1].length
    );
    ticketMdInline(ctx, match[2], heading);
    parent.appendChild(heading);
    return lineIndex + 1;
  }
  if (ticketMdIsRule(line)) {
    parent.appendChild(el('hr'));
    return lineIndex + 1;
  }
  if (ticketMdBlockquote(line)) {
    const quoted = [];
    let next = lineIndex;
    while (next < lines.length && (match = ticketMdBlockquote(lines[next]))) {
      quoted.push(match[1]);
      next++;
    }
    const quote = el('blockquote');
    ticketMdBlocks(ctx, quoted, quote);
    parent.appendChild(quote);
    return next;
  }
  if (ticketMdBullet(line)) return ticketMdList({ ctx, lines, start: lineIndex, parent });
  if (ticketMdIsTable(lines, lineIndex))
    return ticketMdTable({ ctx, lines, start: lineIndex, parent });
  const paragraph = el('p');
  let next = lineIndex;
  let count = 0;
  while (next < lines.length && (count === 0 || !ticketMdBlockStart(lines, next))) {
    if (count++) paragraph.appendChild(el('br'));
    ticketMdInline(ctx, lines[next].trim(), paragraph);
    next++;
  }
  parent.appendChild(paragraph);
  return next;
}
function ticketMdBlocks(ctx, lines, parent) {
  let lineIndex = 0;
  while (lineIndex < lines.length) {
    if (ticketMdIsBlank(lines[lineIndex])) {
      lineIndex++;
      continue;
    }
    lineIndex = ticketMdBlock({ ctx, lines, lineIndex, parent });
  }
}
function ticketRenderMarkdown(src, ctx) {
  const context = ctx || {};
  const box = el('div', 'tk-md');
  ticketMdBlocks(
    context,
    String(src || '')
      .replace(/\r\n?/g, '\n')
      .split('\n'),
    box
  );
  return box;
}
function ticketUploadFiles(id, file, fileName) {
  return new Promise((ok, ko) => {
    if (file.size > TICKET_MAX_UPLOAD_BYTES) {
      ko(new Error(file.name + ' : 25 Mo au plus par fichier'));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result);
      ticketPostJson('/tickets/attach', {
        id: id,
        name: fileName || file.name || 'fichier',
        data: dataUrl.slice(dataUrl.indexOf(',') + 1),
      }).then(ok, ko);
    };
    reader.onerror = () => {
      ko(new Error('fichier illisible'));
    };
    reader.readAsDataURL(file);
  });
}
function ticketSanitizeFilename(file, kind) {
  const name = file.name || '';
  const ext = (
    (/\.([A-Za-z0-9]{1,8})$/.exec(name) || [])[1] ||
    {
      'image/png': 'png',
      'image/jpeg': 'jpg',
      'image/gif': 'gif',
      'image/webp': 'webp',
      'image/heic': 'heic',
    }[file.type] ||
    'bin'
  ).toLowerCase();
  const date = new Date();
  const pad = (number) => ('0' + number).slice(-2);
  if (name && !/^(image|blob|photo|capture)(\.[a-z0-9]+)?$/i.test(name)) return name;
  TICKETS_STATE.seq = (TICKETS_STATE.seq + 1) % TICKET_FILENAME_SEQUENCE_MODULO;
  return (
    (kind || (/^image\//.test(file.type) ? 'capture' : 'fichier')) +
    '-' +
    date.getFullYear() +
    pad(date.getMonth() + 1) +
    pad(date.getDate()) +
    '-' +
    pad(date.getHours()) +
    pad(date.getMinutes()) +
    pad(date.getSeconds()) +
    (TICKETS_STATE.seq ? '-' + TICKETS_STATE.seq : '') +
    '.' +
    ext
  );
}
function ticketPickFiles(photo, fn) {
  const inp = el('input');
  inp.type = 'file';
  inp.multiple = !photo;
  if (photo) {
    inp.accept = 'image/*';
    inp.setAttribute('capture', 'environment');
  }
  inp.style.display = 'none';
  inp.onchange = () => {
    const fs = [].slice.call(inp.files || []);
    inp.remove();
    if (fs.length) fn(fs);
  };
  document.body.appendChild(inp);
  inp.click();
}
function ticketIsTouch() {
  return !!(window.matchMedia && matchMedia('(pointer:coarse)').matches);
}
function ticketInsertText(ta, txt) {
  const start = ta.selectionStart || 0;
  const end = ta.selectionEnd || 0;
  const value = ta.value;
  const before = value.slice(0, start);
  const sep = before && !/\n$/.test(before) ? '\n' : '';
  const inserted = before + sep + txt + '\n';
  ta.value = inserted + value.slice(end);
  try {
    ta.setSelectionRange(inserted.length, inserted.length);
  } catch (error) {}
  ta.dispatchEvent(new Event('input'));
}
function ticketFormatSize(bytes) {
  return bytes < TICKET_BYTES_PER_KB
    ? bytes + ' o'
    : bytes < TICKET_BYTES_PER_MB
      ? Math.round(bytes / TICKET_BYTES_PER_KB) + ' Ko'
      : formatNumber(bytes / TICKET_BYTES_PER_MB, 0, 1) + ' Mo';
}
function ticketBindShortcuts(ta) {
  ta.addEventListener('keydown', (event) => {
    if (!(event.metaKey || event.ctrlKey) || event.altKey || !/^[bi]$/i.test(event.key)) return;
    event.preventDefault();
    const marker = event.key.toLowerCase() === 'b' ? '**' : '_';
    const start = ta.selectionStart;
    const end = ta.selectionEnd;
    const value = ta.value;
    ta.value = value.slice(0, start) + marker + value.slice(start, end) + marker + value.slice(end);
    ta.setSelectionRange(start + marker.length, end + marker.length);
    ta.dispatchEvent(new Event('input'));
  });
}
function ticketViewerShow(viewer) {
  const { names, index } = viewer;
  const url = ticketAttachmentUrl(viewer.id, names[index]);
  viewer.image.src = url;
  viewer.image.alt = names[index];
  viewer.nameLabel.textContent =
    names[index] + (names.length > 1 ? ' · ' + (index + 1) + ' / ' + names.length : '');
  viewer.download.href = url;
  viewer.download.setAttribute('download', names[index]);
}
function ticketViewerStep(viewer, step) {
  const count = viewer.names.length;
  viewer.index = (viewer.index + step + count) % count;
  ticketViewerShow(viewer);
}
function ticketViewerClose(viewer) {
  viewer.root.remove();
  window.removeEventListener('keydown', viewer.onKey, true);
}
function ticketViewerOnKey(viewer, event) {
  if (event.key === 'Escape') {
    event.stopPropagation();
    event.preventDefault();
    ticketViewerClose(viewer);
  } else if (event.key === 'ArrowLeft' && viewer.names.length > 1) {
    ticketViewerStep(viewer, -1);
  } else if (event.key === 'ArrowRight' && viewer.names.length > 1) {
    ticketViewerStep(viewer, 1);
  }
}
function ticketViewerBuild(viewer) {
  const root = el('div', 'tk-visu');
  const figure = el('figure');
  const caption = el('figcaption');
  const steps = rkStepButtons({
    labels: ['Image précédente', 'Image suivante'],
    onStep: (step) => ticketViewerStep(viewer, step),
  });
  viewer.root = root;
  viewer.image = el('img');
  viewer.nameLabel = el('span', 'tk-visu-n');
  viewer.download = el('a', 'rk-lien');
  viewer.closeButton = rkCrossButton('Fermer', () => ticketViewerClose(viewer));
  viewer.download.appendChild(createIcon('fichier'));
  viewer.download.appendChild(document.createTextNode('Télécharger'));
  figure.appendChild(viewer.image);
  caption.appendChild(viewer.nameLabel);
  caption.appendChild(viewer.download);
  figure.appendChild(caption);
  root.appendChild(figure);
  root.appendChild(viewer.closeButton);
  if (viewer.names.length > 1) root.append(...steps);
}
function ticketOpenImageViewer(id, names, name) {
  const viewer = { id, names, index: Math.max(0, names.indexOf(name)) };
  ticketViewerBuild(viewer);
  viewer.onKey = (event) => ticketViewerOnKey(viewer, event);
  viewer.root.onclick = (event) => {
    if (event.target === viewer.root) ticketViewerClose(viewer);
  };
  window.addEventListener('keydown', viewer.onKey, true);
  ticketViewerShow(viewer);
  document.body.appendChild(viewer.root);
  viewer.closeButton.focus();
}
const TICKET_MS_PER_MINUTE = 60000;
const TICKET_DEFAULT_MAX_ACTIVE = 2;
function ticketKanbanColumns() {
  return TICKET_COLUMNS.concat(TICKETS_STATE.showCanceled ? [TICKET_CANCELED_STATUS] : []);
}
function ticketKanbanGroup(data) {
  const groups = {};
  ticketKanbanColumns().forEach(({ id }) => {
    groups[id] = [];
  });
  (data.tickets || []).forEach((ticket) => {
    const id = ticket.status === 'cancelled' ? 'cancelled' : ticketColumnOf(ticket);
    if (groups[id]) groups[id].push(ticket);
  });
  ['in_production', 'cancelled'].forEach((id) => {
    if (groups[id])
      groups[id].sort((first, second) => (second.closed_t || 0) - (first.closed_t || 0));
  });
  return groups;
}
function ticketKanbanQueueReason(data, next) {
  const watch = data.watch;
  if (watch && watch.reason) return watch.reason;
  if (!watch) return 'veilleur pas encore installé';
  if (watch.stale)
    return (
      'veilleur muet depuis ' +
      rkDuration(Date.now() / TICKET_MS_PER_SECOND - (watch.t || 0), { days: true })
    );
  if (next && (ticketFindById(next) || {}).status === 'approved')
    return 'l’agent met en production le ticket validé';
  return next ? 'l’agent local prend le haut de « En attente »' : 'file vide';
}
function ticketRedrawBoard(reload) {
  TICKETS_STATE.gen++;
  if (TICKETS_STATE.d)
    TICKETS_STATE.subscribers.forEach((subscriber) => {
      try {
        subscriber.f(TICKETS_STATE.d);
      } catch (error) {
        console.error(error);
      }
    });
  if (reload) return (TICKETS_STATE.p || Promise.resolve()).then(() => ticketLoadState());
}
const TICKET_TITLE_MAX_LENGTH = 200;
const TICKET_DESCRIPTION_ROWS = 12;
const TICKET_FORM_SIDE_BY_SIDE_MIN_WIDTH_PX = 1100;
const TICKET_EDITOR_MODES = [
  { key: 'ecrire', label: 'Écrire' },
  { key: 'apercu', label: 'Aperçu' },
];
function ticketFormTitleField(options) {
  const field = el('label', 'rk-ch');
  const input = el('input');
  field.appendChild(el('span', 'rk-ch-l', 'Titre'));
  input.type = 'text';
  input.maxLength = TICKET_TITLE_MAX_LENGTH;
  input.value = options.title || '';
  input.placeholder = 'Ce qu’il faut faire, en une ligne';
  field.appendChild(input);
  return { field, input };
}
function ticketFormRepoField(options) {
  const field = el('label', 'rk-ch');
  const select = el('select');
  field.appendChild(el('span', 'rk-ch-l', 'Dépôt'));
  const noneOption = el('option', null, 'Aucun : l’agent choisit');
  noneOption.value = '';
  select.appendChild(noneOption);
  const repos = (TICKETS_STATE.d || {}).repos || [];
  repos
    .concat(options.repo && repos.indexOf(options.repo) < 0 ? [options.repo] : [])
    .forEach((repo) => {
      const option = el('option', null, repo);
      option.value = repo;
      select.appendChild(option);
    });
  select.value = options.repo || '';
  field.appendChild(select);
  return { field, select };
}
function ticketFormModelField(options) {
  const field = el('label', 'rk-ch');
  const select = el('select');
  const devModel = options.dev_model || {};
  const chosen = devModel.by === RK_OWNER.compte;
  field.appendChild(el('span', 'rk-ch-l', 'Modèle de développement'));
  if (!chosen) {
    const autoOption = el('option', null, 'Automatique (backend local · UI cloud léger)');
    autoOption.value = '';
    select.appendChild(autoOption);
  }
  TICKET_DEV_MODELS.forEach(({ id: modelId, label: modelLabel, optionLabel }) => {
    const option = el('option', null, optionLabel || modelLabel);
    option.value = modelId;
    select.appendChild(option);
  });
  if (devModel.id && !TICKET_DEV_MODELS.some((m) => m.id === devModel.id)) {
    const customOption = el('option', null, ticketDevModelLabel(devModel));
    customOption.value = devModel.id;
    select.appendChild(customOption);
  }
  select.value = chosen ? devModel.id : '';
  field.appendChild(select);
  return { field, select };
}
function ticketFormPreview(form) {
  const { options, ta, previewPane, files, localFiles } = form;
  previewPane.textContent = '';
  previewPane.appendChild(
    ta.value.trim()
      ? ticketRenderMarkdown(ta.value, {
          id: options.id,
          files: files,
          viewImage: options.viewImage,
          url: (name) => localFiles[name] || ticketAttachmentUrl(options.id, name),
        })
      : el('p', 'note', 'Rien à afficher.')
  );
}
function ticketFormModeSwitch(form) {
  const choices = TICKET_EDITOR_MODES.map(({ label }, index) => ({ value: index, label }));
  return rkMiniSegments(choices, 0, (index) => {
    form.root.classList.toggle('tk-apercu', index === 1);
    if (index) ticketFormPreview(form);
  });
}
function ticketFormAttachImage(form, file) {
  const { options, ta, files, localFiles } = form;
  const fileName = ticketSanitizeFilename(file);
  const mark = '![](attachments/' + encodeURI(fileName) + ')';
  ticketInsertText(ta, mark);
  try {
    localFiles[fileName] = URL.createObjectURL(file);
  } catch (error) {}
  options
    .paste(file, fileName)
    .then((storedName) => {
      files[storedName] = 1;
      if (storedName !== fileName) {
        localFiles[storedName] = localFiles[fileName];
        ta.value = ta.value
          .split('attachments/' + encodeURI(fileName) + ')')
          .join('attachments/' + encodeURI(storedName) + ')');
      }
      ticketFormPreview(form);
    })
    .catch(() => {
      ta.value = ta.value
        .split(mark + '\n')
        .join('')
        .split(mark)
        .join('');
    });
}
function ticketFormAddImages(form, candidates, event) {
  const images = candidates.filter(
    (file) => /^image\//.test(file.type) || TK_IMG.test(file.name || '')
  );
  if (!images.length || !form.options.paste) return;
  event.preventDefault();
  images.forEach((file) => ticketFormAttachImage(form, file));
}
function ticketFormDescriptionField(form) {
  const { options, ta, previewPane, files } = form;
  const field = el('div', 'rk-ch tk-ed');
  const head = el('div', 'tk-ed-t');
  head.appendChild(el('span', 'rk-ch-l', 'Description'));
  head.appendChild(ticketFormModeSwitch(form));
  field.appendChild(head);
  ta.value = options.description || '';
  ta.rows = TICKET_DESCRIPTION_ROWS;
  ta.placeholder =
    'Le contexte, ce qui est attendu, comment vérifier. Markdown : # titre, - liste, ' +
    '**gras**, `code`, [lien](https://…). Colle une capture ici.';
  ticketBindShortcuts(ta);
  field.appendChild(ta);
  field.appendChild(previewPane);
  (options.files || []).forEach((file) => {
    files[file.name] = 1;
  });
  ta.addEventListener('input', () => {
    if (form.root.classList.contains('tk-cote') || form.root.classList.contains('tk-apercu'))
      ticketFormPreview(form);
  });
  ta.addEventListener('paste', (event) => {
    ticketFormAddImages(form, [].slice.call((event.clipboardData || {}).files || []), event);
  });
  ta.addEventListener('drop', (event) => {
    ticketFormAddImages(form, [].slice.call((event.dataTransfer || {}).files || []), event);
  });
  return field;
}
function ticketRenderForm(options) {
  const form = {
    options: options,
    root: el('div', 'tk-form'),
    ta: el('textarea'),
    previewPane: el('div', 'tk-ed-ap'),
    files: {},
    localFiles: {},
  };
  const title = ticketFormTitleField(options);
  const repo = ticketFormRepoField(options);
  const model = ticketFormModelField(options);
  const description = ticketFormDescriptionField(form);
  form.root.appendChild(title.field);
  form.root.appendChild(repo.field);
  form.root.appendChild(model.field);
  form.root.appendChild(description);
  if (window.innerWidth >= TICKET_FORM_SIDE_BY_SIDE_MIN_WIDTH_PX) {
    form.root.classList.add('tk-cote');
    ticketFormPreview(form);
  }
  return {
    n: form.root,
    ta: form.ta,
    files: form.files,
    preview: () => ticketFormPreview(form),
    values: () => ({
      title: title.input.value.trim(),
      repo: repo.select.value || null,
      dev_model: model.select.value,
      description: form.ta.value,
    }),
    titleInput: title.input,
  };
}
function ticketSheetViewImage(sheet, name) {
  ticketOpenImageViewer(
    sheet.id,
    sheet.D.files.filter((file) => file.image).map((file) => file.name),
    name
  );
}
function ticketSheetContext(sheet) {
  const files = {};
  (sheet.D.files || []).forEach((file) => {
    files[file.name] = 1;
  });
  return {
    id: sheet.id,
    files: files,
    viewImage: (name) => {
      ticketSheetViewImage(sheet, name);
    },
  };
}
function ticketSheetMessage(sheet, text, ok) {
  sheet.st.textContent = text || '';
  sheet.st.classList.toggle('tk-ok', !!ok);
}
function ticketSheetLoad(sheet) {
  return fetch('/tickets/' + encodeURIComponent(sheet.id), { cache: 'no-store' })
    .then((response) => {
      if (!response.ok)
        throw new Error(
          response.status === TICKET_HTTP_NOT_FOUND
            ? 'Ticket introuvable'
            : 'Lecture impossible (' + response.status + ')'
        );
      return response.json();
    })
    .then((ticket) => {
      sheet.D = ticket;
      sheet.settle(true);
      ticketSheetPaint(sheet);
    })
    .catch((error) => {
      console.error(error);
      sheet.settle(false);
      if (!sheet.D) {
        sheet.content.textContent = '';
        sheet.content.appendChild(rkEmptyState(error.message));
      }
    });
}
function ticketSheetSettle(sheet, msg) {
  ticketSheetMessage(sheet, msg || '', true);
  return ticketRedrawBoard(true).then(() => ticketSheetLoad(sheet));
}
function ticketSheetPost({ sheet, url, payload, msg }) {
  ticketSheetMessage(sheet, '…');
  return ticketPostJson(url, payload).then(
    (result) => {
      ticketSheetSettle(sheet, msg);
      return result;
    },
    (error) => {
      ticketSheetMessage(sheet, error.message);
      throw error;
    }
  );
}
function ticketSheetUpload(sheet, files, target) {
  let uploaded = 0;
  ticketSheetMessage(
    sheet,
    'Envoi de ' + files.length + ' fichier' + (files.length > 1 ? 's' : '') + '…'
  );
  return files
    .reduce(
      (previous, file) =>
        previous.then(() => {
          const fileName = ticketSanitizeFilename(file, target === 'photo' ? 'photo' : null);
          return ticketUploadFiles(sheet.id, file, fileName).then((upload) => {
            uploaded++;
            if (target && target.nodeType)
              ticketInsertText(
                target,
                (TK_IMG.test(upload.name) ? '![' : '[') +
                  (TK_IMG.test(upload.name) ? '' : upload.name) +
                  '](attachments/' +
                  encodeURI(upload.name) +
                  ')'
              );
          });
        }),
      Promise.resolve()
    )
    .then(
      () => {
        ticketSheetSettle(sheet, uploaded + (uploaded > 1 ? ' fichiers joints' : ' fichier joint'));
      },
      (error) => {
        ticketSheetMessage(sheet, 'Pas joint : ' + error.message);
        if (uploaded) ticketSheetSettle(sheet);
      }
    );
}
function ticketSheetColumnIds(sheet) {
  return sheet.D ? ticketColumnIds(ticketColumnOf(sheet.D)) : [];
}
function ticketSheetMoveRank(sheet, move) {
  const ids = ticketSheetColumnIds(sheet);
  const position = ids.indexOf(sheet.id);
  if (position < 0) return;
  ids.splice(position, 1);
  ids.splice(
    move === 'tete' ? 0 : Math.max(0, Math.min(ids.length, position + (move === 'haut' ? -1 : 1))),
    0,
    sheet.id
  );
  ticketSheetPost({ sheet, url: '/tickets/order', payload: { ids: ids }, msg: 'Priorité changée' });
}
function ticketSheetActValidation(sheet, ticket) {
  const { id, go } = sheet;
  if (ticket.status === 'review')
    go.appendChild(
      rkButton('Mettre en production', {
        primary: true,
        confirm: true,
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/status',
            payload: { id: id, status: 'approved' },
            msg: 'Validé : l’agent le met en production',
          });
        },
      })
    );
  if (ticket.status === 'approved')
    go.appendChild(
      rkButton('Retirer la validation', {
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/status',
            payload: { id: id, status: 'review' },
            msg: 'Validation retirée',
          });
        },
      })
    );
  if (ticket.status === 'auto_review')
    go.appendChild(
      rkButton('Valider et mettre en prod', {
        primary: true,
        confirm: true,
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/approve-direct',
            payload: { id: id },
            msg: 'Ticket validé directement : l’agent le met en production',
          });
        },
      })
    );
  const spec = ticket.spec;
  const needsSpec = !spec || spec.status === 'pending' || spec.status === 'reframe';
  if (
    (ticket.status === 'draft' || ticket.status === 'ready') &&
    needsSpec &&
    (TICKETS_STATE.d || {}).writable !== false
  )
    go.appendChild(
      rkButton('Lancer sans cadrage', {
        primary: true,
        confirm: true,
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/skip-framing',
            payload: { id: id },
            msg:
              ticket.status === 'draft'
                ? 'Cadrage ignoré : le ticket passe en attente'
                : 'Cadrage ignoré : le ticket reste en attente',
          });
        },
      })
    );
}
function ticketSheetActFiles(sheet) {
  const { act } = sheet;
  if (!sheet.editing)
    act.appendChild(
      rkButton('Modifier', {
        onClick: () => {
          ticketSheetEdit(sheet);
        },
      })
    );
  act.appendChild(
    rkButton('Joindre', {
      onClick: () => {
        ticketPickFiles(false, (fs) => {
          ticketSheetUpload(sheet, fs);
        });
      },
    })
  );
  if (ticketIsTouch())
    act.appendChild(
      rkButton('Photo', {
        onClick: () => {
          ticketPickFiles(true, (fs) => {
            ticketSheetUpload(sheet, fs, 'photo');
          });
        },
      })
    );
}
function ticketSheetActRank({ sheet, ticket, ids, position }) {
  if (!((ticket.status === 'draft' || ticket.status === 'ready') && ids.length > 1)) return;
  const top = rkButton('En tête', {
    onClick: () => {
      ticketSheetMoveRank(sheet, 'tete');
    },
  });
  const up = rkButton('Monter', {
    onClick: () => {
      ticketSheetMoveRank(sheet, 'haut');
    },
  });
  const down = rkButton('Descendre', {
    onClick: () => {
      ticketSheetMoveRank(sheet, 'bas');
    },
  });
  top.disabled = up.disabled = position <= 0;
  down.disabled = position >= ids.length - 1;
  [top, up, down].forEach((button) => {
    sheet.act.appendChild(button);
  });
}
function ticketSheetActLifecycle(sheet, ticket) {
  const { id, act } = sheet;
  if (
    /^(draft|ready|blocked|in_progress|testing|auto_review|review|approved|deploying)$/.test(
      ticket.status
    )
  )
    act.appendChild(
      rkButton('Annuler le ticket', {
        confirm: true,
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/status',
            payload: { id: id, status: 'cancelled' },
            msg: 'Ticket annulé',
          });
        },
      })
    );
  else
    act.appendChild(
      rkButton('Rouvrir', {
        onClick: () => {
          ticketSheetPost({
            sheet,
            url: '/tickets/status',
            payload: { id: id, status: 'draft' },
            msg: 'Rouvert en brouillon',
          });
        },
      })
    );
}
function ticketSheetActReady(sheet, ticket) {
  const { id } = sheet;
  if (!(ticket.status === 'draft' || ticket.status === 'ready' || ticket.status === 'blocked'))
    return;
  const label = el('label', 'tk-pret');
  const sw = rkMiniSwitch({ on: ticket.status === 'ready' });
  sw.onclick = () => {
    sw.disabled = true;
    ticketSheetPost({
      sheet,
      url: '/tickets/status',
      payload: { id: id, status: ticket.status === 'ready' ? 'draft' : 'ready' },
      msg:
        ticket.status === 'ready'
          ? 'Repassé en brouillon'
          : ticket.status === 'blocked'
            ? 'Relancé : l’agent le reprendra'
            : 'Prêt : en attente de l’agent',
    }).catch(() => {
      sw.disabled = false;
    });
  };
  label.appendChild(el('span', null, ticket.status === 'blocked' ? 'Relancer' : 'Prêt'));
  label.appendChild(sw);
  (ticket.status === 'blocked' ? sheet.act : sheet.go).appendChild(label);
}
function ticketSheetPaintActions({ sheet, ticket, ids, position }) {
  const { act, go } = sheet;
  act.replaceChildren();
  go.replaceChildren();
  const writable = (TICKETS_STATE.d || {}).writable !== false;
  ticketSheetActValidation(sheet, ticket);
  ticketSheetActFiles(sheet);
  ticketSheetActRank({ sheet, ticket, ids, position });
  ticketSheetActLifecycle(sheet, ticket);
  ticketSheetActReady(sheet, ticket);
  [...act.querySelectorAll('button'), ...go.querySelectorAll('button')].forEach((button) => {
    if (!writable) button.disabled = true;
  });
}
function ticketSheetPaintAttachments(sheet, ticket) {
  const { id, attachmentsBox } = sheet;
  attachmentsBox.textContent = '';
  const images = ticket.files.filter((file) => file.image);
  const others = ticket.files.filter((file) => !file.image);
  if (ticket.files.length) {
    const head = el('div', 'rk-col-t');
    head.appendChild(el('b', null, 'Pièces jointes · ' + ticket.files.length));
    attachmentsBox.appendChild(head);
  }
  if (images.length) {
    const grid = el('div', 'tk-vignettes');
    images.forEach((file) => {
      const anchor = el('a', 'tk-vignette');
      const img = el('img');
      anchor.href = ticketAttachmentUrl(id, file.name);
      img.src = anchor.href;
      img.alt = file.name;
      img.loading = 'lazy';
      img.onerror = () => {
        anchor.classList.add('sans');
        img.remove();
        anchor.appendChild(createIcon('image'));
      };
      anchor.appendChild(img);
      anchor.appendChild(el('small', null, file.name));
      anchor.title = file.name + ' · ' + ticketFormatSize(file.size);
      anchor.onclick = (ev) => {
        ev.preventDefault();
        ticketSheetViewImage(sheet, file.name);
      };
      grid.appendChild(anchor);
    });
    attachmentsBox.appendChild(grid);
  }
  if (others.length) {
    const docs = el('div', 'rk-docs tk-docs');
    others.forEach((file) => {
      const anchor = el('a');
      anchor.href = ticketAttachmentUrl(id, file.name);
      anchor.setAttribute('download', file.name);
      anchor.appendChild(createIcon('fichier'));
      anchor.appendChild(document.createTextNode(file.name));
      anchor.appendChild(el('small', null, ticketFormatSize(file.size)));
      docs.appendChild(anchor);
    });
    attachmentsBox.appendChild(docs);
  }
}
function ticketSheetPaint(sheet) {
  const ticket = sheet.D;
  const ids = ticketSheetColumnIds(sheet);
  const position = ids.indexOf(sheet.id);
  sheet.h2.textContent = ticket.title;
  sheet.subline.textContent = [
    'Ticket ' + ticketNumberLabel(sheet.id),
    ticket.repo || 'dépôt au choix de l’agent',
    (TICKET_STATUSES[ticket.status] || { label: ticket.status }).label,
  ].join(' · ');
  ticketSheetPaintProgress(sheet, ticket);
  ticketSheetPaintDetails({ sheet, ticket, ids, position });
  ticketSheetPaintActions({ sheet, ticket, ids, position });
  const pinned = ticketSheetPaintHero(sheet, ticket);
  ticketSheetPaintDescription(sheet, ticket);
  ticketSheetPaintAttachments(sheet, ticket);
  sheet.hist.textContent = '';
  const context = ticketSheetContext(sheet);
  context.pinnedEntry = pinned;
  ticket.history.forEach((entry, entryIndex) => {
    sheet.hist.appendChild(
      ticketRenderHistoryItem({ entry, entryIndex, ctx: context, id: sheet.id })
    );
  });
  if (!ticket.history.length)
    sheet.hist.appendChild(rkEmptyState('Pas encore d’historique.', 'li'));
  if (!sheet.replyBox.firstChild) ticketSheetReply(sheet);
  else sheet.replyBox.__maj();
}
function ticketSheetSubmitReply(sheet, box, relaunch) {
  const { ta, comment, relaunch: relaunchButton } = box;
  const value = ta.value.trim();
  if (!value) {
    ta.focus();
    return;
  }
  comment.disabled = relaunchButton.disabled = true;
  ticketSheetPost({
    sheet,
    url: '/tickets/comment',
    payload: { id: sheet.id, text: value, relaunch: relaunch },
    msg: relaunch
      ? sheet.D.status === 'review'
        ? 'Changements demandés : l’agent reprend le ticket'
        : 'Réponse envoyée, ticket relancé'
      : 'Commentaire ajouté',
  })
    .then(() => {
      ta.value = '';
    })
    .catch(() => {})
    .then(() => {
      comment.disabled = relaunchButton.disabled = false;
    });
}
function ticketSheetReply(sheet) {
  const { replyBox } = sheet;
  const field = el('div', 'rk-ch');
  const ta = el('textarea');
  const footerBox = el('div', 'tk-rep-b');
  const box = { ta: ta };
  box.comment = rkButton('Commenter', {
    onClick: () => {
      ticketSheetSubmitReply(sheet, box, false);
    },
  });
  box.relaunch = rkButton('Répondre et relancer', {
    primary: true,
    onClick: () => {
      ticketSheetSubmitReply(sheet, box, true);
    },
  });
  field.appendChild(el('span', 'rk-ch-l', 'Commentaire'));
  ta.rows = TICKET_REPLY_ROWS;
  ta.placeholder = 'Markdown ; colle une capture ici.';
  ticketBindShortcuts(ta);
  field.appendChild(ta);
  replyBox.appendChild(field);
  footerBox.appendChild(box.comment);
  footerBox.appendChild(box.relaunch);
  replyBox.appendChild(footerBox);
  ta.addEventListener('paste', (event) => {
    const fs = [].slice.call((event.clipboardData || {}).files || []);
    if (fs.length) {
      event.preventDefault();
      ticketSheetUpload(sheet, fs, ta);
    }
  });
  ta.addEventListener('drop', (event) => {
    const fs = [].slice.call((event.dataTransfer || {}).files || []);
    if (fs.length) {
      event.preventDefault();
      event.stopPropagation();
      ticketSheetUpload(sheet, fs, ta);
    }
  });
  replyBox.__maj = () => {
    const question = sheet.D.status === 'blocked';
    const validating = sheet.D.status === 'review';
    box.relaunch.style.display = question || validating ? '' : 'none';
    box.relaunch.textContent = validating ? 'Demander des changements' : 'Répondre et relancer';
    box.relaunch.classList.toggle('bleu', question);
    box.comment.classList.toggle('bleu', !question && !validating);
    ta.placeholder = question
      ? 'Ta réponse à la question de l’agent (Markdown).'
      : validating
        ? 'Ce qu’il faut changer avant la mise en production (Markdown).'
        : 'Markdown ; colle une capture ici.';
  };
  replyBox.__maj();
}
function ticketSheetEditChanges(sheet) {
  const values = sheet.editing.values();
  const detail = sheet.D;
  const changes = { id: sheet.id };
  if (values.title !== detail.title) changes.title = values.title;
  if ((values.repo || null) !== (detail.repo || null)) changes.repo = values.repo || '';
  if (values.description !== detail.description) changes.description = values.description;
  if (
    values.dev_model &&
    !(detail.dev_model.by === RK_OWNER.compte && detail.dev_model.id === values.dev_model)
  )
    changes.dev_model = values.dev_model;
  return changes;
}
function ticketSheetEdit(sheet) {
  const { id, content } = sheet;
  sheet.editing = ticketRenderForm({
    id: id,
    title: sheet.D.title,
    repo: sheet.D.repo,
    dev_model: sheet.D.dev_model,
    description: sheet.D.description,
    files: sheet.D.files,
    viewImage: (name) => {
      ticketSheetViewImage(sheet, name);
    },
    paste: (file, fileName) =>
      ticketUploadFiles(id, file, fileName).then((upload) => {
        sheet.D.files.push({ name: upload.name, image: TK_IMG.test(upload.name), size: file.size });
        return upload.name;
      }),
  });
  content.textContent = '';
  content.appendChild(sheet.editing.n);
  const footer = el('footer', 'rk-f-pied');
  const finishEdit = () => {
    footer.remove();
    sheet.editing = null;
    ticketSheetPaint(sheet);
  };
  sheet.pan.appendChild(footer);
  footer.appendChild(rkButton('Annuler', { onClick: finishEdit }));
  footer.appendChild(
    rkButton('Enregistrer', {
      primary: true,
      onClick: (button) => {
        const changes = ticketSheetEditChanges(sheet);
        if (Object.keys(changes).length < 2) {
          finishEdit();
          return;
        }
        button.disabled = true;
        ticketSheetPost({
          sheet,
          url: '/tickets/edit',
          payload: changes,
          msg: 'Ticket modifié',
        }).then(
          () => {
            footer.remove();
            sheet.editing = null;
          },
          () => {
            button.disabled = false;
          }
        );
      },
    })
  );
  ticketSheetPaint(sheet);
  sheet.editing.titleInput.focus();
}
function ticketSheetBindDrops(sheet) {
  const { pan, overlay } = sheet;
  pan.addEventListener('dragover', (event) => {
    if ([].indexOf.call((event.dataTransfer || {}).types || [], 'Files') >= 0) {
      event.preventDefault();
      pan.classList.add('tk-depot');
    }
  });
  pan.addEventListener('dragleave', (event) => {
    if (!pan.contains(event.relatedTarget)) pan.classList.remove('tk-depot');
  });
  pan.addEventListener('drop', (event) => {
    pan.classList.remove('tk-depot');
    const fs = [].slice.call((event.dataTransfer || {}).files || []);
    if (!fs.length || event.defaultPrevented) return;
    event.preventDefault();
    ticketSheetUpload(sheet, fs);
  });
  overlay.addEventListener('paste', (event) => {
    if (event.target.closest && event.target.closest('textarea,input')) return;
    const fs = [].slice.call((event.clipboardData || {}).files || []);
    if (fs.length) {
      event.preventDefault();
      ticketSheetUpload(sheet, fs);
    }
  });
  new MutationObserver((mutations, obs) => {
    if (!document.body.contains(overlay)) {
      obs.disconnect();
      if (!document.querySelector('#rk-lecteur .tk-fiche[data-id]')) ticketShareUrl(null);
    }
  }).observe(document.body, { childList: true });
}
function ticketSheetState(content, id) {
  const pan = content.closest('.rk-lect-pan');
  const sheet = {
    id: id,
    D: null,
    editing: null,
    pan: pan,
    overlay: pan.parentNode,
    h2: pan.querySelector('h2'),
    subline: pan.querySelector('.rk-f-contexte'),
    act: el('div', 'tk-f-act'),
    st: el('p', 'note tk-f-st'),
    content: el('div', 'tk-f-desc'),
    attachmentsBox: el('section', 'tk-f-pj'),
    hist: el('ol', 'tk-hist'),
    replyBox: el('section', 'tk-rep'),
  };
  pan.classList.add('tk-large');
  content.classList.add('tk-fiche');
  content.dataset.id = id;
  ticketShareUrl(id);
  ticketSheetLayout(sheet, content);
  sheet.settle = rkHoldLoading(sheet.content, { key: 'fiche-ticket', guess: [{ rows: 5 }] });
  return sheet;
}
function openTicketModal(id) {
  const ticket = ticketFindById(id);
  const ticketId = String(id);
  rkOpenSheetModal({
    title: ticket ? ticket.title : 'Ticket ' + ticketNumberLabel(ticketId),
    subtitle:
      'Ticket ' + ticketNumberLabel(ticketId) + (ticket && ticket.repo ? ' · ' + ticket.repo : ''),
    fill: (content) => {
      const sheet = ticketSheetState(content, ticketId);
      ticketSheetBindDrops(sheet);
      ticketSheetLoad(sheet);
    },
  });
}
function ticketRenderHistoryItem({ entry, entryIndex, ctx, id }) {
  const li = el('li', 'tk-h tk-h-' + entry.kind + ' tk-h-' + entry.by);
  const pic = el('i', 'rk-li-pic');
  const content = el('div', 'tk-h-c');
  const when = el('div', 'tk-h-t');
  const author =
    {
      [RK_OWNER.compte]: RK_OWNER.prenom,
      agent: 'Agent de dev',
      framing: 'Agent de cadrage',
      system: 'Système',
    }[entry.by] || entry.by;
  pic.appendChild(
    entry.by === 'agent'
      ? sysAiBrand('local', 'Agent de dev (OpenCode)')
      : entry.by === 'framing'
        ? sysAiBrand('cloud', 'Agent de cadrage (cloud)')
        : createIcon(entry.by === RK_OWNER.compte ? 'tk-moi' : 'sy-serveur')
  );
  li.appendChild(pic);
  when.appendChild(el('b', null, author));
  const verb =
    entry.kind === 'status'
      ? entryIndex === 0
        ? 'a créé le ticket'
        : 'a mis le ticket en'
      : entry.kind === 'comment'
        ? 'a écrit'
        : entry.kind === 'attachment'
          ? 'a joint'
          : 'a modifié le ticket';
  when.appendChild(el('span', null, verb));
  if (entry.kind === 'status' && entry.status && TICKET_STATUSES[entry.status])
    when.appendChild(
      rkStatusBadge(TICKET_STATUSES[entry.status].label, TICKET_STATUSES[entry.status].tone)
    );
  if (entry.kind === 'attachment' && entry.file) {
    const anchor = el('a', 'rk-lien');
    anchor.href = ticketAttachmentUrl(id, entry.file);
    anchor.textContent = entry.file;
    if (TK_IMG.test(entry.file) && ctx.files[entry.file])
      anchor.onclick = (event) => {
        event.preventDefault();
        ctx.viewImage(entry.file);
      };
    else anchor.setAttribute('download', entry.file);
    when.appendChild(anchor);
  }
  when.appendChild(el('small', null, entry.t ? rkDayWhen(entry.t) : ''));
  content.appendChild(when);
  if (ctx.pinnedEntry && ctx.pinnedEntry === entry)
    content.appendChild(el('p', 'tk-h-x', 'Note et captures en haut de la fiche.'));
   else if (
    (entry.kind === 'comment' || entry.kind === 'status') &&
    entry.text
  )
    content.appendChild(ticketRenderMarkdown(entry.text, ctx));
  else if (entry.kind === 'edit' && entry.text) content.appendChild(el('p', 'tk-h-x', entry.text));
  li.appendChild(content);
  return li;
}
const TICKET_NEW_FOCUS_DELAY_MS = 30;
const TICKET_NEW_FOCUS_MIN_WIDTH_PX = 860;
function ticketNewRenderPending(newTicket) {
  const { pendingFiles, ul } = newTicket;
  ul.textContent = '';
  pendingFiles.forEach((pending, index) => {
    ul.appendChild(
      rkListRow({
        picture: TK_IMG.test(pending.fileName) ? 'image' : 'fichier',
        title: pending.fileName,
        subtitle: ticketFormatSize(pending.f.size),
        trailing: rkButton('Retirer', {
          onClick: () => {
            const mark = 'attachments/' + encodeURI(pending.fileName);
            pendingFiles.splice(index, 1);
            newTicket.form.ta.value = newTicket.form.ta.value
              .split('![](' + mark + ')\n')
              .join('')
              .split('![](' + mark + ')')
              .join('');
            ticketNewRenderPending(newTicket);
          },
        }),
      })
    );
  });
}
function ticketNewAddFiles(newTicket, files, kind) {
  const { pendingFiles } = newTicket;
  files.forEach((file) => {
    if (file.size > TICKET_MAX_UPLOAD_BYTES) {
      newTicket.st.textContent = file.name + ' : 25 Mo au plus par fichier';
      return;
    }
    const fileName = ticketSanitizeFilename(file, kind);
    let name = fileName;
    let suffix = 2;
    while (pendingFiles.some((pending) => pending.fileName === name))
      name = fileName.replace(/(\.[^.]+)?$/, '-' + suffix++ + '$1');
    pendingFiles.push({ f: file, fileName: name });
  });
  ticketNewRenderPending(newTicket);
  return pendingFiles;
}
function ticketNewBuildActions(newTicket) {
  const { act } = newTicket;
  const label = el('label', 'tk-pret');
  const sw = rkMiniSwitch();
  act.appendChild(
    rkButton('Joindre', {
      onClick: () => {
        ticketPickFiles(false, (fs) => {
          ticketNewAddFiles(newTicket, fs);
        });
      },
    })
  );
  if (ticketIsTouch())
    act.appendChild(
      rkButton('Photo', {
        onClick: () => {
          ticketPickFiles(true, (fs) => {
            ticketNewAddFiles(newTicket, fs, 'photo');
          });
        },
      })
    );
  sw.onclick = () => {
    newTicket.markReady = !newTicket.markReady;
    sw.setOn(newTicket.markReady);
  };
  label.appendChild(el('span', null, 'Prêt pour l’agent'));
  label.appendChild(sw);
  act.appendChild(label);
}
function ticketNewSubmit(newTicket, button) {
  const { st, pendingFiles } = newTicket;
  const values = newTicket.form.values();
  if (!values.title) {
    st.textContent = 'Donne un titre au ticket.';
    newTicket.form.titleInput.focus();
    return;
  }
  button.disabled = true;
  st.textContent = 'Création…';
  let id = null;
  ticketPostJson('/tickets/new', {
    title: values.title,
    description: values.description,
    repo: values.repo,
    dev_model: values.dev_model,
    ready: newTicket.markReady && !pendingFiles.length,
  })
    .then((created) => {
      id = created.id;
      return pendingFiles.reduce(
        (previous, pending, index) =>
          previous.then(() => {
            st.textContent =
              'Envoi des fichiers (' + (index + 1) + ' sur ' + pendingFiles.length + ')…';
            return ticketUploadFiles(id, pending.f, pending.fileName);
          }),
        Promise.resolve()
      );
    })
    .then(() => {
      if (newTicket.markReady && pendingFiles.length)
        return ticketPostJson('/tickets/status', { id: id, status: 'ready' });
    })
    .then(() => ticketRedrawBoard(true))
    .then(() => {
      openTicketModal(id);
    })
    .catch((error) => {
      button.disabled = false;
      st.textContent =
        (id ? 'Ticket ' + ticketNumberLabel(id) + ' créé, mais : ' : 'Pas créé : ') + error.message;
      if (id) ticketRedrawBoard(true);
    });
}
function ticketNewBindDrops(newTicket) {
  const { pan, overlay } = newTicket;
  pan.addEventListener('dragover', (event) => {
    if ([].indexOf.call((event.dataTransfer || {}).types || [], 'Files') >= 0) {
      event.preventDefault();
      pan.classList.add('tk-depot');
    }
  });
  pan.addEventListener('dragleave', (event) => {
    if (!pan.contains(event.relatedTarget)) pan.classList.remove('tk-depot');
  });
  pan.addEventListener('drop', (event) => {
    pan.classList.remove('tk-depot');
    const fs = [].slice.call((event.dataTransfer || {}).files || []);
    if (!fs.length || event.defaultPrevented) return;
    event.preventDefault();
    ticketNewAddFiles(newTicket, fs);
  });
  overlay.addEventListener('paste', (event) => {
    if (event.target.closest && event.target.closest('textarea,input')) return;
    const fs = [].slice.call((event.clipboardData || {}).files || []);
    if (fs.length) {
      event.preventDefault();
      ticketNewAddFiles(newTicket, fs);
    }
  });
}
function openNewTicketModal() {
  let newTicket = null;
  rkOpenSheetModal({
    title: 'Nouveau ticket',
    subtitle: 'Tickets',
    footer: (close) => {
      const actions = document.createDocumentFragment();
      actions.appendChild(rkButton('Annuler', { onClick: () => close() }));
      actions.appendChild(
        rkButton('Créer le ticket', {
          primary: true,
          onClick: (button) => {
            ticketNewSubmit(newTicket, button);
          },
        })
      );
      return actions;
    },
    fill: (content) => {
      const pan = content.closest('.rk-lect-pan');
      newTicket = {
        pan: pan,
        overlay: pan.parentNode,
        pendingFiles: [],
        form: null,
        ul: el('ul', 'rk-liste tk-attente'),
        act: el('div', 'tk-f-act'),
        st: el('p', 'note tk-f-st'),
        markReady: false,
      };
      pan.classList.add('tk-large');
      content.classList.add('tk-fiche');
      newTicket.form = ticketRenderForm({
        repo: null,
        description: '',
        paste: (file, fileName) => {
          newTicket.pendingFiles.push({ f: file, fileName: fileName });
          ticketNewRenderPending(newTicket);
          return Promise.resolve(fileName);
        },
      });
      content.appendChild(newTicket.form.n);
      ticketNewBuildActions(newTicket);
      content.appendChild(newTicket.act);
      content.appendChild(newTicket.ul);
      content.appendChild(newTicket.st);
      ticketNewBindDrops(newTicket);
      setTimeout(() => {
        if (window.innerWidth > TICKET_NEW_FOCUS_MIN_WIDTH_PX) newTicket.form.titleInput.focus();
      }, TICKET_NEW_FOCUS_DELAY_MS);
    },
  });
}
Object.assign(SYS_ACTIVITY_ICONS, {
  créé: 'tickets',
  brouillon: 'fichier',
  'en attente': 'rk-horloge',
  commencé: 'sparkles',
  'en test': 'checks',
  'à valider': 'image',
  validé: 'checks',
  'en déploiement': 'rk-camion',
  'en production': 'rk-camion',
  fait: 'checks',
  question: 'tk-question',
  commenté: 'tk-bulle',
  'pièce jointe': 'tk-trombone',
  modifié: 'fichier',
});
SYS_ROUTINE_ICONS.tickets = 'tickets';
SYS_SHORT_NAMES.tickets = 'Tickets';
