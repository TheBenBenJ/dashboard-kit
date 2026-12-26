const ROUTINE_SERVER_SUBJECT = 'Serveur';
const ROUTINE_MAC_SUBJECT = 'Mac';
const ROUTINE_SUBJECTS = [
  {
    title: 'Dashboard',
    sky: 'rk-sky-stage',
    tint: 'rk-bleu',
    ids: [
      'dashboard-refresh.service',
      'dashboard-morning.service',
      'dashboard-backup.service',
      'dashboard-server.service',
    ],
  },
  {
    title: 'Mails et agenda',
    sky: 'rk-sky-horizon',
    tint: 'rk-o-ciel-t',
    ids: [
      'mail-sorting.service',
      'outlook-sorting.service',
      'mail-attachments.service',
      'mail-bookings.service',
    ],
  },
  {
    title: 'Fichiers et photos',
    sky: 'rk-sky-table',
    tint: 'rk-o-tele-t',
    ids: [
      'file-sorting.service',
      'vat-check.service',
      rkOwnerJob('photo-albums'),
      'google-drive-mount.service',
      'icloud-mount.service',
      'smbd.service',
    ],
  },
  {
    title: 'Musique',
    sky: 'rk-sky-aurora',
    tint: 'rk-o-son-t',
    ids: ['spotify-sorting.service', 'spotify-polling.service', 'spotify-suggest.service'],
  },
  {
    title: 'Maison et assistants',
    sky: 'rk-sky-trail',
    tint: 'rk-o-lampe-t',
    ids: [
      'siri-assistants',
      'tv-ip-tracker.service',
      rkOwnerJob('home-relay'),
      'homebridge.service',
      'chromecast-bridge.service',
      'google-bridge.service',
      'tv-wake.service',
      'car-bridge.service',
    ],
  },
  {
    title: 'Tickets et agents',
    sky: 'rk-sky-stage',
    tint: 'rk-o-rose-t',
    ids: [
      'ticket-watch.service',
      'refacto-tickets.service',
      'deploy-watch.service',
      'claude-morning.service',
      'workspace-cleanup.service',
      rkOwnerJob('worktree-cleanup'),
      'orca-server.service',
      'local-llm.service',
      'comfyui.service',
    ],
  },
  { title: ROUTINE_SERVER_SUBJECT, sky: 'rk-sky-night', tint: 'rk-o-nuit-t', ids: [] },
  { title: ROUTINE_MAC_SUBJECT, sky: 'rk-sky-horizon', tint: 'rk-o-feu-t', ids: [] },
];
const ROUTINE_CARD_HEAD_ROWS = 2;
const ROUTINE_KIND_PICTOS = {
  scheduled: 'rk-horloge',
  mac: 'mac',
  'on-demand': 'telephone',
  daemon: 'sy-serveur',
  boot: 'prise',
};
const ROUTINE_QUIET_STATES = ['ok', 'unknown', 'on_demand', 'waiting'];
function routineFold(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}
function routineSubject(service) {
  const fallback = service.where === 'mac' ? ROUTINE_MAC_SUBJECT : ROUTINE_SERVER_SUBJECT;
  return (
    ROUTINE_SUBJECTS.find((subject) => subject.ids.includes(service.id)) ||
    ROUTINE_SUBJECTS.find((subject) => subject.title === fallback)
  );
}
function routineMatches(service, query) {
  const text = routineFold(
    [
      sysFormatRoutineLabel(service.label),
      routineSubject(service).title,
      service.where,
      service.description,
    ].join(' ')
  );
  return routineFold(query)
    .split(/\s+/)
    .every((word) => text.includes(word));
}
function routineGroups(services, query) {
  const found = services
    .filter((service) => routineMatches(service, query))
    .sort((first, second) =>
      sysFormatRoutineLabel(first.label).localeCompare(sysFormatRoutineLabel(second.label), 'fr')
    );
  return ROUTINE_SUBJECTS.map((subject) => ({
    subject,
    services: found.filter((service) => routineSubject(service) === subject),
  })).filter((group) => group.services.length);
}
function routineSchedule(schedule) {
  return rkFormatNbsp(
    String(schedule || '')
      .replace(/ \(.*\)/, '')
      .replace(/,? (au réveil|Mac réveillé).*/, '')
  );
}
function routinePicture(service) {
  return SYS_ROUTINE_ICONS[service.id] || ROUTINE_KIND_PICTOS[service.kind] || 'activite';
}
function routineLaunchButton(service, note) {
  const button = rkButton('Lancer', {
    disabled: service.status === 'running',
    onClick: (target) => sysTriggerAction(service, target, note),
  });
  button.addEventListener('click', (event) => event.stopPropagation());
  return button;
}
function routineRow(service, note) {
  const trailing = [];
  if (!ROUTINE_QUIET_STATES.includes(service.status)) {
    const { label, tone } = sysLabelBadge(service);
    trailing.push(rkStatusBadge(label, tone));
  }
  const ai = sysRenderAiBadge(service);
  if (ai) trailing.push(ai);
  if (service.next) trailing.push(el('span', 'rt-next', sysFormatNextRun(service)));
  if (service.manual) trailing.push(routineLaunchButton(service, note));
  return rkListRow({
    picture: routinePicture(service),
    title: rkFormatNbsp(sysFormatRoutineLabel(service.label)),
    subtitle: routineSchedule(service.schedule),
    trailing,
    className: 'rt-li',
    onOpen: () => {
      const { services } = SYS_STATE.data;
      openSystemModal(
        services.find((candidate) => candidate.id === service.id) || service,
        SYS_STATE.data
      );
    },
  });
}
function routineSplit(groups) {
  const heights = groups.map((group) => group.services.length + ROUTINE_CARD_HEAD_ROWS);
  const total = heights.reduce((sum, height) => sum + height, 0);
  let best = { count: groups.length, tallest: total };
  let left = 0;
  heights.forEach((height, index) => {
    left += height;
    const tallest = Math.max(left, total - left);
    if (tallest < best.tallest) best = { count: index + 1, tallest };
  });
  return best.count;
}
function routineColumns(groups, options) {
  const {
    row,
    empty,
    card = rkCard,
    split = routineSplit(groups),
    limit = Infinity,
    makeList,
  } = options;
  if (!groups.length) return [rkEmptyState(empty)];
  return [groups.slice(0, split), groups.slice(split)].map((part) => {
    const column = el('div', 'rt-col');
    part.forEach((group) => {
      const list = rkShortList({
        items: group.services,
        build: row,
        limit,
        title: group.subject.title,
        makeList: () => {
          const rows = makeList ? makeList(group) : el('ul', 'rk-liste');
          if (group.subject.tint)
            rows.style.setProperty('--rk-sujet', 'var(--' + group.subject.tint + ')');
          return rows;
        },
      });
      if (group.lead) list.prepend(group.lead);
      column.appendChild(card({ ...group.subject, count: group.count, content: list }));
    });
    return column;
  });
}
function routineDrawCards(view, data) {
  const services = (data.services || []).filter((service) => !sysIsService(service));
  const groups = routineGroups(services, view.search.value);
  const signature = JSON.stringify(
    groups.map((group) =>
      group.services.map((service) => [
        service.id,
        service.label,
        service.schedule,
        service.status,
        service.next && sysFormatNextRun(service),
        service.manual,
        service.ai,
      ])
    )
  );
  if (view.drawn === signature) return;
  view.drawn = signature;
  const row = (service) => routineRow(service, view.note);
  view.cards.replaceChildren(...routineColumns(groups, { row, empty: 'Aucune routine à ce nom.' }));
}
function routineDrawAgent(view, agent) {
  const signature = JSON.stringify(agent || null);
  if (view.agentDrawn === signature) return;
  view.agentDrawn = signature;
  view.agent.replaceChildren(
    ...(agent
      ? [
          rkCard({
            title: 'Agent cloud',
            sky: 'rk-sky-stage',
            content: sysCloudAgentSwitch(agent),
          }),
        ]
      : [])
  );
}
function renderRoutinesScreen() {
  const view = {
    search: rkSearchField({
      label: 'Chercher une routine',
      onInput: () => {
        if (SYS_STATE.data) routineDrawCards(view, SYS_STATE.data);
      },
    }),
    note: el('p', 'note sy-retour'),
    cards: el('div', 'rt-cards'),
    agent: el('div', 'rt-agent'),
    drawn: '',
    agentDrawn: '',
  };
  const root = sysCreateBlock(
    'rt',
    (block, data) => {
      if (!block.firstChild) block.append(view.agent, view.search, view.note, view.cards);
      routineDrawCards(view, data);
      routineDrawAgent(view, data.agent_cloud);
    },
    {
      key: 'routines',
      guess: [
        { cards: [[3]] },
        {
          cards: [
            [3, 4, 3, 3, 3],
            [6, 8, 5],
          ],
        },
      ],
    }
  );
  root.classList.remove('carte');
  return root;
}
