const TICKET_REQUEST_HEADING = /^(demande|objectif|contexte|crit[eè]re|risque|pourquoi)/i;
const TICKET_HERO_MAX_PX = 230;
const TICKET_FINAL_STATUSES = ['in_production', 'done', 'cancelled'];
const TICKET_HEROES = {
  blocked: { title: 'L’agent attend ta réponse', tint: 'rk-o-lampe-t' },
  review: { title: 'À valider', tint: 'rk-o-lampe-t', steps: ['review'] },
  approved: { title: 'Validé', tint: 'rk-bleu', steps: ['review', 'auto_review'] },
  auto_review: { title: 'Ce que l’agent a fait', tint: 'rk-bleu', steps: ['auto_review'] },
  deploying: { title: 'Ce que l’agent a fait', tint: 'rk-bleu', steps: ['review', 'auto_review'] },
  in_production: { title: 'Ce qui a été livré', tint: 'rk-o-son-t', steps: ['in_production'] },
  done: { title: 'Ce qui a été fait', tint: 'rk-o-son-t', steps: ['done'] },
};
function ticketSplitDescription(description) {
  const parts = { request: [], spec: [] };
  let current = 'request';
  let level = 0;
  let isCode = false;
  String(description || '')
    .split('\n')
    .forEach((line) => {
      if (/^\s*(```|~~~)/.test(line)) isCode = !isCode;
      const heading = isCode ? null : /^(#{1,6})\s+(.*)$/.exec(line);
      if (heading && (!level || heading[1].length <= level)) {
        level = heading[1].length;
        current = TICKET_REQUEST_HEADING.test(heading[2]) ? 'request' : 'spec';
      }
      parts[current].push(line);
    });
  const request = parts.request.join('\n').trim();
  const spec = parts.spec.join('\n').trim();
  return request ? { request, spec } : { request: spec, spec: '' };
}
function ticketProgress(ticket) {
  const last = new Map();
  ticket.history
    .filter((entry) => entry.kind === 'status' && TICKET_STATUSES[entry.status])
    .forEach((entry) => {
      last.delete(entry.status);
      last.set(entry.status, entry.t);
    });
  const isQueued = (status) => /^(draft|ready|blocked|cancelled)$/.test(status);
  const steps = [...last]
    .filter(([status]) => status !== ticket.status && !isQueued(status))
    .map(([status, t]) => ({ label: TICKET_STATUSES[status].label, t, state: 'done' }));
  const status = TICKET_STATUSES[ticket.status] || { label: ticket.status };
  const now = { label: status.label, t: last.get(ticket.status) || ticket.updated_t, state: 'now' };
  const created = { label: 'Créé', t: ticket.created_t, state: 'done' };
  const next = { label: TICKET_STATUSES.in_production.label, t: 0, state: 'next' };
  return [
    ...(ticket.status === 'draft' ? [] : [created]),
    ...steps,
    now,
    ...(TICKET_FINAL_STATUSES.includes(ticket.status) ? [] : [next]),
  ];
}
function ticketHeroEntry(ticket) {
  const { steps } = TICKET_HEROES[ticket.status] || {};
  const latest = ticket.history.slice().reverse();
  if (ticket.status === 'blocked')
    return latest.find((entry) => entry.by !== RK_OWNER.compte && entry.text) || null;
  return (
    latest.find(
      (entry) => entry.kind === 'status' && (steps || []).includes(entry.status) && entry.text
    ) || null
  );
}
function ticketClampHero(sheet, note) {
  if (sheet.isHeroOpen || note.scrollHeight <= TICKET_HERO_MAX_PX) return;
  note.classList.add('tk-clamp');
  const more = rkButton('Tout lire', {
    onClick: () => {
      sheet.isHeroOpen = true;
      note.classList.remove('tk-clamp');
      more.remove();
    },
  });
  note.after(more);
}
function ticketSheetPaintHero(sheet, ticket) {
  const { hero, heroNote, replyBox, main } = sheet;
  const subject = TICKET_HEROES[ticket.status];
  const entry = ticketHeroEntry(ticket);
  const expects = ticket.status === 'blocked' || ticket.status === 'review';
  heroNote.replaceChildren();
  hero.hidden = !subject || !(entry || expects);
  const home = expects ? hero : main;
  if (replyBox.parentNode !== home) home.appendChild(replyBox);
  if (hero.hidden) return null;
  hero.style.setProperty('--rk-sujet', 'var(--' + subject.tint + ')');
  const head = el('div', 'tk-hero-t');
  head.append(
    el('b', null, subject.title),
    el('small', null, entry && entry.t ? rkDayWhen(entry.t) : '')
  );
  const note = entry
    ? ticketRenderMarkdown(entry.text, ticketSheetContext(sheet))
    : el('p', 'note', 'Pas de note de l’agent : regarde les pièces jointes.');
  heroNote.append(head, note);
  ticketClampHero(sheet, note);
  return entry;
}
function ticketSheetPaintProgress(sheet, ticket) {
  const { tint } = TICKET_HEROES[ticket.status] || { tint: 'rk-bleu' };
  sheet.progress.style.setProperty('--rk-sujet', 'var(--' + tint + ')');
  sheet.progress.replaceChildren(
    ...ticketProgress(ticket).map(({ label, t, state }) => {
      const step = el('li', 'tk-step ' + state);
      if (state === 'now') step.setAttribute('aria-current', 'step');
      step.append(el('b', null, label), el('small', null, t ? rkDayWhen(t) : 'pas encore'));
      return step;
    })
  );
}
function ticketRankWords(ticket, ids, position) {
  if (!/^(draft|ready)$/.test(ticket.status) || position < 0) return '';
  const place = position ? position + 1 + 'e' : '1er';
  const queue = ticket.status === 'ready' ? 'en attente' : 'en brouillon';
  return place + ' sur ' + ids.length + ' ' + queue;
}
function ticketSheetPaintDetails({ sheet, ticket, ids, position }) {
  const orca = ticket.orca || {};
  const watch = (TICKETS_STATE.d || {}).watch || {};
  const isHeld = ticket.status === 'approved' && String(watch.next) === sheet.id && watch.reason;
  const session = orca.link
    ? ticketOrcaLink(orca)
    : orca.worktree
      ? orca.display_name || orca.worktree
      : '';
  if (orca.link) session.title = ticketOrcaPath(ticket);
  sheet.details.replaceChildren();
  rkSheetRows(sheet.details, [
    { label: 'Dépôt', value: ticket.repo || 'au choix de l’agent' },
    { label: 'Modèle', value: ticketDevModelLabel(ticket.dev_model) },
    { label: 'Choix du modèle', value: ticketDevModelWho(ticket.dev_model) },
    { label: 'Mis à jour', value: rkAgo(ticket.updated_t) },
    { label: 'Priorité', value: ticketRankWords(ticket, ids, position) },
    { label: 'L’agent attend', value: isHeld ? watch.reason : '' },
    { label: 'Session', value: session },
  ]);
}
function ticketSheetPaintTabs(sheet) {
  const panes = { request: sheet.content, spec: sheet.spec, history: sheet.hist };
  if (sheet.editing || (sheet.pane === 'spec' && !sheet.hasSpec)) sheet.pane = 'request';
  const choices = [
    { value: 'request', label: 'Demande' },
    sheet.hasSpec ? { value: 'spec', label: 'Consignes' } : null,
    { value: 'history', label: 'Historique ' + sheet.D.history.length },
  ].filter(Boolean);
  const show = (pane) => {
    sheet.pane = pane;
    Object.keys(panes).forEach((name) => {
      panes[name].hidden = name !== pane;
    });
  };
  const label = 'Texte du ticket';
  sheet.tabs.hidden = !!sheet.editing;
  sheet.tabs.replaceChildren(rkMiniSegments(choices, sheet.pane, show, { label }));
  show(sheet.pane);
}
function ticketSheetPaintDescription(sheet, ticket) {
  const { request, spec } = ticketSplitDescription(ticket.description);
  const context = ticketSheetContext(sheet);
  sheet.hasSpec = !!spec;
  ticketSheetPaintTabs(sheet);
  if (sheet.editing) return;
  sheet.content.replaceChildren(
    request ? ticketRenderMarkdown(request, context) : el('p', 'note', 'Pas de description.')
  );
  sheet.spec.replaceChildren(ticketRenderMarkdown(spec, context));
}
function ticketSheetLayout(sheet, body) {
  const titled = (title, node) => {
    const section = el('section', 'tk-side-s');
    section.append(el('h3', null, title), node);
    return section;
  };
  sheet.hero = el('section', 'tk-hero');
  sheet.heroNote = el('div', 'tk-hero-n');
  sheet.main = el('div', 'tk-main');
  sheet.side = el('aside', 'tk-side');
  sheet.go = el('div', 'tk-f-go');
  sheet.progress = el('ol', 'tk-steps');
  sheet.details = el('div', 'tk-details');
  sheet.spec = el('div', 'tk-f-spec');
  sheet.tabs = el('div', 'tk-tabs');
  sheet.pane = 'request';
  sheet.hero.hidden = sheet.tabs.hidden = sheet.spec.hidden = sheet.hist.hidden = true;
  sheet.hero.append(sheet.heroNote);
  sheet.main.append(
    sheet.hero,
    sheet.go,
    sheet.st,
    sheet.attachmentsBox,
    sheet.tabs,
    sheet.content,
    sheet.spec,
    sheet.hist,
    sheet.replyBox
  );
  sheet.side.append(
    titled('Avancement', sheet.progress),
    titled('Détails', sheet.details),
    sheet.act
  );
  body.append(sheet.main, sheet.side);
}
