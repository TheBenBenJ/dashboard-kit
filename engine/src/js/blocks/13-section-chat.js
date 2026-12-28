/**
 * « Discuter »: talk with a model about the section on screen. A panel on the right of the page on
 * a wide screen, which stays readable next to it; the whole screen on a phone. The server writes
 * the answer (api/section_chat): the panel only reads it again every second, so a locked phone or a
 * closed page loses nothing. The model has no tool: it offers, the person validates
 * (13c-section-chat-actions.js). Exports chatUpdateEntry, called when the section on screen
 * changes.
 */

/** Sections with a conversation (build/section_chat_context.py SECTIONS). */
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
/** Sections that read each other's memory card (build/section_chat_context.py CARD_GROUPS). */
const CHAT_CARD_GROUPS = [
  ['sante', 'pacing', 'forme'],
  ['budget', 'finances', 'patrimoine', 'freelance'],
];
/** Questions offered in an empty conversation; none pushes toward an effort or an expense. */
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
/** The models one can talk with (core/chat_models.py): their names by id, none without an AI. */
const CHAT_MODELS = Object.fromEntries(
  (globalThis.__rkChatModels || []).map(({ id, nom }) => [id, nom])
);
const CHAT_MODEL_KEY = 'rk:chat-modele';
/** Brand domain of each model, when known, for its logo in the picker. */
const CHAT_MODEL_DOMAINS = Object.fromEntries(
  (globalThis.__rkChatModels || []).map(({ id, domaine }) => [id, domaine || ''])
);
const CHAT_POLL_MS = 1000;
const CHAT_MESSAGE_MAX_CHARS = 4000;
const CHAT_CARD_MAX_CHARS = 15000;
const CHAT_FIELD_MAX_PX = 160;
/** How far from the bottom, in px, the reader still counts as following the answer. */
const CHAT_FOLLOW_PX = 60;
/** The screen lost at least this height, in px: a keyboard, not a browser bar that folds. */
const CHAT_KEYBOARD_MIN_PX = 150;
const CHAT_PHONE_QUERY = '(max-width: 860px)';

/** What the panel says of an answer that did not come to its end. */
const CHAT_ENDINGS = {
  arrete: 'Réponse arrêtée',
  interrompu: 'Réponse interrompue',
  limite: 'Limite de Claude atteinte',
  deconnecte: 'Claude est déconnecté',
  echec: 'Pas de réponse',
};

/** @type {ChatPanel|null} the open panel */
let chatPanel = null;

/**
 * Sends one action and gives the panel's new state.
 * @param {string} section
 * @param {string} action - envoyer, arreter, relancer, nouvelle, rouvrir, fiche or valider
 * @param {Object} [fields] - what the action needs
 * @returns {Promise<ChatReply>}
 */
function chatPost(section, action, fields) {
  return fetch('/section-chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ rubrique: section, action, ...fields }),
  })
    .then((response) => response.json())
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable, réessaie' }));
}

/**
 * Reads the conversation of a section.
 * @param {string} section
 * @returns {Promise<ChatReply>}
 */
function chatRead(section) {
  return fetch('/section-chat/' + section, { cache: 'no-store' })
    .then((response) => response.json())
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable, réessaie' }));
}

/**
 * « 8 h 12 » today, « lun. 21 déc. » before.
 * @param {number} epoch - Unix seconds
 * @param {Date} now
 * @returns {string}
 */
function chatTimeLabel(epoch, now) {
  const isToday = new Date(epoch * 1000).toDateString() === now.toDateString();
  return rkShortDate(epoch, isToday ? 'heure' : 'date');
}

/**
 * The model of the next message: the last one chosen on this device, else the first one.
 * @returns {string}
 */
function chatModel() {
  const saved = readStorage(CHAT_MODEL_KEY);
  return saved && Object.hasOwn(CHAT_MODELS, saved) ? saved : Object.keys(CHAT_MODELS)[0];
}

/**
 * Whether the last message is an answer being written.
 * @param {ChatState|null} state
 * @returns {boolean}
 */
function chatIsWriting(state) {
  const last = state?.messages[state.messages.length - 1];
  return last?.etat === 'en_cours';
}

/**
 * Shows a reply of the server: the new state, or the reason of a refusal under the messages.
 * @param {ChatPanel} panel
 * @param {ChatReply} reply
 * @returns {boolean} whether the server accepted
 */
