const CAR_COMMAND_REFRESH_DELAY_MS = 8000;
const CAR_COMMAND_RESET_MS = 2500;
const CAR_CONFIRM_WINDOW_MS = 4000;
const CAR_DEFAULT_CHARGE_TIME = '22:30';
function carSendCommand(context, { request, button, say, onError }) {
  const { line, refresh } = context;
  const fail = (message) => {
    line.textContent = message;
    say('Échec');
    if (onError) onError();
  };
  button.disabled = true;
  say('Envoi…');
  return fetch('/car', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })
    .then((response) => response.json())
    .then((result) => {
      if (!result.ok) {
        fail(result.erreur || 'La commande n’a pas abouti.');
        return;
      }
      line.textContent = 'Commande envoyée à la voiture, l’état suit dans quelques secondes.';
      say('Envoyé');
      clearTimeout(refresh.timer);
      refresh.timer = setTimeout(carLoadState, CAR_COMMAND_REFRESH_DELAY_MS);
    })
    .catch(() => {
      fail('Serveur injoignable, réessaie.');
    })
    .then(() => {
      setTimeout(() => {
        button.disabled = false;
        say(null);
      }, CAR_COMMAND_RESET_MS);
    });
}
function carBuildTile({ picto, tone, title, line, label, on, onPress }) {
  const { card, line: lineEl } = homeBuildTile({ picto, tone, title, line });
  const button = homeLaunchButton(label);
  const tile = {
    card,
    button,
    say: (text) => {
      lineEl.textContent = text == null ? line : text;
    },
  };
  card.classList.toggle('on', !!on);
  button.onclick = () => {
    onPress(tile);
  };
  card.appendChild(button);
  return tile;
}
function carBuildActionTile(context, { action, confirm }, look) {
  let armedTimer = null;
  const onPress = ({ button, say }) => {
    if (confirm && !armedTimer) {
      say(confirm);
      armedTimer = setTimeout(() => {
        armedTimer = null;
        say(null);
      }, CAR_CONFIRM_WINDOW_MS);
      return;
    }
    clearTimeout(armedTimer);
    armedTimer = null;
    carSendCommand(context, { request: { action }, button, say });
  };
  return carBuildTile({ ...look, onPress }).card;
}
function carBuildDoorsTiles(context, state) {
  const doors = carDoorsSummary(state);
  const lock = { action: 'verrouiller' };
  const unlock = { action: 'deverrouiller', confirm: 'Déverrouiller ?' };
  const look = { picto: 'vt-cadenas', tone: 'son', title: 'Portes' };
  if (doors === 'Verrouillée')
    return [
      carBuildActionTile(context, unlock, {
        ...look,
        line: 'Verrouillées',
        label: 'Déverrouiller les portes',
        on: true,
      }),
    ];
  const lockLook = { ...look, line: 'Verrouiller', label: 'Verrouiller les portes' };
  if (doors) return [carBuildActionTile(context, lock, { ...lockLook, line: 'Déverrouillées' })];
  return [
    carBuildActionTile(context, lock, lockLook),
    carBuildActionTile(context, unlock, {
      ...look,
      line: 'Déverrouiller',
      label: 'Déverrouiller les portes',
    }),
  ];
}
function carBuildClimateTile(context, state) {
  const isOn = state.clim === 'Enabled';
  return carBuildTile({
    picto: 'vt-clim',
    tone: 'ciel',
    title: 'Climatisation',
    line: isOn ? 'En marche' : 'Arrêtée',
    label: isOn ? 'Arrêter la climatisation' : 'Lancer la climatisation',
    on: isOn,
    onPress: ({ card, button, say }) => {
      card.classList.toggle('on', !isOn);
      carSendCommand(context, {
        request: { action: isOn ? 'clim_off' : 'clim_on' },
        button,
        say,
        onError: () => {
          card.classList.toggle('on', isOn);
        },
      });
    },
  }).card;
}
function carBuildChargeTile(context, state) {
  const isCharging = state.charge === 'InProgress';
  const remaining = isCharging ? carFormatDuration(state.charge_reste) : null;
  return carBuildActionTile(
    context,
    { action: isCharging ? 'charge_off' : 'charge_on' },
    {
      picto: 'rk-eclair',
      tone: 'vert',
      title: 'Charge',
      line: remaining ? 'Encore ' + remaining : carChargeSummary(state),
      label: isCharging ? 'Arrêter la charge' : 'Lancer la charge',
      on: isCharging,
    }
  );
}
function openCarDelayedChargeModal(context, time) {
  const input = el('input');
  const note = el('p', 'note');
  input.type = 'time';
  input.value = time || CAR_DEFAULT_CHARGE_TIME;
  const send = (button) => {
    const [hour, minute] = input.value.split(':').map(Number);
    if (Number.isNaN(hour) || Number.isNaN(minute)) return;
    carSendCommand(
      { ...context, line: note },
      {
        request: { action: 'heure_charge', heure: hour, minute },
        button,
        say: (text) => {
          button.textContent = text || 'Régler';
        },
      }
    );
  };
  rkOpenSheetModal({
    title: 'Charge différée',
    subtitle: 'Voiture',
    footer: rkButton('Régler', { primary: true, onClick: send }),
    fill: (body) => {
      const form = el('div', 'vt-form');
      const label = el('label');
      label.appendChild(el('span', null, 'Début de la charge'));
      label.appendChild(input);
      form.appendChild(label);
      form.appendChild(note);
      body.appendChild(form);
    },
  });
}
function carBuildDelayedChargeTile(context, state) {
  const time = carFormatTime(state.charge_heure);
  return carBuildTile({
    picto: 'rk-horloge',
    tone: 'nuit',
    title: 'Charge différée',
    line: time ? time.replace(':', ' h ') : 'Choisir l’heure',
    label: 'Régler l’heure de la charge',
    onPress: () => {
      openCarDelayedChargeModal(context, time);
    },
  }).card;
}
function carBuildCommandTiles(context, state) {
  const tiles = el('div', 'maison-accs vt-tuiles');
  [
    ...carBuildDoorsTiles(context, state),
    carBuildClimateTile(context, state),
    carBuildChargeTile(context, state),
    carBuildDelayedChargeTile(context, state),
    carBuildActionTile(
      context,
      { action: 'feux' },
      {
        picto: 'sun',
        tone: 'lampe',
        title: 'Phares',
        line: 'Appel de phares',
        label: 'Faire un appel de phares',
      }
    ),
    carBuildActionTile(
      context,
      { action: 'klaxon', confirm: 'Klaxonner ?' },
      { picto: 'vt-signal', tone: 'feu', title: 'Klaxon', line: 'Faire sonner', label: 'Klaxonner' }
    ),
  ].forEach((tile) => {
    tiles.appendChild(tile);
  });
  return tiles;
}
function carBuildWakeButton(context) {
  return rkButton('Actualiser', {
    onClick: (button) => {
      carSendCommand(context, {
        request: { action: 'reveil' },
        button,
        say: (text) => {
          button.textContent = text || 'Actualiser';
        },
      });
    },
  });
}
function carFillTop(page, data, { name, refresh }) {
  const canSend = data.connexion === 'ok' && !!data.commandes;
  if (!canSend) {
    page.appendChild(carBuildHero(data, { name }));
    return;
  }
  const line = el('p', 'note vt-retour');
  line.setAttribute('role', 'status');
  const context = { line, refresh };
  page.appendChild(carBuildHero(data, { name, action: carBuildWakeButton(context) }));
  page.appendChild(carBuildCommandTiles(context, data.etat || {}));
  page.appendChild(line);
}
function renderCarCommandsBlock(block) {
  const refresh = { timer: null };
  return carCreateBlock(
    'vt-page vt-remote',
    (page, data) => {
      page.classList.remove('carte');
      carFillTop(page, data, { name: block.titre || 'Voiture', refresh });
    },
    { explains: true, guess: [{ cards: [[4]] }, { tiles: 6, perRow: 3 }] }
  );
}
