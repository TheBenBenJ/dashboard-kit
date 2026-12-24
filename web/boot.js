/* Read before anything is drawn: the colours of this device, and what to say when the page does not start. */

/* Where the screens of the kit are: under an address of their own when another program shows the day. */
window.KIT_BASE = location.pathname.startsWith('/reglages/') ? '/reglages' : '';

(() => {
  const BOOT_TIMEOUT_MS = 8000;
  const DARK = '#0a0e1f';
  const LIGHT = '#eef2fb';
  const root = document.documentElement;
  const isDark = () => {
    try {
      const chosen = localStorage.getItem('perso:mode');
      if (chosen) return chosen === 'dark';
    } catch {}
    return matchMedia('(prefers-color-scheme: dark)').matches;
  };
  root.dataset.theme = isDark() ? 'dark' : 'light';
  document.querySelector('meta[name="theme-color"]').content = isDark() ? DARK : LIGHT;

  const isOpen = () => root.classList.contains('rk-pret') || root.classList.contains('kit-gate');
  const report = (reason) => {
    if (isOpen() || document.getElementById('rk-boot-error')) return;
    root.classList.add('rk-boot-error');
    const panel = document.createElement('section');
    panel.id = 'rk-boot-error';
    panel.setAttribute('role', 'alert');
    const title = document.createElement('h1');
    title.textContent = 'La page n’a pas pu s’ouvrir';
    const detail = document.createElement('p');
    detail.textContent = String(reason?.message || reason || 'Erreur inconnue');
    const again = document.createElement('button');
    again.type = 'button';
    again.className = 'rk-btn';
    again.textContent = 'Recharger la page';
    again.onclick = () => location.reload();
    panel.append(title, detail, again);
    document.body.prepend(panel);
  };
  addEventListener('error', (event) => report(event.error || event.message));
  addEventListener('unhandledrejection', (event) => report(event.reason));
  addEventListener('DOMContentLoaded', () => {
    setTimeout(() => report('Le Dashboard met trop de temps à répondre.'), BOOT_TIMEOUT_MS);
  });
})();