function chatApply(panel, reply) {
  if (chatPanel !== panel) return Boolean(reply.ok);
  panel.note.textContent = reply.ok ? '' : rkCapitalize(reply.erreur || 'Demande refusée');
  if (reply.ok && reply.discussion) panel.state = reply.discussion;
  chatDrawMessages(panel);
  chatPoll(panel);
  return Boolean(reply.ok);
}

/**
 * Reads the answer again in a second while it is being written and the panel is open.
 * @param {ChatPanel} panel
 */
function chatPoll(panel) {
  clearTimeout(panel.timer);
  if (!chatIsWriting(panel.state)) return;
  panel.timer = window.setTimeout(() => {
    if (chatPanel !== panel) return;
    chatRead(panel.section).then((reply) => chatApply(panel, reply));
  }, CHAT_POLL_MS);
}

/**
 * Sends an action of the open panel and draws what comes back.
 * @param {ChatPanel} panel
 * @param {string} action
 * @param {Object} [fields]
 * @returns {Promise<boolean>}
 */
function chatAct(panel, action, fields) {
  return chatPost(panel.section, action, fields).then((reply) => chatApply(panel, reply));
}

/**
 * The sections whose memory card is read in one of them, in words: « Forme et Santé ».
 * @param {string} section
 * @returns {string}
 */
function chatCardReaders(section) {
  const group = CHAT_CARD_GROUPS.find((ids) => ids.includes(section)) || [section];
  const names = group.map((id) => CHAT_SECTIONS[id]);
  const last = names.pop();
  return names.length ? names.join(', ') + ' et ' + last : String(last);
}

/**
 * The small brand mark or filled sparkles icon of a model.
 * @param {string} key - model id
 * @param {string} [className] - extra class name
 * @returns {HTMLSpanElement}
 */
function chatModelMark(key, className) {
  const label = CHAT_MODELS[key] || 'Modèle';
  const domain = CHAT_MODEL_DOMAINS[key] || rkResolveBrand(label) || '';
  const extra = className ? ' ' + className : '';
  if (domain) {
    const logo = rkLogo(domain, label, 'mini' + extra, 'sparkles');
    logo.setAttribute('aria-hidden', 'true');
    return logo;
  }
  const mark = el('span', 'rk-marque mini sans' + extra);
  mark.setAttribute('aria-hidden', 'true');
  mark.appendChild(createIcon('sparkles'));
  return mark;
}

/**
 * The line under an answer: who wrote it and when, or how it ended and what can be done.
 * @param {ChatPanel} panel
 * @param {ChatMessage} message
 * @param {boolean} isLast - only the last answer can be stopped or asked again
 * @returns {HTMLElement}
 */
