const CHAT_PROPOSALS = {
  tache: { title: 'Nouvelle tâche', button: 'Ajouter à mes tâches' },
  rendezvous: { title: 'Nouveau rendez-vous', button: 'Ajouter à mon agenda' },
  fiche: { title: 'À retenir dans ta fiche mémoire', button: 'Ajouter à ma fiche' },
  ticket: {
    title: 'Changement du Dashboard',
    button: 'En faire un ticket',
    note: 'Créé en brouillon. Les agents de code le lisent : rien de privé.',
  },
};
const CHAT_FIELDS = {
  titre: { label: 'Titre', type: 'text', max: 80 },
  jour: { label: 'Jour', type: 'date', max: 10 },
  debut: { label: 'Début', type: 'time', max: 5 },
  fin: { label: 'Fin', type: 'time', max: 5 },
  lieu: { label: 'Lieu', type: 'text', max: 200 },
  texte: { label: 'Texte', type: '', max: 4000 },
};
const CHAT_TEXT_ROWS_MIN = 3;
const CHAT_TEXT_ROWS_MAX = 12;
const CHAT_TEXT_LINE_CHARS = 42;
function chatTextRows(text) {
  const rows = text
    .split('\n')
    .reduce((total, line) => total + Math.max(1, Math.ceil(line.length / CHAT_TEXT_LINE_CHARS)), 0);
  return Math.min(CHAT_TEXT_ROWS_MAX, Math.max(CHAT_TEXT_ROWS_MIN, rows));
}
function chatProposalField(name, values) {
  const { label, type, max } = CHAT_FIELDS[name];
  const field = el('label', 'rk-ch cx-f-' + name);
  const caption = field.appendChild(el('span', 'rk-ch-l', label));
  const input = field.appendChild(el(type ? 'input' : 'textarea'));
  if (type) input.type = type;
  else input.rows = chatTextRows(values[name]);
  if (type === 'text' || !type) input.maxLength = max;
  input.value = values[name];
  const showDay = () => {
    const day = type === 'date' ? rkShortDate(input.value) : '';
    caption.textContent = day ? label + ' : ' + day : label;
  };
  input.oninput = () => {
    values[name] = input.value;
    showDay();
  };
  showDay();
  return field;
}
function chatProposal(panel, message, rank) {
  const { genre, champs } = message.propositions[rank];
  const { title, button, note } = CHAT_PROPOSALS[genre];
  const frame = el('div', 'cx-proposal');
  const done = message.validees[rank];
  if (done) {
    frame.appendChild(el('p', 'cx-done', chatKeepMarks(done)));
    return frame;
  }
  const key = message.id + rank;
  if (!panel.drafts[key]) panel.drafts[key] = { ...champs };
  const values = panel.drafts[key];
  frame.appendChild(el('h3', null, title));
  const fields = frame.appendChild(el('div', 'cx-fields'));
  Object.keys(champs).forEach((name) => {
    fields.appendChild(chatProposalField(name, values));
  });
  if (note) frame.appendChild(el('p', null, chatKeepMarks(note)));
  const validate = () =>
    chatAct(panel, 'valider', { id: message.id, numero: rank, champs: { ...values } });
  const foot = frame.appendChild(el('div', 'cx-proposal-foot'));
  foot.appendChild(rkButton(button, { primary: true, mini: true, onClick: validate }));
  return frame;
}
function chatProposals(panel, message) {
  return message.propositions.map((_proposal, rank) => chatProposal(panel, message, rank));
}
