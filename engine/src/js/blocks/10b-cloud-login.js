const CLOUD_LOGIN_POLL_MS = 2000;
const CLOUD_LOGIN_AGENTS = { claude: 'Claude', codex: 'Codex' };
const CLOUD_LOGIN_RUNNING = ['demarrage', 'en_attente'];
function cloudLoginKnows(agent) {
  return Object.prototype.hasOwnProperty.call(CLOUD_LOGIN_AGENTS, agent);
}
function cloudLoginPost(agent, action, code) {
  return fetch('/system/sign-in', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ agent: agent, action: action, code: code || '' }),
  })
    .then((response) => response.json().catch(() => ({ ok: false })))
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable' }));
}
function cloudLoginRead(agent) {
  return fetch('/system/sign-in/' + encodeURIComponent(agent), { cache: 'no-store' })
    .then((response) => response.json().catch(() => ({ ok: false })))
    .catch(() => ({ ok: false }));
}
function cloudLoginCodeForm(view) {
  const form = el('form', 'rk-fiche-act');
  const field = el('input', 'dp-champ');
  field.type = 'text';
  field.autocomplete = 'off';
  field.spellcheck = false;
  field.placeholder = 'Code affiché après la connexion';
  field.setAttribute('aria-label', 'Code affiché après la connexion');
  form.appendChild(field);
  form.appendChild(rkButton('Valider', { primary: true, type: 'submit' }));
  form.onsubmit = (event) => {
    event.preventDefault();
    if (!field.value.trim()) return;
    view.note.textContent = 'Vérification…';
    cloudLoginPost(view.agent, 'code', field.value).then((result) => cloudLoginShow(view, result));
  };
  return form;
}
function cloudLoginShowWaiting(view, state) {
  if (state.code_a_coller) {
    rkSheetRows(view.area, [
      { label: '1.', value: 'Ouvrir la page et se connecter' },
      { label: '2.', value: 'Coller le code qu’elle affiche' },
    ]);
    view.area.appendChild(cloudLoginCodeForm(view));
  } else
    rkSheetRows(view.area, [
      { label: 'Code à saisir', value: state.code },
      { label: 'Ensuite', value: 'Cette fiche se met à jour seule' },
    ]);
  const cancelBtn = rkButton('Abandonner', {
    onClick: () =>
      cloudLoginPost(view.agent, 'annuler').then((result) => cloudLoginShow(view, result)),
  });
  view.footer.appendChild(cancelBtn);
  view.footer.appendChild(
    rkButton('Ouvrir la page de connexion', { primary: true, href: state.lien, target: '_blank' })
  );
}
function cloudLoginShow(view, result) {
  if (!view.area.isConnected) return;
  const state = result.etat;
  if (!result.ok || !state) {
    view.note.textContent = result.erreur || 'Demande refusée';
    return;
  }
  const alreadyShown = state.etat === 'en_attente' && view.status === 'en_attente';
  view.status = state.etat;
  if (CLOUD_LOGIN_RUNNING.indexOf(state.etat) >= 0 && !view.polling) cloudLoginPoll(view);
  if (alreadyShown) {
    if (state.message) view.note.textContent = state.message;
    return;
  }
  view.area.textContent = '';
  view.footer.textContent = '';
  view.note.textContent = state.message || (state.etat === 'demarrage' ? 'Démarrage…' : '');
  if (state.etat === 'en_attente') cloudLoginShowWaiting(view, state);
  else if (state.etat !== 'demarrage' && state.etat !== 'connecte') {
    view.footer.appendChild(
      rkButton('Se reconnecter', {
        primary: true,
        onClick: () =>
          cloudLoginPost(view.agent, 'demarrer').then((next) => cloudLoginShow(view, next)),
      })
    );
  }
}
function cloudLoginPoll(view) {
  view.polling = true;
  setTimeout(() => {
    view.polling = false;
    if (!view.area.isConnected || CLOUD_LOGIN_RUNNING.indexOf(view.status) < 0) return;
    cloudLoginRead(view.agent).then((result) => cloudLoginShow(view, result));
  }, CLOUD_LOGIN_POLL_MS);
}
function cloudLoginOpenSheet(agent) {
  if (!cloudLoginKnows(agent)) return;
  const footer = el('footer', 'rk-f-pied');
  rkOpenSheetModal({
    title: 'Reconnecter ' + CLOUD_LOGIN_AGENTS[agent],
    subtitle: 'Compte des routines du serveur',
    footer,
    fill: (panel) => {
      const view = {
        agent: agent,
        area: el('div', 'cl-zone'),
        footer,
        note: el('p', 'note pb-note'),
        status: '',
        polling: false,
      };
      panel.appendChild(view.area);
      panel.appendChild(view.note);
      cloudLoginRead(agent).then((result) => {
        const state = result.etat;
        if (result.ok && state && CLOUD_LOGIN_RUNNING.indexOf(state.etat) >= 0)
          cloudLoginShow(view, result);
        else cloudLoginPost(agent, 'demarrer').then((started) => cloudLoginShow(view, started));
      });
    },
  });
}
function cloudLoginAgentOf(detail) {
  const match = /^reconnexion\/([a-z]+)$/.exec(detail || '');
  return match && cloudLoginKnows(match[1]) ? match[1] : '';
}