function chatAnswerFoot(panel, message, isLast) {
  const name = CHAT_MODELS[message.modele] || 'Modèle';
  const foot = el('div', 'cx-foot');
  if (message.etat === 'fini') {
    const who = foot.appendChild(el('span', 'cx-foot-who'));
    who.append(
      chatModelMark(message.modele, 'cx-foot-mark'),
      el('span', null, name + ' · ' + chatTimeLabel(message.quand, new Date()))
    );
    return foot;
  }
  if (message.etat === 'en_cours') {
    foot.classList.add('cx-busy');
    const who = foot.appendChild(el('span', 'cx-foot-who'));
    who.append(
      chatModelMark(message.modele, 'cx-foot-mark'),
      el('span', null, name + (message.texte ? ' écrit…' : ' lit tes chiffres…'))
    );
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

/**
 * The previous conversations, offered when none is open.
 * @param {ChatPanel} panel
 * @param {Array<PreviousChat>} chats
 * @returns {HTMLElement}
 */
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

/**
 * Questions to touch instead of typing: full-width glass cards on the welcome screen, hairline rows
 * under an answer.
 * @param {ChatPanel} panel
 * @param {Array<string>} questions
 * @param {boolean} [isWelcome] - starter cards on the empty screen
 * @returns {HTMLElement}
 */
function chatQuestions(panel, questions, isWelcome) {
  const block = el('div', isWelcome ? 'cx-starters' : 'cx-follow');
  const rowClass = isWelcome ? 'cx-starter' : 'cx-follow-row';
  questions.forEach((question) => {
    const button = el('button', rowClass);
    button.type = 'button';
    button.append(el('span', null, chatKeepMarks(question)), createIcon('arrow-ne'));
    button.onclick = () => chatAsk(panel, question);
    block.appendChild(button);
  });
  return block;
}

/**
 * An answer: what the model wrote, or grey lines where its first words will come, then its foot.
 * @param {ChatPanel} panel
 * @param {ChatMessage} message
 * @param {boolean} isLast
 * @returns {HTMLElement}
 */
function chatAnswer(panel, message, isLast) {
  const answer = el('div', 'cx-model');
  chatRenderAnswer(answer, message.texte);
  if (message.etat === 'en_cours' && !message.texte) {
    const wait = answer.appendChild(el('div', 'cx-wait'));
    wait.append(el('i'), el('i'), el('i'));
  }
  answer.append(...chatProposals(panel, message), chatAnswerFoot(panel, message, isLast));
  const followUps = isLast && message.etat === 'fini' ? chatFollowUps(message.texte) : [];
  if (followUps.length) answer.appendChild(chatQuestions(panel, followUps, false));
  return answer;
}

/**
 * What an empty conversation shows: a quiet glass mark and prompt centered above full-width
 * starter cards, then previous conversations when there are any.
 * @param {ChatPanel} panel
 * @param {ChatState} state
 * @returns {HTMLElement}
 */
function chatWelcome(panel, state) {
  const welcome = el('div', 'cx-welcome');
  const hero = welcome.appendChild(el('div', 'cx-hero'));
  const icon = hero.appendChild(el('div', 'cx-hero-ic'));
  icon.appendChild(createIcon('sparkles'));
  hero.appendChild(el('h3', null, chatKeepMarks('De quoi veux-tu parler ?')));
  welcome.appendChild(chatQuestions(panel, CHAT_STARTERS[panel.section], true));
  if (state.anciennes.length) welcome.appendChild(chatPreviousList(panel, state.anciennes));
  return welcome;
}

/**
 * Draws again only what changed: a chart or a table already read does not blink every second while
 * the next answer is written.
 * @param {HTMLElement} list
 * @param {Array<{key: string, make: function(): HTMLElement}>} entries
 */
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

/**
 * Draws the conversation; keeps the reader's place unless they were following its end.
 * @param {ChatPanel} panel
 */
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
  panel.restart.hidden = !state.messages.length;
  panel.restart.disabled = chatIsWriting(state);
  chatSyncSend(panel);
  if (isFollowing || !panel.drawn) {
    list.scrollTop = list.scrollHeight;
    // a chart takes its height once it knows its width, after the next frame
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        list.scrollTop = list.scrollHeight;
      })
    );
  }
  panel.drawn = true;
}

/**
 * Fits the message field to its text, up to a few lines.
 * @param {HTMLTextAreaElement} field
 */
function chatFitField(field) {
  field.style.height = 'auto';
  field.style.height = Math.min(field.scrollHeight, CHAT_FIELD_MAX_PX) + 'px';
}

/**
 * Sends a message and follows its answer.
 * @param {ChatPanel} panel
 * @param {string} text
 * @returns {Promise<boolean>} whether the server has it
 */
function chatAsk(panel, text) {
  if (!text || chatIsWriting(panel.state)) return Promise.resolve(false);
  return chatAct(panel, 'envoyer', { message: text, modele: chatModel() }).then((accepted) => {
    if (accepted) panel.list.scrollTop = panel.list.scrollHeight;
    return accepted;
  });
}

/**
 * Keeps the round Send button enabled only when there is text to send, and swaps it for Stop
 * while an answer is being written.
 * @param {ChatPanel} panel
 */
function chatSyncSend(panel) {
  const isWriting = chatIsWriting(panel.state);
  panel.sendButton.hidden = isWriting;
  panel.sendButton.disabled = isWriting || !panel.field.value.trim();
  panel.stopButton.hidden = !isWriting;
}

/**
 * Sends the text of the field; it is only emptied once the server has it.
 * @param {ChatPanel} panel
 * @returns {Promise<void>}
 */
