const TICKET_CARD_ROWS = 6;
const TICKET_QUIET_QUESTION = /sans nouvelles depuis/;
const TICKET_COMMIT_ID = /,? ?(?:et )?(?:commit )?\b[0-9a-f]{12,40}\b/g;
const TICKET_PULL_LINK = /(?:PR )?https:\/\/github\.com\/\S+?\/pull\/(\d+)/g;
const TICKET_CARDS = [
  { id: 'mine', title: 'Pour toi', sky: 'rk-sky-stage', tint: 'rk-o-lampe-t', mine: true },
  {
    id: 'quiet',
    title: 'Sans nouvelles depuis 24 h',
    sky: 'rk-sky-horizon',
    tint: 'rk-o-ciel-t',
    mine: true,
  },
  { id: 'agents', title: 'Agents au travail', sky: 'rk-sky-horizon', tint: 'rk-bleu' },
  { id: 'todo', title: 'À faire', sky: 'rk-sky-night', tint: 'rk-o-nuit-t' },
  { id: 'live', title: 'En production', sky: 'rk-sky-aurora', tint: 'rk-o-son-t' },
  { id: 'cancelled', title: 'Annulés', sky: 'rk-sky-stage', tint: 'rk-t3', optional: true },
];
const TICKET_CARD_OF_STATUS = {
  review: 'mine',
  draft: 'todo',
  ready: 'todo',
  in_production: 'live',
  done: 'live',
  cancelled: 'cancelled',
};
function ticketCardOf(ticket) {
  if (ticket.status === 'blocked')
    return TICKET_QUIET_QUESTION.test(ticket.question || '') ? 'quiet' : 'mine';
  return TICKET_CARD_OF_STATUS[ticket.status] || 'agents';
}
function ticketMatches(ticket, query) {
  const status = (TICKET_STATUSES[ticket.status] || {}).label;
  const text = noteFlattenText(
    [ticketNumberLabel(ticket.id), ticket.title, ticket.repo, status, ticket.question].join(' ')
  );
  return noteFlattenText(query)
    .split(/\s+/)
    .every((word) => text.includes(word));
}
function ticketGroups(tickets, { query, showCanceled }) {
  const found = tickets.filter((ticket) => ticketMatches(ticket, query));
  const latest = (ticket) => ticket.closed_t || ticket.updated_t || 0;
  return TICKET_CARDS.filter((card) => !card.optional || showCanceled || query.trim())
    .map((subject) => {
      const services = found.filter((ticket) => ticketCardOf(ticket) === subject.id);
      if (subject.id === 'todo')
        services.sort((a, b) => Number(b.status === 'ready') - Number(a.status === 'ready'));
      else services.sort((a, b) => latest(b) - latest(a));
      return { subject, services };
    })
    .filter((group) => group.services.length);
}
function ticketStateWords(ticket) {
  const spec = (ticket.spec || {}).status;
  if (ticket.status === 'draft' && spec === 'done') return 'cadré';
  if (ticket.status === 'draft' && spec === 'pending') return 'cadrage en cours';
  if (ticket.status === 'done') return 'sans déploiement';
  return (TICKET_STATUSES[ticket.status] || { label: ticket.status }).label.toLowerCase();
}
function ticketSubtitle(ticket) {
  const number = ticketNumberLabel(ticket.id);
  const card = ticketCardOf(ticket);
  if (card === 'quiet') return number + ' · conversation à reprendre ou à relancer';
  const words = (ticket.question || ticket.review || '')
    .replace(TICKET_PULL_LINK, 'PR $1')
    .replace(TICKET_COMMIT_ID, '');
  if (card === 'mine' && words) return number + ' · ' + words;
  const count = ticket.attachments || 0;
  return [
    number,
    ticket.repo === 'dashboard' ? '' : ticket.repo,
    card === 'live' && ticket.status !== 'done' ? '' : ticketStateWords(ticket),
    count ? count + (count > 1 ? ' pièces jointes' : ' pièce jointe') : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
function ticketAge(timestamp, now) {
  if (!timestamp) return '';
  return rkDuration(Math.max(TICKET_SECONDS_PER_MINUTE, now - timestamp), { short: true });
}
function ticketRow(ticket, nextId) {
  const isNext = String(ticket.id) === nextId && ticket.status === 'ready';
  const badge =
    ticket.status === 'review'
      ? rkStatusBadge('À valider', 'ambre')
      : isNext
        ? rkStatusBadge('Prochain', 'bleu')
        : null;
  const changed = ticket.closed_t || ticket.updated_t;
  const age = el('span', 'rt-next', ticketAge(changed, Date.now() / TICKET_MS_PER_SECOND));
  age.title = rkAgo(changed);
  return rkListRow({
    picture: 'tickets',
    title: ticket.title,
    subtitle: ticketSubtitle(ticket),
    trailing: [badge, age],
    className: 'rt-li tk-li',
    onOpen: () => openTicketModal(ticket.id),
  });
}
function ticketQueueRow(data, nextId) {
  const watch = data.watch || {};
  const max = watch.max || (data.config || {}).max_active || TICKET_DEFAULT_MAX_ACTIVE;
  const running = (data.tickets || []).filter((ticket) =>
    /^(in_progress|testing|deploying)$/.test(ticket.status)
  );
  const active = watch.active != null ? watch.active : running.length;
  const next = nextId ? ' · prochain : ' + ticketNumberLabel(nextId) : '';
  const reason = rkCapitalize(ticketKanbanQueueReason(data, nextId));
  return rkListRow({
    picture: 'sparkles',
    title: active + ' en cours sur ' + max + next,
    subtitle: reason + ' · Cadrage agent cloud · Dev local',
    trailing: watch.stale ? rkStatusBadge('Veilleur arrêté', 'ambre') : null,
    className: 'rt-li',
  });
}
function ticketColumns(view, data) {
  const query = view.search.value;
  const nextId = ticketNextStatus(data);
  const groups = ticketGroups(data.tickets || [], {
    query,
    showCanceled: TICKETS_STATE.showCanceled,
  });
  const agents = TICKET_CARDS.find((card) => card.id === 'agents');
  const mineCount = groups.filter((group) => group.subject.mine).length;
  if (!query.trim() && !groups.some((group) => group.subject === agents))
    groups.splice(mineCount, 0, { subject: agents, services: [] });
  return routineColumns(
    groups.map((group) => ({
      subject: group.subject,
      count: group.services.length,
      services: group.services,
      lead: group.subject === agents ? ticketQueueRow(data, nextId) : null,
    })),
    {
      row: (ticket) => ticketRow(ticket, nextId),
      limit: TICKET_CARD_ROWS,
      empty: 'Aucun ticket à ce nom.',
      split: mineCount || undefined,
    }
  );
}
function ticketSignature(view, data) {
  return JSON.stringify([
    data.tickets,
    data.watch,
    data.config,
    view.search.value,
    TICKETS_STATE.showCanceled,
    TICKETS_STATE.gen,
    Math.floor(Date.now() / TICKET_MS_PER_MINUTE),
  ]);
}
function ticketShowView(view) {
  const isOffice = TICKETS_STATE.view === 'office';
  view.search.hidden = view.canceled.hidden = view.cards.hidden = isOffice;
  view.office.hidden = !isOffice;
  return isOffice;
}
function ticketDrawScreen(view, data) {
  if (!data.available) {
    view.root.replaceChildren(
      rkEmptyState('Le magasin de tickets n’est pas installé sur cette machine.')
    );
    return;
  }
  const isOffice = ticketShowView(view);
  const canceled = (data.counts || {}).cancelled || 0;
  view.canceledSwitch.setOn(TICKETS_STATE.showCanceled);
  view.canceledLabel.textContent = 'Annulés' + (canceled ? ' · ' + canceled : '');
  view.newButton.disabled = !data.writable;
  if (isOffice) {
    officeDraw(view, data);
    return;
  }
  const signature = ticketSignature(view, data);
  if (signature === view.drawn) return;
  view.drawn = signature;
  view.cards.replaceChildren(...ticketColumns(view, data));
}
function ticketViewSwitch(redraw) {
  return rkMiniSegments(
    [
      { value: 'board', label: 'Tableau' },
      { value: 'office', label: 'Bureau' },
    ],
    TICKETS_STATE.view,
    (value) => {
      TICKETS_STATE.view = value;
      try {
        localStorage.setItem('tickets_view', value);
      } catch (_) {
      }
      redraw();
    },
    { className: 'tk-view-seg', label: 'Affichage des tickets' }
  );
}
function ticketStoredView() {
  try {
    return localStorage.getItem('tickets_view') || 'board';
  } catch (_) {
    return 'board';
  }
}
function renderTicketsScreen() {
  const root = el('div', 'rt tk-screen');
  if (!SYNC_ENABLED) {
    root.appendChild(
      rkEmptyState(
        'Les tickets se lisent depuis le serveur (adresse en :8765), sur le Mac ou l’iPhone ' +
          'par Tailscale.'
      )
    );
    return root;
  }
  TICKETS_STATE.view = TICKETS_STATE.view || ticketStoredView();
  const redraw = () => {
    if (TICKETS_STATE.d) ticketDrawScreen(view, TICKETS_STATE.d);
  };
  const view = {
    root,
    search: rkSearchField({ label: 'Chercher un ticket', onInput: redraw }),
    cards: el('div', 'rt-cards'),
    office: el('div', 'tk-office'),
    canceled: el('span', 'tk-annules'),
    canceledSwitch: rkMiniSwitch({ mini: true, label: 'Afficher les annulés' }),
    canceledLabel: el('span', null, 'Annulés'),
    newButton: rkButton('Nouveau ticket', { primary: true, onClick: () => openNewTicketModal() }),
    drawn: '',
  };
  view.canceledSwitch.onclick = () => {
    TICKETS_STATE.showCanceled = !TICKETS_STATE.showCanceled;
    redraw();
  };
  view.canceled.append(view.canceledSwitch, view.canceledLabel);
  const toolbar = el('div', 'tk-bar');
  toolbar.append(view.search, view.canceled, ticketViewSwitch(redraw), view.newButton);
  root.append(toolbar, view.cards, view.office);
  const settle = ticketShowView(view)
    ? rkHoldLoading(view.office, { key: 'bureau', guess: [{ tiles: 4 }, { cards: [[5], [5]] }] })
    : rkHoldLoading(view.cards, { key: 'tickets', guess: [{ cards: [[4], [4, 2, 1]] }] });
  ticketSubscribe(root, (data) => {
    settle(data.available);
    ticketDrawScreen(view, data);
  });
  return root;
}
