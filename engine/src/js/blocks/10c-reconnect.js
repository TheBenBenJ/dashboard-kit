const RECONNECT_COPY_FEEDBACK_MS = 2000;
const RK_RECONNECTIONS = {
  voiture: {
    title: 'Reconnecter la voiture',
    subtitle: 'Compte MyPeugeot',
    steps: [
      {
        text: 'Sur le Mac, dans le Terminal, ouvre le tunnel vers le serveur :',
        command: 'ssh -L 5051:127.0.0.1:5051 ' + RK_OWNER.serveur.ssh,
      },
      {
        text: 'Laisse le Terminal ouvert, puis ouvre la connexion sur le Mac :',
        link: { label: 'Ouvrir la connexion', url: 'http://127.0.0.1:5051/config' },
      },
      {
        text:
          'Connecte le compte MyPeugeot. Le code de redirection expire en une minute : colle-le ' +
          'tout de suite, puis le code reçu par SMS et le code PIN de l’appli.',
      },
    ],
  },
  icloud: {
    title: 'Reconnecter iCloud',
    subtitle: 'Dossier iCloud du serveur',
    steps: [
      {
        text: 'Sur le Mac, dans le Terminal :',
        command: 'ssh -t ' + RK_OWNER.serveur.ssh + ' sudo icloud-reconnect',
      },
      {
        text:
          'Tape l’identifiant Apple, le mot de passe puis le code reçu. Ne relance pas en boucle : ' +
          'des échecs répétés peuvent bloquer le compte Apple.',
      },
    ],
  },
  outlook: {
    title: 'Reconnecter Outlook',
    subtitle: 'Passage horaire Outlook',
    steps: [{ text: 'Demande à l’agent cloud :', command: 'reconnecte mon compte Outlook' }],
  },
};
const RK_RECONNECT_ISSUES = { 'monitor:icloud-reconnect': 'icloud' };
function rkReconnectKeyOf(issueId) {
  const id = String(issueId || '');
  if (Object.prototype.hasOwnProperty.call(RK_RECONNECT_ISSUES, id)) return RK_RECONNECT_ISSUES[id];
  const match = /^grant:([a-z0-9-]+)$/.exec(id);
  return match ? match[1] : '';
}
function rkReconnectProcedure(request) {
  const known = RK_RECONNECTIONS[request.key];
  if (known) return known;
  return {
    title: request.title || 'Se reconnecter',
    subtitle: 'Reconnexion',
    steps: [{ text: request.todo || 'Voir docs/operations.md du serveur.' }],
  };
}
function rkReconnectCopy(button, text) {
  const showPrompt = () => window.prompt('À copier', text);
  if (!navigator.clipboard) {
    showPrompt();
    return;
  }
  const label = button.textContent;
  navigator.clipboard.writeText(text).then(() => {
    button.textContent = 'Copié ✓';
    setTimeout(() => {
      button.textContent = label;
    }, RECONNECT_COPY_FEEDBACK_MS);
  }, showPrompt);
}
function rkReconnectCommand(command) {
  const line = el('div', 'rk-reco-cmd');
  line.appendChild(el('code', null, command));
  const copy = rkButton('Copier', {
    mini: true,
    onClick: () => rkReconnectCopy(copy, command),
  });
  line.appendChild(copy);
  return line;
}
function rkReconnectStep(step, number) {
  const item = el('li', 'rk-reco-etape');
  if (number) item.appendChild(el('span', 'rk-reco-n', String(number)));
  const content = item.appendChild(el('div', 'rk-reco-c'));
  content.appendChild(el('p', null, step.text));
  if (step.command) content.appendChild(rkReconnectCommand(step.command));
  if (step.link)
    content.appendChild(
      rkButton(step.link.label, { primary: true, href: step.link.url, target: '_blank' })
    );
  return item;
}
function rkOpenReconnectSheet(request) {
  const procedure = rkReconnectProcedure(request);
  const numbered = procedure.steps.length > 1;
  rkOpenSheetModal({
    title: procedure.title,
    subtitle: procedure.subtitle,
    fill: (body) => {
      const list = body.appendChild(el('ol', 'rk-reco'));
      procedure.steps.forEach((step, index) => {
        list.appendChild(rkReconnectStep(step, numbered ? index + 1 : 0));
      });
    },
  });
}
function rkReconnectButton(request) {
  return rkButton('Se reconnecter', {
    primary: true,
    onClick: (_button, event) => {
      if (event) event.stopPropagation();
      if (cloudLoginKnows(request.key)) cloudLoginOpenSheet(request.key);
      else rkOpenReconnectSheet(request);
    },
  });
}
