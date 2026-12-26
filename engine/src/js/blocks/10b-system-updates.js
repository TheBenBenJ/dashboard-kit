const SYS_UPDATE_CATEGORY_ICONS = {
  agent: 'sy-puce',
  tool: 'clavier',
  system: 'sy-serveur',
  service: 'sy-serveur',
  repo: 'sy-reseau',
};
const SYS_UPDATE_CATEGORY_LABELS = {
  agent: 'Agent cloud',
  tool: 'Outil de développement',
  system: 'Système Ubuntu',
  service: 'Service serveur',
  repo: 'Dépendance dépôt / CI',
};
const SYS_UPDATE_STATUS_META = {
  ok: { label: 'À jour', tone: null, rank: 4 },
  updated: { label: 'Mis à jour', tone: 'vert', rank: 2 },
  available: { label: 'Dispo', tone: 'ambre', rank: 1 },
  rolled_back: { label: 'Retour arrière', tone: 'rouge', rank: 0 },
  failed: { label: 'Échec', tone: 'rouge', rank: 0 },
  unknown: { label: 'Inconnu', tone: null, rank: 3 },
};
function sysUpdateStatusMeta(status) {
  return SYS_UPDATE_STATUS_META[status] || SYS_UPDATE_STATUS_META.unknown;
}
function sysUpdateSubtitle(item) {
  const parts = [];
  if (item.status === 'updated' && item.previous && item.installed) {
    parts.push(item.previous + ' → ' + item.installed);
  } else if (item.status === 'available' && item.latest) {
    parts.push((item.installed || '?') + ' → ' + item.latest);
  } else if (item.installed) {
    parts.push(item.installed);
  }
  if (item.repo) parts.push(item.repo);
  if (item.ticket_id) parts.push('Ticket #' + item.ticket_id);
  return parts.join(' · ');
}
function sysUpdateSheetRows(item) {
  const meta = sysUpdateStatusMeta(item.status);
  const modeLabel =
    item.mode === 'auto'
      ? 'Automatique (nuit à 3 h 30, rollback si échec)'
      : 'Veille + ticket brouillon';
  const rows = [
    { label: 'État', value: meta.label },
    { label: 'Catégorie', value: SYS_UPDATE_CATEGORY_LABELS[item.category] || item.category },
    { label: 'Mode', value: modeLabel },
  ];
  if (item.installed) rows.push({ label: 'Installée', value: item.installed });
  if (item.latest) rows.push({ label: 'Disponible', value: item.latest });
  if (item.previous) rows.push({ label: 'Précédente', value: item.previous });
  if (item.repo) rows.push({ label: 'Dépôt', value: item.repo });
  if (item.ticket_id) rows.push({ label: 'Ticket', value: 'Ticket #' + item.ticket_id });
  if (item.updated_at) rows.push({ label: 'Mise à jour', value: rkWhen(item.updated_at) });
  if (item.first_seen_outdated) {
    rows.push({ label: 'Détectée', value: rkWhen(item.first_seen_outdated) });
  }
  if (item.detail) rows.push({ label: 'Détail', value: item.detail });
  return rows;
}
function sysUpdateTicketButton(ticketId, close) {
  return rkButton('Voir le ticket ' + ticketId, {
    primary: true,
    onClick: () => {
      close();
      rkNavigateToTabId('tickets');
      ticketOpenLink(String(ticketId));
    },
  });
}
function openSystemUpdateModal(item) {
  rkOpenSheetModal({
    title: item.label,
    subtitle: 'Mises à jour',
    footer: item.ticket_id ? (close) => sysUpdateTicketButton(item.ticket_id, close) : null,
    fill: (panel) => {
      panel.classList.add('sy-fiche');
      rkSheetRows(panel, sysUpdateSheetRows(item));
    },
  });
}
function sysUpdateItemRow({ rows, item }) {
  const meta = sysUpdateStatusMeta(item.status);
  const subtitle = sysUpdateSubtitle(item);
  const signature = JSON.stringify([item.label, subtitle, item.status, item.detail || '']);
  let entry = rows[item.id];
  if (!entry || entry.sig !== signature) {
    entry = rows[item.id] = {
      sig: signature,
      node: rkListRow({
        picture: SYS_UPDATE_CATEGORY_ICONS[item.category] || 'clavier',
        title: item.label,
        subtitle: subtitle || null,
        trailing: item.status === 'ok' ? null : rkStatusBadge(meta.label, meta.tone),
        className: 'rt-li',
        onOpen: () => openSystemUpdateModal(item),
      }),
    };
  }
  return entry.node;
}
function sysUpdatesHeadBadge({ updates, broken, autoAvailable }) {
  if (broken) return rkStatusBadge(broken + (broken > 1 ? ' échecs' : ' échec'), 'rouge');
  if (updates.reboot_required) return rkStatusBadge('Redémarrage requis', 'ambre');
  if (autoAvailable) return rkStatusBadge(autoAvailable + ' en attente', 'ambre');
  return null;
}
function sysUpdatesHeadRow({ updates, service, note }) {
  const summary = updates.summary || {};
  const autoAvailable = (updates.items || []).filter(
    (item) => item.mode === 'auto' && item.status === 'available'
  ).length;
  const broken = (summary.failed || 0) + (summary.rolled_back || 0);
  const trailing = [sysUpdatesHeadBadge({ updates, broken, autoAvailable })];
  if (service && service.manual) {
    const running = service.status === 'running';
    trailing.push(
      rkButton(running ? 'En cours…' : 'Mettre à jour', {
        mini: true,
        primary: true,
        disabled: running,
        onClick: (button) => sysTriggerAction(service, button, note),
      })
    );
  }
  return rkListRow({
    picture: 'sy-tm',
    title: 'Agents et outils',
    subtitle: 'Chaque nuit à 3 h 30' + (updates.at ? ' · relevé ' + rkWhen(updates.at) : ''),
    trailing,
  });
}
function sysSortUpdates(list) {
  return list.slice().sort((first, second) => {
    const rankDiff =
      sysUpdateStatusMeta(first.status).rank - sysUpdateStatusMeta(second.status).rank;
    return rankDiff || first.label.localeCompare(second.label, 'fr');
  });
}
