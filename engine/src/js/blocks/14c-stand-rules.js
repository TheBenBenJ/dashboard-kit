const STAND_DEFAULT_CARDS = ['jour', 'bourse', 'actu', 'musique'];
const STAND_MS_PER_MINUTE = 60000;
const STAND_MINUTES_PER_DAY = 1440;
const STAND_USUAL_LENGTH_MIN = 60;
const STAND_COUNTDOWN_MIN = 720;
const STAND_DESK_FADES_AT_MIN = 1320;
const STAND_TWILIGHT_MIN = 40;
const STAND_USUAL_SUN_HEIGHT = 0.7;
const STAND_SKY_WORDS = {
  clear: 'Ciel dégagé',
  partly: 'Éclaircies',
  cloud: 'Couvert',
  drizzle: 'Bruine',
  rain: 'Pluie',
  heavy: 'Forte pluie',
  storm: 'Orage',
  snow: 'Neige',
  fog: 'Brouillard',
};
const STAND_ONLINE_PLACE = /visio|teams|zoom|google meet|téléphone|https?:/i;
const STAND_QUIET_TASKS = ['pacing', 'sante', 'muscu', 'course', 'agenda', 'courses'];
function standReadSettings(raw, known) {
  let saved = {};
  try {
    saved = JSON.parse(raw) || {};
  } catch {
    saved = {};
  }
  const chosen = Array.isArray(saved.cards) ? saved.cards : STAND_DEFAULT_CARDS;
  const cards = known.filter((key) => chosen.includes(key));
  return {
    face: saved.face === 'voiture' ? 'voiture' : 'bureau',
    cards: cards.length ? cards : [known[0]],
    isAutomatic: saved.isAutomatic !== false,
    hasAlerts: saved.hasAlerts !== false,
  };
}
function standMinute(clock) {
  const match = /^(\d{1,2}):(\d{2})/.exec(clock || '');
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}
function standLight(minute, sun, face) {
  const rise = standMinute(sun.lever);
  const set = standMinute(sun.coucher);
  if (rise === null || set === null) return { isDark: false, isFaded: false };
  const isDark = minute < rise || minute >= set;
  const isLate = minute < rise || minute >= STAND_DESK_FADES_AT_MIN;
  return { isDark, isFaded: isDark && (face === 'voiture' || isLate) };
}
function standSpan(day, event) {
  const start = new Date(day + 'T' + event.heure);
  const first = standMinute(event.heure);
  const last = standMinute(event.fin);
  const length =
    last === null
      ? STAND_USUAL_LENGTH_MIN
      : (last - first + STAND_MINUTES_PER_DAY) % STAND_MINUTES_PER_DAY;
  return { start, end: new Date(start.getTime() + length * STAND_MS_PER_MINUTE) };
}
function standNextAppointment(days, now, isWanted = () => true) {
  const ahead = days
    .flatMap(({ date, evenements: events }) =>
      events
        .filter((event) => event.cat === 'agenda' && standMinute(event.heure) !== null)
        .filter((event) => !event.avant && isWanted(event))
        .map((event) => ({ event, ...standSpan(date, event) }))
    )
    .filter(({ end }) => end > now)
    .sort((a, b) => a.start - b.start);
  return ahead[0] || null;
}
function standHasPlace(event) {
  if (event.itineraire) return true;
  return !!event.lieu && !STAND_ONLINE_PLACE.test(event.lieu);
}
function standWhen({ start, end }, now) {
  if (start <= now) return 'Jusqu’à ' + rkShortDate(end, 'heure');
  const minutes = Math.ceil((start - now) / STAND_MS_PER_MINUTE);
  if (minutes <= STAND_COUNTDOWN_MIN) return 'Dans ' + rkDuration(minutes * 60);
  const near = rkShortDate(start, 'rel');
  const isNear = near === 'aujourd’hui' || near === 'demain';
  const day = isNear ? near : rkShortDate(start, 'date');
  return rkCapitalize(day) + ' à ' + rkShortDate(start, 'heure');
}
function standNextTask(brief) {
  const priorities = brief.journee?.priorites || [];
  const first = priorities.find((priority) => !STAND_QUIET_TASKS.includes(priority.cat));
  if (first) return { title: first.titre, note: first.detail || '' };
  const task = (brief.taches_semaine?.items || []).find((item) => !item.fait);
  return task ? { title: task.libelle, note: 'Cette semaine' } : null;
}
function standForecast(weather, moment, now) {
  if (!weather) return null;
  const day = rkIsoDay(moment);
  const { aujourdhui: today, demain: tomorrow } = weather;
  if (day === rkIsoDay(now) && today) {
    const past = (today.heures || []).filter((hour) => Number(hour.h) <= moment.getHours());
    const degrees = past.length ? past[past.length - 1].t : today.tmax;
    return { degrees, label: today.libelle, isToday: true };
  }
  const next = new Date(now);
  next.setDate(next.getDate() + 1);
  if (day !== rkIsoDay(next) || !tomorrow) return null;
  return { degrees: tomorrow.tmax, label: tomorrow.libelle, isToday: false };
}
function standSkyLight(minute, sun) {
  const rise = standMinute(sun.lever);
  const set = standMinute(sun.coucher);
  if (rise === null || set === null) return { light: 'day', height: STAND_USUAL_SUN_HEIGHT };
  const isUp = minute >= rise && minute < set;
  const span = isUp ? set - rise : STAND_MINUTES_PER_DAY - (set - rise);
  const since = (minute - (isUp ? rise : set) + STAND_MINUTES_PER_DAY) % STAND_MINUTES_PER_DAY;
  const height = Math.round(Math.sin((since / span) * Math.PI) * 100) / 100;
  if (Math.abs(minute - rise) <= STAND_TWILIGHT_MIN) return { light: 'dawn', height };
  if (Math.abs(minute - set) <= STAND_TWILIGHT_MIN) return { light: 'dusk', height };
  return { light: isUp ? 'day' : 'night', height };
}
function standSkyNow(brief, now) {
  const forecast = standForecast(brief.meteo_du_lieu, now, now);
  if (!forecast) return null;
  const minute = now.getHours() * 60 + now.getMinutes();
  const today = (brief.semaine?.jours || []).find((day) => day.auj);
  const hours = today?.date === rkIsoDay(now) ? brief.semaine.meteo?.heures || [] : [];
  const gap = ({ h: hour }) => Math.abs(parseInt(hour, 10) * 60 - minute);
  const nearest = hours.reduce(
    (best, hour) => (!best || gap(hour) < gap(best) ? hour : best),
    null
  );
  const isNear = !!nearest && gap(nearest) <= STAND_USUAL_LENGTH_MIN;
  const kind = isNear ? weatherKindOfCode(nearest.code) : null;
  return {
    kind: kind || weatherKindOfLabel(forecast.label),
    label: kind ? STAND_SKY_WORDS[kind] : rkCapitalize(forecast.label),
    degrees: Math.round(kind ? nearest.t : forecast.degrees),
    ...standSkyLight(minute, brief.meteo_du_lieu.aujourdhui || {}),
  };
}
function standNextCard(cards, current) {
  return cards[(cards.indexOf(current) + 1) % cards.length] || current;
}
function standNewAlerts(alerts, seen, since) {
  return alerts.filter((alert) => alert.publie >= since && !seen.has(alert.id)).reverse();
}
function standRoutes({ itineraire: route, lieu: place }) {
  const target = place ? encodeURIComponent(place) : '';
  const plans = target ? 'https://maps.apple.com/?daddr=' + target + '&dirflg=d' : null;
  return {
    plans: safeUrl(route) || plans,
    waze: target ? 'https://waze.com/ul?q=' + target + '&navigate=yes' : null,
  };
}
