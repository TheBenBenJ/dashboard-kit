const SYS_LAUNCH_SETTLE_MS = 6000;
const SYS_POLL_MS = 2000;
const SYS_SLOW_POLL_EVERY = 5;
const SEARCH_DEBOUNCE_MS = 300;
const SYS_RELOAD_STALE_MS = 30000;
const SYS_CPU_TEMP_AMBER_C = 85;
const SYS_CPU_TEMP_RED_C = 95;
const SYS_CPU_LOAD_AMBER = 90;
const SYS_CPU_LOAD_RED = 101;
const SYS_POWER_STALE_S = 300;
const SYS_UI_MS_PER_SECOND = 1000;
const SYS_VISIBLE_SCREEN_SELECTOR =
  '#scene .diapo.active:is(' +
  ['systeme', 'routines', 'workflows', 'activite']
    .map((screen) => '[data-rub="' + screen + '"]')
    .join(',') +
  ')';
const SYS_WH_PER_KWH = 1000;
const SYS_WATTS_ONE_DECIMAL_BELOW = 10;
const SYS_PERCENT_FACTOR = 100;
const SYS_MEMORY_AMBER_PERCENT = 90;
const SYS_MEMORY_RED_PERCENT = 97;
const SYS_DISK_AMBER_PERCENT = 80;
const SYS_DISK_RED_PERCENT = 90;
const SYS_GPU_TEMP_AMBER_C = 83;
const SYS_GPU_TEMP_RED_C = 90;
const SYS_DEPLOY_DAILY_MIN_DAYS = 3;
const SYS_POWER_DAILY_MIN_DAYS = 3;
const SYS_POWER_BAR_DAYS = 14;
const SYS_POWER_SHEET_DAYS = 31;
const SYS_ACTIONS_MAX_ROUTINES = 4;
const SYS_ACTIONS_SHOWN_ROUTINES = 3;
const SYS_SERVICE_DEFAULT_RANK = 3;
const SYS_SERVICE_GROUP_RANK = { echec: 0, verifier: 1, cours: 2, arret: 4 };
const SYS_PICTO_PATHS = {
  serveur:
    '<rect width="20" height="8" x="2" y="2" rx="2"/>' +
    '<rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
  puce:
    '<rect width="16" height="16" x="4" y="4" rx="2"/>' +
    '<rect width="6" height="6" x="9" y="9" rx="1"/>' +
    '<path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
  memoire:
    '<path d="M6 19v-3M10 19v-3M14 19v-3M18 19v-3M8 11V9M16 11V9M12 11V9M2 15h20"/>' +
    '<path d="M2 7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v1.1a2 2 0 0 0 0 3.84V17a2 2 0 0 1-2' +
    ' 2H4a2 2 0 0 1-2-2v-5.06a2 2 0 0 0 0-3.84Z"/>',
  disque:
    '<path d="M22 12H2"/>' +
    '<path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0' +
    ' 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><path d="M6 16h.01M10 16h.01"/>',
  tm:
    '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>' +
    '<path d="M12 7v5l4 2"/>',
  gpu:
    '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M11 9h4a2 2 0 0 0 2-2V3"/>' +
    '<circle cx="9" cy="9" r="2"/><path d="M7 21v-4a2 2 0 0 1 2-2h4"/>' +
    '<circle cx="15" cy="15" r="2"/>',
  cle:
    '<path d="M2.59 17.41A2 2 0 0 0 2 18.83V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1' +
    ' 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.17a2 2 0 0 0 1.42-.59l.81-.81a6.5 6.5 0 1' +
    ' 0-4-4z"/><circle cx="16.5" cy="7.5" r=".5"/>',
  reseau:
    '<circle cx="12" cy="12" r="10"/>' +
    '<path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20M2 12h20"/>',
};
Object.keys(SYS_PICTO_PATHS).forEach((name) => {
  ICONS['sy-' + name] = SYS_PICTO_PATHS[name];
});
ICONS.systeme = SYS_PICTO_PATHS.serveur;
const SYS_ROUTINE_ICONS = {
  ...RK_OWNER.serveur.icones,
  'dashboard-refresh.service': 'refresh',
  'dashboard-server.service': 'accueil',
  'dashboard-backup.service': 'cloud',
  'dashboard-morning.service': 'ballon',
  'claude-morning.service': 'sun',
  'car-bridge.service': 'voiture',
  'mail-sorting.service': 'mail',
  'outlook-sorting.service': 'a-traiter',
  'file-sorting.service': 'papiers',
  'vat-check.service': 'rk-calcul',
  'orca-server.service': 'clavier',
  'siri-assistants': 'telephone',
  'comfyui.service': 'image',
  'homebridge.service': 'maison',
  'chromecast-bridge.service': 'rk-cast',
  'tv-wake.service': 'tv',
  'tv-ip-tracker.service': 'rk-epingle',
  'google-bridge.service': 'rk-tel',
  'google-drive-mount.service': 'fichier',
  'icloud-mount.service': 'cloud',
  'local-llm.service': 'sparkles',
  'server-monitor.service': 'activite',
  'deploy-watch.service': 'rk-camion',
  'boot-notice.service': 'rk-lever',
  'heartbeat.service': 'rk-coeur',
  'vps-backup.service': 'rk-colis',
  'beszel-hub.service': 'rk-jauge',
  'beszel-agent.service': 'sy-puce',
  'power-meter.service': 'rk-eclair',
  'smbd.service': 'sy-tm',
  'tailscaled.service': 'sy-reseau',
  'ufw.service': 'rk-bouclier',
  'gpu-led-off.service': 'sy-gpu',
  [rkOwnerJob('mac-relay')]: 'mac',
  [rkOwnerJob('home-relay')]: 'telecommande',
  'spotify-sorting.service': 'musique',
  'spotify-polling.service': 'rk-chrono',
  'spotify-suggest.service': 'rk-etoile',
  [rkOwnerJob('photo-albums')]: 'image',
  [rkOwnerJob('unlock-watch')]: 'vt-cadenas',
  [rkOwnerJob('sauvegarde-config')]: 'rk-colis',
  [rkOwnerJob('controle-pare-feu')]: 'rk-bouclier',
  [rkOwnerJob('rotation-journaux')]: 'rk-ciseaux',
  'game-mode': 'manette',
  'game-mode-return.service': 'refresh',
  'windows-maintenance.service': 'sy-disque',
};
const SYS_STATES = {
  ok: { label: 'Réussi', tone: 'vert' },
  running: { label: 'En cours', tone: 'bleu' },
  failed: { label: 'Échec', tone: 'rouge' },
  waiting: { label: 'En attente' },
  suspended: { label: 'Suspendue' },
  active: { label: 'En marche', tone: 'vert' },
  starting: { label: 'Redémarre', tone: 'ambre' },
  stopped: { label: 'Arrêté', tone: 'rouge' },
  disabled: { label: 'Désactivé' },
  done: { label: 'Fait', tone: 'vert' },
  missing: { label: 'Absent', tone: 'ambre' },
  asleep: { label: 'Mac en veille' },
  on_demand: { label: 'À la demande' },
  unknown: { label: 'Inconnu' },
};
function sysAgentKind(engine) {
  return engine === 'local' ? 'local' : 'cloud';
}
function sysFormatModel(entry) {
  return sysAgentKind(entry.engine) === 'local' ? 'Agent local' : 'Agent cloud';
}
function sysRenderEngines(service) {
  const byEngine = {};
  (service.ai || []).forEach((model) => {
    const kind = sysAgentKind(model.engine);
    (byEngine[kind] = byEngine[kind] || []).push(sysFormatModel(model));
  });
  return byEngine;
}
function sysAiBrand(engine, title) {
  const mark = el('i', 'sy-ia-loc');
  mark.appendChild(createIcon(sysAgentKind(engine) === 'local' ? 'sparkles' : 'cloud'));
  mark.title = title;
  mark.setAttribute('aria-label', title);
  return mark;
}
function sysRenderAiBadge(service) {
  const byEngine = sysRenderEngines(service);
  const box = el('span', 'sy-ia');
  ['cloud', 'local'].forEach((engine) => {
    if (byEngine[engine])
      box.appendChild(
        sysAiBrand(
          engine,
          byEngine[engine]
            .filter((label, index, labels) => labels.indexOf(label) === index)
            .join(', ')
        )
      );
  });
  return box.firstChild ? box : null;
}
const SYS_LOCATIONS = {
  server: 'sy-serveur',
  mac: 'mac',
  phone: 'telephone',
  web: 'sy-reseau',
};
const SYS_LOCATION_LOGOS = {
  google: 'google.com',
  apple: 'apple.com',
  github: 'github.com',
};
const SYS_STATE = {
  data: null,
  request: null,
  subscribers: [],
  timer: null,
  tick: 0,
  fastPollUntil: 0,
  lastLaunchAt: 0,
  wasVisible: false,
};
function sysLoadState() {
  if (SYS_STATE.request) return SYS_STATE.request;
  SYS_STATE.request = fetch('/system', { cache: 'no-store' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then((data) => {
      SYS_STATE.data = data;
      if (
        SYS_STATE.fastPollUntil &&
        Date.now() - SYS_STATE.lastLaunchAt > SYS_LAUNCH_SETTLE_MS &&
        !(data.services || []).some((service) => service.status === 'running')
      )
        SYS_STATE.fastPollUntil = 0;
      SYS_STATE.subscribers = SYS_STATE.subscribers.filter((subscriber) =>
        document.contains(subscriber.node)
      );
      SYS_STATE.subscribers.forEach((subscriber) => {
        try {
          subscriber.redraw(data);
        } catch (error) {
          console.error(error);
        }
      });
    })
    .catch(() => {})
    .then(() => {
      SYS_STATE.request = null;
    });
  return SYS_STATE.request;
}
function sysIsVisible() {
  return !document.hidden && !!document.querySelector(SYS_VISIBLE_SCREEN_SELECTOR);
}
function sysSubscribe(node, redraw) {
  SYS_STATE.subscribers.push({ node: node, redraw: redraw });
  if (SYS_STATE.data) redraw(SYS_STATE.data);
  else sysLoadState();
  if (!SYS_STATE.timer)
    SYS_STATE.timer = setInterval(() => {
      if (!SYS_STATE.subscribers.some((subscriber) => document.contains(subscriber.node))) {
        clearInterval(SYS_STATE.timer);
        SYS_STATE.timer = null;
        return;
      }
      const visible = sysIsVisible();
      if (
        visible &&
        (!SYS_STATE.wasVisible ||
          Date.now() < SYS_STATE.fastPollUntil ||
          ++SYS_STATE.tick % SYS_SLOW_POLL_EVERY === 0)
      )
        sysLoadState();
      SYS_STATE.wasVisible = visible;
    }, SYS_POLL_MS);
}
const SYS_ACTIVITY_ICONS = {
  rangé: 'papiers',
  renommé: 'fichier',
  doublon: 'rk-colis',
  gardé: 'rk-epingle',
  'à trier': 'a-traiter',
  libellé: 'mail',
  'sorti des spams': 'a-traiter',
  archivé: 'rk-colis',
  exporté: 'cloud',
  'remis en boîte': 'a-traiter',
  'spam supprimé': 'rk-bouclier',
  'à vérifier': 'rk-alerte',
  'récupéré dans Gmail': 'mail',
  déployé: 'rk-camion',
  'échec du déploiement': 'rk-alerte',
  échec: 'rk-alerte',
  contrôlé: 'rk-calcul',
  déposé: 'cloud',
  actualisé: 'refresh',
  'passage terminé': 'checks',
  'règle apprise': 'sparkles',
  corrigé: 'checks',
  'filtres publiés': 'mail',
  'rangé par le Mac': 'mac',
  'déposé par le Mac': 'mac',
  'sans réponse': 'rk-horloge',
  annulé: 'rk-croix',
  rétabli: 'rk-coeur',
  alerte: 'rk-alerte',
  'alerte levée': 'checks',
};
function sysActivityFailed(action) {
  return /échec/.test(action || '');
}
function sysActivityState(action) {
  const text = String(action || '');
  if (sysActivityFailed(text)) return { label: 'Échec', tone: 'rouge' };
  if (text === 'alerte' || text === 'question')
    return { label: text === 'alerte' ? 'Alerte' : 'Question', tone: 'ambre' };
  if (text === 'rétabli') return { label: 'Rétabli', tone: 'vert' };
  if (text === 'alerte levée') return { label: 'Levée', tone: 'vert' };
  return null;
}
function openSystemActivityModal(journalEvent, name) {
  rkOpenSheetModal({
    title: journalEvent.action + ' · ' + journalEvent.object,
    subtitle: name || journalEvent.routine,
    fill: (sheetPanel) => {
      sheetPanel.classList.add('sy-fiche');
      rkSheetRows(sheetPanel, [
        { label: 'Quand', value: rkDayWhen(journalEvent.t) },
        { label: 'Routine', value: name || journalEvent.routine },
        { label: 'Action', value: journalEvent.action },
        { label: 'Objet', value: journalEvent.object },
        { label: 'De', value: journalEvent.from || '' },
        { label: 'Vers', value: journalEvent.to || '' },
        { label: 'Détail', value: journalEvent.detail || '' },
        {
          label: 'Décidé par',
          value: journalEvent.engine
            ? sysFormatModel({ engine: journalEvent.engine, model: journalEvent.model || '' })
            : '',
        },
        {
          label: 'Confiance',
          value:
            journalEvent.confidence != null
              ? Math.round(journalEvent.confidence * 100) + '\u00a0%'
              : '',
        },
        {
          label: 'Passage',
          value: journalEvent.run
            ? rkDayWhen(Math.floor(new Date(journalEvent.run).getTime() / 1000))
            : '',
        },
      ]);
    },
  });
}
function sysSheetStateText(service) {
  const { label } = sysLabelBadge(service);
  const failure =
    service.status === 'failed' && service.result && service.result !== 'success'
      ? ' (' + service.result + (service.exit_status ? ', code ' + service.exit_status : '') + ')'
      : '';
  return label + failure + (service.error ? ' : ' + service.error : '');
}
function sysSheetLastRunText(service) {
  if (service.kind === 'daemon' || !service.last_start) {
    if (service.last_trigger) return 'déclenché ' + rkDayWhen(service.last_trigger);
    if (service.at_boot) return 'au démarrage, ' + rkDayWhen(service.at_boot);
    return '';
  }
  return (
    rkDayWhen(service.last_start) +
    (service.duration != null ? ', en ' + rkDuration(service.duration, { precise: true }) : '')
  );
}
function sysSheetRows(service, data) {
  const where =
    ((data.where || {})[service.where] || service.where) +
    (service.account ? ' · compte ' + service.account : '');
  const alert = service.alert
    ? ((data.alerts || {}).items || []).filter((candidate) => candidate.id === service.alert)[0]
    : null;
  const onDemand = service.kind === 'on-demand';
  return [
    { label: 'État', value: sysSheetStateText(service) },
    { label: 'Alerte', value: alert ? alert.text : '' },
    { label: 'Planning', value: service.schedule },
    { label: 'IA', value: sysAiSummaryRows(service) },
    { label: 'Déployé', value: sysRenderDeployments(service, data) },
    {
      label: onDemand ? 'Dernière utilisation' : 'Dernier passage',
      value: sysSheetLastRunText(service),
    },
    { label: 'Prochain passage', value: service.next ? rkDayWhen(service.next) : '' },
    {
      label: 'En marche depuis',
      value: service.kind === 'daemon' && service.since ? rkDayWhen(service.since) : '',
    },
    { label: 'Mémoire', value: service.memory ? sysFormatMb(service.memory) : '' },
    { label: 'Redémarrages', value: service.restarts ? String(service.restarts) : '' },
    { label: 'Où', value: where },
    {
      label: onDemand ? 'Commande' : 'Unité',
      value: onDemand
        ? 'ask-haiku, ask-local (sans unité systemd)'
        : service.id + (service.timer ? ' · ' + service.timer : ''),
    },
    { label: 'Lit', value: (service.reads || []).join(' · ') },
    { label: 'Écrit', value: (service.writes || []).join(' · ') },
    { label: 'Journal', value: service.logs },
    { label: 'Installé par', value: service.installer },
    { label: 'Retour arrière', value: service.rollback },
  ];
}
function sysSheetFooter(service, data, statusNote) {
  const actions = document.createDocumentFragment();
  if ((service.flow || []).length && (data.components || []).length)
    actions.appendChild(
      rkButton('Voir le workflow', {
        onClick: () => {
          sysViewWorkflow(service.id);
        },
      })
    );
  if (service.manual)
    actions.appendChild(
      rkButton('Lancer maintenant', {
        primary: true,
        onClick: (button) => {
          sysTriggerAction(service, button, statusNote);
        },
      })
    );
  return actions.childNodes.length ? actions : null;
}
function sysFormatRoutineLabel(text) {
  if (!text) return '';
  return text
    .replace(/\bRoutine Claude\b/g, 'Routine agent cloud')
    .replace(/\bSession Claude\b/g, 'Session agent cloud')
    .replace(/\bClaude\b/g, 'agent cloud');
}
function openSystemModal(service, data) {
  const statusNote = el('p', 'note');
  rkOpenSheetModal({
    title: sysFormatRoutineLabel(service.label),
    subtitle: sysLayerLabel(data, service),
    footer: sysSheetFooter(service, data, statusNote),
    fill: (panel) => {
      panel.classList.add('sy-fiche');
      if (service.description)
        panel.appendChild(el('p', null, sysFormatRoutineLabel(service.description)));
      const diagram = openDiagramModal(service, data);
      if (diagram) panel.appendChild(diagram);
      if ((service.flow || []).length && (data.components || []).length)
        panel.parentNode.classList.add('sy-large');
      rkSheetRows(panel, sysSheetRows(service, data));
      if (service.manual) panel.appendChild(statusNote);
      else if (service.manual_note) panel.appendChild(el('p', 'note', service.manual_note));
    },
  });
}
const SYS_COLORS = {
  'mail-attachments.service': 'rk-o-son-t',
  'file-sorting.service': 'rk-o-tele-t',
  'outlook-sorting.service': 'rk-o-ciel-t',
  'mail-sorting.service': 'rk-o-lampe-t',
  'ticket-watch.service': 'rk-o-rose-t',
  tickets: 'rk-o-rose-t',
  'server-updates.service': 'rk-o-vert-t',
  'dashboard-refresh.service': 'rk-bleu',
  'deploy-watch.service': 'rk-o-nuit-t',
  'vat-check.service': 'rk-o-feu-t',
};
const SYS_FREE_COLORS = ['rk-su-souffle', 'rk-t3'];
const SYS_RESULTS = {
  cpu: 'rk-o-ciel-t',
  memoire: 'rk-o-nuit-t',
  disque: 'rk-o-son-t',
  tm: 'rk-o-tele-t',
  gpu: 'rk-o-rose-t',
};
const SYS_SHORT_NAMES = {
  'mail-attachments.service': 'Pièces jointes',
  'file-sorting.service': 'Fichiers',
  'outlook-sorting.service': 'Outlook',
  'mail-sorting.service': 'Mails',
  'dashboard-refresh.service': 'Dashboard',
  'deploy-watch.service': 'Déploiements',
  'vat-check.service': 'TVA',
};
function sysMetricColor(id, data) {
  if (SYS_COLORS[id]) return SYS_COLORS[id];
  const others = (data.services || [])
    .filter((service) => service.activity && !SYS_COLORS[service.id])
    .map((service) => service.id);
  const index = others.indexOf(id);
  return SYS_FREE_COLORS[(index < 0 ? 0 : index) % SYS_FREE_COLORS.length];
}
const SYS_GROUPS = [
  { id: 'ordre', label: 'En ordre', color: 'rk-vert' },
  { id: 'cours', label: 'En cours', color: 'rk-bleu' },
  { id: 'verifier', label: 'À vérifier', color: 'rk-ambre-p' },
  { id: 'echec', label: 'En échec', color: 'rk-rouge' },
  { id: 'arret', label: 'À l’arrêt', color: 'rk-t4' },
];
function sysRenderGroup(service) {
  return /^(failed|stopped)$/.test(service.status)
    ? 'echec'
    : /^(starting|missing)$/.test(service.status)
      ? 'verifier'
      : service.status === 'running'
        ? 'cours'
        : /^(disabled|suspended|asleep|unknown)$/.test(service.status)
          ? 'arret'
          : 'ordre';
}
function sysFormatShare(segments, unit) {
  const present = segments.filter((segment) => segment.valeur > 0);
  const share = rkMiniShare(present);
  if (share)
    [].forEach.call(share.querySelectorAll('.rk-part-l b'), (figure, index) => {
      figure.textContent = formatNumber(present[index].valeur) + (unit ? '\u00a0' + unit : '');
    });
  return share;
}
function sysRenderBars(values, title) {
  const known = (values || []).slice();
  while (known.length && known[0] == null) known.shift();
  const bars = rkMiniBars(known, { count: known.length });
  if (bars) bars.title = title;
  return bars;
}
const RK_ADMIN = ['systeme', 'routines', 'workflows', 'activite', 'tickets', 'notifications'];
const RK_MOVED_TABS = { supervision: 'systeme' };
ICONS.tickets =
  '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2' +
  ' 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 11v2M13 17v2"/>';
ICONS.routines =
  '<path d="M21 7.5V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h3.5"/>' +
  '<path d="M16 2v4M8 2v4M3 10h5"/><path d="M17.5 17.5 16 16.3V14"/>' +
  '<circle cx="16" cy="16" r="6"/>';
ICONS.workflows =
  '<rect width="8" height="8" x="3" y="3" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/>' +
  '<rect width="8" height="8" x="13" y="13" rx="2"/>';
ICONS['tk-admin'] =
  '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94' +
  ' 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>';
ICONS['tk-retour'] = '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>';
function rkIsAdminTab(id) {
  return RK_ADMIN.indexOf(id) >= 0;
}
function rkNavigateToTabId(id) {
  const brief = briefs[dayIndex];
  const index = brief ? brief.themes.findIndex((theme) => theme.id === id) : -1;
  if (index < 0) return false;
  goToTheme(index);
  rkShowScreenTop();
  return true;
}
function rkSetAdminMode(on) {
  if (on) {
    const lastAdminTab = readStorage('rk:admin-onglet');
    if (!(rkIsAdminTab(lastAdminTab) && rkNavigateToTabId(lastAdminTab)))
      RK_ADMIN.some(rkNavigateToTabId);
    return;
  }
  const lastDashboardTab = readStorage('rk:dash-onglet');
  if (
    !(lastDashboardTab && !rkIsAdminTab(lastDashboardTab) && rkNavigateToTabId(lastDashboardTab))
  ) {
    goToTheme(0);
    rkShowScreenTop();
  }
}
function rkParseHashRoute() {
  const match = /^#([a-z0-9-]+)(?:\/(.*))?$/.exec(location.hash || '');
  if (!match) return null;
  let detail = '';
  try {
    detail = match[2] ? decodeURIComponent(match[2]) : '';
  } catch (error) {}
  return {
    id: RK_MOVED_TABS[match[1]] || match[1],
    detail: detail,
  };
}
function rkInitialTabId() {
  const route = rkParseHashRoute();
  if (route) return route.id;
  try {
    const session = sessionStorage.getItem('perso:onglet');
    if (session) return RK_MOVED_TABS[session] || session;
  } catch (error) {}
  return readStorage('rk:admin') === '1' ? readStorage('rk:admin-onglet') || RK_ADMIN[0] : null;
}
function rkSyncAdminButtons(id) {
  const on = rkIsAdminTab(id);
  const isHome = !!(briefs[dayIndex].themes.filter((theme) => theme.id === id)[0] || {}).accueil;
  document.body.classList.toggle('rk-admin', on);
  writeLocalStorage('rk:admin', on ? '1' : null);
  writeLocalStorage(on ? 'rk:admin-onglet' : 'rk:dash-onglet', id);
  const label = document.querySelector('.rk-menu .rk-admin-btn .lib');
  if (label) label.textContent = on ? 'Quitter le mode admin' : 'Mode admin';
  const route = rkParseHashRoute();
  const wantedHash = isHome ? '' : '#' + id;
  if (!(route && route.id === id) && location.hash !== wantedHash)
    try {
      history.replaceState(null, '', location.pathname + location.search + wantedHash);
    } catch (error) {}
}
function rkApplyHashRoute(route) {
  if (!route || !route.detail) return;
  if (route.id === 'tickets') ticketOpenLink(route.detail);
  else if (route.id === 'workflows') sysRenderWorkflowRow(route.detail);
  else if (route.id === 'systeme' && cloudLoginAgentOf(route.detail))
    cloudLoginOpenSheet(cloudLoginAgentOf(route.detail));
  else {
    const section = document.querySelector('#scene .diapo[data-rub="' + route.id + '"]');
    if (section && section.rkPartie) section.rkPartie(route.detail);
  }
}
window.addEventListener('hashchange', () => {
  const route = rkParseHashRoute();
  if (!route) return;
  if (route.id !== currentTabId()) rkNavigateToTabId(route.id);
  rkApplyHashRoute(route);
});
function sysRenderWorkflowRow(id) {
  if (SYS_STATE.goToWorkflow) SYS_STATE.goToWorkflow(id);
  else SYS_STATE.pendingWorkflow = id;
}
function sysViewWorkflow(id) {
  const viewer = document.getElementById('rk-lecteur');
  if (viewer) {
    if (viewer.__onKey) document.removeEventListener('keydown', viewer.__onKey);
    viewer.remove();
    document.body.classList.remove('rk-lect-ouvert');
  }
  sysRenderWorkflowRow(id);
  rkNavigateToTabId('workflows');
}
function sysIsService(service) {
  return service.kind === 'daemon' || service.kind === 'boot';
}
function sysServiceRank(service) {
  const rank = SYS_SERVICE_GROUP_RANK[sysRenderGroup(service)];
  return rank == null ? SYS_SERVICE_DEFAULT_RANK : rank;
}
function sysServiceSubtitle(service, data, now) {
  return [
    sysLayerLabel(data, service),
    service.kind === 'daemon' && service.since && service.status === 'active'
      ? 'depuis ' + rkDuration(now - service.since, { days: true })
      : service.kind === 'boot' && service.at_boot
        ? 'au démarrage, ' + rkDayWhen(service.at_boot)
        : '',
    service.memory ? sysFormatMb(service.memory) : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
function sysServiceRow({ rows, service, data, now }) {
  const badge = sysLabelBadge(service);
  const { label: stateLabel, tone: stateTone } = badge;
  const subtitles = sysServiceSubtitle(service, data, now);
  const signature = JSON.stringify([service.label, subtitles, badge, service.alert]);
  const cached = rows[service.id];
  if (cached && cached.sig === signature) return cached.n;
  const item = rkListRow({
    picture: SYS_ROUTINE_ICONS[service.id] || (service.kind === 'boot' ? 'prise' : 'sy-serveur'),
    title: service.label,
    subtitle: subtitles,
    trailing: rkStatusBadge(stateLabel, stateTone),
    className: 'rt-li',
    onOpen: () => {
      const latest = SYS_STATE.data || data;
      openSystemModal(
        (latest.services || []).filter((candidate) => candidate.id === service.id)[0] || service,
        latest
      );
    },
  });
  rows[service.id] = { sig: signature, n: item };
  return item;
}
function sysStatsRoutines(services) {
  const byGroup = {};
  services.forEach((service) => {
    const group = sysRenderGroup(service);
    (byGroup[group] = byGroup[group] || []).push(service);
  });
  const problems = (byGroup.echec || []).concat(byGroup.verifier || []);
  return {
    item: {
      libelle: 'Routines en ordre',
      valeur: (byGroup.ordre || []).length + (byGroup.cours || []).length + ' / ' + services.length,
      note: problems.length
        ? problems.length +
          ' ' +
          (byGroup.echec ? 'en échec' : 'à vérifier') +
          ' : ' +
          problems.map((service) => service.label).join(', ')
        : 'aucune en échec',
      ico: 'rk-horloge',
    },
    chart: sysFormatShare(
      SYS_GROUPS.map((group) => ({
        nom: group.label,
        valeur: (byGroup[group.id] || []).length,
        couleur: group.color,
      }))
    ),
    color: null,
  };
}
function sysStatsAlertsNote(alerts, monitor) {
  const open = alerts.items || [];
  if (!alerts.known) return 'relues au prochain passage de la surveillance';
  if (open.length)
    return (
      open[0].text +
      (open.length > 1 ? ' · ' + (open.length - 1) + ' autre' + (open.length > 2 ? 's' : '') : '')
    );
  return monitor && monitor.last_start ? 'surveillance ' + rkWhen(monitor.last_start) : '';
}
function sysStatsAlerts(services, alerts) {
  const monitor = services.filter((service) => service.id === 'server-monitor.service')[0];
  const openCount = (alerts.items || []).length;
  const chart = alerts.known
    ? rkMiniProgress(
        openCount === 0 ? 100 : Math.min(100, openCount * 25),
        openCount === 0 ? 'RAS' : openCount + ' à vérifier',
        openCount === 0 ? 'Tout est calme' : 'Surveillance'
      )
    : null;
  return {
    item: {
      libelle: 'Alertes ouvertes',
      valeur: alerts.known ? String(openCount) : '—',
      note: sysStatsAlertsNote(alerts, monitor),
      ico: 'rk-bouclier',
    },
    chart,
    color: openCount === 0 ? 'rk-vert' : 'rk-rouge',
  };
}
function sysStatsDeploys(data, deploys) {
  const latest = ((data.deploy || {}).repos || []).reduce(
    (max, repo) => (repo.time > max ? repo.time : max),
    0
  );
  const repoCount = Object.keys(deploys.repos || {}).length;
  const days = (deploys.per_day || []).filter((count) => count != null).length;
  const daily = days >= SYS_DEPLOY_DAILY_MIN_DAYS;
  const bars = daily
    ? sysRenderBars(deploys.per_day, 'Déploiements par jour, ' + days + ' jours')
    : deploys.today
      ? sysRenderBars(deploys.per_hour, 'Déploiements par heure, aujourd’hui')
      : null;
  if (bars && !daily)
    [].forEach.call(bars.querySelectorAll('span'), (bar) => {
      bar.classList.add('der');
    });
  return {
    item: {
      libelle: 'Déploiements aujourd’hui',
      valeur: deploys.today == null ? '—' : String(deploys.today),
      note: [
        deploys.failed ? deploys.failed + ' en échec' : '',
        repoCount ? repoCount + ' dépôt' + (repoCount > 1 ? 's' : '') : '',
        latest ? 'dernier ' + rkWhen(latest) : '',
      ]
        .filter(Boolean)
        .join(' · '),
      ico: 'rk-camion',
    },
    chart: bars,
    color: sysMetricColor('deploy-watch.service', data),
  };
}
function sysStatsActions(data, events) {
  const routines = events.routines || [];
  const shown =
    routines.length > SYS_ACTIONS_MAX_ROUTINES
      ? routines.slice(0, SYS_ACTIONS_SHOWN_ROUTINES)
      : routines;
  const others = routines.slice(shown.length).reduce((sum, entry) => sum + entry.count, 0);
  const names = {};
  (data.services || []).forEach((service) => {
    names[service.id] = service.label;
  });
  const segments = shown
    .map((entry) => ({
      nom: SYS_SHORT_NAMES[entry.id] || names[entry.id] || entry.id,
      valeur: entry.count,
      couleur: sysMetricColor(entry.id, data),
    }))
    .concat(others ? [{ nom: 'Autres', valeur: others, couleur: 'rk-t4' }] : []);
  return {
    item: {
      libelle: 'Actions aujourd’hui',
      valeur: events.today == null ? '—' : formatNumber(events.today),
      note: [
        routines.length ? routines.length + ' routine' + (routines.length > 1 ? 's' : '') : '',
        events.last ? 'dernière ' + rkWhen(events.last) : '',
      ]
        .filter(Boolean)
        .join(' · '),
      ico: 'activite',
    },
    chart: sysFormatShare(segments),
    color: null,
  };
}
function sysStatsPowerChart(power) {
  const watts = power.watts || {};
  const wall = watts.wall_estimate;
  const kwh = (power.days || []).map((day) => day.kwh);
  if (kwh.length >= SYS_POWER_DAILY_MIN_DAYS)
    return sysRenderBars(
      kwh.slice(-SYS_POWER_BAR_DAYS),
      'kWh par jour, ' + Math.min(kwh.length, SYS_POWER_BAR_DAYS) + ' derniers jours'
    );
  if (wall == null || watts.cpu == null) return null;
  return sysFormatShare(
    [
      { nom: 'Processeur', valeur: Math.round(watts.cpu), couleur: SYS_RESULTS.cpu },
      {
        nom: 'Carte graphique',
        valeur: Math.round(watts.gpu || 0),
        couleur: SYS_RESULTS.gpu,
      },
      {
        nom: 'Reste, estimé',
        valeur: Math.round(wall - watts.cpu - (watts.gpu || 0)),
        couleur: 'rk-t4',
      },
    ],
    'W'
  );
}
function sysStatsPower(power) {
  const wall = (power.watts || {}).wall_estimate;
  const projection = power.projection || {};
  const isStale = Date.now() / SYS_UI_MS_PER_SECOND - (power.time || 0) > SYS_POWER_STALE_S;
  return {
    item: {
      libelle: 'Consommation',
      valeur: wall == null ? '—' : Math.round(wall) + '\u00a0W',
      note: [
        power.today_kwh != null ? sysFormatKwh(power.today_kwh) + ' aujourd’hui' : '',
        projection.eur_per_year != null
          ? sysFormatNumber(projection.eur_per_year) + '\u00a0€ par an'
          : '',
        isStale ? 'relevé ' + rkWhen(power.time) : '',
      ]
        .filter(Boolean)
        .join(' · '),
      ico: 'rk-eclair',
    },
    chart: sysStatsPowerChart(power),
    color: 'rk-vert',
    onOpen: () => openSystemPowerModal((SYS_STATE.data && SYS_STATE.data.power) || power),
  };
}
function sysStatsCollect(data) {
  const services = data.services || [];
  const summary = data.summary || {};
  const kpis = [
    sysStatsRoutines(services),
    sysStatsAlerts(services, data.alerts || {}),
    sysStatsDeploys(data, summary.deploys || {}),
    sysStatsActions(data, summary.events || {}),
  ];
  if (data.power) kpis.push(sysStatsPower(data.power));
  return kpis;
}
function sysStatsBanner(kpis, quiet) {
  const items = kpis.map((kpi) => kpi.item);
  let banner;
  items.forEach((item) => {
    item.sans_visuel = true;
  });
  RK_QUIET_REFRESH = quiet;
  try {
    banner = rkKpiBanner(items, 'systeme');
  } finally {
    RK_QUIET_REFRESH = false;
  }
  [].forEach.call(banner.querySelectorAll('.rk-kpi'), (tile, index) => {
    const kpi = kpis[index] || {};
    if (kpi.color) tile.style.setProperty('--t', 'var(--' + kpi.color + ')');
    if (kpi.chart) tile.appendChild(kpi.chart);
    if (kpi.onOpen) rkMakeFocusableAction(tile, kpi.onOpen);
  });
  return banner;
}
function renderSystemStatsBlock(block) {
  const card = el('div', 'sy-chiffres');
  let signature = '';
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  const settle = rkHoldLoading(card, { key: 'systeme-chiffres', guess: [{ tiles: 5 }] });
  sysSubscribe(card, (data) => {
    settle(data.available);
    if (!data.available) {
      hideEnclosingBlock(card, true);
      return;
    }
    const kpis = sysStatsCollect(data);
    const current = JSON.stringify([
      kpis.map((kpi) => kpi.item),
      kpis.map((kpi) => (kpi.chart ? kpi.chart.outerHTML : '')),
    ]);
    if (current === signature) return;
    const quiet = !!signature;
    signature = current;
    const banner = sysStatsBanner(kpis, quiet);
    card.textContent = '';
    card.appendChild(banner);
  });
  return card;
}
function sysMonitoringAlertRows(alerts) {
  return (alerts.items || []).map((alert) =>
    rkListRow({
      picture: 'rk-alerte',
      title: alert.text,
      subtitle: alert.since ? 'depuis ' + rkWhen(alert.since).replace(/^à /, '') : '',
      trailing: rkStatusBadge('À voir', 'rouge'),
      className: 'rt-li',
    })
  );
}
function sysMonitoringCpuRow(cpu) {
  const tone =
    sysStatusTone(cpu.temp, SYS_CPU_TEMP_AMBER_C, SYS_CPU_TEMP_RED_C) ||
    sysStatusTone(cpu.percent, SYS_CPU_LOAD_AMBER, SYS_CPU_LOAD_RED);
  return rkListRow({
    picture: 'sy-puce',
    title: 'Processeur',
    subject: 'cpu',
    tint: SYS_RESULTS.cpu,
    subtitle: [
      cpu.cores ? cpu.cores + ' cœurs' : '',
      cpu.temp != null ? Math.round(cpu.temp) + '\u00a0°C' : '',
    ]
      .filter(Boolean)
      .join(' · '),
    trailing: [
      sysRenderGauge(cpu.percent, tone, SYS_RESULTS.cpu),
      sysFormatValue(cpu.percent == null ? '—' : Math.round(cpu.percent) + '\u00a0%', tone),
    ],
  });
}
function sysMonitoringMemoryRow(memory) {
  const tone = sysStatusTone(memory.percent, SYS_MEMORY_AMBER_PERCENT, SYS_MEMORY_RED_PERCENT);
  return rkListRow({
    picture: 'sy-memoire',
    title: 'Mémoire',
    subject: 'memoire',
    tint: SYS_RESULTS.memoire,
    subtitle: sysFormatGb(memory.used) + ' sur ' + sysFormatGb(memory.total),
    trailing: [
      sysRenderGauge(memory.percent, tone, SYS_RESULTS.memoire),
      sysFormatValue(Math.round(memory.percent) + '\u00a0%', tone),
    ],
  });
}
function sysMonitoringDiskRow(disk) {
  const tone = sysStatusTone(
    disk.percent,
    disk.warn || SYS_DISK_AMBER_PERCENT,
    disk.alert || SYS_DISK_RED_PERCENT
  );
  const isSystemDisk = disk.path === '/';
  const tint = isSystemDisk ? SYS_RESULTS.disque : SYS_RESULTS.tm;
  return rkListRow({
    picture: isSystemDisk ? 'sy-disque' : 'sy-tm',
    title: disk.label,
    subject: 'disque',
    tint,
    subtitle:
      sysFormatGb(disk.used) +
      ' sur ' +
      sysFormatGb(disk.total) +
      (disk.temp != null ? ' · ' + Math.round(disk.temp) + '\u00a0°C' : ''),
    trailing: [
      sysRenderGauge(disk.percent, tone, tint),
      sysFormatValue(Math.round(disk.percent) + '\u00a0%', tone),
    ],
  });
}
function sysMonitoringGpuRow(gpu) {
  const tone = sysStatusTone(gpu.temp, SYS_GPU_TEMP_AMBER_C, SYS_GPU_TEMP_RED_C);
  return rkListRow({
    picture: 'sy-gpu',
    title: 'Carte graphique',
    subject: 'gpu',
    tint: SYS_RESULTS.gpu,
    subtitle: [gpu.name, gpu.temp != null ? Math.round(gpu.temp) + '\u00a0°C' : '']
      .filter(Boolean)
      .join(' · '),
    trailing: [
      sysRenderGauge(gpu.util, null, SYS_RESULTS.gpu),
      tone
        ? rkStatusBadge(Math.round(gpu.temp) + '\u00a0°C', tone)
        : el('b', 'vt-montant', gpu.util == null ? '—' : Math.round(gpu.util) + '\u00a0%'),
    ],
  });
}
function sysMonitoringUptimeRow(host) {
  return rkListRow({
    picture: 'sy-serveur',
    title: 'En marche depuis',
    subtitle: [host.os, 'démarré ' + rkWhen(host.boot)].filter(Boolean).join(' · '),
    trailing: el('b', 'vt-montant', rkDuration(host.uptime, { days: true })),
  });
}
function sysMonitoringRows(data) {
  const { cpu, memory, disks, gpu, host } = data.resources || {};
  return [
    ...sysMonitoringAlertRows(data.alerts || {}),
    sysMonitoringCpuRow(cpu || {}),
    memory && sysMonitoringMemoryRow(memory),
    ...(disks || []).map(sysMonitoringDiskRow),
    gpu && sysMonitoringGpuRow(gpu),
    host && host.uptime != null && sysMonitoringUptimeRow(host),
  ].filter(Boolean);
}
function sysMonitoringLinks(card, links) {
  links.forEach((link) => {
    if (!safeUrl(link.url)) return;
    const anchor = el('a', 'rk-lien sy-lien');
    anchor.href = link.url;
    anchor.target = '_blank';
    anchor.rel = 'noopener';
    if (beszelIsLink(link.url))
      anchor.onclick = (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        openBeszelSheet();
      };
    anchor.appendChild(createIcon('rk-jauge'));
    anchor.appendChild(document.createTextNode(link.label));
    card.appendChild(anchor);
  });
}
function sysFormatNextRun(service) {
  return service.next
    ? rkWhen(service.next).replace(/^à /, '')
    : service.kind === 'daemon'
      ? 'en continu'
      : service.kind === 'boot'
        ? 'au démarrage'
        : service.kind === 'on-demand'
          ? 'à la demande'
          : '—';
}
const SYS_CLOUD_AGENT_NAMES = {
  claude: 'Claude',
  antigravity: 'Antigravity',
  codex: 'Codex',
  grok: 'Grok',
};
const SYS_CLOUD_AGENT_DOMAINS = {
  claude: 'claude.ai',
  antigravity: 'antigravity.google',
  codex: 'openai.com',
  grok: 'x.ai',
};
const SYS_PARTIAL_AGENT_USES = {
  codex: 'les tickets, les mails, les fichiers et Spotify',
  grok: 'les tickets',
};
function sysFramingModelMenu(agent, note) {
  const provider = agent.fournisseur;
  const framing = (agent.cadrage || {})[provider] || { modele: '', choix: [] };
  const menu = el('select', 'sy-ia-model');
  menu.setAttribute('aria-label', 'Modèle de cadrage des tickets');
  menu.title = 'Modèle qui cadre les tickets';
  framing.choix.forEach((model) => {
    const option = el('option', null, model === 'default' ? 'Par défaut' : model);
    option.value = model;
    option.selected = model === framing.modele;
    menu.appendChild(option);
  });
  menu.onchange = () => {
    note.textContent = 'Changement…';
    fetch('/system/cloud-agent', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fournisseur: provider, modele_cadrage: menu.value }),
    })
      .then((response) => response.json().catch(() => ({ ok: false })))
      .then((result) => {
        if (result.ok) Object.assign(agent, result.etat);
        else menu.value = framing.modele;
        note.textContent = result.ok
          ? 'Cadrage des tickets : ' + menu.value + ', dès le prochain ticket'
          : result.erreur || 'Changement refusé';
      })
      .catch(() => {
        menu.value = framing.modele;
        note.textContent = 'Changement refusé';
      });
  };
  return menu;
}
function sysProviderScope(agent) {
  const uses = SYS_PARTIAL_AGENT_USES[agent.fournisseur];
  if (!uses) return '';
  const name = SYS_CLOUD_AGENT_NAMES[agent.fournisseur];
  const routines = SYS_CLOUD_AGENT_NAMES[agent.fournisseur_routines] || 'Antigravity';
  return name + ' pour ' + uses + ' · autres routines avec ' + routines;
}
function sysQuotaPeriod(label, { period, value }) {
  const item = el('div', 'sy-quota-period');
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 100) {
    item.appendChild(rkStatusBadge(period + ' indisponible'));
    return item;
  }
  const gauge = rkMiniProgress(value, Math.round(value) + ' %', period);
  gauge.setAttribute('role', 'progressbar');
  gauge.setAttribute('aria-label', label + ' ' + period + ' utilisée');
  gauge.setAttribute('aria-valuemin', '0');
  gauge.setAttribute('aria-valuemax', '100');
  gauge.setAttribute('aria-valuenow', String(value));
  item.appendChild(gauge);
  return item;
}
function sysQuotaRow(agent, provider) {
  const usage = (agent.quotas || {})[provider] || {};
  const label = SYS_CLOUD_AGENT_NAMES[provider] || provider;
  const row = el('div', 'sy-quota-row');
  const title = el('div', 'sy-quota-name');
  title.appendChild(rkLogo(SYS_CLOUD_AGENT_DOMAINS[provider], label, 'mini'));
  title.appendChild(document.createTextNode(label));
  row.appendChild(title);
  const bars = el('div', 'sy-quota-bars');
  if (usage.session == null && usage.weekly == null) {
    const outage = (agent.indisponibles || {})[provider];
    const reason = outage ? outage.charAt(0).toUpperCase() + outage.slice(1) : 'Quota indisponible';
    bars.appendChild(rkStatusBadge(reason, outage ? 'ambre' : undefined));
  } else {
    bars.appendChild(sysQuotaPeriod(label, { period: 'Session', value: usage.session }));
    bars.appendChild(sysQuotaPeriod(label, { period: 'Semaine', value: usage.weekly }));
  }
  row.appendChild(bars);
  return row;
}
function sysQuotaList(agent) {
  const list = el('div', 'sy-quota-list');
  list.setAttribute('aria-label', 'Consommation des comptes des tickets');
  agent.choix.forEach((provider) => {
    list.appendChild(sysQuotaRow(agent, provider));
  });
  return list;
}
function sysCloudAgentSwitch(agent) {
  const wrapper = el('span', 'sy-ia-n sy-ia-switch');
  const note = el('small');
  const scope = el('small', 'sy-ia-scope', sysProviderScope(agent));
  const control = rkMiniSegments(
    agent.choix.map((value) => ({
      value,
      label: SYS_CLOUD_AGENT_NAMES[value] || value,
      domain: SYS_CLOUD_AGENT_DOMAINS[value],
    })),
    agent.fournisseur,
    (value) => {
      note.textContent = 'Changement…';
      fetch('/system/cloud-agent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fournisseur: value }),
      })
        .then((response) => response.json().catch(() => ({ ok: false })))
        .then((result) => {
          if (!result.ok) control.update(agent.fournisseur);
          else Object.assign(agent, result.etat);
          scope.textContent = sysProviderScope(agent);
          if (result.ok)
            wrapper.replaceChild(sysFramingModelMenu(agent, note), wrapper.children[1]);
          note.textContent = result.ok
            ? 'Dès le prochain passage de chaque routine'
            : result.erreur || 'Changement refusé';
        })
        .catch(() => {
          control.update(agent.fournisseur);
          note.textContent = 'Changement refusé';
        });
    },
    { label: 'Agent cloud' }
  );
  wrapper.appendChild(control);
  wrapper.appendChild(sysFramingModelMenu(agent, note));
  wrapper.appendChild(sysQuotaList(agent));
  wrapper.appendChild(scope);
  wrapper.appendChild(note);
  return wrapper;
}
function sysFormatNumber(value) {
  return formatNumber(Math.round(value));
}
function sysFormatWatts(watts) {
  return (
    (watts < SYS_WATTS_ONE_DECIMAL_BELOW ? formatNumber(watts, 0, 1) : sysFormatNumber(watts)) +
    '\u00a0W'
  );
}
function sysFormatKwh(kwh) {
  return kwh < 1
    ? sysFormatNumber(kwh * SYS_WH_PER_KWH) + '\u00a0Wh'
    : formatNumber(kwh, 0, 1) + '\u00a0kWh';
}
function sysPowerRows(power) {
  const watts = power.watts || {};
  const average = power.average_watts || {};
  const projection = power.projection || {};
  const estimates = power.estimates || {};
  return [
    {
      label: 'Maintenant',
      value: watts.wall_estimate != null ? sysFormatWatts(watts.wall_estimate) + ' au mur' : '',
    },
    { label: 'Processeur', value: watts.cpu != null ? sysFormatWatts(watts.cpu) + ', mesuré' : '' },
    {
      label: 'Carte graphique',
      value: watts.gpu != null ? sysFormatWatts(watts.gpu) + ', mesurée' : '',
    },
    {
      label: 'Le reste',
      value:
        estimates.rest_watts != null
          ? sysFormatWatts(estimates.rest_watts) +
            ', estimé' +
            (estimates.psu_efficiency
              ? ' ; alimentation à ' +
                Math.round(estimates.psu_efficiency * SYS_PERCENT_FACTOR) +
                '\u00a0% de rendement'
              : '')
          : '',
    },
    { label: 'Aujourd’hui', value: power.today_kwh != null ? sysFormatKwh(power.today_kwh) : '' },
    {
      label: 'Moyenne sur 24 h',
      value: average['24h'] != null ? sysFormatWatts(average['24h']) : '',
    },
    {
      label: 'Moyenne sur 7 jours',
      value: average['7d'] != null ? sysFormatWatts(average['7d']) : '',
    },
    {
      label: 'Sur un an',
      value:
        projection.kwh_per_year != null
          ? sysFormatNumber(projection.kwh_per_year) +
            '\u00a0kWh' +
            (projection.eur_per_year != null
              ? ', soit ' + sysFormatNumber(projection.eur_per_year) + '\u00a0€'
              : '') +
            (projection.price_eur_per_kwh
              ? ' à ' + formatNumber(projection.price_eur_per_kwh, 2, 3) + '\u00a0€ le kWh'
              : '')
          : '',
    },
    { label: 'Relevé', value: power.time ? rkDayWhen(power.time) : '' },
  ];
}
function openSystemPowerModal(power) {
  const days = (power.days || []).map((day) => day.kwh);
  rkOpenSheetModal({
    title: 'Consommation du serveur',
    subtitle: 'Système',
    fill: (panel) => {
      panel.classList.add('sy-fiche');
      if (power.measured)
        panel.appendChild(
          el('p', null, rkCapitalize(power.measured) + (/[.!]$/.test(power.measured) ? '' : '.'))
        );
      const bars =
        days.length >= SYS_POWER_DAILY_MIN_DAYS
          ? rkMiniBars(days, { count: SYS_POWER_SHEET_DAYS })
          : null;
      if (bars) {
        const daily = el('div', 'rk-vu sy-jours');
        daily.style.setProperty('--t', RK_COLORS.vert);
        daily.title =
          'kWh par jour, ' + Math.min(days.length, SYS_POWER_SHEET_DAYS) + ' derniers jours';
        daily.appendChild(bars);
        panel.appendChild(daily);
      }
      rkSheetRows(panel, sysPowerRows(power));
    },
  });
}
const SYS_REPO_INFO = {
  'home-server': 'sy-serveur',
  dashboard: 'accueil',
  'mail-sorter': 'mail',
  'file-sorter': 'papiers',
  'outlook-spam-sorter': 'a-traiter',
  'siri-assistants': 'telephone',
  'homebridge-chromecast': 'rk-cast',
  'homebridge-hubaura': 'maison',
  'homebridge-car': 'voiture',
};
const SYS_DEPLOY_ACTIONS = {
  'home-server': 'installeurs du serveur',
  plugin: 'plugin Homebridge',
  assistants: 'assistants Siri et pont Google',
};
function sysRepoSheetRows(repo, routines) {
  const { label: resultLabel } = sysDeployState(repo);
  return [
    { label: 'Résultat', value: resultLabel + (repo.failed_at ? ' : ' + repo.failed_at : '') },
    { label: 'Commit', value: repo.commit },
    {
      label: 'Déployé',
      value: repo.time
        ? rkDayWhen(repo.time) +
          (repo.seconds != null ? ', en ' + rkDuration(repo.seconds, { precise: true }) : '')
        : '',
    },
    {
      label: 'Ce qui change',
      value: repo.action
        ? repo.action.indexOf('app:') === 0
          ? 'code de l’application'
          : SYS_DEPLOY_ACTIONS[repo.action] || repo.action
        : '',
    },
    { label: 'Installeurs lancés', value: (repo.installers || []).join(', ') },
    { label: 'À faire à la main', value: (repo.manual || []).join(', ') },
    { label: 'Met à jour', value: routines.join(' · ') },
    { label: 'Dépôt', value: RK_OWNER.serveur.depots + '/' + repo.repo },
    { label: 'Journal', value: 'ssh ' + RK_OWNER.serveur.ssh + ' deploy-status ' + repo.repo },
  ];
}
function openSystemRepoModal(repo, data) {
  const routines = (data.services || [])
    .filter((service) => sysRoutineRepos(service).indexOf(repo.repo) >= 0)
    .map((service) => service.label);
  rkOpenSheetModal({
    title: repo.repo,
    subtitle: 'Mise en production',
    fill: (panel) => {
      panel.classList.add('sy-fiche');
      rkSheetRows(panel, sysRepoSheetRows(repo, routines));
    },
  });
}
function sysDeployAutoRow(deploy) {
  return rkListRow({
    picture: 'rk-camion',
    title: 'Déploiement automatique',
    subtitle: deploy.auto
      ? 'Toutes les 2 min, après une CI verte'
      : deploy.auto === false
        ? 'Les pushs attendent sa reprise'
        : '',
    trailing: rkStatusBadge(
      deploy.auto ? 'En marche' : deploy.auto === false ? 'En pause' : 'Inconnu',
      deploy.auto ? 'vert' : deploy.auto === false ? 'ambre' : null
    ),
  });
}
function sysDeployRepoRow({ rows, repo, todayCount, data }) {
  const state = sysDeployState(repo);
  const { label: stateLabel, tone: stateTone } = state;
  const subtitles = [
    repo.commit,
    rkWhen(repo.time),
    todayCount
      ? todayCount + (todayCount > 1 ? ' déploiements' : ' déploiement') + ' aujourd’hui'
      : '',
    (repo.manual || []).length ? 'à faire à la main : ' + repo.manual.join(', ') : '',
  ]
    .filter(Boolean)
    .join(' · ');
  const signature = JSON.stringify([subtitles, state, todayCount]);
  let entry = rows[repo.repo];
  if (!entry || entry.sig !== signature)
    entry = rows[repo.repo] = {
      sig: signature,
      n: rkListRow({
        picture: SYS_REPO_INFO[repo.repo] || 'clavier',
        title: repo.repo,
        subtitle: subtitles,
        trailing: repo.result === 'ok' ? null : rkStatusBadge(stateLabel, stateTone),
        className: 'rt-li',
        onOpen: () => {
          const latest = SYS_STATE.data || data;
          openSystemRepoModal(
            ((latest.deploy || {}).repos || []).filter(
              (candidate) => candidate.repo === repo.repo
            )[0] || repo,
            latest
          );
        },
      }),
    };
  return entry.n;
}