function chatSend(panel) {
  const text = panel.field.value.trim();
  return chatAsk(panel, text).then((accepted) => {
    if (accepted && panel.field.value.trim() === text) panel.field.value = '';
    chatFitField(panel.field);
    chatSyncSend(panel);
  });
}

/**
 * The foot of the panel: message, model selector (plain chip for one model, trackless pills for
 * several), round « Envoyer » or « Arrêter » button. Enter sends on a computer (Shift for a new
 * line); on a phone it makes a new line.
 * @param {ChatPanel} panel
 * @returns {HTMLElement}
 */
function chatComposer(panel) {
  const frame = el('div', 'cx-composer');
  const { field, sendButton, stopButton } = panel;
  field.rows = 1;
  field.maxLength = CHAT_MESSAGE_MAX_CHARS;
  field.placeholder = 'Ton message';
  field.setAttribute('aria-label', 'Ton message');
  field.oninput = () => {
    chatFitField(field);
    chatSyncSend(panel);
  };
  field.onkeydown = (event) => {
    const isPhone = window.matchMedia(CHAT_PHONE_QUERY).matches;
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing || isPhone) return;
    event.preventDefault();
    chatSend(panel);
  };
  frame.appendChild(field);
  const row = frame.appendChild(el('div', 'cx-row'));
  const keys = Object.keys(CHAT_MODELS);
  if (keys.length === 1) {
    const chip = row.appendChild(el('span', 'cx-model-chip'));
    chip.append(chatModelMark(keys[0], ''), el('span', null, CHAT_MODELS[keys[0]]));
  } else {
    const choices = keys.map((key) => {
      const label = CHAT_MODELS[key];
      return {
        value: key,
        label,
        domain: CHAT_MODEL_DOMAINS[key] || rkResolveBrand(label) || undefined,
        icon: 'sparkles',
      };
    });
    row.appendChild(
      rkMiniSegments(choices, chatModel(), (value) => writeStorage(CHAT_MODEL_KEY, value), {
        label: 'Modèle',
        className: 'cx-models',
      })
    );
  }
  row.append(sendButton, stopButton);
  chatSyncSend(panel);
  return frame;
}

/**
 * Shows the memory card instead of the conversation: one text, pasted and corrected by hand.
 * @param {ChatPanel} panel
 */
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

/**
 * Puts the conversation back in the panel.
 * @param {ChatPanel} panel
 */
function chatShowConversation(panel) {
  panel.root.replaceChildren(panel.conversation);
  panel.list.scrollTop = panel.list.scrollHeight;
}

/**
 * Title, grey context line, optional round icon buttons, and close button on a single row.
 * @param {{title: string, subtitle: string, actions?: Array<HTMLElement>}} options
 * @returns {HTMLElement}
 */
function chatHeader({ title, subtitle, actions = [] }) {
  const head = el('div', 'cx-head');
  const titles = head.appendChild(el('div', 'cx-head-title'));
  titles.appendChild(el('h2', null, title));
  titles.appendChild(el('small', null, subtitle));
  const bar = head.appendChild(el('div', 'cx-head-actions'));
  bar.append(...actions, rkCrossButton('Fermer', chatClose));
  return head;
}

/**
 * Round « Nouvelle discussion » button: first tap arms confirmation as a short pill for 4 s, then
 * restores the icon cleanly (rkButton's own confirm replaces an icon-only label).
 * @param {ChatPanel} panel
 * @returns {HTMLButtonElement}
 */
function chatRestartButton(panel) {
  let armed = false;
  let timer = 0;
  const reset = (button) => {
    armed = false;
    clearTimeout(timer);
    button.classList.add('rond');
    button.replaceChildren(createIcon('plus'));
    button.setAttribute('aria-label', 'Nouvelle discussion');
  };
  const button = rkButton('', {
    icon: 'plus',
    round: true,
    ariaLabel: 'Nouvelle discussion',
  });
  button.classList.add('cx-icon-btn');
  button.title = 'Nouvelle discussion';
  button.onclick = () => {
    if (!armed) {
      armed = true;
      button.classList.remove('rond');
      button.textContent = BUTTON_CONFIRM_LABEL;
      button.setAttribute('aria-label', BUTTON_CONFIRM_LABEL);
      timer = window.setTimeout(() => reset(button), BUTTON_CONFIRM_WINDOW_MS);
      return;
    }
    reset(button);
    chatAct(panel, 'nouvelle');
  };
  return button;
}

