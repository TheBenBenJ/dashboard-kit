const MUSIC_APPLE_TV_VALUE = '__atv';
const MUSIC_APPLE_TV_NAME = 'Apple TV';
const MUSIC_DEVICE_STORAGE_KEY = 'rk-mq-appareil';
const MUSIC_CHOICE_HOLDS_MS = 6000;
const MUSIC_DEVICE_KINDS = {
  Computer: { icon: 'mac', label: 'Ordinateur' },
  Smartphone: { icon: 'telephone', label: 'Téléphone' },
  Tablet: { icon: 'telephone', label: 'Tablette' },
  Speaker: { icon: 'enceinte', label: 'Enceinte' },
  CastAudio: { icon: 'enceinte', label: 'Enceinte' },
};
const MUSIC_DEVICE_TV_KIND = { icon: 'tv', label: 'Télévision' };
function musicTargetsAppleTv() {
  return MUSIC_STATE.device === MUSIC_APPLE_TV_VALUE;
}
function musicTargetDevice() {
  return musicTargetsAppleTv() ? undefined : MUSIC_STATE.device || undefined;
}
function musicStoredDevice() {
  try {
    return localStorage.getItem(MUSIC_DEVICE_STORAGE_KEY) || null;
  } catch {
    return null;
  }
}
function musicSelectDevice(device) {
  MUSIC_STATE.device = device;
  MUSIC_STATE.chosenAt = Date.now();
  try {
    localStorage.setItem(MUSIC_DEVICE_STORAGE_KEY, device);
  } catch {
  }
}
function musicSay(text) {
  if (MUSIC_STATE.say) MUSIC_STATE.say(text);
}
function musicPlayOnAppleTv(content) {
  MUSIC_STATE.openingContent = content;
  if (MUSIC_STATE.opening) return MUSIC_STATE.opening;
  MUSIC_STATE.opening = musicPostAction('command', { action: 'apple_tv' })
    .then((opened) => {
      if (!opened.ok) return opened;
      musicSay('Connexion à l’Apple TV…');
      return musicPostAction('command', {
        ...MUSIC_STATE.openingContent,
        action: 'apple_tv_lire',
        avant: opened.avant || [],
      });
    })
    .then((answer) => {
      MUSIC_STATE.opening = null;
      musicSay(answer.ok ? '' : answer.erreur || 'Refusé');
      if (answer.ok) document.dispatchEvent(new Event('mq-lecture'));
      return answer;
    });
  musicSay('Ouverture de Spotify sur l’Apple TV…');
  return MUSIC_STATE.opening;
}
function musicFollowDevice(player) {
  const { current, devices } = player;
  if (MUSIC_STATE.opening || Date.now() - MUSIC_STATE.chosenAt < MUSIC_CHOICE_HOLDS_MS) return;
  if (current.joue && current.appareil_id) {
    MUSIC_STATE.device = current.appareil_apple_tv ? MUSIC_APPLE_TV_VALUE : current.appareil_id;
    return;
  }
  if (musicTargetsAppleTv() || devices.some((device) => device.id === MUSIC_STATE.device)) return;
  const fallback = devices.find((device) => device.actif) || devices[0];
  if (!fallback) return;
  MUSIC_STATE.device = fallback.apple_tv ? MUSIC_APPLE_TV_VALUE : fallback.id;
}
function musicDeviceKind(device) {
  return (device && MUSIC_DEVICE_KINDS[device.type]) || MUSIC_DEVICE_TV_KIND;
}
function musicPaintDevice(player) {
  const { deviceButton, devices, current } = player;
  const device = devices.find((other) => other.id === MUSIC_STATE.device);
  const name = musicTargetsAppleTv()
    ? MUSIC_APPLE_TV_NAME
    : (device && device.nom) || (current && current.appareil) || 'Choisir un appareil';
  if (deviceButton.dataset.nom === name) return;
  deviceButton.dataset.nom = name;
  deviceButton.textContent = '';
  deviceButton.appendChild(createIcon(musicDeviceKind(device).icon));
  deviceButton.appendChild(el('span', null, name));
  deviceButton.appendChild(createIcon('chevron'));
  deviceButton.setAttribute('aria-label', 'Appareil : ' + name + ', changer');
}
function musicDeviceChoices(devices, current) {
  const playingId = current && current.joue ? current.appareil_id : null;
  const appleTv = devices.find((device) => device.apple_tv);
  const others = devices.filter((device) => !device.apple_tv);
  const note = (device, rest) => (device && device.id === playingId ? 'En lecture ici' : rest);
  return [
    {
      value: MUSIC_APPLE_TV_VALUE,
      name: MUSIC_APPLE_TV_NAME,
      icon: 'tv',
      note: note(appleTv, 'Ouvre Spotify et lance la musique'),
    },
    ...others.map((device) => ({
      value: device.id,
      name: device.nom,
      icon: musicDeviceKind(device).icon,
      note: note(device, musicDeviceKind(device).label),
    })),
  ];
}
function musicMoveTo(player, value) {
  musicSelectDevice(value);
  musicPaintDevice(player);
  player.statusEl.textContent = '';
  const idle = !(player.current && player.current.actif);
  const content = idle && player.likes.length ? { uris: player.likes.map(({ uri }) => uri) } : {};
  const request =
    content.uris || musicTargetsAppleTv()
      ? musicStartPlayback(content)
      : musicPostAction('command', { action: 'transferer', appareil: value });
  return request.then((answer) => {
    if (!answer.ok) player.statusEl.textContent = answer.erreur || 'Refusé';
    musicReadAfterCommand(player, true);
    return answer;
  });
}
function musicOpenDevices(player) {
  rkOpenSheetModal({
    title: 'Écouter sur',
    fill(area, dismiss) {
      const host = el('div');
      const draw = () => {
        host.replaceChildren(
          rkChoiceList(
            musicDeviceChoices(player.devices, player.current).map((choice) => ({
              picture: choice.icon,
              title: choice.name,
              subtitle: choice.note,
              selected: choice.value === MUSIC_STATE.device,
              onSelect: () => {
                dismiss();
                musicMoveTo(player, choice.value);
              },
            })),
            { label: 'Écouter sur' }
          )
        );
      };
      draw();
      area.appendChild(host);
      musicRefreshPlayer(player, true, draw);
    },
  });
}
