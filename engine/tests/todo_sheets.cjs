/* Exercise the « À faire » sheets (05b-todo-sheets.js) offline: files to tidy, Outlook mails. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag, className = '', text = '') {
    this.tag = tag;
    this.className = className || '';
    this.textContent = text || '';
    this.children = [];
    this.isConnected = true;
    this.classList = { add: (name) => { this.className += ' ' + name; } };
  }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { this.children.push(...children); }
  prepend(child) { this.children.unshift(child); }
  setAttribute() {}
}
const opened = [];
const posted = [];
let reply = { ok: true, etat: 'fait' };
let isClosed = false;
const context = {
  SYNC_ENABLED: true,
  navigator: { userAgent: 'test', maxTouchPoints: 0 },
  document: { createDocumentFragment: () => new Element('fragment'), createTextNode: (t) => t },
  el: (tag, cls, text) => new Element(tag, cls, text),
  createIcon: (name) => new Element('i', 'ico ' + name),
  rkStatusBadge: (text) => text,
  rkButton: (label, options) => ({ label, ...options }),
  rkMoreRow: (options) => ({ row: options }),
  rkListRow: (options) => Object.assign(new Element('li'), { options }),
  rkOpenSheetModal: (options) => {
    const area = new Element('div');
    options.fill(area);
    const footer = options.footer && options.footer(() => { isClosed = true; });
    opened.push({ ...options, area, actions: footer ? footer.children : [] });
  },
  rkOpenReconnectSheet: () => {},
  fetch: (url, request) => {
    posted.push([url, JSON.parse(request.body)]);
    return reply ? Promise.resolve({ json: () => Promise.resolve(reply) }) : Promise.reject(new Error());
  },
};
vm.createContext(context);
vm.runInContext(
  fs.readFileSync('src/js/blocks/05b-todo-sheets.js', 'utf8') + '\nthis.open = openTodoModal;', context);

const mail = (key, folder, verdict) => ({
  key, folder, verdict, subject: 'Objet ' + key, sender: 'a@b.fr', since: 'jeu. 24 déc.', confidence: 0.85 });
const group = (...mails) => ({ title: 'T', action: 'Regarde.', why: 'Pourquoi.', link: 'https://o', mails });
const tile = (...groups) => ({ titre: 'x', fiche: { kind: 'outlook', groups } });
const last = () => opened[opened.length - 1];
const texts = (sheet) => sheet.area.children.map((c) => c.textContent).filter(Boolean);
const labels = (sheet) => sheet.actions.map((b) => (b.primary ? '*' : '') + b.label);

(async () => {
  /* One mail: its own sheet, the likely answer is the full button, deleting is confirmed. */
  const one = tile(group(mail('Junk:1', 'junk', 'douteux')));
  context.open(one);
  assert.equal(last().title, 'Objet Junk:1');
  assert.equal(last().subtitle, 'a@b.fr · jeu.\u00a024\u00a0déc.');
  assert.deepEqual(texts(last()), ['Regarde.', 'Pourquoi.']);
  assert.deepEqual(labels(last()),
    ['Ouvrir dans Outlook', 'Remettre dans la boîte de réception', '*Supprimer']);
  assert.equal(last().actions[2].confirm, true);
  context.open(tile(group(mail('INBOX:1', 'inbox', 'legitime'))));
  assert.deepEqual(labels(last()), ['Ouvrir dans Outlook', '*Envoyer dans Gmail', 'Supprimer']);
  context.open(tile(group(mail('Junk:2', 'junk', ''))));
  assert.ok(labels(last()).every((label) => label[0] !== '*'), 'no answer without a verdict');

  /* Off the live server there is nothing to decide with: only the link. */
  const bare = mail('', 'junk', 'spam');
  context.open(tile(group(bare)));
  assert.deepEqual(labels(last()), ['*Ouvrir dans Outlook']);

  /* A refusal is read in the sheet, which stays; the mail stays listed. */
  context.open(one);
  const sheet = last();
  for (const [answer, words] of [
    [{ ok: false, erreur: 'Rien n’a bougé : x' }, 'Rien n’a bougé : x'],
    [{ ok: true, etat: 'attente' }, 'C’est noté : le tri s’en charge à son prochain passage.'],
    [null, 'Serveur injoignable, réessaie.'],
  ]) {
    reply = answer;
    await sheet.actions[2].onClick();
    assert.equal(texts(sheet).at(-1), words);
    assert.equal(one.fiche.groups.length, 1);
    assert.equal(isClosed, false);
  }
  reply = { ok: true, etat: 'fait' };
  await sheet.actions[2].onClick();
  assert.deepEqual(posted.at(-1), ['/outlook-decision', { cle: 'Junk:1', decision: 'supprimer' }]);
  assert.equal(isClosed, true, 'the last mail decided closes the sheet');
  assert.equal(one.fiche.groups.length, 0);

  /* Several mails: one list per folder, no advice; a mail opens over the list, then leaves it. */
  const many = tile(
    group(mail('Junk:3', 'junk', 'legitime')), group(mail('Junk:4', 'junk', 'spam')),
    group(mail('INBOX:5', 'inbox', 'spam')));
  context.open(many);
  assert.equal(last().title, '3 mails à vérifier');
  assert.equal(last().subtitle, 'Outlook');
  assert.deepEqual(texts(last()), ['Courrier indésirable', 'Boîte de réception']);
  const rows = last().area.children.filter((c) => c.tag === 'ul').map((ul) => ul.children);
  assert.deepEqual(rows.map((list) => list.length), [2, 1]);
  assert.equal(rows[0][0].options.trailing, 'Légitime');
  rows[1][0].options.onOpen();
  assert.equal(last().nested, true);
  await last().actions[2].onClick();
  assert.equal(last().title, '2 mails à vérifier');
  assert.equal(last().subtitle, 'Outlook · Courrier indésirable');
  assert.deepEqual(texts(last()), []);

  /* Files: one list per problem, the advice in the sheet of a folder. */
  context.open({ titre: '3 fichiers à ranger', fiche: { kind: 'files', groups: [
    { title: 'En vrac', action: 'Range-les.', folders: [{ label: 'Docs', count: 2, files: [] }] },
    { title: 'Mal nommés', action: 'Renomme.', files: [{ name: 'a.pdf', folder: 'Docs' }] },
  ] } });
  assert.deepEqual(texts(last()), ['En vrac', 'Mal nommés']);
  const folder = new Element('div');
  last().area.children[1].children[0].row.fill(folder);
  assert.equal(folder.children[0].children[0].textContent, 'Range-les.');
})().catch((error) => { console.error(error); process.exit(1); });
