const SYSTEM_DEFAULT_SUBJECT = 'Réseau et machine';
const SYSTEM_SERVICE_SUBJECTS = [
  {
    title: 'Maison et télé',
    tint: 'rk-o-lampe-t',
    picture: 'maison',
    ids: [
      'homebridge.service',
      'chromecast-bridge.service',
      'google-bridge.service',
      'car-bridge.service',
      'tv-wake.service',
    ],
  },
  {
    title: 'Fichiers et sauvegardes',
    tint: 'rk-o-tele-t',
    picture: 'papiers',
    ids: ['google-drive-mount.service', 'icloud-mount.service', 'smbd.service'],
  },
  {
    title: 'Dashboard et agents',
    tint: 'rk-bleu',
    picture: 'sparkles',
    ids: [
      'dashboard-server.service',
      'orca-server.service',
      'local-llm.service',
      'comfyui.service',
    ],
  },
  { title: SYSTEM_DEFAULT_SUBJECT, picture: 'sy-puce', tint: 'rk-o-nuit-t', ids: [] },
];
const SYSTEM_LATEST_REPOS = 3;
const SYSTEM_NAMED_UPDATES = 4;
const SYSTEM_SETTLED_UPDATES = ['ok', 'updated'];
const SYSTEM_VPN_PICTOS = { carte: 'rk-carte', cle: 'sy-cle', cible: 'rk-cible' };
function systemCount(count, one, many) {
  return count + ' ' + (count > 1 ? many : one);
}
function systemServiceGroups(services) {
  const known = SYSTEM_SERVICE_SUBJECTS.flatMap((subject) => subject.ids);
  const sorted = services
    .filter(sysIsService)
    .sort(
      (first, second) =>
        sysServiceRank(first) - sysServiceRank(second) ||
        first.label.localeCompare(second.label, 'fr')
    );
  return SYSTEM_SERVICE_SUBJECTS.map((subject) => ({
    subject,
    services: sorted.filter((service) =>
      known.includes(service.id)
        ? subject.ids.includes(service.id)
        : subject.title === SYSTEM_DEFAULT_SUBJECT
    ),
  })).filter((group) => group.services.length);
}
function systemServicesBadge(services) {
  const count = (group) => services.filter((service) => sysRenderGroup(service) === group).length;
  if (count('echec')) return { label: count('echec') + ' en échec', tone: 'rouge' };
  if (count('verifier')) return { label: count('verifier') + ' à vérifier', tone: 'ambre' };
  const total = services.length;
  if (count('arret')) return { label: total - count('arret') + ' sur ' + total, tone: null };
  return { label: total + ' en marche', tone: null };
}
function systemVpnColumn(vpn) {
  const list = el('ul', 'rk-liste');
  (vpn.missing || []).forEach((missing) => {
    list.appendChild(
      rkListRow({
        picture: SYSTEM_VPN_PICTOS[missing.icon] || 'rk-info',
        title: missing.label,
        subtitle: missing.detail,
        className: 'rt-li',
      })
    );
  });
  const summary = rkStatusBadge(vpn.summary || 'Pas encore en place');
  const column = rkColumn('VPN de la maison', list, summary);
  column.classList.add('sy-vpn');
  return column;
}
function systemOpenServices(title, data) {
  const group = systemServiceGroups(data.services || []).find(
    (candidate) => candidate.subject.title === title
  );
  if (!group) return;
  const now = data.now || Math.floor(Date.now() / SYS_UI_MS_PER_SECOND);
  const rows = {};
  rkOpenSheetModal({
    title,
    subtitle: 'Services',
    fill: (panel) => {
      const list = el('ul', 'rk-liste');
      group.services.forEach((service) =>
        list.appendChild(sysServiceRow({ rows, service, data, now }))
      );
      panel.appendChild(list);
      if (data.vpn && title === SYSTEM_DEFAULT_SUBJECT)
        panel.appendChild(systemVpnColumn(data.vpn));
    },
  });
}
function systemServiceRows(data) {
  return systemServiceGroups(data.services || []).map(({ subject, services }) => {
    const { label, tone } = systemServicesBadge(services);
    return rkListRow({
      picture: subject.picture,
      subject: subject.title,
      tint: subject.tint,
      title: subject.title,
      subtitle: services
        .map((service) => service.label)
        .sort((first, second) => first.localeCompare(second, 'fr'))
        .join(', '),
      trailing: rkStatusBadge(label, tone),
      className: 'rt-li',
      onOpen: () => systemOpenServices(subject.title, SYS_STATE.data || data),
    });
  });
}
function systemUpdateGroups(items) {
  const settled = items.filter((item) => SYSTEM_SETTLED_UPDATES.includes(item.status));
  const pending = items.filter((item) => !settled.includes(item));
  const inTicket = pending.filter((item) => item.ticket_id && item.status === 'available');
  const ids = [...new Set(inTicket.map((item) => item.ticket_id))];
  return {
    alone: sysSortUpdates(pending.filter((item) => !inTicket.includes(item))),
    settled: sysSortUpdates(settled),
    tickets: ids
      .sort((first, second) => second - first)
      .map((id) => ({ id, items: inTicket.filter((item) => item.ticket_id === id) })),
  };
}
function systemUpdateName(item) {
  return item.label.replace(/^GitHub Action /, '');
}
function systemTicketItemRow(item) {
  return rkListRow({
    picture: SYS_UPDATE_CATEGORY_ICONS[item.category] || 'clavier',
    title: systemUpdateName(item),
    subtitle: (item.installed || '?') + ' → ' + (item.latest || '?'),
    className: 'rt-li',
    onOpen: () => openSystemUpdateModal(item),
  });
}
function systemOpenUpdates({ title, items, ticketId }) {
  const row = ticketId ? systemTicketItemRow : (item) => sysUpdateItemRow({ rows: {}, item });
  rkOpenSheetModal({
    title,
    subtitle: ticketId ? 'Ticket ' + ticketId : 'Mises à jour',
    footer: ticketId ? (close) => sysUpdateTicketButton(ticketId, close) : null,
    fill: (panel) => {
      const list = el('ul', 'rk-liste');
      list.append(...items.map(row));
      panel.appendChild(list);
    },
  });
}
function systemTicketRow({ id, items }) {
  const repos = [...new Set(items.map((item) => item.repo).filter(Boolean))];
  const title = repos.join(', ') || 'Dépendances';
  return rkListRow({
    picture: SYS_REPO_INFO[repos[0]] || 'clavier',
    title,
    subtitle: items.map(systemUpdateName).join(', '),
    trailing: rkStatusBadge('Ticket ' + id),
    className: 'rt-li',
    onOpen: () => systemOpenUpdates({ title, items, ticketId: id }),
  });
}
function systemUpdateRows(data, note) {
  const updates = data.updates || { available: false };
  const service = (data.services || []).find((entry) => entry.id === 'server-updates.service');
  if (!updates.available && !service) return [];
  const { alone, settled, tickets } = systemUpdateGroups(updates.items || []);
  const rows = [
    sysUpdatesHeadRow({ updates, service, note }),
    ...alone.map((item) => sysUpdateItemRow({ rows: {}, item })),
    ...tickets.map(systemTicketRow),
  ];
  if (settled.length) {
    const names = settled.slice(0, SYSTEM_NAMED_UPDATES).map(systemUpdateName).join(', ');
    rows.push(
      rkListRow({
        picture: 'clavier',
        title: settled.length + ' à jour',
        subtitle: names + (settled.length > SYSTEM_NAMED_UPDATES ? '…' : ''),
        className: 'rt-li',
        onOpen: () => systemOpenUpdates({ title: 'À jour', items: settled }),
      })
    );
  }
  return rows;
}
function systemDeployGroups(repos) {
  const sorted = repos.slice().sort((first, second) => (second.time || 0) - (first.time || 0));
  const isShown = (repo, index) =>
    index < SYSTEM_LATEST_REPOS || repo.result === 'failed' || (repo.manual || []).length > 0;
  return {
    shown: sorted.filter(isShown),
    others: sorted.filter((repo, index) => !isShown(repo, index)),
  };
}
function systemDeployRows(data) {
  const deploy = data.deploy || {};
  const repos = deploy.repos || [];
  if (!repos.length && deploy.auto == null) return [];
  const today = ((data.summary || {}).deploys || {}).repos || {};
  const { shown, others } = systemDeployGroups(repos);
  const row = (repo) =>
    sysDeployRepoRow({ rows: {}, repo, todayCount: today[repo.repo] || 0, data });
  const rows = [sysDeployAutoRow(deploy), ...shown.map(row)];
  if (others.length)
    rows.push(
      rkListRow({
        picture: 'sy-serveur',
        title: systemCount(others.length, 'autre dépôt', 'autres dépôts'),
        subtitle: others[0].time ? 'Dernier déploiement ' + rkWhen(others[0].time) : '',
        className: 'rt-li',
        onOpen: () =>
          rkOpenSheetModal({
            title: 'Autres dépôts',
            subtitle: 'Mise en production',
            fill: (panel) => {
              const list = el('ul', 'rk-liste');
              list.append(...others.map(row));
              panel.appendChild(list);
            },
          }),
      })
    );
  return rows;
}
function systemCard(subject, rows, foot) {
  const content = el('div');
  const list = el('ul', 'rk-liste');
  content.appendChild(list);
  if (foot) content.appendChild(foot);
  return { frame: rkCard({ ...subject, content }), list, rows, drawn: null };
}
function systemDrawCard(card, data) {
  const rows = card.rows(data);
  const drawn = rows.map((row) => row.outerHTML).join('');
  if (card.drawn === drawn) return;
  card.drawn = drawn;
  card.frame.hidden = !rows.length;
  card.list.replaceChildren(...rows);
}
function renderSystemOverviewBlock() {
  const note = el('p', 'note sy-retour');
  const links = el('div');
  const cards = [
    systemCard({ title: 'Ressources', sky: 'rk-sky-horizon' }, sysMonitoringRows, links),
    systemCard({ title: 'Services', sky: 'rk-sky-night' }, systemServiceRows),
    systemCard(
      { title: 'À mettre à jour', sky: 'rk-sky-aurora', tint: 'rk-o-son-t' },
      (data) => systemUpdateRows(data, note),
      note
    ),
    systemCard(
      { title: 'Mise en production', sky: 'rk-sky-stage', tint: 'rk-o-nuit-t' },
      systemDeployRows
    ),
  ];
  cards[0].frame.classList.add('sy-sup');
  const [resources, services, updates, deploys] = cards.map((card) => card.frame);
  const root = sysCreateBlock(
    'rt',
    (screen, data) => {
      if (!screen.contains(resources)) {
        const columns = [el('div', 'rt-col'), el('div', 'rt-col')];
        columns[0].append(resources, services);
        columns[1].append(updates, deploys);
        const grid = el('div', 'rt-cards');
        grid.append(...columns);
        screen.replaceChildren(grid);
        links.replaceChildren();
        sysMonitoringLinks(links, data.links || []);
      }
      cards.forEach((card) => systemDrawCard(card, data));
    },
    {
      key: 'systeme',
      guess: [
        {
          cards: [
            [7, 4],
            [11, 5],
          ],
        },
      ],
      explains: true,
    }
  );
  root.classList.remove('carte');
  return root;
}
