/*
 * The car face of the stand: the music, the next trip and the car, in very large print and without
 * anything that moves by itself. No alert passes here.
 *
 * Declares: buildStandCar. Depends on 14-stand.js, 14a-stand-desk.js (the house) and
 * 14c-stand-rules.js.
 */
const STAND_CAR_POLL_MS = 300000;
/** A trip is only announced this long before. */
const STAND_TRIP_AHEAD_MS = 36 * 3600000;

/**
 * The like of the track on air, beside the three large buttons.
 * @param {object} player see musicBuildPlayer
 * @returns {{ button: HTMLButtonElement, sync: function(): void }}
 */
function standBuildLike(player) {
  const button = el('button', 'mq-key sk-like');
  button.type = 'button';
  button.appendChild(createIcon('aimer'));
  const liked = new Set();
  const shown = () => musicShownTrack(player.current || {}, player.likes);
  const sync = () => {
    const uri = shown()?.uri;
    const isLiked = liked.has(uri) || player.likes.some((track) => track.uri === uri);
    button.disabled = !uri || isLiked;
    button.setAttribute('aria-pressed', String(isLiked));
    button.setAttribute('aria-label', isLiked ? 'Déjà liké' : 'Liker');
  };
  button.onclick = () => {
    const { uri } = shown();
    button.disabled = true;
    musicPostAction('like', { id: uri.split(':').pop() }).then((answer) => {
      if (answer.ok) liked.add(uri);
      else player.statusEl.textContent = answer.erreur || 'Refusé';
      sync();
    });
  };
  sync();
  return { button, sync };
}

/**
 * The next trip: when, where, and the two apps that lead there.
 * @param {StandAppointment|null} trip
 * @param {Date} now
 * @returns {Array<HTMLElement>}
 */
function standBuildTrip(trip, now) {
  if (!trip) return [standCreatePoint({ label: 'Trajet', text: 'Rien de prévu' })];
  const { event } = trip;
  const leaving = [
    event.depart && 'Départ à ' + rkShortDate(event.depart, 'heure'),
    event.trajet_min && rkDuration(event.trajet_min * 60) + ' de route',
  ].filter(Boolean);
  const point = standCreatePoint({
    label: standWhen(trip, now),
    text: event.titre,
    note: leaving.length ? leaving.join(' · ') : event.lieu,
  });
  const { plans, waze } = standRoutes(event);
  const ways = el('div', 'sk-ways');
  [
    { label: 'Plans', href: plans, primary: true },
    { label: 'Waze', href: waze },
  ]
    .filter(({ href }) => href)
    .forEach(({ label, ...options }) => {
      ways.appendChild(rkButton(label, { target: '_blank', ...options }));
    });
  return [point, ways];
}

/**
 * The range of the car and the sky at the end of the trip.
 * @param {StandAppointment|null} trip
 * @param {Date} now
 * @returns {Array<HTMLElement>}
 */
function standBuildCarFigures(trip, now) {
  const points = [];
  const state = CAR_STATE.data?.etat;
  if (state && (state.autonomie_elec != null || state.autonomie_carburant != null)) {
    const range = (state.autonomie_elec || 0) + (state.autonomie_carburant || 0);
    const battery =
      state.batterie == null ? '' : 'Batterie ' + carFormatNumber(state.batterie) + '\u00a0%';
    points.push({
      label: 'Autonomie',
      text: carFormatNumber(range) + ' km',
      note: battery,
    });
  }
  const moment = trip && trip.start > now ? trip.start : now;
  const forecast = standForecast(briefs[0]?.meteo_du_lieu, moment, now);
  if (forecast)
    points.push({
      label: moment === now ? 'Météo' : 'À l’arrivée',
      text: Math.round(forecast.degrees) + '°',
      note: forecast.label,
    });
  return points.map(standCreatePoint);
}

/**
 * Lights the lamps of the way home, one after the other.
 * @param {StandHouse} house
 * @param {Array<object>} lamps
 * @returns {Promise<number>} how many did not answer
 */
async function standLightHome(house, lamps) {
  let missing = 0;
  for (const lamp of lamps) {
    const isLit = await new Promise((resolve) => homeLaunch(house.home, lamp.on, resolve));
    if (!isLit) missing++;
  }
  return missing;
}

/**
 * « Je rentre »: only there once the lamps are known.
 * @param {HTMLElement} place
 */
function standAddComingHome(place) {
  standLoadHome()
    .then((house) => {
      const lamps = standFindAccessories(house, 'retour').filter((lamp) => lamp.on);
      if (!lamps.length) return;
      const status = el('small', null, 'Allume ' + lamps.map((lamp) => lamp.libelle).join(', '));
      const button = rkButton('Je rentre', {
        onClick: () =>
          standLightHome(house, lamps).then((missing) => {
            status.textContent = missing ? 'La maison ne répond pas' : 'C’est allumé';
          }),
      });
      place.append(button, status);
    })
    .catch(() => {}); // the house does not answer: no button that would do nothing
}

/**
 * @param {StandView} view
 * @returns {StandFace}
 */
function buildStandCar(view) {
  const remote = el('div', 'carte mq-lecteur');
  const trip = el('div', 'sk-trip');
  const figures = el('div', 'sk-figures');
  const home = el('div', 'sk-return');
  const page = el('div', 'sk-page sk-car');
  page.append(
    rkCard({ className: 'sk-music', noMenu: true, content: remote }),
    rkCard({ className: 'sk-road', noMenu: true, bare: true, content: [trip, figures, home] })
  );
  view.stage.appendChild(page);
  const player = musicStartPlayer(remote);
  const like = standBuildLike(player);
  remote.querySelector('.mq-cmd').appendChild(like.button);
  standAddComingHome(home);
  let drawn = '';
  let readAt = 0;
  const draw = (now) => {
    const next = standNextAppointment(standAgenda(briefs[0]), now, standHasPlace);
    const isSoon = next && next.start - now < STAND_TRIP_AHEAD_MS;
    trip.replaceChildren(...standBuildTrip(isSoon ? next : null, now));
    figures.replaceChildren(...standBuildCarFigures(isSoon ? next : null, now));
  };
  return {
    tick: (now) => {
      like.sync();
      if (Date.now() - readAt >= STAND_CAR_POLL_MS) {
        readAt = Date.now();
        carLoadState().then(() => draw(new Date()));
      }
      if (drawn === standClockText(now)) return;
      drawn = standClockText(now);
      draw(now);
    },
  };
}
