const HOME_PERCENT_SCALE = 100;
const AGENDA_WEEK_DAYS = 7;
const AGENDA_DAY_MS = 864e5;
const AGENDA_NOON_ISO_SUFFIX = 'T12:00:00';
const AGENDA_UPCOMING_LIMIT = 8;
const AGENDA_RAIN_CHART = {
  viewBox: '0 0 120 30',
  step: 10,
  barInset: 1.5,
  barWidth: 7,
  barRadius: 1.5,
  baseline: 22,
  maxBarHeight: 20,
  minBarHeight: 2,
  labelY: 29.5,
  labelEvery: 3,
  heavyRainPercent: 50,
  lightRainPercent: 25,
};
function agendaFindBlock(brief) {
  let block = null;
  brief.themes.forEach((theme) => {
    (theme.blocs || []).forEach((themeBlock) => {
      if (themeBlock.type === 'agenda') block = themeBlock;
    });
  });
  return block;
}
function agendaRainBar(hour, x) {
  const cfg = AGENDA_RAIN_CHART;
  const barHeight = Math.max(cfg.minBarHeight, (hour.p / HOME_PERCENT_SCALE) * cfg.maxBarHeight);
  const bar = svg('rect', {
    x: x + cfg.barInset,
    y: cfg.baseline - barHeight,
    width: cfg.barWidth,
    height: barHeight,
    rx: cfg.barRadius,
    fill:
      hour.p >= cfg.heavyRainPercent
        ? 'var(--serie-3)'
        : hour.p >= cfg.lightRainPercent
          ? 'color-mix(in srgb,var(--serie-3) 45%,var(--trait))'
          : 'var(--trait)',
  });
  const tooltip = document.createElementNS('http://www.w3.org/2000/svg', 'title');
  const chance = Number.isFinite(hour.p) ? ', pluie ' + hour.p + ' %' : '';
  tooltip.textContent = hour.h + ' h : ' + hour.t + '°' + chance;
  bar.appendChild(tooltip);
  return bar;
}
function agendaRainChart(hours) {
  const cfg = AGENDA_RAIN_CHART;
  const chart = svg('svg', {
    viewBox: cfg.viewBox,
    class: 'mh',
    role: 'img',
    'aria-label': 'Probabilité de pluie heure par heure',
  });
  hours.forEach((hour, index) => {
    const x = index * cfg.step;
    chart.appendChild(agendaRainBar(hour, x));
    if (index % cfg.labelEvery === 0) {
      const label = svg('text', {
        x: x + cfg.step / 2,
        y: cfg.labelY,
        'font-size': '6',
        'text-anchor': 'middle',
      });
      label.textContent = hour.h + ' h';
      chart.appendChild(label);
    }
  });
  return chart;
}
function agendaWeatherBand(weather) {
  const { aujourdhui: today, demain: tomorrow } = weather;
  const band = el('div', 'meteo-bande');
  const temperatures = el('div', 'mg');
  temperatures.appendChild(el('b', null, today.tmax + '°'));
  temperatures.appendChild(el('small', null, today.tmin + '° au plus bas'));
  band.appendChild(temperatures);
  const text = el('div', 'mt');
  text.appendChild(el('b', null, weather.ville + ' · ' + today.libelle + (today.moment || '')));
  text.appendChild(
    el(
      'span',
      null,
      [
        Number.isFinite(today.pluie_pct) && 'pluie ' + today.pluie_pct + ' %',
        today.lever && 'soleil ' + today.lever + ' à ' + today.coucher,
        tomorrow && `demain ${tomorrow.tmin}° à ${tomorrow.tmax}°, ${tomorrow.libelle}`,
      ]
        .filter(Boolean)
        .join(' · ')
    )
  );
  band.appendChild(text);
  band.appendChild(agendaRainChart(today.heures || []));
  return band;
}
function agendaWeekStrip(brief, block) {
  const byDate = {};
  ((block && block.jours) || []).forEach((agendaDay) => {
    if (agendaDay.date) byDate[agendaDay.date] = agendaDay;
  });
  const week = el('div', 'semaine');
  const start = new Date(brief.date + AGENDA_NOON_ISO_SUFFIX);
  const following = [];
  for (let offset = 0; offset < AGENDA_WEEK_DAYS; offset++) {
    const date = new Date(start.getTime() + offset * AGENDA_DAY_MS);
    const day = byDate[rkIsoDay(date)];
    const cell = el('div', 'jour' + (offset === 0 ? ' auj' : ''));
    cell.appendChild(el('small', null, RK_DAYS_SHORT[date.getDay()]));
    cell.appendChild(el('b', null, String(date.getDate())));
    const dots = el('div', 'pastilles');
    ((day && day.evenements) || []).forEach((agendaEvent) => {
      dots.appendChild(el('i', agendaEvent.sport ? 'sport' : null));
      following.push({
        when:
          (offset === 0 ? 'Auj.' : RK_DAYS_SHORT[date.getDay()] + ' ' + date.getDate()) +
          (agendaEvent.heure ? ' ' + agendaEvent.heure : ''),
        event: agendaEvent,
      });
    });
    cell.appendChild(dots);
    cell.title = day
      ? day.evenements
          .map((agendaEvent) => (agendaEvent.heure || 'Journée') + ' ' + agendaEvent.titre)
          .join('\n')
      : '';
    week.appendChild(cell);
  }
  return { week, following };
}
function agendaUpcomingList(block, following) {
  const list = el('div', 'prochains');
  if (!block || !block.jours || !block.jours.length) {
    list.appendChild(el('div', 'vg-texte', (block && block.vide) || 'Agenda non collecté.'));
  } else if (!following.length) {
    list.appendChild(el('div', 'vg-texte', 'Rien de prévu sur 7 jours.'));
  }
  following.slice(0, AGENDA_UPCOMING_LIMIT).forEach((entry) => {
    const row = el('div', 'evt');
    row.appendChild(el('time', null, entry.when));
    const text = el('div');
    text.appendChild(document.createTextNode(entry.event.titre));
    if (entry.event.lieu) text.appendChild(el('small', null, entry.event.lieu));
    row.appendChild(text);
    list.appendChild(row);
  });
  return list;
}
function renderAgendaPanel(brief) {
  const block = agendaFindBlock(brief);
  const panel = el('section', 'carte panneau');
  const header = el('header');
  const title = el('h3');
  title.appendChild(createIcon('agenda'));
  title.appendChild(document.createTextNode('Agenda'));
  header.appendChild(title);
  const refresh = createRefreshButton();
  if (refresh) header.appendChild(refresh);
  panel.appendChild(header);
  const weather = brief.meteo_rennes;
  if (weather && weather.aujourdhui && !PUBLIE) panel.appendChild(agendaWeatherBand(weather));
  const { week, following } = agendaWeekStrip(brief, block);
  panel.appendChild(week);
  panel.appendChild(agendaUpcomingList(block, following));
  if (following.some((entry) => entry.event.sport)) {
    const legend = el('div', 'vg-meta', 'Rond : rendez-vous · carré : sport');
    legend.style.cssText = 'padding:0 14px 8px;margin:0';
    panel.appendChild(legend);
  }
  return panel;
}
