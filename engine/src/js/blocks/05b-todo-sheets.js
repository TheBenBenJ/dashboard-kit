const TODO_IOS_LINKS =
  /iP(hone|ad|od)/.test(navigator.userAgent) ||
  (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
const TODO_DECISIONS = {
  archiver: 'À archiver',
  garder: 'À garder',
  supprimer: 'À supprimer',
};
const TODO_VERDICTS = {
  legitime: { label: 'Légitime', tone: 'vert' },
  douteux: { label: 'Douteux', tone: 'ambre' },
  spam: { label: 'Spam', tone: 'rouge' },
  refuse: { label: 'Refusé par Gmail', tone: '' },
  '': { label: 'Sans avis', tone: '' },
};
const TODO_DRIVE_INFO = 'https://www.gstatic.com/images/branding/product/2x/drive_2020q4_48dp.png';
const TODO_MAIL_PLACES = {
  junk: { label: 'Courrier indésirable', keep: 'Remettre dans la boîte de réception' },
  inbox: { label: 'Boîte de réception', keep: 'Envoyer dans Gmail' },
};
const TODO_KEPT_VERDICTS = ['legitime', 'refuse'];
const TODO_DECISION_WAITS = 'C’est noté : le tri s’en charge à son prochain passage.';
const TODO_DECISION_UNREACHABLE = 'Serveur injoignable, réessaie.';
function openTodoModal(tile) {
  if (tile.fiche.kind === 'files') openTodoFilesModal(tile);
  else if (tile.fiche.kind === 'outlook') openTodoOutlookModal(tile);
  else if (tile.fiche.kind === 'reconnexion')
    rkOpenReconnectSheet({ key: tile.fiche.cle, title: tile.titre });
}
function openTodoItem(url) {
  if (/^shareddocuments:/.test(url)) location.href = url;
  else window.open(url, '_blank', 'noopener');
}
function todoKeepFrenchSpaces(text) {
  return String(text)
    .replace(/ ([:;!?»])/g, '\u00a0$1')
    .replace(/« /g, '«\u00a0');
}
function todoModalLinks(links) {
  const docs = el('div', 'rk-docs');
  links.forEach((link) => {
    if (!link || !link.url) return;
    const anchor = el('a');
    const { picture, logo } = rkRowPicture(link.marque, link.ico || 'papiers');
    const icon = el('i', logo ? 'rk-a-logo' : null);
    icon.appendChild(logo ? picture : createIcon(picture));
    anchor.appendChild(icon);
    anchor.appendChild(document.createTextNode(link.lib));
    anchor.href = link.url;
    if (/^https?:/.test(link.url)) {
      anchor.target = '_blank';
      anchor.rel = 'noopener';
    }
    docs.appendChild(anchor);
  });
  return docs.children.length ? docs : null;
}
function todoFileRow(file) {
  const openTarget = file.open || (TODO_IOS_LINKS && file.files_app) || null;
  const right = [];
  if (file.decision) right.push(rkStatusBadge(TODO_DECISIONS[file.decision] || file.decision));
  if (TODO_IOS_LINKS && file.files_app && file.open) {
    const anchor = el('a', 'rk-lien');
    anchor.href = file.files_app;
    anchor.title = 'Ouvrir son dossier dans Fichiers';
    anchor.setAttribute('aria-label', anchor.title);
    anchor.appendChild(createIcon('papiers'));
    anchor.onclick = (event) => {
      event.stopPropagation();
    };
    right.push(anchor);
  }
  return rkListRow({
    picture: file.folder_item ? 'papiers' : 'fichier',
    title: file.name,
    subtitle: [file.folder, file.why, file.meta, file.reason].filter(Boolean).join(' · '),
    trailing: right,
    onOpen: openTarget
      ? () => {
          openTodoItem(openTarget);
        }
      : null,
  });
}
function todoBuildFolder(folder, action) {
  const content = el('div', 'af-fiche');
  const advice = folder.info || action;
  if (advice) content.appendChild(el('p', 'af-info', todoKeepFrenchSpaces(advice)));
  const links = todoModalLinks([
    TODO_IOS_LINKS && folder.files_app
      ? { lib: 'Ouvrir dans Fichiers', url: folder.files_app }
      : null,
    folder.drive
      ? { lib: 'Ouvrir dans le Drive', url: folder.drive, marque: TODO_DRIVE_INFO }
      : null,
  ]);
  if (links) content.appendChild(links);
  const list = el('ul', 'rk-liste rk-jl');
  list.append(...folder.files.map(todoFileRow));
  content.appendChild(list);
  return rkMoreRow({
    label: folder.label,
    value: String(folder.count),
    title: folder.label,
    fill: (area) => area.appendChild(content),
  });
}
function todoAddList(body, title, rows) {
  if (title) body.appendChild(el('h3', 'rk-f-jour', title));
  const list = el('ul', 'rk-liste rk-jl');
  list.append(...rows);
  body.appendChild(list);
}
function openTodoFilesModal(tile) {
  const sheet = tile.fiche;
  rkOpenSheetModal({
    title: tile.titre,
    subtitle: 'Fichiers',
    halo: 'rappels',
    fill: (body) => {
      body.classList.add('af-fiche');
      if (sheet.dated) body.appendChild(el('p', 'note', sheet.dated));
      (sheet.groups || []).forEach((group) => {
        const rows = group.folders
          ? group.folders.map((folder) => todoBuildFolder(folder, group.action))
          : (group.files || []).map(todoFileRow);
        todoAddList(body, group.title, rows);
      });
    },
  });
}
function todoMails(sheet) {
  return (sheet.groups || []).flatMap((group) => group.mails.map((mail) => ({ mail, group })));
}
function todoMailOrigin(mail) {
  const since = mail.since && mail.since.replace(/ /g, '\u00a0');
  return [mail.sender, since].filter(Boolean).join(' · ');
}
function todoMailPicture() {
  const tile = el('i', 'rk-li-pic');
  tile.appendChild(createIcon('mail'));
  return tile;
}
function todoSendDecision(mail, decision) {
  return fetch('/outlook-decision', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cle: mail.key, decision }),
  })
    .then((response) => response.json())
    .then((reply) => ({
      isDone: reply.ok && reply.etat !== 'attente',
      message: reply.ok ? TODO_DECISION_WAITS : reply.erreur || TODO_DECISION_UNREACHABLE,
    }))
    .catch(() => ({ isDone: false, message: TODO_DECISION_UNREACHABLE }));
}
function todoDropMail(sheet, mail) {
  sheet.groups.forEach((group) => {
    group.mails = group.mails.filter((other) => other !== mail);
  });
  sheet.groups = sheet.groups.filter((group) => group.mails.length);
}
function todoMailActions({ mail, group, decide }) {
  const actions = document.createDocumentFragment();
  const canDecide = SYNC_ENABLED && !!mail.key;
  actions.appendChild(
    rkButton('Ouvrir dans Outlook', { href: group.link, target: '_blank', primary: !canDecide })
  );
  if (!canDecide) return actions;
  const isKept = TODO_KEPT_VERDICTS.includes(mail.verdict);
  actions.appendChild(
    rkButton(TODO_MAIL_PLACES[mail.folder].keep, {
      primary: isKept,
      onClick: () => decide('garder'),
    })
  );
  actions.appendChild(
    rkButton('Supprimer', {
      primary: !isKept && !!mail.verdict,
      confirm: true,
      onClick: () => decide('supprimer'),
    })
  );
  return actions;
}
function openTodoMailModal({ tile, mail, group, nested }) {
  const status = el('p', 'note af-status');
  status.setAttribute('role', 'status');
  const decide = (dismiss) => (decision) => {
    status.textContent = '';
    return todoSendDecision(mail, decision).then(({ isDone, message }) => {
      if (!isDone) {
        status.textContent = message;
        return;
      }
      todoDropMail(tile.fiche, mail);
      if (!status.isConnected) return;
      if (todoMails(tile.fiche).length) openTodoOutlookModal(tile);
      else dismiss();
    });
  };
  rkOpenSheetModal({
    title: mail.subject || '(sans objet)',
    subtitle: todoMailOrigin(mail),
    picture: nested ? undefined : todoMailPicture(),
    halo: 'rappels',
    nested,
    footer: (dismiss) => todoMailActions({ mail, group, decide: decide(dismiss) }),
    fill: (body) => {
      if (tile.fiche.dated) body.appendChild(el('p', 'note', tile.fiche.dated));
      body.appendChild(el('p', 'rk-f-lead', todoKeepFrenchSpaces(group.action)));
      if (group.why) body.appendChild(el('p', null, todoKeepFrenchSpaces(group.why)));
      body.appendChild(status);
    },
  });
}
function todoBuildMailRow({ tile, mail, group }) {
  const verdict = TODO_VERDICTS[mail.verdict] || { label: mail.verdict, tone: '' };
  const row = rkListRow({
    title: mail.subject || '(sans objet)',
    subtitle: todoMailOrigin(mail),
    trailing: rkStatusBadge(verdict.label, verdict.tone || null),
    onOpen: () => openTodoMailModal({ tile, mail, group, nested: true }),
  });
  row.prepend(todoMailPicture());
  return row;
}
function openTodoOutlookModal(tile) {
  const sheet = tile.fiche;
  const mails = todoMails(sheet);
  if (mails.length === 1 && !sheet.more) {
    openTodoMailModal({ tile, ...mails[0], nested: false });
    return;
  }
  const places = Object.keys(TODO_MAIL_PLACES).filter((folder) =>
    mails.some(({ mail }) => mail.folder === folder)
  );
  const isOnePlace = places.length === 1;
  rkOpenSheetModal({
    title: mails.length > 1 ? mails.length + ' mails à vérifier' : 'Mails à vérifier',
    subtitle: isOnePlace ? 'Outlook · ' + TODO_MAIL_PLACES[places[0]].label : 'Outlook',
    halo: 'rappels',
    fill: (body) => {
      if (sheet.dated) body.appendChild(el('p', 'note', sheet.dated));
      places.forEach((folder) => {
        const rows = mails
          .filter(({ mail }) => mail.folder === folder)
          .map(({ mail, group }) => todoBuildMailRow({ tile, mail, group }));
        todoAddList(body, isOnePlace ? '' : TODO_MAIL_PLACES[folder].label, rows);
      });
      if (sheet.more) body.appendChild(el('p', 'note', sheet.more));
    },
  });
}
