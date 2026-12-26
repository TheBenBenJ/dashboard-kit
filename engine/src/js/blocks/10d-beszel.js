const BESZEL_HUB_SERVICE = 'beszel-hub.service';
const BESZEL_PORT = 8090;
const BESZEL_SERVER_PATH = '/system/serveur';
function beszelIsLink(url) {
  try {
    return new URL(url).port === String(BESZEL_PORT);
  } catch (_) {
    return false;
  }
}
function beszelUrl() {
  return 'http://' + location.hostname + ':' + BESZEL_PORT + BESZEL_SERVER_PATH;
}
function openBeszelSheet() {
  const services = (SYS_STATE.data || {}).services || [];
  const hub = services.find((service) => service.id === BESZEL_HUB_SERVICE);
  const isRunning = !!hub && hub.status === 'active';
  const url = beszelUrl();
  rkOpenSheetModal({
    title: 'Historique du serveur',
    subtitle: 'Beszel',
    className: 'sy-bz',
    footer: isRunning
      ? rkButton('Ouvrir Beszel', { onClick: () => window.open(url, '_blank', 'noopener') })
      : null,
    fill: (panel) => {
      if (!isRunning) {
        panel.appendChild(rkEmptyState('Beszel est arrêté'));
        return;
      }
      const frame = el('iframe', 'sy-bz-cadre');
      frame.title = 'Beszel';
      frame.src = url;
      panel.appendChild(frame);
    },
  });
}
