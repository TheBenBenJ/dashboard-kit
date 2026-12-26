const OFFICE_POLL_MS = 2000;
const OFFICE_TICK_MS = 1000;
const OFFICE_FLASH_MS = 6000;
const OFFICE_CURVE_READINGS = 60;
const OFFICE_CURVE = { width: 600, height: 72, margin: 3 };
const OFFICE_FEED_ROWS = 9;
const OFFICE_STATION_PARCELS = 3;
const OFFICE_MOVE_MS = 900;
const OFFICE_MAC_MEMORY_GB = 48;
const OFFICE_MB_PER_GB = 1024;
const OFFICE_MODEL_LABEL = 'Modèle local';
const OFFICE_DAY_SECONDS = 86400;
const OFFICE_DAYS_SHOWN = 7;
const OFFICE_CHART_ROUTINES = 5;
const OFFICE_KWH_DECIMALS = 2;
const OFFICE_LOST_AFTER = 3;
const OFFICE_STATIONS = [
  { id: 'draft', label: 'Brouillon', owner: 'Toi', icon: 'notes' },
  { id: 'ready', label: 'File', owner: 'Veilleur', icon: 'rk-chrono' },
  { id: 'in_progress', label: 'Développement', owner: 'Agent', icon: 'clavier' },
  { id: 'testing', label: 'Test', owner: 'Agent', icon: 'checks' },
  { id: 'auto_review', label: 'Revue auto', owner: 'Agent cloud', icon: 'rk-oeil' },
  { id: 'review', label: 'À valider', owner: 'Toi', icon: 'image' },
  { id: 'deploying', label: 'Déploiement', owner: 'Agent', icon: 'rk-camion' },
  { id: 'in_production', label: 'En production', owner: 'Livré', icon: 'rk-colis' },
];
const OFFICE_MOVING_STATIONS = ['in_progress', 'testing', 'auto_review', 'deploying'];
const OFFICE_MACHINES = [
  {
    id: 'server',
    label: 'PC gaming',
    model: 'Qwen 9B',
    tint: 'rk-c-bleu',
    curve: 'rk-c-vert',
    image: 'pc',
    readings: ['Processeur', 'GPU', 'VRAM'],
  },
  {
    id: 'mac',
    label: 'MacBook Pro',
    model: 'Qwen 35B',
    tint: 'rk-c-violet',
    curve: 'rk-c-bleu',
    image: 'mac',
    readings: ['GPU', 'Mémoire'],
  },
  { id: 'cloud', label: 'Agent cloud', model: '', tint: 'rk-c-orange', image: null, readings: [] },
];
const OFFICE_CHART_TINTS = ['rk-c-bleu', 'rk-c-rose', 'rk-c-ciel', 'rk-c-violet', 'rk-c-orange'];
const OFFICE_OTHERS_TINT = 'rk-c-ardoise';
SYS_ROUTINE_ICONS['ticket-watch.service'] = 'tickets';
SYS_ROUTINE_ICONS['mail-bookings.service'] = 'agenda';
function officeRoutineMachines(routine) {
  const machines = [];
  if (routine.engines.includes('local')) machines.push(routine.where === 'mac' ? 'mac' : 'server');
  if (routine.engines.includes('cloud')) machines.push('cloud');
  return machines;
}
function officeTicketMachine(ticket) {
  const model = (ticket.dev_model || {}).id || 'qwen-35b';
  return (
    { 'qwen-9b': 'server', 'qwen-35b': 'mac' }[model] || (/^cloud/.test(model) ? 'cloud' : null)
  );
}
function officeSetText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}
function officeReplace(node, key, build) {
  if (node.officeKey === key) return;
  node.officeKey = key;
  node.replaceChildren(...[].concat(build()).filter(Boolean));
}
function officeBuildStation(station) {
  const root = el('div', 'of-station');
  const belt = svg('svg', { class: 'of-belt', 'aria-hidden': 'true' });
  belt.appendChild(svg('line', { x1: '0', y1: '50%', x2: '100%', y2: '50%' }));
  const post = el('i', 'of-post');
  post.appendChild(createIcon(station.icon));
  const rail = el('div', 'of-rail');
  rail.append(belt, post);
  const text = el('div', 'of-station-tx');
  const count = el('b', 'of-count', '0');
  text.append(count, el('span', 'of-station-l', station.label), el('small', null, station.owner));
  const parcels = el('div', 'of-parcels');
  root.append(rail, text, parcels);
  return { root, count, parcels };
}
function officeBuildLine() {
  const line = el('div', 'of-line');
  const stations = {};
  OFFICE_STATIONS.forEach((station) => {
    stations[station.id] = officeBuildStation(station);
    line.appendChild(stations[station.id].root);
  });
  const calls = el('ul', 'rk-liste of-calls');
  const body = el('div');
  body.append(line, calls);
  const frame = rkCard({ title: 'La chaîne des tickets', description: ' ', content: body });
  return { frame, stations, calls, reason: frame.querySelector('.rk-cadre-sub') };
}
function officeBuildParcel(ticket) {
  const parcel = el('button', 'of-parcel', ticketNumberLabel(ticket.id));
  parcel.type = 'button';
  parcel.title = ticket.title;
  parcel.onclick = () => openTicketModal(ticket.id);
  return parcel;
}
function officeSlide(parcel, from) {
  const to = parcel.getBoundingClientRect();
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (still || !from.width || !to.width || !parcel.animate) return;
  if (Math.abs(from.left - to.left) < 2 && Math.abs(from.top - to.top) < 2) return;
  parcel.animate(
    [
      { transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)` },
      { transform: 'none' },
    ],
    { duration: OFFICE_MOVE_MS, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' }
  );
}
function officeUpdateLine(view, data) {
  const groups = ticketKanbanGroup(data);
  const before = new Map();
  view.parcels.forEach((parcel, id) => before.set(id, parcel.getBoundingClientRect()));
  const shown = new Map();
  OFFICE_STATIONS.forEach(({ id }) => {
    const station = view.line.stations[id];
    const tickets = groups[id] || [];
    officeSetText(station.count, String(tickets.length));
    station.root.classList.toggle('sans', !tickets.length);
    station.root.classList.toggle(
      'actif',
      OFFICE_MOVING_STATIONS.includes(id) && tickets.some((ticket) => ticket.status !== 'blocked')
    );
    const nodes = tickets.slice(0, OFFICE_STATION_PARCELS).map((ticket) => {
      const parcel = view.parcels.get(ticket.id) || officeBuildParcel(ticket);
      parcel.classList.toggle('question', ticket.status === 'blocked');
      shown.set(ticket.id, parcel);
      return parcel;
    });
    const key = nodes.map((node) => node.textContent).join();
    if (tickets.length > OFFICE_STATION_PARCELS)
      nodes.push(el('span', 'of-more', '+ ' + (tickets.length - OFFICE_STATION_PARCELS)));
    officeReplace(station.parcels, key + '/' + tickets.length, () => nodes);
  });
  shown.forEach((parcel, id) => before.has(id) && officeSlide(parcel, before.get(id)));
  view.parcels = shown;
  const reason = ticketKanbanQueueReason(data, ticketNextStatus(data));
  officeSetText(view.line.reason, reason.charAt(0).toUpperCase() + reason.slice(1));
  officeUpdateCalls(view, data);
}
function officeUpdateCalls(view, data) {
  const waiting = (data.tickets || []).filter((ticket) => /^(blocked|review)$/.test(ticket.status));
  const key = waiting.map((ticket) => ticket.id + ticket.status + ticket.title).join();
  officeReplace(view.line.calls, key, () =>
    waiting.map((ticket) =>
      rkListRow({
        picture: ticket.status === 'blocked' ? 'tk-question' : 'image',
        title: ticketNumberLabel(ticket.id) + ' · ' + ticket.title,
        subtitle: ticket.question || null,
        trailing: rkStatusBadge(ticket.status === 'blocked' ? 'Question' : 'À valider', 'ambre'),
        onOpen: () => openTicketModal(ticket.id),
      })
    )
  );
}
function officeBuildCurve({ id, curve }) {
  const { width, height } = OFFICE_CURVE;
  const root = svg('svg', {
    class: 'of-curve',
    viewBox: `0 0 ${width} ${height}`,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });
  root.style.color = 'var(--' + curve + ')';
  const fill = svg('linearGradient', { id: 'of-curve-' + id, x1: 0, x2: 0, y1: 0, y2: 1 });
  fill.append(svg('stop', { offset: 0 }), svg('stop', { offset: 1 }));
  const area = svg('path', { class: 'area', fill: `url(#of-curve-${id})` });
  const line = svg('path', { class: 'line' });
  root.append(fill, area, line);
  return { root, area, line, history: [] };
}
function officeCurvePoints(history) {
  const { width, height, margin } = OFFICE_CURVE;
  const step = width / (history.length - 1);
  return history.map((percent, index) => ({
    x: index * step,
    y: height - margin - (Math.max(0, Math.min(100, percent)) / 100) * (height - 2 * margin),
  }));
}
function officeUpdateCurve({ area, line, history }, percent) {
  if (percent == null) history.length = 0;
  else history.push(percent);
  if (history.length > OFFICE_CURVE_READINGS) history.shift();
  const path = history.length > 1 ? rkSmoothPath(officeCurvePoints(history)) : '';
  const { width, height } = OFFICE_CURVE;
  line.setAttribute('d', path);
  area.setAttribute('d', path && `${path} L${width},${height} L0,${height}Z`);
}
function officeSetReading(reading, text, hint) {
  officeSetText(reading.figure, text == null ? '–' : text);
  reading.root.title = hint || '';
}
function officeBuildReadings(labels) {
  const root = el('div', 'of-readings');
  const readings = {};
  labels.forEach((label) => {
    const reading = { root: el('span', null, label), figure: el('b', null, '–') };
    reading.root.appendChild(reading.figure);
    readings[label] = reading;
    root.appendChild(reading.root);
  });
  return { root, readings };
}
function officeBuildMachine(machine) {
  const root = el('div', 'of-machine');
  root.style.setProperty('--m', 'var(--' + machine.tint + ')');
  const art = el('div', 'of-art');
  if (machine.image) {
    const image = el('img');
    image.src = '/office/' + machine.image + '.png';
    image.alt = machine.label;
    art.appendChild(image);
  }
  const head = el('div', 'of-machine-t');
  const model = el('span', null, machine.model);
  const state = el('span', 'of-state');
  head.append(el('b', null, machine.label), model, state);
  const figure = el('div', 'of-figure');
  const detail = el('div', 'of-detail');
  const progress = el('div', 'of-track of-call');
  progress.appendChild(el('i'));
  const body = el('div', 'of-machine-b');
  body.append(head, figure, detail, progress);
  root.append(art, body);
  const view = { root, art, model, state, figure, detail, progress };
  if (!machine.curve) return view;
  const curve = officeBuildCurve(machine);
  const { root: figures, readings } = officeBuildReadings(machine.readings);
  root.append(curve.root, figures);
  return { ...view, curve, readings };
}
function officeSetMachine(machine, { state, tone, figure, detail, active, off, progress }) {
  officeReplace(machine.state, state, () => rkStatusBadge(state, tone));
  officeSetText(machine.figure, figure);
  officeSetText(machine.detail, detail || '');
  machine.root.classList.toggle('actif', !!active);
  machine.root.classList.toggle('eteint', !!off);
  machine.progress.classList.toggle('actif', progress != null);
  machine.progress.firstChild.style.width = (progress || 0) + '%';
}
function officeRate(previous, tokens, now) {
  if (!previous || previous.tokens == null || tokens == null) return null;
  const seconds = now - previous.now;
  return seconds > 0 && tokens >= previous.tokens ? (tokens - previous.tokens) / seconds : null;
}
function officeMachineTickets(view, machineId) {
  return ((view.data || {}).tickets || []).filter(
    (ticket) =>
      (/^(in_progress|testing|deploying)$/.test(ticket.status) &&
        officeTicketMachine(ticket) === machineId) ||
      (machineId === 'cloud' && ticket.spec && ticket.spec.status === 'in_progress')
  );
}
function officeTicketsText(tickets) {
  return tickets.map((ticket) => ticketNumberLabel(ticket.id) + ' ' + ticket.title).join(' · ');
}
function officeCountCalls(view, { server, now }) {
  const before = view.last && view.last.server;
  const started = before && before.available && server.available && before.call !== server.call;
  if (started) view.callsSeen = (view.callsSeen || 0) + 1;
  if (started || server.busy) view.lastCallAt = now;
}
function officeIdleText(view) {
  if (!view.lastCallAt) return 'Aucun appel depuis l’ouverture de cette vue';
  const calls = view.callsSeen || 1;
  return (
    'Dernier appel ' +
    rkAgo(view.lastCallAt) +
    ' · ' +
    calls +
    (calls > 1 ? ' appels vus' : ' appel vu')
  );
}
function officeWorkers({ server, work }) {
  return work.workers.filter(({ label }) => !server.busy || label !== OFFICE_MODEL_LABEL);
}
function officeServerState({ server, work }, workers) {
  if (server.busy || workers.length) return 'Au travail';
  if (!server.available) return 'Indisponible';
  return work.available ? 'Au repos' : 'Modèle au repos';
}
function officeServerFigure({ server }, workers, rate) {
  if (server.busy) {
    if (rate) return formatNumber(rate, 0, 0) + ' jetons/s';
    return server.decoded ? 'Écriture' : 'Lecture';
  }
  if (workers.length) {
    const cores = workers.reduce((sum, worker) => sum + worker.cores, 0);
    return formatNumber(cores, 1, 1) + (cores >= 2 ? ' cœurs occupés' : ' cœur occupé');
  }
  return server.available ? 'En attente d’un appel' : 'Modèle injoignable';
}
function officeMeasure(value, unit, decimals = 0) {
  return value == null ? null : formatNumber(value, decimals, decimals) + unit;
}
function officeUpdateServerReadings({ readings, curve }, { work, gpu }) {
  const card = gpu || {};
  const memory = card.mem_used == null ? null : card.mem_used / OFFICE_MB_PER_GB;
  officeUpdateCurve(curve, work.percent);
  officeSetReading(
    readings.Processeur,
    officeMeasure(work.percent, ' %'),
    officeMeasure(work.temp, ' °C')
  );
  const heat = [officeMeasure(card.temp, ' °C'), officeMeasure(card.power, ' W')];
  officeSetReading(readings.GPU, officeMeasure(card.util, ' %'), heat.filter(Boolean).join(', '));
  officeSetReading(
    readings.VRAM,
    officeMeasure(memory, ' Go', 1),
    card.mem_total ? 'sur ' + officeMeasure(card.mem_total / OFFICE_MB_PER_GB, ' Go') : ''
  );
}
function officeUpdateServer(view, live) {
  const machine = view.machines.server;
  const { server, callers } = live;
  const workers = officeWorkers(live);
  officeCountCalls(view, live);
  const sameCall = view.last && view.last.server.busy && view.last.server.call === server.call;
  const previous = sameCall ? { tokens: view.last.server.decoded, now: view.last.now } : null;
  const rate = server.busy ? officeRate(previous, server.decoded, live.now) : null;
  const who = callers.map((caller) => sysFormatRoutineLabel(caller.label)).join(' · ');
  const tickets = officeTicketsText(officeMachineTickets(view, 'server'));
  const working = server.busy > 0 || workers.length > 0;
  const load = workers
    .map(({ label, cores }) => sysFormatRoutineLabel(label) + ' ' + formatNumber(cores, 1, 1))
    .join(' · ');
  const reading = server.prompt_tokens ? formatNumber(server.prompt_tokens) + ' jetons lus' : '';
  const written =
    server.decoded != null
      ? formatNumber(server.decoded) + (server.limit ? ' sur ' + server.limit : '') + ' écrits'
      : '';
  officeSetMachine(machine, {
    state: officeServerState(live, workers),
    tone: working ? 'bleu' : server.available ? undefined : 'ambre',
    figure: officeServerFigure(live, workers, rate),
    detail: server.busy
      ? [who || 'Origine inconnue', reading, written, load].filter(Boolean).join(' · ')
      : [load, tickets].filter(Boolean).join(' · ') ||
        (server.available ? officeIdleText(view) : ''),
    active: working,
    off: !server.available && !working,
    progress: server.busy && server.limit ? (server.decoded / server.limit) * 100 : null,
  });
  officeUpdateServerReadings(machine, live);
}
function officeUpdateMac(view, live) {
  const machine = view.machines.mac;
  const { mac } = live;
  const previous = view.last && { tokens: view.last.mac.tokens, now: view.last.now };
  const rate = mac.running ? officeRate(previous, mac.tokens, live.now) : null;
  const asleep = ((view.data || {}).watch || {}).mac_reachable === false;
  officeSetMachine(machine, {
    state: !mac.available
      ? asleep
        ? 'Absent'
        : 'Indisponible'
      : mac.running
        ? 'Au travail'
        : 'Au repos',
    tone: mac.running ? 'bleu' : undefined,
    figure: !mac.available
      ? 'Modèle injoignable'
      : mac.running
        ? rate
          ? formatNumber(rate, 0, 0) + ' jetons/s'
          : 'Lecture'
        : 'En attente d’un appel',
    detail: [
      officeTicketsText(officeMachineTickets(view, 'mac')),
      mac.waiting ? mac.waiting + ' en attente' : '',
      mac.finished ? formatNumber(mac.finished) + ' appels depuis son démarrage' : '',
    ]
      .filter(Boolean)
      .join(' · '),
    active: mac.running > 0,
    off: !mac.available,
    progress: null,
  });
  const memory = mac.memory_mb == null ? null : mac.memory_mb / OFFICE_MB_PER_GB;
  officeUpdateCurve(machine.curve, mac.gpu);
  officeSetReading(machine.readings.GPU, officeMeasure(mac.gpu, ' %'));
  officeSetReading(
    machine.readings['Mémoire'],
    officeMeasure(memory, ' Go', 1),
    'sur ' + OFFICE_MAC_MEMORY_GB + ' Go'
  );
}
function officeUpdateCloud(view, routines) {
  const machine = view.machines.cloud;
  const provider = ((view.data || {}).office_activity || {}).cloud_provider;
  const name = SYS_CLOUD_AGENT_NAMES[provider];
  officeSetText(machine.model, name || 'Fournisseur inconnu');
  officeReplace(machine.art, provider || 'cloud', () =>
    name ? rkLogo(SYS_CLOUD_AGENT_DOMAINS[provider], name, 'of-logo') : createIcon('cloud')
  );
  const tickets = officeMachineTickets(view, 'cloud');
  const running = routines.filter(
    (routine) => routine.running && officeRoutineMachines(routine).join() === 'cloud'
  );
  const active = tickets.length + running.length;
  officeSetMachine(machine, {
    state: active ? 'Au travail' : 'Rien de lancé',
    tone: active ? 'bleu' : undefined,
    figure: active
      ? active + (active > 1 ? ' tâches en cours' : ' tâche en cours')
      : 'Prêt à cadrer',
    detail: [officeTicketsText(tickets)]
      .concat(running.map((routine) => sysFormatRoutineLabel(routine.label)))
      .filter(Boolean)
      .join(' · '),
    active: active > 0,
  });
}
function officeBuildRoutine(routine) {
  const machine = officeRoutineMachines(routine)[0];
  const tint = (OFFICE_MACHINES.find(({ id }) => id === machine) || {}).tint || 'rk-bleu';
  const left = el('small');
  const bar = el('i');
  const track = el('div', 'of-track');
  track.appendChild(bar);
  const root = rkListRow({
    picture: SYS_ROUTINE_ICONS[routine.id] || 'activite',
    title: sysFormatRoutineLabel(routine.label),
    body: [left, track],
    subject: 'routine',
    tint,
    className: 'of-routine',
  });
  root.style.setProperty('--m', 'var(--' + tint + ')');
  return { root, left, bar, routine, litUntil: 0 };
}
function officeUpdateRoutines(view, routines) {
  const now = Date.now();
  routines.forEach((routine) => {
    const row = view.routines.get(routine.id) || officeBuildRoutine(routine);
    const left = row.routine.last_start !== routine.last_start;
    if (left && view.routines.has(routine.id)) row.litUntil = now + OFFICE_FLASH_MS;
    row.routine = routine;
    view.routines.set(routine.id, row);
  });
  const ordered = routines
    .slice()
    .sort((a, b) => b.running - a.running || (a.next || Infinity) - (b.next || Infinity));
  const key = ordered.map((routine) => routine.id).join();
  if (view.routineList.officeKey !== key) {
    officeReplace(view.routineList, key, () => ordered.map(({ id }) => view.routines.get(id).root));
    view.layoutDirty = true;
  }
}
function officeRoutineText(routine, secondsLeft) {
  if (routine.running) return 'En cours';
  if (routine.status === 'failed') return 'Dernier passage en échec';
  if (routine.status === 'asleep') return 'Mac absent';
  if (routine.status === 'suspended') return 'Suspendue';
  if (!routine.next) return routine.schedule || 'À la demande';
  if (secondsLeft <= 0) return 'Départ imminent';
  return secondsLeft > OFFICE_DAY_SECONDS
    ? rkShortDate(new Date(routine.next * TICKET_MS_PER_SECOND), 'date')
    : 'dans ' + rkDuration(secondsLeft, { precise: true });
}
function officeTickRoutines(view) {
  const now = Date.now();
  view.routines.forEach((row) => {
    const { routine } = row;
    const secondsLeft = (routine.next || 0) - now / TICKET_MS_PER_SECOND;
    const span = routine.next && routine.last_start ? routine.next - routine.last_start : 0;
    officeSetText(row.left, officeRoutineText(routine, secondsLeft));
    const share = span > 0 ? 1 - secondsLeft / span : 0;
    row.bar.style.width = (routine.running ? 100 : Math.max(0, Math.min(1, share)) * 100) + '%';
    row.root.classList.toggle('actif', routine.running || row.litUntil > now);
  });
  officeLightThreads(view);
}
function officeThreadPath(from, to) {
  const middle = (from.x + to.x) / 2;
  return `M${from.x} ${from.y} C${middle} ${from.y} ${middle} ${to.y} ${to.x} ${to.y}`;
}
function officeLayoutThreads(view) {
  view.layoutDirty = false;
  const box = view.floor.getBoundingClientRect();
  view.threads.textContent = '';
  view.threadList = [];
  if (!box.width || getComputedStyle(view.threads).display === 'none') return;
  const at = (node, side) => {
    const rect = node.getBoundingClientRect();
    return { x: rect[side] - box.left, y: rect.top + rect.height / 2 - box.top };
  };
  const add = (from, to, info) => {
    const group = svg('g', { class: 'of-thread', style: 'color:var(--' + info.tint + ')' });
    const d = officeThreadPath(from, to);
    group.append(svg('path', { d, class: 'fil' }), svg('path', { d, class: 'flux' }));
    view.threads.appendChild(group);
    view.threadList.push({ ...info, group });
  };
  const tintOf = (id) => OFFICE_MACHINES.find((machine) => machine.id === id).tint;
  view.routines.forEach((row) => {
    if (!row.root.isConnected) return;
    const machines = officeRoutineMachines(row.routine);
    machines.forEach((id) => {
      const info = { row, machine: id, tint: tintOf(id), sure: machines.length === 1 };
      add(at(row.root, 'right'), at(view.machines[id].root, 'left'), info);
    });
  });
  OFFICE_MACHINES.forEach(({ id, tint }) => {
    const from = at(view.machines[id].root, 'right');
    add(from, { x: at(view.feedList, 'left').x, y: from.y }, { machine: id, tint });
  });
}
function officeLightThreads(view) {
  const now = Date.now();
  const callers = ((view.live || {}).callers || []).map((caller) => caller.routine);
  (view.threadList || []).forEach((thread) => {
    const { row, machine, sure, group } = thread;
    const lit = row
      ? (machine === 'server' && callers.includes(row.routine.id)) ||
        (sure && (row.routine.running || row.litUntil > now))
      : view.machines[machine].root.classList.contains('actif');
    group.classList.toggle('actif', lit);
  });
}
function officeBuildFeedRow(item) {
  const trailing = el('small', 'of-when');
  trailing.dataset.t = item.time;
  const title = sysFormatRoutineLabel(item.label) + (item.count > 1 ? ' ×' + item.count : '');
  const action = item.action.charAt(0).toUpperCase() + item.action.slice(1);
  return rkListRow({
    picture: SYS_ROUTINE_ICONS[item.routine] || 'activite',
    title,
    subtitle: [action, item.subject].filter(Boolean).join(' · '),
    trailing,
    className: 'of-out',
  });
}
function officeUpdateFeed(view, activity) {
  const items = (activity.feed || []).slice(0, OFFICE_FEED_ROWS);
  const key = items.map((item) => item.time + item.routine + item.action + item.count).join();
  if (view.feedList.officeKey === key) return;
  const newest = view.feedNewest;
  officeReplace(view.feedList, key, () =>
    items.map((item) => {
      const row = officeBuildFeedRow(item);
      if (newest && item.time > newest) {
        row.classList.add('neuf');
        const source = view.routines.get(item.routine);
        if (source) source.litUntil = Date.now() + OFFICE_FLASH_MS;
      }
      return row;
    })
  );
  if (items.length) view.feedNewest = items[0].time;
  view.layoutDirty = true;
}
function officeDeliveries(data) {
  const midnight = new Date();
  midnight.setHours(0, 0, 0, 0);
  const perDay = new Array(OFFICE_DAYS_SHOWN).fill(0);
  (data.tickets || []).forEach((ticket) => {
    if (ticket.status !== 'in_production' || !ticket.closed_t) return;
    const age = Math.ceil(
      (midnight.getTime() / TICKET_MS_PER_SECOND - ticket.closed_t) / OFFICE_DAY_SECONDS
    );
    const index = OFFICE_DAYS_SHOWN - 1 - Math.max(0, age);
    if (index >= 0) perDay[index]++;
  });
  return perDay;
}
function officeUpdateFigures(view, data) {
  const activity = data.office_activity || {};
  const deliveries = officeDeliveries(data);
  const delivered = deliveries.reduce((sum, amount) => sum + amount, 0);
  const day = activity.day;
  const items = [];
  if (day) {
    items.push({
      libelle: 'Actions aujourd’hui',
      valeur: formatNumber(day.total),
      note: 'toutes routines',
      ico: 'activite',
      viz: rkMiniBars(activity.per_day || [], (activity.per_day || []).length - 1),
    });
    const share = day.total ? Math.round((day.local / day.total) * 100) : 0;
    items.push({
      libelle: 'Faites par l’IA locale',
      valeur: formatNumber(day.local),
      note: share + ' % des actions du jour',
      ico: 'sparkles',
      viz: rkMiniProgress(share),
    });
  }
  items.push({
    libelle: 'Tickets livrés en 7 jours',
    valeur: formatNumber(delivered),
    note: deliveries[OFFICE_DAYS_SHOWN - 1] + ' aujourd’hui',
    ico: 'rk-camion',
    viz: rkMiniBars(deliveries, OFFICE_DAYS_SHOWN - 1),
  });
  const kwh = (activity.power || {}).kwh;
  if (kwh != null)
    items.push({
      libelle: 'Électricité du serveur',
      valeur: formatNumber(kwh, OFFICE_KWH_DECIMALS, OFFICE_KWH_DECIMALS) + ' kWh',
      note: 'depuis minuit',
      ico: 'rk-eclair',
      sans_visuel: true,
    });
  const key = JSON.stringify(items.map(({ viz, ...item }) => item)) + deliveries + activity.per_day;
  officeReplace(view.figures, key, () => rkKpiBanner(items, 'tickets'));
}
function officeUpdateDay(view, activity) {
  const hours = (activity.day || {}).hours || {};
  const sum = (values) => values.reduce((total, value) => total + value, 0);
  const ids = Object.keys(hours).sort((a, b) => sum(hours[b]) - sum(hours[a]));
  view.day.hidden = !ids.length;
  if (!ids.length) return;
  const labels = {};
  (activity.feed || []).forEach((item) => {
    labels[item.routine] = item.label;
  });
  (activity.routines || []).forEach((routine) => {
    labels[routine.id] = routine.label;
  });
  const until = new Date().getHours() + 1;
  const series = ids.slice(0, OFFICE_CHART_ROUTINES).map((id, index) => ({
    nom: SYS_SHORT_NAMES[id] || sysFormatRoutineLabel(labels[id] || id),
    couleur: OFFICE_CHART_TINTS[index],
    valeurs: hours[id].slice(0, until),
  }));
  const others = ids.slice(OFFICE_CHART_ROUTINES);
  if (others.length)
    series.push({
      nom: 'Autres',
      couleur: OFFICE_OTHERS_TINT,
      valeurs: hours[ids[0]].slice(0, until).map((_, h) => sum(others.map((id) => hours[id][h]))),
    });
  const categories = series[0].valeurs.map((_, hour) => hour + ' h');
  officeReplace(view.day, JSON.stringify(series), () =>
    rkCardFrame(
      renderBarsBlock({
        type: 'barres',
        titre: 'La journée, heure par heure',
        categories,
        series,
        empile: true,
      }),
      {
        block: { type: 'barres' },
        title: 'La journée, heure par heure',
      }
    )
  );
}
function officeBuildFloor(view) {
  view.floor = el('div', 'of-floor');
  view.threads = svg('svg', { class: 'of-threads', 'aria-hidden': 'true' });
  view.routineList = el('ul', 'rk-liste of-routines');
  view.feedList = el('ul', 'rk-liste of-feed');
  const workshop = el('div', 'of-machines');
  OFFICE_MACHINES.forEach((machine) => {
    view.machines[machine.id] = officeBuildMachine(machine);
    workshop.appendChild(view.machines[machine.id].root);
  });
  const column = (title, list) => {
    const node = el('div', 'of-col');
    node.append(el('h4', null, title), list);
    return node;
  };
  view.floor.append(
    view.threads,
    column('Prochains départs', view.routineList),
    column('Les machines', workshop),
    column('Ce qui vient de sortir', view.feedList)
  );
  const shell = el('div', 'of-shell');
  shell.appendChild(view.floor);
  view.liveBadge = el('div', 'rk-act');
  const card = rkCard({
    title: 'L’usine en direct',
    description: ' ',
    side: view.liveBadge,
    content: shell,
  });
  view.clock = card.querySelector('.rk-cadre-sub');
  return card;
}
function officeBuild(ctx) {
  const view = { machines: {}, routines: new Map(), parcels: new Map(), failures: 0 };
  view.figures = el('div', 'of-figures');
  view.line = officeBuildLine();
  view.day = el('div', 'of-day');
  ctx.office.replaceChildren(view.figures, officeBuildFloor(view), view.line.frame, view.day);
  if (window.ResizeObserver)
    new ResizeObserver(() => {
      officeLayoutThreads(view);
      officeLightThreads(view);
    }).observe(view.floor);
  let ticks = 0;
  const isShown = () =>
    ticketIsVisible() && TICKETS_STATE.view === 'office' && document.contains(view.floor);
  setInterval(() => {
    if (!isShown()) return;
    if (ticks++ % (OFFICE_POLL_MS / OFFICE_TICK_MS) === 0) officeReadLive(view);
    officeTick(view);
  }, OFFICE_TICK_MS);
  return view;
}
function officeReadLive(view) {
  if (view.reading) return;
  view.reading = true;
  fetch('/tickets/live', { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then((live) => {
      view.failures = 0;
      officeUpdateLive(view, live);
    })
    .catch((error) => {
      view.failures++;
      if (view.failures === 1) console.error(error);
    })
    .then(() => {
      view.reading = false;
    });
}
function officeUpdateLive(view, live) {
  view.live = live;
  officeUpdateRoutines(view, live.routines || []);
  officeUpdateServer(view, live);
  officeUpdateMac(view, live);
  officeUpdateCloud(view, live.routines || []);
  view.last = live;
  officeTick(view);
}
function officeTick(view) {
  const lost = view.failures >= OFFICE_LOST_AFTER;
  officeReplace(view.liveBadge, String(lost), () =>
    rkStatusBadge(lost ? 'Lecture interrompue' : 'En direct', lost ? 'ambre' : 'vert')
  );
  const working = OFFICE_MACHINES.filter(({ id }) =>
    view.machines[id].root.classList.contains('actif')
  ).length;
  officeSetText(
    view.clock,
    rkShortDate(new Date(), 'heure') +
      (working ? ' · ' + working + (working > 1 ? ' machines' : ' machine') + ' au travail' : '')
  );
  view.feedList.querySelectorAll('.of-when').forEach((node) => {
    officeSetText(node, rkAgo(Number(node.dataset.t)));
  });
  if (view.layoutDirty) officeLayoutThreads(view);
  officeTickRoutines(view);
}
function officeDraw(ctx, data) {
  if (!ctx.officeView) ctx.officeView = officeBuild(ctx);
  const view = ctx.officeView;
  const activity = data.office_activity || {};
  view.data = data;
  officeUpdateFigures(view, data);
  officeUpdateLine(view, data);
  if (!view.live) officeUpdateRoutines(view, activity.routines || []);
  officeUpdateFeed(view, activity);
  officeUpdateDay(view, activity);
  if (!view.live) officeReadLive(view);
}