/**
 * The conversation view: compact single-row header, messages, field.
 * @param {ChatPanel} panel
 */
function chatBuildConversation(panel) {
  const time = String(briefs[dayIndex].genere_a || '').substring(
    RK_ISO_HOURS_START_INDEX,
    RK_ISO_MINUTES_END_INDEX
  );
  const cardButton = rkButton('', {
    icon: 'notes',
    round: true,
    ariaLabel: 'Fiche mémoire',
    onClick: () => chatShowCard(panel),
  });
  cardButton.classList.add('cx-icon-btn');
  cardButton.title = 'Fiche mémoire';
  const view = panel.conversation;
  view.appendChild(
    chatHeader({
      title: CHAT_SECTIONS[panel.section],
      subtitle: 'Chiffres de ' + rkShortDate(time, 'heure') + ' · ta fiche',
      actions: [cardButton, panel.restart],
    })
  );
  view.appendChild(panel.list);
  view.appendChild(panel.note);
  view.appendChild(chatComposer(panel));
}

/**
 * Follows the visible part of the screen on a phone: iOS does not shrink a fixed panel when its
 * keyboard opens, which would hide the message field.
 */
function chatFitViewport() {
  const viewport = window.visualViewport;
  if (!chatPanel || !viewport) return;
  chatPanel.root.style.setProperty('--cx-top', viewport.offsetTop + 'px');
  chatPanel.root.style.setProperty('--cx-height', viewport.height + 'px');
  const hiddenHeight = document.documentElement.clientHeight - viewport.height;
  chatPanel.root.classList.toggle('cx-typing', hiddenHeight > CHAT_KEYBOARD_MIN_PX);
}

/**
 * Closes on Escape, unless a sheet is open over the panel.
 * @param {KeyboardEvent} event
 */
function chatOnKey(event) {
  if (event.key === 'Escape' && !document.getElementById('rk-lecteur')) chatClose();
}

/** Reads the conversation again when the page comes back to the front. */
function chatOnReturn() {
  const panel = chatPanel;
  if (!document.hidden && panel) chatRead(panel.section).then((reply) => chatApply(panel, reply));
}

/**
 * Opens the panel of a section, in place of the one already open.
 * @param {string} section
 */
function chatOpen(section) {
  chatClose();
  const root = el('aside', 'cx');
  root.setAttribute('aria-label', 'Discussion ' + CHAT_SECTIONS[section]);
  /** @type {ChatPanel} */
  const panel = {
    section,
    root,
    conversation: el('div', 'cx-view'),
    list: el('div', 'cx-list'),
    note: el('p', 'cx-note'),
    field: el('textarea'),
    sendButton: rkButton('', {
      primary: true,
      round: true,
      icon: 'send',
      ariaLabel: 'Envoyer',
      onClick: () => chatSend(panel),
    }),
    stopButton: rkButton('', {
      round: true,
      icon: 'stop',
      ariaLabel: 'Arrêter',
      onClick: () => chatAct(panel, 'arreter'),
    }),
    restart: el('button'),
    state: null,
    timer: 0,
    drawn: false,
    drafts: {},
  };
  panel.restart = chatRestartButton(panel);
  panel.restart.hidden = true;
  panel.sendButton.classList.add('cx-send');
  panel.sendButton.title = 'Envoyer';
  panel.stopButton.classList.add('cx-stop');
  panel.stopButton.title = 'Arrêter';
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

/** Closes the panel; an answer being written goes on without it. */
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

/**
 * Puts the entry of the section on screen: a bubble pictogram in the top bar on every width,
 * before what waits for the owner, so that no line of its own pushes the section down. An open
 * panel follows the section, or closes where there is none.
 * @param {string|null} section - null in the reading view
 */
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
  const inBar = el('button', 'rk-pil cx-open cx-open-bar');
  inBar.type = 'button';
  inBar.setAttribute('aria-label', 'Pose une question');
  inBar.title = 'Pose une question';
  inBar.appendChild(createIcon('tk-bulle'));
  inBar.onclick = () => chatOpen(section);
  const filters = document.querySelector('#rk-barre .rk-filtres');
  filters?.insertBefore(inBar, filters.querySelector('.tk-pil, .rk-batt, .rk-moi-w'));
}
