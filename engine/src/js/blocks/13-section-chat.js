const CHAT_SECTIONS = {
  'a-traiter': 'À traiter',
  foot: 'Sport',
  actu: 'Actu',
  budget: 'Budget',
  finances: 'Investissement',
  patrimoine: 'Patrimoine',
  freelance: 'Freelance',
  sante: 'Santé',
  pacing: 'Traitement',
  forme: 'Forme',
  courses: 'Courses',
  voiture: 'Voiture',
};
const CHAT_CARD_GROUPS = [
  ['sante', 'pacing', 'forme'],
  ['budget', 'finances', 'patrimoine', 'freelance'],
];
const CHAT_STARTERS = {
  'a-traiter': ['Par quoi commencer aujourd’hui ?', 'Quels jours sont chargés cette semaine ?'],
  foot: ['Quoi regarder ce soir ?', 'Quel est le prochain match important ?'],
  actu: ['Résume-moi les titres du jour', 'Quel sujet mérite d’être lu ?'],
  budget: ['Où part mon argent ce mois-ci ?', 'Quels prélèvements arrivent bientôt ?'],
  finances: ['Comment évolue mon portefeuille ?', 'Suis-je assez diversifié ?'],
  patrimoine: ['De quoi est fait mon patrimoine ?', 'Où en sont mes prêts ?'],
  freelance: ['Où en est mon chiffre d’affaires ?', 'Quelles échéances préparer ?'],
  sante: ['Comment s’est passée ma nuit ?', 'Qu’est-ce qui a changé cette semaine ?'],
  pacing: ['Comment ménager ma journée ?', 'Que préparer pour mon prochain rendez-vous ?'],
  forme: ['Que faire aujourd’hui sans forcer ?', 'Comment récupérer cette semaine ?'],
  courses: ['Que manger cette semaine ?', 'Que faut-il racheter ?'],
  voiture: ['Quel entretien prévoir ?', 'Où en est la voiture ?'],
};
const CHAT_MODELS = Object.fromEntries(
  (globalThis.__rkChatModels || []).map(({ id, nom }) => [id, nom])
);
const CHAT_MODEL_KEY = 'rk:chat-modele';
const CHAT_POLL_MS = 1000;
const CHAT_MESSAGE_MAX_CHARS = 4000;
const CHAT_CARD_MAX_CHARS = 15000;
const CHAT_FIELD_MAX_PX = 160;
const CHAT_FOLLOW_PX = 60;
const CHAT_KEYBOARD_MIN_PX = 150;
const CHAT_PHONE_QUERY = '(max-width: 860px)';
const CHAT_ENDINGS = {
  arrete: 'Réponse arrêtée',
  interrompu: 'Réponse interrompue',
  limite: 'Limite de Claude atteinte',
  deconnecte: 'Claude est déconnecté',
  echec: 'Pas de réponse',
};
let chatPanel = null;
function chatPost(section, action, fields) {
  return fetch('/section-chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rubrique: section, action, ...fields }),
  })
    .then((response) => response.json())
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable, réessaie' }));
}
function chatRead(section) {
  return fetch('/section-chat/' + section, { cache: 'no-store' })
    .then((response) => response.json())
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable, réessaie' }));
}
function chatTimeLabel(epoch, now) {
  const isToday = new Date(epoch * 1000).toDateString() === now.toDateString();
  return rkShortDate(epoch, isToday ? 'heure' : 'date');
}
function chatModel() {
  const saved = readStorage(CHAT_MODEL_KEY);
  return saved && Object.hasOwn(CHAT_MODELS, saved) ? saved : Object.keys(CHAT_MODELS)[0];
}
function chatIsWriting(state) {
  const last = state?.messages[state.messages.length - 1];
  return last?.etat === 'en_cours';
}
function chatApply(panel, reply) {
  if (chatPanel !== panel) return Boolean(reply.ok);
  panel.note.textContent = reply.ok ? '' : rkCapitalize(reply.erreur || 'Demande refusée');
  if (reply.ok && reply.discussion) panel.state = reply.discussion;
  chatDrawMessages(panel);
  chatPoll(panel);
  return Boolean(reply.ok);
}
function chatPoll(panel) {
  clearTimeout(panel.timer);
  if (!chatIsWriting(panel.state)) return;
  panel.timer = window.setTimeout(() => {
    if (chatPanel !== panel) return;
    chatRead(panel.section).then((reply) => chatApply(panel, reply));
  }, CHAT_POLL_MS);
}
function chatAct(panel, action, fields) {
  return chatPost(panel.section, action, fields).then((reply) => chatApply(panel, reply));
}
function chatCardReaders(section) {
  const group = CHAT_CARD_GROUPS.find((ids) => ids.includes(section)) || [section];
  const names = group.map((id) => CHAT_SECTIONS[id]);
  const last = names.pop();
  return names.length ? names.join(', ') + ' et ' + last : String(last);
}
function chatAnswerFoot(panel, message, isLast) {
  const name = CHAT_MODELS[message.modele] || 'Modèle';
  const foot = el('div', 'cx-foot');
  if (message.etat === 'fini') {
    foot.appendChild(el('span', null, name + ', ' + chatTimeLabel(message.quand, new Date())));
    return foot;
  }
  if (message.etat === 'en_cours') {
    foot.classList.add('cx-busy');
    foot.appendChild(el('span', null, name + (message.texte ? ' écrit…' : ' lit tes chiffres…')));
    return foot;
  }
  const back = message.retour ? ', retour à ' + chatTimeLabel(message.retour, new Date()) : '';
  foot.appendChild(el('span', null, (CHAT_ENDINGS[message.etat] || CHAT_ENDINGS.echec) + back));
  if (!isLast) return foot;
  const actions = foot.appendChild(el('div', 'cx-actions'));
  if (message.etat === 'deconnecte') actions.appendChild(rkReconnectButton({ key: 'claude' }));
  actions.appendChild(
    rkButton('Relancer', {
      mini: true,
      onClick: () => chatAct(panel, 'relancer', { modele: chatModel() }),
    })
  );
  return foot;
}
function chatPreviousList(panel, chats) {
  const block = el('div', 'cx-previous');
  block.appendChild(el('h3', null, 'Discussions précédentes'));
  const list = block.appendChild(el('ul', 'rk-liste'));
  chats.forEach((chat) => {
    list.appendChild(
      rkListRow({
        title: chat.titre,
        subtitle: chatTimeLabel(chat.quand, new Date()),
        onOpen: () => chatAct(panel, 'rouvrir', { id: chat.id }),
      })
    );
  });
  return block;
}
function chatQuestions(panel, questions) {
  const block = el('div', 'cx-questions');
  questions.forEach((question) => {
    const button = rkButton(chatKeepMarks(question), {
      mini: true,
      onClick: () => chatAsk(panel, question),
    });
    block.appendChild(button);
  });
  return block;
}
function chatAnswer(panel, message, isLast) {
  const answer = el('div', 'cx-model');
  chatRenderAnswer(answer, message.texte);
  if (message.etat === 'en_cours' && !message.texte) {
    const wait = answer.appendChild(el('div', 'cx-wait'));
    wait.append(el('i'), el('i'), el('i'));
  }
  answer.append(...chatProposals(panel, message), chatAnswerFoot(panel, message, isLast));
  const followUps = isLast && message.etat === 'fini' ? chatFollowUps(message.texte) : [];
  if (followUps.length) answer.appendChild(chatQuestions(panel, followUps));
  return answer;
}
function chatWelcome(panel, state) {
  const welcome = el('div', 'cx-welcome');
  welcome.appendChild(el('h3', null, chatKeepMarks('De quoi veux-tu parler ?')));
  welcome.appendChild(chatQuestions(panel, CHAT_STARTERS[panel.section]));
  if (state.anciennes.length) welcome.appendChild(chatPreviousList(panel, state.anciennes));
  return welcome;
}
function chatReconcile(list, entries) {
  entries.forEach(({ key, make }, index) => {
    const current = list.children[index];
    if (current instanceof HTMLElement && current.dataset.key === key) return;
    const node = make();
    node.dataset.key = key;
    if (current) current.replaceWith(node);
    else list.appendChild(node);
  });
  while (list.children.length > entries.length) list.lastElementChild?.remove();
}
function chatDrawMessages(panel) {
  const { list, state } = panel;
  if (!state) return;
  const isFollowing = list.scrollHeight - list.scrollTop - list.clientHeight < CHAT_FOLLOW_PX;
  const entries = state.messages.map((message, index) => {
    const isLast = index === state.messages.length - 1;
    const isMine = message.role === 'toi';
    return {
      key: isMine ? message.id : JSON.stringify([message, isLast]),
      make: () =>
        isMine
          ? el('div', 'cx-you', chatKeepMarks(message.texte))
          : chatAnswer(panel, message, isLast),
    };
  });
  if (!entries.length)
    entries.push({
      key: 'accueil ' + state.anciennes.map((chat) => chat.id).join(' '),
      make: () => chatWelcome(panel, state),
    });
  chatReconcile(list, entries);
  panel.restart.disabled = !state.messages.length || chatIsWriting(state);
  panel.sendButton.hidden = chatIsWriting(state);
  panel.stopButton.hidden = !chatIsWriting(state);
  if (isFollowing || !panel.drawn) {
    list.scrollTop = list.scrollHeight;
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        list.scrollTop = list.scrollHeight;
      })
    );
  }
  panel.drawn = true;
}
function chatFitField(field) {
  field.style.height = 'auto';
  field.style.height = Math.min(field.scrollHeight, CHAT_FIELD_MAX_PX) + 'px';
}
function chatAsk(panel, text) {
  if (!text || chatIsWriting(panel.state)) return Promise.resolve(false);
  return chatAct(panel, 'envoyer', { message: text, modele: chatModel() }).then((accepted) => {
    if (accepted) panel.list.scrollTop = panel.list.scrollHeight;
    return accepted;
  });
}
function chatSend(panel) {
  const text = panel.field.value.trim();
  return chatAsk(panel, text).then((accepted) => {
    if (accepted && panel.field.value.trim() === text) panel.field.value = '';
    chatFitField(panel.field);
  });
}
function chatComposer(panel) {
  const frame = el('div', 'cx-composer');
  const { field, sendButton, stopButton } = panel;
  field.rows = 1;
  field.maxLength = CHAT_MESSAGE_MAX_CHARS;
  field.placeholder = 'Ton message';
  field.setAttribute('aria-label', 'Ton message');
  field.oninput = () => chatFitField(field);
  field.onkeydown = (event) => {
    const isPhone = window.matchMedia(CHAT_PHONE_QUERY).matches;
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing || isPhone) return;
    event.preventDefault();
    chatSend(panel);
  };
  frame.appendChild(field);
  const row = frame.appendChild(el('div', 'cx-row'));
  const choices = Object.keys(CHAT_MODELS).map((key) => ({ value: key, label: CHAT_MODELS[key] }));
  row.appendChild(
    rkMiniSegments(choices, chatModel(), (value) => writeStorage(CHAT_MODEL_KEY, value), {
      label: 'Modèle',
    })
  );
  row.append(sendButton, stopButton);
  return frame;
}
function chatShowCard(panel) {
  if (!panel.state) return;
  const { texte, modifiee } = panel.state.fiche;
  const view = el('div', 'cx-view');
  view.appendChild(
    chatHeader({
      title: 'Fiche mémoire',
      subtitle:
        CHAT_SECTIONS[panel.section] +
        (modifiee ? ' · modifiée ' + chatTimeLabel(modifiee, new Date()) : ''),
    })
  );
  const area = view.appendChild(el('div', 'cx-card'));
  const field = area.appendChild(el('textarea'));
  field.value = texte;
  field.maxLength = CHAT_CARD_MAX_CHARS;
  field.placeholder = 'Ta situation, tes objectifs, tes contraintes, tes décisions…';
  field.setAttribute('aria-label', 'Fiche mémoire');
  area.appendChild(
    el(
      'p',
      null,
      'Lue par le modèle dans ' +
        chatCardReaders(panel.section) +
        '. Il ne peut rien y ajouter sans ton bouton.'
    )
  );
  const status = area.appendChild(el('p', 'cx-note'));
  status.setAttribute('role', 'status');
  const foot = view.appendChild(el('div', 'cx-card-foot'));
  foot.appendChild(rkButton('Annuler', { onClick: () => chatShowConversation(panel) }));
  const save = () =>
    chatPost(panel.section, 'fiche', { fiche: field.value }).then((reply) => {
      if (reply.ok) {
        chatShowConversation(panel);
        chatApply(panel, reply);
      } else status.textContent = reply.erreur || 'Pas enregistré';
    });
  foot.appendChild(rkButton('Enregistrer', { primary: true, onClick: save }));
  panel.root.replaceChildren(view);
}
function chatShowConversation(panel) {
  panel.root.replaceChildren(panel.conversation);
  panel.list.scrollTop = panel.list.scrollHeight;
}
function chatHeader({ title, subtitle }) {
  const head = el('div', 'cx-head');
  const titles = head.appendChild(el('div'));
  titles.appendChild(el('h2', null, title));
  titles.appendChild(el('small', null, subtitle));
  head.appendChild(rkCrossButton('Fermer', chatClose));
  return head;
}
function chatBuildConversation(panel) {
  const time = String(briefs[dayIndex].genere_a || '').substring(
    RK_ISO_HOURS_START_INDEX,
    RK_ISO_MINUTES_END_INDEX
  );
  const view = panel.conversation;
  view.appendChild(
    chatHeader({
      title: CHAT_SECTIONS[panel.section],
      subtitle: 'Avec tes chiffres de ' + rkShortDate(time, 'heure') + ' et ta fiche',
    })
  );
  const tools = view.appendChild(el('div', 'cx-tools'));
  tools.appendChild(rkButton('Fiche mémoire', { mini: true, onClick: () => chatShowCard(panel) }));
  tools.appendChild(panel.restart);
  view.appendChild(panel.list);
  view.appendChild(panel.note);
  view.appendChild(chatComposer(panel));
}
function chatFitViewport() {
  const viewport = window.visualViewport;
  if (!chatPanel || !viewport) return;
  chatPanel.root.style.setProperty('--cx-top', viewport.offsetTop + 'px');
  chatPanel.root.style.setProperty('--cx-height', viewport.height + 'px');
  const hiddenHeight = document.documentElement.clientHeight - viewport.height;
  chatPanel.root.classList.toggle('cx-typing', hiddenHeight > CHAT_KEYBOARD_MIN_PX);
}
function chatOnKey(event) {
  if (event.key === 'Escape' && !document.getElementById('rk-lecteur')) chatClose();
}
function chatOnReturn() {
  const panel = chatPanel;
  if (!document.hidden && panel) chatRead(panel.section).then((reply) => chatApply(panel, reply));
}
function chatOpen(section) {
  chatClose();
  const root = el('aside', 'cx');
  root.setAttribute('aria-label', 'Discussion ' + CHAT_SECTIONS[section]);
  const panel = {
    section,
    root,
    conversation: el('div', 'cx-view'),
    list: el('div', 'cx-list'),
    note: el('p', 'cx-note'),
    field: el('textarea'),
    sendButton: rkButton('Envoyer', { primary: true, onClick: () => chatSend(panel) }),
    stopButton: rkButton('Arrêter', { onClick: () => chatAct(panel, 'arreter') }),
    restart: rkButton('Nouvelle discussion', {
      mini: true,
      confirm: true,
      disabled: true,
      onClick: () => chatAct(panel, 'nouvelle'),
    }),
    state: null,
    timer: 0,
    drawn: false,
    drafts: {},
  };
  panel.stopButton.hidden = true;
  panel.note.setAttribute('role', 'status');
  chatBuildConversation(panel);
  root.appendChild(panel.conversation);
  document.body.appendChild(root);
  document.body.classList.add('cx-on');
  chatPanel = panel;
  chatFitViewport();
  document.addEventListener('keydown', chatOnKey);
  document.addEventListener('visibilitychange', chatOnReturn);
  window.visualViewport?.addEventListener('resize', chatFitViewport);
  window.visualViewport?.addEventListener('scroll', chatFitViewport);
  if (!window.matchMedia(CHAT_PHONE_QUERY).matches) panel.field.focus({ preventScroll: true });
  const settle = rkHoldLoading(panel.list, { key: 'discussion', guess: [{ rows: 3 }] });
  chatRead(section).then((reply) => {
    settle(reply.ok);
    chatApply(panel, reply);
  });
}
function chatClose() {
  if (!chatPanel) return;
  clearTimeout(chatPanel.timer);
  chatPanel.root.remove();
  chatPanel = null;
  document.body.classList.remove('cx-on');
  document.removeEventListener('keydown', chatOnKey);
  document.removeEventListener('visibilitychange', chatOnReturn);
  window.visualViewport?.removeEventListener('resize', chatFitViewport);
  window.visualViewport?.removeEventListener('scroll', chatFitViewport);
}
function chatUpdateEntry(section) {
  document.querySelectorAll('.cx-open').forEach((button) => {
    button.remove();
  });
  const isKnown = section != null && Object.hasOwn(CHAT_SECTIONS, section);
  const isOffered = SYNC_ENABLED && isKnown && Object.keys(CHAT_MODELS).length > 0;
  if (chatPanel && chatPanel.section !== section) {
    if (isOffered) chatOpen(section);
    else chatClose();
  }
  if (!isOffered) return;
  const onClick = () => chatOpen(section);
  const inTabs = rkButton('Discuter', { onClick });
  inTabs.classList.add('cx-open', 'cx-open-tabs');
  document.getElementById('rk-onglets')?.appendChild(inTabs);
  const inBar = el('button', 'rk-pil cx-open cx-open-bar');
  inBar.type = 'button';
  inBar.setAttribute('aria-label', 'Pose une question');
  inBar.appendChild(createIcon('tk-bulle'));
  inBar.onclick = onClick;
  const filters = document.querySelector('#rk-barre .rk-filtres');
  filters?.insertBefore(inBar, filters.querySelector('.tk-pil, .rk-batt, .rk-moi-w'));
}
